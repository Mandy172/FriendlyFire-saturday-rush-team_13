import pandas as pd
import streamlit as st

import db

st.set_page_config(page_title="Owner view, 8 pm", page_icon="📋", layout="wide")
st.title("Owner view, 8 pm")

db.init_db()

NEEDS_OWNER_STYLE = "background-color: #fde2e1; color: #7a1c14; font-weight: 600"
COLUMNS = ["id", "created_at", "status", "customer_name", "phone", "activity", "date", "time",
           "group_size", "summary", "promised", "owner_note"]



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


selected = st.multiselect(
    "Filter by status",
    options=list(db.STATUSES),
    default=[s for s in db.STATUSES if s != "done"],
    help="Leave empty to show every enquiry.",
)
rows = db.list_enquiries(selected or None)

all_rows = db.list_enquiries()
c1, c2, c3 = st.columns(3)
c1.metric("Needs owner", sum(r["status"] == "needs_owner" for r in all_rows))
c2.metric("Open", sum(r["status"] == "open" for r in all_rows))
c3.metric("Confirmed by data", sum(r["status"] == "confirmed_by_data" for r in all_rows))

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

st.subheader("Mark as done")
for r in rows:
    with st.container(border=True):
        info, action = st.columns([5, 1])
        flag = "🔴 **Needs owner**" if r["status"] == "needs_owner" else f"`{r['status']}`"
        info.markdown(
            f"{flag} · #{r['id']} · {r['created_at']}  \n"
            f"**{r['customer_name'] or '(no name)'}** · {r['phone'] or '(no phone)'} · "
            f"{r['activity'] or '-'} {r['date'] or ''} {r['time'] or ''} · group {r['group_size'] or '-'}  \n"
            f"Asked: {r['summary'] or '-'}  \n"
            f"Bot said: {r['promised'] or '-'}"
        )
        if r["status"] == "done":
            action.write("✅ Done")
        elif action.button("Mark done", key=f"done-{r['id']}"):
            db.mark_done(r["id"])
            st.rerun()

returning_customers_section()
