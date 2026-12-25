"""One message in, everything the operator needs out.

The desk runs the steps in order: sort the message (triage), read the order
when it is one (extract), and assemble a draft reply from snippets when both
steps agree on what to say (composer). Nothing is sent: the operator reads the
card, fixes what is flagged and copies the draft.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from .answers import facts
from .changes import read_change
from .composer import compose
from .extract import EMAIL_RE, HXW_RE, MAIL_DOMAINS, QTY_LABEL_RE, SET_OFF_RE, Card, Reader, load_catalog
from .money import FOREIGN_RE, ZLOTY, amounts
from .plain import plain_text
from .render import to_html, to_text
from .sales import price_lines
from .snippets import Shop, data_dir
from .triage import ORDER_CATEGORIES, PRICE_QUESTION_RE, Triage, _one_typo, classify, fold
from .unread import Unread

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
    proposal_html: str = ""  # a reply for a message that needs a person: read and adjust before sending
    proposal_text: str = ""
    proposal_line: str = ""  # the snippets the proposal is built from, to change it in the composer
    proposal_closing: str = ""  # the sentences about this message, placed before the footer
    details: list[dict] = field(default_factory=list)  # parameters for the proposed reply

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
            "proposal_html": self.proposal_html,
            "proposal_text": self.proposal_text,
            "proposal_line": self.proposal_line,
            "proposal_closing": self.proposal_closing,
        }


class Desk:
    def __init__(self, shop: Shop, rules: dict, catalog: dict | None = None, book=None):
        self.book = book  # optional SalesBook: an order already entered gets no second order email
        self.shop, self.rules = shop, rules
        self.reader = Reader(shop, catalog if catalog is not None else load_catalog(), rules)
        self.unread = Unread(self.reader, rules)

    def _quote(self, message: str, result: Result, commands: list[str]) -> tuple[list[str], str]:
        """Price every product the customer asks about from the price list.

        A draft is made only when every product has a model, size and colour
        and nothing is wrong with it; otherwise the prices that can be given and
        what to ask for are shown, and a person writes the reply.
        """
        card = self.reader.card(message)
        if not card.items:
            return [], ""
        result.card = card
        catalog = self.reader.catalog
        lines, warnings = price_lines(card, self.shop, catalog)
        texts = self.shop.settings.get("texts", {})
        template = texts.get("quote_line", "{item}: {price} PLN incl. VAT each, lead time {lead}")
        language = self.shop.settings.get("shop", {}).get("language", "en")
        times = catalog.get("lead_times", {})
        cat_rads = catalog.get("radiators", {})
        rows = []
        for line in lines:
            rad = line.item if line.item.kind == "radiator" else None
            if rad:
                stock = rad.colour in cat_rads.get(rad.name, {}).get("in_stock", [])
                lead = times.get("in_stock" if stock else "made_to_order", "")
            else:
                lead = times.get("valves", "")
            item = f"{rad.name} {rad.size}, {(rad.colour or '').lower()}" if rad else line.description
            rows.append(template.format(item=item, price=_money(line.unit_price, language), lead=lead))
        result.facts += [f"Price list: {row}" for row in rows]
        wanted = [m.split(": ")[-1].split(" ")[0] for m in card.missing]
        questions = catalog.get("questions", {})
        ask = [questions[k] for k in dict.fromkeys(wanted) if k in QUOTE_ASK and k in questions]
        prefix, conj = card.ask_words
        items = ask if len(ask) <= 1 else [", ".join(ask[:-1]), ask[-1]]
        result.ask = (f"{prefix} " + f" {conj} ".join(items) + ".") if ask else ""
        blocking = (
            card.issues
            or warnings
            or any(k in ("size", "colour", "power", "product", "valve") for k in wanted)
        )
        if DELIVERY_RE.search(fold(message)):
            result.blocked.append("Asks about delivery: add the delivery cost by hand.")
            blocking = True
        if blocking:
            result.blocked += (
                card.issues + warnings + [f"Missing: {m}" for m in card.missing if "payment" not in m]
            )
            return [], ""
        return commands, "\n".join(rows) + ("\n\n" + result.ask if result.ask else "")

    def _book_payment(self, message: str, result: Result, understood: bool) -> None:
        """Match a proof of payment to its order: book it, or say why it cannot be booked."""
        numbers = list(dict.fromkeys(ORDER_NUMBER_RE.findall(message)))
        known = [(n, self.book.by_order(n)) for n in numbers]
        known = [(n, doc) for n, doc in known if doc]
        if not known:
            result.facts.append(
                "No order in the sales system matches this payment"
                + (f" (numbers in the message: {', '.join(numbers)})" if numbers else " (no order number)")
                + ": find it by name or amount before confirming."
            )
            result.blocked.append("Payment not matched to an order.")
            return
        named = set(amounts(message))
        if len(named) != 1 or FOREIGN_RE.search(message):
            result.blocked.append(
                f"The amount paid for order {', '.join(n for n, _ in known)} is not clear from the message. "
                "Check the payment before confirming; nothing was booked."
            )
            return
        paid = named.pop()
        for order_no, doc in known:
            if abs(paid - doc.total) > 1:
                result.blocked.append(
                    f"Paid {paid:.2f}, but order {order_no} ({doc.number}) is {doc.total:.2f}. "
                    "Check the payment before confirming; nothing was booked."
                )
                language = self.shop.settings.get("shop", {}).get("language", "en")
                result.details.append(
                    {
                        "key": "amount" if paid < doc.total else "overpaid",
                        "paid": _money(paid, language),
                        "order_no": order_no,
                        "total": _money(doc.total, language),
                        "rest": _money(abs(doc.total - paid), language),
                    }
                )
                continue
            if not understood:
                continue
            self.book.mark_paid(order_no)
            result.facts.append(
                f"Payment booked for order {order_no} ({doc.number}): no reminder will be sent."
            )

    @staticmethod
    def _check_nip(message: str, result: Result) -> None:
        """A Polish tax number (NIP) has 10 digits and a check digit; a typo means a wrong invoice."""
        for match in NIP_RE.finditer(message):
            digits = re.sub(r"\D", "", match.group(1))
            ok = len(digits) == 10 and sum(
                int(d) * w for d, w in zip(digits, NIP_WEIGHTS, strict=False)
            ) % 11 == int(digits[9])
            if ok:
                result.facts.append(f"NIP {digits} is valid (check digit matches).")
            else:
                result.facts.append(
                    f"NIP {match.group(1).strip()} is not valid: ask the customer to check it."
                )
                result.blocked.append("The tax number (NIP) is not valid.")
                result.details.append({"key": "nip", "nip": match.group(1).strip()})

    def reminders(self, now: datetime | None = None) -> list[dict]:
        """Unpaid transfer orders past the shop's limit, each with a reminder draft ("pay or cancel?")."""
        rules = self.shop.settings.get("rules", {})
        command = rules.get("unpaid_reminder")
        if not self.book or not command or command not in self.shop.snippets:
            return []
        rows = self.book.unpaid(rules.get("unpaid_payments", []), int(rules.get("unpaid_hours", 24)), now)
        template = self.shop.settings.get("texts", {}).get(
            "order_ref", "Order number: {order_no}, amount: {total} PLN."
        )
        language = self.shop.settings.get("shop", {}).get("language", "en")
        for row in rows:
            ref = template.format(
                order_no=row["order_no"] or row["number"], total=_money(row["total"], language)
            )
            email = compose(command, self.shop, closing=ref)
            row["draft_html"] = to_html(email, self.shop.settings["style"])
            row["draft_text"] = to_text(email)
        return rows

    def process(self, message: str) -> Result:
        result = self._process(message)
        if not result.draft_text and result.triage.reply_allowed:
            self._propose(result)
        return result

    def _propose(self, result: Result) -> None:
        """Offer a reply for a message that needs a person, built from the shop's own texts.

        `proposals` in replies.toml says which snippets open the reply in each
        situation, and `replies` holds one sentence per problem. A proposal is
        made only when every problem has a sentence; anything else (a customer
        note, a wrong e-mail address, an order already entered) is left to the person.
        """
        proposals = self.shop.settings.get("proposals", {})
        replies = self.shop.settings.get("replies", {})
        category = result.triage.category
        lines: list[str] = []
        situation = category
        if category in ORDER_CATEGORIES and result.card:
            card = result.card
            if any(b.startswith("Already entered") for b in result.blocked) or not (card.issues or card.ask):
                return
            if any(d["key"] not in replies for d in card.details):
                return
            lines = [_fill(replies[d["key"]], d) for d in card.details]
            ask = card.ask
            if any(d["key"].startswith(("valve", "colour_mismatch", "budget")) for d in card.details):
                # The valve set is still open, so the fittings for it are not asked yet.
                fittings = self.reader.catalog.get("questions", {}).get("fittings")
                ask = [a for a in ask if a != fittings]
            if ask:
                lines.append(Card(ask=ask, ask_words=card.ask_words).ask_sentence)
            situation = "order"
        elif category == "quote":
            if not result.ask or any(b.startswith("Asks about delivery") for b in result.blocked):
                return
            lines = [result.ask]
        elif category in ("invoice", "payment"):
            lines = [_fill(replies[d["key"]], d) for d in result.details if d["key"] in replies]
            if not lines:
                return
        line = proposals.get(situation, "")
        commands = line.split()
        if not commands or any(c not in self.shop.snippets for c in commands):
            return
        result.proposal_line = line
        result.proposal_closing = "\n\n".join(lines)
        email = compose(line, self.shop, closing=result.proposal_closing)
        result.proposal_html = to_html(email, self.shop.settings["style"])
        result.proposal_text = to_text(email)

    def _is_order(self, message: str) -> bool:
        """A product with its size, how to pay and where to send it is an order without the word, too."""
        card = self.reader.read(message)
        sizes = all(item.size for item in card.radiators)
        text = QTY_LABEL_RE.sub(" ", fold(message))
        other = "?" in text or PRICE_QUESTION_RE.search(text) or ALREADY_RE.search(text) or card.order_no
        return bool(card.items and sizes and card.payment and card.has_address and not other)

    def _process(self, message: str) -> Result:
        message = HXW_RE.sub("", plain_text(message))
        message = SET_OFF_RE.sub(r"\1: ", message)  # "Model - Vega" -> "Model: Vega"
        triage = classify(message, self.shop, self.rules)
        if triage.category in ("unclear", "details") and self._is_order(message):
            spec = self.rules["categories"]["order_request"]
            why = "a product with its size, a payment method and a delivery address"
            sure = "low" if self.unread.find(message, "order_request") else "high"
            triage = Triage("order_request", spec["label"], spec["action"], sure, True, reasons=[why])
        result = Result(triage)
        if not triage.reply_allowed:
            result.blocked.append(f"{triage.label}: {triage.action}")
            if triage.category == "bounce":
                result.facts = bounced_addresses(message)
            return result

        if triage.category == "change":
            change = read_change(message, self.reader)
            result.change = {"order_no": change.order_no, "summary": change.summary()}
            if self.book and change.order_no and not self.book.by_order(change.order_no):
                result.facts.append(
                    f"Order {change.order_no} is not in the sales system: check the number with the customer."
                )
        if triage.category in FACT_CATEGORIES:
            result.facts += facts(message, self.reader)
        commands = list(triage.commands)
        closing = None
        sentences = self.unread.find(message, triage.category)
        unread = [f'Also says: "{sentence}" Read it before answering.' for sentence in sentences]
        if triage.category == "quote":
            commands, closing = self._quote(message, result, commands)
        if triage.category == "payment" and self.book and not triage.negated:
            self._book_payment(message, result, understood=not unread)
        if triage.category == "invoice":
            self._check_nip(message, result)
        if triage.category not in ORDER_CATEGORIES:
            result.blocked += unread
        if result.blocked:
            return result
        if triage.category in ORDER_CATEGORIES:
            card = self.reader.card(message)
            result.card = card
            result.ask = card.ask_sentence
            if card.issues or card.missing:
                # the issues already quote the customer's note
                in_note = [s.split(":", 1)[-1].strip() in card.customer_note for s in sentences]
                unread = [u for u, noted in zip(unread, in_note, strict=True) if not noted]
                result.blocked += card.issues + [f"Missing: {m}" for m in card.missing] + unread
                return result
            entered = self.book.find(message, card) if self.book else None
            if entered:
                result.blocked.append(
                    f"Already entered as {entered.number}. If this is a new message, the customer sent the "
                    "order again: do not send a second order email."
                )
                return result
            if unread:
                result.blocked += unread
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
        email = compose(" ".join(commands), self.shop, closing=closing if closing is not None else result.ask)
        result.commands = commands
        result.draft_html = to_html(email, self.shop.settings["style"])
        result.draft_text = to_text(email)
        result.warnings = email.warnings
        return result


ALREADY_RE = re.compile(r"(?<!\w)(?:ordered|received|zamowion\w*)(?!\w)")  # about an order made before
DELIVERY_RE = re.compile(r"(?<!\w)(?:dostaw\w*|wysylk\w*|transport\w*|deliver\w*|shipping)(?!\w)")
# The shop's order number, or the document number our own reminder gives; not an amount.
ORDER_NUMBER_RE = re.compile(
    rf"\bSO \d{{4,}}/\d{{4}}\b|(?<![\d.,/-])\d{{4,6}}(?![\d/-]|[.,]\d|\s*{ZLOTY}\b)", re.I
)
NIP_RE = re.compile(r"(?i)\bnip\s*:?\s*(?:pl)?\s*(\d[\d\- ]{8,14}\d)")
NIP_WEIGHTS = (6, 5, 7, 2, 3, 4, 5, 6, 7)
QUOTE_ASK = ("size", "colour", "connection", "power")


def _money(value: float, language: str) -> str:
    text = f"{value:,.2f}"
    return text.replace(",", " ").replace(".", ",") if language == "pl" else text


def _fill(template: str, values: dict) -> str:
    """Fill {placeholders}; one the problem does not have stays visible instead of failing."""
    return re.sub(r"\{(\w+)\}", lambda m: str(values.get(m.group(1), m.group(0))), template)


def bounced_addresses(message: str) -> list[str]:
    """The addresses a returned email names, with a guess when the provider looks mistyped."""
    out = []
    for email in dict.fromkeys(m.group(0).rstrip(".") for m in EMAIL_RE.finditer(message)):
        domain = email.rsplit("@", 1)[1].lower()
        if "mailer-daemon" in email.lower() or "postmaster" in email.lower():
            continue
        near = [d for d in MAIL_DOMAINS if d != domain and _one_typo(domain, d)]
        out.append(
            f"Returned: `{email}`" + (f" (probably `{email.rsplit('@', 1)[0]}@{near[0]}`)" if near else "")
        )
    return out


def demo_inbox(root: Path | None = None) -> list[dict]:
    """The labelled demo messages, without their test headers."""
    folder = (Path(root) if root else data_dir()) / "inbox"
    rows = []
    for path in sorted(folder.glob("*.txt")):
        raw = path.read_text(encoding="utf-8")
        _, _, body = raw.partition("\n---\n")
        rows.append({"id": path.stem, "text": (body or raw).strip()})
    return rows
