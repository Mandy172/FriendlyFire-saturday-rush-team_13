"""What a reply shows besides its text: the priced plan and the slot cards."""
from __future__ import annotations

import re
from typing import Sequence

from enquiry.data import _find_activity, date_info
from enquiry.facts import ISO_DATE_RE, PRICE_RE, _activities_in, budget_from_messages, chat_facts
from enquiry.turn import TurnLog


def _price_shown(reply, price):
    edge = r"(?<!\d)(?<!\d,)", r"(?!\d|,\d)"  # "Rs 900," is 900; "1,900" and "9000" are not
    return re.search(rf"{edge[0]}(?:{price:,}|{price}){edge[1]}", reply) is not None



def plan_from_reply(reply: str, turn: TurnLog, customer_messages: Sequence[str]) -> dict | None:
    """The plan behind a priced reply or a held booking, or None. Activity ids, people, date and budget only:
    every price and total is recomputed from resort.json by squad_story.build_plan, never taken from the model."""
    budget = budget_from_messages(customer_messages)
    ages, weights, size = chat_facts(customer_messages)
    if turn.held and _find_activity(turn.held["activity"]):
        held = turn.held
        return {"activity_ids": [held["activity"]], "people": held["group_size"] or held["hold"],
                "date": held["date"] or None, "time": held["time"] or None, "held": held["hold"], "budget": budget,
                "status": "confirmed_by_data"}
    if not PRICE_RE.search(reply or ""):
        return None
    ids = [a["id"] for a in _activities_in(reply) if _price_shown(reply, a["price_per_person_inr"])]
    if not ids or len(ids) > 2:
        return None  # no price, or a price list of the whole menu rather than a plan
    activity = _find_activity(ids[0])
    slot_dates = {s["date"] for s in activity["slots"]}
    plan_date = next((d for d in ISO_DATE_RE.findall(reply) if d in slot_dates), None)
    return {"activity_ids": ids, "people": size or len(ages) or None, "date": plan_date, "time": None,
            "held": 0, "budget": budget, "status": None}  # people None: group size not known yet



MAX_SLOT_CARDS = 6



def slot_cards(turn: TurnLog) -> list[dict]:
    """Slot cards for the page from this turn's check_slots results: activity name and price from resort.json,
    date, time and live places left. Read only; never more than MAX_SLOT_CARDS."""
    cards, seen = [], set()
    for result in turn.slot_lookups:
        activity = _find_activity(result.get("activity_id"))
        if activity is None:
            continue
        days = [result] if "slots" in result else result.get("dates") or []
        for day in days:
            for slot in day.get("slots") or []:
                key = (activity["id"], day.get("date"), slot["time"])
                if key in seen or len(cards) >= MAX_SLOT_CARDS:
                    continue
                seen.add(key)
                cards.append({"activity_id": activity["id"], "activity": activity["name"],
                              "price": activity["price_per_person_inr"], "date": day.get("date"),
                              "weekday": day.get("weekday") or date_info(day["date"])["weekday"],
                              "time": slot["time"], "remaining": slot["remaining"], "capacity": slot["capacity"]})
    return cards
