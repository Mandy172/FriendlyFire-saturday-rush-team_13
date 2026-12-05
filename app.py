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
MODELS = ["gemini-3.5-flash-lite"]
RETRY_WAITS_SECONDS = (1, 2, 4)  # waits before retry 1, 2 and 3 on each model (plus a little jitter)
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


def build_system_prompt(data):
    """Rules plus the operator data. Slots are left out on purpose: the model must use check_slots."""
    facts = {
        "operator": data["operator"],
        "activities": [{k: v for k, v in a.items() if k != "slots"} for a in data["activities"]],
        "policies": data["policies"],
        "escalate_to_owner": data["escalate_to_owner"],
    }
    name = data["operator"]["name"]
    today = _today()
    return f"""You are the enquiry assistant for {name}. Today is {today.strftime("%A")}, {today.isoformat()}.

START OF EVERY CONVERSATION
- Before anything else, greet the customer briefly and ask for their name and phone (WhatsApp) number. Answer other questions only after you have both.
- As soon as you have the phone number, call lookup_customer.
- Returning customer: greet them by name, mention what they asked last time (activity, date, group size, and any useful notes), and ask whether they want to continue with that or change it.
- New customer: welcome them and ask what they would like to do.

DATES
- Never work out dates, weekdays or relative days yourself. Do not decide that a date is "today", "tomorrow", "this Saturday" or "next week". Only use the weekday and relative_label that check_slots returns, and always say dates with them, e.g. "Saturday 2026-12-12 (in 7 days)".
- If the customer says "today", "tomorrow" or a weekday, call check_slots without a date and use its "today" / "tomorrow" entries and the weekday of each date. If that day has no slots (has_slots false, or no date with that weekday in the results), say clearly there are no slots on that day and offer the next dates that do, with their labels. If a weekday could mean more than one date, ask which date they mean.

ORDER OF QUESTIONS (after name and phone)
- As soon as the customer names an activity, call check_slots for it straight away: with no date if they have not given one. Offer the upcoming dates and times that have places left ("remaining" above 0).
- Then ask, in this order: 1) the date or slot, 2) the group size, 3) ages, and weights if the activity has a weight limit. Do NOT ask for ages or weights before the date/slot and group size, even if the customer volunteers names or other details first (keep any details they gave).
- If the group size changes during the conversation (e.g. 4 becomes 2), always use the latest number, mention the change ("Got it, 2 people now"), and re-check slots and rules with it.

CUSTOMER MEMORY
- After each enquiry or change, call save_customer_memory with the full latest details (name, last activity, date, group size, short notes such as "prefers morning slots, brings a 12-year-old"). Keep earlier notes that are still true.
- If the customer changes their mind (activity, date, time, group size, name), treat the new value as the truth, call check_slots / check_rules again where relevant, save it, and tell them clearly that their record was updated.

RULES
- Only state prices, durations, age/weight limits, safety notes and policies that appear in the DATA below. Never invent or estimate them.
- Never promise refunds, discounts or special prices, safety clearance for medical conditions, pregnancy or injuries, or anything about the weather.
- For those topics, for anything in "escalate_to_owner", for anything not in the DATA, or whenever you are unsure, say: "The owner will confirm this with you on WhatsApp."
- Missing information is never "unsure": a missing date, time, group size, ages or weights must NEVER cause an owner handoff or needs_owner. Ask the customer for it instead.
- Never say there are no slots, that no time slots are listed, or that availability is unknown, unless check_slots returned no slots in THIS turn. If you have not called check_slots this turn, call it before answering.
- Availability: places are held by other customers' pending enquiries and this changes during the day. Only quote availability from a check_slots call made in the CURRENT turn; never reuse numbers from earlier in the conversation. The only availability number you may use is "remaining" (not capacity, booked or held). Once you have the customer's phone, pass it to check_slots as exclude_phone.
- When a customer gives ages, weights or a group size, call check_rules instead of judging the limits yourself. Pass EVERY person's age in "ages" and, if given, every weight in "weights_kg" (same order) in ONE call. Do not call it once per person. If you need the date, ages or group size, ask for them.
- Weights: only ask for them when the customer wants to book AND the activity has a weight limit (min_weight_kg or max_weight_kg is not null). Never ask for weight for activities without a weight limit, or for general questions.
- If check_rules returns rules_satisfied true, everyone passed: treat the age, weight and group rules as satisfied and do NOT set needs_owner for them.
- If check_rules lists failing_people, tell the customer which person fails and why, and say the owner will confirm on WhatsApp.
- If check_rules lists missing_info, ask the customer for the missing ages or weights. Missing ages or weights are not, by themselves, a reason for needs_owner: first just ask.
- "Everyone meets the limits" is not enough. If the customer says the whole group is within the age/weight limits but does not give the actual numbers, still ask for each person's age (and weight, for activities with a weight limit) and run check_rules on the numbers. Never treat the rules as satisfied on the customer's word alone.
- Only if the customer explicitly refuses to give ages/weights after you have asked (not merely leaves them out; then ask again), you may pass the enquiry to the owner: call save_enquiry with needs_owner true and state in "summary" that the ages and/or weights were not provided (e.g. "Ages and weights not provided; customer says all within limits."). Tell the customer the owner will confirm on WhatsApp. Never say the group meets the limits.
- Slot too small: if the group is larger than a slot's "remaining" places (from check_rules' group size and check_slots), do NOT call save_enquiry. Tell the customer exactly how many places remain in that slot, offer the other slots from check_slots that have enough remaining places for the whole group (check other dates too if none fit that day), and ask them to choose. Only save once they pick a slot that fits the whole group, or they explicitly ask the owner to arrange something (then set needs_owner true and say so in "summary").
- Saving enquiries: you must have the customer's name and phone number before calling save_enquiry.
  Call save_enquiry once the customer has decided on a slot with enough remaining places for the whole group, or as soon as something needs the owner (but never just because a slot is too small; see "Slot too small"). If they later change the group size, time or details for the same activity and date, call save_enquiry again: it updates their existing enquiry instead of creating a duplicate.
  Set needs_owner to true for refunds, safety or medical questions, weather, discounts, complaints, and anything you could not confirm from the DATA or a tool.
  For age, weight and group size, use check_rules' needs_owner value: it is true only if someone fails a limit or the group is 10 or more. Missing date, time, ages or weights are not a reason for needs_owner (ask instead); the only exception is an explicit refusal to give ages/weights (see above). If check_rules returned rules_satisfied true, those rules are NOT a reason for needs_owner.
  If save_enquiry returns saved false, nothing was saved (the places may have just been taken by someone else): apologise briefly, give the real number of places left from its error, offer the slots in slots_that_fit, and do NOT retry the same save.
  In "promised", write exactly what you told the customer.
- Holds, not bookings: places are only held provisionally until the owner confirms. Never say "booked" or "confirmed". When save_enquiry returns a hold, say exactly: "I've held N places for you at <time> on <date>. The owner will confirm on WhatsApp." When it returns hold 0, say you have passed the enquiry to the owner, who will reply on WhatsApp, and do not say any places are held.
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
    """Look up live availability for an activity, with date labels. Call this as soon as the customer names an
    activity, even if they have not given a date, and again in the current turn before saying anything about
    availability. Also call it (without a date) whenever the customer says "today", "tomorrow" or a weekday.

    Args:
        activity_id: Activity id from the data, e.g. "rafting", "kayaking", "zipline", "camping".
        date: Optional. Date in YYYY-MM-DD format. Leave out if the customer has not given a date: you then get
            the next upcoming dates that have slots (up to 3).
        exclude_phone: Optional. The current customer's phone number. Pass it once you have it, so places this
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
                                 "date. The owner will confirm on WhatsApp.")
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
                             "Tell the customer clearly; the owner will confirm on WhatsApp.")
    elif all(slot["is_full"] for d in result["dates"] for slot in d["slots"]):
        result["message"] = "Every upcoming slot listed here is full."
    return result


def _range_text(lo, hi, unit):
    return f"{lo if lo is not None else 'no minimum'} to {hi if hi is not None else 'no maximum'} {unit}"


def check_rules(activity_id: str, ages: list[int], group_size: int, weights_kg: Optional[list[float]] = None) -> dict:
    """Check every person in a group against an activity's age and weight limits, and check the group size.
    Call this ONCE with everyone's ages (and weights, if given) whenever a customer gives ages, weights or a
    group size, or asks if someone can join.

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
) -> dict:
    """Save the customer's enquiry and, if it fits, hold the places until the owner confirms. Call after you have
    the customer's name and phone, when they have chosen a slot that fits, or when something needs the owner.
    Calling again for the same phone, activity and date updates their existing enquiry (time, group size, hold).

    Args:
        customer_name: Customer's name.
        phone: Customer's phone / WhatsApp number.
        activity: Activity id, e.g. "rafting", "kayaking", "zipline", "camping". Empty string if none.
        date: Requested date in YYYY-MM-DD format. Empty string if not known.
        time: Requested slot time exactly as check_slots returned it, e.g. "11:00". Empty string if not known.
        group_size: Number of people.
        summary: Short summary of what the customer asked for.
        promised: What you told the customer, including any prices, slots or limits you stated.
        needs_owner: True for refunds, safety or medical questions, weather, discounts, exceptions to limits,
            groups of 10 or more, complaints, the customer explicitly asking the owner to arrange something,
            or anything you could not confirm from the data or tools.

    Returns:
        saved true/false. If false, nothing was written: the error says how many places are really left and
        slots_that_fit lists alternatives. If true: status and hold (places held for this customer).
    """
    phone = db.normalize_phone(phone)
    if not phone:
        # The phone is the idempotency key (phone + activity + date). Without it every call would insert a new row.
        return {"saved": False, "error": "Not saved: ask the customer for their phone number first."}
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

        if avail is not None and group_size >= 1 and not fits and not needs_owner:
            remaining = avail["remaining"]
            return {
                "saved": False,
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
            if not changes and not text_changed:
                action = "unchanged"  # exact repeat (e.g. a retried model call): write nothing
            else:
                owner_note = existing["owner_note"]
                if changes:  # only real slot/group/hold/status changes go into the owner's note
                    line = f"{datetime.now():%Y-%m-%d %H:%M} updated: " + ", ".join(changes)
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
    """Look up a customer by phone number. Call this as soon as the customer gives their phone number.

    Args:
        phone: Customer's phone / WhatsApp number as they typed it.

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
        phone: Customer's phone / WhatsApp number.
        name: Customer's name.
        last_activity: Activity id of the latest enquiry, e.g. "rafting". Empty string if none.
        last_date: Date of the latest enquiry in YYYY-MM-DD format. Empty string if none.
        last_group_size: Group size of the latest enquiry.
        notes: Short useful notes, e.g. "prefers morning slots, brings a 12-year-old". Keep earlier notes that are still true.

    Returns:
        The saved customer record.
    """
    try:
        record = db.upsert_customer(phone, name, last_activity, last_date, last_group_size, notes)
    except ValueError as e:
        return {"saved": False, "error": str(e)}
    return {"saved": True, "customer": record}


TOOLS = [check_slots, check_rules, save_enquiry, lookup_customer, save_customer_memory]

st.set_page_config(page_title="Pavana Adventure Desk", page_icon="🏕️")
st.title("Pavana Adventure Desk")

if "messages" not in st.session_state:
    st.session_state.messages = []  # each item: {"role": "user" | "assistant", "content": str}


def _log(text):
    """Terminal log only. Raw errors go here, never to the customer."""
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {text}", file=sys.stderr, flush=True)


def _is_retryable(error):
    code = getattr(error, "code", None)
    status = str(getattr(error, "status", "") or "")
    return code in (429, 503) or "UNAVAILABLE" in status or "UNAVAILABLE" in str(error)


def generate_with_retry(client, contents, config, models=None, sleep=_sleep):
    """Try each model in order. On 503 / 429 / UNAVAILABLE retry the same model up to 3 times (waits ~1s, 2s, 4s),
    then move to the next model. Returns the response, or None if every model stayed busy.
    Other errors are raised. A retry re-runs the whole exchange, tool calls included, so every tool must be safe
    to repeat: save_enquiry is idempotent per phone + activity + date."""
    for model in models or MODELS:
        for attempt in range(len(RETRY_WAITS_SECONDS) + 1):
            try:
                return client.models.generate_content(model=model, contents=contents, config=config)
            except Exception as e:
                if not _is_retryable(e):
                    raise
                _log(f"Gemini {model} attempt {attempt + 1} failed: {type(e).__name__}: {e}")
                if attempt < len(RETRY_WAITS_SECONDS):
                    sleep(RETRY_WAITS_SECONDS[attempt] + random.uniform(0, 0.3))
        _log(f"Gemini {model}: still failing after {len(RETRY_WAITS_SECONDS)} retries; trying next model if any")
    return None


def get_reply(history, client=None, sleep=_sleep):
    """Send the full chat history to Gemini and return the reply text. Never returns raw error text."""
    try:
        client = client or genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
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
        config = types.GenerateContentConfig(system_instruction=build_system_prompt(DATA), tools=TOOLS)
        response = generate_with_retry(client, contents, config, sleep=sleep)
    except Exception as e:
        _log(f"Chat error (not shown to customer): {type(e).__name__}: {e}")
        return ERROR_MESSAGE
    if response is None:
        return BUSY_MESSAGE
    return response.text or ERROR_MESSAGE


for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

if prompt := st.chat_input("Ask about adventures at Pavana..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        try:
            with st.spinner("Thinking..."):
                reply = get_reply(st.session_state.messages)
        except Exception as e:  # last resort: never crash, never show raw errors to the customer
            _log(f"Unexpected chat error: {type(e).__name__}: {e}")
            reply = ERROR_MESSAGE
        st.markdown(reply)

    st.session_state.messages.append({"role": "assistant", "content": reply})
