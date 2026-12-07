"""Owner dashboard: what needs the owner first, then every enquiry by status. Booking logic and statuses are
unchanged: every action calls the same db functions as before (confirm_by_owner, release, approve_cancellation,
keep_booking, mark_done, assign_enquiry). The logic behind the view (KPIs, filters, CSV, the confirmation step)
lives in owner_view.py."""
from __future__ import annotations

import html
from datetime import date as _date
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

import db
import owner_view as view
import ui
from enquiry import rolling
from logs import get_logger

st.set_page_config(page_title="Owner dashboard · Pawna Lake Adventures (concept)", page_icon="assets/favicon.png",
                   layout="wide")
ui.inject_css()

# Only a logged-in owner (role set by the Login page after the password check) sees anything below.
# Checked before anything is read from the database, in addition to the navigation in app.py.
if st.session_state.get("role") != "owner":
    st.error("Owner login required.")
    st.stop()

DATA_PATH = Path(__file__).parent.parent / "data" / "resort.json"  # read only; slot dates roll (enquiry/rolling.py)


_logger = get_logger("owner")


def log(text: str) -> None:
    """Server log for the owner page (structured; no secrets or full phone numbers)."""
    _logger.warning(text)


@st.cache_data(show_spinner=False)
def _load_for(day: str) -> dict:
    """The operator data with slot dates rolled for this day (read only, cached per day)."""
    return rolling.read_operator_data(DATA_PATH, _date.fromisoformat(day))


def load_data() -> dict:
    """The operator data (read only), with the same rolling slot dates as the chat."""
    return _load_for(rolling.today().isoformat())


def activity_names() -> dict[str, str]:
    """Activity id -> name, from the data."""
    return {a["id"]: a["name"] for a in load_data()["activities"]}


def activity_name(activity_id: str | None) -> str:
    """Activity id -> its name from the data ('General' for owner requests)."""
    if not activity_id:
        return "-"
    if activity_id == "general":
        return "General"
    return activity_names().get(activity_id, activity_id)


def when(ts: str | None) -> str:
    """'2026-12-05T17:34:45' -> '5 Dec, 17:34' (display only)."""
    try:
        t = datetime.fromisoformat(ts)
        return f"{t.day} {t.strftime('%b')}, {t.strftime('%H:%M')}"
    except (TypeError, ValueError):
        return ts or ""


def nice_date(iso: str | None) -> str:
    """'2026-12-12' -> 'Sat 12 Dec' (display only)."""
    try:
        return _date.fromisoformat(iso).strftime("%a %d %b")
    except (TypeError, ValueError):
        return iso or ""


REQUEST_LABELS = {"cancel": "Cancel requested", "refund": "Refund requested", "weather": "Weather question",
                  "medical": "Medical question", "exception": "Exception requested", "question": "Question for owner",
                  "other": "Other request"}


def request_label(r: dict) -> str:
    """Card label for request_kind, e.g. "Cancel requested"; cancel shows the outcome once the owner decided."""
    kind = r.get("request_kind")
    if not kind:
        return ""
    if kind == "cancel" and r["status"] == "released":
        return "Cancellation approved"
    if kind == "cancel" and r["status"] != "needs_owner":
        return "Cancellation declined, booking kept"
    return REQUEST_LABELS.get(kind, kind)


def find_slot(activity_id: str, date: str, time: str | None) -> dict | None:
    """Slot from the resort data for this activity/date/time ("check-in 16:00" also matches "16:00"), or None."""
    if not time:
        return None
    for activity in load_data()["activities"]:
        if activity["id"] == activity_id:
            for slot in activity["slots"]:
                if slot["date"] == date and (slot["time"] == time or slot["time"].endswith(" " + time)):
                    return slot
    return None


# ---------- flash messages (survive the rerun after an action, shown once) ----------

def flash(kind: str, text: str) -> None:
    """Remember a message to show once after the next rerun."""
    st.session_state["owner_flash"] = (kind, text)


def show_flash() -> None:
    """Show (and clear) the remembered message."""
    item = st.session_state.pop("owner_flash", None)
    if item:
        kind, text = item
        (st.success if kind == "success" else st.error)(text, icon="✅" if kind == "success" else "⚠️")


# ---------- actions: the same db calls as before, with a confirmation step and a clear result ----------

def run_action(r: dict, action: str) -> None:
    """Run one owner action with the same db calls as before, and store a clear result message."""
    rid = r["id"]
    try:
        if action == "confirm":
            result = db.confirm_by_owner(rid, find_slot)
            if result["confirmed"]:
                n = r["hold"] or r["group_size"]
                flash("success", f"Booking #{rid} confirmed." + (f" {n} places are now booked." if n else ""))
            else:
                flash("error", f"Booking #{rid} was not confirmed: {result['message']}")
        elif action == "release":
            db.release(rid)
            flash("success", f"Places released for #{rid}. They can be booked again.")
        elif action == "approve_cancel":
            db.approve_cancellation(rid)
            flash("success", f"Cancellation approved for #{rid}. The places are released.")
        elif action == "keep":
            db.keep_booking(rid)
            flash("success", f"Booking #{rid} kept. The cancellation request is closed.")
        elif action == "done":
            db.mark_done(rid)
            flash("success", f"#{rid} marked done.")
    except Exception as e:  # never show a raw database error to the owner
        log(f"action {action} on #{rid} failed: {type(e).__name__}")
        flash("error", f"Couldn't update #{rid}. Nothing was changed. Please try again.")


def act(r: dict, action: str) -> None:
    """Second click on a confirmation: run the action only if it was asked for this enquiry."""
    if view.take(st.session_state, r["id"], action):
        run_action(r, action)


def ask(rid: int, action: str) -> None:
    """First click: ask for confirmation before Confirm / Release / Approve cancellation."""
    view.ask(st.session_state, rid, action)


def cancel_pending() -> None:
    """The owner cancelled the confirmation step."""
    view.cancel(st.session_state)


def reveal_phone(rid: int) -> None:
    """Show this enquiry's full number for a short time."""
    view.reveal(st.session_state, rid)


# ---------- one enquiry card ----------

def enquiry_card(r: dict, section: str) -> None:
    """section keeps widget keys unique when the same enquiry shows in two places (attention and a tab)."""
    rid, e = r["id"], html.escape
    k = f"{section}-{rid}"
    cancel_req = view.is_cancel_request(r)
    with st.container(key=f"card-enq-{k}"):
        top = [ui.status_pill(r["status"])]
        if request_label(r):
            top.append(ui.pill(request_label(r), "request" if r["status"] == "needs_owner" else "muted"))
        st.html(f'<p class="pv-enq-title">{e(activity_name(r["activity"]))} · #{rid}</p>')
        ui.pills(*top)
        ages, weights = db.people_of(r)
        facts = [("When", f"{nice_date(r['date'])} {r['time'] or ''}".strip() or "Not given"),
                 ("Group", r["group_size"] or "-"), ("Places held", r["hold"] or 0),
                 ("Ages", ", ".join(str(a) for a in ages) or "Not recorded"),
                 ("Weights", ", ".join(f"{w:g} kg" for w in weights) or "Not recorded"),
                 ("Received", when(r["created_at"])), ("Assigned", r["assigned_to"] or "Unassigned")]
        st.html('<div class="pv-facts">' + "".join(f"<span>{e(a)}: <b>{e(str(b))}</b></span>" for a, b in facts)
                + "</div>")
        st.html(f'<blockquote class="pv-quote"><span class="who">Bot said</span>{e(r["promised"] or "No reply recorded")}'
                "</blockquote>")
        if r.get("summary"):
            st.markdown(f"**Asked:** {r['summary']}")
        if r.get("owner_note"):
            with st.expander("Owner notes"):
                st.text(r["owner_note"])

        # Customer: masked phone, revealed on click for REVEAL_SECONDS, then hidden again.
        with st.container(horizontal=True, vertical_alignment="center", key=f"who-{k}"):
            name = r["customer_name"] or "(no name)"
            phone = view.shown_phone(st.session_state, r) or "(no phone)"
            st.markdown(f"**{name}** · {phone}", width="content")
            if r.get("phone") and not view.is_revealed(st.session_state, rid):
                st.button("Show number", key=f"reveal-{k}", on_click=reveal_phone, args=(rid,),
                          help=f"Shows the full number for {view.REVEAL_SECONDS} seconds")
            elif r.get("phone"):
                st.caption(f"Hides again after {view.REVEAL_SECONDS} seconds", width="content")

        with st.form(f"assign-{k}", border=False):
            a_who, a_note, a_save = st.columns([1.3, 3, 0.8], vertical_alignment="bottom")
            current = r["assigned_to"] if r["assigned_to"] in db.ASSIGNEES else "Unassigned"
            who = a_who.selectbox("Assigned to", db.ASSIGNEES, index=db.ASSIGNEES.index(current), key=f"assigned-{k}")
            note = a_note.text_input("Follow-up note", value=r["follow_up_note"] or "", max_chars=200, key=f"note-{k}")
            if a_save.form_submit_button("Save"):
                try:
                    db.assign_enquiry(rid, who, note)
                    flash("success", f"#{rid} assigned to {who}.")
                except Exception as e2:
                    log(f"assign #{rid} failed: {type(e2).__name__}")
                    flash("error", f"Couldn't save the assignment for #{rid}. Please try again.")
                st.rerun()

        pending = view.pending_for(st.session_state, rid)
        if pending:
            label, question = view.ACTIONS[pending]
            with st.container(key=f"confirm-box-{k}"):
                st.markdown(f"**{label} #{rid}?** {question}")
                with st.container(horizontal=True, key=f"actions-confirm-{k}"):
                    st.button(f"Yes, {label.lower()}", key=f"yes-{pending}-{k}", type="primary", on_click=act,
                              args=(r, pending))
                    st.button("Cancel", key=f"no-{k}", on_click=cancel_pending)
            return
        with st.container(horizontal=True, key=f"actions-{k}"):
            if cancel_req:  # places stay held until the owner decides
                st.button("Approve cancellation", key=f"approve-cancel-{k}", on_click=ask, args=(rid, "approve_cancel"))
                st.button("Keep booking", key=f"keep-{k}", on_click=run_action, args=(r, "keep"))
                return
            if r["status"] not in ("confirmed_by_owner", "released"):
                st.button("Confirm booking", key=f"confirm-{k}", on_click=ask, args=(rid, "confirm"))
            if r["status"] != "released":
                st.button("Release places", key=f"release-{k}", on_click=ask, args=(rid, "release"))
            if r["status"] == "done":
                st.caption("✅ Done", width="content")
            else:
                st.button("Mark done", key=f"done-{k}", on_click=run_action, args=(r, "done"))


def cards(rows: list[dict], section: str, empty: str) -> None:
    """Enquiry cards, or a friendly empty state."""
    if not rows:
        st.info(empty, icon="🌤️")
        return
    for r in rows:
        enquiry_card(r, section)


# ---------- slots board and returning customers (unchanged content) ----------

def slot_card(r: dict) -> str:
    """One small card per slot. Everything is escaped: names come from the data file."""
    e = html.escape
    left = "FULL" if r["is_full"] else f'{r["remaining"]} <small>left</small>'
    return (f'<div class="pv-slot{" full" if r["is_full"] else ""}"><div class="act">{e(str(r["activity"]))}</div>'
            f'<div class="when">{e(nice_date(r["date"]))} · {e(str(r["time"]))}</div><div class="left">{left}</div>'
            f'<div class="nums">cap {r["capacity"]} · booked {r["booked"]} · held {r["held"]}</div></div>')


def slots_board_section() -> None:
    """Every slot as a small card: capacity, booked, held, places left."""
    rows = []
    for activity in load_data()["activities"]:
        for slot in activity["slots"]:
            avail = db.slot_availability(activity["id"], slot)
            rows.append({"activity": activity["name"], "date": slot["date"], "time": slot["time"],
                         "capacity": avail["capacity"], "booked": avail["booked"], "held": avail["held"],
                         "remaining": avail["remaining"], "is_full": avail["is_full"]})
    board = pd.DataFrame(rows).sort_values(["date", "time", "activity"]).reset_index(drop=True)
    st.caption("Places left = capacity - booked - held. Held places are pending enquiries the bot is holding.")
    st.html('<div class="pv-slots">' + "".join(slot_card(r) for r in board.to_dict("records")) + "</div>")


def returning_customers_section() -> None:
    """Saved customers, phones masked."""
    customers = db.list_customers()
    if not customers:
        st.info("No saved customers yet. They appear after their first chat.", icon="🌤️")
        return
    table = pd.DataFrame(customers)[["name", "phone", "last_activity", "notes"]]
    table["last_activity"] = table["last_activity"].map(lambda a: activity_name(a) if a else "-")
    table["phone"] = table["phone"].map(db.mask_phone)
    st.dataframe(table, hide_index=True, width="stretch",
                 column_config={"name": "Name", "phone": "Phone", "last_activity": "Last activity", "notes": "Notes"})


# ---------- page ----------

operator = load_data()["operator"]
st.html(ui.header_html("Owner dashboard", f"{operator['name']} · {operator['location']} · Made-up demo data"))

with st.container(horizontal=True, vertical_alignment="center", key="owner-toolbar"):
    auto = st.toggle("Auto-refresh every 30 s", key="owner_auto_refresh")
    st.button("Refresh now", key="owner-refresh")


def dashboard() -> None:
    """Everything below the toolbar (re-run on its own by auto-refresh): KPIs, filters, attention list, tabs."""
    show_flash()
    try:
        with st.spinner("Loading enquiries…"):
            db.init_db()
            all_rows = db.list_enquiries()
    except Exception as e:
        log(f"loading enquiries failed: {type(e).__name__}")
        st.error("Couldn't load the enquiries right now. Please refresh in a moment.", icon="⚠️")
        return
    st.caption(f"Last updated {datetime.now():%H:%M:%S}")

    counts = view.kpis(all_rows)
    with st.container(horizontal=True, key="kpis"):
        for key, label in view.KPIS:
            st.metric(label, counts[key])

    names = activity_names()
    with st.container(horizontal=True, key="owner-filters"):
        dates = sorted({r["date"] for r in all_rows if r.get("date")})
        date = st.selectbox("Date", [None] + dates, format_func=lambda d: "Any date" if d is None else nice_date(d),
                            key="f_date")
        activity = st.selectbox("Activity", [None] + list(names), key="f_activity",
                                format_func=lambda a: "Any activity" if a is None else names[a])
        statuses = st.multiselect("Status", list(db.STATUSES), key="f_status", placeholder="Any status",
                                  format_func=lambda s: ui.STATUS_LABELS.get(s, s))
        query = st.text_input("Search", key="f_query", placeholder="Name, #id, activity, words the bot said…")
    rows = view.filter_rows(all_rows, date, activity, statuses, query, names)
    filtered = len(rows) != len(all_rows)
    with st.container(horizontal=True, vertical_alignment="center"):
        st.caption(f"Showing {len(rows)} of {len(all_rows)} enquiries" + (" (filtered)" if filtered else ""),
                   width="content")
        st.download_button("Export CSV (phones masked)", view.csv_bytes(rows), file_name="enquiries.csv",
                           mime="text/csv", key="owner-csv", disabled=not rows)

    if not all_rows:
        st.info("No enquiries yet. When customers chat, their enquiries and held places appear here.", icon="🌤️")

    st.subheader("Needs your attention", anchor=False)
    cards(view.needs_attention(rows), "attention",
          "Nothing needs you right now." if not filtered else "Nothing that needs you matches these filters.")

    tab_names = [f"{name} ({len(view.in_tab(rows, sts))})" for name, sts in view.TABS] + ["Slots board", "Customers"]
    tabs = st.tabs(tab_names)
    for tab, (name, sts) in zip(tabs, view.TABS, strict=False):
        with tab:
            cards(view.in_tab(rows, sts), f"tab{name.lower()}", f"No {name.lower()} enquiries"
                  + (" match these filters." if filtered else " yet."))
    with tabs[-2]:
        slots_board_section()
    with tabs[-1]:
        returning_customers_section()


# Auto-refresh only re-runs the dashboard part. A revealed phone needs a re-run too, so it hides on time.
revealing = any(view.is_revealed(st.session_state, rid) for rid in list(st.session_state.get("revealed", {})))
every = 30 if auto else (5 if revealing else None)
st.fragment(run_every=every)(dashboard)()
