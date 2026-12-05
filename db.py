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
    previous_status TEXT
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


def valid_phone(phone):
    """The 10-digit number, or None. Spaces and dashes are removed, then one leading +91 or one leading 0;
    what is left must be exactly 10 digits. Anything else (11 digits, letters, brackets...) is invalid."""
    text = str(phone or "").replace(" ", "").replace("-", "")
    if text.startswith("+91"):
        text = text[3:]
    elif text.startswith("0"):
        text = text[1:]
    return text if len(text) == 10 and text.isascii() and text.isdigit() else None


def mask_phone(phone):
    """Display only: '9876543210' -> '98XXXXX210' (first 2 and last 3 digits). Saved data is never masked.
    Anything that is not a valid number is masked the same way on its own characters; empty stays empty."""
    text = valid_phone(phone) or str(phone or "").strip()
    if len(text) <= 5:
        return "X" * len(text)
    return text[:2] + "X" * (len(text) - 5) + text[-3:]


def phone_error(phone):
    """Message telling the bot what to ask for, or None if the phone is valid."""
    if not str(phone or "").strip():
        return "ask the customer for their phone number first."
    if valid_phone(phone) is None:
        return "ask the customer for a valid 10-digit phone number (e.g. 98765 43210 or +91 98765 43210)."
    return None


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


def init_db():
    with transaction() as conn:
        conn.execute(SCHEMA)
        conn.execute(CUSTOMERS_SCHEMA)
        _migrate_enquiries(conn)
        _migrate_customers(conn)


# ---------- enquiries ----------

def insert_enquiry(customer_name, phone, activity, date, time, group_size, summary, promised, status,
                   owner_note=None, hold=0, conn=None, request_kind=None):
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


def assign_enquiry(enquiry_id, assigned_to, follow_up_note):
    """Owner page: set who handles an enquiry and a short follow-up note (blank note clears it)."""
    if assigned_to not in ASSIGNEES:
        raise ValueError(f"Invalid assignee: {assigned_to}")
    note = (follow_up_note or "").strip() or None
    with closing(connect()) as conn:
        conn.execute("UPDATE enquiries SET assigned_to = ?, follow_up_note = ? WHERE id = ?",
                     (assigned_to, note, enquiry_id))


def open_counts_by_assignee():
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


def set_bot_reply(enquiry_ids, text):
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


def request_owner_action(name, phone, kind, summary):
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


def approve_cancellation(enquiry_id):
    """Owner approves a cancel request: free the places."""
    with transaction() as conn:
        row = conn.execute("SELECT owner_note FROM enquiries WHERE id = ?", (enquiry_id,)).fetchone()
        conn.execute("UPDATE enquiries SET status = 'released', hold = 0, owner_note = ? WHERE id = ?",
                     (_append_note(row["owner_note"], "owner approved the cancellation"), enquiry_id))


def keep_booking(enquiry_id):
    """Owner declines a cancel request: back to the status before the request; the hold was never touched."""
    with transaction() as conn:
        row = conn.execute("SELECT owner_note, previous_status FROM enquiries WHERE id = ?", (enquiry_id,)).fetchone()
        previous = row["previous_status"] if row["previous_status"] in STATUSES else "confirmed_by_data"
        conn.execute("UPDATE enquiries SET status = ?, owner_note = ? WHERE id = ?",
                     (previous, _append_note(row["owner_note"], "owner kept the booking"), enquiry_id))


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


def set_tone_pref(phone, pref):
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


def get_tone_pref(phone):
    """The saved tone choice ("plain" / "fun"), or None."""
    record = get_customer(phone)
    pref = (record or {}).get("tone_pref")
    return pref if pref in TONE_PREFS else None
