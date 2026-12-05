import html
import json
from datetime import date as _date, datetime
from pathlib import Path

import pandas as pd
import streamlit as st

import db
import ui

st.set_page_config(page_title="Owner screen, 8 pm", page_icon="📋", layout="wide")
ui.inject_css()
st.title("Owner screen, :red[8 pm]", anchor=False)


# Only a logged-in owner (role set by the Login page after the password check) sees anything below.
# Checked before anything is read from the database, in addition to the navigation in app.py.
if st.session_state.get("role") != "owner":
    st.error("Owner login required.")
    st.stop()

db.init_db()

DATA_PATH = Path(__file__).parent.parent / "data" / "resort.json"  # read only
NEEDS_OWNER_STYLE = "background-color: #FDE3DF; color: #131313; font-weight: 600"
FULL_STYLE = "background-color: #FDE3DF; color: #131313; font-weight: 600"
# Status cell colours in the enquiries table, matching the pills on the cards.
STATUS_CELL_STYLES = {
    "needs_owner": "background-color: #EA4839; color: #FFFFFF; font-weight: 700",
    "confirmed_by_data": "background-color: #F4B300; color: #131313; font-weight: 700",
    "confirmed_by_owner": "background-color: #131313; color: #FFFFFF; font-weight: 700",
    "open": "background-color: #ECECEB; color: #131313",
    "released": "color: #6b6b6b",
    "done": "color: #6b6b6b",
}
COLUMNS = ["id", "created_at", "status", "request_kind", "assigned_to", "follow_up_note", "hold", "customer_name", "phone", "activity", "date", "time",
           "group_size", "summary", "promised", "owner_note"]
# Readable headers for the tables (display only; the data keeps its column names).
HEADERS = {"id": "#", "created_at": "Received", "status": "Status", "request_kind": "Request", "assigned_to": "Assigned to",
           "follow_up_note": "Follow-up note", "hold": "Places held", "customer_name": "Customer", "phone": "Phone",
           "activity": "Activity", "date": "Date", "time": "Time", "group_size": "Group", "summary": "Asked",
           "promised": "Bot said", "owner_note": "Owner notes", "capacity": "Capacity", "booked": "Booked",
           "held": "Held", "remaining": "Places left", "is_full": "Full", "name": "Name", "last_activity": "Last activity",
           "notes": "Notes"}


def headers(columns, **overrides):
    """column_config that only renames headers (plus any typed columns passed in)."""
    return {c: overrides.get(c, HEADERS.get(c, c.replace("_", " ").capitalize())) for c in columns}


def when(ts):
    """'2026-12-05T17:34:45' -> '5 Dec, 17:34' (display only)."""
    try:
        t = datetime.fromisoformat(ts)
        return f"{t.day} {t.strftime('%b')}, {t.strftime('%H:%M')}"
    except (TypeError, ValueError):
        return ts or ""


def activity_name(activity_id):
    """Activity id -> its name from the data ('general' for owner requests)."""
    if not activity_id:
        return "-"
    if activity_id == "general":
        return "General"
    return next((a["name"] for a in load_data()["activities"] if a["id"] == activity_id), activity_id)


REQUEST_LABELS = {"cancel": "Cancel requested", "refund": "Refund requested", "weather": "Weather question",
                  "medical": "Medical question", "exception": "Exception requested", "question": "Question for owner",
                  "other": "Other request"}


def request_label(r):
    """Card label for request_kind, e.g. "Cancel requested"; cancel shows the outcome once the owner decided."""
    kind = r.get("request_kind")
    if not kind:
        return ""
    if kind == "cancel" and r["status"] == "released":
        return "Cancellation approved"
    if kind == "cancel" and r["status"] != "needs_owner":
        return "Cancellation declined, booking kept"
    return REQUEST_LABELS.get(kind, kind)


def load_data():
    with open(DATA_PATH, encoding="utf-8") as f:
        return json.load(f)


def find_slot(activity_id, date, time):
    """Slot from the resort data for this activity/date/time ("check-in 16:00" also matches "16:00"), or None."""
    if not time:
        return None
    for activity in load_data()["activities"]:
        if activity["id"] == activity_id:
            for slot in activity["slots"]:
                if slot["date"] == date and (slot["time"] == time or slot["time"].endswith(" " + time)):
                    return slot
    return None


def slots_board_section():
    """One row per slot. Rebuilt from the database on every run, so it is fresh after any button press."""
    st.subheader("Slots board", anchor=False)
    rows = []
    for activity in load_data()["activities"]:
        for slot in activity["slots"]:
            avail = db.slot_availability(activity["id"], slot)
            rows.append({"activity": activity["name"], "date": slot["date"], "time": slot["time"],
                         "capacity": avail["capacity"], "booked": avail["booked"], "held": avail["held"],
                         "remaining": avail["remaining"], "is_full": avail["is_full"]})
    board = pd.DataFrame(rows).sort_values(["date", "time", "activity"]).reset_index(drop=True)
    st.caption("remaining = capacity - booked - held. Held places are pending enquiries the bot told customers it is holding.")
    st.html('<div class="pv-slots">' + "".join(slot_card(r) for r in board.to_dict("records")) + "</div>")
    with st.expander("Slots board as a table"):
        slots_table(board)


def slot_card(r):
    """One small card per slot. Everything is escaped: names come from the data file."""
    when = r["date"]
    try:
        when = _date.fromisoformat(r["date"]).strftime("%a %d %b")
    except ValueError:
        pass
    e = html.escape
    left = "FULL" if r["is_full"] else f'{r["remaining"]} <small>left</small>'
    return (f'<div class="pv-slot{" full" if r["is_full"] else ""}"><div class="act">{e(str(r["activity"]))}</div>'
            f'<div class="when">{e(when)} · {e(str(r["time"]))}</div><div class="left">{left}</div>'
            f'<div class="nums">cap {r["capacity"]} · booked {r["booked"]} · held {r["held"]}</div></div>')


def slots_table(board):
    st.dataframe(
        board.style.apply(lambda r: [FULL_STYLE if r["is_full"] else ""] * len(r), axis=1),
        hide_index=True,
        width="stretch",
        column_config=headers(board.columns, is_full=st.column_config.CheckboxColumn(HEADERS["is_full"])),
    )


def returning_customers_section():
    st.subheader("Returning customers", anchor=False)
    customers = db.list_customers()
    if not customers:
        st.caption("No saved customers yet.")
        return
    table = pd.DataFrame(customers)[["name", "phone", "last_activity", "notes"]]
    table["last_activity"] = table["last_activity"].map(lambda a: activity_name(a) if a else "-")
    table["phone"] = table["phone"].map(db.mask_phone)  # full number only in an enquiry's Customer details
    st.dataframe(table, hide_index=True, width="stretch", column_config=headers(table.columns))


def open_per_person_section():
    counts = db.open_counts_by_assignee()
    st.caption("Open enquiries per person (everything not done or released)")
    for col, (who, n) in zip(st.columns(len(counts)), counts.items()):
        col.metric(who, n)


_operator = load_data()["operator"]
st.caption(f"{_operator['name']} · {_operator['location']}")
open_per_person_section()
slots_board_section()

selected = st.multiselect(
    "Filter by status",
    options=list(db.STATUSES),
    default=[s for s in db.STATUSES if s not in db.CLOSED_STATUSES],
    format_func=lambda s: ui.STATUS_LABELS.get(s, s),
    placeholder="Leave empty to show every enquiry",
)
rows = db.list_enquiries(selected or None)

all_rows = db.list_enquiries()
c1, c2, c3, c4 = st.columns(4)
c1.metric("Needs owner", sum(r["status"] == "needs_owner" for r in all_rows))
c2.metric("Holding (confirmed by data)", sum(r["status"] == "confirmed_by_data" for r in all_rows))
c3.metric("Confirmed by owner", sum(r["status"] == "confirmed_by_owner" for r in all_rows))
c4.metric("Open", sum(r["status"] == "open" for r in all_rows))

if not rows:
    st.info("No enquiries match this filter.")
    returning_customers_section()
    st.stop()

df = pd.DataFrame(rows, columns=COLUMNS)
# Readable values for display: status and request labels, activity names, short timestamps.
STATUS_BY_LABEL = {ui.STATUS_LABELS[s]: s for s in ui.STATUS_LABELS}
view = df.assign(
    status=df["status"].map(lambda s: ui.STATUS_LABELS.get(s, s)),
    request_kind=df.apply(lambda r: request_label(r) if isinstance(r["request_kind"], str) else "", axis=1),
    activity=df["activity"].map(activity_name),
    created_at=df["created_at"].map(when),
    phone=df["phone"].map(db.mask_phone),  # full number only in the card's Customer details
)


def highlight_needs_owner(row):
    style = NEEDS_OWNER_STYLE if STATUS_BY_LABEL.get(row["status"]) == "needs_owner" else ""
    return [style] * len(row)


st.subheader(f"Enquiries ({len(rows)}), newest first", anchor=False)
st.dataframe(
    view.style.apply(highlight_needs_owner, axis=1)
        .map(lambda v: STATUS_CELL_STYLES.get(STATUS_BY_LABEL.get(v), ""), subset=["status"]),
    hide_index=True, width="stretch", column_config=headers(view.columns),
)

st.subheader("Actions", anchor=False)
for r in rows:
    with st.container(key=f"card-enquiry-{r['id']}"):
        info, b_confirm, b_release, b_done = st.columns([5, 1.2, 1.2, 1])
        cancel_pending = r["status"] == "needs_owner" and r.get("request_kind") == "cancel"
        holding = f"Holding {r['hold']} place{'' if r['hold'] == 1 else 's'}" if r["hold"] else "Holding no places"
        # Pills hold only fixed labels (status, request kind); customer text stays in the markdown below.
        card_pills = [ui.status_pill(r["status"])]
        if request_label(r):
            card_pills.append(ui.pill(request_label(r), "request" if cancel_pending or r["status"] == "needs_owner" else "muted"))
        ui.pills(*card_pills, container=info)
        info.markdown(
            f"#{r['id']} · {when(r['created_at'])} · **{holding}**  \n"
            f"**{r['customer_name'] or '(no name)'}** · {db.mask_phone(r['phone']) or '(no phone)'} · "
            f"{activity_name(r['activity'])} {r['date'] or ''} {r['time'] or ''} · group {r['group_size'] or '-'}  \n"
            f"Asked: {r['summary'] or '-'}  \n"
            f"Bot said: {r['promised'] or '-'}"
            + (f"  \nNotes: {r['owner_note']}" if r["owner_note"] else "")
        )
        with info.expander("Customer details"):  # the only place the full number is shown
            st.markdown(f"**{r['customer_name'] or '(no name)'}**  \nPhone: {r['phone'] or '(no phone)'}")
        with info.form(f"assign-{r['id']}", border=False):
            a_who, a_note, a_save = st.columns([1.3, 3, 0.8], vertical_alignment="bottom")
            current = r["assigned_to"] if r["assigned_to"] in db.ASSIGNEES else "Unassigned"
            who = a_who.selectbox("Assigned to", db.ASSIGNEES, index=db.ASSIGNEES.index(current),
                                  key=f"assigned-{r['id']}")
            note = a_note.text_input("Follow-up note", value=r["follow_up_note"] or "", max_chars=200,
                                     key=f"note-{r['id']}")
            if a_save.form_submit_button("Save"):
                db.assign_enquiry(r["id"], who, note)
                st.rerun()
        # A refused confirmation is stored before the rerun so the message survives it; shown once.
        error = st.session_state.get("confirm_error")
        if error and error[0] == r["id"]:
            info.error(error[1])
            del st.session_state["confirm_error"]
        if cancel_pending:
            # Places stay held until the owner decides.
            if b_confirm.button("Approve cancellation", key=f"approve-cancel-{r['id']}", type="primary"):
                db.approve_cancellation(r["id"])
                st.rerun()
            if b_release.button("Keep booking", key=f"keep-{r['id']}"):
                db.keep_booking(r["id"])
                st.rerun()
        elif r["status"] not in ("confirmed_by_owner", "released"):
            if b_confirm.button("Confirm booking", key=f"confirm-{r['id']}"):
                result = db.confirm_by_owner(r["id"], find_slot)
                if not result["confirmed"]:
                    st.session_state["confirm_error"] = (r["id"], result["message"])
                st.rerun()
        if r["status"] != "released" and not cancel_pending:
            if b_release.button("Release places", key=f"release-{r['id']}"):
                db.release(r["id"])
                st.rerun()
        if cancel_pending:
            pass  # the owner decides the cancellation first
        elif r["status"] == "done":
            b_done.write("✅ Done")
        elif b_done.button("Mark done", key=f"done-{r['id']}"):
            db.mark_done(r["id"])
            st.rerun()

returning_customers_section()
