"""Router: which pages exist depends on who is logged in (st.session_state["role"]).
The chat logic lives in chat_logic.py; the pages are in pages/."""
import streamlit as st

from chat_logic import DATA

OPERATOR = DATA["operator"]

st.set_page_config(page_title=OPERATOR["name"], page_icon="🏕️")

login_page = st.Page("pages/login.py", title="Login", icon="🔑")
chat_page = st.Page("pages/chat.py", title="Chat", icon="💬")
owner_page = st.Page("pages/owner.py", title="Owner screen", icon="📋")

role = st.session_state.get("role")
pages = {"customer": [chat_page], "owner": [owner_page]}.get(role, [login_page])

if role in ("customer", "owner"):
    with st.sidebar:
        who = (st.session_state.get("name") or "").split(" ")[0] if role == "customer" else "Owner"  # first name only
        st.caption(f"{OPERATOR['name']} · logged in as {who}")
        if st.button("Log out", key="logout"):
            st.session_state.clear()
            st.rerun()

st.navigation(pages).run()
