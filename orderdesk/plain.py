"""Turn a pasted email into plain text: HTML bodies, entities, odd spaces."""

from __future__ import annotations

import html
import re
import unicodedata
from html.parser import HTMLParser

BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "table", "blockquote", "hr"}
SKIP = {"style", "script", "head", "title"}
HTML_HINT = re.compile(r"<\s*(?:html|body|div|p|br|table|span|td)\b", re.I)
MAX_CHARS = 50_000


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0
        self.quote = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
        if tag == "blockquote":
            self.quote += 1
        if tag in BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
        if tag == "blockquote":
            self.quote = max(0, self.quote - 1)
        if tag in BLOCK:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" ")

    def handle_data(self, data):
        if self.skip:
            return
        if self.quote:  # quoted earlier messages: keep them marked so triage ignores them
            data = "\n".join("> " + line for line in data.splitlines() if line.strip())
        self.parts.append(data)


def plain_text(message: str) -> str:
    message = message[:MAX_CHARS]
    if HTML_HINT.search(message):
        parser = _Text()
        parser.feed(message)
        parser.close()
        message = "".join(parser.parts)
    else:
        message = html.unescape(message) if "&" in message and ";" in message else message
    message = unicodedata.normalize("NFC", message)
    message = message.replace(" ", " ").replace("\r\n", "\n").replace("\r", "\n")
    message = re.sub(r"[​-‏‪-‮⁠﻿]", "", message)  # zero-width and direction marks
    message = re.sub(r"[ \t]+", " ", message)
    message = re.sub(r" ?\n ?", "\n", message)
    return re.sub(r"\n{3,}", "\n\n", message).strip()
