"""Facts read from the customer's own messages in code (ages, weights, group size, activities, budget)."""
from __future__ import annotations

import re
from typing import Sequence

from enquiry.data import DATA

# Phrases that claim someone may do an activity.
CLAIM_RE = re.compile(r"\b(can (do|join|go|try|ride|take part|participate|raft|kayak|zip|zipline|camp)|could (do|join|go|try)"
                      r"|(would|will) be able to|(is|are) (allowed|eligible|old enough|fine|ok|okay|welcome)|fine to"
                      r"|meets? the (age|weight)|good to go|go ahead|no problem|absolutely|of course)\b", re.I)



# Replies that open with approval.
APPROVAL_START_RE = re.compile(r"(yes|yeah|yep|yup|sure|absolutely|of course|definitely|certainly|great news|good news"
                               # Hinglish (and casual) approval openers: a Hinglish "yes" is still a yes.
                               r"|haan|haa|han|ha|haanji|ji haan|bilkul|pakka|done|ho jayega|ho jaayega|ho jaega|chalega"
                               r"|chal jayega|mast|theek hai|thik hai|thik h|koi baat nahi|koi problem nahi|tension mat lo)\b",
                               re.I)



# Hinglish claims anywhere in a reply ("bilkul kar sakte ho", "ho jayega"): checked like the English CLAIM_RE.
HINGLISH_CLAIM_RE = re.compile(r"\b(bilkul|pakka|ho jayega|ho jaayega|ho jaega|chalega|chal jayega|koi problem nahi"
                               r"|kar sakt(a|e|i)( ho| hai| hain| h)?|ja sakt(a|e|i)( ho| hai| hain| h)?)\b", re.I)



# Words that show the claim is about a particular person (an age or a child).
PERSON_RE = re.compile(r"\b(\d{1,2})[- ]?(year|yr)s?\b|\b(kid|kids|child|children|son|daughter|teen|teenager|age|aged)\b", re.I)



# Activity names as customers type them, short forms included. Activities not listed match on their id.
ACTIVITY_WORDS = {
    "rafting": r"\b(river\s+)?raft(s|ing|er|ers)?\b",
    "kayaking": r"\bkayak(s|ing|er|ers)?\b",
    "zipline": r"\bzip(\s*-?\s*lin(e|es|ing))?\b",
    "camping": r"\bcamp(s|ing|site|er|ers)?\b",
}



_NOT_AGE = r"(?!\s*(kg|kgs|kilo|kilos|kilograms?|people|persons|pax|of us|am|pm|[:.]\d|dec|december|th\b))"



AGE_RES = [
    re.compile(r"\b(\d{1,2})\s*-?\s*(years?|yrs?|yo|y/o|y\.o\.)\b", re.I),                    # 12-year-old, 12 yo, 12 yrs
    # age 12, ages 20, 21 and 22 (a number followed by kg is a weight, not an age)
    re.compile(r"\b(?:age|aged|ages)\s*(?:of\s*)?((?:\d{1,2}\s*(?:,|and|&)\s*)*\d{1,2})\b(?!\s*(?:kg|kgs|kilo))", re.I),
    re.compile(r"\bwe(?:'re| are)\s+((?:\d{1,2}\s*(?:,|and|&)\s*)+\d{1,2})\b(?!\s*(?:kg|kgs|kilo))", re.I),  # we are 25 and 26
    re.compile(r"\b(?:i'?m|i am|he'?s|he is|she'?s|she is)\s+(?:now\s+|actually\s+|only\s+)?(\d{1,2})\b" + _NOT_AGE, re.I),  # I'm 25, she is 15
    re.compile(r"\b(?:daughter|son|child|kid|boy|girl)(?:'s| is)\s+(?:now\s+|actually\s+|only\s+)?(\d{1,2})\b" + _NOT_AGE, re.I),  # my daughter is 12
]



WEIGHT_RE = re.compile(r"\b(\d{2,3}(?:\.\d+)?)\s*(?:kg|kgs|kilo|kilos|kilograms?)\b", re.I)



GROUP_RES = [
    re.compile(r"\bfor\s+(\d{1,2})\b" + _NOT_AGE, re.I),
    re.compile(r"\b(\d{1,2})\s*(?:people|persons|pax|of us|adults|kids|children)\b", re.I),
    re.compile(r"\bgroup of\s+(\d{1,2})\b", re.I),
    re.compile(r"\bwe(?:'re| are)(?: now)?\s+(\d{1,2})\b(?!\s*(?:,|and|&)\s*\d)" + _NOT_AGE, re.I),  # we are 9
    re.compile(r"\bwe(?:'ll| will)(?: now)?\s+be\s+(\d{1,2})\b" + _NOT_AGE, re.I),  # we'll be 3
    re.compile(r"\bmake it\s+(\d{1,2})\b" + _NOT_AGE, re.I),  # make it 4
    re.compile(r"(?<![\d,.])\b(\d{1,2})\s+(?:in total|total)\b", re.I),  # 6 in total
    re.compile(r"\btotal(?: of)?\s+(\d{1,2})\b" + _NOT_AGE, re.I),  # total of 6
]



_SMALL = {"one": 1, "a": 1, "another": 1, "two": 2, "three": 3, "four": 4, "five": 5, "1": 1, "2": 2, "3": 3, "4": 4,
          "5": 5}



# A group that grows without a new total: "add one more person", "two more friends are coming", "plus one".
MORE_RES = [
    re.compile(r"\badd(?:ing)?\s+(one|a|another|two|three|[1-5])\s+(?:more\s+)?(?:person|people|friends?|guys?|girls?)\b", re.I),
    re.compile(r"\b(one|another|two|three|four|five|[1-5])\s+more\s+(?:person|people|friends?|guys?|girls?|of us|joining|coming)\b", re.I),
    re.compile(r"\bplus\s+(one|two|three|[1-3])\b(?!\s*(?:kg|am|pm|:))", re.I),
    re.compile(r"\b(another)\s+(?:person|friend)\b", re.I),
]



def added_people(text: str) -> int:
    """People added without a new total ("one more friend is joining" -> 1), or 0."""
    for pattern in MORE_RES:
        m = pattern.search(text or "")
        if m:
            return _SMALL.get(m.group(1).lower(), 0)
    return 0



ALL_RE = re.compile(r"\b(all|each|everyone|every one|everybody)\b", re.I)



def _activities_in(text):
    found = []
    for a in DATA["activities"]:
        pattern = ACTIVITY_WORDS.get(a["id"], rf"\b{re.escape(a['id'])}\b")
        if re.search(pattern, text, re.I) or a["name"].lower() in text.lower():
            found.append(a)
    return found



def facts_from_message(text: str) -> tuple[list[int], list[float], int | None]:
    """Ages, weights and group size the customer stated in this message (parsed in code, never by the model)."""
    text = text or ""
    ages = []
    for pattern in AGE_RES:
        for m in pattern.finditer(text):
            ages += [int(x) for x in re.findall(r"\d{1,2}", m.group(1))]
    weights = [float(m.group(1)) for m in WEIGHT_RE.finditer(text)]
    sizes = [int(m.group(1)) for p in GROUP_RES for m in p.finditer(text)]
    size = sizes[-1] if sizes else None
    if size and ALL_RE.search(text):  # "for 6, all age 20, 60 kg"
        if len(ages) == 1:
            ages = ages * size
        if len(weights) == 1:
            weights = weights * size
    return ages, weights, size



def chat_facts(customer_messages: Sequence[str]) -> tuple[list[int], list[float], int | None]:
    """The per-chat record: latest stated ages, weights and group size across the customer's messages in this chat
    (oldest first). A later message that states a value replaces the earlier one. Built from the chat's own history,
    so it starts empty for every new chat and is gone after logout (the history is cleared)."""
    ages, weights, size = [], [], None
    for message in customer_messages:
        a, w, n = facts_from_message(message)
        if n is None and size:
            n = size + added_people(message) if added_people(message) else None
        ages, weights, size = a or ages, w or weights, n or size
    return ages, weights, size



# Numbers the customer gave as an age, not a head count: "all around 20", "about 19", "aged 21", "20ish", "20 saal".
AGE_LIKE_RE = re.compile(r"\b(?:around|about|approx\.?|approximately|roughly|aged?|ages|all|each|everyone|mostly)\s+"
                         r"(?:of\s+)?(\d{1,2})\b(?!\s*(?:people|persons|pax|of us|friends|adults|kids|members))"
                         r"|\b(\d{1,2})\s*(?:ish|-ish|years?|yrs?|yo|y/o|saal)\b", re.I)



def age_like_numbers(customer_messages: Sequence[str]) -> set[int]:
    """Every number the customer wrote as an age (parsed in code)."""
    found = set()
    for text in customer_messages:
        found |= {int(a or b) for a, b in AGE_LIKE_RE.findall(text or "")}
        found |= set(facts_from_message(text)[0])
    return found



# ---------- extras under a reply: tone decorations and the Squad Story plan (code only, no model) ----------

PRICE_RE = re.compile(r"(?:₹|\brs\.?|\binr)\s*\d|\d\s*(?:₹|rs\b|inr\b|rupees\b)|\bper person\b", re.I)



ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")



BUDGET_RES = [
    re.compile(r"\bbudget\b[^\d\n]{0,25}?(\d[\d,]{2,})", re.I),
    re.compile(r"(\d[\d,]{2,})\s*(?:rs|inr|rupees)?\s*(?:is (?:our|my) )?budget\b", re.I),
    re.compile(r"\b(?:under|below|within|max(?:imum)?|upto|up to)\s*(?:₹|rs\.?|inr)?\s*(\d[\d,]{2,})", re.I),
]



def budget_from_messages(customer_messages: Sequence[str]) -> int | None:
    """The latest budget the customer stated in this chat, in INR, or None. Parsed in code."""
    budget = None
    for text in customer_messages:
        for pattern in BUDGET_RES:
            for m in pattern.finditer(text or ""):
                value = int(m.group(1).replace(",", ""))
                if 100 <= value <= 10_000_000:
                    budget = value
    return budget
