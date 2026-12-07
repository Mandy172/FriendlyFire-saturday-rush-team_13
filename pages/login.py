"""Login: choose a role. Customers sign in with their mobile number, the owner with a password."""
from __future__ import annotations

import uuid

import streamlit as st

import auth
import config
import db
import ui
from chat_logic import DATA

OPERATOR = DATA["operator"]

ui.inject_css()
st.html("<style>.st-key-login { max-width: 920px; margin: 0 auto; }</style>")  # centred column on this page only
page = st.container(key="login")

page.html(ui.header_html(OPERATOR["name"], f"{OPERATOR['location']} · Made-up demo data, no payments · "
                                           "Choose who you are to sign in"))


def owner_password() -> str | None:
    """The configured owner password, or None if it is missing or empty (then nobody gets in)."""
    return config.secret("OWNER_PASSWORD")


def limiter_keys() -> list[str]:
    """Failed attempts are counted per browser session and, when Streamlit knows it, per client address."""
    keys = [f"session:{st.session_state.setdefault('login_key', uuid.uuid4().hex)}"]
    try:
        ip = st.context.ip_address
    except Exception:
        ip = None
    if ip:
        keys.append(f"ip:{ip}")
    return keys


def log_in_customer(phone: str, name: str, returning: bool) -> None:
    """Sign the customer in for this browser session and open the chat."""
    st.session_state.pop("pending_phone", None)
    st.session_state.update(role="customer", phone=phone, name=name.strip(), returning=returning)
    st.rerun()


customer_card, owner_card = page.columns(2, gap="large")  # stacks on phones

with customer_card.container(key="card-customer"):
    st.subheader("I'm a customer", anchor=False)
    st.caption("Ask about activities, dates and prices, and hold places. Sign in with your mobile number.")
    pending = st.session_state.get("pending_phone")
    if not pending:
        with st.form("customer-phone", border=False):
            raw = st.text_input("Mobile number", placeholder="10-digit mobile, e.g. 98765 43210", max_chars=20,
                                autocomplete="tel", help="Any made-up 10-digit number works in this demo.")
            if st.form_submit_button("Continue", type="primary"):
                phone = db.valid_phone(raw)
                if not (raw or "").strip():
                    st.error("Please enter your mobile number.")
                elif phone is None:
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
            name = st.text_input("Your name", max_chars=60, autocomplete="given-name")
            if st.form_submit_button("Start chat", type="primary"):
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
    st.subheader("I'm the owner", anchor=False)
    st.caption("See enquiries and held places, and confirm or release bookings. Sign in with the owner password.")
    expected = owner_password()
    if expected is None:
        st.error("Owner login isn't set up on this server yet (the OWNER_PASSWORD setting is missing).")
    else:
        keys = limiter_keys()
        wait = auth.LIMITER.locked_for(keys)
        if wait:
            st.error(f"Too many wrong passwords. Try again in {int(wait // 60) + 1} minute(s).")
        with st.form("owner-login", border=False):
            password = st.text_input("Owner password", type="password", disabled=bool(wait),
                                     autocomplete="current-password")
            if st.form_submit_button("Log in", disabled=bool(wait), type="primary"):
                if not password:
                    st.error("Please enter the owner password.")
                elif auth.password_matches(password, expected):
                    auth.LIMITER.succeed(keys)
                    st.session_state.clear()
                    st.session_state["role"] = "owner"
                    st.rerun()
                else:
                    auth.LIMITER.fail(keys)
                    left = auth.LIMITER.remaining(keys)
                    st.error("Wrong password." + (f" {left} attempt{'s' if left != 1 else ''} left before a short lock."
                                                  if left else " Login is locked for a few minutes."))

page.caption("Concept: production would verify the number with a WhatsApp OTP.")
