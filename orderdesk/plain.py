"""Turn a pasted email into plain text: HTML bodies, entities, odd spaces."""

from __future__ import annotations

import html
import re
import unicodedata
from html.parser import HTMLParser

from .tables import label_tables

BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "table", "blockquote", "hr"}
SKIP = {"style", "script", "head", "title"}
CROSSED_OUT = {"s", "strike", "del"}
HTML_HINT = re.compile(r"<\s*(?:html|body|div|p|br|table|span|td)\b", re.I)
MAX_CHARS = 50_000


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0
        self.quote = 0
        self.rows: list[list[int]] = []  # for every open table, where the cells of its row begin
        self.row_end = 0  # the end of the last row that was put on one line
        self.struck: list[str] = []  # the open tags from the first one that crosses its text out
        self.marked = False

    def _end_row(self):
        """Put the cells of a row on one line, with tabs between them, unless they hold whole paragraphs."""
        starts, self.rows[-1] = self.rows[-1], []
        if not starts:
            return
        ends = [*starts[1:], None]
        cells = ["".join(self.parts[a:b]).strip() for a, b in zip(starts, ends, strict=False)]
        filled = [cell for cell in cells if cell]
        letter = len(filled) == 1 and "\n" in filled[0] or any(re.search(r"\n\s*\n", cell) for cell in cells)
        if len(cells) > 1 and not letter and not self.quote:
            start, row = starts[0], "\t".join(" ".join(cell.split()) for cell in cells)
            if self.row_end and not "".join(self.parts[self.row_end : start]).strip():
                start, row = self.row_end, "\n" + row  # no empty line between two rows
            self.parts[start:] = [row]
            self.row_end = len(self.parts)
        else:
            self.row_end = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
        if tag == "blockquote":
            self.quote += 1
        if tag == "tr" and self.rows:
            self._end_row()
        if tag in BLOCK:
            self.parts.append("\n")
        if tag == "table":
            self.rows.append([])
            self.row_end = 0
        elif tag in ("td", "th") and self.rows:
            self.rows[-1].append(len(self.parts))
        crossed = tag in CROSSED_OUT or "line-through" in (dict(attrs).get("style") or "").lower()
        if self.struck or crossed and not self.quote:
            self.marked = self.marked and bool(self.struck)
            self.struck.append(tag)

    def handle_endtag(self, tag):
        if tag in self.struck:
            while self.struck.pop() != tag:
                pass
        if tag in ("tr", "table") and self.rows:
            self._end_row()
        if tag == "table" and self.rows:
            self.rows.pop()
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
        if self.struck:  # not ordered any more, but a person should know
            if data.strip() and not self.marked:
                self.parts.append(" (crossed out) ")
                self.marked = True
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
    message = re.sub(r"[ \t]+", " ", label_tables(message))
    message = re.sub(r" ?\n ?", "\n", message)
    return re.sub(r"\n{3,}", "\n\n", message).strip()
