"""Squad Story: a priced plan as five 1080x1920 story slides, plus the tone dial's meme cards. Drawn in code with
Pillow. No AI calls, no images from the internet. Prices and totals come from data/resort.json, never from the model.

Optional photos: assets/photos/<activity_id>.jpg replaces the illustrated backdrop. It is re-encoded through Pillow
(pixels only), so EXIF and GPS data never reach a slide.
"""
import io
import json
import random
import re
import zipfile
from datetime import date as _date
from pathlib import Path
from urllib.parse import quote

from PIL import Image, ImageDraw, ImageFont, ImageOps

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


def build_plan(activity_ids, people, date=None, time=None, held=0, budget=None, data=None):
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


def font(kind, size, font_dir=FONT_DIR):
    try:
        return ImageFont.truetype(str(Path(font_dir) / FONT_FILES[kind]), size)
    except (OSError, ValueError):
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
    c.paragraph(130, y + 530, NOT_BOOKED, c.font("bold", 64), W - 300)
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


def share_text(plan, squad_name=DEFAULT_SQUAD):
    """Plain-text plan for WhatsApp. No phone numbers, no customer names."""
    squad = sanitize_squad_name(squad_name)
    when = nice_date(plan["date"])
    when = f" on {when}" + (f" at {plan['time']}" if plan["time"] else "") if when else ""
    parts = [
        f"Squad Story: {squad}",
        f"{' + '.join(plan['activity_names'])}{when}",
        f"{plan['people']} {'friend' if plan['people'] == 1 else 'friends'}",
        f"{money(plan['per_person'])} per person, {money(plan['total'])} total",
        NOT_BOOKED,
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
