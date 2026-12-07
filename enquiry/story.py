"""Squad Story requests: when to offer it and which plan it is built from."""
from __future__ import annotations

import re
from typing import Sequence

import db
from enquiry.data import _find_activity
from enquiry.facts import budget_from_messages

# ---------- Squad Story requests: answered in code, never by the model ----------

# "squad story", "make my squad story", "Squad story?", "story card", "trip story", "share card", "make my card",
# "my story" and common typos of "squad story". Case-insensitive.
STORY_INTENT_RE = re.compile(
    r"\b(?:s+q+u*a+d+|sqaud|suqad|squda)\s*-?\s*(?:story|stroy|sotry|storey|stoy|stry|storie)\b"
    r"|\bmake\s+my\s+(?:squad\s+)?(?:story|card)\b|\bmy\s+story\b|\bstory\s*card\b|\btrip\s+story\b"
    r"|\bshare\s*card\b", re.I)



STORY_REQUEST_MAX_WORDS = 8  # a longer message is a real question that happens to mention a story: the model answers



STORY_SHOWN = "Here's your Squad Story."



STORY_ASK_GROUP = "Tell me the activity, date and how many of you, and I'll make your story."



STORY_NO_SOURCE = ("Book or plan something first, then I can make your Squad Story. "
                   "Try: Rafting on 13 Dec for 4 people.")



STORY_STATUSES = ("confirmed_by_data", "confirmed_by_owner")  # holding, or confirmed by the owner



def is_story_request(text: str) -> bool:
    """True for a short message asking for the Squad Story (checked in code before any model call)."""
    text = (text or "").strip()
    return bool(text) and len(text.split()) <= STORY_REQUEST_MAX_WORDS and STORY_INTENT_RE.search(text) is not None



def model_history(history: list[dict]) -> list[dict]:
    """The chat without Squad Story turns (marked "local"): those are answered in code and never sent to the model,
    the reply guard or the tone dial."""
    return [m for m in history if not m.get("local")]



def booking_story_source(phone: str) -> dict | None:
    """The customer's newest enquiry that is holding places or confirmed by the owner (never released, done,
    cancel-requested or sent to the owner), as story plan values. Read only. None if there is none."""
    key = db.normalize_phone(phone)
    if not key:
        return None
    for row in db.list_enquiries(STORY_STATUSES):  # newest first
        if row["phone"] == key and _find_activity(row["activity"]):
            return {"activity_ids": [row["activity"]], "people": row["group_size"] or None, "date": row["date"] or None,
                    "time": row["time"] or None, "held": row["hold"] or 0, "budget": None, "status": row["status"]}
    return None



def story_source(phone: str, session_plan: dict | None = None,
                 customer_messages: Sequence[str] = ()) -> dict | None:
    """Where the story comes from: the newest holding / owner-confirmed enquiry for this phone, else the last plan or
    held booking stored for this chat. A budget the customer stated in this chat is added for the "under budget"
    line. None if there is neither."""
    source = booking_story_source(phone) or (dict(session_plan) if session_plan else None)
    if source and source.get("budget") is None:
        source["budget"] = budget_from_messages(customer_messages)
    return source



def story_reply(source: dict | None) -> tuple[str, dict | None]:
    """(reply text, plan or None) for a Squad Story request, written in code."""
    if not source:
        return STORY_NO_SOURCE, None
    if not source.get("people"):
        return STORY_ASK_GROUP, None
    return STORY_SHOWN, source
