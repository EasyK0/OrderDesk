"""Render composed paragraphs as email-ready HTML (inline styles) or plain text."""

from __future__ import annotations

import html
import re

from .composer import Email

# Without the text markup (**, !!, [[) and the punctuation of the sentence around it.
URL_RE = re.compile(r"https?://[^\s<>*!\[\]]*[^\s<>*!\[\].,;:?()'\"]")
MAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
MARK_RE = re.compile(r"\*\*(.+?)\*\*|!!(.+?)!!|\[\[(.+?)\]\]")


def _inline(text: str, style: dict) -> str:
    base = f"font-family:{style['font']};font-size:{style['size']}"
    link = f"{base};color:{style['link']};text-decoration:underline"

    def mark(match: re.Match) -> str:
        bold, red, price = match.groups()
        colour = style["text"] if bold is not None else style["highlight"]
        return f'<b style="{base};color:{colour}">{bold or red or price}</b>'

    def plain(part: str) -> str:
        out = html.escape(part, quote=False)
        return MAIL_RE.sub(lambda m: f'<a href="mailto:{m[0]}" style="{link}">{m[0]}</a>', out)

    pieces, last = [], 0
    for match in URL_RE.finditer(text):
        pieces.append(plain(text[last : match.start()]))
        url = html.escape(match[0])
        pieces.append(f'<a href="{url}" style="{link}">{url}</a>')
        last = match.end()
    pieces.append(plain(text[last:]))
    return MARK_RE.sub(mark, "".join(pieces)).replace("\n", "<br>")


def to_html(email: Email, style: dict) -> str:
    base = f"font-family:{style['font']};font-size:{style['size']};color:{style['text']}"
    parts = []
    for i, paragraph in enumerate(email.paragraphs):
        margin = "0" if i == len(email.paragraphs) - 1 else "0 0 12px"
        parts.append(f'<p style="margin:{margin};{base}">{_inline(paragraph, style)}</p>')
    return "\n".join(parts)


def to_text(email: Email) -> str:
    return "\n\n".join(MARK_RE.sub(lambda m: next(g for g in m.groups() if g), p) for p in email.paragraphs)
