"""voice.py: optional voice input and spoken replies for the Pavana Adventure Desk.

Kept in its own file so it does not touch app.py while the UI is being redesigned.
How it plugs into app.py (four small edits, see the bottom of this file):
    - listen(model) shows a mic and returns the transcript of a new recording.
    - say(text) reads the bot's reply aloud when the "Read replies aloud" toggle is on.
The transcript goes through the normal chat flow, so every rule, tool and slot check still applies.
"""
import re
import sys
from io import BytesIO
from time import sleep

import streamlit as st
from google import genai
from google.genai import types

TRANSCRIBE_PROMPT = (
    "Transcribe this audio exactly as spoken. It may be English, Hindi or Hinglish. "
    "Write Hindi words in Roman letters (English alphabet). Write numbers as digits. "
    "Do not answer the speaker and do not add anything. Return only the transcript. "
    "If there is no speech, return exactly: NO_SPEECH"
)


def _log(text):
    print(f"[voice] {text}", file=sys.stderr, flush=True)


def transcribe(audio_bytes, model, mime_type="audio/wav"):
    """Return the spoken words as text, or "" if nothing was heard. Raises if Gemini keeps failing."""
    client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
    contents = [types.Part.from_bytes(data=audio_bytes, mime_type=mime_type), TRANSCRIBE_PROMPT]
    last_error = None
    for wait in (0, 3, 6):  # retry only on rate limit (429) or busy (503)
        sleep(wait)
        try:
            response = client.models.generate_content(model=model, contents=contents)
            text = (response.text or "").strip()
            return "" if text == "NO_SPEECH" else text
        except Exception as e:
            last_error = e
            if getattr(e, "code", None) not in (429, 503):
                break
    raise last_error


def listen(model, container=None):
    """Show the mic. Return the transcript once per new recording, otherwise None.

    By default the mic sits in a collapsed "Speak instead of typing" box in the page body
    (the sidebar is hidden in this app). Pass a container to place it somewhere else.
    """
    box = container if container is not None else st.expander("🎙️ Speak instead of typing")
    with box:
        st.toggle("Read replies aloud", key="voice_reply")
        st.caption(
            "Voice is sent to Gemini to be turned into text and is not stored by this app. "
            "Record only with the speaker's consent."
        )
        n = st.session_state.setdefault("mic_n", 0)
        audio = st.audio_input("Speak (English, Hindi or Hinglish)", key=f"mic_{n}")
        if audio is None:
            return None
        st.session_state.mic_n = n + 1  # a fresh, empty recorder on the next run, so it is never sent twice
        try:
            with st.spinner("Listening..."):
                text = transcribe(audio.getvalue(), model, getattr(audio, "type", None) or "audio/wav")
        except Exception as e:
            _log(f"transcription failed: {type(e).__name__}: {e}")
            st.warning("Sorry, I couldn't hear that. Please type your message or try again.")
            return None
        if not text:
            st.info("I didn't catch any speech. Please try again.")
            return None
        return text


def _plain_text(text):
    """Strip markdown, bullets and emojis so the voice reads clean sentences."""
    text = text.replace("₹", "rupees ").replace("–", " to ").replace("—", ", ").replace("’", "'")
    text = re.sub(r"^\s*[-•]\s+", "", text, flags=re.M)
    text = re.sub(r"[*_`#>|]", "", text)
    text = re.sub(r"[^\x00-\x7F\u0900-\u097F]", "", text)  # drop emojis, keep English and Devanagari
    return re.sub(r"\s+", " ", text).strip()[:800]


def say(text):
    """Speak the reply if the toggle is on. Never raises: if speech fails, the text reply is still there."""
    if not st.session_state.get("voice_reply"):
        return
    try:
        from gtts import gTTS  # imported here so the app still runs if gTTS is not installed

        buffer = BytesIO()
        gTTS(_plain_text(text), lang="en", tld="co.in").write_to_fp(buffer)
        st.audio(buffer.getvalue(), format="audio/mp3", autoplay=True)
    except Exception as e:
        _log(f"speech failed: {type(e).__name__}: {e}")


# ---- The four edits for pages/chat.py (Manas) ----
# 1. With the other imports:                         import voice
# 2. Just above `typed = st.chat_input(...)`, add:   spoken = voice.listen(chat.MODELS[0])
# 3. Change the prompt line to:                      if prompt := (typed or suggested or spoken):
# 4. Right after `st.markdown(reply)` in the assistant block, add:   voice.say(reply)
# Also add `gTTS` as a new line in requirements.txt.
