"""A simulated sales system: the order card becomes a sales document.

Nobody has to retype the order line by line: the checked order card is turned
into a document with prices from the catalogue, stored in SQLite. Only a clean
card (no problems, nothing missing) can become a document, and the same order
is never entered twice.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from .extract import Card, Item
from .snippets import Shop

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    number TEXT UNIQUE NOT NULL,
    created TEXT NOT NULL,
    order_no TEXT,
    message_hash TEXT UNIQUE NOT NULL,
    payment TEXT,
    total REAL NOT NULL,
    email_total REAL,
    paid_on TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS lines (
    document_id INTEGER NOT NULL REFERENCES documents(id),
    position INTEGER NOT NULL,
    description TEXT NOT NULL,
    qty INTEGER NOT NULL,
    unit_price REAL NOT NULL,
    amount REAL NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS documents_order_no ON documents(order_no) WHERE order_no IS NOT NULL;
"""


@dataclass
class Line:
    description: str
    qty: int
    unit_price: float
    item: Item | None = None  # the card item this price is for

    @property
    def amount(self) -> float:
        return round(self.qty * self.unit_price, 2)


@dataclass
class Document:
    number: str
    created: str
    order_no: str | None
    payment: str | None
    lines: list[Line]
    email_total: float | None = None
    existing: bool = False
    warnings: list[str] = field(default_factory=list)

    @property
    def total(self) -> float:
        return round(sum(line.amount for line in self.lines), 2)

    def to_dict(self) -> dict:
        return {
            "number": self.number,
            "created": self.created,
            "order_no": self.order_no,
            "payment": self.payment,
            "lines": [
                {
                    "description": ln.description,
                    "qty": ln.qty,
                    "unit_price": ln.unit_price,
                    "amount": ln.amount,
                }
                for ln in self.lines
            ],
            "total": self.total,
            "email_total": self.email_total,
            "existing": self.existing,
            "warnings": self.warnings,
        }


class NotReady(ValueError):
    """The order card still has problems or missing information."""


def default_db() -> Path:
    return Path(os.environ.get("ORDERDESK_DB", ".orderdesk/sales.sqlite"))


def radiator_price(spec: dict, size: str, colour: str | None, standard: set[str], surcharge: float) -> float:
    """Base + per square metre, a surcharge for non-standard colours, rounded to a shop price (...9.99)."""
    height, width = (int(x) for x in size.split("x"))
    price = spec["base"] + spec["per_m2"] * height * width / 1_000_000
    if colour and colour not in standard:
        price *= 1 + surcharge
    return round(round(price / 10) * 10 - 0.01, 2) if price > 100 else round(price, 2)


def price_lines(card: Card, shop: Shop, catalog: dict) -> tuple[list[Line], list[str]]:
    """Catalogue prices for every item on the card."""
    pricing = catalog.get("pricing", {})
    standard = set(pricing.get("standard_colours", []))
    surcharge = float(pricing.get("colour_surcharge", 0))
    lines, warnings = [], []
    for item in card.items:
        if item.kind == "radiator":
            spec = pricing.get("radiators", {}).get(item.name)
            if not spec or not item.size:
                warnings.append(f"No price for {item.name} {item.size or ''}".strip() + ".")
                continue
            price = radiator_price(spec, item.size, item.colour, standard, surcharge)
            desc = f"{item.name} {item.size} {item.colour or ''} {item.connection or ''}".split()
            lines.append(Line(" ".join(desc), item.qty, round(price, 2), item))
        elif item.kind == "heater":
            price = catalog.get("heaters", {}).get("prices", {}).get(str(item.power))
            if price is None:
                warnings.append(f"No price for a {item.power} W heater.")
                continue
            lines.append(Line(f"{item.name} {item.power} W", item.qty, float(price), item))
        else:
            snippet = next(
                (s for s in shop.snippets.values() if s.meta.get("name", "").startswith(item.name)), None
            )
            command = catalog.get("valves", {}).get(item.name, {}).get("command")
            snippet = shop.snippets.get(command) if command else snippet
            price = snippet.price_for(item.colour) if snippet and item.colour else None
            if price is None:
                warnings.append(f"No price for {item.name} {item.colour or ''}".strip() + ".")
                continue
            name = snippet.meta.get("name", f"{item.name} valve set")
            lines.append(Line(f"{name} {item.colour}", item.qty, float(price), item))
    return lines, warnings


def message_digest(message: str) -> str:
    return hashlib.sha256(" ".join(message.split()).encode()).hexdigest()


class SalesBook:
    def __init__(self, path: Path | str | None = None):
        path = Path(path) if path else default_db()
        if str(path) != ":memory:":
            path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        # The panel serves requests on several threads; a double click on "Enter the order"
        # must not create the order twice or give two documents the same number, and two threads
        # must not read through the shared connection at the same time either.
        self._lock = threading.RLock()
        self.db.executescript(SCHEMA)
        columns = {row[1] for row in self.db.execute("PRAGMA table_info(documents)")}
        for column in ("paid_on", "created_at"):  # a book made before payments were tracked
            if column not in columns:
                self.db.execute(f"ALTER TABLE documents ADD COLUMN {column} TEXT")

    def _find(self, order_no: str | None, digest: str) -> Document | None:
        row = self.db.execute(
            "SELECT id, number, created, order_no, payment, email_total FROM documents "
            "WHERE message_hash = ? OR order_no = ? OR number = ?",
            (digest, order_no, order_no),
        ).fetchone()
        if not row:
            return None
        lines = [
            Line(d, q, p)
            for d, q, p in self.db.execute(
                "SELECT description, qty, unit_price FROM lines WHERE document_id = ? ORDER BY position",
                (row[0],),
            )
        ]
        return Document(row[1], row[2], row[3], row[4], lines, row[5], existing=True)

    def find(self, message: str, card: Card) -> Document | None:
        """The document this order was already entered as, if any."""
        with self._lock:
            return self._find(card.order_no, message_digest(message))

    def create(
        self,
        message: str,
        card: Card,
        shop: Shop,
        catalog: dict,
        today: date | None = None,
        now: datetime | None = None,
    ) -> Document:
        if card.issues or card.missing or not card.items:
            raise NotReady("The order card has problems or missing information; fix them first.")
        with self._lock:
            return self._create(message, card, shop, catalog, today, now)

    def _create(self, message, card, shop, catalog, today, now) -> Document:
        digest = message_digest(message)
        found = self._find(card.order_no, digest)
        if found:
            found.warnings.append(f"Already entered as {found.number}; nothing new was created.")
            return found
        lines, warnings = price_lines(card, shop, catalog)
        if warnings:
            raise NotReady(" ".join(warnings))
        if now is None:
            now = datetime.combine(today, datetime.now().time()) if today else datetime.now()
        today = now.date()
        # the highest number this year, not the count: numbers stay unique if a row is ever removed
        last = self.db.execute(
            "SELECT COALESCE(MAX(CAST(substr(number, 4, instr(number, '/') - 4) AS INTEGER)), 0) "
            "FROM documents WHERE created LIKE ?",
            (f"{today.year}-%",),
        ).fetchone()
        number = f"SO {last[0] + 1:04d}/{today.year}"
        doc = Document(number, today.isoformat(), card.order_no, card.payment, lines, card.total)
        if card.total is not None and abs(card.total - doc.total) > 1:
            doc.warnings.append(
                f"The email says {card.total:.2f}, the price list gives {doc.total:.2f}. "
                "Check the prices or a discount."
            )
        with self.db:
            cur = self.db.execute(
                "INSERT INTO documents (number, created, order_no, message_hash, payment, total, "
                "email_total, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    number,
                    doc.created,
                    card.order_no,
                    digest,
                    card.payment,
                    doc.total,
                    card.total,
                    now.isoformat(timespec="minutes"),
                ),
            )
            self.db.executemany(
                "INSERT INTO lines VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (cur.lastrowid, i, ln.description, ln.qty, ln.unit_price, ln.amount)
                    for i, ln in enumerate(lines, 1)
                ],
            )
        return doc

    def list(self, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = self.db.execute(
                "SELECT number, created, order_no, payment, total, email_total FROM documents "
                "ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        keys = ("number", "created", "order_no", "payment", "total", "email_total")
        return [dict(zip(keys, row, strict=True)) for row in rows]

    def by_order(self, order_no: str) -> Document | None:
        """By the shop's order number or our document number ("SO 0002/2026")."""
        with self._lock:
            return self._find(order_no.upper(), "")

    def mark_paid(self, order_no: str, today: date | None = None) -> str | None:
        """Book a payment for an order. Returns the document number, or None if there is none."""
        key = order_no.upper()
        with self._lock:
            row = self.db.execute(
                "SELECT number FROM documents WHERE order_no = ? OR number = ?", (key, key)
            ).fetchone()
            if not row:
                return None
            with self.db:
                self.db.execute(
                    "UPDATE documents SET paid_on = COALESCE(paid_on, ?) WHERE number = ?",
                    ((today or date.today()).isoformat(), row[0]),
                )
        return row[0]

    def unpaid(self, payments: list[str], hours: int, now: datetime | None = None) -> list[dict]:
        """Orders with one of these payment methods, no payment booked and older than `hours` hours."""
        now = now or datetime.now()
        cutoff = (now - timedelta(hours=hours)).isoformat(timespec="minutes")
        marks = ", ".join("?" * len(payments)) or "''"
        since = "COALESCE(created_at, created || 'T00:00')"
        with self._lock:
            rows = self.db.execute(
                f"SELECT number, {since}, order_no, payment, total FROM documents "
                f"WHERE paid_on IS NULL AND payment IN ({marks}) AND {since} <= ? ORDER BY {since}, id",
                (*payments, cutoff),
            ).fetchall()
        keys = ("number", "created", "order_no", "payment", "total")
        out = [dict(zip(keys, row, strict=True)) for row in rows]
        for row in out:
            row["hours"] = int((now - datetime.fromisoformat(row["created"])).total_seconds() // 3600)
        return out
