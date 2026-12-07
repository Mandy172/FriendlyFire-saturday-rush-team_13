"""Tone dial: reads how the customer writes and decides plain or fun. Pure functions, no AI calls, no Streamlit.

Only the style of the customer's own messages and the explicit toggle are used. Nothing here infers or uses a
customer's age, gender, language, region or anything else about who they are.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable, Sequence

JOKES_PATH = Path(__file__).parent / "data" / "jokes.json"

TOGGLES = ("auto", "plain", "fun")
PREFS = ("plain", "fun")  # the only values ever saved as tone_pref
# Situations that may add a meme card (level 2). Other situations only get one light line (level 1).
MEME_SITUATIONS = ("broke", "nervous", "big_group", "indecisive")

# ---------- signals ----------

EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF]")
SLANG_RE = re.compile(r"\b(bro+|bruh|yaar|yar|lol+|lmao+|rofl|haha+|hehe+|dude|omg|ya+y|woo+|bhai|machaa?n)\b", re.I)
EXCLAIM_RE = re.compile(r"!{2,}|\?!|!\?")
HINGLISH_RE = re.compile(
    r"\b(yaar|bhai|kya|kyu|kyun|hai|hain|nahi|nahin|chalo|accha|acha|kitna|kitne|paisa|paise|bas|ekdum|mast|"
    r"scene|jugaad|chalte|karo|karna|karu|apun|mera|meri|humko|hume|mujhe|lagta|bindaas)\b", re.I)
SELF_JOKE_RE = re.compile(
    r"\b(i'?m|im|i am|we'?re|we are)\s+(so\s+|super\s+|totally\s+|kinda\s+)?(broke|poor|scared|nervous|terrified|chicken)\b"
    r"|\bbudget\s+(is\s+)?(zero|0|tight|nil)\b|\bpaisa\s+nahi\b|\bdar\s+lag", re.I)

POLITE_RE = re.compile(r"\b(please|pls|kindly|sir|madam|ma'?am|regards|thank you)\b", re.I)
EXPLICIT_PLAIN_RE = re.compile(
    r"\b(just tell me|tell me directly|directly|short answer|be serious|no jokes?|stop joking|without jokes?|"
    r"straight answer|keep it short|just the price|no banter|no memes?)\b", re.I)
INFO_QUESTION_RE = re.compile(r"\b(price|prices|cost|costs|how much|rate|rates|fee|fees|timing|timings|time|slot|slots|"
                              r"when|open|hours|available|availability)\b", re.I)


def _texts(messages):
    """Customer message texts: accepts plain strings or chat dicts ({"role", "content"}, user ones only)."""
    out = []
    for m in messages or []:
        if isinstance(m, dict):
            if m.get("role", "user") == "user":
                out.append(str(m.get("content") or ""))
        else:
            out.append(str(m or ""))
    return out


def playful_signals(text: str) -> int:
    """Number of playful signals in one message (each emoji, slang word, exclamation chain, self-joke; casual
    Hinglish counts once)."""
    text = text or ""
    count = len(EMOJI_RE.findall(text)) + len(SLANG_RE.findall(text)) + len(EXCLAIM_RE.findall(text))
    count += len(SELF_JOKE_RE.findall(text))
    if writes_hinglish([text]):
        count += 1
    return count


def plain_signals(text: str) -> int:
    """Number of plain signals in one message: polite or formal words, a formal full sentence, a price or timing
    question with no chit-chat, or an explicit request for plain answers."""
    text = (text or "").strip()
    count = len(POLITE_RE.findall(text))
    if explicit_plain_request(text):
        count += 2
    no_chat = not (EMOJI_RE.search(text) or SLANG_RE.search(text) or EXCLAIM_RE.search(text))
    words = text.split()
    if no_chat and len(words) >= 8 and text[:1].isupper() and text[-1:] in ".?":
        count += 1  # formal full sentence
    if no_chat and INFO_QUESTION_RE.search(text) and not SELF_JOKE_RE.search(text):
        count += 1  # price or timing question, no chit-chat
    return count


def explicit_plain_request(text: str) -> bool:
    """True for "just tell me", "directly", "short answer", "be serious", "no jokes" and similar."""
    return bool(EXPLICIT_PLAIN_RE.search(text or ""))


def writes_hinglish(messages: Sequence[str]) -> bool:
    """True when the customer's own messages contain at least two casual Hinglish words (or one in a short
    message). Used only to mirror their writing style in a joke line, never to infer anything about them."""
    for text in _texts(messages):
        hits = HINGLISH_RE.findall(text)
        if len(hits) >= 2 or (hits and len(text.split()) <= 4):
            return True
    return False


# ---------- situations ----------

SITUATION_RES = {
    "broke": re.compile(r"\b(broke|poor|cheap|cheapest|low budget|tight budget|budget|no money|paisa nahi|kam paise|"
                        r"student budget|affordable|save money)\b", re.I),
    "nervous": re.compile(r"\b(scared|nervous|afraid|anxious|fear|terrified|darr?|dar lag|chicken)\b", re.I),
    "indecisive": re.compile(r"\b(can'?t decide|cannot decide|confused|which one|not sure which|either|kya karu|"
                             r"help me (pick|choose|decide)|undecided)\b", re.I),
    "first_timer": re.compile(r"\b(first time|first-timer|first timer|never (done|tried)|beginner|newbie)\b", re.I),
    "celebrating": re.compile(r"\b(birthday|bday|anniversary|celebrat\w*|bachelor\w*|farewell|promotion|reunion)\b", re.I),
}
GROUP_SIZE_RE = re.compile(r"\b(\d{1,2})\s*(?:people|persons|pax|of us|friends|log)\b|\bgroup of\s+(\d{1,2})\b"
                           r"|\bwe(?:'re| are)\s+(\d{1,2})\b(?!\s*(?:kg|years?|yrs?))", re.I)
BIG_GROUP = 6


def detect_situation(messages: Sequence[str], group_size: int | None = None) -> str | None:
    """The situation the chat is in, newest message first: "broke", "nervous", "big_group", "indecisive",
    "first_timer", "celebrating", or None. Read from what the customer wrote, not from who they are."""
    texts = _texts(messages)
    for text in reversed(texts):
        for name in ("broke", "nervous", "indecisive"):
            if SITUATION_RES[name].search(text):
                return name
        sizes = [int(n) for m in GROUP_SIZE_RE.finditer(text) for n in m.groups() if n]
        if sizes and sizes[-1] >= BIG_GROUP:
            return "big_group"
        for name in ("first_timer", "celebrating"):
            if SITUATION_RES[name].search(text):
                return name
    if group_size and group_size >= BIG_GROUP:
        return "big_group"
    return None


# ---------- the dial ----------

def _fun(level_situation, reason):
    level = 2 if level_situation in MEME_SITUATIONS else 1
    return {"mode": "fun", "level": level, "reason": reason}


def _plain(reason):
    return {"mode": "plain", "level": 0, "reason": reason}


def read_tone(messages: Sequence[str], toggle: str = "auto", saved_pref: str | None = None,
              group_size: int | None = None) -> dict:
    """Decide the tone for the next reply.

    messages: the customer's messages in this chat, oldest first (strings, or chat dicts).
    toggle: "auto", "plain" or "fun" from the UI. "plain" and "fun" beat every signal.
    saved_pref: "plain", "fun" or None from customer memory. Only the starting point, and only when toggle is "auto".
    Returns {"mode": "plain" | "fun", "level": 0 | 1 | 2, "reason": str}.
    """
    texts = _texts(messages)
    situation = detect_situation(texts, group_size)
    toggle = toggle if toggle in TOGGLES else "auto"
    if toggle == "plain":
        return _plain("customer picked Straight answers")
    if toggle == "fun":
        return _fun(situation, "customer picked Make it fun")

    if any(explicit_plain_request(t) for t in texts):
        return _plain("customer asked for plain answers; plain for the rest of the chat")
    if saved_pref == "plain":
        return _plain("saved preference: straight answers")
    if saved_pref == "fun":
        return _fun(situation, "saved preference: make it fun")

    playful = sum(playful_signals(t) for t in texts)
    plain = sum(plain_signals(t) for t in texts)
    score = playful - plain
    if len(texts) <= 1:
        if score >= 2:
            return _fun(situation, f"first message has {playful} playful signals")
        return _plain("first reply is plain unless the first message is clearly playful")
    if score >= 2:
        return _fun(situation, f"{playful} playful signals across the chat")
    return _plain("not enough playful signals")


# ---------- humour gate ----------

GATE_RES = {
    "medical": re.compile(r"\b(medical|medicine|medication|doctor|injur\w*|asthma|heart|surgery|operation|diabet\w*|"
                          r"epilep\w*|seizure|blood pressure|bp|back pain|fracture|disab\w*|condition|allerg\w*|"
                          r"sick|ill|health)\b", re.I),
    "pregnancy": re.compile(r"\b(pregnan\w*|expecting a baby|trimester)\b", re.I),
    "weather": re.compile(r"\b(weather|rain\w*|monsoon|storm\w*|flood\w*|water level|currents|strong current|river current|wind\w*|"
                          r"lightning|thunder\w*|cyclone|is it safe|river safe|safe to|safety|unsafe|danger\w*|drown\w*)\b",
                          re.I),
    "refund": re.compile(r"\b(refund\w*|money back|chargeback)\b", re.I),
    "payment": re.compile(r"\b(pay|pays|paying|paid|payment\w*|upi|gpay|paytm|phonepe|credit card|debit card|"
                          r"card payment|bank transfer|deposit|advance payment|transaction\w*|invoice|receipt)\b", re.I),
    "cancel": re.compile(r"\b(cancel\w*)\b", re.I),
    "complaint": re.compile(r"\b(complain\w*|bad experience|rude|unhappy|disappointed|worst|angry|terrible|"
                            r"not happy|scam|cheated)\b", re.I),
}


def humour_gate(user_text: str, reply: str, *, rules_no: bool = False, owner_bound: bool = False,
                is_error: bool = False) -> tuple[bool, str]:
    """(allowed, reason). Humour is OFF, in every tone including "Make it fun", for a check_rules "no", medical or
    pregnancy questions, weather or river-safety questions, refunds, payments, cancellations, complaints, anything sent to
    the owner, and any error or busy message. Checks the customer's latest message and the reply."""
    if is_error:
        return False, "error or busy message"
    if rules_no:
        return False, "rules said no"
    if owner_bound:
        return False, "sent to the owner"
    for name, pattern in GATE_RES.items():
        if pattern.search(user_text or "") or pattern.search(reply or ""):
            return False, f"{name} topic"
    return True, "ok"


# ---------- jokes ----------

_JOKES = None


def load_jokes(path: Path | str = JOKES_PATH) -> dict:
    """The joke bank (data/jokes.json), loaded once."""
    global _JOKES
    if _JOKES is None or path != JOKES_PATH:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if path != JOKES_PATH:
            return data
        _JOKES = data
    return _JOKES


def pick_punchline(situation: str | None, hinglish: bool = False, seed: int = 0, jokes: dict | None = None,
                   used: Iterable[str] = ()) -> str | None:
    """One line from data/jokes.json for this situation ("general" if none). Hinglish lines only when the
    customer writes in Hinglish. Rotates through the list from the seed (the chat length) and skips lines already
    shown in this chat (used); falls back to unused "general" lines, then None. Never repeats a line."""
    jokes = jokes or load_jokes()
    used = set(used or ())
    for name in (situation or "general", "general"):
        entry = jokes["situations"].get(name) or jokes["situations"]["general"]
        lines = (entry.get("hinglish") if hinglish else None) or entry["en"]
        for i in range(len(lines)):
            line = lines[(seed + i) % len(lines)]
            if line not in used:
                return line
    return None


def decorations(tone: dict, gate_allowed: bool, situation: str | None, hinglish: bool = False, seed: int = 0,
                used_punchlines: Iterable[str] = (), used_memes: Iterable[str] = ()) -> dict:
    """What to add to a reply: {"punchline": str | None, "meme": bool}. Plain mode, a closed gate or level 0 add
    nothing. Level 1: one light line. Level 2: one light line plus one meme card, only for a meme situation."""
    if not gate_allowed or not tone or tone.get("mode") != "fun" or tone.get("level", 0) < 1:
        return {"punchline": None, "meme": False}
    # One card per situation, so a situation whose card was already shown in this chat gets no second card.
    meme = tone.get("level") == 2 and situation in MEME_SITUATIONS and situation not in set(used_memes or ())
    return {"punchline": pick_punchline(situation, hinglish, seed, used=used_punchlines), "meme": meme}


BRAND_LINE = "from I can't to I just did"

TONE_PROMPTS = {
    "plain": ("TONE (style only; never changes RULES)\n"
              "- The customer wants straight answers. Put the direct answer in the first line, keep the reply short, "
              "no jokes, punchlines, emoji or banter.\n"
              "- If check_rules returned a verdict, still start from its verdict_text."
              "\n- When you look up slots, the app shows them as cards under your reply: sum them up in one line instead of listing every slot."),
    "fun": ("TONE (style only; never changes RULES)\n"
            "- The customer is chatty and relaxed, likely a young first-timer planning a trip with friends. Be short, "
            "warm and casual, with one or two emoji.\n"
            "- A nervous first-timer: say first-timers are welcome, and reassure them only with facts in DATA (the "
            "activity's safety_note, limits, duration). Never invent equipment, guides, training or safety facts.\n"
            "- Do NOT write jokes or punchlines yourself: the app adds at most one light line when it is appropriate.\n"
            "- No emoji and no playfulness about safety, ages, weights, medical questions, pregnancy, weather, refunds, "
            "payments, cancellations or complaints. Reply in English.\n"
            "- If check_rules returned a verdict, still start from its verdict_text."
            "\n- When you look up slots, the app shows them as cards under your reply: sum them up in one line instead of listing every slot."),
}

HINGLISH_PROMPT = ("- The customer writes in Hinglish: you may write the friendly parts (greeting, encouragement) in "
                   "light Hinglish, in Roman letters. Every safety or booking verdict (age, weight, slot, places left, "
                   "owner hand-over) stays in plain English, copied from verdict_text, in the same reply.")


def prompt_section(tone: dict | None) -> str:
    """The tone instructions added to the system prompt for this turn."""
    tone = tone or {}
    text = TONE_PROMPTS.get(tone.get("mode"), "")
    if text and tone.get("mode") == "fun" and tone.get("hinglish"):
        text = text.replace(" Reply in English.", "") + "\n" + HINGLISH_PROMPT
    return text


# ---------- quick-reply chips and the "Which squad are you?" quiz (code only, no model call) ----------

# (label, message sent). The message goes through exactly the same path as typing it.
CHIPS = (("I'm a first-timer", "I'm a first-timer"),
         ("Plan for my group", "Plan for my group"),
         ("What does it cost?", "What does it cost?"))
FUN_CHIPS = (("Surprise me ✨", "Surprise me"),)  # shown only when the humour gate is open and not Straight answers
QUIZ_CHIP = "Which squad are you? 🎲"
QUIZ_LABEL = "for fun, not real data"

# Four questions; every option points at an activity id in data/resort.json ("cheapest" = lowest price in the data).
QUIZ = (
    ("Your squad's energy?", (("Full send", "rafting"), ("Chill but curious", "kayaking"), ("Quick thrill", "zipline"))),
    ("Water or no water?", (("Bring on the river", "rafting"), ("Calm lake, please", "kayaking"),
                            ("Stay dry", "zipline"))),
    ("The night plan?", (("Campfire and stars", "camping"), ("Early night, big day", "rafting"),
                         ("Whatever's fun", "zipline"))),
    ("Budget mood?", (("Keep it cheap", "cheapest"), ("Worth it for the story", "rafting"),
                      ("Split it and chill", "camping"))),
)
SQUAD_TYPES = {"rafting": "The Rapid Riders", "kayaking": "The Lake Drifters", "zipline": "The Sky Screamers",
               "camping": "The Campfire Crew"}


def quiz_result(answers: Sequence[int], data: dict) -> dict:
    """answers: the chosen option index for each question. Returns {"squad", "activity_id", "activity_name",
    "price"}: the activity with the most votes (ties go to data order). Only activities in data are suggested."""
    activities = {a["id"]: a for a in data["activities"]}
    cheapest = min(activities.values(), key=lambda a: a["price_per_person_inr"])["id"]
    votes = {}
    for (_, options), pick in zip(QUIZ, answers, strict=False):
        target = options[pick][1]
        target = cheapest if target == "cheapest" else target
        if target in activities:
            votes[target] = votes.get(target, 0) + 1
    order = list(activities)
    best = max(order, key=lambda a: (votes.get(a, 0), -order.index(a))) if votes else order[0]
    activity = activities[best]
    return {"squad": SQUAD_TYPES.get(best, "The Squad"), "activity_id": best, "activity_name": activity["name"],
            "price": activity["price_per_person_inr"]}


def quiz_plan_message(result: dict) -> str:
    """The message the "Plan it for us" button sends through the normal chat path."""
    return f"Plan it for us: {result['activity_name']}"
