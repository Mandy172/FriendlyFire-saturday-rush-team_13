"""SQLite storage for customer enquiries and customer memory, shared by the chat page and the owner page."""
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent / "enquiries.db"
BUSY_TIMEOUT_SECONDS = 5  # how long a writer waits for another writer's transaction before giving up

# confirmed_by_data:  fits the slot per data + holds; holds group_size places until the owner acts.
# needs_owner / open: does not hold places.
# confirmed_by_owner: owner confirmed the booking; keeps its hold.
# released:           owner declined or customer withdrew; hold is 0.
# done:               owner has dealt with it; hold is left unchanged (a done booking still occupies places).
STATUSES = ("confirmed_by_data", "needs_owner", "open", "done", "confirmed_by_owner", "released")
# Statuses that close an enquiry: a new request for the same activity/date gets a new row.
CLOSED_STATUSES = ("done", "released")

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
    hold          INTEGER NOT NULL DEFAULT 0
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
    """Autocommit connection (each statement commits on its own); use transaction() for multi-step writes."""
    conn = sqlite3.connect(DB_PATH, timeout=BUSY_TIMEOUT_SECONDS, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def transaction():
    """BEGIN IMMEDIATE: takes the write lock up front, so two writers cannot both read-then-write the same data.
    A second writer waits up to BUSY_TIMEOUT_SECONDS, then sees the first writer's committed result."""
    with closing(connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        else:
            conn.execute("COMMIT")


def _migrate_enquiries(conn):
    """Bring an existing enquiries table up to date in place. Never drops, recreates or deletes anything."""
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(enquiries)")}
    if "hold" not in columns:
        conn.execute("ALTER TABLE enquiries ADD COLUMN hold INTEGER NOT NULL DEFAULT 0")
        # Rows already saved as confirmed_by_data were promised places: make them hold those places.
        conn.execute("UPDATE enquiries SET hold = COALESCE(group_size, 0) WHERE status = 'confirmed_by_data'")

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


def init_db():
    with transaction() as conn:
        conn.execute(SCHEMA)
        conn.execute(CUSTOMERS_SCHEMA)
        _migrate_enquiries(conn)


# ---------- enquiries ----------

def insert_enquiry(customer_name, phone, activity, date, time, group_size, summary, promised, status,
                   owner_note=None, hold=0, conn=None):
    if status not in STATUSES:
        raise ValueError(f"Invalid status: {status}")
    sql = """INSERT INTO enquiries
             (created_at, customer_name, phone, activity, date, time, group_size, summary, promised, status, owner_note, hold)
             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"""
    params = (_now(), customer_name, normalize_phone(phone), activity, date, time,
              group_size, summary, promised, status, owner_note, hold)
    if conn is not None:
        return conn.execute(sql, params).lastrowid
    with closing(connect()) as c:
        return c.execute(sql, params).lastrowid


def find_open_enquiry(phone, activity, date, conn=None):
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


def update_enquiry(enquiry_id, customer_name, time, group_size, summary, promised, status, owner_note,
                   hold=0, conn=None):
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


def get_held(activity, date, time, exclude_enquiry_id=None, conn=None):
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


def slot_availability(activity_id, slot, exclude_enquiry_id=None, conn=None):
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


def list_enquiries(statuses=None):
    """All enquiries, newest first, optionally only those with the given statuses."""
    query = "SELECT * FROM enquiries"
    params = []
    if statuses:
        query += f" WHERE status IN ({', '.join('?' for _ in statuses)})"
        params = list(statuses)
    query += " ORDER BY created_at DESC, id DESC"
    with closing(connect()) as conn:
        return [dict(r) for r in conn.execute(query, params)]


def mark_done(enquiry_id):
    """Owner has dealt with it. Hold is deliberately left as it is: a done booking still occupies its places."""
    with closing(connect()) as conn:
        conn.execute("UPDATE enquiries SET status = 'done' WHERE id = ?", (enquiry_id,))


def _places(n):
    return f"{n} place{'' if n == 1 else 's'}"


def confirm_by_owner(enquiry_id, find_slot):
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


def release(enquiry_id):
    """Owner declined or customer withdrew: free the places."""
    with closing(connect()) as conn:
        conn.execute("UPDATE enquiries SET status = 'released', hold = 0 WHERE id = ?", (enquiry_id,))


# ---------- customers ----------

def get_customer(phone):
    with closing(connect()) as conn:
        row = conn.execute("SELECT * FROM customers WHERE phone = ?", (normalize_phone(phone),)).fetchone()
        return dict(row) if row else None


def upsert_customer(phone, name, last_activity, last_date, last_group_size, notes):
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


def list_customers():
    with closing(connect()) as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM customers ORDER BY updated_at DESC")]
