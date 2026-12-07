"""Phone numbers: one key per number, validation and display masking."""

from __future__ import annotations


def normalize_phone(phone: object) -> str:
    """One key per number: '+91 98765-43210', '098765 43210' and '9876543210' all become '9876543210'."""
    digits = "".join(ch for ch in str(phone or "") if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits



def valid_phone(phone: object) -> str | None:
    """The 10-digit number, or None. Spaces and dashes are removed, then one leading +91 or one leading 0;
    what is left must be exactly 10 digits. Anything else (11 digits, letters, brackets...) is invalid."""
    text = str(phone or "").replace(" ", "").replace("-", "")
    if text.startswith("+91"):
        text = text[3:]
    elif text.startswith("0"):
        text = text[1:]
    return text if len(text) == 10 and text.isascii() and text.isdigit() else None



def mask_phone(phone: object) -> str:
    """Display only: '9876543210' -> '98XXXXX210' (first 2 and last 3 digits). Saved data is never masked.
    Anything that is not a valid number is masked the same way on its own characters; empty stays empty."""
    text = valid_phone(phone) or str(phone or "").strip()
    if len(text) <= 5:
        return "X" * len(text)
    return text[:2] + "X" * (len(text) - 5) + text[-3:]



def phone_error(phone: object) -> str | None:
    """Message telling the bot what to ask for, or None if the phone is valid."""
    if not str(phone or "").strip():
        return "ask the customer for their phone number first."
    if valid_phone(phone) is None:
        return "ask the customer for a valid 10-digit phone number (e.g. 98765 43210 or +91 98765 43210)."
    return None
