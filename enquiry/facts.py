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



# "ages and weights 18 19 and 50 60": the ages first, then the weights, in one list (kg optional).
AGES_WEIGHTS_RE = re.compile(r"\bages?\s*(?:and|&|/|,)\s*weights?\s*(?:are|is|:|-|of)?\s*"
                             r"((?:\d{1,3}(?:\.\d+)?\s*(?:kgs?|kilos?|kilograms?)?\s*(?:,|and|&)?\s*)+)", re.I)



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
    ages, paired = [], []
    both = AGES_WEIGHTS_RE.search(text)
    if both:
        numbers = re.findall(r"\d{1,3}(?:\.\d+)?", both.group(1))
        if numbers and len(numbers) % 2 == 0:  # an even list: first half ages, second half weights
            half = len(numbers) // 2
            ages, paired = [int(float(x)) for x in numbers[:half]], [float(x) for x in numbers[half:]]
            text = text[:both.start()] + " " + text[both.end():]
    for pattern in AGE_RES:
        for m in pattern.finditer(text):
            ages += [int(x) for x in re.findall(r"\d{1,2}", m.group(1))]
    weights = paired + [float(m.group(1)) for m in WEIGHT_RE.finditer(text)]
    sizes = [int(m.group(1)) for p in GROUP_RES for m in p.finditer(text)]
    size = sizes[-1] if sizes else None
    if size and ALL_RE.search(text):  # "for 6, all age 20, 60 kg"
        if len(ages) == 1:
            ages = ages * size
        if len(weights) == 1:
            weights = weights * size
    return ages, weights, size



# The answer to "Is the 12-year-old coming too?". A no is checked first ("no, he's not coming").
COMING_NO_RE = re.compile(r"^\W*(no|nope|nah|nahi|nahin|na)\b|\b(not coming|isn'?t coming|aren'?t coming|won'?t come"
                          r"|not joining|isn'?t joining|staying (home|back)|nahi aa|just (the )?(two|2|three|3|us|adults)"
                          r"|only (the )?(two|2|three|3|us|adults)|without (him|her|them|the (kid|child)))\b", re.I)
COMING_YES_RE = re.compile(r"^\W*(yes|yeah|yep|yup|haan|haa|han|ha|haanji|ji haan|ji|sure|ofc|of course|bilkul|correct"
                           r"|right)\b|\b(coming|joining|comes along|aa raha|aa rahi|aayega|aayegi)\b", re.I)


def coming_answer(text: str) -> bool | None:
    """The customer's answer to "Is the 12-year-old coming too?": True, False, or None when it is not clear."""
    if COMING_NO_RE.search(text or ""):
        return False
    if COMING_YES_RE.search(text or ""):
        return True
    return None


def _not_in(earlier, group):
    """Ages from the earlier list that the new group does not account for (a multiset difference)."""
    left = list(group)
    out = []
    for age in earlier:
        if age in left:
            left.remove(age)
        else:
            out.append(age)
    return out


def _walk_facts(customer_messages):
    """Ages, weights, group size and the ages still waiting for a "coming too?" answer, oldest message first.
    A message that gives the whole group explicitly (as many ages as people) replaces the earlier ages. If an age
    mentioned earlier is left out of that group, and it was a single person's age (no group size yet) or a minor's,
    it is not dropped silently: it waits for the customer to say whether that person is coming. "Yes" adds them
    to the group (so the rules check them); "no" leaves the stated group; anything else keeps the question open."""
    ages, weights, size, pending = [], [], None, []
    for message in customer_messages:
        if pending:
            answer = coming_answer(message)
            if answer:
                ages, size = ages + pending, (size or len(ages)) + len(pending)
            if answer is not None:
                pending = []
        a, w, n = facts_from_message(message)
        if n is None and size:
            n = size + added_people(message) if added_people(message) else None
        if a and n and len(a) == n:
            left_out = _not_in(ages, a)
            if left_out and (size is None or any(x < 18 for x in left_out)):
                pending = left_out
        ages, weights, size = a or ages, w or weights, n or size
    return ages, weights, size, pending


def chat_facts(customer_messages: Sequence[str]) -> tuple[list[int], list[float], int | None]:
    """The per-chat record: latest stated ages, weights and group size across the customer's messages in this chat
    (oldest first). A later message that states a value replaces the earlier one; see _walk_facts for an earlier
    age left out of a stated group. Built from the chat's own history, so it starts empty for every new chat and
    is gone after logout (the history is cleared)."""
    return _walk_facts(customer_messages)[:3]


def coming_too_pending(customer_messages: Sequence[str]) -> list[int]:
    """Ages mentioned earlier but left out of the group the customer stated, still waiting for a yes or no."""
    return _walk_facts([m for m in customer_messages if m])[3]


def answered_coming_too(customer_messages: Sequence[str]) -> bool:
    """True when the latest message answered "Is the ...-year-old coming too?" (yes or no)."""
    messages = [m for m in customer_messages if m]
    return bool(messages) and bool(coming_too_pending(messages[:-1])) and not coming_too_pending(messages)


def coming_too_question(ages: Sequence[int]) -> str:
    """The question asked in code before answering, e.g. "Is the 12-year-old coming too? ..."."""
    people = [f"the {age}-year-old" for age in ages]
    who = people[0] if len(people) == 1 else ", ".join(people[:-1]) + " and " + people[-1]
    verb = "Is" if len(people) == 1 else "Are"
    return (f"{verb} {who} coming too? Earlier you mentioned {who}, but this booking lists only the people you "
            "just gave. Please reply yes or no, so I check the rules for the right group.")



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
