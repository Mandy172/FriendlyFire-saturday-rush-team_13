"""Enquiries and slot holds: saving, availability, owner actions (confirm, release, cancel requests)."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from typing import Callable, Iterable, Sequence

from db.connection import _now, connect, transaction
from db.phones import normalize_phone
from db.schema import ASSIGNEES, CLOSED_STATUSES, REQUEST_KINDS, STATUSES

# ---------- enquiries ----------

def insert_enquiry(customer_name: str | None, phone: str | None, activity: str | None, date: str | None,
                   time: str | None, group_size: int | None, summary: str | None, promised: str | None, status: str,
                   owner_note: str | None = None, hold: int = 0, conn: sqlite3.Connection | None = None,
                   request_kind: str | None = None) -> int:
    """Save a new enquiry and return its id. Raises ValueError for an unknown status."""
    if status not in STATUSES:
        raise ValueError(f"Invalid status: {status}")
    assigned_to = "Owner" if status == "needs_owner" else "Unassigned"
    sql = """INSERT INTO enquiries
             (created_at, customer_name, phone, activity, date, time, group_size, summary, promised, status, owner_note,
              hold, assigned_to, request_kind)
             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"""
    params = (_now(), customer_name, normalize_phone(phone), activity, date, time,
              group_size, summary, promised, status, owner_note, hold, assigned_to, request_kind)
    if conn is not None:
        return conn.execute(sql, params).lastrowid
    with closing(connect()) as c:
        return c.execute(sql, params).lastrowid



def find_open_enquiry(phone: str, activity: str, date: str | None,
                      conn: sqlite3.Connection | None = None) -> dict | None:
    """The newest enquiry for this phone, activity and date that is not done or released."""
    sql = f"""SELECT * FROM enquiries
              WHERE phone = ? AND activity = ? AND date = ?
                AND status NOT IN ({', '.join('?' for _ in CLOSED_STATUSES)})
              ORDER BY created_at DESC, id DESC LIMIT 1"""
    params = (normalize_phone(phone), activity, date, *CLOSED_STATUSES)
    if conn is not None:
        row = conn.execute(sql, params).fetchone()
    else:
        with closing(connect()) as c:
            row = c.execute(sql, params).fetchone()
    return dict(row) if row else None



def update_enquiry(enquiry_id: int, customer_name: str | None, time: str | None, group_size: int | None,
                   summary: str | None, promised: str | None, status: str, owner_note: str | None, hold: int = 0,
                   conn: sqlite3.Connection | None = None) -> None:
    """Update an existing enquiry in place (same row, same id)."""
    if status not in STATUSES:
        raise ValueError(f"Invalid status: {status}")
    sql = """UPDATE enquiries
             SET customer_name = ?, time = ?, group_size = ?, summary = ?, promised = ?, status = ?,
                 owner_note = ?, hold = ?
             WHERE id = ?"""
    params = (customer_name, time, group_size, summary, promised, status, owner_note, hold, enquiry_id)
    if conn is not None:
        conn.execute(sql, params)
    else:
        with closing(connect()) as c:
            c.execute(sql, params)



def get_held(activity: str, date: str, time: str, exclude_enquiry_id: int | None = None,
             conn: sqlite3.Connection | None = None) -> int:
    """Places held by enquiries for one slot, optionally ignoring one enquiry (a customer's own, when updating)."""
    sql = "SELECT COALESCE(SUM(hold), 0) FROM enquiries WHERE activity = ? AND date = ? AND time = ?"
    params = [activity, date, time]
    if exclude_enquiry_id is not None:
        sql += " AND id != ?"
        params.append(exclude_enquiry_id)
    if conn is not None:
        return conn.execute(sql, params).fetchone()[0]
    with closing(connect()) as c:
        return c.execute(sql, params).fetchone()[0]



def slot_availability(activity_id: str, slot: dict, exclude_enquiry_id: int | None = None,
                      conn: sqlite3.Connection | None = None) -> dict:
    """The one availability formula: remaining = (capacity - booked) - held, never below 0."""
    static_remaining = slot["capacity"] - slot["booked"]
    held = get_held(activity_id, slot["date"], slot["time"], exclude_enquiry_id, conn)
    remaining = max(static_remaining - held, 0)
    return {
        "capacity": slot["capacity"],
        "booked": slot["booked"],
        "held": held,
        "remaining": remaining,
        "is_full": remaining == 0,
    }



def list_enquiries(statuses: Iterable[str] | None = None) -> list[dict]:
    """All enquiries, newest first, optionally only those with the given statuses."""
    query = "SELECT * FROM enquiries"
    params = []
    if statuses:
        query += f" WHERE status IN ({', '.join('?' for _ in statuses)})"
        params = list(statuses)
    query += " ORDER BY created_at DESC, id DESC"
    with closing(connect()) as conn:
        return [dict(r) for r in conn.execute(query, params)]



def set_people(enquiry_id: int, ages: Sequence[float] | None, weights: Sequence[float] | None) -> None:
    """Record the ages and weights a saved enquiry was checked with (display only for the owner). Does not touch
    status, hold or any booking field."""
    def as_json(values):
        values = [v for v in (values or []) if isinstance(v, (int, float))]
        return json.dumps(values) if values else None
    with closing(connect()) as conn:
        conn.execute("UPDATE enquiries SET ages = ?, weights = ? WHERE id = ?",
                     (as_json(ages), as_json(weights), enquiry_id))
        conn.commit()



def people_of(row: dict) -> tuple[list, list]:
    """(ages, weights) lists from an enquiry row; empty lists when not recorded."""
    def parse(text):
        try:
            values = json.loads(text) if text else []
        except (TypeError, ValueError):
            return []
        return values if isinstance(values, list) else []
    return parse(row.get("ages")), parse(row.get("weights"))



def mark_done(enquiry_id: int) -> None:
    """Owner has dealt with it. Hold is deliberately left as it is: a done booking still occupies its places."""
    with closing(connect()) as conn:
        conn.execute("UPDATE enquiries SET status = 'done' WHERE id = ?", (enquiry_id,))



def assign_enquiry(enquiry_id: int, assigned_to: str, follow_up_note: str | None) -> None:
    """Owner page: set who handles an enquiry and a short follow-up note (blank note clears it)."""
    if assigned_to not in ASSIGNEES:
        raise ValueError(f"Invalid assignee: {assigned_to}")
    note = (follow_up_note or "").strip() or None
    with closing(connect()) as conn:
        conn.execute("UPDATE enquiries SET assigned_to = ?, follow_up_note = ? WHERE id = ?",
                     (assigned_to, note, enquiry_id))



def open_counts_by_assignee() -> dict[str, int]:
    """Number of open enquiries (status not done/released) per assignee, every assignee listed."""
    placeholders = ", ".join("?" for _ in CLOSED_STATUSES)
    with closing(connect()) as conn:
        rows = conn.execute(
            f"""SELECT COALESCE(assigned_to, 'Unassigned') AS who, COUNT(*) AS n FROM enquiries
                WHERE status NOT IN ({placeholders}) GROUP BY who""", CLOSED_STATUSES).fetchall()
    counts = {name: 0 for name in ASSIGNEES}
    for r in rows:
        counts[r["who"]] = counts.get(r["who"], 0) + r["n"]
    return counts



def _places(n):
    return f"{n} place{'' if n == 1 else 's'}"



def confirm_by_owner(enquiry_id: int, find_slot: Callable[[str, str, str], dict | None]) -> dict:
    """Owner confirmed the booking.

    find_slot(activity, date, time) returns the slot dict from the resort data, or None.
    - Enquiry already holding places: keeps its hold.
    - Enquiry holding 0 places (needs_owner / open) for a known slot: takes hold = group_size, but only if the
      group fits the slot's remaining places. Check and write happen in one BEGIN IMMEDIATE transaction, so a
      chat saving into the same slot at the same moment cannot take the same places.
      If it does not fit, nothing changes and confirmed is False.
    - No matching slot: confirmed with hold 0 (there is nothing to hold).
    Returns {"confirmed": bool, "hold": int, "remaining": int | None, "message": str}.
    """
    with transaction() as conn:
        row = conn.execute("SELECT * FROM enquiries WHERE id = ?", (enquiry_id,)).fetchone()
        if row is None:
            return {"confirmed": False, "hold": 0, "remaining": None, "message": f"Enquiry #{enquiry_id} not found."}
        hold = row["hold"]
        slot = find_slot(row["activity"], row["date"], row["time"]) if hold == 0 else None
        remaining = None
        if slot is not None and (row["group_size"] or 0) >= 1:
            remaining = slot_availability(row["activity"], slot, exclude_enquiry_id=row["id"], conn=conn)["remaining"]
            if row["group_size"] > remaining:
                return {"confirmed": False, "hold": 0, "remaining": remaining,
                        "message": f"Only {_places(remaining)} left, release another hold first."}
            hold = row["group_size"]
        conn.execute("UPDATE enquiries SET status = 'confirmed_by_owner', hold = ? WHERE id = ?", (hold, enquiry_id))
    return {"confirmed": True, "hold": hold, "remaining": remaining,
            "message": f"Booking confirmed, holding {_places(hold)}."}



def release(enquiry_id: int) -> None:
    """Owner declined or customer withdrew: free the places."""
    with closing(connect()) as conn:
        conn.execute("UPDATE enquiries SET status = 'released', hold = 0 WHERE id = ?", (enquiry_id,))



def set_bot_reply(enquiry_ids: Iterable[int], text: str) -> None:
    """Store what the customer was actually told ("Bot said:" on the owner screen) on these enquiries, in one
    transaction. Called after the model's final reply exists, which is after the tools saved the rows."""
    ids = sorted(set(enquiry_ids))
    if not ids:
        return
    with transaction() as conn:
        conn.executemany("UPDATE enquiries SET promised = ? WHERE id = ?", [(text, i) for i in ids])



# ---------- owner requests (cancel, refund, weather, ...) ----------

def _append_note(note, line):
    return f"{note}\n{line}" if note else line



def request_owner_action(name: str, phone: str, kind: str, summary: str) -> tuple[str, int, int]:
    """Record something only the owner can handle. Phone must already be valid (the caller checks).
    cancel + an open enquiry holding places: that enquiry becomes needs_owner with request_kind 'cancel' and keeps
    its hold until the owner decides. Anything else: a new needs_owner row (activity 'general', hold 0).
    An identical repeat (same phone, kind, summary) changes nothing. Returns (action, enquiry_id, hold)."""
    if kind not in REQUEST_KINDS:
        raise ValueError(f"Invalid request kind: {kind}")
    phone = normalize_phone(phone)
    summary = (summary or "").strip()
    closed = ", ".join("?" for _ in CLOSED_STATUSES)
    with transaction() as conn:
        if kind == "cancel":
            held = conn.execute(
                f"""SELECT * FROM enquiries WHERE phone = ? AND hold > 0 AND status NOT IN ({closed})
                    ORDER BY created_at DESC, id DESC LIMIT 1""", (phone, *CLOSED_STATUSES)).fetchone()
            if held is not None:
                line = f"cancel requested: {summary}"
                pending = held["status"] == "needs_owner" and held["request_kind"] == "cancel"
                if pending and line in (held["owner_note"] or "").split("\n"):
                    return "unchanged", held["id"], held["hold"]
                previous = held["previous_status"] if pending else held["status"]
                note = held["owner_note"]
                if line not in (note or "").split("\n"):
                    note = _append_note(note, line)
                conn.execute(
                    """UPDATE enquiries SET status = 'needs_owner', request_kind = 'cancel', previous_status = ?,
                       owner_note = ? WHERE id = ?""", (previous, note, held["id"]))
                return "cancel_requested", held["id"], held["hold"]
        same = conn.execute(
            f"""SELECT id FROM enquiries WHERE phone = ? AND request_kind = ? AND summary = ?
                AND status NOT IN ({closed}) ORDER BY id DESC LIMIT 1""",
            (phone, kind, summary, *CLOSED_STATUSES)).fetchone()
        if same is not None:
            return "unchanged", same["id"], 0
        enquiry_id = insert_enquiry(name, phone, "general", "", "", None, summary, "", "needs_owner",
                                    hold=0, conn=conn, request_kind=kind)
        return "created", enquiry_id, 0



def approve_cancellation(enquiry_id: int) -> None:
    """Owner approves a cancel request: free the places."""
    with transaction() as conn:
        row = conn.execute("SELECT owner_note FROM enquiries WHERE id = ?", (enquiry_id,)).fetchone()
        conn.execute("UPDATE enquiries SET status = 'released', hold = 0, owner_note = ? WHERE id = ?",
                     (_append_note(row["owner_note"], "owner approved the cancellation"), enquiry_id))



def keep_booking(enquiry_id: int) -> None:
    """Owner declines a cancel request: back to the status before the request; the hold was never touched."""
    with transaction() as conn:
        row = conn.execute("SELECT owner_note, previous_status FROM enquiries WHERE id = ?", (enquiry_id,)).fetchone()
        previous = row["previous_status"] if row["previous_status"] in STATUSES else "confirmed_by_data"
        conn.execute("UPDATE enquiries SET status = ?, owner_note = ? WHERE id = ?",
                     (previous, _append_note(row["owner_note"], "owner kept the booking"), enquiry_id))
