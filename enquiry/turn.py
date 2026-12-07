"""One chat turn: what the tools did (TurnLog) and the wrappers that bind, track and normalise tool calls."""
from __future__ import annotations

import functools
import inspect
import re
from typing import Any, Callable, Sequence

import db
from enquiry.data import DATA, _find_activity
from enquiry.facts import _activities_in, age_like_numbers, chat_facts
from enquiry.logs import _log
from enquiry.tools import _find_slot

# Tools that take the customer's identity, and the argument names the session values replace.
IDENTITY_ARGS = {
    "check_slots": {"exclude_phone": "phone"},
    "save_enquiry": {"phone": "phone", "customer_name": "name"},
    "save_customer_memory": {"phone": "phone", "name": "name"},
    "request_owner_action": {"phone": "phone", "name": "name"},
    "lookup_customer": {"phone": "phone"},
}



def bind_tools_to_customer(tools: list[Callable], customer: dict | None) -> list[Callable]:
    """Copies of the tools that always use the logged-in customer's phone and name, whatever the model passed.
    Built per turn, so concurrent sessions never share an identity. Same name, docstring and signature
    (functools.wraps), so Gemini sees exactly the same tool declarations."""
    if not customer:
        return list(tools)
    bound = []
    for tool in tools:
        overrides = IDENTITY_ARGS.get(tool.__name__)
        if not overrides:
            bound.append(tool)
            continue

        def make(tool=tool, overrides=overrides):
            params = list(inspect.signature(tool).parameters)

            @functools.wraps(tool)
            def wrapper(*args, **kwargs):
                kwargs.update(zip(params, args, strict=False))  # positional -> keyword
                for arg, key in overrides.items():
                    given = kwargs.get(arg)
                    if key == "phone" and given and db.valid_phone(given) != customer["phone"]:
                        _log(f"{tool.__name__}: ignored model-supplied phone, using the session phone")
                    kwargs[arg] = customer[key]
                return tool(**kwargs)
            return wrapper
        bound.append(make())
    return bound



NO_REPLY_SENT = "(no reply sent)"



# Tools whose results this turn are recorded: enquiry writers (results carry "enquiry_id" and "action") and
# check_rules (its verdict is enforced on the final reply by guard_reply).
ENQUIRY_TOOLS = ("save_enquiry", "request_owner_action", "check_rules", "check_slots")



class TurnLog:
    """Per customer message: what the tools did, so the final reply can be checked and stored afterwards."""

    def __init__(self):
        self.touched = {}  # enquiry_id -> True if created or changed during this turn (False: "unchanged" repeat)
        self.rules = []  # every check_rules result this turn
        self.saved_enquiry = False  # save_enquiry saved this turn (it enforces the rules itself)
        self.save_attempted = False  # save_enquiry was called this turn, saved or not
        self.save_refused_rules = False  # ... and refused because someone is outside a limit
        self.owner_bound = False  # something went to the owner this turn (request_owner_action, needs_owner save)
        self.held = None  # {"activity", "date", "time", "group_size", "hold"} when save_enquiry held places
        self.capacity = None  # the last save_enquiry refusal for lack of places: slot, group and slots that fit
        self.slot_lookups = []  # every check_slots result this turn (shown as slot cards under the reply)

    def record(self, result: Any, tool_name: str | None = None, call_args: dict | None = None) -> None:
        """Remember what one tool call returned this turn (verdicts, holds, owner hand-offs, slots)."""
        if tool_name == "save_enquiry" and isinstance(result, dict):
            self.save_attempted = True
            if result.get("reason") == "capacity" and call_args:
                self.capacity = {"activity": call_args.get("activity"), "date": call_args.get("date"),
                                 "time": call_args.get("time"), "group_size": call_args.get("group_size"),
                                 "remaining": result.get("remaining", 0),
                                 "slots_that_fit": result.get("slots_that_fit") or []}
            self.save_refused_rules = self.save_refused_rules or result.get("reason") == "rules"
            if result.get("saved") and result.get("status") == "needs_owner":
                self.owner_bound = True
            if result.get("saved") and result.get("hold") and call_args:
                self.held = {"activity": call_args.get("activity"), "date": call_args.get("date"),
                             "time": call_args.get("time"), "group_size": call_args.get("group_size"),
                             "hold": result["hold"]}
        if tool_name == "request_owner_action" and isinstance(result, dict) and result.get("saved"):
            self.owner_bound = True
        if tool_name == "check_rules":
            if isinstance(result, dict) and result.get("verdict"):
                self.rules.append(result)
            return
        if tool_name == "check_slots":
            if isinstance(result, dict) and not result.get("error"):
                self.slot_lookups.append(result)
            return
        if isinstance(result, dict) and result.get("saved") and result.get("enquiry_id"):
            changed = result.get("action") != "unchanged"
            self.touched[result["enquiry_id"]] = self.touched.get(result["enquiry_id"], False) or changed
            if tool_name == "save_enquiry":
                self.saved_enquiry = True



def track_enquiry_tools(tools: list[Callable], turn: TurnLog) -> list[Callable]:
    """Copies of the tools that record every enquiry save_enquiry / request_owner_action wrote this turn.
    functools.wraps keeps the name, docstring and signature, so Gemini sees the same declarations."""
    tracked = []
    for tool in tools:
        if tool.__name__ not in ENQUIRY_TOOLS:
            tracked.append(tool)
            continue

        def make(tool=tool):
            params = list(inspect.signature(tool).parameters)

            @functools.wraps(tool)
            def wrapper(*args, **kwargs):
                result = tool(*args, **kwargs)
                call_args = {**dict(zip(params, args, strict=False)), **kwargs}
                turn.record(result, tool.__name__, call_args)
                if (tool.__name__ == "save_enquiry" and isinstance(result, dict) and result.get("saved")
                        and result.get("enquiry_id")):
                    # For the owner's card only: the ages and weights this save was checked with.
                    db.set_people(result["enquiry_id"], call_args.get("ages"), call_args.get("weights_kg"))
                return result
            return wrapper
        tracked.append(make())
    return tracked



GROUP_TOOLS = ("check_rules", "save_enquiry")



def bind_stated_group_size(tools: list[Callable], customer_messages: Sequence[str]) -> list[Callable]:
    """Copies of check_rules / save_enquiry that never take an age as the group size. If the model passes a group
    size that the customer only ever wrote as an age ("we're 5 friends, all around 20" -> group_size 20), the size
    the customer stated is used instead (5), or none if they stated none (then the rules ask for it). A real group
    size is never changed, so groups of 10 or more still go to the owner. Same declarations (functools.wraps)."""
    customer_messages = [m for m in customer_messages if m]
    stated = chat_facts(customer_messages)[2]
    ages = age_like_numbers(customer_messages)
    out = []
    for tool in tools:
        if tool.__name__ not in GROUP_TOOLS:
            out.append(tool)
            continue

        def make(tool=tool):
            params = list(inspect.signature(tool).parameters)

            @functools.wraps(tool)
            def wrapper(*args, **kwargs):
                kwargs.update(zip(params, args, strict=False))
                given = kwargs.get("group_size")
                if isinstance(given, (int, float)) and int(given) in ages and int(given) != stated:
                    _log(f"{tool.__name__}: group_size {given} is an age the customer gave; using {stated}")
                    kwargs["group_size"] = stated
                return tool(**kwargs)
            return wrapper
        out.append(make())
    return out



TIME_RE = re.compile(r"^\s*(\d{1,2})(?:[:.](\d{2}))?\s*([ap])\.?\s*m?\.?\s*$|^\s*(\d{1,2})[:.](\d{2})\s*$", re.I)



def normalise_activity(value: object) -> object:
    """An activity id from what the model passed: the id, the name, or a short form ("River Rafting", "Rafting").
    Unchanged if it does not point to exactly one activity."""
    if not isinstance(value, str) or _find_activity(value):
        return value
    text = value.strip().lower()
    for a in DATA["activities"]:
        if text in (a["id"], a["name"].lower()):
            return a["id"]
    found = _activities_in(text)
    return found[0]["id"] if len(found) == 1 else value



def normalise_time(activity_id: str, date: str | None, value: object) -> object:
    """A slot time from what the model passed ("11:00 AM", "11am", "11.00", "3 PM" -> "11:00" / "15:00"), only if a
    slot with that time exists for this activity and date. Otherwise unchanged."""
    if not isinstance(value, str) or not value.strip() or _find_slot(activity_id, date, value):
        return value
    m = TIME_RE.match(value)
    if not m:
        return value
    if m.group(4):
        hour, minute, half = int(m.group(4)), int(m.group(5)), None
    else:
        hour, minute, half = int(m.group(1)), int(m.group(2) or 0), m.group(3).lower()
    if half == "p" and hour < 12:
        hour += 12
    if half == "a" and hour == 12:
        hour = 0
    candidate = f"{hour:02d}:{minute:02d}"
    return candidate if hour < 24 and minute < 60 and _find_slot(activity_id, date, candidate) else value



def normalise_tool_args(tools: list[Callable]) -> list[Callable]:
    """Copies of the tools whose activity and time arguments are normalised to the data's own values, so "River
    Rafting" at "11:00 AM" is the same slot as rafting at 11:00. Values that match nothing are passed through
    unchanged (the tools then refuse or save as before). Same declarations (functools.wraps)."""
    out = []
    for tool in tools:
        params = list(inspect.signature(tool).parameters)
        keys = [k for k in ("activity", "activity_id") if k in params]
        if not keys:
            out.append(tool)
            continue

        def make(tool=tool, params=params, key=keys[0]):
            @functools.wraps(tool)
            def wrapper(*args, **kwargs):
                kwargs.update(zip(params, args, strict=False))
                if key in kwargs:
                    fixed = normalise_activity(kwargs[key])
                    if fixed != kwargs[key]:
                        _log(f"{tool.__name__}: activity {kwargs[key]!r} -> {fixed!r}")
                    kwargs[key] = fixed
                if "time" in kwargs:
                    fixed = normalise_time(kwargs.get(key), kwargs.get("date"), kwargs["time"])
                    if fixed != kwargs["time"]:
                        _log(f"{tool.__name__}: time {kwargs['time']!r} -> {fixed!r}")
                    kwargs["time"] = fixed
                return tool(**kwargs)
            return wrapper
        out.append(make())
    return out



def _store_bot_reply(turn, reply):
    """Write the final reply onto every enquiry touched this turn. Without a final reply (503s, fallbacks
    failed, an error), mark the rows created or changed this turn "(no reply sent)"; an unchanged repeat keeps
    the reply it already had. Never raises: a failure here must not stop the customer seeing the reply."""
    try:
        if reply:
            db.set_bot_reply(list(turn.touched), reply)
        else:
            db.set_bot_reply([i for i, changed in turn.touched.items() if changed], NO_REPLY_SENT)
    except Exception as e:
        _log(f"Could not store the bot reply on enquiries {list(turn.touched)}: {type(e).__name__}: {e}")
