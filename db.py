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


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with connect() as conn:
        conn.execute(SCHEMA)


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
