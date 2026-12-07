"""Pillow drawing: fonts, the Canvas helper, activity illustrations and photo backdrops."""
from __future__ import annotations

import io
import random
import re
from pathlib import Path
from typing import Sequence

from PIL import Image, ImageDraw, ImageFont, ImageOps

from logs import get_logger
from squad.plan import (
    BORDER,
    CREAM,
    FONT_DIR,
    FONT_FILES,
    FOOTER,
    INK,
    PHOTO_DIR,
    RADIUS,
    RED,
    ROOT,
    SHADOW,
    SLIDE_COUNT,
    WHITE,
    YELLOW,
    H,
    W,
)

# ---------- fonts ----------

def missing_fonts(font_dir: Path | str = FONT_DIR) -> list[str]:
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
        get_logger("story").warning(f"Font file missing: {shown} (using Pillow's built-in font instead). "
                                    f"Add {Path(path).name} to assets/fonts/.")



def font(kind: str, size: int, font_dir: Path | str = FONT_DIR) -> ImageFont.ImageFont:
    """A Poppins font at this size, or Pillow's built-in font if the file is missing (logged once)."""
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

    def font(self, kind: str, size: int) -> ImageFont.ImageFont:
        """A font for this canvas's font folder."""
        return font(kind, size, self.font_dir)

    def width_of(self, s: str, f: ImageFont.ImageFont) -> float:
        """Pixel width of a string in a font."""
        return self.draw.textlength(s, font=f)

    def fit(self, s: str, kind: str, size: int, max_width: int, min_size: int = 28) -> ImageFont.ImageFont:
        """The largest font size (down to min_size) at which the string fits max_width."""
        while size > min_size and self.width_of(s, self.font(kind, size)) > max_width:
            size -= 4
        return self.font(kind, size)

    def wrap(self, s: str, f: ImageFont.ImageFont, max_width: int) -> list[str]:
        """The string split into lines that fit max_width."""
        lines, line = [], ""
        for word in s.split():
            trial = f"{line} {word}".strip()
            if line and self.width_of(trial, f) > max_width:
                lines.append(line)
                line = word
            else:
                line = trial
        return lines + ([line] if line else [])

    def text(self, xy: tuple[float, float], s: str, f: ImageFont.ImageFont, fill: str = INK, anchor: str = "la") -> None:
        """Draw a string and remember it (tests read slide text from here)."""
        self.texts.append(s)
        self.draw.text(xy, s, font=f, fill=fill, anchor=anchor)

    def paragraph(self, x: float, y: float, s: str, f: ImageFont.ImageFont, max_width: int, fill: str = INK,
                  gap: float = 1.18, anchor_center: bool = False) -> float:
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

    def card(self, box: tuple[int, int, int, int], fill: str = WHITE, shadow: int = SHADOW, radius: int = RADIUS,
             border: int = BORDER) -> None:
        """A rounded card with the hard offset shadow and ink border."""
        x0, y0, x1, y1 = box
        if shadow:
            self.draw.rounded_rectangle((x0 + shadow, y0 + shadow, x1 + shadow, y1 + shadow), radius, fill=INK)
        self.draw.rounded_rectangle(box, radius, fill=fill, outline=INK, width=border)

    def pill(self, xy: tuple[float, float], s: str, fill: str = YELLOW, color: str = INK, size: int = 30,
             anchor_right: bool = False) -> tuple[float, float, float, float]:
        """A pill label; returns its box."""
        f = self.font("bold", size)
        w = self.width_of(s, f)
        x, y = xy
        if anchor_right:
            x -= w + 44
        self.draw.rounded_rectangle((x, y, x + w + 44, y + size + 28), 999, fill=fill, outline=INK, width=4)
        self.text((x + 22, y + 13), s, f, fill=color)

    def png(self) -> bytes:
        """The image as PNG bytes (no metadata)."""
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



def illustration(activity_id: str, size: tuple[int, int] = (W, 1180)) -> Image.Image:
    """An illustrated backdrop for one activity, drawn in code in the palette."""
    img = Image.new("RGB", size, CREAM)
    d = ImageDraw.Draw(img)
    ILLUSTRATIONS.get(activity_id, _draw_kayaking)(d, *size)
    return img



def clean_photo(path: Path | str) -> Image.Image:
    """Re-encode a photo from its pixels only: orientation applied, then EXIF, GPS and every other tag dropped."""
    with Image.open(path) as src:
        img = ImageOps.exif_transpose(src).convert("RGB")
    return Image.frombytes("RGB", img.size, img.tobytes())  # a new image: no info, no EXIF



def photo_path(activity_id: str, photo_dir: Path | str = PHOTO_DIR) -> Path:
    """Where an optional photo for this activity would be (assets/photos/<id>.jpg)."""
    p = Path(photo_dir) / f"{activity_id}.jpg"
    return p if re.fullmatch(r"[a-z0-9_-]+", activity_id or "") and p.is_file() else None



def backdrop(activity_id: str, size: tuple[int, int] = (W, 1180),
             photo_dir: Path | str = PHOTO_DIR) -> tuple[Image.Image, str]:
    """(image, "photo" | "illustration"). A photo at assets/photos/<id>.jpg wins; a broken file falls back."""
    p = photo_path(activity_id, photo_dir)
    if p is not None:
        try:
            return ImageOps.fit(clean_photo(p), size, Image.Resampling.LANCZOS), "photo"
        except Exception:
            pass
    return illustration(activity_id, size), "illustration"



def photo_signature(activity_ids: Sequence[str], photo_dir: Path | str = PHOTO_DIR) -> tuple:
    """Cache key part: which photo files exist and when they changed."""
    out = []
    for i in activity_ids:
        p = photo_path(i, photo_dir)
        out.append((i, p.stat().st_mtime_ns if p else 0))
    return tuple(out)
