"""Router: which pages exist depends on who is logged in (st.session_state["role"]).
The chat logic lives in chat_logic.py; the pages are in pages/."""
import streamlit as st

from chat_logic import DATA

OPERATOR = DATA["operator"]

# Page title and favicon (assets/favicon.png, drawn in the design-system colours).
PAGE_TITLE = f"{OPERATOR['name']} · Enquiry desk"
st.set_page_config(page_title=PAGE_TITLE, page_icon="assets/favicon.png", layout="centered")

login_page = st.Page("pages/login.py", title="Login", icon="🔑")
chat_page = st.Page("pages/chat.py", title="Chat", icon="💬")
owner_page = st.Page("pages/owner.py", title="Owner screen", icon="📋")

role = st.session_state.get("role")
pages = {"customer": [chat_page], "owner": [owner_page]}.get(role, [login_page])

if role in ("customer", "owner"):
    # Top of the page body, right-aligned (the top bar and sidebar toggle can be hidden on phones).
    with st.container(key="account-bar", horizontal=True, horizontal_alignment="right", vertical_alignment="center"):
        who = (st.session_state.get("name") or "").split(" ")[0] if role == "customer" else "Owner"  # first name only
        st.caption(f"Logged in as {who}", width="content")
        if st.button("Log out", key="logout"):
            st.session_state.clear()
            st.rerun()

# One page per role, so no page links: position="hidden" also keeps the sidebar empty.
st.navigation(pages, position="hidden").run()
