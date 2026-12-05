"""Login: choose a role. Customers sign in with their mobile number, the owner with a password."""
import hmac

import streamlit as st

import db
import ui
from chat_logic import DATA

OPERATOR = DATA["operator"]

ui.inject_css()
st.html("<style>.st-key-login { max-width: 920px; margin: 0 auto; }</style>")  # centred column on this page only
page = st.container(key="login")

with page.container(key="hero"):
    st.title(ui.accent(ui.display_name(OPERATOR["name"])), anchor=False)
    ui.concept_pill()
    st.caption(OPERATOR["location"])


def owner_password():
    """The configured owner password, or None if it is missing or empty (then nobody gets in)."""
    try:
        value = st.secrets["OWNER_PASSWORD"]
    except Exception:  # key missing, or no secrets file at all
        return None
    return value if isinstance(value, str) and value else None


def log_in_customer(phone, name, returning):
    st.session_state.pop("pending_phone", None)
    st.session_state.update(role="customer", phone=phone, name=name.strip(), returning=returning)
    st.rerun()


customer_card, owner_card = page.columns(2, gap="large")  # stacks on phones

with customer_card.container(key="card-customer"):
    st.subheader("I'm a customer", anchor=False)
    pending = st.session_state.get("pending_phone")
    if not pending:
        with st.form("customer-phone", border=False):
            raw = st.text_input("Mobile number", placeholder="10-digit mobile, e.g. 98765 43210", max_chars=20)
            if st.form_submit_button("Continue"):
                phone = db.valid_phone(raw)
                if phone is None:
                    st.error("Please enter a valid 10-digit mobile number, e.g. 98765 43210 or +91 98765 43210.")
                else:
                    record = db.get_customer(phone)  # looked up in code, not by the bot
                    if record and (record.get("name") or "").strip():
                        log_in_customer(phone, record["name"], returning=True)
                    st.session_state["pending_phone"] = phone
                    st.rerun()
    else:
        st.write(f"New number: **{pending}**. Welcome! What's your name?")
        with st.form("customer-name", border=False):
            name = st.text_input("Your name", max_chars=60)
            if st.form_submit_button("Start chat"):
                if not name.strip():
                    st.error("Please enter your name.")
                else:
                    # Remember the name so this number is greeted next time; the bot fills in the rest later.
                    db.upsert_customer(pending, name.strip(), "", "", None, "")
                    log_in_customer(pending, name, returning=False)
        if st.button("Use a different number", key="change-number"):
            st.session_state.pop("pending_phone", None)
            st.rerun()

with owner_card.container(key="card-owner"):
    st.subheader("I'm the owner / operator", anchor=False)
    expected = owner_password()
    if expected is None:
        st.error("Owner login is unavailable: OWNER_PASSWORD is not set in .streamlit/secrets.toml.")
    else:
        with st.form("owner-login", border=False):
            password = st.text_input("Owner password", type="password")
            if st.form_submit_button("Log in"):
                if hmac.compare_digest(password.encode("utf-8"), expected.encode("utf-8")):
                    st.session_state.clear()
                    st.session_state["role"] = "owner"
                    st.rerun()
                st.error("Wrong password.")

page.caption("Concept: production would verify the number with a WhatsApp OTP.")
