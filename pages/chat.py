"""Customer chat. The customer is already logged in: name and phone come from session state, never from the bot."""
import streamlit as st
import streamlit.components.v1 as components

import re

import chat_logic as chat
import db
import squad_story as story
import tone as tone_dial
import ui
import voice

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


if "messages" not in st.session_state:
    st.session_state.messages = []  # each item: {"role": "user" | "assistant", "content": str}


def customer_texts():
    """The customer's own messages for the model-side logic (Squad Story requests are left out)."""
    return [m["content"] for m in chat.model_history(st.session_state.messages) if m["role"] == "user"]


def current_story_source():
    """Newest holding / owner-confirmed enquiry for this phone, else the last plan stored for this chat. Read only."""
    return chat.story_source(customer["phone"], st.session_state.get("story_plan"), customer_texts())


def add_story_turn(index_offset=0):
    """Answer a Squad Story request in code: no model call, no hold, no database write. The answer is saved in the
    chat (marked local, so it is never sent to the model) and the viewer opens under it."""
    text, plan = chat.story_reply(current_story_source())
    message = {"role": "assistant", "content": text, "local": True}
    if plan:
        message["plan"] = plan
        st.session_state.story = {"index": len(st.session_state.messages) + index_offset, "page": 0, "shuffle": 0}
    return message


def open_story_from_button():
    st.session_state.messages.append(add_story_turn())


if chat.TONE_MODE or chat.SQUAD_STORY:
    if chat.TONE_MODE:
        if "saved_tone" not in st.session_state:
            st.session_state.saved_tone = db.get_tone_pref(customer["phone"])  # starting point for Auto
        if "tone_toggle" not in st.session_state:
            st.session_state.tone_toggle = "Auto"
        if st.session_state.pop("tone_force_plain", False):  # set below when the customer asked for plain answers
            st.session_state.tone_toggle = "Straight answers"
    with st.container(key="tone-bar", horizontal=True, vertical_alignment="center"):
        if chat.TONE_MODE:
            st.caption("Replies", width="content")
            st.segmented_control("Reply style", list(TONE_LABELS), key="tone_toggle", on_change=tone_picked,
                                 label_visibility="collapsed")
        if chat.SQUAD_STORY:
            has_source = current_story_source() is not None
            st.button("Squad Story", key="story-top", disabled=not has_source, on_click=open_story_from_button)
            if not has_source:
                st.caption("Book something first", width="content")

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


if "greeting" not in st.session_state:
    st.session_state.greeting = greeting()  # shown only; not sent to the model

# Call-style voice panel. It stays above the chat so it keeps its place (and its audio) on every rerun.
spoken = voice.listen(chat.MODELS[0], you=first_name, bot=ui.display_name(OPERATOR["name"]), mask=shown)

with st.chat_message("assistant"):
    st.markdown(st.session_state.greeting)


# ---------- extras under a reply: punchline, meme card, Squad Story (code only) ----------

@st.cache_data(show_spinner=False, max_entries=16)
def meme_png(situation):
    return story.render_meme_card(situation)


@st.cache_data(show_spinner=False, max_entries=32)
def story_assets(activity_ids, people, date, time, held, budget, squad, mode, punchline, shuffle, broke, fonts,
                 status=None):
    """Meters, anthem, Squad Card PNG and the story HTML, cached by the plan's values, the squad name and the
    shuffle count (fonts: which font files exist, so adding one refreshes the card)."""
    plan = story.build_plan(list(activity_ids), people, date, time, held, budget, status=status)
    meters = story.hype_meters(plan, squad)
    anthem = story.pick_anthem(plan, squad, shuffle=shuffle, broke=broke)
    card = story.render_card(plan, squad, meters, anthem)
    return plan, meters, anthem, card


def show_story(doc):
    """The self-contained story HTML in a same-origin iframe. The card sizes itself from the app's viewport
    (min(78vh, 760px) tall, full width under 600px) and the iframe follows its content, so nothing is clipped and
    there is no inner scrollbar. st.components.v1.html (deprecated in Streamlit 1.68) is the fallback for older
    versions, with the height computed from the largest card plus its margin."""
    if hasattr(st, "iframe"):
        st.iframe(doc, height="content")
    else:
        components.html(doc, height=story.story_iframe_height())


def shuffle_anthem():
    viewer = st.session_state.story
    viewer["shuffle"] = viewer.get("shuffle", 0) + 1
    viewer["page"] = 4  # reopen the story on the anthem page


def story_viewer(message, index):
    raw = message["plan"]
    if not raw.get("people"):  # group size not known: ask, never invent it
        st.markdown(chat.STORY_ASK_GROUP)
        return
    plan = story.build_plan(raw["activity_ids"], raw["people"], raw["date"], raw["time"], raw["held"], raw["budget"],
                            status=raw.get("status"))
    if plan is None:
        return
    mode = "fun" if message.get("punchline") else "plain"
    punchline = message.get("punchline") if mode == "fun" else None
    viewer = st.session_state.story
    with st.container(key=f"squad-story-{index}"):  # not "card-*": the story card is its own frame
        st.markdown("**Squad Story**")
        raw_name = st.text_input("Squad name (optional)", max_chars=story.SQUAD_MAX, key="squad_name",
                                 placeholder=story.DEFAULT_SQUAD)
        squad = story.sanitize_squad_name(raw_name, banned_words=customer["name"].split())
        plan, meters, anthem, card = story_assets(
            tuple(plan["activity_ids"]), plan["people"], plan["date"], plan["time"], plan["held"], plan["budget"],
            squad, mode, punchline, viewer.get("shuffle", 0), message.get("meme") == "broke",
            tuple(story.missing_fonts()), plan["status"])
        show_story(story.story_html(plan, squad, mode, punchline, meters, anthem, card,
                                    start_page=viewer.get("page", 0)))
        with st.container(key=f"story-controls-{index}", horizontal=True, horizontal_alignment="center"):
            st.button("Shuffle anthem", key=f"story-shuffle-{index}", on_click=shuffle_anthem)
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
                st.session_state.story = viewer = {"index": index, "page": 0, "shuffle": 0}
        if viewer and viewer["index"] == index:
            story_viewer(message, index)


for index, message in enumerate(st.session_state.messages):
    with st.chat_message(message["role"]):
        st.markdown(shown(message["content"]))
        if message["role"] == "assistant":
            render_extras(message, index)

def fun_allowed():
    """Fun extras (Surprise me, the quiz, the brand line) only when the customer has not picked Straight answers and
    the humour gate was open on the latest reply (closed on safety, health, refunds, payments, owner hand-offs and
    errors). A new chat counts as open."""
    if current_toggle() == "plain":
        return False
    replies = [m for m in st.session_state.messages if m["role"] == "assistant" and not m.get("local")]
    return not replies or replies[-1].get("gate_open", False)


def start_quiz():
    st.session_state.quiz = {"answers": []}


def answer_quiz(pick):
    st.session_state.quiz["answers"].append(pick)


def close_quiz():
    st.session_state.pop("quiz", None)


suggested = None
suggestions = st.empty()
if chat.TONE_MODE:
    # Quick-reply chips after every reply. A chip sends its fixed message through the same path as typing it.
    fun_ok = fun_allowed()
    if not fun_ok:
        close_quiz()  # the quiz never stays open on a safety, health, refund or payment topic
    quiz = st.session_state.get("quiz")
    with suggestions.container(key="chips"):
        if quiz is not None:
            with st.container(key="quiz-panel"):
                st.caption(f"Which squad are you? · {tone_dial.QUIZ_LABEL}")
                step = len(quiz["answers"])
                if step < len(tone_dial.QUIZ):
                    question, options = tone_dial.QUIZ[step]
                    st.markdown(f"**{step + 1}/{len(tone_dial.QUIZ)} · {question}**")
                    with st.container(horizontal=True):
                        for i, (label, _) in enumerate(options):
                            st.button(label, key=f"quiz-{step}-{i}", on_click=answer_quiz, args=(i,))
                else:
                    result = tone_dial.quiz_result(quiz["answers"], chat.DATA)
                    st.markdown(f"You're **{result['squad']}** 🎉 Try **{result['activity_name']}** "
                                f"(Rs {result['price']:,} per person). *{tone_dial.BRAND_LINE}.*")
                    st.caption(f"Squad type is {tone_dial.QUIZ_LABEL}. Price from the activity list.")
                    with st.container(horizontal=True):
                        if st.button("Plan it for us", key="quiz-plan", type="primary"):
                            suggested = tone_dial.quiz_plan_message(result)
                            close_quiz()
                        st.button("Close", key="quiz-close", on_click=close_quiz)
        else:
            chips = tone_dial.CHIPS + (tone_dial.FUN_CHIPS if fun_ok else ())
            with st.container(horizontal=True, key="chip-row"):
                for i, (label, message) in enumerate(chips):
                    if st.button(label, key=f"chip-{i}"):
                        suggested = message
                if fun_ok:
                    st.button(tone_dial.QUIZ_CHIP, key="chip-quiz", on_click=start_quiz)
elif not st.session_state.messages:
    # Empty chat: suggestion buttons that send their text as the customer's message.
    with suggestions.container(key="suggestions"):
        for col, text in zip(st.columns(len(SUGGESTIONS)), SUGGESTIONS):
            if col.button(text, key=f"suggest-{SUGGESTIONS.index(text)}", width="stretch"):
                suggested = text
typed = st.chat_input(f"Ask {ui.display_name(OPERATOR['name'])} about activities, dates and prices...")
if prompt := (typed or suggested or spoken):
    suggestions.empty()
    # "squad story", "story card", ...: answered in code before any model call (SQUAD_STORY only).
    story_turn = chat.SQUAD_STORY and chat.is_story_request(prompt)
    user_message = {"role": "user", "content": prompt}
    if story_turn:
        user_message["local"] = True  # kept in the chat, never sent to the model
    st.session_state.messages.append(user_message)
    with st.chat_message("user"):
        st.markdown(shown(prompt))

    if story_turn:
        message = add_story_turn(index_offset=0)
        with st.chat_message("assistant"):
            st.markdown(message["content"])
            render_extras(message, len(st.session_state.messages))
        st.session_state.messages.append(message)
        voice.say(message["content"])  # spoken turns only
    else:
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
            user_messages = customer_texts()
            tone_now = tone_dial.read_tone(user_messages, toggle, st.session_state.saved_tone,
                                           group_size=chat.chat_facts(user_messages)[2])
            tone_now["hinglish"] = tone_dial.writes_hinglish(user_messages)  # light Hinglish for friendly parts only
            # Never the same joke or meme card twice in one chat: what was already shown, from the saved chat.
            tone_now["used_punchlines"] = [m["punchline"] for m in st.session_state.messages if m.get("punchline")]
            tone_now["used_memes"] = [m["meme"] for m in st.session_state.messages if m.get("meme")]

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
            if chat.TONE_MODE:
                message["gate_open"] = details.get("gate_reason") == "ok"  # drives the fun chips and the quiz
            if details.get("punchline"):
                message["punchline"] = details["punchline"]
            if details.get("meme_situation"):
                message["meme"] = details["meme_situation"]  # at most one meme card per reply
            if details.get("plan"):
                message["plan"] = details["plan"]
                st.session_state.story_plan = details["plan"]  # a story source for this chat (hold or priced plan)
            render_extras(message, len(st.session_state.messages))

        st.session_state.messages.append(message)
        # Spoken turns only: plays the reply in the voice panel. Only the guarded reply is spoken (never the punchline
        # or meme). say() reruns by itself on a spoken turn, so it must come before the tone rerun below; the pending
        # tone_force_plain flag is still applied at the top of that rerun.
        voice.say(shown(reply))
        if st.session_state.get("tone_force_plain"):
            st.rerun()  # redraw the selector as "Straight answers"
        if chat.SQUAD_STORY and not has_source and current_story_source() is not None:
            st.rerun()  # this turn made a booking or plan: enable the Squad Story button at the top
    if chat.TONE_MODE:
        st.rerun()  # redraw so the quick-reply chips show under the new reply
