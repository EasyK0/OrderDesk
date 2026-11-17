"""One message in, everything the operator needs out.

The desk runs the steps in order: sort the message (triage), read the order
when it is one (extract), and assemble a draft reply from snippets when both
steps agree on what to say (composer). Nothing is sent: the operator reads the
card, fixes what is flagged and copies the draft.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

from .answers import facts
from .changes import read_change
from .composer import compose
from .extract import Card, Reader, load_catalog
from .plain import plain_text
from .render import to_html, to_text
from .snippets import Shop, data_dir
from .triage import Triage, classify

ORDER_CATEGORIES = {"order", "order_request"}
FACT_CATEGORIES = {"question", "quote", "change", "details", "order_request", "chase", "complaint"}


@dataclass
class Result:
    triage: Triage
    card: Card | None = None
    commands: list[str] = field(default_factory=list)
    draft_html: str = ""
    draft_text: str = ""
    warnings: list[str] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)
    ask: str = ""
    offer_line: str = ""
    facts: list[str] = field(default_factory=list)
    change: dict | None = None

    def to_dict(self) -> dict:
        card = None
        if self.card:
            card = asdict(self.card)
        t = self.triage
        return {
            "triage": {
                "category": t.category,
                "label": t.label,
                "action": t.action,
                "confidence": t.confidence,
                "reply_allowed": t.reply_allowed,
                "commands": t.commands,
                "reasons": t.reasons,
            },
            "card": card,
            "commands": self.commands,
            "draft_html": self.draft_html,
            "draft_text": self.draft_text,
            "warnings": self.warnings,
            "blocked": self.blocked,
            "ask": self.ask,
            "offer_line": self.offer_line,
            "facts": self.facts,
            "change": self.change,
        }


class Desk:
    def __init__(self, shop: Shop, rules: dict, catalog: dict | None = None, book=None):
        self.book = book  # optional SalesBook: an order already entered gets no second order email
        self.shop, self.rules = shop, rules
        self.reader = Reader(shop, catalog if catalog is not None else load_catalog(), rules)

    def process(self, message: str) -> Result:
        message = plain_text(message)
        triage = classify(message, self.shop, self.rules)
        result = Result(triage)
        if not triage.reply_allowed:
            result.blocked.append(f"{triage.label}: {triage.action}")
            return result

        if triage.category == "change":
            change = read_change(message, self.reader)
            result.change = {"order_no": change.order_no, "summary": change.summary()}
        if triage.category in FACT_CATEGORIES:
            result.facts = facts(message, self.reader)
        commands = list(triage.commands)
        if triage.category in ORDER_CATEGORIES:
            card = self.reader.card(message)
            result.card = card
            result.ask = card.ask_sentence
            if card.issues or card.missing:
                result.blocked += card.issues + [f"Missing: {m}" for m in card.missing]
                return result
            entered = self.book.find(message, card) if self.book else None
            if entered:
                result.blocked.append(
                    f"Already entered as {entered.number}. If this is a new message, the customer sent the "
                    "order again: do not send a second order email."
                )
                return result
            commands = card.commands
            if card.offer:
                colour = card.radiators[0].colour if card.radiators else None
                extra = [card.offer[0]] + ([colour.lower()] if colour else [])
                result.offer_line = " ".join(commands[:-1] + extra + commands[-1:])
        if triage.confidence == "low":
            result.blocked.append("The message type is not certain. Read it before answering.")
            return result
        if not commands:
            return result

        if result.card and any(
            self.shop.snippets.get(c) and self.shop.snippets[c].kind == "valves" for c in commands
        ):
            # The valve snippet already asks for the fittings; do not ask twice.
            fittings = self.reader.catalog.get("questions", {}).get("fittings")
            result.card.ask = [a for a in result.card.ask if a != fittings]
            result.ask = result.card.ask_sentence
        email = compose(" ".join(commands), self.shop, closing=result.ask)
        result.commands = commands
        result.draft_html = to_html(email, self.shop.settings["style"])
        result.draft_text = to_text(email)
        result.warnings = email.warnings
        return result


def demo_inbox(root: Path | None = None) -> list[dict]:
    """The labelled demo messages, without their test headers."""
    folder = (Path(root) if root else data_dir()) / "inbox"
    rows = []
    for path in sorted(folder.glob("*.txt")):
        raw = path.read_text(encoding="utf-8")
        _, _, body = raw.partition("\n---\n")
        rows.append({"id": path.stem, "text": (body or raw).strip()})
    return rows
