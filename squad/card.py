"""The Squad Card: one shareable 1080x1920 PNG."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from squad.drawing import Canvas, illustration
from squad.extras import METER_LABEL, hype_meters, pick_anthem
from squad.plan import (
    CREAM,
    DEFAULT_SQUAD,
    FONT_DIR,
    FOOTER,
    INK,
    RED,
    YELLOW,
    H,
    W,
    booking_note,
    money,
    nice_date,
    sanitize_squad_name,
)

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



def build_card(plan: dict, squad_name: str = DEFAULT_SQUAD, meters: dict | None = None, anthem: dict | None = None,
               font_dir: Path | str = FONT_DIR) -> Canvas:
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



def render_card(plan: dict, squad_name: str = DEFAULT_SQUAD, meters: dict | None = None, anthem: dict | None = None,
                font_dir: Path | str = FONT_DIR) -> bytes:
    """The Squad Card as PNG bytes, exactly 1080x1920."""
    return build_card(plan, squad_name, meters, anthem, font_dir).png()
