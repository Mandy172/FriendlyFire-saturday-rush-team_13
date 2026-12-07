"""The on-screen story: one self-contained HTML document with inline SVG art. Every value is escaped."""
from __future__ import annotations

import base64
import html as _html
import json
import random
import re

from squad.extras import (
    INSTAGRAM_LINK,
    METER_LABEL,
    PAGE_COUNT,
    SHARE_HINT,
    SHARE_URL,
    STORY_MAX_HEIGHT,
    STORY_NARROW,
    STORY_PAD_BOTTOM,
    STORY_PAD_TOP,
    STORY_PAD_X,
    STORY_VH,
    hype_meters,
    pick_anthem,
    spotify_search,
    ytmusic_search,
)
from squad.plan import (
    CREAM,
    DEFAULT_SQUAD,
    FOOTER,
    INK,
    RED,
    YELLOW,
    booking_note,
    money,
    nice_date,
    sanitize_squad_name,
    vibe_for,
)
from squad.slides import NEUTRAL_CAPTION, share_text, whatsapp_link
from squad.web_assets import STORY_CSS, STORY_JS

# ---------- the on-screen story: one self-contained HTML document ----------

def _e(value):
    return _html.escape(str(value), quote=True)



def _json_for_script(data):
    """JSON that is safe inside a <script> element (no <, >, & or quotes that could end it)."""
    text = json.dumps(data, ensure_ascii=True)
    for ch, code in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026"), ("'", "\\u0027")):
        text = text.replace(ch, code)
    return text



def _stars_svg(seed, count, w, h, colors=(CREAM, YELLOW)):
    rnd = random.Random(seed)
    return "".join(
        f'<circle cx="{rnd.uniform(0, w):.1f}" cy="{rnd.uniform(0, h):.1f}" r="{rnd.choice((0.8, 1.1, 1.5, 2.2))}" '
        f'fill="{rnd.choice(colors)}" opacity="{rnd.uniform(.55, 1):.2f}"/>' for _ in range(count))



def _waves(y, amp, fill, opacity=1):
    return (f'<path d="M0 {y} Q50 {y - amp} 100 {y} T200 {y} T300 {y} T400 {y} V360 H0Z" fill="{fill}" '
            f'opacity="{opacity}"/>')



def _foam(y, n=6, color=CREAM):
    return "".join(f'<path d="M{20 + i * 64} {y} q14 -9 28 0" stroke="{color}" stroke-width="3" fill="none" '
                   f'stroke-linecap="round" opacity=".9"/>' for i in range(n))



def _sun(cx, cy, r, gid):
    return (f'<circle cx="{cx}" cy="{cy}" r="{r * 2}" fill="url(#{gid})"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{CREAM}"/>')



def _sun_def(gid):
    return (f'<radialGradient id="{gid}"><stop offset="0" stop-color="{CREAM}" stop-opacity=".95"/>'
            f'<stop offset=".45" stop-color="{CREAM}" stop-opacity=".35"/>'
            f'<stop offset="1" stop-color="{CREAM}" stop-opacity="0"/></radialGradient>')



def _sky_def(gid, top, bottom):
    return (f'<linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{top}"/>'
            f'<stop offset="1" stop-color="{bottom}"/></linearGradient>')



def activity_svg(activity_id: str, label: str | None = None) -> str:
    """Layered, original inline SVG art for each activity, in the palette. No images, no external files.
    label: the activity name, for the screen-reader description."""
    a = re.sub(r"[^a-z]", "", activity_id or "") or "kayaking"
    if a == "rafting":
        body = (f'<defs>{_sky_def("rf-sky", YELLOW, RED)}{_sun_def("rf-sun")}</defs>'
                f'<rect width="400" height="360" fill="url(#rf-sky)"/>{_sun(300, 78, 34, "rf-sun")}'
                f'<path d="M0 170 L70 110 L130 150 L200 80 L270 140 L330 100 L400 150 V360 H0Z" fill="{INK}" opacity=".55"/>'
                f'<path d="M0 205 L90 150 L170 190 L250 140 L400 200 V360 H0Z" fill="{INK}"/>'
                f'{_waves(232, 22, RED)}{_foam(236)}{_waves(272, 20, INK)}{_foam(278, 6, YELLOW)}'
                f'{_waves(310, 22, RED, .95)}{_foam(316)}'
                f'<g transform="translate(112 222) rotate(-7)">'
                f'<rect width="180" height="46" rx="23" fill="{YELLOW}" stroke="{INK}" stroke-width="4"/>'
                f'<rect x="16" y="12" width="148" height="22" rx="11" fill="{CREAM}" stroke="{INK}" stroke-width="3"/>'
                f'<circle cx="48" cy="2" r="10" fill="{INK}"/><circle cx="92" cy="0" r="10" fill="{INK}"/>'
                f'<circle cx="136" cy="2" r="10" fill="{INK}"/>'
                f'<path d="M40 8 L16 70 M100 6 L128 72 M140 8 L160 66" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>'
                f'<ellipse cx="14" cy="76" rx="8" ry="13" fill="{RED}" stroke="{INK}" stroke-width="3"/>'
                f'<ellipse cx="130" cy="78" rx="8" ry="13" fill="{RED}" stroke="{INK}" stroke-width="3"/></g>')
    elif a == "zipline":
        body = (f'<defs>{_sky_def("zp-sky", YELLOW, "#F7C94A")}{_sun_def("zp-sun")}</defs>'
                f'<rect width="400" height="360" fill="url(#zp-sky)"/>{_sun(84, 70, 30, "zp-sun")}'
                f'<path d="M-20 260 Q90 150 210 250 T420 230 V360 H-20Z" fill="{RED}"/>'
                f'<path d="M120 290 Q250 180 420 270 V360 H120Z" fill="{INK}"/>'
                f'<path d="M-20 320 Q140 250 300 330 V360 H-20Z" fill="{CREAM}" opacity=".95"/>'
                f'<rect x="40" y="96" width="12" height="190" fill="{INK}"/>'
                f'<rect x="346" y="210" width="10" height="110" fill="{CREAM}" stroke="{INK}" stroke-width="2"/>'
                f'<path d="M46 100 L352 214" stroke="{INK}" stroke-width="4"/>'
                f'<g transform="translate(212 162)"><rect x="-14" y="-10" width="28" height="12" rx="4" fill="{RED}" '
                f'stroke="{INK}" stroke-width="3"/><path d="M0 2 V34" stroke="{INK}" stroke-width="3"/>'
                f'<circle cx="0" cy="44" r="11" fill="{INK}"/>'
                f'<path d="M-12 56 Q0 50 12 56 L16 86 L4 84 L2 112 L-4 112 L-6 86 L-16 88Z" fill="{INK}"/>'
                f'<path d="M-12 60 L-26 44 M12 60 L24 42" stroke="{INK}" stroke-width="6" stroke-linecap="round"/></g>')
    elif a == "camping":
        body = (f'<defs>{_sky_def("cp-sky", INK, "#3A1916")}<radialGradient id="cp-fire">'
                f'<stop offset="0" stop-color="{YELLOW}" stop-opacity=".9"/><stop offset="1" stop-color="{RED}" '
                f'stop-opacity="0"/></radialGradient></defs>'
                f'<rect width="400" height="360" fill="url(#cp-sky)"/>{_stars_svg("camping", 70, 400, 200)}'
                f'<path d="M80 40 l4 12 l12 4 l-12 4 l-4 12 l-4 -12 l-12 -4 l12 -4Z" fill="{YELLOW}"/>'
                f'<path d="M250 90 l3 9 l9 3 l-9 3 l-3 9 l-3 -9 l-9 -3 l9 -3Z" fill="{YELLOW}"/>'
                f'<circle cx="322" cy="62" r="28" fill="{CREAM}"/><circle cx="336" cy="54" r="26" fill="{INK}"/>'
                f'<path d="M-20 260 Q200 170 420 260 V360 H-20Z" fill="{RED}"/>'
                f'<rect y="318" width="400" height="42" fill="{INK}"/>'
                f'<path d="M0 318 Q50 312 100 318 T200 318 T300 318 T400 318" stroke="{YELLOW}" stroke-width="3" fill="none"/>'
                f'<path d="M140 300 L210 176 L280 300Z" fill="{YELLOW}" stroke="{CREAM}" stroke-width="3"/>'
                f'<path d="M190 300 L210 246 L230 300Z" fill="{INK}"/>'
                f'<path d="M210 176 V150 L236 158 L210 166" fill="{RED}" stroke="{CREAM}" stroke-width="2"/>'
                f'<circle cx="92" cy="292" r="34" fill="url(#cp-fire)"/>'
                f'<path d="M80 300 Q86 274 92 266 Q100 280 104 300Z" fill="{YELLOW}"/>'
                f'<path d="M86 300 Q90 284 94 280 Q98 290 98 300Z" fill="{RED}"/>')
    else:  # kayaking
        body = (f'<defs>{_sky_def("ky-sky", CREAM, YELLOW)}{_sun_def("ky-sun")}'
                f'{_sky_def("ky-water", "#2A1512", INK)}</defs>'
                f'<rect width="400" height="360" fill="url(#ky-sky)"/>{_sun(250, 82, 32, "ky-sun")}'
                f'<path d="M0 180 L80 120 L150 180Z" fill="{RED}"/><path d="M110 180 L230 100 L400 180Z" fill="{INK}"/>'
                f'<rect y="178" width="400" height="182" fill="url(#ky-water)"/>'
                + "".join(f'<path d="M0 {y} Q25 {y - 6} 50 {y} T100 {y} T150 {y} T200 {y} T250 {y} T300 {y} '
                          f'T350 {y} T400 {y}" stroke="{CREAM if i % 2 else YELLOW}" stroke-width="2.5" fill="none" '
                          f'opacity=".8"/>' for i, y in enumerate(range(200, 360, 26)))
                + f'<g transform="translate(200 262) rotate(-4)">'
                f'<path d="M-130 0 Q-70 -26 0 -26 Q70 -26 130 0 Q70 20 0 20 Q-70 20 -130 0Z" fill="{RED}" '
                f'stroke="{CREAM}" stroke-width="3"/><ellipse cx="0" cy="-10" rx="32" ry="10" fill="{INK}"/>'
                f'<circle cx="0" cy="-34" r="11" fill="{INK}"/><path d="M-10 -24 Q0 -30 10 -24 L8 -10 L-8 -10Z" fill="{INK}"/>'
                f'<path d="M-90 40 L90 -84" stroke="{YELLOW}" stroke-width="5" stroke-linecap="round"/>'
                f'<ellipse cx="-92" cy="42" rx="9" ry="16" transform="rotate(-55 -92 42)" fill="{YELLOW}" stroke="{CREAM}" stroke-width="2"/>'
                f'<ellipse cx="92" cy="-86" rx="9" ry="16" transform="rotate(-55 92 -86)" fill="{YELLOW}" stroke="{CREAM}" stroke-width="2"/></g>')
    return (f'<svg class="art" viewBox="0 0 400 360" preserveAspectRatio="xMidYMid slice" role="img" '
            f'aria-label="{_html.escape("Illustration: " + label if label else "Illustration", quote=True)}">{body}</svg>')



def _page(n, css_class, inner, foot_class="cream"):
    return (f'<section class="page {css_class}" data-page="{n}" aria-label="Page {n} of {PAGE_COUNT}">{inner}'
            f'<div class="foot {foot_class}">{_e(FOOTER)}</div></section>')



def _rise(i, inner, cls=""):
    return f'<div class="rise {cls}" style="--i:{i}">{inner}</div>'



def story_html(plan: dict, squad_name: str = DEFAULT_SQUAD, mode: str = "plain", punchline: str | None = None,
               meters: dict | None = None, anthem: dict | None = None, card_png: bytes = b"",
               start_page: int = 0) -> str:
    """The whole on-screen story as one self-contained HTML document (for st.components.v1.html).
    Every dynamic value is escaped. No external images: all art is inline SVG. Only Poppins is loaded, from
    Google Fonts. card_png (the Squad Card) is embedded as base64 for Share and Download."""
    squad = sanitize_squad_name(squad_name)
    meters = meters or hype_meters(plan, squad)
    anthem = anthem or pick_anthem(plan, squad)
    label, category, _ = vibe_for(plan["activity_ids"])
    caption = punchline if (mode == "fun" and punchline) else NEUTRAL_CAPTION
    text = share_text(plan, squad, anthem)
    when = nice_date(plan["date"]) or "Date not picked yet"
    if plan["date"] and plan["time"]:
        when += f" · {plan['time']}"
    names = " + ".join(plan["activity_names"])
    duration = f" · {plan['duration_minutes']} min" if plan["duration_minutes"] else ""

    p1 = _page(1, "p1", (
        _rise(0, '<div class="kicker ink">Squad Story · concept</div>')
        + _rise(1, '<div class="h1 ink" style="margin-top:4cqw">Your squad\'s trip, in 6 pages</div>')
        + '<div style="flex:1"></div>'
        + _rise(2, f'<div class="solid gap"><div class="kicker red">Squad</div><div class="h2">{_e(squad)}</div>'
                   f'<div class="row"><div><div class="kicker red">Friends</div>'
                   f'<div class="big" data-count="{int(plan["people"])}">{int(plan["people"])}</div></div>'
                   f'<div style="text-align:right"><div class="kicker red">Date</div>'
                   f'<div class="mid">{_e(when)}</div></div></div></div>')
    ), "ink")
    p2 = _page(2, "p2", (
        activity_svg(plan["main_id"], plan["main_name"]) + '<div class="shade"></div><div class="label" aria-hidden="true">Illustration</div>'
        + '<div class="content gap">'
        + _rise(0, '<div class="kicker yellow">Your #1 pick</div>')
        + _rise(1, f'<div class="h1 cream">{_e(plan["main_name"])}</div>')
        + _rise(2, f'<div class="glass"><div class="mid cream">{_e(money(plan["main_price"]))} per person'
                   f'{_e(duration)}</div>'
                   + (f'<div class="small cream" style="margin-top:2cqw">Plus {_e(", ".join(plan["activity_names"][1:]))}</div>'
                      if len(plan["activity_names"]) > 1 else "") + '</div>')
        + '</div>'
    ))
    budget_block = ""
    if plan["under_budget"] is not None:
        budget_block = (f'<div class="solid" style="background:#131313"><div class="kicker yellow">Under budget</div>'
                        f'<div class="h2 yellow" data-count="{plan["under_budget"]}" data-prefix="Rs ">'
                        f'{_e(money(plan["under_budget"]))}</div><div class="small cream">Budget: '
                        f'{_e(money(plan["budget"]))}</div></div>')
    elif plan["over_budget"] is not None:
        budget_block = (f'<div class="solid" style="background:#131313"><div class="kicker yellow">Over budget by</div>'
                        f'<div class="h2 cream">{_e(money(plan["over_budget"]))}</div><div class="small cream">'
                        f'Budget: {_e(money(plan["budget"]))}</div></div>')
    p3 = _page(3, "p3", (
        _rise(0, '<div class="h1 ink">The numbers</div>')
        + '<div class="gap" style="margin-top:5cqw">'
        + _rise(1, f'<div class="solid" style="background:#F4B300"><div class="kicker">Per person</div>'
                   f'<div class="big" data-count="{plan["per_person"]}" data-prefix="Rs ">{_e(money(plan["per_person"]))}</div>'
                   f'<div class="small">{_e(names)}</div></div>')
        + _rise(2, f'<div class="solid" style="background:#A8442F;color:#fff"><div class="kicker">Total for '
                   f'{int(plan["people"])}</div><div class="big" data-count="{plan["total"]}" data-prefix="Rs ">'
                   f'{_e(money(plan["total"]))}</div></div>')
        + _rise(3, f'<div class="solid row"><div><div class="kicker red">Places held</div>'
                   f'<div class="h2" data-count="{plan["held"]}">{plan["held"]}</div></div>'
                   f'<div class="mid" style="text-align:right">{_e(booking_note(plan))}</div></div>')
        + (_rise(4, budget_block) if budget_block else "")
        + '</div>'
    ), "ink")
    meter_html = "".join(
        _rise(2 + i, f'<div class="meter"><div class="row"><span class="mid cream">{_e(name)}</span>'
                     f'<span class="mid yellow" data-count="{value}" data-suffix="%">{value}%</span></div>'
                     f'<div class="track"><i style="--v:{value}%;--i:{i}"></i></div></div>')
        for i, (name, value) in enumerate(meters.items()))
    p4 = _page(4, "p4", (
        _rise(0, '<div class="kicker yellow">Your vibe</div>')
        + _rise(1, f'<div class="h1 cream" style="margin:2cqw 0 5cqw">{_e(label)}</div>')
        + f'<div class="glass gap">{meter_html}'
        + f'<div class="small cream" style="opacity:.8">{_e(METER_LABEL)}</div></div>'
        + _rise(7, f'<div class="mid {"yellow" if mode == "fun" and punchline else "cream"}" '
                   f'style="margin-top:5cqw">{_e(caption)}</div>')
    ))
    p5 = _page(5, "p5", (
        _rise(0, '<div class="kicker yellow">Your squad anthem</div>')
        + _rise(1, '<div class="disc"><b></b></div>')
        + _rise(2, f'<div class="h2 cream">{_e(anthem["title"])}</div>')
        + _rise(3, f'<div class="mid yellow" style="margin:1.5cqw 0 5cqw">{_e(anthem["artist"])}</div>')
        + _rise(4, f'<div class="btns"><a class="btn half" href="{_e(spotify_search(anthem))}" target="_blank" '
                   f'rel="noopener noreferrer">Search on Spotify</a><a class="btn half" href="{_e(ytmusic_search(anthem))}" '
                   f'target="_blank" rel="noopener noreferrer">Search on YouTube Music</a></div>')
        + _rise(5, '<div class="small cream" style="margin-top:3cqw;opacity:.85">A suggestion for fun. Search links '
                   'open the public search page; nothing plays here. Use Shuffle anthem below the story for another.</div>')
    ))
    p6 = _page(6, "p6", (
        _rise(0, '<div class="h1 ink">Share it</div>')
        + _rise(1, '<div class="small" style="margin:2cqw 0 4cqw">Websites can\'t post to Instagram for you. Share '
                   'opens your phone\'s share sheet with the Squad Card image.</div>')
        + _rise(2, '<button class="btn primary" id="ss-share" type="button">Share</button>')
        + _rise(3, '<div class="btns" style="margin-top:3cqw">'
                   '<a class="btn half" id="ss-download" href="#" download="squad-card.png">Download image</a>'
                   f'<a class="btn half" href="{_e(whatsapp_link(text))}" target="_blank" rel="noopener noreferrer">WhatsApp</a>'
                   '<button class="btn half" id="ss-copy" type="button">Copy text</button>'
                   f'<a class="btn half dark" href="{_e(INSTAGRAM_LINK)}" target="_blank" rel="noopener">Open Instagram</a>'
                   '</div>')
        + _rise(4, '<div class="note" style="margin-top:2.4cqw">Open Instagram: best effort, may not open on every phone.</div>')
        + _rise(5, f'<div class="mid" style="margin-top:4cqw">{_e(SHARE_HINT)}</div>')
        + '<div class="status" id="ss-status" role="status" aria-live="polite" style="margin-top:2cqw"></div>'
        + '<textarea class="copy" id="ss-copytext" aria-hidden="true" tabindex="-1"></textarea>'
    ), "ink")

    payload = {"png": base64.b64encode(card_png or b"").decode("ascii"), "text": text, "url": SHARE_URL,
               "start": int(start_page),
               "layout": {"maxH": STORY_MAX_HEIGHT, "vh": STORY_VH, "narrow": STORY_NARROW, "padX": STORY_PAD_X,
                          "padTop": STORY_PAD_TOP, "padBottom": STORY_PAD_BOTTOM}}
    grain = ('<svg class="grain" aria-hidden="true"><filter id="ss-noise"><feTurbulence type="fractalNoise" '
             'baseFrequency=".9" numOctaves="2" stitchTiles="stitch"/><feColorMatrix type="saturate" values="0"/>'
             '</filter><rect width="100%" height="100%" filter="url(#ss-noise)"/></svg>')
    bars = "".join("<span><i></i></span>" for _ in range(PAGE_COUNT))
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light">'
        '<link rel="preconnect" href="https://fonts.googleapis.com">'
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Poppins:wght@500;600;700;800&amp;display=swap">'
        f'<style>{STORY_CSS}</style></head><body><div class="wrap">'
        f'<div class="frame" role="region" aria-label="Squad Story">'
        f'<div class="bars" aria-hidden="true">{bars}</div><div class="top"><span>SQUAD STORY</span><span>FOR FUN · CONCEPT</span></div>'
        f'{p1}{p2}{p3}{p4}{p5}{p6}{grain}'
        '<div class="nav"><button id="ss-back" type="button" aria-label="Previous page">Back</button>'
        '<button id="ss-next" type="button" aria-label="Next page">Next</button></div>'
        '<div class="sr" id="ss-page" aria-live="polite"></div>'
        '</div></div>'
        f'<script type="application/json" id="ss-data">{_json_for_script(payload)}</script>'
        f'<script>{STORY_JS}</script></body></html>'
    )
