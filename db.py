"""SQLite storage for customer enquiries, shared by the chat page and the owner page."""
import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent / "enquiries.db"

# 'done' is set by the owner page when the owner has dealt with an enquiry.
STATUSES = ("confirmed_by_data", "needs_owner", "open", "done")

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS enquiries (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at    TEXT NOT NULL,
    customer_name TEXT,
    phone         TEXT,
    activity      TEXT,
    date          TEXT,
    time          TEXT,
    group_size    INTEGER,
    summary       TEXT,
    promised      TEXT,
    status        TEXT NOT NULL DEFAULT 'open' CHECK (status IN ({", ".join(f"'{s}'" for s in STATUSES)})),
    owner_note    TEXT
)
"""


CUSTOMERS_SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    phone           TEXT PRIMARY KEY,
    name            TEXT,
    last_activity   TEXT,
    last_date       TEXT,
    last_group_size INTEGER,
    notes           TEXT,
    updated_at      TEXT NOT NULL
)
"""


def _now():
    return datetime.now().isoformat(timespec="seconds")


def normalize_phone(phone):
    """One key per number: '+91 98765-43210', '098765 43210' and '9876543210' all become '9876543210'."""
    digits = "".join(ch for ch in str(phone or "") if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with connect() as conn:
        conn.execute(SCHEMA)
        conn.execute(CUSTOMERS_SCHEMA)


def get_customer(phone):
    with connect() as conn:
        row = conn.execute("SELECT * FROM customers WHERE phone = ?", (normalize_phone(phone),)).fetchone()
        return dict(row) if row else None


def upsert_customer(phone, name, last_activity, last_date, last_group_size, notes):
    """Insert or overwrite the single row for this phone."""
    key = normalize_phone(phone)
    if not key:
        raise ValueError("A phone number is required.")
    with connect() as conn:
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


def list_customers():
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM customers ORDER BY updated_at DESC")]


def insert_enquiry(customer_name, phone, activity, date, time, group_size, summary, promised, status, owner_note=None):
    if status not in STATUSES:
        raise ValueError(f"Invalid status: {status}")
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO enquiries
               (created_at, customer_name, phone, activity, date, time, group_size, summary, promised, status, owner_note)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (datetime.now().isoformat(timespec="seconds"), customer_name, phone, activity, date, time,
             group_size, summary, promised, status, owner_note),
        )
        return cur.lastrowid


def find_open_enquiry(phone, activity, date):
    """The newest enquiry for this phone, activity and date that the owner has not marked done."""
    with connect() as conn:
        row = conn.execute(
            """SELECT * FROM enquiries
               WHERE phone = ? AND activity = ? AND date = ? AND status != 'done'
               ORDER BY created_at DESC, id DESC LIMIT 1""",
            (normalize_phone(phone), activity, date),
        ).fetchone()
        return dict(row) if row else None


def update_enquiry(enquiry_id, customer_name, time, group_size, summary, promised, status, owner_note):
    with connect() as conn:
        conn.execute(
            """UPDATE enquiries
               SET customer_name = ?, time = ?, group_size = ?, summary = ?, promised = ?, status = ?, owner_note = ?
               WHERE id = ?""",
            (customer_name, time, group_size, summary, promised, status, owner_note, enquiry_id),
        )


def list_enquiries(statuses=None):
    """All enquiries, newest first, optionally only those with the given statuses."""
    query = "SELECT * FROM enquiries"
    params = []
    if statuses:
        query += f" WHERE status IN ({', '.join('?' for _ in statuses)})"
        params = list(statuses)
    query += " ORDER BY created_at DESC, id DESC"
    with connect() as conn:
        return [dict(r) for r in conn.execute(query, params)]


def mark_done(enquiry_id):
    with connect() as conn:
        conn.execute("UPDATE enquiries SET status = 'done' WHERE id = ?", (enquiry_id,))
