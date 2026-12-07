"""Shared look: the one design system for every page. Visual only, no app logic.

Tokens (colours, font, border, shadow, radius, spacing) live here and nowhere else; .streamlit/config.toml mirrors the
colours for Streamlit's own widgets. Contrast (WCAG AA, 4.5:1 for normal text, 3:1 for large text):
  ink on cream 16.7, ink on white 18.5, ink on gold 10.0, white on RED_DARK 5.9, RED_DARK on cream 5.4.
  The brand red (#C95B45) is 4.2 with white and 4.5 with ink, so it is used only for borders, bars, decoration and
  large headings (3.8 on cream, large text). Text on a red fill uses RED_DARK. Primary buttons are gold with ink text.

Split into ui/theme.py (tokens), ui/styles.py (CSS), ui/components.py (HTML pieces) and ui/scripts.py (injection);
every name stays importable as ui.X.
"""
from ui.components import (  # noqa: F401
    BOOKING_CONFIRMED,
    BOOKING_HELD,
    STATUS_LABELS,
    TYPING_HTML,
    _e,
    accent,
    booking_card_html,
    concept_pill,
    display_name,
    empty_state_html,
    header_html,
    money,
    notice_html,
    pill,
    pills,
    slot_cards_html,
    status_pill,
)
from ui.scripts import (  # noqa: F401
    AUTO_SCROLL_JS,
    enable_chat_autoscroll,
    inject_css,
)
from ui.styles import (  # noqa: F401
    CSS,
)
from ui.theme import (  # noqa: F401
    BORDER,
    BUBBLE,
    CREAM,
    FONT,
    FONT_URL,
    GOLD,
    GREY,
    INK,
    MUTED,
    RADIUS,
    RADIUS_PILL,
    RED,
    RED_DARK,
    SHADOW,
    SHADOW_SM,
    SPACE,
    TEXT_PAIRS,
    WHITE,
    YELLOW,
    S,
    contrast_ratio,
)

