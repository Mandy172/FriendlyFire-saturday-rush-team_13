"""Tables, allowed statuses and in-place migrations. Migrations never drop or delete anything."""
from __future__ import annotations

import re

from db.connection import transaction

# confirmed_by_data:  fits the slot per data + holds; holds group_size places until the owner acts.
# needs_owner / open: does not hold places.
# confirmed_by_owner: owner confirmed the booking; keeps its hold.
# released:           owner declined or customer withdrew; hold is 0.
# done:               owner has dealt with it; hold is left unchanged (a done booking still occupies places).
STATUSES = ("confirmed_by_data", "needs_owner", "open", "done", "confirmed_by_owner", "released")



# Statuses that close an enquiry: a new request for the same activity/date gets a new row.
CLOSED_STATUSES = ("done", "released")



# What a customer asked the owner to handle (request_owner_action).
REQUEST_KINDS = ("cancel", "refund", "weather", "medical", "exception", "question", "other")



# Who an enquiry is assigned to on the owner page.
ASSIGNEES = ("Unassigned", "Owner", "Desk staff", "Guide")



STATUS_CHECK = f"CHECK (status IN ({', '.join(repr(s) for s in STATUSES)}))"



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
    status        TEXT NOT NULL DEFAULT 'open' {STATUS_CHECK},
    owner_note    TEXT,
    hold          INTEGER NOT NULL DEFAULT 0,
    assigned_to   TEXT DEFAULT 'Unassigned',
    follow_up_note TEXT,
    request_kind  TEXT,
    previous_status TEXT,
    ages          TEXT,
    weights       TEXT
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
    updated_at      TEXT NOT NULL,
    tone_pref       TEXT
)
"""



# Tone the customer explicitly chose ("plain" = Straight answers, "fun" = Make it fun). NULL = never chosen.
TONE_PREFS = ("plain", "fun")



def _migrate_enquiries(conn):
    """Bring an existing enquiries table up to date in place. Never drops, recreates or deletes anything."""
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(enquiries)")}
    if "hold" not in columns:
        conn.execute("ALTER TABLE enquiries ADD COLUMN hold INTEGER NOT NULL DEFAULT 0")
        # Rows already saved as confirmed_by_data were promised places: make them hold those places.
        conn.execute("UPDATE enquiries SET hold = COALESCE(group_size, 0) WHERE status = 'confirmed_by_data'")
    # Existing rows get assigned_to 'Unassigned' from the column default; follow_up_note stays empty.
    if "assigned_to" not in columns:
        conn.execute("ALTER TABLE enquiries ADD COLUMN assigned_to TEXT DEFAULT 'Unassigned'")
    if "follow_up_note" not in columns:
        conn.execute("ALTER TABLE enquiries ADD COLUMN follow_up_note TEXT")
    if "request_kind" not in columns:
        conn.execute("ALTER TABLE enquiries ADD COLUMN request_kind TEXT")
    # Status an enquiry had before a cancel request, so "Keep booking" can put it back.
    if "previous_status" not in columns:
        conn.execute("ALTER TABLE enquiries ADD COLUMN previous_status TEXT")
    # Ages and weights the booking was checked with (JSON lists), for the owner's cards. NULL on older rows.
    for column in ("ages", "weights"):
        if column not in columns:
            conn.execute(f"ALTER TABLE enquiries ADD COLUMN {column} TEXT")

    # Older tables have a CHECK that only allows the first four statuses. ALTER TABLE cannot change a CHECK,
    # so update the stored table definition in place (SQLite's documented writable_schema procedure). This only
    # widens the allowed values; the data on disk is untouched.
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'enquiries'").fetchone()[0]
    match = re.search(r"CHECK \(status IN \([^)]*\)\)", sql)
    if match and match.group(0) != STATUS_CHECK:
        version = conn.execute("PRAGMA schema_version").fetchone()[0]
        conn.execute("PRAGMA writable_schema = ON")
        conn.execute(
            "UPDATE sqlite_master SET sql = ? WHERE type = 'table' AND name = 'enquiries'",
            (sql.replace(match.group(0), STATUS_CHECK),),
        )
        conn.execute(f"PRAGMA schema_version = {version + 1}")
        conn.execute("PRAGMA writable_schema = OFF")
        result = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise RuntimeError(f"Integrity check failed after migration: {result}")



def _migrate_customers(conn):
    """Add the nullable tone_pref column to an existing customers table. Rows are kept as they are (NULL)."""
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(customers)")}
    if "tone_pref" not in columns:
        conn.execute("ALTER TABLE customers ADD COLUMN tone_pref TEXT")



def init_db() -> None:
    """Create the tables if needed and migrate older ones in place."""
    with transaction() as conn:
        conn.execute(SCHEMA)
        conn.execute(CUSTOMERS_SCHEMA)
        _migrate_enquiries(conn)
        _migrate_customers(conn)
