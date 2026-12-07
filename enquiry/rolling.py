"""Rolling slot dates. The sample slots in data/resort.json have fixed dates; when the data is read they are moved
forward by whole weeks, so the earliest slot is the next upcoming Saturday or later. Weekdays, times, capacities and
booked counts stay the same, and the file itself is never changed. Dates only ever move forward.

"today" comes from today(): the PAWNA_TODAY setting (an ISO date, used by the tests and for demos) or the real date.
No Streamlit and no database here, so every reader of the data can use it."""
from __future__ import annotations

import copy
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable

import config

SATURDAY = 5  # date.weekday()


def today() -> date:
    """Today's date: PAWNA_TODAY if it is set (for tests and demos), else the real date."""
    fixed = os.environ.get("PAWNA_TODAY", "").strip()
    return date.fromisoformat(fixed) if fixed else datetime.now().date()


def shift_days(slot_dates: Iterable[date], on: date) -> int:
    """Days to add to every slot date (a multiple of 7, never negative) so the earliest is on or after the next
    upcoming Saturday (today, if today is a Saturday)."""
    dates = list(slot_dates)
    if not dates:
        return 0
    next_saturday = on + timedelta(days=(SATURDAY - on.weekday()) % 7)
    behind = (next_saturday - min(dates)).days
    return 0 if behind <= 0 else -(-behind // 7) * 7


def shift_date(iso: str | None, days: int) -> str | None:
    """An ISO date moved by days (None stays None)."""
    return None if not iso else (date.fromisoformat(iso) + timedelta(days=days)).isoformat()


def _slots(data: dict) -> list[dict]:
    return [s for a in data.get("activities", []) for s in a.get("slots", []) if s.get("date")]


def data_shift(data: dict, on: date | None = None) -> int:
    """The shift in days that roll_dates applies to this data today."""
    return shift_days([date.fromisoformat(s["date"]) for s in _slots(data)], on or today())


def roll_dates(data: dict, on: date | None = None) -> dict:
    """A copy of the operator data with every slot date moved by data_shift(). The input is not changed."""
    rolled = copy.deepcopy(data)
    days = data_shift(data, on)
    if days:
        for slot in _slots(rolled):
            slot["date"] = shift_date(slot["date"], days)
    return rolled


def read_raw(path: Path | str | None = None) -> dict:
    """The operator data exactly as stored in the file (fixed dates)."""
    with open(path or config.DATA_PATH, encoding="utf-8") as f:
        return json.load(f)


def read_operator_data(path: Path | str | None = None, on: date | None = None) -> dict:
    """The operator data with rolling slot dates."""
    return roll_dates(read_raw(path), on)
