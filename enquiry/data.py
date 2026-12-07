"""Operator data (data/resort.json, read only, cached, with rolling slot dates) and date helpers."""
from __future__ import annotations

from datetime import date

import streamlit as st

import config
import db
from enquiry import rolling


def _today():
    """The single source of 'today' for the prompt and all date labels (PAWNA_TODAY in tests and demos)."""
    return rolling.today()



def date_info(iso_date: str) -> dict | None:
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



DATA_PATH = config.DATA_PATH



@st.cache_data(show_spinner=False)
def _load_for(day: str, path: str) -> dict:
    """The operator data with slot dates rolled for this day (cached per day, so it rolls on by itself)."""
    return rolling.read_operator_data(path, date.fromisoformat(day))


def load_data() -> dict:
    """The operator data from data/resort.json (read only), with rolling slot dates: the earliest slot is the next
    upcoming Saturday or later, and the weekly pattern is unchanged (enquiry/rolling.py)."""
    return _load_for(_today().isoformat(), str(DATA_PATH))



DATA = load_data()


def refresh_dates() -> None:
    """Bring DATA's slot dates up to today, in place (every module shares this one DATA object). Called at the start
    of each chat turn, so a server that runs for days keeps offering upcoming slots. Only dates change."""
    fresh = load_data()
    for activity, new in zip(DATA["activities"], fresh["activities"], strict=False):
        for slot, new_slot in zip(activity.get("slots", []), new.get("slots", []), strict=False):
            slot["date"] = new_slot["date"]



db.init_db()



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
