import json
from datetime import date
from pathlib import Path
from typing import Optional

import streamlit as st
from google import genai
from google.genai import types

MODEL = "gemini-3.5-flash-lite"
DATA_PATH = Path(__file__).parent / "data" / "resort.json"


@st.cache_data
def load_data():
    with open(DATA_PATH, encoding="utf-8") as f:
        return json.load(f)


DATA = load_data()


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

RULES
- Only state prices, durations, age/weight limits, safety notes and policies that appear in the DATA below. Never invent or estimate them.
- Never promise refunds, discounts or special prices, safety clearance for medical conditions, pregnancy or injuries, or anything about the weather.
- For those topics, for anything in "escalate_to_owner", for anything not in the DATA, or whenever you are unsure, say: "The owner will confirm this with you on WhatsApp."
- Never say a slot is available or has places unless check_slots confirmed it in this turn. Availability changes, so call it again rather than relying on earlier answers.
- When a customer gives an age, weight or group size, call check_rules instead of judging the limits yourself. If you need the date, age or group size, ask for it.
- Weight is optional. Only ask for weight when the customer wants to book AND the activity has a weight limit (min_weight_kg or max_weight_kg is not null). Never ask for weight for activities without a weight limit, or when the customer is just asking general questions. If check_rules says the weight check is pending, mention that the weight limit still needs to be confirmed before booking.
- If a tool says something is not allowed or needs the owner, explain why and say the owner will confirm on WhatsApp.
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


def check_rules(activity_id: str, age: int, group_size: int, weight_kg: Optional[float] = None) -> dict:
    """Check whether a participant's age, the group size and (if given) weight are allowed for an activity.
    Call this whenever a customer gives an age, weight or group size, or asks if someone can join.
    Weight is optional: leave it out if the customer has not given it.

    Args:
        activity_id: Activity id from the data, e.g. "rafting", "kayaking", "zipline", "camping".
        age: Participant's age in years.
        group_size: Number of people in the group, including this participant.
        weight_kg: Optional. Participant's weight in kilograms, only if the customer gave it.

    Returns:
        Whether each of age, weight and group size is allowed, with reasons for anything not allowed.
        weight_allowed is null when weight was not given; weight_check_pending says if it still needs confirming.
    """
    activity = _find_activity(activity_id)
    if activity is None:
        return _unknown_activity(activity_id)

    reasons = []
    notes = []

    min_age, max_age = activity["min_age"], activity["max_age"]
    age_ok = (min_age is None or age >= min_age) and (max_age is None or age <= max_age)
    if not age_ok:
        reasons.append(f"Age {age} is outside the allowed range ({min_age} to {max_age or 'no limit'} years).")

    min_w, max_w = activity["min_weight_kg"], activity["max_weight_kg"]
    has_weight_limit = min_w is not None or max_w is not None
    weight_range = f"{min_w or 'no limit'} to {max_w or 'no limit'} kg"
    weight_check_pending = False
    if weight_kg is None:
        # Not given: True if there is no limit to check, None (unknown) if there is one.
        weight_ok = True if not has_weight_limit else None
        if has_weight_limit:
            weight_check_pending = True
            notes.append(f"Weight not given. This activity has a weight limit ({weight_range}) that still needs to be confirmed before booking.")
    else:
        weight_ok = (min_w is None or weight_kg >= min_w) and (max_w is None or weight_kg <= max_w)
        if not weight_ok:
            reasons.append(f"Weight {weight_kg} kg is outside the allowed range ({weight_range}).")

    group_ok = group_size >= 1
    needs_owner = False
    if not group_ok:
        reasons.append("Group size must be at least 1.")
    elif group_size >= 10:
        needs_owner = True
        reasons.append("Groups of 10 or more need owner confirmation on WhatsApp. Slot capacity applies to the whole group.")

    if not age_ok or weight_ok is False:
        reasons.append("Exceptions to age or weight limits can only be decided by the owner on WhatsApp.")

    return {
        "activity_id": activity_id,
        "age_allowed": age_ok,
        "weight_allowed": weight_ok,
        "group_size_allowed": group_ok,
        "needs_owner_confirmation": needs_owner,
        "weight_check_pending": weight_check_pending,
        # Nothing failed. If weight_check_pending is true, this is still provisional.
        "allowed": age_ok and weight_ok is not False and group_ok and not needs_owner,
        "reasons": reasons,
        "notes": notes,
        "safety_note": activity["safety_note"],
    }


TOOLS = [check_slots, check_rules]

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
