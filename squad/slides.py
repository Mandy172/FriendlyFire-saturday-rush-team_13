"""The six PNG slides, the share text and the meme cards."""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from typing import Sequence
from urllib.parse import quote

from squad.drawing import Canvas, _footer, backdrop
from squad.plan import (
    BORDER,
    CREAM,
    DEFAULT_SQUAD,
    FONT_DIR,
    FOOTER,
    INK,
    PHOTO_DIR,
    RED,
    WHITE,
    YELLOW,
    H,
    W,
    booking_note,
    money,
    nice_date,
    sanitize_squad_name,
    vibe_for,
    vibes,
)

# ---------- the five slides ----------

def _slide_intro(plan, squad, font_dir):
    c = Canvas(YELLOW, font_dir=font_dir)
    c.draw.rectangle((0, 1380, W, H), fill=RED)
    _footer(c, 1, bottom_color=WHITE)
    y = c.paragraph(80, 200, "Your squad's trip, in 5 slides", c.font("bold", 112), W - 160)
    c.card((80, y + 70, W - 100, y + 900), fill=CREAM)
    c.text((140, y + 130), "SQUAD", c.font("bold", 34), fill=RED)
    c.text((140, y + 180), squad, c.fit(squad, "bold", 104, W - 300))
    c.text((140, y + 360), "FRIENDS", c.font("bold", 34), fill=RED)
    c.text((140, y + 400), str(plan["people"]), c.font("bold", 200))
    c.text((140, y + 660), "DATE", c.font("bold", 34), fill=RED)
    when = nice_date(plan["date"]) or "Date not picked yet"
    if plan["date"] and plan["time"]:
        when += f" · {plan['time']}"
    c.text((140, y + 705), when, c.fit(when, "medium", 60, W - 300))
    c.text((W // 2, H - 200), "Swipe for the plan", c.font("bold", 46), fill=WHITE, anchor="mm")
    return c



def _slide_pick(plan, photo_dir, font_dir):
    c = Canvas(CREAM, font_dir=font_dir)
    img, kind = backdrop(plan["main_id"], (W, 1180), photo_dir)
    c.backdrop = kind
    c.img.paste(img, (0, 0))
    c.draw.line((0, 1180, W, 1180), fill=INK, width=BORDER)
    c.draw.rounded_rectangle((40, 40, 330, 100), 999, fill=CREAM)  # keep the top labels readable on any backdrop
    c.draw.rounded_rectangle((W - 150, 40, W - 40, 100), 999, fill=CREAM)
    _footer(c, 2)
    if kind == "photo":
        c.pill((W - 60, 1110), "Photo: Team 13", fill=CREAM, size=24, anchor_right=True)
    else:
        c.pill((W - 60, 1110), "Illustration", fill=CREAM, size=24, anchor_right=True)
    c.pill((80, 150), "Your #1 pick", fill=RED, color=WHITE, size=52)
    c.card((80, 1260, W - 100, 1720), fill=YELLOW)
    c.text((130, 1310), plan["main_name"], c.fit(plan["main_name"], "bold", 96, W - 300))
    details = money(plan["main_price"]) + " per person"
    if plan["duration_minutes"]:
        details += f" · {plan['duration_minutes']} min"
    c.text((130, 1450), details, c.fit(details, "medium", 56, W - 300))
    if len(plan["activity_names"]) > 1:
        extra = "Plus " + ", ".join(plan["activity_names"][1:])
        c.text((130, 1560), extra, c.fit(extra, "medium", 46, W - 300))
    return c



def _slide_numbers(plan, font_dir):
    c = Canvas(CREAM, font_dir=font_dir)
    _footer(c, 3)
    c.text((80, 170), "The numbers", c.font("bold", 112))
    c.card((80, 360, W - 100, 690), fill=YELLOW)
    c.text((130, 400), "PER PERSON", c.font("bold", 34), fill=INK)
    c.text((130, 450), money(plan["per_person"]), c.font("bold", 150))
    c.card((80, 760, W - 100, 1090), fill=RED)
    who = f"TOTAL FOR {plan['people']} {'FRIEND' if plan['people'] == 1 else 'FRIENDS'}"
    c.text((130, 800), who, c.font("bold", 34), fill=WHITE)
    c.text((130, 850), money(plan["total"]), c.font("bold", 150), fill=WHITE)
    c.card((80, 1160, W - 100, 1420), fill=WHITE)
    c.text((130, 1200), "PLACES HELD", c.font("bold", 34), fill=RED)
    c.text((130, 1250), str(plan["held"]), c.font("bold", 110))
    c.text((330, 1290), "Not booked yet", c.font("bold", 52))
    if plan["under_budget"] is not None:
        c.card((80, 1490, W - 100, 1700), fill=INK, shadow=0)
        line = f"{money(plan['under_budget'])} under budget"
        c.text((130, 1530), line, c.fit(line, "bold", 76, W - 300), fill=YELLOW)
        c.text((130, 1630), f"Budget: {money(plan['budget'])}", c.font("medium", 40), fill=CREAM)
    elif plan["over_budget"] is not None:
        c.card((80, 1490, W - 100, 1700), fill=INK, shadow=0)
        line = f"{money(plan['over_budget'])} over budget"
        c.text((130, 1530), line, c.fit(line, "bold", 76, W - 300), fill=CREAM)
        c.text((130, 1630), f"Budget: {money(plan['budget'])}", c.font("medium", 40), fill=CREAM)
    else:
        c.text((80, 1520), "Prices from the operator's list (concept data).", c.font("medium", 38))
    return c



NEUTRAL_CAPTION = "Based on the activities in your plan."



def _slide_vibe(plan, mode, punchline, font_dir):
    c = Canvas(INK, font_dir=font_dir)
    _footer(c, 4, color=CREAM)
    v = vibes()
    label, category, thrill = vibe_for(plan["activity_ids"], v)
    c.text((80, 170), "Your vibe", c.font("bold", 112), fill=YELLOW)
    c.card((80, 380, W - 100, 760), fill=YELLOW, shadow=0)
    c.paragraph(130, 440, label, c.fit(label, "bold", 120, W - 300, 72), W - 300)
    c.text((80, 860), v["thrill_meter_label"], c.font("bold", 40), fill=CREAM)
    c.draw.rounded_rectangle((80, 930, W - 100, 1040), 999, fill=CREAM, outline=CREAM, width=4)
    fill_to = 80 + int((W - 180) * thrill / 100)
    c.draw.rounded_rectangle((80, 930, max(fill_to, 200), 1040), 999, fill=RED, outline=CREAM, width=4)
    c.text((W - 100, 880), f"{thrill}%", c.font("bold", 56), fill=YELLOW, anchor="rm")
    if mode == "fun" and punchline:
        c.card((80, 1160, W - 100, 1600), fill=RED, shadow=0)
        c.paragraph(130, 1210, punchline, c.font("bold", 64), W - 300, fill=WHITE)
    else:
        c.paragraph(80, 1180, NEUTRAL_CAPTION, c.font("medium", 52), W - 180, fill=CREAM)
        c.paragraph(80, 1320, " + ".join(plan["activity_names"]), c.font("bold", 56), W - 180, fill=YELLOW)
    return c



def _slide_ready(plan, font_dir):
    c = Canvas(RED, font_dir=font_dir)
    _footer(c, 5, color=WHITE)
    y = c.paragraph(80, 220, "Ready when you are", c.font("bold", 130), W - 160, fill=WHITE)
    c.card((80, y + 80, W - 100, y + 400), fill=CREAM)
    c.paragraph(130, y + 130, plan["operator"], c.font("bold", 64), W - 300)
    c.card((80, y + 480, W - 100, y + 760), fill=YELLOW)
    c.paragraph(130, y + 530, booking_note(plan), c.font("bold", 64), W - 300)
    c.pill((80, y + 860), "Made-up demo data", fill=INK, color=WHITE, size=40)
    return c



def build_slides(plan: dict, squad_name: str = DEFAULT_SQUAD, mode: str = "plain", punchline: str | None = None,
                 photo_dir: Path | str = PHOTO_DIR, font_dir: Path | str = FONT_DIR) -> list[Canvas]:
    """Five Canvas objects (image + recorded texts). squad_name must already be sanitised."""
    squad = sanitize_squad_name(squad_name)
    return [
        _slide_intro(plan, squad, font_dir),
        _slide_pick(plan, photo_dir, font_dir),
        _slide_numbers(plan, font_dir),
        _slide_vibe(plan, mode, punchline, font_dir),
        _slide_ready(plan, font_dir),
    ]



def render_story(plan: dict, squad_name: str = DEFAULT_SQUAD, mode: str = "plain", punchline: str | None = None,
                 photo_dir: Path | str = PHOTO_DIR, font_dir: Path | str = FONT_DIR) -> list[bytes]:
    """Five PNGs (bytes), 1080x1920 each."""
    return [c.png() for c in build_slides(plan, squad_name, mode, punchline, photo_dir, font_dir)]



def zip_slides(pngs: Sequence[bytes]) -> bytes:
    """The slide PNGs in one zip file (for download)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i, png in enumerate(pngs, 1):
            z.writestr(f"squad-story-{i}.png", png)
    return buf.getvalue()



# ---------- sharing ----------

_PHONE_LIKE = re.compile(r"(?:\+?\d[\s\-().]*){7,}")



def share_text(plan: dict, squad_name: str = DEFAULT_SQUAD, anthem: dict | None = None) -> str:
    """Plain-text plan for WhatsApp and the share sheet. No phone numbers, no customer names."""
    squad = sanitize_squad_name(squad_name)
    when = nice_date(plan["date"])
    when = f" on {when}" + (f" at {plan['time']}" if plan["time"] else "") if when else ""
    parts = [
        f"Squad Story: {squad}",
        f"{' + '.join(plan['activity_names'])}{when}",
        f"{plan['people']} {'friend' if plan['people'] == 1 else 'friends'}",
        f"{money(plan['per_person'])} per person, {money(plan['total'])} total",
        *([f"Squad anthem: {anthem['title']} by {anthem['artist']}"] if anthem else []),
        booking_note(plan),
        plan["operator"],
        "Made-up demo data",
        FOOTER,
    ]
    return _PHONE_LIKE.sub("", "\n".join(parts))



def whatsapp_link(text: str) -> str:
    """A wa.me link that opens WhatsApp with this text (no number: the customer picks the chat)."""
    return "https://wa.me/?text=" + quote(_PHONE_LIKE.sub("", text or ""), safe="")



# ---------- meme cards (tone dial, level 2) ----------

MEME_TEMPLATES = {
    "broke": ("Me: Rs 0", "Adventure: still on"),
    "nervous": ("Me: slightly nervous", "Also me: checking slots anyway"),
    "big_group": ("The group chat: 40 opinions", "The plan: one message"),
    "indecisive": ("Me: can't pick one", "The bot: here are the numbers"),
}



MEME_SIZE = (600, 320)



def render_meme_card(situation: str, font_dir: Path | str = FONT_DIR) -> bytes | None:
    """An original two-line card drawn in code: cream background, ink text, red and yellow accents, 2px border.
    Returns PNG bytes, or None for a situation without a template."""
    lines = MEME_TEMPLATES.get(situation)
    if not lines:
        return None
    w, h = MEME_SIZE
    c = Canvas(CREAM, size=MEME_SIZE, font_dir=font_dir)
    c.draw.rectangle((0, 0, 18, h), fill=RED)
    c.draw.rectangle((0, 0, w - 1, h - 1), outline=INK, width=2)
    f1 = c.fit(lines[0], "bold", 46, w - 90)
    f2 = c.fit(lines[1], "bold", 46, w - 110)
    c.text((50, 70), lines[0], f1)
    tw = c.width_of(lines[1], f2)
    c.draw.rectangle((42, 170, 58 + tw, 170 + f2.size + 22), fill=YELLOW, outline=INK, width=2)
    c.text((50, 180), lines[1], f2)
    c.draw.rectangle((0, 0, w - 1, h - 1), outline=INK, width=2)
    return c.png()
