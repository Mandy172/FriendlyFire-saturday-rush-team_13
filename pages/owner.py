import hmac
import json
from pathlib import Path

import pandas as pd
import streamlit as st

import db

st.set_page_config(page_title="Owner view, 8 pm", page_icon="📋", layout="wide")
st.title("Owner view, 8 pm")


# ---------- password gate: nothing below runs, and nothing is read from the database, until it passes ----------
def require_owner_password():
    try:
        expected = st.secrets["OWNER_PASSWORD"]
    except Exception:  # key missing, or no secrets file at all: never fall open
        expected = None
    if not isinstance(expected, str) or not expected:
        st.error("The owner page is locked: OWNER_PASSWORD is not set in .streamlit/secrets.toml.")
        st.stop()
    if st.session_state.get("owner_authenticated"):
        return
    with st.form("owner-login"):
        password = st.text_input("Owner password", type="password")
        submitted = st.form_submit_button("Log in")
    if submitted:
        if hmac.compare_digest(password.encode("utf-8"), expected.encode("utf-8")):
            st.session_state["owner_authenticated"] = True
            st.rerun()
        st.error("Wrong password.")
    st.stop()


require_owner_password()

db.init_db()

DATA_PATH = Path(__file__).parent.parent / "data" / "resort.json"  # read only
NEEDS_OWNER_STYLE = "background-color: #fde2e1; color: #7a1c14; font-weight: 600"
FULL_STYLE = "background-color: #fde2e1; color: #7a1c14; font-weight: 600"
COLUMNS = ["id", "created_at", "status", "request_kind", "assigned_to", "follow_up_note", "hold", "customer_name", "phone", "activity", "date", "time",
           "group_size", "summary", "promised", "owner_note"]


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
    st.subheader("Slots board")
    rows = []
    for activity in load_data()["activities"]:
        for slot in activity["slots"]:
            avail = db.slot_availability(activity["id"], slot)
            rows.append({"activity": activity["name"], "date": slot["date"], "time": slot["time"],
                         "capacity": avail["capacity"], "booked": avail["booked"], "held": avail["held"],
                         "remaining": avail["remaining"], "is_full": avail["is_full"]})
    board = pd.DataFrame(rows).sort_values(["date", "time", "activity"]).reset_index(drop=True)
    st.caption("remaining = capacity - booked - held. Held places are pending enquiries the bot told customers it is holding.")
    st.dataframe(
        board.style.apply(lambda r: [FULL_STYLE if r["is_full"] else ""] * len(r), axis=1),
        hide_index=True,
        width="stretch",
        column_config={"is_full": st.column_config.CheckboxColumn("full")},
    )


def returning_customers_section():
    st.subheader("Returning customers")
    customers = db.list_customers()
    if not customers:
        st.caption("No saved customers yet.")
        return
    st.dataframe(
        pd.DataFrame(customers)[["name", "phone", "last_activity", "notes"]],
        hide_index=True,
        width="stretch",
    )


def open_per_person_section():
    counts = db.open_counts_by_assignee()
    st.caption("Open enquiries per person (everything not done or released)")
    for col, (who, n) in zip(st.columns(len(counts)), counts.items()):
        col.metric(who, n)


open_per_person_section()
slots_board_section()

selected = st.multiselect(
    "Filter by status",
    options=list(db.STATUSES),
    default=[s for s in db.STATUSES if s not in db.CLOSED_STATUSES],
    help="Leave empty to show every enquiry.",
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


def highlight_needs_owner(row):
    style = NEEDS_OWNER_STYLE if row["status"] == "needs_owner" else ""
    return [style] * len(row)


st.subheader(f"Enquiries ({len(rows)}), newest first")
st.dataframe(df.style.apply(highlight_needs_owner, axis=1), hide_index=True, width="stretch")

st.subheader("Actions")
for r in rows:
    with st.container(border=True):
        info, b_confirm, b_release, b_done = st.columns([5, 1.2, 1.2, 1])
        flag = "🔴 **Needs owner**" if r["status"] == "needs_owner" else f"`{r['status']}`"
        if request_label(r):
            flag += f" · :orange-badge[{request_label(r)}]"
        cancel_pending = r["status"] == "needs_owner" and r.get("request_kind") == "cancel"
        holding = f"Holding {r['hold']} place{'' if r['hold'] == 1 else 's'}" if r["hold"] else "Holding no places"
        info.markdown(
            f"{flag} · #{r['id']} · {r['created_at']} · **{holding}**  \n"
            f"**{r['customer_name'] or '(no name)'}** · {r['phone'] or '(no phone)'} · "
            f"{r['activity'] or '-'} {r['date'] or ''} {r['time'] or ''} · group {r['group_size'] or '-'}  \n"
            f"Asked: {r['summary'] or '-'}  \n"
            f"Bot said: {r['promised'] or '-'}"
            + (f"  \nNotes: {r['owner_note']}" if r["owner_note"] else "")
        )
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
