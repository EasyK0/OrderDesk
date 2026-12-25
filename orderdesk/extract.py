"""Read an order from free text and check it against the catalogue.

Orders arrive in many shapes: a shop notification with labelled fields, or a
customer's own email. The reader looks for things it knows (model names,
sizes, colours, connection words, valve sets, payment words) wherever they
are, instead of expecting a layout. Each field says whether it was found,
inferred or is missing, and every problem found becomes a plain sentence.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .money import NUMBER, ZLOTY, amounts, to_number
from .snippets import Shop, data_dir
from .triage import _one_typo, fold, strip_quoted

SIZE_RE = re.compile(r"(?<!\d)(\d{3,4})\s*[x×*/]\s*(\d{2,4})(?!\d)")
RADIATOR_WORDS = r"(?:[a-z]+\s+)?(?:grzejniki|grzejnikow|radiators)|grzejnik\w*|radiator"
VALVE_WORDS = r"(?:[a-z]+\s+)?(?:zawor\w*|zestaw\w*|valves?|sets?)"
UNITS = r"x|szt\.?|pcs?|pieces?|sztuk\w*|kpl\.?|komplet\w*"
QTY_RE = re.compile(rf"(?<![\d.,])(\d{{1,2}})\s*(?:{UNITS}|{RADIATOR_WORDS})\b|\bx\s*(\d{{1,2}})\b")
# The number of the next product: "2 x", "2 szt. grzejnika", "2 zestawy", or a bare "2" before the name.
QTY_PREFIX_RE = re.compile(
    rf"(?<![\w.,-])(\d{{1,2}})\s*(?:(?:{UNITS}|{RADIATOR_WORDS}|{VALVE_WORDS})(?!\w)(?:\s+[a-z]+){{0,2}}\s*|\s)$"
)
NOT_QTY_RE = re.compile(r"(?:\d|(?<!\w)(?:nr|no|poz|lp|item|pozycja|number)\.?)\s*$")
NUMBER_WORDS = {
    **{"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10},
    **{"dwa": 2, "dwie": 2, "trzy": 3, "cztery": 4, "piec": 5, "szesc": 6, "siedem": 7, "osiem": 8},
    **{"dziewiec": 9, "dziesiec": 10},
}
NUMBER_WORDS_RE = re.compile(rf"\b(?:{'|'.join(NUMBER_WORDS)})\b")
ORDER_NO_RE = re.compile(
    r"(?:order|zamówieni[ae]|zamowieni[ae])\s*(?:no\.?|nr\.?|number|numer|#)?\s*:?\s*#?(\d{4,6})"
    r"(?!\d|\s*[x×*]\s*\d|/\d{3}\b)",  # "order 1800x600" is a size
    re.I,
)
TOTAL_RE = re.compile(
    r"(?:subtotal|total|suma|razem(?: wychodzi)?|do zapłaty|łącznie)\s*:?\s*"
    rf"({NUMBER})\s*{ZLOTY}",
    re.I,
)
NOTE_RE = re.compile(
    r"^\s*(?:uwagi(?: klienta| do zamówienia)?|komentarz(?: klienta)?|customer notes?|notes?|comments?)"
    r"\s*:\s*(.*\S)",
    re.I | re.M,
)
EMPTY_NOTES = {"brak", "-", "--", "none", "no", "nie", "n/a", "brak uwag", "no notes"}
HW_RE = re.compile(
    r"(?:wysoko\w*|height|wys\.?)\s*:?\s*(\d{3,4})\s*(?:mm)?\W{1,3}"
    r"(?:szeroko\w*|width|szer\.?)\s*:?\s*(\d{3,4})"
)
CM_RE = re.compile(r"(?<!\d)(\d{2,3})\s*[x×*]\s*(\d{2,3})\s*cm\b")
PHONE_RE = re.compile(
    r"(?:tel\.?|telefon\w*|phone|mobile|komórk\w*|kom\.)\s*(?:nr\.?|number|kontaktowy)?\s*:?\s*"
    r"(\+?\d[\d \-()]{5,}\d)",
    re.I,
)
EMAIL_RE = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)*)", re.I)
# Mail providers whose names customers mistype ("gmial.com", "wp.p"): a near miss
# means our order email will bounce, so it is flagged before anything is sent.
MAIL_DOMAINS = [
    "gmail.com",
    "wp.pl",
    "o2.pl",
    "onet.pl",
    "interia.pl",
    "op.pl",
    "poczta.fm",
    "yahoo.com",
    "outlook.com",
    "hotmail.com",
    "icloud.com",
    "gazeta.pl",
    "tlen.pl",
    "vp.pl",
    "onet.eu",
    "live.com",
]
ADDRESS_RE = re.compile(r"(?:adres dostawy|shipping address|address|adres)\s*:", re.I)


@dataclass
class Item:
    kind: str  # radiator | valves
    name: str
    size: str | None = None
    colour: str | None = None
    connection: str | None = None
    qty: int = 1
    power: int | None = None  # heaters, in watts


@dataclass
class Card:
    items: list[Item] = field(default_factory=list)
    payment: str | None = None
    order_no: str | None = None
    total: float | None = None
    has_phone: bool = False
    has_address: bool = False
    mentions_valves: bool = False
    fittings_stated: bool = False
    customer_note: str = ""
    phone: str = ""
    postcode_problem: str = ""
    payments: list[str] = field(default_factory=list)
    colour_conflicts: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    ask: list[str] = field(default_factory=list)
    offer: list[str] = field(default_factory=list)
    ask_words: tuple[str, str] = ("Please also let us know", "and")
    issues: list[str] = field(default_factory=list)
    codes: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    commands: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    details: list[dict] = field(default_factory=list)

    def flag(self, code: str, sentence: str, key: str = "", **params) -> None:
        """`sentence` is for the operator; `key` and `params` fill the customer reply template."""
        if sentence not in self.issues:
            self.issues.append(sentence)
            self.codes.append(code)
            self.details.append({"key": key or code, **params})

    @property
    def ask_sentence(self) -> str:
        """One sentence the operator can paste: "Please also let us know: ..."."""
        if not self.ask:
            return ""
        prefix, conj = self.ask_words
        items = self.ask if len(self.ask) == 1 else [", ".join(self.ask[:-1]), self.ask[-1]]
        return f"{prefix} " + f" {conj} ".join(items) + "."

    @property
    def radiators(self) -> list[Item]:
        return [i for i in self.items if i.kind == "radiator"]

    @property
    def valves(self) -> list[Item]:
        return [i for i in self.items if i.kind == "valves"]

    @property
    def heaters(self) -> list[Item]:
        return [i for i in self.items if i.kind == "heater"]


def load_catalog(path: Path | None = None) -> dict:
    root = Path(path) if path else data_dir()
    return tomllib.loads((root / "catalog.toml").read_text(encoding="utf-8"))


def _qty_prefix(text: str) -> re.Match | None:
    """The quantity right before a product name; not "item 2" or the end of a phone number."""
    match = QTY_PREFIX_RE.search(text)
    return None if match and NOT_QTY_RE.search(text[: match.start()]) else match


def _word_re(words: list[str]) -> re.Pattern:
    alts = sorted({re.escape(fold(w)) for w in words}, key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:" + "|".join(alts) + r")(?!\w)")


def _inflected_re(words: list[str]) -> re.Pattern:
    """Like _word_re, but each word may take a Polish ending.

    "czarny mat" then also matches "czarnym matowym", "czarna matowa" and
    "biały" matches "białe" or "białym".
    """

    def word(w: str) -> str:
        if len(w) < 3 or not w.isalpha():
            return re.escape(w)
        stem = w.rstrip("aeiouy") if len(w.rstrip("aeiouy")) >= 3 else w
        return re.escape(stem) + r"[a-z]{0,4}"

    alts = sorted({r"\s+".join(word(t) for t in fold(w).split()) for w in words}, key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:" + "|".join(alts) + r")(?!\w)")


class Reader:
    def __init__(self, shop: Shop, catalog: dict, rules: dict | None = None):
        self.shop, self.catalog = shop, catalog
        colours = {c: [c, *w] for c, w in shop.settings.get("colours", {}).items()}
        for colour, words in catalog.get("colour_words", {}).items():
            colours.setdefault(colour, [colour]).extend(words)
        self.colour_re = {c: _inflected_re(w) for c, w in colours.items()}
        # Words that make a longer colour from a shorter one: "mat", "matt", "gloss", "matowy"...
        self.finish_words = {
            word
            for c, ws in colours.items()
            for alias in [c, *ws]
            for word in fold(alias).split()[1:]
            if word.isalpha()
        }
        self.conn_re = {c: _word_re(w) for c, w in catalog.get("connections", {}).items()}
        self.model_re = {m: _word_re([m]) for m in catalog.get("radiators", {})}
        self.valve_re = {v: _word_re([v]) for v in catalog.get("valves", {})}
        heater_words = catalog.get("heaters", {}).get("words", [])
        self.heater_re = _inflected_re(heater_words) if heater_words else None
        names = [*catalog.get("radiators", {}), *catalog.get("valves", {})]
        # Name words long enough to correct a typo in ("Poalr" -> polar). Short
        # ones are left out: "nova" is one letter away from the Polish "nowa".
        vocab = [*names, *(w for ws in colours.values() for w in ws)]
        vocab += [w for ws in catalog.get("connections", {}).values() for w in ws]
        vocab += [w for ws in (rules or {}).get("payment_words", {}).values() for w in ws]
        self.name_words = sorted({w for n in vocab for w in fold(n).split() if len(w) >= 5 and w.isalpha()})
        self.name_set = set(self.name_words)
        self.hint_re = {c: _inflected_re(w) for c, w in catalog.get("connection_hints", {}).items()}
        self.fittings_re = re.compile(
            r"(?<!\w)(?:alupex\w*|pex\w*|miedz\w*|miedzian\w*|copper|multilayer)(?!\w)"
        )
        self.valve_word_re = re.compile(r"(?<!\w)(?:zawor\w*|valves?|zestaw\w*)(?!\w)")
        self.payment_re = {
            command: _inflected_re(words) for command, words in (rules or {}).get("payment_words", {}).items()
        }

    # -- reading --------------------------------------------------------------
    def _colours(self, text: str) -> list[str]:
        """Every colour named in a piece, longest match first ("biały mat" is one colour, not two)."""
        found = sorted(
            (
                (m.start(), -len(m.group()), c, m.end())
                for c, rx in self.colour_re.items()
                for m in rx.finditer(text)
            ),
        )
        out, end = [], -1
        for start, _neg, colour, stop in found:
            if start >= end:
                if colour not in out:
                    out.append(colour)
                end = stop
        return out

    def _colour(self, text: str) -> str | None:
        found = [
            (m.start(), -len(m.group()), c, m.end())
            for c, rx in self.colour_re.items()
            for m in rx.finditer(text)
        ]
        if not found:
            return None
        _start, _len, colour, end = min(found)
        # "white mtat": a mistyped finish after the colour must not be dropped,
        # or White would be priced instead of White Matt. Then the colour is asked for.
        after = re.match(r"\s+([a-z]{3,6})(?![a-z])", text[end:])
        if (
            after
            and after.group(1) not in self.finish_words
            and any(_one_typo(after.group(1), w) for w in self.finish_words if len(w) >= 3)
        ):
            return None
        return colour

    def _connection(self, text: str) -> str | None:
        found = [(-len(m.group()), m.start(), c) for c, rx in self.conn_re.items() for m in rx.finditer(text)]
        return min(found)[2] if found else None

    def _heater_hits(self, segment: str) -> list[re.Match]:
        return list(self.heater_re.finditer(segment)) if self.heater_re else []

    @staticmethod
    def _power(piece: str, before: str) -> int | None:
        """Heater power: "1200 W", "1,2 kW", or just before the word ("600W grzałka")."""
        for text in (piece, before[-12:]):
            match = re.search(r"(?<![\d,.])(\d(?:[.,]\d{1,2})?)\s*kw(?!\w)", text)
            if match:
                return round(float(match.group(1).replace(",", ".")) * 1000)
            match = re.search(r"(?<![\d,.])(\d{3,4})\s*(?:w|wat\w*|watt\w*)(?!\w)", text)
            if match:
                return int(match.group(1))
        return None

    @staticmethod
    def _qty(text: str, before: str = "") -> int:
        """Quantity after the product ("Vega ... - 2 szt.") or just before it ("3 szt. grzejnika Vega")."""
        text = SIZE_RE.sub(" ", CM_RE.sub(" ", text))  # "180 x 60 cm" is not "x 60"
        match = QTY_RE.search(text) or _qty_prefix(before)
        if not match:
            matches = list(QTY_RE.finditer(before[-30:]))
            match = matches[-1] if matches else None
        if not match:
            return 1
        value = int(next(g for g in match.groups() if g))
        return value if value < 100 else 1

    def _fix_typos(self, text: str, card: Card) -> str:
        def fix(match: re.Match) -> str:
            word = match.group()
            if word in self.name_set or len(word) < 5:
                return word
            for name in self.name_words:
                if word.startswith(name) or name.startswith(word):
                    return word  # an ending, not a typo: "bialym", "matowa"
                if name[0] == word[0] and _one_typo(name, word):
                    card.notes.append(f'Read "{word}" as "{name}".')
                    return name
            return word

        return re.sub(r"[a-z]+", fix, text)

    @staticmethod
    def _size(piece: str) -> str | None:
        match = HW_RE.search(piece)
        if match:
            return f"{int(match.group(1))}x{int(match.group(2))}"
        match = CM_RE.search(piece)
        if match:
            return f"{int(match.group(1)) * 10}x{int(match.group(2)) * 10}"
        for match in SIZE_RE.finditer(piece):
            a, b = int(match.group(1)), int(match.group(2))
            if 100 <= a <= 3000 and 100 <= b <= 3000 and not match.group(2).startswith("0"):
                return f"{a}x{b}"
        return None

    def _segments(self, text: str) -> list[str]:
        """Split into item-sized pieces: lines, then sentences, then ' + ' and ';'."""
        parts = []
        for line in text.splitlines():
            parts += [
                p
                for p in re.split(
                    r"(?<=[.!?])(?<!szt\.)(?<!nr\.)(?<!ul\.)(?<!tel\.)(?<!ok\.)\s+|\s\+\s|;", line
                )
                if p.strip()
            ]
        return parts

    def read(self, message: str) -> Card:
        message, _ = strip_quoted(message)
        card = Card()
        texts = self.shop.settings.get("texts", {})
        card.ask_words = (texts.get("ask_prefix", card.ask_words[0]), texts.get("ask_and", card.ask_words[1]))
        text = self._fix_typos(fold(message), card)
        text = re.sub(r"(\d)(mm|cm)\b", r"\1 \2", text)  # "50mm" -> "50 mm"
        text = NUMBER_WORDS_RE.sub(lambda m: str(NUMBER_WORDS[m.group()]), text)

        match = ORDER_NO_RE.search(message)
        card.order_no = match.group(1) if match else None
        match = TOTAL_RE.search(message)
        if match:
            card.total = to_number(match.group(1))
        else:  # no "total" word (or a typo in it): take the largest amount with a currency
            card.total = max(amounts(message), default=None)
        phone = PHONE_RE.search(message)
        card.has_phone = bool(phone)
        card.phone = phone.group(1).strip() if phone else ""
        card.emails = [m.group(0).rstrip(".") for m in EMAIL_RE.finditer(message)]
        card.has_address = bool(ADDRESS_RE.search(message))
        note = NOTE_RE.search(message)
        if note and note.group(1).strip(" .").lower() not in EMPTY_NOTES:
            card.customer_note = note.group(1).strip()
        found = sorted((m.start(), c) for c, rx in self.payment_re.items() for m in [rx.search(text)] if m)
        card.payments = [c for _, c in found]
        if found:  # the shop's own "Payment method:" line names it first
            card.payment = next(c for c, rx in self.payment_re.items() if rx.search(text))
        address = ADDRESS_RE.search(message)
        rule = self.shop.settings.get("rules", {}).get("postcode")
        if address and rule:
            window = message[address.end() : address.end() + 160]
            if not re.search(rf"(?<![\d-]){rule}(?![\d-])", window):
                near = re.search(r"(?<![\d-])(\d{2}\s?-\s?\d{1,4}|\d{5})(?![\d-])", window)
                if near:
                    card.postcode_problem = near.group(1)

        for segment in self._segments(text):
            hits = sorted(
                [
                    (m.start(), m.end(), "radiator", name)
                    for name, rx in self.model_re.items()
                    for m in rx.finditer(segment)
                ]
                + [
                    (m.start(), m.end(), "valves", name)
                    for name, rx in self.valve_re.items()
                    for m in rx.finditer(segment)
                ]
                + [(m.start(), m.end(), "heater", "Heater") for m in self._heater_hits(segment)]
            )
            lead = segment[: hits[0][0]] if hits else ""
            for i, (begin, _end, kind, name) in enumerate(hits):
                piece = segment[begin : hits[i + 1][0] if i + 1 < len(hits) else len(segment)]
                # "... oraz 2 szt. grzejnika" at the end belongs to the next product.
                tail = _qty_prefix(piece) if i + 1 < len(hits) else None
                if tail:
                    piece = piece[: tail.start()]
                qty = self._qty(piece, lead)
                lead = tail.group() if tail else ""
                if kind == "radiator":
                    colours = self._colours(piece)
                    if len(colours) > 1:
                        card.colour_conflicts.append(f"{name}: {', '.join(colours)}")
                    item = Item(
                        "radiator",
                        name,
                        size=self._size(piece),
                        colour=self._colour(piece),
                        connection=self._connection(piece),
                        qty=qty,
                    )
                elif kind == "heater":
                    item = Item("heater", name, qty=qty, power=self._power(piece, segment[:begin]))
                else:
                    item = Item("valves", name, colour=self._colour(piece), qty=qty)
                card.items.append(item)
        if not card.valves and self.valve_word_re.search(text):
            card.mentions_valves = True
        card.fittings_stated = bool(self.fittings_re.search(text))
        hinted = [c for c, rx in self.hint_re.items() if rx.search(text)]
        for rad in card.radiators:
            if not rad.connection and len(hinted) == 1:
                rad.connection = hinted[0]
                card.notes.append(f"{rad.name}: connection {hinted[0]} read from the customer's description.")
        return card

    # -- checking -------------------------------------------------------------
    def check(self, card: Card) -> Card:
        radiators, valves = card.radiators, card.valves
        cat_rads = self.catalog.get("radiators", {})
        cat_valves = self.catalog.get("valves", {})
        limit = self.shop.settings.get("rules", {}).get("budget_limit")

        if not card.items:
            card.missing.append("product")
        for rad in radiators:
            spec = cat_rads.get(rad.name, {})
            if not rad.connection and len(spec.get("connections", [])) == 1:
                rad.connection = spec["connections"][0]
                card.notes.append(f"{rad.name} is only made with a {rad.connection} connection.")
            if not rad.size:
                card.missing.append(f"{rad.name}: size")
            if not rad.colour:
                card.missing.append(f"{rad.name}: colour")
            if not rad.connection:
                card.missing.append(f"{rad.name}: connection")
            elif rad.connection not in spec.get("connections", []):
                card.flag(
                    "connection",
                    f"{rad.name} is not made with a {rad.connection} connection "
                    f"(available: {', '.join(spec.get('connections', []))}).",
                    model=rad.name,
                    connection=self.conn_label(rad.connection),
                    available=", ".join(self.conn_label(c) for c in spec.get("connections", [])),
                )
            if rad.connection == "electric" and valves:
                card.flag(
                    "electric_valves",
                    f"{rad.name} is electric, but the order has valves. Check with the customer.",
                    model=rad.name,
                )

        for valve in valves:
            spec = cat_valves.get(valve.name, {})
            water = [r for r in radiators if r.connection and r.connection != "electric"]
            for rad in water:
                if rad.connection not in spec.get("fits", []):
                    suggest = ", ".join(
                        n for n, v in cat_valves.items() if rad.connection in v.get("fits", [])
                    )
                    card.flag(
                        "valve_fit",
                        f"{valve.name} does not fit the {rad.name} {rad.connection} connection "
                        f"(it fits {', '.join(spec.get('fits', []))}).",
                        valve=valve.name,
                        model=rad.name,
                        connection=self.conn_label(rad.connection),
                        fits=", ".join(self.conn_label(c) for c in spec.get("fits", [])),
                        key="valve_fit" if suggest else "valve_fit_none",
                        suggest=suggest,
                    )
            if not valve.colour:
                card.missing.append(f"{valve.name}: colour")
            elif valve.colour not in spec.get("colours", []):
                card.flag(
                    "valve_colour",
                    f"{valve.name} is not made in {valve.colour}.",
                    valve=valve.name,
                    colour=valve.colour.lower(),
                    colours=", ".join(c.lower() for c in spec.get("colours", [])),
                )
            for rad in radiators:
                if valve.colour and rad.colour and valve.colour != rad.colour:
                    card.flag(
                        "colour_mismatch",
                        f"{valve.name} is {valve.colour}, but the {rad.name} is {rad.colour}.",
                        valve=valve.name,
                        vcolour=valve.colour.lower(),
                        model=rad.name,
                        rcolour=rad.colour.lower(),
                    )
            if spec.get("budget") and limit and card.total is None:
                card.missing.append("order total (needed to check the budget valve set)")
            if spec.get("budget") and limit and card.total and card.total > limit:
                card.flag(
                    "budget",
                    f"{valve.name} is a budget set, but the order is {card.total:.2f} PLN.",
                    valve=valve.name,
                )

        self._check_heaters(card)
        limit_qty = self.shop.settings.get("rules", {}).get("unusual_qty", 10)
        for item in card.items:
            if item.qty == 0 or item.qty >= limit_qty:
                card.flag(
                    "quantity",
                    f"{item.name}: quantity {item.qty} is unusual. Check it with the customer.",
                    name=item.name,
                    qty=item.qty,
                )
        for conflict in card.colour_conflicts:
            model, _, colours = conflict.partition(": ")
            card.flag(
                "colour_conflict",
                f"Two colours for one product ({conflict}). Ask which one is meant.",
                model=model,
                colours=colours.lower(),
            )
        if len(set(card.payments)) > 1:
            card.flag(
                "payment_conflict",
                f"More than one payment method in the message ({', '.join(dict.fromkeys(card.payments))}).",
            )
        if card.postcode_problem:
            card.flag(
                "postcode",
                f"Postcode {card.postcode_problem} is not in the right format. Check the delivery address.",
                postcode=card.postcode_problem,
            )
        self._check_contact(card)
        if card.customer_note:
            card.flag(
                "customer_note", f'Customer note: "{card.customer_note}". Read it before the order email.'
            )
        if not card.payment:
            card.missing.append("payment method")
        if card.mentions_valves:
            card.missing.append("valve set (valves are mentioned, but no set name was recognised)")

        # Suggested commands, only when nothing is wrong.
        if not card.issues and not card.missing and not radiators and valves:
            # Valves only: confirm payment and lead time, do not offer valves again.
            card.commands = [card.payment, self.catalog.get("lead_times", {}).get("valves", "2-4 days")]
        elif not card.issues and not card.missing and radiators:
            commands = [card.payment]
            for valve in valves:
                command = cat_valves.get(valve.name, {}).get("command")
                if command:
                    commands.append(command)
            colour = (valves[0].colour if valves else None) or radiators[0].colour
            if colour and valves:
                commands.append(colour.lower())
            commands.append(self.lead_time(card))
            card.commands = commands
        self._ask_and_offer(card)
        return card

    def conn_label(self, connection: str) -> str:
        """How the shop writes a connection to a customer: the first word in the catalogue."""
        words = self.catalog.get("connections", {}).get(connection, [])
        return words[0] if words else connection

    def _check_heaters(self, card: Card) -> None:
        """A heater needs a radiator that can run on electricity, and a power that suits its size."""
        spec = self.catalog.get("heaters", {})
        powers = sorted(spec.get("powers", []))
        output = spec.get("output_per_m2", {})
        cat_rads = self.catalog.get("radiators", {})
        for heater in card.heaters:
            if heater.power is None:
                card.missing.append("heater: power")
            elif powers and heater.power not in powers:
                card.flag(
                    "heater_power",
                    f"A {heater.power} W heater is not made (powers: {', '.join(map(str, powers))} W).",
                    key="heater_made",
                    power=heater.power,
                    powers=", ".join(map(str, powers)),
                )
            for rad in card.radiators:
                if "electric" not in cat_rads.get(rad.name, {}).get("connections", []):
                    card.flag(
                        "heater_radiator",
                        f"{rad.name} cannot take a heater (it is not made as electric).",
                        model=rad.name,
                    )
                    continue
                if heater.power is None or not rad.size or rad.name not in output:
                    continue
                height, width = (int(x) for x in rad.size.split("x"))
                watts = output[rad.name] * height * width / 1_000_000
                fit = max([p for p in powers if p <= watts * 1.1] or powers[:1])
                if heater.power > watts * 1.1 or heater.power < watts * 0.6:
                    strength = "too strong" if heater.power > watts else "too weak"
                    card.flag(
                        "heater_power",
                        f"A {heater.power} W heater is {strength} for {rad.name} {rad.size} "
                        f"(about {watts:.0f} W of output). Suggest {fit} W.",
                        key="heater_strong" if heater.power > watts else "heater_weak",
                        power=heater.power,
                        model=rad.name,
                        size=rad.size,
                        watts=f"{watts:.0f}",
                        fit=fit,
                    )

    def _check_contact(self, card: Card) -> None:
        """A phone number with the wrong number of digits or a mistyped mail provider."""
        digits = self.shop.settings.get("rules", {}).get("phone_digits")
        if card.phone and digits:
            number = re.sub(r"\D", "", card.phone)
            for prefix in ("0048", "48"):
                if len(number) == digits + len(prefix) and number.startswith(prefix):
                    number = number[len(prefix) :]
            if len(number) != digits:
                card.flag(
                    "phone",
                    f"Phone number {card.phone} has {len(number)} digits, not {digits}. "
                    "Ask the customer for the right number (the courier needs it).",
                    phone=card.phone,
                )
        for email in card.emails:
            domain = email.rsplit("@", 1)[1].lower()
            if domain in MAIL_DOMAINS:
                continue
            near = [d for d in MAIL_DOMAINS if _one_typo(domain, d)]
            if near:
                card.flag(
                    "email",
                    f"E-mail {email} looks mistyped ({near[0]}?). An email to it would come back; "
                    "check the address with the customer by phone.",
                )

    def _ask_and_offer(self, card: Card) -> None:
        questions = self.catalog.get("questions", {})
        cat_valves = self.catalog.get("valves", {})
        wanted = []
        for missing in card.missing:
            key = missing.split(": ")[-1].split(" ")[0]
            wanted.append({"method": "payment"}.get(key, key))
        if any(cat_valves.get(v.name, {}).get("fittings") for v in card.valves) and not card.fittings_stated:
            wanted.append("fittings")
        if card.items and not card.order_no:  # the customer's own email, not a shop notification
            if not card.has_phone:
                wanted.append("phone")
            if not card.has_address:
                wanted.append("address")
        card.ask = list(dict.fromkeys(questions[k] for k in wanted if k in questions))

        # Valve offer: the order has no valves and the connection takes a set we sell.
        if card.valves or card.issues:
            return
        limit = self.shop.settings.get("rules", {}).get("budget_limit")
        for rad in card.radiators:
            for spec in cat_valves.values():
                if rad.connection not in spec.get("fits", []):
                    continue
                if spec.get("budget") and limit and card.total and card.total > limit:
                    continue
                if rad.colour and rad.colour not in spec.get("colours", []):
                    continue
                if spec["command"] not in card.offer:
                    card.offer.append(spec["command"])

    def lead_time(self, card: Card) -> str:
        times = self.catalog.get("lead_times", {})
        cat_rads = self.catalog.get("radiators", {})
        in_stock = all(r.colour in cat_rads.get(r.name, {}).get("in_stock", []) for r in card.radiators)
        return times.get("in_stock" if in_stock and card.radiators else "made_to_order", "5-7 weeks")

    def card(self, message: str) -> Card:
        return self.check(self.read(message))
