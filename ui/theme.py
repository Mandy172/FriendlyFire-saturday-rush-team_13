"""Design tokens: palette, borders, shadows, radius, spacing and fonts, plus the WCAG contrast check."""

# ---------- tokens ----------
from __future__ import annotations

CREAM, INK, RED, GOLD, WHITE = "#FCF3DD", "#161311", "#C95B45", "#E5B94E", "#FFFFFF"



RED_DARK = "#A8442F"   # red for text and for fills that carry text



MUTED = "#4A4440"      # secondary text: 8.7 on cream, 9.6 on white



GREY = "#ECE6D8"       # disabled and empty fills



BUBBLE = "#F7E3B0"     # customer bubble (ink text 14.6)



YELLOW = GOLD          # older name, kept for callers



BORDER = f"2px solid {INK}"



SHADOW, SHADOW_SM = f"4px 4px 0 {INK}", f"2px 2px 0 {INK}"



RADIUS, RADIUS_PILL = "12px", "999px"



SPACE = {"xs": ".25rem", "sm": ".5rem", "md": ".75rem", "lg": "1rem", "xl": "1.5rem"}



FONT = "'Poppins', system-ui, -apple-system, 'Segoe UI', sans-serif"



FONT_URL = "/app/static/fonts"  # served from ./static (server.enableStaticServing)



# Text and background pairs the UI uses, checked in tests/test_ui_polish.py.
TEXT_PAIRS = {"body": (INK, CREAM), "card": (INK, WHITE), "button": (INK, GOLD), "secondary": (MUTED, CREAM),
              "secondary on card": (MUTED, WHITE), "bubble": (INK, BUBBLE), "on red": (WHITE, RED_DARK),
              "accent text": (RED_DARK, CREAM), "disabled": (MUTED, GREY)}



def contrast_ratio(fg: str, bg: str) -> float:
    """WCAG contrast ratio of two #RRGGBB colours."""
    def lum(hex_color):
        rgb = [int(hex_color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        rgb = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    hi, lo = sorted((lum(fg), lum(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)



S = SPACE
