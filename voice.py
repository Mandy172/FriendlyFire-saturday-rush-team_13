"""voice.py: call-style voice chat for Pawna Lake Adventures (concept).

A custom component (voice_call/, plain HTML, CSS and JS) shows the customer and the assistant side by side.
Each ring follows a live voice level: the mic on the left, the spoken reply on the right.
The browser records a WAV and sends it here. transcribe() turns it into text with Gemini. That text goes
through the normal chat flow (chat.get_reply), so every rule, tool and slot check still applies.

One spoken turn takes three quick reruns, so the panel never has to be drawn twice in one run:
    1. A new recording arrives. Transcribe it, keep the text and rerun.
    2. listen() returns the text, which pages/chat.py sends as the customer's message. say(reply) makes the mp3
       and reruns.
    3. The panel gets the reply text and mp3 and plays it by itself, with captions in step.
The panel stays at the same place on the page on every run, so its browser audio (unlocked by the mic click)
survives from turn to turn.

How it plugs into pages/chat.py:
    spoken = voice.listen(chat.MODELS[0], you=first_name, bot=..., mask=shown)   # above the chat messages
    voice.say(shown(reply))                                                       # after the reply is saved
"""
from __future__ import annotations

import base64
import os
import re
from io import BytesIO
from time import sleep
from typing import Any, Callable

import streamlit as st
import streamlit.components.v1 as components
from google import genai
from google.genai import types

import config
from logs import get_logger

CONSENT = "Voice is sent to Gemini to be turned into text and is not stored. Record only with the speaker's consent."
NO_SPEECH_NOTE = "I didn't catch any words. Tap the mic and try again, or type your message below."
HEAR_FAILED_NOTE = "Sorry, I couldn't hear that clearly. Please try again, or type your message below."
SPEAK_FAILED_NOTE = "I couldn't play the voice reply, but it's written here and in the chat."
MAX_WAV_BASE64 = 4_000_000  # about 60 s of 16 kHz mono; the browser stops at 30 s

_call = components.declare_component(
    "voice_call", path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice_call"))

TRANSCRIBE_PROMPT = (
    "Transcribe this audio exactly as spoken. It may be English, Hindi or Hinglish. "
    "Write Hindi words in Roman letters (English alphabet). Write numbers as digits. "
    "Do not answer the speaker and do not add anything. Return only the transcript. "
    "If there is no speech, return exactly: NO_SPEECH"
)


_logger = get_logger("voice")


def _log(text: str) -> None:
    """Server log only (structured, secrets and phone numbers removed)."""
    _logger.warning(text)


def transcribe(audio_bytes: bytes, model: str, mime_type: str = "audio/wav") -> str:
    """Return the spoken words as text, or "" if nothing was heard. Raises if Gemini keeps failing."""
    client = genai.Client(api_key=config.require_secret("GEMINI_API_KEY"))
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


def _state():
    """What the panel shows, kept between reruns. Ids are the browser's recording ids."""
    return st.session_state.setdefault("voice_call_state", {
        "last_id": "",      # last recording handled, so a recording is never sent twice
        "heard": "",        # last transcript, shown under the customer
        "prompt": None,     # transcript waiting to be returned by listen() on the next run
        "awaiting": "",     # recording whose reply should be spoken
        "turn_for": "",     # recording the current reply answers
        "reply": "",        # reply text, shown under the assistant
        "audio": "",        # reply mp3 as base64, sent to the browser once
        "notice": "",       # short friendly message
        "notice_for": "",   # recording the message is about
    })


def _redact(error):
    """Error text for the server log, with the API key removed in case a library ever includes it."""
    text = f"{type(error).__name__}: {error}"[:300]
    key = config.secret("GEMINI_API_KEY") or ""
    return text.replace(key, "***") if key else text


def _wav_bytes(value):
    """The WAV the browser sent, or None if it is missing, too big or not a WAV."""
    wav = value.get("wav")
    if not isinstance(wav, str) or not wav or len(wav) > MAX_WAV_BASE64:
        return None
    try:
        data = base64.b64decode(wav, validate=True)
    except Exception:
        return None
    return data if len(data) > 44 and data[:4] == b"RIFF" and data[8:12] == b"WAVE" else None


def _hear(value, model):
    """Return (transcript, notice). Exactly one of them is non-empty. Never raises."""
    audio = _wav_bytes(value)
    if audio is None:
        return "", HEAR_FAILED_NOTE
    try:
        text = transcribe(audio, model, "audio/wav")
    except Exception as e:
        _log(f"transcription failed: {_redact(e)}")
        return "", HEAR_FAILED_NOTE
    return (text, "") if text else ("", NO_SPEECH_NOTE)


def listen(model: str, container: Any = None, you: str = "You", bot: str = "Assistant",
           mask: Callable[[str], str] | None = None) -> str | None:
    """Show the call panel. Return the transcript of a new recording once, otherwise None.

    Call it at the same place on every run, above the chat messages. Pass a container to place it elsewhere.
    mask(text) is applied to captions only (e.g. to hide the customer's phone number); the transcript
    returned for the chat is unchanged.
    """
    state = _state()
    mask = mask or (lambda text: text)
    prompt, state["prompt"] = state["prompt"], None
    audio, state["audio"] = state["audio"], ""  # the mp3 goes to the browser once, not on every rerun
    st.html(f"<style>{PANEL_CSS}</style>")
    box = container if container is not None else st.container(key="voice-call")
    with box:
        value = _call(
            key="voice-call-panel", default=None,
            you=you, bot=bot, consent=CONSENT,
            heard=mask(state["heard"]), ack=state["last_id"],
            turn_for=state["turn_for"], reply=state["reply"], audio=audio,
            notice=state["notice"], notice_for=state["notice_for"],
        )
    rec_id = str(value.get("id") or "") if isinstance(value, dict) else ""
    if rec_id and rec_id != state["last_id"]:
        state["last_id"] = rec_id
        text, notice = _hear(value, model)
        if text:
            state.update(heard=text, prompt=text, awaiting=rec_id, notice="", notice_for="")
        else:
            state.update(heard="", notice=notice, notice_for=rec_id)
        st.rerun()  # step 1 done: show the transcript (or the message) and send it to the chat
    return prompt


# The panel sits at the top of the chat. On wide, tall screens it stays in view while the chat scrolls;
# elsewhere the panel scrolls itself into view when the assistant starts speaking.
PANEL_CSS = """
.stApp .st-key-voice-call { background: #FCF3DD; }  /* ui.CREAM */
@media (min-width: 641px) and (min-height: 900px) {
  .stApp .st-key-voice-call { position: sticky; top: 0; z-index: 50; padding-top: .4rem; }
}
"""


def _plain_text(text):
    """Strip markdown, bullets and emojis so the voice reads clean sentences."""
    text = text.replace("₹", "rupees ").replace("–", " to ").replace("—", ", ").replace("’", "'")
    text = re.sub(r"^\s*[-•]\s+", "", text, flags=re.M)
    text = re.sub(r"[*_`#>|]", "", text)
    text = re.sub(r"[^\x00-\x7F\u0900-\u097F]", "", text)  # drop emojis, keep English and Devanagari
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > 800:  # long replies: speak the start; the full text is in the chat
        text = text[:800].rsplit(" ", 1)[0] + " …"
    return text


def say(text: str) -> None:
    """Speak the reply to a spoken message. Typed messages get no voice. Never raises."""
    state = _state()
    rec_id = state["awaiting"]
    if not rec_id:
        return
    state["awaiting"] = ""
    spoken = _plain_text(text)
    audio, notice = "", ""
    try:
        from gtts import gTTS  # imported here so the app still runs if gTTS is not installed

        buffer = BytesIO()
        gTTS(spoken, lang="en", tld="co.in").write_to_fp(buffer)
        audio = base64.b64encode(buffer.getvalue()).decode("ascii")
    except Exception as e:
        _log(f"speech failed: {_redact(e)}")
        notice = SPEAK_FAILED_NOTE
    state.update(turn_for=rec_id, reply=spoken or text, audio=audio, notice=notice, notice_for=rec_id if notice else "")
    st.rerun()  # step 2 done: the panel gets the reply and plays it
