"""Returning customers: name, last booking, notes and tone preference."""
from __future__ import annotations

from contextlib import closing

from db.connection import _now, connect
from db.phones import normalize_phone
from db.schema import TONE_PREFS

# ---------- customers ----------

def get_customer(phone: str) -> dict | None:
    """The saved customer for this number, or None."""
    with closing(connect()) as conn:
        row = conn.execute("SELECT * FROM customers WHERE phone = ?", (normalize_phone(phone),)).fetchone()
        return dict(row) if row else None



def upsert_customer(phone: str, name: str, last_activity: str | None, last_date: str | None,
                    last_group_size: int | None, notes: str | None) -> dict | None:
    """Insert or overwrite the single row for this phone."""
    key = normalize_phone(phone)
    if not key:
        raise ValueError("A phone number is required.")
    with closing(connect()) as conn:
        conn.execute(
            """INSERT INTO customers (phone, name, last_activity, last_date, last_group_size, notes, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(phone) DO UPDATE SET
                   name = excluded.name,
                   last_activity = excluded.last_activity,
                   last_date = excluded.last_date,
                   last_group_size = excluded.last_group_size,
                   notes = excluded.notes,
                   updated_at = excluded.updated_at""",
            (key, name, last_activity, last_date, last_group_size, notes, _now()),
        )
    return get_customer(key)



def list_customers() -> list[dict]:
    """Every saved customer, most recently updated first."""
    with closing(connect()) as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM customers ORDER BY updated_at DESC")]



def set_tone_pref(phone: str, pref: str | None) -> None:
    """Save an EXPLICIT tone choice: the customer picked Straight answers / Make it fun, or asked for plain answers
    in chat. Never call this with an inferred tone. Only this column changes; a missing row is created."""
    if pref not in TONE_PREFS:
        raise ValueError(f"Invalid tone preference: {pref}")
    key = normalize_phone(phone)
    if not key:
        raise ValueError("A phone number is required.")
    with closing(connect()) as conn:
        conn.execute(
            """INSERT INTO customers (phone, tone_pref, updated_at) VALUES (?, ?, ?)
               ON CONFLICT(phone) DO UPDATE SET tone_pref = excluded.tone_pref""",
            (key, pref, _now()),
        )



def get_tone_pref(phone: str) -> str | None:
    """The saved tone choice ("plain" / "fun"), or None."""
    record = get_customer(phone)
    pref = (record or {}).get("tone_pref")
    return pref if pref in TONE_PREFS else None
