"""Squad Story: a priced plan as five 1080x1920 story slides, plus the tone dial's meme cards. Drawn in code with
Pillow. No AI calls, no images from the internet. Prices and totals come from data/resort.json, never from the model.

Optional photos: assets/photos/<activity_id>.jpg replaces the illustrated backdrop. It is re-encoded through Pillow
(pixels only), so EXIF and GPS data never reach a slide.
"""
import base64
import hashlib
import html as _html
import io
import json
import random
import re
import sys
import zipfile
from datetime import date as _date
from pathlib import Path
from urllib.parse import quote

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

ROOT = Path(__file__).parent
RESORT_PATH = ROOT / "data" / "resort.json"
VIBES_PATH = ROOT / "data" / "vibes.json"
FONT_DIR = ROOT / "assets" / "fonts"
PHOTO_DIR = ROOT / "assets" / "photos"
FONT_FILES = {"bold": "Poppins-Bold.ttf", "medium": "Poppins-Medium.ttf"}

CREAM, INK, RED, YELLOW, WHITE = "#FEF4DB", "#131313", "#EA4839", "#F4B300", "#FFFFFF"
W, H = 1080, 1920
# The app's cards use a 6px hard shadow at phone size. A story slide is shown about 3x smaller than it is drawn
# (1080 px wide on a ~360 px screen), so 18 px here looks like 6 px there. Same for borders (6 px -> 2 px).
SHADOW, BORDER, RADIUS = 18, 6, 42
FOOTER = "Made by Team Friendly Fire"
DEFAULT_SQUAD = "Your squad"
SQUAD_MAX = 24
SLIDE_COUNT = 5
NOT_BOOKED = "Not booked yet. The owner confirms."
OWNER_CONFIRMED = "Confirmed by the owner"


def booking_note(plan):
    """The booking line on the story: owner-confirmed bookings say so, everything else is not booked yet."""
    return OWNER_CONFIRMED if (plan or {}).get("status") == "confirmed_by_owner" else NOT_BOOKED


# ---------- data ----------

def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def resort():
    return _load(RESORT_PATH)


def vibes():
    return _load(VIBES_PATH)


def short_name(name):
    """'Lakeside Camping (per night, tent for 4)' -> 'Lakeside Camping'."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", name).strip() or name


def money(n):
    return f"Rs {int(n):,}"


def nice_date(iso):
    try:
        d = _date.fromisoformat(iso)
    except (TypeError, ValueError):
        return None
    return f"{d:%A} {d.day} {d:%b %Y}"


def build_plan(activity_ids, people, date=None, time=None, held=0, budget=None, data=None, status=None):
    """Every number on the slides, computed here from resort.json. Unknown activity ids are dropped.
    Returns None if no known activity is left."""
    data = data or resort()
    by_id = {a["id"]: a for a in data["activities"]}
    ids = [i for i in dict.fromkeys(activity_ids or []) if i in by_id]
    if not ids:
        return None
    people = max(int(people or 1), 1)
    per_person = sum(by_id[i]["price_per_person_inr"] for i in ids)
    total = per_person * people
    budget = int(budget) if budget else None
    return {
        "activity_ids": ids,
        "activity_names": [short_name(by_id[i]["name"]) for i in ids],
        "main_id": ids[0],
        "main_name": short_name(by_id[ids[0]]["name"]),
        "main_price": by_id[ids[0]]["price_per_person_inr"],
        "duration_minutes": by_id[ids[0]]["duration_minutes"],
        "people": people,
        "date": date or None,
        "time": time or None,
        "held": max(int(held or 0), 0),
        "per_person": per_person,
        "total": total,
        "budget": budget,
        "under_budget": budget - total if budget and budget >= total else None,
        "over_budget": total - budget if budget and budget < total else None,
        "operator": data["operator"]["name"],
        "status": status if status in ("confirmed_by_data", "confirmed_by_owner") else None,
    }


def vibe_for(activity_ids, vibe_data=None):
    """(label, category, thrill 0-100) from data/vibes.json. More than one category is "mixed"."""
    v = vibe_data or vibes()
    known = [v["activities"][i] for i in activity_ids if i in v["activities"]]
    categories = {k["category"] for k in known}
    category = categories.pop() if len(categories) == 1 else "mixed"
    thrill = round(sum(k["thrill"] for k in known) / len(known)) if known else 50
    return v["labels"][category], category, thrill


# ---------- squad name ----------

_ALLOWED = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,!?'-&():")


def sanitize_squad_name(text, banned_words=()):
    """Trimmed, at most 24 characters, letters, digits, spaces and basic punctuation only, no line breaks, no
    markup. Phone-like digit runs (5+ digits) and the given words (the customer's name) are removed.
    Falls back to "Your squad"."""
    s = str(text or "")
    s = re.sub(r"<[^>]*>", " ", s)                 # markup tags
    s = re.sub(r"[\r\n\t\v\f  ]+", " ", s)  # line breaks
    s = "".join(ch for ch in s if ch in _ALLOWED)
    s = re.sub(r"(?:\d[\s\-().]*){5,}", " ", s)    # phone-like numbers
    for word in banned_words or ():
        word = re.sub(r"[^A-Za-z0-9]", "", str(word or ""))
        if len(word) >= 2:
            s = re.sub(rf"\b{re.escape(word)}\b('s)?", " ", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" .,-:&'")
    s = s[:SQUAD_MAX].strip(" .,-:&'")
    return s or DEFAULT_SQUAD


# ---------- fonts ----------

def missing_fonts(font_dir=FONT_DIR):
    """Font files that are not in assets/fonts (the slides still render with Pillow's built-in font)."""
    return [f for f in FONT_FILES.values() if not (Path(font_dir) / f).is_file()]


_FONTS_LOGGED = set()


def _log_missing_font(path):
    """Tell the developer once per file, in the terminal, which font file to add."""
    if str(path) not in _FONTS_LOGGED:
        _FONTS_LOGGED.add(str(path))
        try:
            shown = Path(path).resolve().relative_to(ROOT)
        except ValueError:
            shown = path
        print(f"[squad_story] Font file missing: {shown} (using Pillow's built-in font instead). "
              f"Add {Path(path).name} to assets/fonts/.", file=sys.stderr, flush=True)


def font(kind, size, font_dir=FONT_DIR):
    path = Path(font_dir) / FONT_FILES[kind]
    try:
        return ImageFont.truetype(str(path), size)
    except (OSError, ValueError):
        _log_missing_font(path)
        try:
            return ImageFont.load_default(size=size)  # scalable built-in font (Pillow 10.1+ with FreeType)
        except Exception:
            return ImageFont.load_default()


# ---------- drawing helpers ----------

class Canvas:
    """An image plus every string drawn on it (so tests can check what a slide says without OCR)."""

    def __init__(self, bg, size=(W, H), font_dir=FONT_DIR):
        self.img = Image.new("RGB", size, bg)
        self.draw = ImageDraw.Draw(self.img)
        self.texts = []
        self.font_dir = font_dir
        self.backdrop = None  # "illustration" | "photo" | None

    def font(self, kind, size):
        return font(kind, size, self.font_dir)

    def width_of(self, s, f):
        return self.draw.textlength(s, font=f)

    def fit(self, s, kind, size, max_width, min_size=28):
        while size > min_size and self.width_of(s, self.font(kind, size)) > max_width:
            size -= 4
        return self.font(kind, size)

    def wrap(self, s, f, max_width):
        lines, line = [], ""
        for word in s.split():
            trial = f"{line} {word}".strip()
            if line and self.width_of(trial, f) > max_width:
                lines.append(line)
                line = word
            else:
                line = trial
        return lines + ([line] if line else [])

    def text(self, xy, s, f, fill=INK, anchor="la"):
        self.texts.append(s)
        self.draw.text(xy, s, font=f, fill=fill, anchor=anchor)

    def paragraph(self, x, y, s, f, max_width, fill=INK, gap=1.18, anchor_center=False):
        """Wrapped text from (x, y); returns the y below it. The full string is recorded once."""
        self.texts.append(s)
        size = getattr(f, "size", 20)
        for line in self.wrap(s, f, max_width):
            if anchor_center:
                self.draw.text((x, y), line, font=f, fill=fill, anchor="ma")
            else:
                self.draw.text((x, y), line, font=f, fill=fill)
            y += int(size * gap)
        return y

    def card(self, box, fill=WHITE, shadow=SHADOW, radius=RADIUS, border=BORDER):
        x0, y0, x1, y1 = box
        if shadow:
            self.draw.rounded_rectangle((x0 + shadow, y0 + shadow, x1 + shadow, y1 + shadow), radius, fill=INK)
        self.draw.rounded_rectangle(box, radius, fill=fill, outline=INK, width=border)

    def pill(self, xy, s, fill=YELLOW, color=INK, size=30, anchor_right=False):
        f = self.font("bold", size)
        w = self.width_of(s, f)
        x, y = xy
        if anchor_right:
            x -= w + 44
        self.draw.rounded_rectangle((x, y, x + w + 44, y + size + 28), 999, fill=fill, outline=INK, width=4)
        self.text((x + 22, y + 13), s, f, fill=color)

    def png(self):
        buf = io.BytesIO()
        self.img.save(buf, "PNG", optimize=True)  # a fresh image: no EXIF, no text chunks
        return buf.getvalue()


def _footer(c, n, color=INK, bottom_color=None):
    """Top labels and the "Made by Team Friendly Fire" footer every slide carries."""
    c.text((W // 2, H - 70), FOOTER, c.font("medium", 30), fill=bottom_color or color, anchor="mm")
    c.text((W - 60, 70), f"{n}/{SLIDE_COUNT}", c.font("bold", 30), fill=color, anchor="rm")
    c.text((60, 70), "SQUAD STORY", c.font("bold", 30), fill=color, anchor="lm")


# ---------- backdrops (illustrations drawn in code, palette only) ----------

def _wave_points(y, amp, length, phase, w=W, step=12):
    import math
    return [(x, y + amp * math.sin((x / length) * 2 * math.pi + phase)) for x in range(-step, w + 2 * step, step)]


def _band(d, top, amp, length, phase, fill, bottom, w=W):
    d.polygon(_wave_points(top, amp, length, phase, w) + [(w + 30, bottom), (-30, bottom)], fill=fill)


def _draw_rafting(d, w, h):
    d.rectangle((0, 0, w, h), fill=YELLOW)
    d.ellipse((w - 330, 90, w - 110, 310), fill=CREAM, outline=INK, width=6)
    d.polygon([(0, h * .42), (w * .3, h * .2), (w * .55, h * .4), (w * .8, h * .18), (w, h * .36), (w, h * .5), (0, h * .5)],
              fill=INK)
    _band(d, h * .46, 26, 300, 0.0, RED, h)
    _band(d, h * .58, 30, 260, 1.4, INK, h)
    _band(d, h * .70, 34, 240, 2.6, RED, h)
    _band(d, h * .84, 30, 220, 0.7, INK, h)
    rnd = random.Random("rafting")
    for _ in range(26):  # white-water foam
        x, y = rnd.randint(0, w), rnd.randint(int(h * .5), h - 20)
        d.arc((x, y, x + rnd.randint(60, 140), y + 50), 200, 340, fill=CREAM, width=8)
    rx, ry = w * .28, h * .62  # the raft
    d.rounded_rectangle((rx, ry, rx + 470, ry + 120), 60, fill=YELLOW, outline=INK, width=8)
    d.rounded_rectangle((rx + 40, ry + 30, rx + 430, ry + 90), 40, fill=CREAM, outline=INK, width=5)
    for i, px in enumerate((rx + 90, rx + 235, rx + 380)):
        d.line((px, ry - 40, px + (60 if i % 2 else -60), ry + 190), fill=INK, width=10)
        d.ellipse((px + (40 if i % 2 else -80), ry + 160, px + (90 if i % 2 else -30), ry + 230), fill=RED, outline=INK, width=5)


def _draw_kayaking(d, w, h):
    d.rectangle((0, 0, w, h), fill=CREAM)
    d.ellipse((w * .58, h * .08, w * .58 + 260, h * .08 + 260), fill=YELLOW, outline=INK, width=6)
    d.polygon([(0, h * .44), (w * .25, h * .3), (w * .5, h * .44)], fill=RED, outline=INK)
    d.polygon([(w * .35, h * .44), (w * .7, h * .26), (w, h * .44)], fill=INK)
    d.rectangle((0, h * .44, w, h), fill=INK)
    for i, y in enumerate(range(int(h * .5), h, 70)):  # waves
        d.line(_wave_points(y, 14, 180, i * .9), fill=CREAM if i % 2 else YELLOW, width=7)
    cx, cy = w * .5, h * .66  # the kayak
    d.polygon([(cx - 360, cy), (cx - 200, cy - 55), (cx + 200, cy - 55), (cx + 360, cy), (cx + 200, cy + 45),
               (cx - 200, cy + 45)], fill=RED, outline=CREAM, width=8)
    d.ellipse((cx - 90, cy - 40, cx + 90, cy + 20), fill=INK, outline=CREAM, width=5)
    d.line((cx - 300, cy + 140, cx + 300, cy - 230), fill=YELLOW, width=14)  # paddle
    d.ellipse((cx - 360, cy + 100, cx - 250, cy + 190), fill=YELLOW, outline=CREAM, width=5)
    d.ellipse((cx + 250, cy - 280, cx + 360, cy - 190), fill=YELLOW, outline=CREAM, width=5)


def _draw_zipline(d, w, h):
    d.rectangle((0, 0, w, h), fill=YELLOW)
    d.ellipse((w * .1, h * .08, w * .1 + 220, h * .08 + 220), fill=CREAM, outline=INK, width=6)
    d.ellipse((-w * .3, h * .45, w * .7, h * 1.3), fill=RED, outline=INK, width=8)
    d.ellipse((w * .35, h * .52, w * 1.4, h * 1.4), fill=INK)
    d.ellipse((w * .05, h * .7, w * .9, h * 1.5), fill=CREAM, outline=INK, width=8)
    tx0, ty0, tx1, ty1 = w * .1, h * .3, w * .9, h * .62  # towers and cable
    d.rectangle((tx0 - 20, ty0, tx0 + 20, h * .62), fill=INK)
    d.rectangle((tx1 - 20, ty1, tx1 + 20, h * .86), fill=CREAM, outline=INK, width=5)
    d.line((tx0, ty0, tx1, ty1), fill=INK, width=10)
    px = w * .55
    py = ty0 + (ty1 - ty0) * (px - tx0) / (tx1 - tx0)
    d.rounded_rectangle((px - 40, py - 30, px + 40, py + 10), 12, fill=RED, outline=INK, width=5)  # trolley
    d.line((px, py + 10, px, py + 120), fill=INK, width=8)
    d.ellipse((px - 45, py + 110, px + 45, py + 200), fill=CREAM, outline=INK, width=6)  # rider, abstract
    d.rounded_rectangle((px - 55, py + 195, px + 55, py + 320), 30, fill=RED, outline=INK, width=6)


def _draw_camping(d, w, h):
    d.rectangle((0, 0, w, h), fill=INK)
    rnd = random.Random("camping")
    for _ in range(90):  # stars
        x, y, r = rnd.randint(0, w), rnd.randint(0, int(h * .55)), rnd.choice((3, 4, 5, 7))
        d.ellipse((x - r, y - r, x + r, y + r), fill=rnd.choice((CREAM, YELLOW, CREAM)))
    for x, y in ((w * .18, h * .14), (w * .7, h * .3), (w * .42, h * .08)):  # sparkles
        d.polygon([(x, y - 34), (x + 9, y - 9), (x + 34, y), (x + 9, y + 9), (x, y + 34), (x - 9, y + 9), (x - 34, y),
                   (x - 9, y - 9)], fill=YELLOW)
    d.ellipse((w * .72, h * .06, w * .72 + 190, h * .06 + 190), fill=CREAM)
    d.ellipse((w * .72 + 60, h * .06 - 10, w * .72 + 250, h * .06 + 170), fill=INK)  # crescent moon
    d.ellipse((-w * .2, h * .58, w * 1.2, h * 1.5), fill=RED, outline=CREAM, width=6)
    d.rectangle((0, h * .9, w, h), fill=INK)
    _band(d, h * .9, 8, 200, 0, YELLOW, h * .92)
    tx, ty = w * .5, h * .66  # the tent
    d.polygon([(tx - 300, ty + 170), (tx, ty - 230), (tx + 300, ty + 170)], fill=YELLOW, outline=CREAM, width=8)
    d.polygon([(tx - 90, ty + 170), (tx, ty - 20), (tx + 90, ty + 170)], fill=INK, outline=CREAM, width=6)
    d.line((tx, ty - 230, tx, ty - 300), fill=CREAM, width=8)
    d.polygon([(tx, ty - 300), (tx + 80, ty - 275), (tx, ty - 250)], fill=RED)
    for i in range(3):  # campfire
        fx = w * .16 + i * 22
        d.polygon([(fx, ty + 170), (fx + 30, ty + 80 - i * 20), (fx + 60, ty + 170)], fill=YELLOW if i == 1 else RED)


ILLUSTRATIONS = {"rafting": _draw_rafting, "kayaking": _draw_kayaking, "zipline": _draw_zipline, "camping": _draw_camping}


def illustration(activity_id, size=(W, 1180)):
    """An illustrated backdrop for one activity, drawn in code in the palette."""
    img = Image.new("RGB", size, CREAM)
    d = ImageDraw.Draw(img)
    ILLUSTRATIONS.get(activity_id, _draw_kayaking)(d, *size)
    return img


def clean_photo(path):
    """Re-encode a photo from its pixels only: orientation applied, then EXIF, GPS and every other tag dropped."""
    with Image.open(path) as src:
        img = ImageOps.exif_transpose(src).convert("RGB")
    return Image.frombytes("RGB", img.size, img.tobytes())  # a new image: no info, no EXIF


def photo_path(activity_id, photo_dir=PHOTO_DIR):
    p = Path(photo_dir) / f"{activity_id}.jpg"
    return p if re.fullmatch(r"[a-z0-9_-]+", activity_id or "") and p.is_file() else None


def backdrop(activity_id, size=(W, 1180), photo_dir=PHOTO_DIR):
    """(image, "photo" | "illustration"). A photo at assets/photos/<id>.jpg wins; a broken file falls back."""
    p = photo_path(activity_id, photo_dir)
    if p is not None:
        try:
            return ImageOps.fit(clean_photo(p), size, Image.Resampling.LANCZOS), "photo"
        except Exception:
            pass
    return illustration(activity_id, size), "illustration"


def photo_signature(activity_ids, photo_dir=PHOTO_DIR):
    """Cache key part: which photo files exist and when they changed."""
    out = []
    for i in activity_ids:
        p = photo_path(i, photo_dir)
        out.append((i, p.stat().st_mtime_ns if p else 0))
    return tuple(out)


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


def build_slides(plan, squad_name=DEFAULT_SQUAD, mode="plain", punchline=None, photo_dir=PHOTO_DIR, font_dir=FONT_DIR):
    """Five Canvas objects (image + recorded texts). squad_name must already be sanitised."""
    squad = sanitize_squad_name(squad_name)
    return [
        _slide_intro(plan, squad, font_dir),
        _slide_pick(plan, photo_dir, font_dir),
        _slide_numbers(plan, font_dir),
        _slide_vibe(plan, mode, punchline, font_dir),
        _slide_ready(plan, font_dir),
    ]


def render_story(plan, squad_name=DEFAULT_SQUAD, mode="plain", punchline=None, photo_dir=PHOTO_DIR, font_dir=FONT_DIR):
    """Five PNGs (bytes), 1080x1920 each."""
    return [c.png() for c in build_slides(plan, squad_name, mode, punchline, photo_dir, font_dir)]


def zip_slides(pngs):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i, png in enumerate(pngs, 1):
            z.writestr(f"squad-story-{i}.png", png)
    return buf.getvalue()


# ---------- sharing ----------

_PHONE_LIKE = re.compile(r"(?:\+?\d[\s\-().]*){7,}")


def share_text(plan, squad_name=DEFAULT_SQUAD, anthem=None):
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


def whatsapp_link(text):
    return "https://wa.me/?text=" + quote(_PHONE_LIKE.sub("", text or ""), safe="")


# ---------- meme cards (tone dial, level 2) ----------

MEME_TEMPLATES = {
    "broke": ("Me: Rs 0", "Adventure: still on"),
    "nervous": ("Me: slightly nervous", "Also me: checking slots anyway"),
    "big_group": ("The group chat: 40 opinions", "The plan: one message"),
    "indecisive": ("Me: can't pick one", "The bot: here are the numbers"),
}
MEME_SIZE = (600, 320)


def render_meme_card(situation, font_dir=FONT_DIR):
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


# =====================================================================================================================
# Squad Story v2: seeded "for fun" meters, a squad anthem, one 1080x1920 Squad Card PNG and the on-screen HTML story.
# =====================================================================================================================

SONGS_PATH = ROOT / "data" / "songs.json"
METER_NAMES = ("Hype", "Chaos", "Chill", "Squad Energy")
METER_LABEL = "Vibe meter · for fun, not real data"
METER_MIN, METER_MAX = 58, 97
SHARE_URL = "https://friendlyfire.streamlit.app"  # the public demo link from the README
SHARE_HINT = "Tap Share, then choose Instagram Story or Messages."
INSTAGRAM_LINK = "instagram://story-camera"
PAGE_COUNT = 6

# Layout of the story card (sizes in CSS px). The card is 9:16; its height is min(78vh, 760px) on desktop and it
# uses the full width on screens narrower than 600px. The iframe is the card plus these margins (no inner scroll).
STORY_MAX_HEIGHT = 760
STORY_VH = 0.78
STORY_NARROW = 600
STORY_PAD_X, STORY_PAD_TOP, STORY_PAD_BOTTOM = 12, 8, 24


def story_iframe_height(card_height=STORY_MAX_HEIGHT):
    """Iframe height for a card of this height: the card plus its top and bottom margin (room for its shadow)."""
    return int(round(card_height)) + STORY_PAD_TOP + STORY_PAD_BOTTOM


def story_seed(plan, squad_name):
    """A stable number from the plan values and the squad name (same squad, same numbers on every rerun)."""
    key = {k: plan.get(k) for k in ("activity_ids", "people", "date", "time", "held", "budget")}
    key["squad"] = sanitize_squad_name(squad_name)
    digest = hashlib.sha256(json.dumps(key, sort_keys=True).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def hype_meters(plan, squad_name):
    """Four playful meters, 58 to 97, skewed high. Seeded, so they never change for the same squad and plan.
    Not measured: always shown with METER_LABEL."""
    rng = random.Random(story_seed(plan, squad_name))
    meters = {}
    for name in METER_NAMES:
        value = METER_MIN + (METER_MAX - METER_MIN) * rng.betavariate(2.6, 1.3)
        meters[name] = min(max(round(value), METER_MIN), METER_MAX)
    return meters


# ---------- squad anthem ----------

def songs():
    return _load(SONGS_PATH)


def anthem_bucket(plan, broke=False):
    """broke_budget when the chat was about a tight budget, or the plan uses 80% or more of a stated budget;
    otherwise the vibe category: water, thrill, calm or mixed."""
    budget = plan.get("budget")
    if broke or (budget and plan["total"] >= 0.8 * budget):
        return "broke_budget"
    return vibe_for(plan["activity_ids"])[1]


def anthem_order(plan, squad_name, broke=False, song_data=None):
    """The bucket's songs in a seeded order: the anthem is entry 0, each Shuffle moves one step on."""
    bucket = anthem_bucket(plan, broke)
    entries = [dict(e) for e in (song_data or songs())["buckets"][bucket]]
    random.Random(story_seed(plan, squad_name) ^ 0xA17E).shuffle(entries)
    return bucket, entries


def pick_anthem(plan, squad_name, shuffle=0, broke=False, song_data=None):
    """{"title", "artist", "bucket"}: always an entry of data/songs.json. shuffle=n is the n-th shuffle; two
    consecutive shuffles never give the same song when the bucket has more than one."""
    bucket, order = anthem_order(plan, squad_name, broke, song_data)
    song = order[shuffle % len(order)]
    return {"title": song["title"], "artist": song["artist"], "bucket": bucket}


def _song_query(song):
    return f"{song['title']} {song['artist']}"


def spotify_search(song):
    return "https://open.spotify.com/search/" + quote(_song_query(song), safe="")


def ytmusic_search(song):
    return "https://music.youtube.com/search?q=" + quote(_song_query(song), safe="")


# ---------- the Squad Card PNG (drawn at 2x, downscaled with LANCZOS) ----------

CARD_SCALE = 2


def _gradient(size, top, bottom):
    mask = Image.linear_gradient("L").resize(size)
    return Image.composite(Image.new("RGB", size, bottom), Image.new("RGB", size, top), mask)


def _glow(img, center, radius, color, alpha):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    x, y = center
    ImageDraw.Draw(layer).ellipse((x - radius, y - radius, x + radius, y + radius), fill=(*_rgb(color), alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(radius * 0.45))
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def _rgb(hex_color):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _glass(img, box, radius, tint=(255, 255, 255, 34), border=(255, 255, 255, 120), width=4):
    """Frosted card: the background under the box blurred, a light tint and a thin light border."""
    x0, y0, x1, y1 = box
    region = img.crop(box).filter(ImageFilter.GaussianBlur(36))
    mask = Image.new("L", region.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, x1 - x0, y1 - y0), radius, fill=255)
    img.paste(region, (x0, y0), mask)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(box, radius, fill=tint, outline=border, width=width)
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def _fade(img, y0, y1, color):
    """Fade the image into a solid colour between y0 and y1 (and solid below)."""
    w, h = img.size
    mask = Image.new("L", (w, h), 0)
    band = Image.linear_gradient("L").resize((w, max(y1 - y0, 1)))
    mask.paste(band, (0, y0))
    ImageDraw.Draw(mask).rectangle((0, y1, w, h), fill=255)
    return Image.composite(Image.new("RGB", (w, h), color), img, mask)


def build_card(plan, squad_name=DEFAULT_SQUAD, meters=None, anthem=None, font_dir=FONT_DIR):
    """One shareable Squad Card: top pick, cost per person, hype meter, anthem line, footer. Drawn at 2160x3840
    and downscaled to 1080x1920. Returns a Canvas (the final image plus every string drawn)."""
    S = CARD_SCALE
    squad = sanitize_squad_name(squad_name)
    meters = meters or hype_meters(plan, squad)
    anthem = anthem or pick_anthem(plan, squad)
    big = (W * S, H * S)

    def z(v):
        return int(v * S)

    c = Canvas(INK, size=big, font_dir=font_dir)
    c.img = _gradient(big, "#2A1210", INK)
    art = illustration(plan["main_id"], (W, 980))  # the illustration code is laid out for a 1080 px width
    c.img.paste(art.resize((z(W), z(980)), Image.Resampling.LANCZOS), (0, 0))
    c.img = _fade(c.img, z(560), z(980), "#2A1210")
    c.img = _glow(c.img, (z(940), z(1350)), z(420), RED, 150)
    c.img = _glow(c.img, (z(90), z(1760)), z(330), YELLOW, 90)

    # cards (frosted), then all text on top
    c.img = _glass(c.img, (z(60), z(820), z(W - 60), z(1250)), z(44))
    c.img = _glass(c.img, (z(60), z(1290), z(W - 60), z(1530)), z(44))
    c.img = _glass(c.img, (z(60), z(1570), z(W - 60), z(1740)), z(44), tint=(244, 179, 0, 235),
                   border=(254, 244, 219, 160))
    c.draw = ImageDraw.Draw(c.img)

    c.pill((z(60), z(60)), "SQUAD STORY", fill=CREAM, size=z(28))
    shadow = c.fit(squad, "bold", z(104), z(W - 140))
    c.draw.text((z(66), z(668)), squad, font=shadow, fill=INK)  # soft drop shadow for the name
    c.text((z(60), z(660)), squad, shadow, fill=CREAM)

    c.text((z(110), z(870)), "YOUR #1 PICK", c.font("bold", z(32)), fill=YELLOW)
    c.text((z(110), z(920)), plan["main_name"], c.fit(plan["main_name"], "bold", z(84), z(W - 220)), fill=CREAM)
    c.text((z(110), z(1030)), money(plan["per_person"]), c.font("bold", z(130)), fill=YELLOW)
    c.text((z(W - 110), z(1110)), "per person", c.font("medium", z(40)), fill=CREAM, anchor="rm")
    who = f"{plan['people']} {'friend' if plan['people'] == 1 else 'friends'} · {money(plan['total'])} total"
    when = nice_date(plan["date"])
    line = who + (f" · {when}" if when else "")
    c.text((z(110), z(1185)), line, c.fit(line, "medium", z(38), z(W - 220)), fill=CREAM)

    hype = meters["Hype"]
    c.text((z(110), z(1330)), "HYPE", c.font("bold", z(32)), fill=YELLOW)
    c.text((z(W - 110), z(1310)), f"{hype}%", c.font("bold", z(76)), fill=CREAM, anchor="ra")
    track = (z(110), z(1410), z(W - 110), z(1450))
    c.draw.rounded_rectangle(track, z(20), fill="#5A3A34")
    fill_to = track[0] + int((track[2] - track[0]) * hype / 100)
    bar = _gradient((fill_to - track[0], track[3] - track[1]), YELLOW, RED).rotate(90, expand=True).resize(
        (fill_to - track[0], track[3] - track[1]))
    bar_mask = Image.new("L", bar.size, 0)
    ImageDraw.Draw(bar_mask).rounded_rectangle((0, 0, bar.size[0] - 1, bar.size[1] - 1), z(20), fill=255)
    c.img.paste(bar, (track[0], track[1]), bar_mask)
    c.text((z(110), z(1475)), METER_LABEL, c.font("medium", z(30)), fill=CREAM)

    c.text((z(110), z(1600)), "SQUAD ANTHEM", c.font("bold", z(30)), fill=INK)
    song = f"{anthem['title']} · {anthem['artist']}"
    c.text((z(110), z(1650)), song, c.fit(song, "bold", z(52), z(W - 220)), fill=INK)

    small = f"{booking_note(plan)} · Made-up demo data"
    c.text((z(W // 2), z(1790)), small, c.fit(small, "medium", z(30), z(W - 120)), fill=CREAM, anchor="mm")
    c.text((z(W // 2), z(1860)), FOOTER, c.font("bold", z(32)), fill=YELLOW, anchor="mm")

    c.img = c.img.resize((W, H), Image.Resampling.LANCZOS)
    c.draw = ImageDraw.Draw(c.img)
    return c


def render_card(plan, squad_name=DEFAULT_SQUAD, meters=None, anthem=None, font_dir=FONT_DIR):
    """The Squad Card as PNG bytes, exactly 1080x1920."""
    return build_card(plan, squad_name, meters, anthem, font_dir).png()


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


def activity_svg(activity_id):
    """Layered, original inline SVG art for each activity, in the palette. No images, no external files."""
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
            f'aria-label="Illustration">{body}</svg>')


STORY_CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:transparent;font-family:'Poppins',system-ui,sans-serif;color:#131313;-webkit-font-smoothing:antialiased}
html,body{overflow:hidden}
.wrap{display:flex;justify-content:center;padding:8px 12px 24px}
.frame{position:relative;width:min(428px,calc(100vw - 24px));aspect-ratio:9/16;flex:none;
  border-radius:28px;overflow:hidden;background:#131313;box-shadow:0 6px 12px -2px rgba(19,19,19,.3),0 0 0 2px #131313;
  container-type:inline-size;user-select:none;-webkit-tap-highlight-color:transparent;cursor:pointer}
.grain{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;opacity:.12;mix-blend-mode:overlay;z-index:5}
.bars{position:absolute;top:10px;left:12px;right:12px;display:flex;gap:4px;z-index:6}
.bars span{flex:1;height:3px;border-radius:3px;background:rgba(254,244,219,.35);overflow:hidden}
.bars i{display:block;height:100%;width:0;background:#FEF4DB}
.bars span.done i{width:100%}
.bars span.now i{width:100%;animation:fill .6s ease-out}
@keyframes fill{from{width:0}to{width:100%}}
.top{position:absolute;top:22px;left:16px;right:16px;display:flex;justify-content:space-between;z-index:6;
  font:700 3cqw/1 'Poppins';letter-spacing:.08em;color:#FEF4DB;text-shadow:0 1px 6px rgba(0,0,0,.3)}
.page{position:absolute;inset:0;display:none;flex-direction:column;padding:15cqw 7cqw 18cqw}
.page.active{display:flex}
.page .rise{opacity:0;transform:translateY(14px)}
.page.active .rise{animation:rise .65s cubic-bezier(.2,.8,.2,1) both;animation-delay:calc(var(--i,0)*90ms)}
@keyframes rise{from{opacity:0;transform:translateY(18px) scale(.98)}to{opacity:1;transform:none}}
.kicker{font:700 3.4cqw/1.2 'Poppins';letter-spacing:.12em;text-transform:uppercase}
.h1{font:800 13cqw/1.02 'Poppins';letter-spacing:-.02em}
.h2{font:800 10cqw/1.05 'Poppins';letter-spacing:-.02em}
.big{font:800 16cqw/1 'Poppins';letter-spacing:-.03em}
.mid{font:700 6.2cqw/1.15 'Poppins'}
.small{font:500 3.6cqw/1.35 'Poppins'}
.glass{background:rgba(254,244,219,.14);border:1px solid rgba(254,244,219,.38);border-radius:22px;padding:5cqw;
  backdrop-filter:blur(14px) saturate(1.2);-webkit-backdrop-filter:blur(14px) saturate(1.2);
  box-shadow:inset 0 1px 0 rgba(255,255,255,.25)}
.solid{background:#FEF4DB;border:2px solid #131313;border-radius:22px;padding:5cqw;box-shadow:6px 6px 0 #131313}
.cream{color:#FEF4DB}.yellow{color:#F4B300}.red{color:#EA4839}.ink{color:#131313}
.gap>*+*{margin-top:3.4cqw}
.p1{background:radial-gradient(120% 70% at 85% 10%,rgba(254,244,219,.55),transparent 60%),linear-gradient(165deg,#F4B300 0%,#F08A2A 48%,#EA4839 100%)}
.p2{background:#131313;padding:0}
.p2 .art{position:absolute;inset:0 0 34% 0;width:100%;height:66%}
.p2 .shade{position:absolute;inset:0;background:linear-gradient(180deg,rgba(19,19,19,0) 40%,rgba(19,19,19,.85) 66%,#131313 80%)}
.p2 .content{position:absolute;left:7cqw;right:7cqw;bottom:18cqw}
.p3{background:radial-gradient(90% 60% at 100% 0%,rgba(244,179,0,.55),transparent 60%),linear-gradient(180deg,#FEF4DB,#FFE6A3)}
.p4{background:radial-gradient(80% 50% at 90% 15%,rgba(234,72,57,.75),transparent 60%),radial-gradient(70% 40% at 0% 95%,rgba(244,179,0,.45),transparent 60%),#131313}
.p5{background:radial-gradient(80% 60% at 50% 40%,rgba(244,179,0,.45),transparent 65%),linear-gradient(170deg,#EA4839,#7A1E16 70%,#131313)}
.p6{background:radial-gradient(90% 60% at 10% 0%,rgba(234,72,57,.35),transparent 60%),linear-gradient(180deg,#FEF4DB,#F4B300)}
.label{position:absolute;right:4cqw;top:28%;font:600 2.6cqw/1 'Poppins';background:rgba(254,244,219,.85);color:#131313;
  padding:1.4cqw 2.4cqw;border-radius:99px}
.row{display:flex;justify-content:space-between;align-items:baseline;gap:3cqw}
.meter .row{margin-bottom:1.4cqw}
.meter .track{height:2.8cqw;border-radius:99px;background:rgba(254,244,219,.18);overflow:hidden}
.meter .track i{display:block;height:100%;width:0;border-radius:99px;background:linear-gradient(90deg,#F4B300,#EA4839);
  box-shadow:0 0 14px rgba(244,179,0,.6);transition:width 1s cubic-bezier(.2,.8,.2,1);transition-delay:calc(var(--i,0)*120ms)}
.page.active .meter .track i{width:var(--v)}
.disc{width:46cqw;height:46cqw;margin:2cqw auto 4cqw;border-radius:50%;
  background:repeating-radial-gradient(circle,#131313 0 2px,#262626 2px 4px);box-shadow:0 0 0 3px #FEF4DB,0 20px 60px rgba(244,179,0,.45);
  display:flex;align-items:center;justify-content:center}
.disc b{width:16cqw;height:16cqw;border-radius:50%;background:radial-gradient(circle,#FEF4DB 0 14%,#F4B300 15% 100%)}
.page.active .disc{animation:spin 9s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
.btns{display:flex;flex-wrap:wrap;gap:2.4cqw}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:1.6cqw;font:700 3.8cqw/1 'Poppins';text-decoration:none;
  color:#131313;background:#FEF4DB;border:2px solid #131313;border-radius:14px;padding:3.2cqw 4cqw;box-shadow:4px 4px 0 #131313;
  cursor:pointer;transition:transform .08s,box-shadow .08s}
.btn:active{transform:translate(3px,3px);box-shadow:1px 1px 0 #131313}
.btn.primary{background:#EA4839;color:#FFFFFF;width:100%;font-size:5cqw;padding:4.2cqw}
.btn.half{flex:1 1 40%}
.btn.dark{background:#131313;color:#FEF4DB;border-color:#131313;box-shadow:4px 4px 0 #EA4839}
.note{font:500 3.1cqw/1.35 'Poppins';color:#131313;opacity:.85}
.status{font:600 3.2cqw/1.3 'Poppins';min-height:4cqw}
.foot{position:absolute;left:0;right:0;bottom:4.2cqw;text-align:center;font:600 2.8cqw/1 'Poppins';letter-spacing:.04em;z-index:4}
.nav{position:absolute;left:5cqw;right:5cqw;bottom:9cqw;display:flex;justify-content:space-between;z-index:6;pointer-events:none}
.nav button{pointer-events:auto;font:700 3.2cqw/1 'Poppins';color:#FEF4DB;background:rgba(19,19,19,.35);border:1px solid rgba(254,244,219,.45);
  border-radius:99px;padding:2cqw 4.4cqw;backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);cursor:pointer}
.nav button[disabled]{opacity:.3}
textarea.copy{position:absolute;left:-9999px;top:0;width:1px;height:1px}
@media (prefers-reduced-motion: reduce){
  *,*::before,*::after{animation:none!important;transition:none!important}
  .page .rise{opacity:1;transform:none}
}
"""

STORY_JS = r"""
(function(){
  const data = JSON.parse(document.getElementById('ss-data').textContent);
  const frame = document.querySelector('.frame');
  const pages = Array.from(document.querySelectorAll('.page'));
  const bars = Array.from(document.querySelectorAll('.bars span'));
  const back = document.getElementById('ss-back'), next = document.getElementById('ss-next');
  const status = document.getElementById('ss-status');
  const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let current = Math.min(Math.max(data.start || 0, 0), pages.length - 1);

  // ---- size: 9:16 card, min(78vh, 760px) tall on desktop, full width under 600px (vh/vw of the app page) ----
  const L = data.layout;
  function fit(){
    let vw = window.innerWidth, vh = window.innerHeight;
    try { if (window.parent && window.parent !== window) { vw = window.parent.innerWidth; vh = window.parent.innerHeight; } } catch (e) {}
    const avail = Math.max(document.documentElement.clientWidth - 2 * L.padX, 160);
    const w = vw < L.narrow ? avail : Math.min(Math.min(L.vh * vh, L.maxH) * 9 / 16, avail);
    const h = w * 16 / 9;
    frame.style.width = w.toFixed(1) + 'px';
    frame.style.height = h.toFixed(1) + 'px';
    try { if (window.frameElement) window.frameElement.style.height = Math.ceil(h + L.padTop + L.padBottom) + 'px'; } catch (e) {}
  }
  fit();
  window.addEventListener('resize', fit);
  try {
    const P = window.parent;
    if (P && P !== window) { P.addEventListener('resize', fit); window.addEventListener('pagehide', () => P.removeEventListener('resize', fit)); }
  } catch (e) {}
  const fmt = n => Math.round(n).toLocaleString('en-US');

  function countUp(page){
    page.querySelectorAll('[data-count]').forEach(el => {
      const end = Number(el.dataset.count), pre = el.dataset.prefix || '', post = el.dataset.suffix || '';
      if (reduce) { el.textContent = pre + fmt(end) + post; return; }
      const t0 = performance.now(), dur = 900;
      (function step(t){
        const k = Math.min((t - t0) / dur, 1), e = 1 - Math.pow(1 - k, 3);
        el.textContent = pre + fmt(end * e) + post;
        if (k < 1) requestAnimationFrame(step);
      })(t0);
    });
  }
  function show(i){
    current = Math.min(Math.max(i, 0), pages.length - 1);
    pages.forEach((p, n) => p.classList.toggle('active', n === current));
    bars.forEach((b, n) => { b.classList.toggle('done', n < current); b.classList.toggle('now', n === current); });
    back.disabled = current === 0; next.disabled = current === pages.length - 1;
    countUp(pages[current]);
  }
  frame.addEventListener('click', ev => {
    if (ev.target.closest('a,button,textarea')) return;
    const r = frame.getBoundingClientRect();
    show(current + ((ev.clientX - r.left) < r.width * 0.35 ? -1 : 1));
  });
  back.addEventListener('click', () => show(current - 1));
  next.addEventListener('click', () => show(current + 1));
  document.addEventListener('keydown', ev => {
    if (ev.key === 'ArrowRight') show(current + 1);
    if (ev.key === 'ArrowLeft') show(current - 1);
  });

  // ---- sharing ----
  // The story runs in a same-origin iframe without the web-share permission, so the parent page's share sheet
  // is tried first, then this frame's, then text-only sharing, then a download.
  function hosts(){ const out = []; try { if (window.parent && window.parent !== window && window.parent.navigator) out.push(window.parent); } catch (e) {} out.push(window); return out; }
  function pngFile(win){
    const bin = atob(data.png), bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const W = win || window;
    return new W.File([new W.Blob([bytes], {type: 'image/png'})], 'squad-card.png', {type: 'image/png'});
  }
  function say(text){ status.textContent = text; }
  function download(){
    const a = document.createElement('a');
    a.href = 'data:image/png;base64,' + data.png; a.download = 'squad-card.png';
    document.body.appendChild(a); a.click(); a.remove();
  }
  document.getElementById('ss-share').addEventListener('click', async () => {
    for (const w of hosts()) {
      try {
        const nav = w.navigator, file = pngFile(w);
        if (nav.canShare && nav.share && nav.canShare({files: [file]})) {
          await nav.share({files: [file], title: 'Squad Story', text: data.text}); say('Shared.'); return;
        }
      } catch (e) { if (e && e.name === 'AbortError') return; }
    }
    for (const w of hosts()) {
      try {
        if (w.navigator.share) { await w.navigator.share({title: 'Squad Story', text: data.text, url: data.url}); say('Shared the plan text. Download the image to add it.'); return; }
      } catch (e) { if (e && e.name === 'AbortError') return; }
    }
    download(); say('Sharing is not available here, so the image was downloaded. Post it from your gallery.');
  });
  document.getElementById('ss-download').addEventListener('click', ev => { ev.preventDefault(); download(); say('Image downloaded.'); });
  document.getElementById('ss-copy').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(data.text); say('Plan text copied.'); return; } catch (e) {}
    const t = document.getElementById('ss-copytext'); t.value = data.text; t.select();
    try { document.execCommand('copy'); say('Plan text copied.'); } catch (e) { say('Copy is blocked here. Use the WhatsApp button instead.'); }
  });
  show(current);
})();
"""


def _page(n, css_class, inner, foot_class="cream"):
    return (f'<section class="page {css_class}" data-page="{n}" aria-label="Page {n} of {PAGE_COUNT}">{inner}'
            f'<div class="foot {foot_class}">{_e(FOOTER)}</div></section>')


def _rise(i, inner, cls=""):
    return f'<div class="rise {cls}" style="--i:{i}">{inner}</div>'


def story_html(plan, squad_name=DEFAULT_SQUAD, mode="plain", punchline=None, meters=None, anthem=None,
               card_png=b"", start_page=0):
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
        activity_svg(plan["main_id"]) + '<div class="shade"></div><div class="label">Illustration</div>'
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
        + _rise(2, f'<div class="solid" style="background:#EA4839;color:#fff"><div class="kicker">Total for '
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
        f'<div class="bars">{bars}</div><div class="top"><span>SQUAD STORY</span><span>FOR FUN · CONCEPT</span></div>'
        f'{p1}{p2}{p3}{p4}{p5}{p6}{grain}'
        '<div class="nav"><button id="ss-back" type="button">Back</button><button id="ss-next" type="button">Next</button></div>'
        '</div></div>'
        f'<script type="application/json" id="ss-data">{_json_for_script(payload)}</script>'
        f'<script>{STORY_JS}</script></body></html>'
    )
