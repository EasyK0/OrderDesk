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

from .money import AMOUNT_RE, NUMBER, ZLOTY, amounts, to_number
from .snippets import Shop, data_dir
from .triage import fold, one_typo, strip_quoted

SIZE_RE = re.compile(r"(?<!\d)(\d{3,4})\s*[x×*/]\s*(\d{2,4})(?!\d)")
RADIATOR_WORDS = r"(?:[a-z]+\s+)?(?:grzejniki|grzejnikow|radiators)|grzejnik\w*|radiator"
VALVE_WORDS = r"(?:[a-z]+\s+)?(?:zawor\w*|zestaw\w*|valves?|sets?)"
UNITS = r"x|szt\.?|pcs?|pieces?|sztuk\w*|kpl\.?|komplet\w*"
QTY_RE = re.compile(rf"(?<![\d.,])(\d{{1,2}})\s*(?:{UNITS}|{RADIATOR_WORDS})\b|\bx\s*(\d{{1,2}})\b")
SETS_RE = re.compile(r"(?<![\d.,])(\d{1,2})\s*(?:valve )?(?:sets?|zestaw\w*)(?: zaworow)?(?!\w)")  # of valves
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
# An amount beside these words is a part of the order, unless the line also speaks of the total.
PRICE_WORD_RE = re.compile(
    r"(?<!\w)(?:prices?|cen[aye]|cenie|each|apiece|per|szt\w*|pcs?|pieces?|shipping|delivery|wysylk\w*|dostaw\w*)(?!\w)"
)
TOTAL_WORD_RE = re.compile(r"(?<!\w)(?:sub)?(?:total|suma|razem(?! z )|lacznie|zaplaty|calosc)(?!\w)")
EMPTY_NOTES = {"brak", "-", "--", "none", "no", "nie", "n/a", "brak uwag", "no notes"}
# "Height: 1800, width: 600", "1800 high, 600 wide", in either order, on two lines, in cm; "1800 by 600".
_DIM = r"(?<!\d)\d{2,4}(?!\d)(?:\s*(?:mm|cm)(?!\w))?"
_H, _W = (
    rf"((?<!\w)(?:{words})(?:\s*\((?:mm|cm)\))?\s*:?\s*{_DIM}|{_DIM}\s*(?:{words})(?!\w))"
    for words in (r"wysoko\w*|wys\.?|height|high|tall|h", r"szeroko\w*|szer\.?|width|wide|w")
)
_THEN = r"(?:\W{1,4}|\s*\n\s*\d{1,2}[.)]\s*)"
HW_RE = re.compile(rf"{_H}{_THEN}{_W}|{_W}{_THEN}{_H}|(?<!z )(?<!from )({_DIM}) (?:na|by) ({_DIM})", re.I)
POWER_RE = re.compile(r"(?<![\d.,])\d(?:[.,]\d{1,2})?\s*kw(?!\w)|(?<!\d)\d{3,4}\s*w(?:at\w*)?(?!\w)")
LIST_MARK = re.compile(r"^\s*(?:\d{1,2}[.)](?!\d)|[-*•])")
# What a line of a list or form can say about a product named on another line.
DESCRIBES = {
    "size": {"radiator"},
    "connection": {"radiator"},
    "colour": {"radiator", "valves"},
    "power": {"heater"},
    "qty": {"radiator", "valves", "heater"},
}
LABEL_RE = re.compile(
    r"\W*(?:(?:radiator|valve(?: set)?|grzejnik\w*|zawor\w*) )?"
    r"(?:rozmiar\w*|wymiar\w*|sizes?|dimensions?|kolor\w*|colou?rs?|finish|wykonczeni\w*|podlaczeni\w*|"
    r"przylacz\w*|connections?|fittings?|rozstaw\w*|ilosc\w*|liczba|number of|ile|how many|amount|qty|"
    r"quantity|sztuk\w*|szt|moc|power)(?!\w)"
)
# A label at the start of a line: "Model - Vega", "Qty.... 2", or with the value on the next line.
LABEL_WORD = (
    r"(?:model|item|products?|produkt|grzejnik\w*|radiators?|sizes?|dimensions?|rozmiar|wymiary?|height|width|"
    r"wysokość|szerokość|wys\.?|szer\.?|colou?r|kolor|finish|wykończenie|connection|fittings?|podłączenie|"
    r"przyłącze|rozstaw|quantity|qty|amount|how many|ilość|liczba|ile|sztuk|szt\.?|valves?|sets?|zaw[oó]r\w*|"
    r"zestaw|power|moc|payment|pay|method|płatnoś\w+|zapłata|forma|sposób|metoda|delivery|shipping|address|name|and|to|"
    r"ship|dostaw[ay]|wysyłka|adres|na|dane|odbiorca|recipient|phone|mobile|contact|number|telefon|tel\.?|nr|numer)(?!\w)"
)
SET_OFF_RE = re.compile(
    rf"^(\W{{0,3}}(?:\d{{1,2}}[.)] ?)?{LABEL_WORD}(?: {LABEL_WORD}){{0,3}}(?: \([^()\n]{{1,20}}\))?)"
    rf"(?: ?(?:\.{{2,}}|…+|=|\||[-–—] ) ?|:?\n(?!\d{{1,2}}[.)]|[-*•\n]|{LABEL_WORD}))(?=\S)",
    re.I | re.M,
)
HXW_RE = re.compile(
    r" ?\((?:h|height|wys\w*\.?) x (?:w|width|szer\w*\.?)\)", re.I
)  # "Size (H x W): 1800x600"
QTY_LABEL_RE = re.compile(
    r"(?<!\w)(?:(?:ilosc|liczba|number of|ile|how many|amount|qty|quantity)"
    r"(?: (?:sztuk|grzejnik\w*|zawor\w*|zestaw\w*|pieces|radiators|valves|(?:valve )?sets))?\W{0,3}"
    r"|(?:sztuk\w*|szt\.?|pcs|pieces)\s*:\s*)"
    r"(\d{1,2})(?![\d.,]*\d|\s*[x×*/]\s*\d|\s\d{3}|\s*(?:zl|pln)(?!\w))"
)
CM_RE = re.compile(r"(?<!\d)(\d{2,3})\s*[x×*]\s*(\d{2,3})\s*cm\b")
PHONE_RE = re.compile(
    r"(?:tel\.?|telefon\w*|phone|mobile|komórk\w*|kom\.)\s*(?:nr\.?|number|kontaktowy)?\s*:?\s*"
    r"(\+?\d[\d \-()]{5,}\d)",
    re.I,
)
BARE_PHONE_RE = re.compile(r"(?<!\d)(?:\+?48[ -]?)?\d{3}[ -]?\d{3}[ -]?\d{3}(?!\d)")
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
    kind: str  # radiator | valves | heater
    name: str
    size: str | None = None
    colour: str | None = None
    connection: str | None = None
    qty: int = 1
    power: int | None = None  # heaters, in watts
    counted: bool = False  # the message states the quantity


@dataclass
class Card:
    items: list[Item] = field(default_factory=list)
    payment: str | None = None
    order_no: str | None = None
    total: float | None = None
    price: float | None = None  # the largest amount, when it is the price of a part and no total is stated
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
    ask_words: tuple[str, str] = ("We still need", "and")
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
        """One sentence the operator can paste: "We still need the size and the colour."."""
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


def _height_by_width(match: re.Match) -> str:
    """Write "height: 180 cm, width: 60 cm" as 1800x600; without a unit, 180 and 60 stay unread."""
    a, b, c, d, e, f = match.groups()
    sides = (a, b) if a else (d, c) if c else (e, f)
    height, width = (int(re.search(r"\d+", side).group()) * (10 if "cm" in side else 1) for side in sides)
    return f"{height}x{width}" if min(height, width) >= 200 else match.group()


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
        self.heater_name = catalog.get("heaters", {}).get("name", "Heater")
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
            r"(?<!\w)(?:alupex\w*|pex\w*(?:-al(?:-pex)?)?|miedz\w*|miedzian\w*|copper|multilayer)(?!\w)"
        )
        self.valve_word_re = re.compile(r"(?<!\w)(?:zawor\w*|valves?|zestaw\w*)(?!\w)")
        self.payment_re = {
            command: _inflected_re(words) for command, words in (rules or {}).get("payment_words", {}).items()
        }

    # -- reading --------------------------------------------------------------
    def _colours(self, text: str) -> list[str]:
        """Every colour named in a piece, longest match first ("biały mat" is one colour, not two)."""
        return self._named(self.colour_re, text)

    def _connections(self, text: str) -> list[str]:
        """Every connection named in a piece. "bottom, 50 mm apart" is one: "bottom" is a part of its name."""
        found = self._named(self.conn_re, text)
        words = self.catalog.get("connections", {})
        said = {c: {fold(w) for w in words[c] if _word_re([w]).search(text)} for c in found}
        return [
            c
            for c in found
            if not any(all(any(s in fold(w) for w in words[o]) for s in said[c]) for o in found if o != c)
        ]

    @staticmethod
    def _named(group: dict[str, re.Pattern], text: str) -> list[str]:
        found = sorted(
            (m.start(), -len(m.group()), name, m.end())
            for name, rx in group.items()
            for m in rx.finditer(text)
        )
        out, end = [], -1
        for start, _neg, name, stop in found:
            if start >= end:
                if name not in out:
                    out.append(name)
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
            and any(one_typo(after.group(1), w) for w in self.finish_words if len(w) >= 3)
        ):
            return None
        return colour

    def find_connection(self, text: str) -> str | None:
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
    def _qty(text: str, before: str = "") -> int | None:
        """Quantity after the product ("Vega ... - 2 szt.") or just before it ("3 szt. grzejnika Vega")."""
        text = SIZE_RE.sub(" ", CM_RE.sub(" ", text))  # "180 x 60 cm" is not "x 60"
        match = QTY_LABEL_RE.search(text) or QTY_RE.search(text) or _qty_prefix(before)
        if not match:
            matches = list(QTY_RE.finditer(before[-30:]))
            match = matches[-1] if matches else None
        return int(next(g for g in match.groups() if g)) if match else None

    def _fix_typos(self, text: str, card: Card) -> str:
        def fix(match: re.Match) -> str:
            word = match.group()
            if word in self.name_set or len(word) < 5:
                return word
            for name in self.name_words:
                if word.startswith(name) or name.startswith(word):
                    return word  # an ending, not a typo: "bialym", "matowa"
                if name[0] == word[0] and one_typo(name, word):
                    card.notes.append(f'Read "{word}" as "{name}".')
                    return name
            return word

        return re.sub(r"[a-z]+", fix, text)

    @staticmethod
    def _sizes(piece: str) -> list[str]:
        found = [f"{int(m.group(1)) * 10}x{int(m.group(2)) * 10}" for m in CM_RE.finditer(piece)]
        for match in SIZE_RE.finditer(CM_RE.sub(" ", piece)):
            a, b = int(match.group(1)), int(match.group(2))
            if 100 <= a <= 3000 and 100 <= b <= 3000 and not match.group(2).startswith("0"):
                found.append(f"{a}x{b}")
        return list(dict.fromkeys(found))

    def _size(self, piece: str) -> str | None:
        return next(iter(self._sizes(piece)), None)

    def _conflicts(self, name: str, piece: str, card: Card) -> None:
        """Note every detail that a piece gives twice with different values."""
        colours = self._colours(piece)
        if len(colours) > 1:
            card.colour_conflicts.append(f"{name}: {', '.join(colours)}")
        sizes = self._sizes(piece)
        if len({frozenset(size.split("x")) for size in sizes}) < 2:  # "500x1500 (width 500, height 1500)"
            sizes = []
        for what, values in (("sizes", sizes), ("connections", self._connections(piece))):
            if len(values) > 1:
                card.flag(
                    "conflict",
                    f"Two {what} for one product ({name}: {', '.join(values)}). Ask which one is meant.",
                )

    @staticmethod
    def _street(text: str, postcode: str) -> bool:
        """An address without a label: a house number that is nothing else, then the postcode."""
        numbers = (PHONE_RE, BARE_PHONE_RE, AMOUNT_RE, CM_RE, SIZE_RE, QTY_LABEL_RE, QTY_RE, POWER_RE)
        for rx in (*numbers, re.compile(r"\d+ mm"), re.compile(LIST_MARK.pattern, re.M)):
            text = rx.sub(" ", text)
        return bool(re.search(rf"(?<!\d)\d{{1,4}}(?!\d)\D{{1,40}}(?<![\d-]){postcode}(?![\d-])", text))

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

    def _described(self, line: str) -> dict:
        """What a line without a product name says about one: "Colour: white", "- 1800x600", "2 pcs"."""
        found = {
            "size": self._size(line),
            "colour": self._colour(line),
            "connection": self.find_connection(line),
            "power": self._power(line, ""),
            "qty": self._qty(SETS_RE.sub(r"\1 szt", line)),
        }
        line = LIST_MARK.sub("", line)
        if not LABEL_RE.match(line):  # no label: only when the line says nothing else
            for rx in (
                CM_RE,
                SIZE_RE,
                SETS_RE,
                QTY_RE,
                POWER_RE,
                self.valve_word_re,
                re.compile(RADIATOR_WORDS),
            ):
                line = rx.sub(" ", line)
            for group in (self.colour_re, self.conn_re):
                for name in sorted(group, key=len, reverse=True):
                    line = group[name].sub(" ", line)
            if re.search(r"\w", re.sub(r"(?<!\w)(?:mm|cm)(?!\w)", " ", line)):
                return {}
        return {key: value for key, value in found.items() if value is not None}

    def _next_uncounted(self, lines: list[tuple], qty: int, i: int) -> bool:
        """Has the next product after line i no quantity? In the block of the line `qty`, if that has one."""
        block = [n for n, line in enumerate(lines) if line[0] == lines[qty][0]]
        end = block[-1] + 1 if any(lines[n][2] for n in block) else len(lines)
        product = None
        for _block, line, items in lines[i + 1 : end]:
            if items and product:
                break
            product = product or items
            if any(item.counted for item in items) or (not items and "qty" in self._described(line)):
                return False
        return bool(product)

    def _place(self, lines: list[tuple[int, str, list[Item]]], card: Card) -> None:
        """Give each line of a list to the product it describes, or say that it is not clear which one.

        It belongs to the product named above it; to the next one when that one already
        has the detail, or when its own block starts with the details.
        """
        named = [(i, block, item) for i, (block, _line, items) in enumerate(lines) for item in items]
        for i, (block, line, items) in enumerate(lines):
            if items or not named:
                continue
            for key, value in self._described(line).items():
                kinds = DESCRIBES[key]
                if self.valve_word_re.search(line) or SETS_RE.search(line):
                    kinds = kinds & {"valves"}
                elif re.search(RADIATOR_WORDS, line):
                    kinds = kinds & {"radiator"}
                fits = [n for n in named if n[2].kind in kinds]
                above = [n for n in fits if n[0] < i]
                below = [n for n in fits if n[0] > i]
                if above and above[-1][1] != block and below and below[0][1] == block:
                    above = []

                def stated(item: Item, key: str = key) -> object:
                    return getattr(item, key) if key != "qty" or item.counted else None

                item = above[-1][2] if above else None
                again = item is not None and stated(item) == value
                if again and not (below and below[0][1] == block and stated(below[0][2]) is None):
                    continue
                if key == "qty" and value != 1 and item:
                    here = [n[2] for n in above if n[1] == block] or [n[2] for n in above]
                    if len([other for other in here if stated(other) is None]) > 1 or (
                        not LABEL_RE.match(line) and self._next_uncounted(lines, i, i)
                    ):
                        item, below = None, []  # "Quantity: 2" under two products
                if (item is None or stated(item) is not None) and below:
                    item = below[0][2]
                    if (
                        key == "qty"
                        and value != 1
                        and not above
                        and self._next_uncounted(lines, i, below[0][0])
                    ):
                        item = None  # "Quantity: 2" over two products
                if item is None or stated(item) is not None:
                    if kinds != {"valves"} or card.valves:  # an unnamed valve set is asked for anyway
                        card.flag("line", f'Not clear which product "{line.strip()}" belongs to.')
                    continue
                setattr(item, key, value)
                item.counted = item.counted or key == "qty"
                self._conflicts(item.name, line, card)

    def read(self, message: str) -> Card:
        message, _ = strip_quoted(message)
        card = Card()
        texts = self.shop.settings.get("texts", {})
        card.ask_words = (texts.get("ask_prefix", card.ask_words[0]), texts.get("ask_and", card.ask_words[1]))
        text = self._fix_typos(fold(message), card)
        text = re.sub(r"(\d)(mm|cm)\b", r"\1 \2", text)  # "50mm" -> "50 mm"
        text = NUMBER_WORDS_RE.sub(lambda m: str(NUMBER_WORDS[m.group()]), text)
        text = HW_RE.sub(_height_by_width, text)

        match = ORDER_NO_RE.search(message)
        card.order_no = match.group(1) if match else None
        match = TOTAL_RE.search(message)
        if match:
            card.total = to_number(match.group(1))
        phone = PHONE_RE.search(message) or BARE_PHONE_RE.search(message)
        card.has_phone = bool(phone)
        card.phone = phone.group(phone.lastindex or 0).strip() if phone else ""
        card.emails = [m.group(0).rstrip(".") for m in EMAIL_RE.finditer(message)]
        note = NOTE_RE.search(message)
        if note and note.group(1).strip(" .").lower() not in EMPTY_NOTES:
            card.customer_note = note.group(1).strip()
        found = sorted((m.start(), c) for c, rx in self.payment_re.items() for m in [rx.search(text)] if m)
        card.payments = [c for _, c in found]
        if found:  # the shop's own "Payment method:" line names it first
            card.payment = next(c for c, rx in self.payment_re.items() if rx.search(text))
        address = ADDRESS_RE.search(message)
        rule = self.shop.settings.get("rules", {}).get("postcode")
        card.has_address = bool(address or rule and self._street(text, rule))
        if address and rule:
            window = message[address.end() : address.end() + 160]
            if not re.search(rf"(?<![\d-]){rule}(?![\d-])", window):
                near = re.search(r"(?<![\d-])(\d{2}\s?-\s?\d{1,4}|\d{5})(?![\d-])", window)
                if near:
                    card.postcode_problem = near.group(1)

        lines, prices = [], []
        pieces = [(n, s) for n, block in enumerate(text.split("\n\n")) for s in self._segments(block)]
        for block, segment in pieces:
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
                + [(m.start(), m.end(), "heater", self.heater_name) for m in self._heater_hits(segment)]
            )
            lines.append((block, segment, []))
            words = re.search(r"[a-z]{2}", AMOUNT_RE.sub(" ", segment))
            part = bool(hits) or not words or bool(PRICE_WORD_RE.search(segment))
            part = part and not TOTAL_WORD_RE.search(segment)
            prices += [(amount, part) for amount in amounts(segment)]
            if not hits and re.match(r"model: ", segment):
                card.flag("line", f'Not clear which product "{segment.strip()}" is.')
            lead = segment[: hits[0][0]] if hits else ""
            for i, (begin, _end, kind, name) in enumerate(hits):
                piece = segment[begin : hits[i + 1][0] if i + 1 < len(hits) else len(segment)]
                # "... oraz 2 szt. grzejnika" at the end belongs to the next product.
                tail = _qty_prefix(piece) if i + 1 < len(hits) else None
                if tail:
                    piece = piece[: tail.start()]
                sets = SETS_RE.search(piece) if kind == "valves" else None
                stated = int(sets.group(1)) if sets else self._qty(piece, lead)
                qty = 1 if stated is None else stated
                lead = tail.group() if tail else ""
                if kind == "radiator":
                    self._conflicts(name, piece, card)
                    item = Item(
                        "radiator",
                        name,
                        size=self._size(piece),
                        colour=self._colour(piece),
                        connection=self.find_connection(piece),
                        qty=qty,
                    )
                elif kind == "heater":
                    item = Item("heater", name, qty=qty, power=self._power(piece, segment[:begin]))
                else:
                    item = Item("valves", name, colour=self._colour(piece), qty=qty)
                card.items.append(item)
                lines[-1][2].append(item)
                item.counted = stated is not None
        self._place(lines, card)
        if card.total is None and prices:  # no "total" word (or a typo in it): the largest amount
            card.price, part = max(prices)
            if not part or [item.qty for item in card.items] == [1]:
                card.total, card.price = card.price, None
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
    def _all_placed(self, card: Card) -> bool:
        """Is there a radiator for every valve set, one that it fits and in its colour?

        Then the other radiators are ordered without valves. Without a stated number of
        sets that is not known: "with Aqua Trio valves" can mean a set for each radiator.
        """
        free = {id(rad): rad.qty for rad in card.radiators}
        for valve in card.valves:
            fits = self.catalog.get("valves", {}).get(valve.name, {}).get("fits", [])
            sets = valve.qty
            for rad in card.radiators:
                if rad.connection in fits and rad.colour == valve.colour:
                    used = min(sets, free[id(rad)])
                    free[id(rad)] -= used
                    sets -= used
            if sets or not valve.counted:
                return False
        return True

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
            else:
                self._check_size(card, rad)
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

        doubtful = [] if self._all_placed(card) else radiators
        for rad in doubtful:
            if rad.connection == "electric" and valves:
                card.flag(
                    "electric_valves",
                    f"{rad.name} is electric, but the order has valves. Check with the customer.",
                    model=rad.name,
                )
        for valve in valves:
            spec = cat_valves.get(valve.name, {})
            water = [r for r in doubtful if r.connection and r.connection != "electric"]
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
            for rad in doubtful:
                if valve.colour and rad.colour and valve.colour != rad.colour:
                    card.flag(
                        "colour_mismatch",
                        f"{valve.name} is {valve.colour}, but the {rad.name} is {rad.colour}.",
                        valve=valve.name,
                        vcolour=valve.colour.lower(),
                        model=rad.name,
                        rcolour=rad.colour.lower(),
                    )
            amount = card.total or card.price or 0
            if spec.get("budget") and limit and amount > limit:
                least = "at least " if card.price else ""
                card.flag(
                    "budget",
                    f"{valve.name} is a budget set, but the order is {least}{amount:.2f} PLN.",
                    valve=valve.name,
                )
            elif spec.get("budget") and limit and card.total is None:
                card.missing.append("order total (needed to check the budget valve set)")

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

    def _check_size(self, card: Card, rad: Item) -> None:
        """A size outside [sizes] is not made; customers also write the width first."""
        height, width = (self.catalog.get("sizes", {}).get(side) for side in ("height", "width"))
        if not height or not width:
            return
        a, b = (int(x) for x in rad.size.split("x"))
        if any(height[0] <= h <= height[1] and width[0] <= w <= width[1] for h, w in ((a, b), (b, a))):
            return
        height, width = (f"{low}-{high}" for low, high in (height, width))
        card.flag(
            "size",
            f"{rad.name} {rad.size} is outside the size range (height {height} mm, width {width} mm).",
            model=rad.name,
            size=rad.size,
            height=height,
            width=width,
        )

    def _heated(self, card: Card) -> list[Item]:
        """The radiators the heaters are for: only the electric ones, when that is clear."""
        electric = [rad for rad in card.radiators if rad.connection == "electric"]
        above = None
        for item in card.items:
            if item.kind == "radiator":
                above = item
            elif item.kind == "heater" and not item.counted and above not in electric:
                return card.radiators
        enough = sum(heater.qty for heater in card.heaters) <= sum(rad.qty for rad in electric)
        return electric if enough else card.radiators

    def _check_heaters(self, card: Card) -> None:
        """A heater needs a radiator that can run on electricity, and a power that suits its size."""
        spec = self.catalog.get("heaters", {})
        powers = sorted(spec.get("powers", []))
        output = spec.get("output_per_m2", {})
        cat_rads = self.catalog.get("radiators", {})
        heated = self._heated(card)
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
            for rad in heated:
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
            near = [d for d in MAIL_DOMAINS if one_typo(domain, d)]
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
                if spec.get("budget") and limit and (card.total or card.price or 0) > limit:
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
