"""Owner dashboard logic, kept out of the page so it can be tested: KPIs, filters and search, the "needs your
attention" list, status tabs, CSV export with masked phones, phone reveal timing and the confirmation step.
Read only: nothing here changes a booking. The page calls db.confirm_by_owner / db.release / ... as before."""
from __future__ import annotations

import csv
import io
import time
from typing import Iterable

import db

KPIS = (("open", "Open"), ("held", "Held"), ("confirmed", "Confirmed"), ("needs_owner", "Needs owner"),
        ("cancel_requested", "Cancel requested"))

# Tabs by status, in the order the owner works through them. "Closed" groups done and released.
TABS = (("Needs owner", ("needs_owner",)), ("Held", ("confirmed_by_data",)), ("Open", ("open",)),
        ("Confirmed", ("confirmed_by_owner",)), ("Closed", ("done", "released")), ("All", None))

REVEAL_SECONDS = 30

CSV_FIELDS = ("id", "created_at", "status", "request_kind", "customer_name", "phone", "activity", "date", "time",
              "group_size", "hold", "assigned_to", "summary", "promised", "owner_note")


def is_cancel_request(row: dict) -> bool:
    """True for a cancel request still waiting for the owner."""
    return row.get("status") == "needs_owner" and row.get("request_kind") == "cancel"


def kpis(rows: Iterable[dict]) -> dict:
    """Counts for the KPI row. "Needs owner" excludes cancel requests, which have their own tile."""
    rows = list(rows)
    return {
        "open": sum(r["status"] == "open" for r in rows),
        "held": sum(r["status"] == "confirmed_by_data" for r in rows),
        "confirmed": sum(r["status"] == "confirmed_by_owner" for r in rows),
        "needs_owner": sum(r["status"] == "needs_owner" and not is_cancel_request(r) for r in rows),
        "cancel_requested": sum(is_cancel_request(r) for r in rows),
    }


def needs_attention(rows: Iterable[dict]) -> list[dict]:
    """Enquiries waiting for the owner (needs owner, including cancel requests), oldest first."""
    return sorted((r for r in rows if r["status"] == "needs_owner"), key=lambda r: (r["created_at"] or "", r["id"]))


def in_tab(rows: Iterable[dict], statuses: tuple | None) -> list[dict]:
    """The rows a status tab shows (all rows for the All tab)."""
    return [r for r in rows if statuses is None or r["status"] in statuses]


def search_text(row: dict, activity_name: str = "") -> str:
    """What the search box matches: id, name, activity, date, time, request, summary, bot reply, notes and the
    last digits of the phone (the masked form shows them anyway)."""
    phone = db.normalize_phone(row.get("phone")) or ""
    parts = [f"#{row['id']}", str(row["id"]), row.get("customer_name"), row.get("activity"), activity_name,
             row.get("date"), row.get("time"), row.get("request_kind"), row.get("summary"), row.get("promised"),
             row.get("owner_note"), row.get("follow_up_note"), row.get("assigned_to"), phone[-3:]]
    return " ".join(str(p) for p in parts if p).lower()


def filter_rows(rows: Iterable[dict], date: str | None = None, activity: str | None = None,
                statuses: Iterable[str] | None = None, query: str = "", names: dict | None = None) -> list[dict]:
    """Rows matching every filter. Empty filters match everything. query: words that must all appear."""
    statuses = set(statuses or ())
    words = (query or "").lower().split()
    names = names or {}
    out = []
    for r in rows:
        if date and r.get("date") != date:
            continue
        if activity and r.get("activity") != activity:
            continue
        if statuses and r["status"] not in statuses:
            continue
        if words:
            text = search_text(r, names.get(r.get("activity"), ""))
            if not all(w in text for w in words):
                continue
        out.append(r)
    return out


def csv_bytes(rows: Iterable[dict]) -> bytes:
    """CSV of the given enquiries, phones masked (98XXXXX210). Never the full number."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS, extrasaction="ignore")
    writer.writeheader()
    for r in rows:
        writer.writerow({**{k: r.get(k) for k in CSV_FIELDS}, "phone": db.mask_phone(r.get("phone"))})
    return buffer.getvalue().encode("utf-8")


# ---------- phone reveal (per session, auto-hides) ----------

def reveal(state: dict, enquiry_id: int, now: float | None = None) -> None:
    """Show this enquiry's full phone number for REVEAL_SECONDS."""
    state.setdefault("revealed", {})[enquiry_id] = (now or time.time()) + REVEAL_SECONDS


def is_revealed(state: dict, enquiry_id: int, now: float | None = None) -> bool:
    """Whether the number is currently revealed (expired reveals are removed)."""
    until = state.get("revealed", {}).get(enquiry_id)
    if until is None:
        return False
    if (now or time.time()) >= until:
        state["revealed"].pop(enquiry_id, None)  # auto-hide
        return False
    return True


def shown_phone(state: dict, row: dict, now: float | None = None) -> str:
    """The phone as the card shows it: masked unless revealed in the last REVEAL_SECONDS."""
    phone = row.get("phone") or ""
    return phone if is_revealed(state, row["id"], now) else db.mask_phone(phone)


# ---------- confirmation step for Confirm / Release / Approve cancellation ----------

ACTIONS = {
    "confirm": ("Confirm booking", "Confirm this booking? The held places become booked. Tell the customer yourself: "
                "the app does not message them."),
    "release": ("Release places", "Release the held places? Other customers can then book them."),
    "approve_cancel": ("Approve cancellation", "Approve the cancellation? The held places are released."),
}


def ask(state: dict, enquiry_id: int, action: str) -> None:
    """First click: remember what is waiting for a second, explicit confirmation."""
    if action not in ACTIONS:
        raise ValueError(action)
    state["pending"] = (enquiry_id, action)


def pending_for(state: dict, enquiry_id: int) -> str | None:
    """The action waiting for a second click on this enquiry, if any."""
    pending = state.get("pending")
    return pending[1] if pending and pending[0] == enquiry_id else None


def cancel(state: dict) -> None:
    """Drop the pending action (the owner pressed Cancel)."""
    state.pop("pending", None)


def take(state: dict, enquiry_id: int, action: str) -> bool:
    """Second click: True only if exactly this action was asked for this enquiry. Clears the pending step."""
    if state.get("pending") != (enquiry_id, action):
        return False
    state.pop("pending", None)
    return True
