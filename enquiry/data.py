"""Operator data (data/resort.json, read only, cached) and date helpers."""
from __future__ import annotations

import json
from datetime import date, datetime

import streamlit as st

import config
import db


def _today():
    """The single source of 'today' for the prompt and all date labels (tests can replace it)."""
    return datetime.now().date()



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



@st.cache_data
def load_data() -> dict:
    """The operator data from data/resort.json (read only, cached by Streamlit)."""
    with open(DATA_PATH, encoding="utf-8") as f:
        return json.load(f)



DATA = load_data()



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
