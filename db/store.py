"""A small storage interface, so SQLite can be swapped for a hosted database later.

Nothing uses it yet: the app still calls the db functions directly (no migration now). A hosted backend would
implement Store with the same meaning for every method (same statuses, same hold rules, same return shapes), pass
tests/test_store.py, and then the callers would switch from `db.X(...)` to `get_store().X(...)` one by one.
"""
from __future__ import annotations

from typing import Any, Callable, Iterable, Optional, Protocol, runtime_checkable

import db

Row = dict[str, Any]
FindSlot = Callable[[str, str, str], Optional[dict]]


@runtime_checkable
class Store(Protocol):
    """Everything the app reads or writes. Holds are part of an enquiry (its `hold` count)."""

    def init(self) -> None:
        """Create or migrate the tables (never deletes data)."""

    # enquiries
    def insert_enquiry(self, customer_name: str, phone: str, activity: str, date: Optional[str], time: Optional[str],
                       group_size: Optional[int], summary: str, promised: str, status: str, owner_note: Optional[str] = None,
                       hold: int = 0, request_kind: Optional[str] = None) -> int:
        """Save a new enquiry; returns its id."""
    def list_enquiries(self, statuses: Optional[Iterable[str]] = None) -> list[Row]:
        """Enquiries, newest first, optionally by status."""
    def slot_availability(self, activity_id: str, slot: dict, exclude_enquiry_id: Optional[int] = None) -> dict:
        """Capacity, booked, held and remaining places for one slot."""
    def confirm_by_owner(self, enquiry_id: int, find_slot: FindSlot) -> dict:
        """Owner confirms: held places become booked, if they still fit."""
    def release(self, enquiry_id: int) -> None:
        """Release the enquiry's held places."""
    def mark_done(self, enquiry_id: int) -> None:
        """Owner has dealt with it (places stay as they are)."""
    def assign_enquiry(self, enquiry_id: int, assigned_to: str, follow_up_note: str) -> None:
        """Set who follows up, and a note."""
    def approve_cancellation(self, enquiry_id: int) -> None:
        """Approve a cancel request: release the places."""
    def keep_booking(self, enquiry_id: int) -> None:
        """Decline a cancel request: the booking stays."""

    # customers
    def get_customer(self, phone: str) -> Optional[Row]:
        """The saved customer for a number, or None."""
    def upsert_customer(self, phone: str, name: str, last_activity: str, last_date: str,
                        last_group_size: Optional[int], notes: str) -> None:
        """Create or update a saved customer."""
    def list_customers(self) -> list[Row]:
        """Every saved customer."""


class SQLiteStore:
    """Store backed by the existing SQLite functions (db.DB_PATH). A thin adapter: no behaviour of its own."""

    init = staticmethod(db.init_db)
    insert_enquiry = staticmethod(db.insert_enquiry)
    list_enquiries = staticmethod(db.list_enquiries)
    slot_availability = staticmethod(db.slot_availability)
    confirm_by_owner = staticmethod(db.confirm_by_owner)
    release = staticmethod(db.release)
    mark_done = staticmethod(db.mark_done)
    assign_enquiry = staticmethod(db.assign_enquiry)
    approve_cancellation = staticmethod(db.approve_cancellation)
    keep_booking = staticmethod(db.keep_booking)
    get_customer = staticmethod(db.get_customer)
    upsert_customer = staticmethod(db.upsert_customer)
    list_customers = staticmethod(db.list_customers)


_STORE: Optional[Store] = None


def get_store() -> Store:
    """The configured store. Only SQLite exists today."""
    global _STORE
    if _STORE is None:
        _STORE = SQLiteStore()
    return _STORE
