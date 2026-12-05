import streamlit as st
from google import genai
from google.genai import types

MODEL = "gemini-3.5-flash-lite"

st.set_page_config(page_title="Pavana Adventure Desk", page_icon="🏕️")
st.title("Pavana Adventure Desk")

if "messages" not in st.session_state:
    st.session_state.messages = []  # each item: {"role": "user" | "assistant", "content": str}


def get_reply(history):
    """Send the full chat history to Gemini and return the reply text."""
    client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
    contents = [
        types.Content(
            role="user" if m["role"] == "user" else "model",
            parts=[types.Part(text=m["content"])],
        )
        for m in history
    ]
    response = client.models.generate_content(model=MODEL, contents=contents)
    return response.text or "(No response text returned.)"


for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

if prompt := st.chat_input("Ask about adventures at Pavana..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        try:
            with st.spinner("Thinking..."):
                reply = get_reply(st.session_state.messages)
        except Exception as e:  # show any secrets/API error as a chat reply instead of crashing
            reply = f"⚠️ Sorry, something went wrong: {type(e).__name__}: {e}"
        st.markdown(reply)

    st.session_state.messages.append({"role": "assistant", "content": reply})
