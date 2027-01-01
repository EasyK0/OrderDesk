"""Browser demo glue: runs the real OrderDesk code in Pyodide.

The browser build of Python has no sqlite3, so the sales system is replaced by
an in-memory book with the same methods. Everything else is the package as it
is in the repository.
"""

import json
import re
import sys
import tomllib
import types
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path

try:
    import sqlite3  # noqa: F401
except ImportError:  # sales.py imports it; MemoryBook replaces it
    sys.modules["sqlite3"] = types.ModuleType("sqlite3")

from orderdesk import sales  # noqa: E402
from orderdesk.desk import Desk  # noqa: E402
from orderdesk.extract import load_catalog  # noqa: E402
from orderdesk.snippets import load_shop  # noqa: E402
from orderdesk.triage import load_rules  # noqa: E402

DATA = Path(sales.__file__).parents[1] / "data"
TEXT = {
    "en": {
        "not_ready": "The order card has problems or missing information; fix them first.",
        "entered": "Already entered as {}; nothing new was created.",
        "total": "The email says {:.2f}, the price list gives {:.2f}.",
        "no_order": "This is not an order.",
    },
    "pl": {
        "not_ready": "Zamówienie ma problemy albo braki; najpierw trzeba je wyjaśnić.",
        "entered": "Już wpisane jako {}; nic nowego nie powstało.",
        "total": "W mailu jest {:.2f}, z cennika wychodzi {:.2f}.",
        "no_order": "To nie jest zamówienie.",
    },
}


def text(shop):
    return TEXT[shop.settings["shop"].get("language", "en")]


# -- the notes in Polish -----------------------------------------------------------
POLISH = tomllib.loads(Path(__file__).with_name("notes-pl.toml").read_text(encoding="utf-8"))


def any_of(words):
    longest_first = sorted(words, key=len, reverse=True)
    return "|".join(rf"(?<!\w){re.escape(word)}(?!\w)" for word in longest_first)


WORDS = re.compile(any_of(POLISH["words"]))
CONNECTION = rf"(?:{WORDS.pattern}|, | )+"


def pattern(note):
    """The English note as a pattern: a {connection} is one the catalogue has, the rest is any text."""
    parts = re.split(r"\{(\w+)\}", note)
    for i, name in enumerate(parts):
        rx = CONNECTION if name.endswith("connection") else ".+?"
        parts[i] = rf"(?P<{name}>{rx})" if i % 2 else re.escape(name)
    return re.compile("".join(parts), re.S)


NOTES = [(pattern(note), polish) for note, polish in POLISH["notes"].items()]


def in_polish(note):
    for rx, polish in NOTES:
        if match := rx.fullmatch(note):
            return polish.format_map({name: value(name, text) for name, text in match.groupdict().items()})
    return note  # the shop's own text


def value(name, text):
    if name == "missing":
        return in_polish(text)
    if name.endswith("amount"):
        return text.replace(".", ",")
    if name == "quote":  # the customer's words stay as they are, the program's own labels do not
        for label, polish in POLISH["labels"].items():
            if label.startswith("(") or text.startswith("model: "):  # a row of a table
                text = text.replace(label, polish)
        return text
    return words(text) if name.endswith(("connection", "item", "valves", "uses")) else text


def words(text):
    return WORDS.sub(lambda m: POLISH["words"][m.group()], text)


def is_polish(shop):
    return shop.settings["shop"].get("language") == "pl"


def say(shop, note):
    return in_polish(note) if is_polish(shop) else note


class MemoryBook:
    """The sales book from sales.py, kept in a list instead of SQLite."""

    def __init__(self):
        self.docs = []

    def _find(self, order_no, digest):
        for d in self.docs:
            if d["hash"] == digest or (order_no and order_no in (d["doc"].order_no, d["doc"].number)):
                doc = d["doc"]
                return sales.Document(
                    doc.number,
                    doc.created,
                    doc.order_no,
                    doc.payment,
                    doc.lines,
                    doc.email_total,
                    existing=True,
                )
        return None

    def find(self, message, card):
        return self._find(card.order_no, sales.message_digest(message))

    def by_order(self, order_no):
        return self._find(order_no.upper(), "")

    def create(self, message, card, shop, catalog, today=None, now=None):
        if card.issues or card.missing or not card.items:
            raise sales.NotReady(text(shop)["not_ready"])
        digest = sales.message_digest(message)
        found = self._find(card.order_no, digest)
        if found:
            found.warnings.append(text(shop)["entered"].format(found.number))
            return found
        lines, warnings = sales.price_lines(card, shop, catalog)
        if warnings:
            raise sales.NotReady(" ".join(say(shop, w) for w in warnings))
        now = now or datetime.now()
        number = f"SO {len(self.docs) + 1:04d}/{now.year}"
        doc = sales.Document(number, now.date().isoformat(), card.order_no, card.payment, lines, card.total)
        if card.total is not None and abs(card.total - doc.total) > 1:
            doc.warnings.append(text(shop)["total"].format(card.total, doc.total))
        self.docs.append({"doc": doc, "hash": digest, "at": now, "paid": None})
        return doc

    def mark_paid(self, order_no, today=None):
        for d in self.docs:
            if order_no.upper() in (d["doc"].order_no, d["doc"].number):
                d["paid"] = d["paid"] or clock.now
                return d["doc"].number
        return None

    def unpaid(self, payments, hours, now=None):
        now = now or clock.now
        out = []
        for d in self.docs:
            age = now - d["at"]
            if d["paid"] is None and d["doc"].payment in payments and age >= timedelta(hours=hours):
                doc = d["doc"]
                out.append(
                    {
                        "number": doc.number,
                        "created": d["at"].isoformat(timespec="minutes"),
                        "order_no": doc.order_no,
                        "payment": doc.payment,
                        "total": doc.total,
                        "hours": int(age.total_seconds() // 3600),
                    }
                )
        return out

    def list(self):
        return [
            {
                "number": d["doc"].number,
                "order_no": d["doc"].order_no,
                "payment": d["doc"].payment,
                "total": d["doc"].total,
                "at": d["at"].strftime("%d.%m %H:%M"),
                "paid": d["paid"] is not None,
                "lines": [
                    {"description": ln.description, "qty": ln.qty, "amount": ln.amount}
                    for ln in d["doc"].lines
                ],
            }
            for d in self.docs
        ]


class Clock:
    def __init__(self):
        self.now = datetime.now().replace(second=0, microsecond=0)


clock = Clock()
book = MemoryBook()
desks = {}


def desk_for(shop):
    if shop not in desks:
        root = DATA / shop
        desks[shop] = Desk(load_shop(root), load_rules(root), load_catalog(root), book=book)
    return desks[shop]


def process(shop, message):
    d = desk_for(shop)
    r = d.process(message)
    out = r.to_dict()
    out["card"] = asdict(r.card) if r.card else None
    out["entered"] = any(note.startswith("Already entered") for note in r.blocked)
    card, change = out["card"] or {}, out["change"] or {}
    for part, keys in (
        (out, ("blocked", "warnings", "facts")),
        (card, ("issues", "missing", "notes")),
        (change, ("summary",)),
    ):
        for key in keys:
            part[key] = [say(d.shop, note) for note in part.get(key, [])]
    if is_polish(d.shop):
        for item in card.get("items", []):
            item["name"], item["connection"] = words(item["name"]), words(item["connection"] or "")
    return json.dumps(out)


def enter(shop, message):
    d = desk_for(shop)
    r = d.process(message)
    if not r.card:
        return json.dumps({"error": text(d.shop)["no_order"]})
    try:
        doc = book.create(message, r.card, d.shop, d.reader.catalog, now=clock.now)
    except sales.NotReady as exc:
        return json.dumps({"error": str(exc)})
    return json.dumps(doc.to_dict())


def advance(hours):
    clock.now += timedelta(hours=hours)
    return state()


def reminders(shop):
    rows = desk_for(shop).reminders(clock.now)
    return json.dumps(rows)


def state():
    return json.dumps({"now": clock.now.strftime("%d.%m.%Y %H:%M"), "docs": book.list()})


# -- snippet editor ----------------------------------------------------------------
from orderdesk.composer import compose as _compose  # noqa: E402
from orderdesk.library import LibraryError, describe, put_replies, put_snippet, remove_snippet  # noqa: E402
from orderdesk.render import to_html, to_text  # noqa: E402


def library(shop):
    d = desk_for(shop)
    return json.dumps(describe(d.shop, d.rules))


def _guard(shop, fn):
    sh = desk_for(shop).shop
    try:
        fn(sh)
    except LibraryError as exc:
        return json.dumps({"error": say(sh, str(exc))})
    return library(shop)


def save_snippet(shop, payload):
    s = json.loads(payload)
    return _guard(shop, lambda sh: put_snippet(sh, s["name"], s["kind"], s.get("summary", ""), s["body"]))


def delete_snippet(shop, name):
    d = desk_for(shop)
    return _guard(shop, lambda sh: remove_snippet(sh, name, rules=d.rules, catalog=d.reader.catalog))


def save_replies(shop, payload):
    p = json.loads(payload)
    return _guard(shop, lambda sh: put_replies(sh, p["proposals"], p["replies"]))


def compose(shop, line, closing):
    d = desk_for(shop)
    email = _compose(line, d.shop, closing=closing)
    warnings = [say(d.shop, note) for note in email.warnings]
    return json.dumps(
        {"html": to_html(email, d.shop.settings["style"]), "text": to_text(email), "warnings": warnings}
    )
