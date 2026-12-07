"""HTML building blocks: pills, header, typing state, notices, empty state, slot and booking cards. Every value is escaped."""
from __future__ import annotations

import html
import re
from typing import Any, Sequence

import streamlit as st

STATUS_LABELS = {"needs_owner": "Needs owner", "confirmed_by_data": "Holding", "confirmed_by_owner": "Confirmed by owner",
                 "open": "Open", "released": "Released", "done": "Done"}



def display_name(name: str) -> str:
    """Operator name for headings: drops a trailing "(concept)" because the CONCEPT pill says it."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", name).strip() or name



def accent(text: str, word: str | None = None) -> str:
    """Markdown with one key word in the accent red. Defaults to the last word. For large headings only."""
    word = word or text.split()[-1]
    return text.replace(word, f":red[{word}]", 1)



def pill(text: str, kind: str) -> str:
    """HTML for one pill label (escaped)."""
    return f'<span class="pv-pill pv-pill-{kind}">{html.escape(text)}</span>'



def pills(*items: str, container: Any = st) -> None:
    """A row of pills. Only fixed labels go in here (never customer text)."""
    container.html('<div class="pv-pills">' + "".join(items) + "</div>")



def status_pill(status: str) -> str:
    """The pill for an enquiry status."""
    return pill(STATUS_LABELS.get(status, status), status if status in STATUS_LABELS else "muted")



def concept_pill(container: Any = st) -> None:
    """Show the CONCEPT pill."""
    pills(pill("Concept · made-up data", "concept"), container=container)



# ---------- chat components (HTML built from fixed labels and resort data; every value escaped) ----------

def _e(value):
    return html.escape(str(value), quote=True)



def header_html(name: str, tagline: str, badge: str = "Concept") -> str:
    """Operator name (last word in the accent colour), a small concept badge and a one-line tagline."""
    words = display_name(name).split()
    title = " ".join(_e(w) for w in words[:-1]) + (f" <em>{_e(words[-1])}</em>" if words else "")
    return (f'<header class="pv-header"><div class="row"><h1>{title.strip()}</h1>'
            f'<span class="pv-badge">{_e(badge)}</span></div><p class="tagline">{_e(tagline)}</p></header>')



TYPING_HTML = ('<div class="pv-typing" role="status" aria-live="polite"><span class="dots" aria-hidden="true">'
               '<i></i><i></i><i></i></span><span>Typing…</span></div>')



def notice_html(kind: str, title: str, text: str) -> str:
    """A busy (rate-limited) or error notice inside the reply bubble."""
    icon = "⏳" if kind == "busy" else "⚠️"
    return (f'<div class="pv-notice pv-notice-{_e(kind)}" role="status"><span class="ico" aria-hidden="true">{icon}</span>'
            f'<div><b>{_e(title)}</b>{_e(text)}</div></div>')



def empty_state_html(activity_names: Sequence[str]) -> str:
    """The friendly first screen of a new chat."""
    items = "".join(f"<li>{_e(n)}</li>" for n in activity_names)
    return ('<div class="pv-empty"><h4>New here? Start with a question.</h4>'
            '<p>Prices, slots and age and weight limits come straight from the activity list. '
            'Nothing is booked until the owner confirms.</p>'
            f'<ul>{items}</ul></div>')



def money(n: float) -> str:
    """Rupees with thousands separators, e.g. Rs 3,600."""
    return f"Rs {n:,}"



def slot_cards_html(cards: Sequence[dict]) -> str:
    """Slot cards from check_slots: activity, price per person, date and time, and a places-left bar."""
    out = []
    for c in cards:
        cap = max(int(c.get("capacity") or 0), 1)
        left = max(int(c.get("remaining") or 0), 0)
        pct = round(100 * min(left, cap) / cap)
        full = left == 0
        left_text = "Full" if full else f"{left} place{'' if left == 1 else 's'} left"
        out.append(
            f'<div class="pv-card{" full" if full else ""}">'
            f'<div class="act">{_e(c["activity"])}</div>'
            f'<div class="meta">{_e(c["weekday"])} {_e(c["date"])} · {_e(c["time"])}</div>'
            f'<div class="price">{_e(money(c["price"]))} per person</div>'
            f'<div class="pv-bar" role="img" aria-label="{_e(left_text)} of {cap}"><i style="width:{pct}%"></i></div>'
            f'<div class="left">{_e(left_text)} <span class="meta">of {cap}</span></div></div>')
    return '<div class="pv-cards">' + "".join(out) + "</div>"



BOOKING_HELD = "Held, owner confirms"



BOOKING_CONFIRMED = "Confirmed by the owner"



def booking_card_html(plan: dict, weekday: str | None = None) -> str:
    """After a hold: activity, date and time, people, places held and the price from the activity list."""
    status_ok = plan.get("status") == "confirmed_by_owner"
    label = BOOKING_CONFIRMED if status_ok else BOOKING_HELD
    when = " ".join(x for x in (weekday, plan.get("date"), plan.get("time") and f"at {plan['time']}") if x) or "Date to confirm"
    rows = [("When", when), ("People", plan["people"]), ("Places held", plan.get("held") or 0),
            ("Price", f"{money(plan['per_person'])} per person"), ("Total", money(plan["total"]))]
    dl = "".join(f"<dt>{_e(k)}</dt><dd>{_e(v)}</dd>" for k, v in rows)
    return (f'<div class="pv-booking" role="group" aria-label="Booking"><div class="top">'
            f'<span class="act">{_e(plan["main_name"])}</span>'
            f'<span class="status{" ok" if status_ok else ""}">{_e(label)}</span></div><dl>{dl}</dl></div>')
