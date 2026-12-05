"""Customer chat. The customer is already logged in: name and phone come from session state, never from the bot."""
import streamlit as st

import chat_logic as chat
import db
import ui

ui.inject_css()
ui.enable_chat_autoscroll()

if st.session_state.get("role") != "customer" or not db.valid_phone(st.session_state.get("phone")):
    st.error("Please log in as a customer first.")
    st.stop()

OPERATOR = chat.DATA["operator"]
customer = {"name": st.session_state["name"], "phone": st.session_state["phone"]}
first_name = customer["name"].split()[0]

st.title(ui.accent(ui.display_name(OPERATOR["name"])), anchor=False)
ui.concept_pill()
st.caption(OPERATOR["location"])

SUGGESTIONS = ("What can I book this weekend?", "Is it safe for my kid?", "I want to change my booking")


def greeting():
    """Written in code (no model call). Returning customers hear their last request; first name only."""
    record = db.get_customer(customer["phone"]) if st.session_state.get("returning") else None
    if record and record.get("last_activity"):
        activity = next((a["name"] for a in chat.DATA["activities"] if a["id"] == record["last_activity"]),
                        record["last_activity"])
        when = ""
        if record.get("last_date"):
            info = chat.date_info(record["last_date"])
            when = f" on {info['weekday']} {info['date']}"
        group = f" for {record['last_group_size']}" if record.get("last_group_size") else ""
        return (f"Welcome back, {first_name}! Last time you asked about {activity}{when}{group}. "
                "Shall we continue with that, or plan something new?")
    if st.session_state.get("returning"):
        return f"Welcome back, {first_name}! How can I help today?"
    return f"Hi {first_name}, welcome to {OPERATOR['name']}! Ask me about activities, prices or available dates."


if "messages" not in st.session_state:
    st.session_state.messages = []  # each item: {"role": "user" | "assistant", "content": str}
if "greeting" not in st.session_state:
    st.session_state.greeting = greeting()  # shown only; not sent to the model

with st.chat_message("assistant"):
    st.markdown(st.session_state.greeting)

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# Empty chat: suggestion buttons that send their text as the customer's message.
suggested = None
suggestions = st.empty()
if not st.session_state.messages:
    with suggestions.container(key="suggestions"):
        for col, text in zip(st.columns(len(SUGGESTIONS)), SUGGESTIONS):
            if col.button(text, key=f"suggest-{SUGGESTIONS.index(text)}", width="stretch"):
                suggested = text

typed = st.chat_input(f"Ask {ui.display_name(OPERATOR['name'])} about activities, dates and prices...")
if prompt := (typed or suggested):
    suggestions.empty()
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        try:
            with st.spinner("Thinking..."):
                reply = chat.get_reply(st.session_state.messages, customer=customer)
        except Exception as e:  # last resort: never crash, never show raw errors to the customer
            chat._log(f"Unexpected chat error: {type(e).__name__}: {e}")
            reply = chat.ERROR_MESSAGE
        st.markdown(reply)

    st.session_state.messages.append({"role": "assistant", "content": reply})
