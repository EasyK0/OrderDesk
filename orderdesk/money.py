"""Amounts the way people write them: 1458.99, 1,458.99, 1.458,99, 1 458,99."""

from __future__ import annotations

import re

NUMBER = r"(?:\d{1,3}(?:[ \u00a0.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)"
ZLOTY = r"(?:pln|zł(?:ot\w+)?|zl(?:ot\w+)?)"
FOREIGN = r"(?:eur\w*|usd|gbp|chf|dollars?|[€$£])"
AMOUNT_RE = re.compile(
    rf"(?<![\w.,-])(?P<value>{NUMBER})\s*{ZLOTY}\b|\b{ZLOTY}\s*(?P<after>{NUMBER})(?![\d.,]*\d)", re.I
)
FOREIGN_RE = re.compile(rf"\d\s*{FOREIGN}(?!\w)|{FOREIGN}\s*\d", re.I)


def to_number(text: str) -> float:
    """The last separator is the decimal one when one or two digits follow it."""
    text = re.sub(r"\s", "", text)
    whole, decimals = re.fullmatch(r"(.*?)(?:[.,](\d{1,2}))?", text).groups()
    return float(re.sub(r"[.,]", "", whole) + "." + (decimals or "0"))


def amounts(text: str) -> list[float]:
    """Every amount in PLN, in order."""
    return [to_number(m["value"] or m["after"]) for m in AMOUNT_RE.finditer(text)]
