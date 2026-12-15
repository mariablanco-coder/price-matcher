"""Small text and price helpers."""

from __future__ import annotations

import re
import unicodedata

_RE_VALID_EAN = re.compile(r"^(\d{8}|\d{12,14})$")
_RE_EAN_IN_TEXT = re.compile(r"EAN[:\s]*(\d{8,14})", re.I)


def strip_accents(text: str) -> str:
    """'pádel' -> 'padel', so accents don't break tokenisation."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def clean_price(value) -> float | None:
    """Parse prices written in many formats.

    Handles '129,95 €', '€129.95', '1.299,95', '1,299.95' and plain numbers.
    When both separators appear, the last one is the decimal separator.
    """
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = re.sub(r"[^\d.,]", "", str(value))
    if not s:
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def valid_ean(value) -> str | None:
    """Return the value if it looks like an EAN/UPC/GTIN (8 or 12-14 digits)."""
    s = str(value or "").strip()
    return s if _RE_VALID_EAN.match(s) else None


def ean_from_text(text: str | None) -> str | None:
    """Find an 'EAN: 1234567890123' mention inside free text (e.g. a description)."""
    m = _RE_EAN_IN_TEXT.search(text or "")
    return m.group(1) if m else None
