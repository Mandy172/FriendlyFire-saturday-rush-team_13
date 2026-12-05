"""Customer chat. The customer is already logged in: name and phone come from session state, never from the bot."""
import streamlit as st

import re

import chat_logic as chat
import db
import squad_story as story
import tone as tone_dial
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
# Same badge style as the concept pill elsewhere, with the fuller note for customers.
ui.pills(ui.pill("Concept · No payments are taken · All data is made up", "concept"))
st.caption(OPERATOR["location"])

# ---------- tone dial (TONE_MODE) ----------
TONE_LABELS = {"Auto": "auto", "Straight answers": "plain", "Make it fun": "fun"}


def tone_picked():
    """Saved only for an explicit pick of Straight answers or Make it fun. Auto saves nothing."""
    value = TONE_LABELS.get(st.session_state.get("tone_toggle") or "Auto")
    if value in db.TONE_PREFS:
        db.set_tone_pref(customer["phone"], value)
        st.session_state.saved_tone = value


def current_toggle():
    return TONE_LABELS.get(st.session_state.get("tone_toggle") or "Auto", "auto")


if chat.TONE_MODE:
    if "saved_tone" not in st.session_state:
        st.session_state.saved_tone = db.get_tone_pref(customer["phone"])  # starting point for Auto
    if "tone_toggle" not in st.session_state:
        st.session_state.tone_toggle = "Auto"
    if st.session_state.pop("tone_force_plain", False):  # set below when the customer asked for plain answers
        st.session_state.tone_toggle = "Straight answers"
    with st.container(key="tone-bar", horizontal=True, vertical_alignment="center"):
        st.caption("Replies", width="content")
        st.segmented_control("Reply style", list(TONE_LABELS), key="tone_toggle", on_change=tone_picked,
                             label_visibility="collapsed")

# The customer's own number as it may appear in a message (spaces, dashes, +91 or 0 prefix allowed).
PHONE_RE = re.compile(r"(?:\+91[\s-]*|\b0)?" + r"[\s-]*".join(customer["phone"]) + r"\b")


def shown(text):
    """Display only: the customer's number appears as 98XXXXX210. The stored chat and the model keep the full text."""
    return PHONE_RE.sub(db.mask_phone(customer["phone"]), text or "")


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


# ---------- extras under a reply: punchline, meme card, Squad Story (code only) ----------

@st.cache_data(show_spinner=False, max_entries=16)
def meme_png(situation):
    return story.render_meme_card(situation)


@st.cache_data(show_spinner=False, max_entries=32)
def story_pngs(activity_ids, people, date, time, held, budget, squad, mode, punchline, photos, fonts_missing):
    """Five slides, cached by the plan's values (and which photo / font files exist)."""
    plan = story.build_plan(list(activity_ids), people, date, time, held, budget)
    return tuple(story.render_story(plan, squad, mode, punchline))


@st.cache_data(show_spinner=False, max_entries=8)
def story_zip(pngs):
    return story.zip_slides(pngs)


def move_slide(step):
    viewer = st.session_state.story
    viewer["slide"] = min(max(viewer["slide"] + step, 0), story.SLIDE_COUNT - 1)


def story_viewer(message, index):
    raw = message["plan"]
    plan = story.build_plan(raw["activity_ids"], raw["people"], raw["date"], raw["time"], raw["held"], raw["budget"])
    if plan is None:
        return
    mode = "fun" if message.get("punchline") else "plain"
    missing = story.missing_fonts()
    if missing and not st.session_state.get("fonts_logged"):
        st.session_state.fonts_logged = True
        chat._log("Squad Story: using Pillow's built-in font. Add " + ", ".join(f"assets/fonts/{f}" for f in missing))
    with st.container(key=f"card-story-{index}"):
        st.markdown("**Squad Story**")
        raw_name = st.text_input("Squad name (optional)", max_chars=story.SQUAD_MAX, key="squad_name",
                                 placeholder=story.DEFAULT_SQUAD)
        squad = story.sanitize_squad_name(raw_name, banned_words=customer["name"].split())
        pngs = story_pngs(tuple(plan["activity_ids"]), plan["people"], plan["date"], plan["time"], plan["held"],
                          plan["budget"], squad, mode, message.get("punchline") if mode == "fun" else None,
                          story.photo_signature(plan["activity_ids"]), tuple(missing))
        current = st.session_state.story["slide"]
        st.image(pngs[current], width=340)
        dots = "".join(f'<span class="pv-dot{" on" if i == current else ""}"></span>' for i in range(len(pngs)))
        st.html(f'<div class="pv-dots">{dots}</div>')
        with st.container(horizontal=True):
            st.button("Back", key=f"story-back-{index}", disabled=current == 0, on_click=move_slide, args=(-1,))
            st.button("Next", key=f"story-next-{index}", disabled=current == len(pngs) - 1, on_click=move_slide,
                      args=(1,))
        with st.container(horizontal=True):
            st.download_button("Download this slide (PNG)", pngs[current], file_name=f"squad-story-{current + 1}.png",
                               mime="image/png", key=f"story-png-{index}", on_click="ignore")
            st.download_button("Download all slides (zip)", story_zip(pngs), file_name="squad-story.zip",
                               mime="application/zip", key=f"story-zip-{index}", on_click="ignore")
        text = story.share_text(plan, squad)
        st.link_button("Share on WhatsApp", story.whatsapp_link(text))
        st.caption("Or copy the plan:")
        st.code(text, language=None, wrap_lines=True)
        if st.button("Close", key=f"story-close-{index}"):
            st.session_state.pop("story", None)
            st.rerun()


def render_extras(message, index):
    """Shown under an assistant reply. Nothing here is sent to the model or stored as what the bot said."""
    if message.get("punchline"):
        st.markdown(f"*{message['punchline']}*")
    if message.get("meme"):
        png = meme_png(message["meme"])
        if png:
            st.image(png, width=300)
    if chat.SQUAD_STORY and message.get("plan"):
        viewer = st.session_state.get("story")
        if not (viewer and viewer["index"] == index):
            if st.button("Make my Squad Story", key=f"story-open-{index}"):
                st.session_state.story = viewer = {"index": index, "slide": 0}
        if viewer and viewer["index"] == index:
            story_viewer(message, index)


for index, message in enumerate(st.session_state.messages):
    with st.chat_message(message["role"]):
        st.markdown(shown(message["content"]))
        if message["role"] == "assistant":
            render_extras(message, index)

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
        st.markdown(shown(prompt))

    tone_now = None
    if chat.TONE_MODE:
        toggle = current_toggle()
        if tone_dial.explicit_plain_request(prompt):
            # The customer's own explicit words: saved, and the selector follows if it was on Make it fun.
            db.set_tone_pref(customer["phone"], "plain")
            st.session_state.saved_tone = "plain"
            if toggle == "fun":
                toggle = "plain"
                st.session_state.tone_force_plain = True
        user_messages = [m["content"] for m in st.session_state.messages if m["role"] == "user"]
        tone_now = tone_dial.read_tone(user_messages, toggle, st.session_state.saved_tone,
                                       group_size=chat.chat_facts(user_messages)[2])

    with st.chat_message("assistant"):
        try:
            with st.spinner("Thinking..."):
                if chat.TONE_MODE or chat.SQUAD_STORY:
                    details = chat.get_reply_details(st.session_state.messages, customer=customer, tone=tone_now)
                else:
                    details = {"reply": chat.get_reply(st.session_state.messages, customer=customer)}
        except Exception as e:  # last resort: never crash, never show raw errors to the customer
            chat._log(f"Unexpected chat error: {type(e).__name__}: {e}")
            details = {"reply": chat.ERROR_MESSAGE}
        reply = details["reply"]
        st.markdown(shown(reply))
        message = {"role": "assistant", "content": reply}
        if details.get("punchline"):
            message["punchline"] = details["punchline"]
        if details.get("meme_situation"):
            message["meme"] = details["meme_situation"]  # at most one meme card per reply
        if details.get("plan"):
            message["plan"] = details["plan"]
        render_extras(message, len(st.session_state.messages))

    st.session_state.messages.append(message)
    if st.session_state.get("tone_force_plain"):
        st.rerun()  # redraw the selector as "Straight answers"
