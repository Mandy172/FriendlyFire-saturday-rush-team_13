"""An age mentioned earlier but left out of the group the customer just gave: asked about in code, never applied
or dropped silently ("Is the 12-year-old coming too?")."""
from __future__ import annotations

from typing import Callable, Sequence

from enquiry.facts import answered_coming_too, coming_answer, coming_too_pending, coming_too_question


def who_is_coming_reply(customer_messages: Sequence[str],
                        code_checks: Callable[[Sequence[str]], list[dict]]) -> tuple[str, str] | None:
    """(reply, reason) to send without asking the model, or None. While an earlier age waits for a yes or no, the
    reply asks whether that person is coming. After a "yes", the rules run in code on the whole group (code_checks:
    the reply guard's own check), and a "no" verdict is the reply, so the model cannot hold places for part of the
    group. After a "no", or when nothing is pending, the model answers as usual."""
    pending = coming_too_pending(customer_messages)
    if pending:
        return coming_too_question(pending), "asked who is coming"
    if answered_coming_too(customer_messages) and coming_answer(customer_messages[-1]):
        refused = [r for r in code_checks(customer_messages) if r.get("verdict") == "no"]
        if refused:
            return " ".join([r["verdict_text"] for r in refused] + [refused[0]["follow_up"]]).strip(), "not allowed"
    return None
