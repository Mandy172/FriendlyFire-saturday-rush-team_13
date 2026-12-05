import json
from datetime import date, datetime
from pathlib import Path
from typing import Optional

import streamlit as st
from google import genai
from google.genai import types

import db

MODEL = "gemini-3.5-flash-lite"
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
    return f"""You are the enquiry assistant for {name}. Today is {date.today().isoformat()}.

START OF EVERY CONVERSATION
- Before anything else, greet the customer briefly and ask for their name and phone (WhatsApp) number. Answer other questions only after you have both.
- As soon as you have the phone number, call lookup_customer.
- Returning customer: greet them by name, mention what they asked last time (activity, date, group size, and any useful notes), and ask whether they want to continue with that or change it.
- New customer: welcome them and ask what they would like to do.

CUSTOMER MEMORY
- After each enquiry or change, call save_customer_memory with the full latest details (name, last activity, date, group size, short notes such as "prefers morning slots, brings a 12-year-old"). Keep earlier notes that are still true.
- If the customer changes their mind (activity, date, time, group size, name), treat the new value as the truth, call check_slots / check_rules again where relevant, save it, and tell them clearly that their record was updated.

RULES
- Only state prices, durations, age/weight limits, safety notes and policies that appear in the DATA below. Never invent or estimate them.
- Never promise refunds, discounts or special prices, safety clearance for medical conditions, pregnancy or injuries, or anything about the weather.
- For those topics, for anything in "escalate_to_owner", for anything not in the DATA, or whenever you are unsure, say: "The owner will confirm this with you on WhatsApp."
- Never say a slot is available or has places unless check_slots confirmed it in this turn. Availability changes, so call it again rather than relying on earlier answers.
- When a customer gives ages, weights or a group size, call check_rules instead of judging the limits yourself. Pass EVERY person's age in "ages" and, if given, every weight in "weights_kg" (same order) in ONE call. Do not call it once per person. If you need the date, ages or group size, ask for them.
- Weights: only ask for them when the customer wants to book AND the activity has a weight limit (min_weight_kg or max_weight_kg is not null). Never ask for weight for activities without a weight limit, or for general questions.
- If check_rules returns rules_satisfied true, everyone passed: treat the age, weight and group rules as satisfied and do NOT set needs_owner for them.
- If check_rules lists failing_people, tell the customer which person fails and why, and say the owner will confirm on WhatsApp.
- If check_rules lists missing_info, ask the customer for the missing ages or weights. Missing ages or weights are not, by themselves, a reason for needs_owner: first just ask.
- "Everyone meets the limits" is not enough. If the customer says the whole group is within the age/weight limits but does not give the actual numbers, still ask for each person's age (and weight, for activities with a weight limit) and run check_rules on the numbers. Never treat the rules as satisfied on the customer's word alone.
- If the customer refuses or ignores the request for ages/weights (after you have asked), you may pass the enquiry to the owner: call save_enquiry with needs_owner true and state in "summary" that the ages and/or weights were not provided (e.g. "Ages and weights not provided; customer says all within limits."). Tell the customer the owner will confirm on WhatsApp. Never say the group meets the limits.
- Slot too small: if the group is larger than a slot's "remaining" places (from check_rules' group size and check_slots), do NOT call save_enquiry. Tell the customer exactly how many places remain in that slot, offer the other slots from check_slots that have enough remaining places for the whole group (check other dates too if none fit that day), and ask them to choose. Only save once they pick a slot that fits the whole group, or they explicitly ask the owner to arrange something (then set needs_owner true and say so in "summary").
- Saving enquiries: you must have the customer's name and phone number before calling save_enquiry.
  Call save_enquiry once the customer has decided on a slot with enough remaining places for the whole group, or as soon as something needs the owner (but never just because a slot is too small; see "Slot too small"). If they later change the group size, time or details for the same activity and date, call save_enquiry again: it updates their existing enquiry instead of creating a duplicate.
  Set needs_owner to true for refunds, safety or medical questions, weather, discounts, complaints, and anything you could not confirm from the DATA or a tool.
  For age, weight and group size, use check_rules' needs_owner value: it is true only if someone fails a limit or the group is 10 or more. Missing ages or weights are not a reason for needs_owner unless the customer refused or ignored your request for them (see above). If check_rules returned rules_satisfied true, those rules are NOT a reason for needs_owner.
  If save_enquiry returns saved false, nothing was saved: follow its error message and offer the slots it lists.
  In "promised", write exactly what you told the customer. After saving, clearly tell the customer you have passed their enquiry to the owner, who will reply on WhatsApp. Saving is not a confirmed booking; never say it is.
- Be short, friendly and clear. Prices are in INR.

DATA
{json.dumps(facts, indent=2, ensure_ascii=False)}
"""


SYSTEM_PROMPT = build_system_prompt(DATA)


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


def check_slots(activity_id: str, date: str) -> dict:
    """Look up bookable slots for one activity on one date. Call this before saying anything about
    availability, free places or timings for a specific day.

    Args:
        activity_id: Activity id from the data, e.g. "rafting", "kayaking", "zipline", "camping".
        date: Date in YYYY-MM-DD format.

    Returns:
        Each slot's time, capacity, booked count and remaining places (capacity minus booked).
    """
    activity = _find_activity(activity_id)
    if activity is None:
        return _unknown_activity(activity_id)
    slots = [
        {
            "slot_id": s["slot_id"],
            "time": s["time"],
            "capacity": s["capacity"],
            "booked": s["booked"],
            "remaining": max(s["capacity"] - s["booked"], 0),
            "full": s["booked"] >= s["capacity"],
        }
        for s in activity["slots"]
        if s["date"] == date
    ]
    result = {"activity_id": activity_id, "activity_name": activity["name"], "date": date, "slots": slots}
    if not slots:
        result["message"] = "No slots listed for this date. The owner will confirm on WhatsApp."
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
    activity = _find_activity(activity_id)
    if activity is None or not time:
        return None
    for slot in activity["slots"]:
        if slot["date"] == date and (slot["time"] == time or time in slot["time"]):
            return slot
    return None


def _status_from_data(activity_id, date, time, group_size):
    """'confirmed_by_data' only if the JSON shows that slot with enough places for the group, else 'open'."""
    slot = _find_slot(activity_id, date, time)
    if slot is None or group_size is None or group_size < 1:
        return "open"
    return "confirmed_by_data" if slot["capacity"] - slot["booked"] >= group_size else "open"


def _slots_that_fit(activity_id, group_size):
    """Every slot of this activity (any date) with enough remaining places for the whole group."""
    activity = _find_activity(activity_id)
    if activity is None:
        return []
    return [
        {"date": s["date"], "time": s["time"], "remaining": s["capacity"] - s["booked"]}
        for s in activity["slots"]
        if s["capacity"] - s["booked"] >= group_size
    ]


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
    """Save the customer's enquiry so the owner can follow up. Call this once per enquiry, after you have
    the customer's name and phone, when the customer has decided what they want or when something needs the owner.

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
            groups of 10 or more, complaints, or anything you could not confirm from the data or tools.

    Returns:
        The saved enquiry id and its status.
    """
    # Refuse to save a group that does not fit the chosen slot, unless the customer asked the owner to arrange it.
    slot = _find_slot(activity, date, time)
    if slot is not None and group_size and not needs_owner:
        remaining = max(slot["capacity"] - slot["booked"], 0)
        if group_size > remaining:
            return {
                "saved": False,
                "error": (
                    f"Not saved: the {slot['time']} slot on {date} has only {remaining} place(s) left, "
                    f"but the group is {group_size}. Tell the customer how many places remain and offer the other "
                    f"slots listed in slots_that_fit. Save only once they choose a slot that fits, or if they "
                    f"explicitly ask the owner to arrange it (then call again with needs_owner true)."
                ),
                "remaining": remaining,
                "slots_that_fit": _slots_that_fit(activity, group_size),
            }

    if needs_owner or (group_size or 0) >= 10:
        status = "needs_owner"
    else:
        status = _status_from_data(activity, date, time, group_size)
    phone = db.normalize_phone(phone)
    existing = db.find_open_enquiry(phone, activity, date) if phone else None
    if existing is None:
        enquiry_id = db.insert_enquiry(
            customer_name=customer_name, phone=phone, activity=activity, date=date, time=time,
            group_size=group_size, summary=summary, promised=promised, status=status,
        )
        return {
            "saved": True,
            "action": "created",
            "enquiry_id": enquiry_id,
            "status": status,
            "message": "Enquiry passed to the owner. Tell the customer clearly that the owner has it and will reply on WhatsApp.",
        }

    # Same phone, activity and date, not done yet: update that row instead of adding a duplicate.
    changes = []
    if existing["group_size"] != group_size:
        changes.append(f"group {existing['group_size']} -> {group_size}")
    if (existing["time"] or "") != (time or ""):
        changes.append(f"time {existing['time'] or '-'} -> {time or '-'}")
    if existing["status"] != status:
        changes.append(f"status {existing['status']} -> {status}")
    line = f"{datetime.now():%Y-%m-%d %H:%M} updated: " + (", ".join(changes) if changes else "details changed")
    owner_note = f"{existing['owner_note']}\n{line}" if existing["owner_note"] else line
    db.update_enquiry(
        existing["id"], customer_name=customer_name, time=time, group_size=group_size,
        summary=summary, promised=promised, status=status, owner_note=owner_note,
    )
    return {
        "saved": True,
        "action": "updated",
        "enquiry_id": existing["id"],
        "status": status,
        "changes": changes,
        "message": "Existing enquiry updated and passed to the owner. Tell the customer their record was updated and the owner will reply on WhatsApp.",
    }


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


def get_reply(history):
    """Send the full chat history to Gemini and return the reply text."""
    client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
    contents = [
        types.Content(
            role="user" if m["role"] == "user" else "model",
            parts=[types.Part(text=m["content"])],
        )
        for m in history
    ]
    response = client.models.generate_content(
        model=MODEL,
        contents=contents,
        # Passing Python functions turns on automatic function calling: the SDK sends their
        # declarations, runs whichever the model asks for, and returns the model's final answer.
        config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, tools=TOOLS),
    )
    return response.text or "(No response text returned.)"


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
        except Exception as e:  # show any secrets/API error as a chat reply instead of crashing
            reply = f"⚠️ Sorry, something went wrong: {type(e).__name__}: {e}"
        st.markdown(reply)

    st.session_state.messages.append({"role": "assistant", "content": reply})
