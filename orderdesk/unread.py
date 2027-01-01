"""What a message says beyond what the desk understood.

A standard reply is right only when the customer said nothing else. So everything
the desk can account for is taken out of the message: contact details, greeting and
signature, products, payment, the phrases of its category and the filler words from
`[understood]` in triage.toml. A sentence with anything left in it goes to a person.
"""

from __future__ import annotations

import re
import unicodedata

from .extract import (
    BARE_PHONE_RE,
    CM_RE,
    EMAIL_RE,
    HW_RE,
    LABEL_RE,
    LIST_MARK,
    PHONE_RE,
    POWER_RE,
    QTY_LABEL_RE,
    RADIATOR_WORDS,
    SIZE_RE,
    UNITS,
    VALVE_WORDS,
    Reader,
)
from .money import AMOUNT_RE
from .triage import FOLD_CASE, find_typo, fold, phrase_pattern, strip_quoted

# -- contact details, on text that keeps its capital letters ---------------------------------
NAME = r"[A-Z][\w'’-]*"
PLACE = rf"(?:{NAME}|\d+[\w/]*|(?i:ul|al|os|pl|m|nr|no|st|street|road|lane|avenue|flat|apt)\b\.?)"
LABEL = (
    r"(?i:(?:dostawa na )?adres(?: dostawy)?|(?:(?:shipping|delivery) )?address|(?:deliver\w*|send|ship) to)"
)
# At the start of a line and only with a postcode: "cash on delivery", "delivery: Monday 5 January".
DELIVERY = r"(?im:^\W{0,3}(?:name and address|recipient|delivery|dostawa|odbiorca|wysylka(?: na)?))"
CONTACT = [
    re.compile(rf"(?:(?:{LABEL}|{DELIVERY})\s*:?\s*)?(?:{PLACE}(?:\s*,\s*|\s+)){{0,12}}?"
               rf"(?<!\d)\d{{2}}-\d{{3}}[ ,]+{NAME}(?:[ -]{NAME}){{0,2}}"),
    re.compile(rf"{LABEL}\s*:?\s*(?=[^\n?!]{{0,80}}\d){PLACE}(?:[ ,]+{PLACE}){{0,12}}"),
    re.compile(rf"(?i:\b(?:ul|al|os)\.)\s*{PLACE}(?:[ ,]+{PLACE}){{0,8}}"),
    re.compile(rf"(?i:\b(?:name|customer|klient|recipient|odbiorca|imie i nazwisko)\s*:)\s*{NAME}"
               rf"(?: {NAME}){{0,3}}"),
    PHONE_RE,
    BARE_PHONE_RE,
    EMAIL_RE,
    re.compile(r"(?im)^(?:sent from my|wyslane z|get outlook for).*$"),
]  # fmt: skip
LAST_NAME = re.compile(
    rf"(?:(?<=[.!?,])|(?<=\n))\s*(?:[A-Z]\. ?)?{NAME}(?: {NAME}){{0,2}}(?: (?:and|i|&) {NAME})?[.!]?\s*\Z"
)

# -- facts, on lower-case text -----------------------------------------------------------------
ORDER_REF = re.compile(
    r"(?:order|zamowieni\w*)?\s*(?:(?:no|nr|number|numer)\b\.?|#)\s*:?\s*#?\d{4,6}(?:/\d{4})?(?!\d)"
    r"|(?:order|zamowieni\w*)\s*:?\s*\d{4,6}(?:/\d{4})?(?!\d)|(?<!\w)so \d{4,}/\d{4}(?!\d)"
    r"|(?<![\d.,-])\d{5}(?![\d.,-]\d|\d)"
)
QTY = re.compile(
    rf"(?<![\d.,])\d{{1,2}}\s*(?:{UNITS}|{RADIATOR_WORDS}|{VALVE_WORDS})(?!\w)|(?<!\w)x\s*\d{{1,2}}(?!\w)"
)
PIPE = re.compile(r"(?<!\d)\d{2}\s*x\s*\d(?:[.,]\d)?(?:\s*mm)?(?!\w)|(?<!\d)\d{2}\s*mm(?!\w)")
SENTENCE_END = re.compile(r"(?<=[.!?])(?<!szt\.)(?<!nr\.)(?<!no\.)(?<!tel\.)(?<!ok\.)\s+|\n+")

SAME_REPLY = {
    "order": ("order", "order_request"),
    "order_request": ("order", "order_request"),
    "confirmation": ("confirmation", "payment"),
    "payment": ("confirmation", "payment"),
    "quote": ("quote",),
}


def _flat(text: str) -> str:
    """Without diacritics but with the same length and capitals, so positions still match."""
    out = []
    for ch in text.translate(FOLD_CASE):
        plain = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c))
        out.append(plain if len(plain) == 1 else " ")
    return "".join(out)


def _any(words: list[str]) -> re.Pattern:
    """One pattern for many phrases, the longest first; `word*` takes any ending."""
    patterns = sorted((phrase_pattern(w).pattern for w in words), key=len, reverse=True)
    return re.compile("|".join(patterns) or r"(?!)")


def _below_the_quote(message: str, start: int) -> str:
    """Lines the customer typed between or under the quoted ("> ") ones."""
    lines = [line.strip() for line in message[start:].splitlines() if line.strip()]
    first = next((i for i, line in enumerate(lines) if line.startswith(">")), len(lines))
    return "\n".join(line for line in lines[first:] if not line.startswith(">"))


class Unread:
    def __init__(self, reader: Reader, rules: dict):
        self.spec = rules.get("understood", {})
        phrases = {
            name: [p for p, _ in spec.get("phrases", [])]
            for name, spec in rules.get("categories", {}).items()
        }
        self.phrases = {name: _any(words) for name, words in phrases.items()}
        greetings, closings = (
            "|".join(sorted((fold(w) for w in self.spec.get(key, [])), key=len, reverse=True)) or "(?!)"
            for key in ("greetings", "closings")
        )
        self.greeting = re.compile(
            rf"\A\s*(?i:{greetings})"
            rf"(?: (?:(?i:pani?e? [a-z]+|pan\w*|sir|madam|or|there|all|shop|team)|{NAME})){{0,4}}"
            r" *(?=[,.!:\n]|\Z)"
        )
        self.closing = re.compile(
            rf"(?<!\w)(?i:{closings})(?!\w)[ ,.!]*(?:\s*{NAME}(?: (?:(?i:and|i|&) )?{NAME}){{0,3}})?"
            r" *(?=[,.!\n]|\Z)"
        )
        groups = (reader.model_re, reader.valve_re, reader.colour_re, reader.hint_re, reader.conn_re)
        # "White Matt" before "White", or a loose "matt" would be left over
        named = [group[name] for group in groups for name in sorted(group, key=len, reverse=True)]
        named += [reader.heater_re] if reader.heater_re else []
        models = "|".join(rx.pattern for rx in reader.model_re.values()) or "(?!)"
        before_model = re.compile(rf"(?<![\w.,-])\d{{1,2}}(?=\s+(?:[a-z]+\s+){{0,2}}(?:{models}))")
        payment = list(reader.payment_re.values())
        product = [AMOUNT_RE, ORDER_REF, CM_RE, SIZE_RE, LIST_MARK, QTY, before_model, POWER_RE, *payment,
                   *named, PIPE, reader.fittings_re]  # fmt: skip
        reply = [AMOUNT_RE, ORDER_REF, *payment]
        self.asks = _any(self.spec.get("asks", []))
        self.known, self.words, self.subject = {}, {}, {}
        for category, group in SAME_REPLY.items():
            about = ["order_request"] if "order" in group else group
            strong = [
                phrase
                for name in about
                for phrase, weight in rules["categories"].get(name, {}).get("phrases", [])
                if (weight > 1 or name == "quote") and not self.asks.fullmatch(fold(phrase))
            ]
            self.subject[category] = [_any(strong)]
            if category in ("order", "order_request", "quote"):
                self.subject[category] += [SIZE_RE, *named, *payment]
            fillers = [w for key in ("common", *group) for w in self.spec.get(key, [])]
            own = [p for name in group for p in phrases.get(name, [])]
            facts = reply if category in ("confirmation", "payment") else product
            # "quantity: 2" before the phrase "quantity:", or the number would be left over
            self.known[category] = [QTY_LABEL_RE, _any(own), *facts, _any(fillers)]
            names = reader.name_words if facts is product else []
            self.words[category] = [w.rstrip("*") for p in own + fillers for w in p.split()] + names

    def find(self, message: str, category: str) -> list[str]:
        """The sentences a standard reply for this category would leave unanswered."""
        if not self.spec or category not in self.known:
            return []
        body, cut = strip_quoted(message)
        if cut and message.startswith(body):
            body += "\n" + _below_the_quote(message, len(body))
        text = _flat(body)
        size = [HW_RE] if category in ("order", "order_request", "quote") else []  # can be on two lines
        for pattern in (self.greeting, *CONTACT, self.closing, *size):
            text = pattern.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), text)
        name = LAST_NAME.search(text)
        if name and not any(rx.search(name.group().lower()) for rx in self.phrases.values()):
            text = text[: name.start()] + " " * len(name.group())
        out, start = [], 0
        for end in [*SENTENCE_END.finditer(text), None]:
            stop = end.start() if end else len(text)
            if self._left(text[start:stop].lower(), category):
                out.append(" ".join(body[start:stop].split()))
            start = end.end() if end else stop
        return out

    def _left(self, sentence: str, category: str) -> bool:
        """True when the sentence has a word, a number or a question nobody accounted for."""
        itself, *_ = subject = self.subject[category]
        if "?" in sentence and (category in ("confirmation", "payment") or not itself.search(sentence)):
            return True
        # "Please prepare:" asks for what is listed below it
        named = (
            LABEL_RE.match(sentence)
            or sentence.rstrip().endswith(":")
            or any(rx.search(sentence) for rx in subject)
        )
        if self.asks.search(sentence) and not named:
            return True
        sentence = re.sub(r"(\d)(mm|cm|w|kw)\b", r"\1 \2", sentence)
        for pattern in self.known[category]:
            sentence = pattern.sub(" ", sentence)
        if re.search(r"[\d%]", sentence):
            return True
        return any(
            not any(find_typo(known, {word}) for known in self.words[category])
            for word in re.findall(r"[^\W\d_]+", sentence)
        )
