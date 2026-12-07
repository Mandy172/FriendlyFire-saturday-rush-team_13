"""The tools Gemini can call: slots, saving enquiries with holds, customer memory and owner requests."""
from datetime import datetime, timedelta
from typing import Optional

import db
from enquiry.data import _find_activity, _today, _unknown_activity, date_info
from enquiry.rules import _evaluate_rules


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
