"""The trip plan a story is built from (data only, no drawing), labels and squad-name cleaning."""
from __future__ import annotations

import functools
import json
import re
from datetime import date as _date
from pathlib import Path
from typing import Iterable, Sequence

from enquiry import rolling

ROOT = Path(__file__).resolve().parent.parent  # the repo root (this file is in squad/)



RESORT_PATH = ROOT / "data" / "resort.json"



VIBES_PATH = ROOT / "data" / "vibes.json"



FONT_DIR = ROOT / "assets" / "fonts"



PHOTO_DIR = ROOT / "assets" / "photos"



FONT_FILES = {"bold": "Poppins-Bold.ttf", "medium": "Poppins-Medium.ttf"}



CREAM, INK, RED, YELLOW, WHITE = "#FEF4DB", "#131313", "#EA4839", "#F4B300", "#FFFFFF"



W, H = 1080, 1920



# The app's cards use a 6px hard shadow at phone size. A story slide is shown about 3x smaller than it is drawn
# (1080 px wide on a ~360 px screen), so 18 px here looks like 6 px there. Same for borders (6 px -> 2 px).
SHADOW, BORDER, RADIUS = 18, 6, 42



FOOTER = "Made by Team Friendly Fire"



DEFAULT_SQUAD = "Your squad"



SQUAD_MAX = 24



SLIDE_COUNT = 5



NOT_BOOKED = "Not booked yet. The owner confirms."



OWNER_CONFIRMED = "Confirmed by the owner"



def booking_note(plan: dict | None) -> str:
    """The booking line on the story: owner-confirmed bookings say so, everything else is not booked yet."""
    return OWNER_CONFIRMED if (plan or {}).get("status") == "confirmed_by_owner" else NOT_BOOKED



# ---------- data ----------

@functools.lru_cache(maxsize=16)
def _read(path: str, mtime: float) -> str:
    """File text, cached per path and modification time (an edited file is read again)."""
    with open(path, encoding="utf-8") as f:
        return f.read()


def _load(path):
    """Parsed JSON from a data file. The text is cached; each call gets its own fresh object, so a caller can never
    change what the next caller sees."""
    return json.loads(_read(str(path), Path(path).stat().st_mtime))



def resort() -> dict:
    """The operator data (data/resort.json), with the same rolling slot dates as the chat (enquiry/rolling.py)."""
    return rolling.roll_dates(_load(RESORT_PATH))



def vibes() -> dict:
    """Vibe labels per activity category."""
    return _load(VIBES_PATH)



def short_name(name: str) -> str:
    """'Lakeside Camping (per night, tent for 4)' -> 'Lakeside Camping'."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", name).strip() or name



def money(n: float) -> str:
    """Rupees with thousands separators, e.g. Rs 3,600."""
    return f"Rs {int(n):,}"



def nice_date(iso: str | None) -> str:
    """'2026-12-12' -> 'Saturday 12 Dec 2026'; empty when there is no date."""
    try:
        d = _date.fromisoformat(iso)
    except (TypeError, ValueError):
        return None
    return f"{d:%A} {d.day} {d:%b %Y}"



def build_plan(activity_ids: Sequence[str], people: int | None, date: str | None = None, time: str | None = None,
               held: int = 0, budget: int | None = None, data: dict | None = None,
               status: str | None = None) -> dict | None:
    """Every number on the slides, computed here from resort.json. Unknown activity ids are dropped.
    Returns None if no known activity is left."""
    data = data or resort()
    by_id = {a["id"]: a for a in data["activities"]}
    ids = [i for i in dict.fromkeys(activity_ids or []) if i in by_id]
    if not ids:
        return None
    people = max(int(people or 1), 1)
    per_person = sum(by_id[i]["price_per_person_inr"] for i in ids)
    total = per_person * people
    budget = int(budget) if budget else None
    return {
        "activity_ids": ids,
        "activity_names": [short_name(by_id[i]["name"]) for i in ids],
        "main_id": ids[0],
        "main_name": short_name(by_id[ids[0]]["name"]),
        "main_price": by_id[ids[0]]["price_per_person_inr"],
        "duration_minutes": by_id[ids[0]]["duration_minutes"],
        "people": people,
        "date": date or None,
        "time": time or None,
        "held": max(int(held or 0), 0),
        "per_person": per_person,
        "total": total,
        "budget": budget,
        "under_budget": budget - total if budget and budget >= total else None,
        "over_budget": total - budget if budget and budget < total else None,
        "operator": data["operator"]["name"],
        "status": status if status in ("confirmed_by_data", "confirmed_by_owner") else None,
    }



def vibe_for(activity_ids: Sequence[str], vibe_data: dict | None = None) -> tuple[str, str, int]:
    """(label, category, thrill 0-100) from data/vibes.json. More than one category is "mixed"."""
    v = vibe_data or vibes()
    known = [v["activities"][i] for i in activity_ids if i in v["activities"]]
    categories = {k["category"] for k in known}
    category = categories.pop() if len(categories) == 1 else "mixed"
    thrill = round(sum(k["thrill"] for k in known) / len(known)) if known else 50
    return v["labels"][category], category, thrill



# ---------- squad name ----------

_ALLOWED = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,!?'-&():")



def sanitize_squad_name(text: str | None, banned_words: Iterable[str] = ()) -> str:
    """Trimmed, at most 24 characters, letters, digits, spaces and basic punctuation only, no line breaks, no
    markup. Phone-like digit runs (5+ digits) and the given words (the customer's name) are removed.
    Falls back to "Your squad"."""
    s = str(text or "")
    s = re.sub(r"<[^>]*>", " ", s)                 # markup tags
    s = re.sub(r"[\r\n\t\v\f  ]+", " ", s)  # line breaks
    s = "".join(ch for ch in s if ch in _ALLOWED)
    s = re.sub(r"(?:\d[\s\-().]*){5,}", " ", s)    # phone-like numbers
    for word in banned_words or ():
        word = re.sub(r"[^A-Za-z0-9]", "", str(word or ""))
        if len(word) >= 2:
            s = re.sub(rf"\b{re.escape(word)}\b('s)?", " ", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" .,-:&'")
    s = s[:SQUAD_MAX].strip(" .,-:&'")
    return s or DEFAULT_SQUAD
