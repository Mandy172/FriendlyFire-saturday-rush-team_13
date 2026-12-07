"""Seed the demo database: a few sample enquiries and held / booked places, so the owner dashboard and the slot
cards have something to show after a database reset.

    python scripts/seed_demo.py            # seed enquiries.db (or PAWNA_DB_PATH); refuses if it already has enquiries
    python scripts/seed_demo.py --reset    # delete that database file first, then seed
    python scripts/seed_demo.py --db /tmp/demo.db

The slots themselves (activities, dates, times, capacity, booked) live in data/resort.json, which this script only
reads. Slot dates roll forward like the app's (enquiry/rolling.py), and the sample dates move with them. It adds holds and owner confirmations on those slots through the app's own db functions, never raw SQL, so
every hold respects capacity. Everyone here is made up: concept names and 10-digit demo numbers, no payments.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
import db  # noqa: E402
from enquiry import rolling  # noqa: E402

# (name, phone, activity, date, time, ages, weights, status, request)
SAMPLES = [
    ("Demo Customer A", "9000000001", "rafting", "2026-12-12", "11:00", [16, 34, 35, 61], [55, 72, 68, 80],
     "confirmed_by_data", None),
    ("Demo Customer B", "9000000002", "kayaking", "2026-12-12", "16:00", [9, 38], [30, 70], "needs_owner", None),
    ("Demo Customer C", "9000000003", "zipline", "2026-12-13", "11:00", [22, 24], [60, 64], "confirmed_by_data", "cancel"),
    ("Demo Customer D", "9000000004", "camping", "2026-12-13", "check-in 16:00", [30, 31, 6, 4], [], "confirmed_by_owner", None),
    ("Demo Customer E", "9000000005", "general", None, None, [], [], "open", None),
]


def load_data() -> dict:
    """The operator data (read only), with the same rolling slot dates as the app."""
    return rolling.read_operator_data(config.DATA_PATH)


def find_slot(activity_id: str, date: str, time: str | None) -> dict | None:
    """The slot for this activity, date and time from the data, or None (same matching as the owner page)."""
    if not time:
        return None
    for activity in load_data()["activities"]:
        if activity["id"] == activity_id:
            for slot in activity["slots"]:
                if slot["date"] == date and (slot["time"] == time or slot["time"].endswith(" " + time)):
                    return slot
    return None


def seed(db_path: Path | None = None, reset: bool = False) -> dict[str, int]:
    """Seed the database at db_path (default: config.DB_PATH). Returns enquiry counts by status.
    Raises RuntimeError if the database already has enquiries and reset is False."""
    db.DB_PATH = Path(db_path) if db_path else config.DB_PATH
    if reset:
        for suffix in ("", "-journal", "-wal", "-shm"):
            Path(str(db.DB_PATH) + suffix).unlink(missing_ok=True)
    db.init_db()
    if db.list_enquiries():
        raise RuntimeError(f"{db.DB_PATH} already has enquiries. Use --reset to start from an empty database.")
    names = {a["id"]: a["name"] for a in load_data()["activities"]}
    shift = rolling.data_shift(rolling.read_raw(config.DATA_PATH))  # the sample dates move with the slots
    for name, phone, activity, date, time, ages, weights, status, request in SAMPLES:
        date = rolling.shift_date(date, shift)
        size = len(ages) or None
        slot = find_slot(activity, date, time) if date else None
        hold = 0
        if status in ("confirmed_by_data", "confirmed_by_owner") and slot:
            room = db.slot_availability(activity, slot)["remaining"]
            if room < size:
                raise RuntimeError(f"Not enough places left for the demo {names[activity]} booking ({room} < {size}).")
            hold = size
        what = names.get(activity, "a general question")
        summary = f"Demo: {what}" + (f" for {size} on {date} {time}" if date else "")
        promised = {"confirmed_by_data": f"I've held {hold} places for you. The owner confirms the booking.",
                    "needs_owner": "One person is under the minimum age, so I've asked the owner.",
                    "confirmed_by_owner": f"I've held {hold} places for you. The owner confirms the booking.",
                    "open": "I'll check that with the team."}[status]
        first = "confirmed_by_data" if status == "confirmed_by_owner" else status
        rid = db.insert_enquiry(name, phone, activity, date, time, size, summary, promised, first, hold=hold)
        db.set_people(rid, ages, weights)
        db.upsert_customer(phone, name, activity if activity != "general" else "", date or "", size, "Demo data")
        if status == "confirmed_by_owner":
            result = db.confirm_by_owner(rid, find_slot)
            if not result["confirmed"]:
                raise RuntimeError(f"Demo confirmation failed: {result['message']}")
        if request == "cancel":
            db.request_owner_action(name, phone, "cancel", "Demo: asked to cancel this booking")
    counts: dict[str, int] = {}
    for row in db.list_enquiries():
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    return counts


def main(argv: list[str] | None = None) -> int:
    """Command line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--reset", action="store_true", help="delete the database file first")
    parser.add_argument("--db", type=Path, help="database file (default: PAWNA_DB_PATH or enquiries.db)")
    args = parser.parse_args(argv)
    try:
        counts = seed(args.db, reset=args.reset)
    except RuntimeError as e:
        print(f"Not seeded: {e}", file=sys.stderr)
        return 1
    print(f"Seeded {db.DB_PATH}: " + ", ".join(f"{n} {s}" for s, n in sorted(counts.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
