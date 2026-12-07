"""Age, weight and group-size rules, checked in code (check_rules and the shared _evaluate_rules)."""
import re
from typing import Optional

from enquiry.data import DATA, _find_activity, _unknown_activity


def _range_text(lo, hi, unit):
    return f"{lo if lo is not None else 'no minimum'} to {hi if hi is not None else 'no maximum'} {unit}"



def check_rules(activity_id: str, ages: list[int], group_size: Optional[int] = None,
                weights_kg: Optional[list[float]] = None) -> dict:
    """Check whether someone can do an activity: every person's age and weight against the activity's limits, and
    the group size. Call this whenever the customer asks whether someone (e.g. their child) can do an activity
    without booking yet. When booking, do not call it: save_enquiry runs exactly the same check itself.

    Args:
        activity_id: Activity id from the data, e.g. "rafting", "kayaking", "zipline", "camping".
        ages: Age in years of each person, one entry per person, e.g. [12]. Empty list if not given.
        group_size: Optional. Number of people in the group. Leave out if the customer has not said.
        weights_kg: Optional. Weight in kg of each person, in the same order as ages. Leave out if not given.

    Returns:
        verdict ("yes", "no", "incomplete" or "owner"), allowed (true / false / null while something is missing),
        verdict_text and follow_up: START YOUR REPLY FROM verdict_text and never contradict it. Also per-person
        results, failing_people, missing_info and needs_owner.
    """
    activity = _find_activity(activity_id)
    if activity is None:
        return _unknown_activity(activity_id)
    ages = [a for a in (ages or []) if a is not None]
    weights = [w for w in (weights_kg or []) if w is not None]
    size_given = bool(group_size) and group_size >= 1
    size = group_size if size_given else max(len(ages), len(weights), 1)
    result = _evaluate_rules(activity, ages, size, weights)
    result.update(_rules_verdict(activity, result, ages, weights, size_given))
    if not size_given:
        result["group_size"] = None
    return result



# ---------- verdicts: every number comes from the activity data ----------

def _join(items):
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""



def _num(x):
    return f"{x:g}" if isinstance(x, float) else str(x)



def _age_limit_text(a):
    lo, hi = a["min_age"] if a["min_age"] else None, a["max_age"]
    if lo is not None and hi is not None:
        return f"ages {lo} to {hi}"
    if lo is not None:
        return f"minimum age {lo}"
    return f"maximum age {hi}" if hi is not None else ""



def _weight_limit_text(a):
    lo, hi = a["min_weight_kg"], a["max_weight_kg"]
    if lo is not None and hi is not None:
        return f"{_num(lo)} to {_num(hi)} kg"
    if lo is not None:
        return f"at least {_num(lo)} kg"
    return f"up to {_num(hi)} kg" if hi is not None else ""



def _limits_text(a):
    parts = [p for p in (_age_limit_text(a), _weight_limit_text(a)) if p]
    return ", ".join(parts) if parts else "no age or weight limits"



def _subject(person, group_size):
    if group_size == 1:
        return "your child" if person["age"] is not None and person["age"] < 18 else "this person"
    return f"person {person['person']}"



def _failure_clauses(activity, person, group_size):
    name, who = activity["name"], _subject(person, group_size)
    age, weight = person["age"], person["weight_kg"]
    min_age, max_age = activity["min_age"], activity["max_age"]
    min_w, max_w = activity["min_weight_kg"], activity["max_weight_kg"]
    clauses = []
    if age is not None and min_age and age < min_age:
        clauses.append(f"{name} needs a minimum age of {min_age}, and {who} is {_num(age)}")
    if age is not None and max_age is not None and age > max_age:
        clauses.append(f"{name} has a maximum age of {max_age}, and {who} is {_num(age)}")
    if weight is not None and min_w is not None and weight < min_w:
        clauses.append(f"{name} needs a minimum weight of {_num(min_w)} kg, and {who} weighs {_num(weight)} kg")
    if weight is not None and max_w is not None and weight > max_w:
        clauses.append(f"{name} has a maximum weight of {_num(max_w)} kg, and {who} weighs {_num(weight)} kg")
    return clauses



def _alternatives_text(activity, ages, weights):
    """Other activities whose limits fit what the customer has told us so far (from the data)."""
    size = max(len(ages), len(weights), 1)
    fits = [a for a in DATA["activities"]
            if a["id"] != activity["id"] and not _evaluate_rules(a, ages, size, weights)["failing_people"]]
    if not fits:
        return "If you'd like, I can pass an exception request to the owner."
    def short(a):
        name = re.sub(r"\s*\(.*\)\s*$", "", a["name"])
        return f"{name} (from age {a['min_age']})" if a["min_age"] else f"{name} (all ages)"
    return (f"{_join(short(a) for a in fits)} {'fits' if len(fits) == 1 else 'fit'} what you've told me. "
            f"Shall I check dates for {'it' if len(fits) == 1 else 'one of those'}?")



def _rules_verdict(activity, result, ages, weights, size_given):
    name, size = activity["name"], result["group_size"]
    if result["failing_people"]:
        clauses = [c for p in result["failing_people"] for c in _failure_clauses(activity, p, size)]
        text = "No. " + "; ".join(clauses) + ". Exceptions are decided by the owner."
        return {"verdict": "no", "allowed": False, "verdict_text": text,
                "follow_up": _alternatives_text(activity, ages, weights)}
    has_age = bool(activity["min_age"]) or activity["max_age"] is not None
    has_weight = activity["min_weight_kg"] is not None or activity["max_weight_kg"] is not None
    missing = []
    if has_age and len(ages) < size:
        missing.append(f"each person's age ({name}: {_age_limit_text(activity)})")
    if has_weight and len(weights) < size:
        missing.append(f"each person's weight ({name} allows {_weight_limit_text(activity)})")
    if not size_given:
        missing.append("your group size")
    if missing:
        given = []
        if ages:
            given.append(("age " if len(ages) == 1 else "ages ") + _join(_num(a) for a in ages))
        if weights:
            given.append(("weight " if len(weights) == 1 else "weights ") + _join(f"{_num(w)} kg" for w in weights))
        start = (f"So far so good: {' and '.join(given)} {'is' if len(ages) + len(weights) == 1 else 'are'} fine for "
                 f"{name} ({_limits_text(activity)}). " if given else f"I can't say yet whether {name} is possible. ")
        return {"verdict": "incomplete", "allowed": None,
                "verdict_text": start + f"Before I can say yes, I still need {_join(missing)}.", "follow_up": ""}
    if size >= 10:
        return {"verdict": "owner", "allowed": None, "follow_up": "",
                "verdict_text": (f"Everyone fits {name}'s limits ({_limits_text(activity)}), but groups of 10 or more "
                                 "are confirmed by the owner on WhatsApp.")}
    return {"verdict": "yes", "allowed": True, "follow_up": "",
            "verdict_text": (f"Yes, this is allowed on the rules I can see: "
                             f"{'this person fits' if size == 1 else f'everyone in your group of {size} fits'} "
                             f"{name}'s limits ({_limits_text(activity)}). Places depend on the date you pick.")}



def _evaluate_rules(activity, ages, group_size, weights_kg):
    """The one rules check, shared by check_rules and save_enquiry."""
    activity_id = activity["id"]
    ages = list(ages or [])
    weights = list(weights_kg or [])
    min_age, max_age = activity["min_age"], activity["max_age"]
    min_w, max_w = activity["min_weight_kg"], activity["max_weight_kg"]
    has_age_limit = (min_age is not None and min_age > 0) or max_age is not None
    has_weight_limit = min_w is not None or max_w is not None
    age_range = _range_text(min_age, max_age, "years")
    weight_range = _range_text(min_w, max_w, "kg")

    people, failing = [], []
    for i in range(max(len(ages), len(weights))):
        age = ages[i] if i < len(ages) else None
        weight = weights[i] if i < len(weights) else None
        reasons = []
        age_ok = None if age is None else (min_age is None or age >= min_age) and (max_age is None or age <= max_age)
        if age_ok is False:
            reasons.append(f"Age {age} is outside the allowed range ({age_range}).")
        weight_ok = None if weight is None else (min_w is None or weight >= min_w) and (max_w is None or weight <= max_w)
        if weight_ok is False:
            reasons.append(f"Weight {weight} kg is outside the allowed range ({weight_range}).")
        person = {"person": i + 1, "age": age, "weight_kg": weight, "age_ok": age_ok, "weight_ok": weight_ok}
        people.append(person)
        if reasons:
            failing.append({"person": i + 1, "age": age, "weight_kg": weight, "reasons": reasons})

    # Missing ages/weights only matter when the activity has that kind of limit. They are something to ask for,
    # not a reason to involve the owner.
    missing = []
    if has_age_limit and len(ages) < group_size:
        missing.append(f"Ages given for {len(ages)} of {group_size} people; this activity has an age limit ({age_range}).")
    if has_weight_limit and len(weights) < group_size:
        missing.append(f"Weights given for {len(weights)} of {group_size} people; this activity has a weight limit ({weight_range}).")

    group_ok = group_size >= 1
    big_group = group_size >= 10
    group_reasons = []
    if not group_ok:
        group_reasons.append("Group size must be at least 1.")
    elif big_group:
        group_reasons.append("Groups of 10 or more need owner confirmation on WhatsApp. Slot capacity applies to the whole group.")
    notes = []
    if len(ages) > group_size or len(weights) > group_size:
        notes.append(f"More ages/weights were given than the group size ({group_size}); check the group size with the customer.")
    if failing:
        notes.append("Exceptions to age or weight limits can only be decided by the owner on WhatsApp.")

    rules_satisfied = group_ok and not failing and not missing and not big_group
    return {
        "activity_id": activity_id,
        "group_size": group_size,
        "people": people,
        "failing_people": failing,
        "missing_info": missing,
        "group_size_allowed": group_ok,
        "group_reasons": group_reasons,
        # True only if everyone was checked against every limit the activity has and passed.
        "rules_satisfied": rules_satisfied,
        # What to pass as needs_owner for the rules part of save_enquiry. Missing info is deliberately not a reason.
        "needs_owner": bool(failing or big_group),
        "notes": notes,
        "safety_note": activity["safety_note"],
    }
