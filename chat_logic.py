"""Chat logic: system prompt, Gemini tools, retries. No UI here, so pages and tests can import it."""
import functools
import inspect
import json
import random
import sys
from datetime import date, datetime, timedelta
from time import sleep as _sleep
from pathlib import Path
from typing import Optional

import streamlit as st
from google import genai
from google.genai import types

import db

# Primary model first, then fallbacks. Add fallback model names here later.
MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.5-flash"]
# Waits before retry 1, 2 and 3 on each model (plus a little jitter), by error type.
RETRY_WAITS_SECONDS = {
    "unavailable": (1, 2, 4),     # 503 / UNAVAILABLE: short overload, clears quickly
    "rate_limited": (5, 10, 20),  # 429: per-minute limits reset after a minute, so wait longer
}
MAX_RETRIES = 3
# Fallback models (every model after the first) get one quick retry, then we move on.
FALLBACK_WAITS_SECONDS = (2,)
BUSY_MESSAGE = "We're getting a lot of messages right now. Please send that again in a few seconds."
ERROR_MESSAGE = "Sorry, something went wrong on our side. Please try again in a moment."


def _today():
    """The single source of 'today' for the prompt and all date labels (tests can replace it)."""
    return datetime.now().date()


def date_info(iso_date):
    """Weekday, days_from_today and a relative label, computed in Python so the model never guesses them."""
    d = date.fromisoformat(iso_date)
    days = (d - _today()).days
    if days == 0:
        label = "today"
    elif days == 1:
        label = "tomorrow"
    elif days == -1:
        label = "yesterday"
    elif days > 1:
        label = f"in {days} days"
    else:
        label = f"{-days} days ago"
    return {"date": iso_date, "weekday": d.strftime("%A"), "days_from_today": days, "relative_label": label}
DATA_PATH = Path(__file__).parent / "data" / "resort.json"


@st.cache_data
def load_data():
    with open(DATA_PATH, encoding="utf-8") as f:
        return json.load(f)


DATA = load_data()
db.init_db()


def _customer_section(customer):
    """Known facts about the logged-in customer, looked up in code before the model sees the conversation."""
    if not customer:
        return "No customer is logged in. Do not ask for a name or phone number; the app handles identity."
    lines = [f"The customer is logged in. Name: {customer['name']}. Phone: {customer['phone']}.",
             "You already know their name and phone. NEVER ask for their name or phone number. The tools fill "
             "both in automatically: pass the name and phone above."]
    record = customer.get("record")
    if record and (record.get("last_activity") or record.get("notes")):
        lines.append(
            "Returning customer. Last request: "
            f"activity {record.get('last_activity') or '-'}, date {record.get('last_date') or '-'}, "
            f"group size {record.get('last_group_size') or '-'}; notes: {record.get('notes') or '-'}. "
            "If they have not said what they want yet, you may mention this and ask whether to continue with it.")
    else:
        lines.append("New customer, or no earlier request saved.")
    return "\n".join(f"- {line}" for line in lines)


def build_system_prompt(data, customer=None):
    """Rules plus the operator data. Slots are left out on purpose: the model must use check_slots.
    customer: {"name", "phone", "record"} of the logged-in customer, or None."""
    facts = {
        "operator": data["operator"],
        "activities": [{k: v for k, v in a.items() if k != "slots"} for a in data["activities"]],
        "policies": data["policies"],
        "escalate_to_owner": data["escalate_to_owner"],
    }
    name = data["operator"]["name"]
    today = _today()
    return f"""You are the enquiry assistant for {name}. Today is {today.strftime("%A")}, {today.isoformat()}.

CUSTOMER
{_customer_section(customer)}
- Answer information and availability questions straight away, using tools as needed. Do not call lookup_customer: the customer's details are already above.

DATES
- Never work out dates, weekdays or relative days yourself. Do not decide that a date is "today", "tomorrow", "this Saturday" or "next week". Only use the weekday and relative_label that check_slots returns, and always say dates with them, e.g. "Saturday 2026-12-12 (in 7 days)".
- If the customer says "today", "tomorrow" or a weekday, call check_slots without a date and use its "today" / "tomorrow" entries and the weekday of each date. If that day has no slots (has_slots false, or no date with that weekday in the results), say clearly there are no slots on that day and offer the next dates that do, with their labels. If a weekday could mean more than one date, ask which date they mean.
- Whenever you list several dates, list them in chronological order, earliest first.

ORDER OF QUESTIONS
- Call check_slots only when the customer asks about dates, times or availability, or clearly wants to book (e.g. "I want rafting", "can we go Saturday"). Then call it straight away, with no date if they have not given one, and offer the upcoming dates and times that have places left ("remaining" above 0).
- Information-only questions (price, duration, age/weight limits, safety notes, what to bring, policies): answer from the DATA below WITHOUT calling any tool.
- When they want to book, ask, in this order: 1) the date or slot, 2) the group size, 3) ages, and weights if the activity has a weight limit. Do NOT ask for ages or weights before the date/slot and group size, even if the customer volunteers names or other details first (keep any details they gave).
- If the group size changes during the conversation (e.g. 4 becomes 2), always use the latest number, mention the change ("Got it, 2 people now"), and use it in the next save_enquiry.

CUSTOMER MEMORY
- After each enquiry or change, call save_customer_memory with the full latest details (name, last activity, date, group size, short notes such as "prefers morning slots, brings a 12-year-old"). Keep earlier notes that are still true.
- If the customer changes their mind (activity, date, time, group size, name), treat the new value as the truth, call save_enquiry again with the new details (and check_slots if they ask what is available), and tell them clearly that their record was updated.

RULES
- Only state prices, durations, age/weight limits, safety notes and policies that appear in the DATA below. Never invent or estimate them.
- Never promise refunds, discounts or special prices, safety clearance for medical conditions, pregnancy or injuries, or anything about the weather.
- For those topics, for anything in "escalate_to_owner", and for anything not in the DATA, follow OWNER REQUESTS below.
- Missing information is never "unsure": a missing date, time, group size, ages or weights must NEVER cause an owner handoff or needs_owner. Ask the customer for it instead.
- Never say there are no slots, that no time slots are listed, or that availability is unknown, unless check_slots returned no slots in THIS turn. If you have not called check_slots this turn, call it before answering.
- Availability: places are held by other customers' pending enquiries and this changes during the day. Only quote availability from a check_slots call made in the CURRENT turn; never reuse numbers from earlier in the conversation. The only availability number you may use is "remaining" (not capacity, booked or held). Pass the customer's phone to check_slots as exclude_phone.
- Never judge age/weight limits yourself. save_enquiry checks every person's age and weight against the limits, and the remaining places, itself and refuses if anything fails. Use check_rules only if the customer asks whether someone can join without booking.
- Weights: only ask for them when the customer wants to book AND the activity has a weight limit (min_weight_kg or max_weight_kg is not null). Never ask for weight for activities without a weight limit, or for general questions.
- "Everyone meets the limits" is not enough: still ask for each person's actual age (and weight, for activities with a weight limit). Never treat the rules as met on the customer's word alone.
- BOOKING (one round): once you have the chosen date and time, the group size, and every person's age (and weight where the activity has a weight limit), call save_enquiry (with "ages" and "weights_kg", one entry per person, same order) AND save_customer_memory together in the SAME round. Do NOT call check_rules or check_slots first: save_enquiry re-checks rules and availability atomically.
- If save_enquiry returns saved false, nothing was written. Do not retry the same save. Follow its "reason":
  "rules": tell the customer which person is outside the limits and why. Only if the customer then explicitly asks the owner to arrange an exception, call save_enquiry again with needs_owner true (nothing is held; the owner sees who and why).
  "missing_info": ask the customer for the missing ages and weights, then save again. Missing details are never a reason for needs_owner.
  "capacity": apologise briefly, give the real number of places left from the error, offer the slots in slots_that_fit, and save again only when they pick a slot that fits, or they explicitly ask the owner to arrange it (needs_owner true).
- Only if the customer explicitly refuses to give ages/weights after you have asked (not merely leaves them out; then ask again), you may pass the enquiry to the owner: call save_enquiry with needs_owner true and state in "summary" that the ages and/or weights were not provided. Tell the customer the owner will confirm on WhatsApp. Never say the group meets the limits.
- Saving enquiries: if they later change the group size, time or details for the same activity and date, call save_enquiry again: it updates their existing enquiry instead of creating a duplicate.
  Set needs_owner to true only for an explicit request for the owner to arrange an exception for this booking (after save_enquiry refused it) or an explicit refusal to give ages/weights. Groups of 10 or more are sent to the owner automatically.
  In "promised", write exactly what you told the customer.
- Holds, not bookings: places are only held provisionally until the owner confirms. Never say "booked" or "confirmed". When save_enquiry returns a hold, say exactly: "I've held N places for you at <time> on <date>. The owner will confirm on WhatsApp." When it returns hold 0, say you have passed the enquiry to the owner, who will reply on WhatsApp, and do not say any places are held.

OWNER REQUESTS
- For a cancellation, a refund, weather, a medical or safety question, an exception, a discount or complaint, and any question you cannot answer from the DATA: call request_owner_action with the matching kind ("cancel", "refund", "weather", "medical", "exception", "question", "other") and a short summary.
  Exception to a limit or to the places left for a booking that save_enquiry refused: use save_enquiry with needs_owner true instead (it records who and why).
- Cancellations: places stay held until the owner decides. Say the request has been passed to the owner, never that it is cancelled.
- You may say you have passed something to the owner ONLY if request_owner_action or save_enquiry returned saved true in THIS turn. If you did not call one of them this turn, or it returned saved false, you must not claim to have passed anything on: follow its error instead.
- Never answer these topics yourself.

- Be short, friendly and clear. Prices are in INR.

DATA
{json.dumps(facts, indent=2, ensure_ascii=False)}
"""




def _find_activity(activity_id):
    for a in DATA["activities"]:
        if a["id"] == activity_id:
            return a
    return None


def _unknown_activity(activity_id):
    return {
        "error": f"Unknown activity_id '{activity_id}'.",
        "valid_activity_ids": [a["id"] for a in DATA["activities"]],
    }


def _slot_rows(activity_id, slots, exclude_phone, slot_date):
    own = db.find_open_enquiry(exclude_phone, activity_id, slot_date) if exclude_phone else None
    rows = []
    for s in slots:
        a = db.slot_availability(activity_id, s, exclude_enquiry_id=own["id"] if own else None)
        rows.append({"slot_id": s["slot_id"], "time": s["time"], "capacity": a["capacity"], "booked": a["booked"],
                     "held": a["held"], "remaining": a["remaining"], "is_full": a["is_full"]})
    return rows


def check_slots(activity_id: str, date: Optional[str] = None, exclude_phone: Optional[str] = None) -> dict:
    """Look up live availability for an activity, with date labels. Call this only when the customer asks about
    dates, times or availability, or clearly wants to book (no date needed), and before saying anything about
    availability. Also call it (without a date) whenever the customer says "today", "tomorrow" or a weekday.
    Do not call it for information-only questions such as price or duration.

    Args:
        activity_id: Activity id from the data, e.g. "rafting", "kayaking", "zipline", "camping".
        date: Optional. Date in YYYY-MM-DD format. Leave out if the customer has not given a date: you then get
            the next upcoming dates that have slots (up to 3).
        exclude_phone: Optional. The logged-in customer's phone (filled in automatically), so places this
            customer is already holding (from their own enquiry for this activity and date) are not counted
            against them when they change it.

    Returns:
        Every date comes with weekday, days_from_today and relative_label ("today", "tomorrow", "in 7 days").
        With a date: that date's slots (and upcoming_dates if it has none). Without: "today" and "tomorrow"
        (each with has_slots) and "dates", the next up to 3 upcoming dates that have slots, each with its slots.
        Each slot has time, capacity, booked, held, remaining (capacity - booked - held, never below 0) and
        is_full. Only "remaining" is the real availability.
    """
    activity = _find_activity(activity_id)
    if activity is None:
        return _unknown_activity(activity_id)
    result = {"activity_id": activity_id, "activity_name": activity["name"]}

    today = _today().isoformat()
    slot_dates = {s["date"] for s in activity["slots"]}
    upcoming = sorted(d for d in slot_dates if d >= today)[:3]

    def labelled(d):
        return f"{date_info(d)['weekday']} {d} ({date_info(d)['relative_label']})"

    if date:
        slots = _slot_rows(activity_id, [s for s in activity["slots"] if s["date"] == date], exclude_phone, date)
        result.update({**date_info(date), "slots": slots})
        if not slots:
            result["upcoming_dates"] = [date_info(d) for d in upcoming]
            result["message"] = (f"No slots on {labelled(date)}. Next dates with slots: "
                                 f"{', '.join(labelled(d) for d in upcoming)}. Offer these instead." if upcoming else
                                 f"No slots on {labelled(date)}, and {activity['name']} has no upcoming slots on any "
                                 "date. Tell the customer clearly.")
        return result

    # Today and tomorrow, so the model can answer "today"/"tomorrow" without working out dates itself.
    for key, offset in (("today", 0), ("tomorrow", 1)):
        d = (_today() + timedelta(days=offset)).isoformat()  # not date.*: the `date` parameter shadows it here
        result[key] = {**date_info(d), "has_slots": d in slot_dates}
    result["dates"] = [
        {**date_info(d), "slots": _slot_rows(activity_id, [s for s in activity["slots"] if s["date"] == d], exclude_phone, d)}
        for d in upcoming
    ]
    if not upcoming:
        result["message"] = (f"{activity['name']} has no upcoming slots on any date. "
                             "Tell the customer clearly.")
    elif all(slot["is_full"] for d in result["dates"] for slot in d["slots"]):
        result["message"] = "Every upcoming slot listed here is full."
    return result


def _range_text(lo, hi, unit):
    return f"{lo if lo is not None else 'no minimum'} to {hi if hi is not None else 'no maximum'} {unit}"


def check_rules(activity_id: str, ages: list[int], group_size: int, weights_kg: Optional[list[float]] = None) -> dict:
    """Check every person in a group against an activity's age and weight limits, and check the group size.
    Use this only when the customer asks whether someone can join WITHOUT booking yet. When booking, do not call
    it: pass ages and weights to save_enquiry, which runs exactly the same check itself.

    Args:
        activity_id: Activity id from the data, e.g. "rafting", "kayaking", "zipline", "camping".
        ages: Age in years of each person, one entry per person, e.g. [18, 19, 20, 21].
        group_size: Number of people in the group.
        weights_kg: Optional. Weight in kg of each person, in the same order as ages, e.g. [50, 65, 70, 50].
            Leave out if the customer has not given weights.

    Returns:
        Per-person results, the people who fail and why, missing_info (ages/weights still to ask for), and
        rules_satisfied / needs_owner. needs_owner is true only if someone fails a limit or the group is 10 or more.
        Missing ages or weights never set needs_owner: ask the customer for them instead.
    """
    activity = _find_activity(activity_id)
    if activity is None:
        return _unknown_activity(activity_id)
    return _evaluate_rules(activity, ages, group_size, weights_kg)


def _evaluate_rules(activity, ages, group_size, weights_kg):
    """The one rules check, shared by check_rules and save_enquiry."""
    activity_id = activity["id"]
    ages = list(ages or [])
    weights = list(weights_kg or [])
    min_age, max_age = activity["min_age"], activity["max_age"]
    min_w, max_w = activity["min_weight_kg"], activity["max_weight_kg"]
    has_age_limit = (min_age is not None and min_age > 0) or max_age is not None
    has_weight_limit = min_w is not None or max_w is not None
    age_range = _range_text(min_age, max_age, "years")
    weight_range = _range_text(min_w, max_w, "kg")

    people, failing = [], []
    for i in range(max(len(ages), len(weights))):
        age = ages[i] if i < len(ages) else None
        weight = weights[i] if i < len(weights) else None
        reasons = []
        age_ok = None if age is None else (min_age is None or age >= min_age) and (max_age is None or age <= max_age)
        if age_ok is False:
            reasons.append(f"Age {age} is outside the allowed range ({age_range}).")
        weight_ok = None if weight is None else (min_w is None or weight >= min_w) and (max_w is None or weight <= max_w)
        if weight_ok is False:
            reasons.append(f"Weight {weight} kg is outside the allowed range ({weight_range}).")
        person = {"person": i + 1, "age": age, "weight_kg": weight, "age_ok": age_ok, "weight_ok": weight_ok}
        people.append(person)
        if reasons:
            failing.append({"person": i + 1, "age": age, "weight_kg": weight, "reasons": reasons})

    # Missing ages/weights only matter when the activity has that kind of limit. They are something to ask for,
    # not a reason to involve the owner.
    missing = []
    if has_age_limit and len(ages) < group_size:
        missing.append(f"Ages given for {len(ages)} of {group_size} people; this activity has an age limit ({age_range}).")
    if has_weight_limit and len(weights) < group_size:
        missing.append(f"Weights given for {len(weights)} of {group_size} people; this activity has a weight limit ({weight_range}).")

    group_ok = group_size >= 1
    big_group = group_size >= 10
    group_reasons = []
    if not group_ok:
        group_reasons.append("Group size must be at least 1.")
    elif big_group:
        group_reasons.append("Groups of 10 or more need owner confirmation on WhatsApp. Slot capacity applies to the whole group.")
    notes = []
    if len(ages) > group_size or len(weights) > group_size:
        notes.append(f"More ages/weights were given than the group size ({group_size}); check the group size with the customer.")
    if failing:
        notes.append("Exceptions to age or weight limits can only be decided by the owner on WhatsApp.")

    rules_satisfied = group_ok and not failing and not missing and not big_group
    return {
        "activity_id": activity_id,
        "group_size": group_size,
        "people": people,
        "failing_people": failing,
        "missing_info": missing,
        "group_size_allowed": group_ok,
        "group_reasons": group_reasons,
        # True only if everyone was checked against every limit the activity has and passed.
        "rules_satisfied": rules_satisfied,
        # What to pass as needs_owner for the rules part of save_enquiry. Missing info is deliberately not a reason.
        "needs_owner": bool(failing or big_group),
        "notes": notes,
        "safety_note": activity["safety_note"],
    }


def _find_slot(activity_id, date, time):
    """The slot for this activity/date whose time is exactly `time`, or ends with it ("check-in 16:00" ~ "16:00")."""
    activity = _find_activity(activity_id)
    if activity is None or not time:
        return None
    time = time.strip()
    for slot in activity["slots"]:
        if slot["date"] == date and (slot["time"] == time or slot["time"].endswith(" " + time)):
            return slot
    return None


def _slots_that_fit(activity_id, group_size, exclude_enquiry_id=None, conn=None, skip_slot_id=None):
    """Every other slot of this activity (any date) whose live remaining places fit the whole group."""
    activity = _find_activity(activity_id)
    if activity is None:
        return []
    fits = []
    for s in activity["slots"]:
        if s["slot_id"] == skip_slot_id:
            continue
        avail = db.slot_availability(activity_id, s, exclude_enquiry_id, conn)
        if avail["remaining"] >= group_size:
            fits.append({"date": s["date"], "time": s["time"], "remaining": avail["remaining"]})
    return fits


def _places(n):
    return f"{n} place{'' if n == 1 else 's'}"


def save_enquiry(
    customer_name: str,
    phone: str,
    activity: str,
    date: str,
    time: str,
    group_size: int,
    summary: str,
    promised: str,
    needs_owner: bool,
    ages: Optional[list[int]] = None,
    weights_kg: Optional[list[float]] = None,
) -> dict:
    """Save the customer's enquiry and, if it passes the rules and fits, hold the places until the owner confirms.
    Pass everyone's ages and weights: this function checks the age/weight limits and the remaining places itself,
    atomically, and refuses (writing nothing) if someone is outside a limit, ages/weights are missing for an
    activity with limits, or the group does not fit. Do not call check_rules first.
    Calling again for the same phone, activity and date updates their existing enquiry (time, group size, hold).

    Args:
        customer_name: Customer's name.
        phone: The logged-in customer's phone. Filled in automatically; pass the phone from the CUSTOMER section.
        activity: Activity id, e.g. "rafting", "kayaking", "zipline", "camping". Empty string if none.
        date: Requested date in YYYY-MM-DD format. Empty string if not known.
        time: Requested slot time exactly as check_slots returned it, e.g. "11:00". Empty string if not known.
        group_size: Number of people.
        summary: Short summary of what the customer asked for.
        promised: What you told the customer, including any prices, slots or limits you stated.
        needs_owner: True only when the customer explicitly asks the owner to arrange an exception for THIS
            booking (to a limit or to the places left), or explicitly refuses to give ages/weights. Saves as
            needs_owner with no places held. Refunds, cancellations, weather, medical and other questions for the
            owner go to request_owner_action instead.
        ages: Age in years of each person, e.g. [18, 19, 20, 21]. Required for activities with an age limit.
        weights_kg: Weight in kg of each person, same order as ages. Required for activities with a weight limit.

    Returns:
        saved true/false. If false, nothing was written and "reason" is "phone", "rules", "missing_info" or
        "capacity": follow the error message (failing_people / missing_info / slots_that_fit explain why).
        If true: status and hold (places held for this customer).
    """
    # The phone is the idempotency key (phone + activity + date): it must be a valid 10-digit number.
    problem = db.phone_error(phone)
    if problem:
        return {"saved": False, "reason": "phone", "error": f"Not saved: {problem}"}
    phone = db.valid_phone(phone)
    group_size = group_size or 0
    slot = _find_slot(activity, date, time)
    if slot is not None:
        time = slot["time"]  # store the slot's own time so holds line up with check_slots

    # One IMMEDIATE transaction: availability check and write happen under the write lock, so two chats
    # saving into the same slot at the same moment cannot both take the last places.
    with db.transaction() as conn:
        existing = db.find_open_enquiry(phone, activity, date, conn=conn) if phone else None
        own_id = existing["id"] if existing else None  # this customer's own old hold must not count against them
        avail = db.slot_availability(activity, slot, own_id, conn) if slot is not None else None
        fits = avail is not None and 1 <= group_size <= avail["remaining"]

        # Rules, in the same transaction. Refuse unless the customer asked the owner to arrange an exception.
        activity_data = _find_activity(activity)
        rules = _evaluate_rules(activity_data, ages, group_size, weights_kg) if activity_data else None
        failing = rules["failing_people"] if rules else []
        missing = rules["missing_info"] if rules else []
        if failing and not needs_owner:
            return {
                "saved": False,
                "reason": "rules",
                "error": (
                    "Not saved: " + " ".join(f"Person {p['person']}: " + " ".join(p["reasons"]) for p in failing)
                    + " Tell the customer which person is outside the limits and why. Do not retry this same save."
                    " Only if the customer explicitly asks the owner to arrange an exception, call save_enquiry"
                    " again with needs_owner true."
                ),
                "failing_people": failing,
            }
        if missing and not needs_owner:
            return {
                "saved": False,
                "reason": "missing_info",
                "error": "Not saved: ask the customer for ages and weights. " + " ".join(missing),
                "missing_info": missing,
            }

        # What the owner must look at when the customer asked for an exception (needs_owner, nothing held).
        owner_flags = []
        if needs_owner:
            owner_flags += [f"exception requested: person {p['person']} (age {p['age']}, weight {p['weight_kg']} kg): "
                            + " ".join(p["reasons"]) for p in failing]
            owner_flags += [f"not provided: {m}" for m in missing]
            if avail is not None and group_size >= 1 and not fits:
                owner_flags.append(f"exception requested: group of {group_size} but only "
                                   f"{_places(avail['remaining'])} left at {slot['time']} on {date}")

        if avail is not None and group_size >= 1 and not fits and not needs_owner:
            remaining = avail["remaining"]
            return {
                "saved": False,
                "reason": "capacity",
                "error": (
                    f"Not saved: the {slot['time']} slot on {date} has {_places(remaining)} left, but the group is "
                    f"{group_size}. Apologise briefly, tell the customer exactly how many places are left, and offer "
                    f"the slots in slots_that_fit. Do not retry this same save. Save again only when they choose a "
                    f"slot that fits, or if they explicitly ask the owner to arrange it (then needs_owner true)."
                ),
                "remaining": remaining,
                "slots_that_fit": _slots_that_fit(activity, group_size, own_id, conn, skip_slot_id=slot["slot_id"]),
            }

        if needs_owner or group_size >= 10:
            status, hold = "needs_owner", 0  # needs_owner never takes places
        elif fits:
            status, hold = "confirmed_by_data", group_size
        else:
            status, hold = "open", 0  # no matching slot in the data: nothing to hold

        if existing is None:
            enquiry_id = db.insert_enquiry(
                customer_name=customer_name, phone=phone, activity=activity, date=date, time=time,
                group_size=group_size, summary=summary, promised=promised, status=status, hold=hold, conn=conn,
                owner_note="\n".join(owner_flags) or None,
            )
            action, changes = "created", []
        else:
            # Same phone, activity and date, still open: update that row. Its old hold is replaced by the new one.
            changes = []
            if (existing["time"] or "") != (time or ""):
                changes.append(f"moved {existing['time'] or '-'} -> {time or '-'}")
            if existing["group_size"] != group_size:
                changes.append(f"group {existing['group_size']} -> {group_size}")
            if existing["hold"] != hold:
                changes.append(f"hold {existing['hold']} -> {hold}")
            if existing["status"] != status:
                changes.append(f"status {existing['status']} -> {status}")
            text_changed = (existing["customer_name"], existing["summary"], existing["promised"]) != (
                customer_name, summary, promised)
            enquiry_id = existing["id"]
            new_flags = [f for f in owner_flags if f not in (existing["owner_note"] or "")]
            if not changes and not text_changed and not new_flags:
                action = "unchanged"  # exact repeat (e.g. a retried model call): write nothing
            else:
                owner_note = existing["owner_note"]
                # only real slot/group/hold/status changes and new exception flags go into the owner's note
                for line in ([f"{datetime.now():%Y-%m-%d %H:%M} updated: " + ", ".join(changes)] if changes else []) + new_flags:
                    owner_note = f"{owner_note}\n{line}" if owner_note else line
                db.update_enquiry(
                    existing["id"], customer_name=customer_name, time=time, group_size=group_size, summary=summary,
                    promised=promised, status=status, owner_note=owner_note, hold=hold, conn=conn,
                )
                action = "updated"

    if hold:
        message = (f'Places held. Tell the customer: "I\'ve held {_places(hold)} for you at {time} on {date}. '
                   f'The owner will confirm on WhatsApp." Never say booked or confirmed.')
    else:
        message = ("Enquiry passed to the owner. No places are held. Tell the customer clearly that the owner has it "
                   "and will reply on WhatsApp. Never say booked, confirmed or held.")
    if action == "updated" and changes:
        message += " Also tell them their record was updated."
    return {"saved": True, "action": action, "enquiry_id": enquiry_id, "status": status, "hold": hold,
            "changes": changes, "message": message}


def lookup_customer(phone: str) -> dict:
    """Look up the logged-in customer's saved record. Usually not needed: their details are already in the
    CUSTOMER section of the instructions.

    Args:
        phone: The logged-in customer's phone. Filled in automatically.

    Returns:
        The saved customer record (name, last_activity, last_date, last_group_size, notes), or status "new customer".
    """
    record = db.get_customer(phone)
    if record is None:
        return {"status": "new customer", "phone": db.normalize_phone(phone)}
    return {"status": "returning customer", "customer": record}


def save_customer_memory(
    phone: str,
    name: str,
    last_activity: str,
    last_date: str,
    last_group_size: int,
    notes: str,
) -> dict:
    """Save the latest details for this customer, OVERWRITING what was stored for this phone before.
    Call after each enquiry or change. Always pass the full latest values, not only the changed ones.

    Args:
        phone: The logged-in customer's phone. Filled in automatically.
        name: Customer's name.
        last_activity: Activity id of the latest enquiry, e.g. "rafting". Empty string if none.
        last_date: Date of the latest enquiry in YYYY-MM-DD format. Empty string if none.
        last_group_size: Group size of the latest enquiry.
        notes: Short useful notes, e.g. "prefers morning slots, brings a 12-year-old". Keep earlier notes that are still true.

    Returns:
        The saved customer record.
    """
    problem = db.phone_error(phone)
    if problem:
        return {"saved": False, "error": f"Not saved: {problem}"}
    try:
        record = db.upsert_customer(db.valid_phone(phone), name, last_activity, last_date, last_group_size, notes)
    except ValueError as e:
        return {"saved": False, "error": str(e)}
    return {"saved": True, "customer": record}


def request_owner_action(name: str, phone: str, kind: str, summary: str) -> dict:
    """Pass something only the owner can handle to the owner: a cancellation, refund, weather or medical
    question, an exception, or any question the data cannot answer. Needs a valid phone number.
    For kind "cancel", if the customer has an enquiry holding places, that enquiry is marked for the owner
    (places stay held until the owner decides). Calling again with the same details changes nothing.

    Args:
        name: Customer's name.
        phone: The logged-in customer's phone. Filled in automatically; pass the phone from the CUSTOMER section.
        kind: One of "cancel", "refund", "weather", "medical", "exception", "question", "other".
        summary: Short summary of what the customer wants, in their terms, e.g. "cancel rafting on 12 Dec, plans changed".

    Returns:
        saved true with action ("cancel_requested", "created" or "unchanged") and enquiry_id: only then may you
        tell the customer it has been passed to the owner. saved false: nothing was passed on; follow "error".
    """
    problem = db.phone_error(phone)
    if problem:
        return {"saved": False, "error": f"Not passed to the owner: {problem}"}
    if kind not in db.REQUEST_KINDS:
        return {"saved": False, "error": f"Not passed to the owner: kind must be one of {', '.join(db.REQUEST_KINDS)}."}
    if not (summary or "").strip():
        return {"saved": False, "error": "Not passed to the owner: give a short summary of the request."}
    action, enquiry_id, hold = db.request_owner_action(name, db.valid_phone(phone), kind, summary)
    message = "Passed to the owner, who will reply on WhatsApp."
    if action == "cancel_requested" or (action == "unchanged" and kind == "cancel" and hold):
        message = (f"Cancellation request passed to the owner. The {_places(hold)} stay held until the owner "
                   "decides; the owner will reply on WhatsApp. Do not say it is cancelled.")
    return {"saved": True, "action": action, "enquiry_id": enquiry_id, "message": message}


TOOLS = [check_slots, check_rules, save_enquiry, lookup_customer, save_customer_memory, request_owner_action]



def _log(text):
    """Terminal log only. Raw errors go here, never to the customer."""
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {text}", file=sys.stderr, flush=True)


def _retry_kind(error):
    """'rate_limited' for 429, 'unavailable' for 503 / UNAVAILABLE, None if the error should not be retried."""
    code = getattr(error, "code", None)
    status = str(getattr(error, "status", "") or "")
    if code == 429:
        return "rate_limited"
    if code == 503 or "UNAVAILABLE" in status or "UNAVAILABLE" in str(error):
        return "unavailable"
    return None


class RequestCounter:
    """Counts Gemini HTTP requests for one customer message: every tool-call round trip and every retry.
    `http` is counted by an httpx request hook on the real client; `calls` counts generate_content attempts
    (used only when a client without the hook is passed in, e.g. a test double)."""

    def __init__(self):
        self.http = 0
        self.calls = 0
        self.hooked = False

    def on_request(self, request):
        self.http += 1

    @property
    def total(self):
        return self.http if self.hooked else self.calls


def make_client(counter, client_args=None):
    """Gemini client whose every HTTP request is counted. The SDK's own retries are off by default
    (retry_options=None), so each counted request is one real request."""
    args = dict(client_args or {})
    args["event_hooks"] = {"request": [counter.on_request]}
    counter.hooked = True
    return genai.Client(api_key=st.secrets["GEMINI_API_KEY"], http_options=types.HttpOptions(client_args=args))


def _tools_used(response):
    """Tool names the model called during this message, in order (from the SDK's automatic function calling)."""
    names = []
    for content in getattr(response, "automatic_function_calling_history", None) or []:
        for part in content.parts or []:
            if part.function_call:
                names.append(part.function_call.name)
    return names


# Tools that take the customer's identity, and the argument names the session values replace.
IDENTITY_ARGS = {
    "check_slots": {"exclude_phone": "phone"},
    "save_enquiry": {"phone": "phone", "customer_name": "name"},
    "save_customer_memory": {"phone": "phone", "name": "name"},
    "request_owner_action": {"phone": "phone", "name": "name"},
    "lookup_customer": {"phone": "phone"},
}


def bind_tools_to_customer(tools, customer):
    """Copies of the tools that always use the logged-in customer's phone and name, whatever the model passed.
    Built per turn, so concurrent sessions never share an identity. Same name, docstring and signature
    (functools.wraps), so Gemini sees exactly the same tool declarations."""
    if not customer:
        return list(tools)
    bound = []
    for tool in tools:
        overrides = IDENTITY_ARGS.get(tool.__name__)
        if not overrides:
            bound.append(tool)
            continue

        def make(tool=tool, overrides=overrides):
            params = list(inspect.signature(tool).parameters)

            @functools.wraps(tool)
            def wrapper(*args, **kwargs):
                kwargs.update(zip(params, args))  # positional -> keyword
                for arg, key in overrides.items():
                    given = kwargs.get(arg)
                    if key == "phone" and given and db.valid_phone(given) != customer["phone"]:
                        _log(f"{tool.__name__}: ignored model-supplied phone, using the session phone")
                    kwargs[arg] = customer[key]
                return tool(**kwargs)
            return wrapper
        bound.append(make())
    return bound


NO_REPLY_SENT = "(no reply sent)"
# Tools that write an enquiry row; their results carry "enquiry_id" and "action".
ENQUIRY_TOOLS = ("save_enquiry", "request_owner_action")


class TurnLog:
    """Per customer message: the enquiries tools wrote, so the final reply can be stored on them afterwards."""

    def __init__(self):
        self.touched = {}  # enquiry_id -> True if created or changed during this turn (False: "unchanged" repeat)

    def record(self, result):
        if isinstance(result, dict) and result.get("saved") and result.get("enquiry_id"):
            changed = result.get("action") != "unchanged"
            self.touched[result["enquiry_id"]] = self.touched.get(result["enquiry_id"], False) or changed


def track_enquiry_tools(tools, turn):
    """Copies of the tools that record every enquiry save_enquiry / request_owner_action wrote this turn.
    functools.wraps keeps the name, docstring and signature, so Gemini sees the same declarations."""
    tracked = []
    for tool in tools:
        if tool.__name__ not in ENQUIRY_TOOLS:
            tracked.append(tool)
            continue

        def make(tool=tool):
            @functools.wraps(tool)
            def wrapper(*args, **kwargs):
                result = tool(*args, **kwargs)
                turn.record(result)
                return result
            return wrapper
        tracked.append(make())
    return tracked


def _store_bot_reply(turn, reply):
    """Write the final reply onto every enquiry touched this turn. Without a final reply (503s, fallbacks
    failed, an error), mark the rows created or changed this turn "(no reply sent)"; an unchanged repeat keeps
    the reply it already had. Never raises: a failure here must not stop the customer seeing the reply."""
    try:
        if reply:
            db.set_bot_reply(list(turn.touched), reply)
        else:
            db.set_bot_reply([i for i, changed in turn.touched.items() if changed], NO_REPLY_SENT)
    except Exception as e:
        _log(f"Could not store the bot reply on enquiries {list(turn.touched)}: {type(e).__name__}: {e}")


def generate_with_retry(client, contents, config, models=None, sleep=_sleep, counter=None):
    """Try each model in order. The first model gets the full retries: on 503 / UNAVAILABLE up to 3 retries
    (waits ~1s, 2s, 4s), on 429 ~5s, 10s, 20s (each wait follows the error just received). Each fallback model
    gets one quick retry (~2s) before moving on. Returns the response, or None if every model stayed busy.
    Other errors are raised. A retry re-runs the whole exchange, tool calls included, so every tool must be safe
    to repeat: save_enquiry is idempotent per phone + activity + date."""
    for index, model in enumerate(models or MODELS):
        is_primary = index == 0
        retries = MAX_RETRIES if is_primary else len(FALLBACK_WAITS_SECONDS)
        for attempt in range(retries + 1):
            try:
                if counter is not None:
                    counter.calls += 1
                return client.models.generate_content(model=model, contents=contents, config=config)
            except Exception as e:
                kind = _retry_kind(e)
                if kind is None:
                    raise
                _log(f"Gemini {model} attempt {attempt + 1} failed ({kind}): {type(e).__name__}: {e}")
                if attempt < retries:
                    wait = RETRY_WAITS_SECONDS[kind][attempt] if is_primary else FALLBACK_WAITS_SECONDS[attempt]
                    sleep(wait + random.uniform(0, 0.3))
        _log(f"Gemini {model}: still failing after {retries} retries; trying next model if any")
    return None


def get_reply(history, client=None, sleep=_sleep, customer=None):
    """Send the full chat history to Gemini and return the reply text. Never returns raw error text.
    customer: {"name", "phone"} of the logged-in customer (from session state). Their saved record is looked up
    here, in code, so the prompt already has their last request, and every tool uses this phone and name.
    Logs "model requests this turn: N" to the terminal for every customer message."""
    counter = RequestCounter()
    turn = TurnLog()
    response = None
    failed = False
    try:
        client = client or make_client(counter)
        contents = [
            types.Content(
                role="user" if m["role"] == "user" else "model",
                parts=[types.Part(text=m["content"])],
            )
            for m in history
        ]
        # Passing Python functions turns on automatic function calling: the SDK sends their
        # declarations, runs whichever the model asks for, and returns the model's final answer.
        # The prompt is rebuilt per call so "today" is always current.
        if customer:
            customer = {**customer, "record": db.get_customer(customer["phone"])}
        config = types.GenerateContentConfig(system_instruction=build_system_prompt(DATA, customer),
                                             tools=track_enquiry_tools(bind_tools_to_customer(TOOLS, customer), turn))
        response = generate_with_retry(client, contents, config, sleep=sleep, counter=counter)
    except Exception as e:
        _log(f"Chat error (not shown to customer): {type(e).__name__}: {e}")
        failed = True
    finally:
        _log(f"model requests this turn: {counter.total}")
        if response is not None:
            _log(f"  tools called this turn: {', '.join(_tools_used(response)) or 'none'}")
    reply = None
    if response is not None and not failed:
        try:
            reply = response.text
        except Exception as e:
            _log(f"Could not read the reply text: {type(e).__name__}: {e}")
    # The rows were saved during the tool calls, before this reply existed: store it on them now.
    _store_bot_reply(turn, reply)
    if reply:
        return reply
    return BUSY_MESSAGE if response is None and not failed else ERROR_MESSAGE
