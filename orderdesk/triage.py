"""Sort an incoming message into a category with plain rules, before anything replies.

The point is safety as much as speed: spam, unrelated messages and anything
unclear must never get an automatic reply, and a change request must stop the
standard order email. Every decision comes with the phrases that caused it.
"""

from __future__ import annotations

import re
import tomllib
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .snippets import Shop, data_dir

URL_RE = re.compile(r"https?://\S+|www\.\S+", re.I)
MAX_BODY = 20000

# Where an earlier message starts inside a reply. Everything from there down is
# the shop's own text or older history and must not be scored.
QUOTE_MARKERS = [
    r"^[^\S\n]*>",
    r"^[^\S\n]*(w dniu|dnia) .{0,80}(napisał|napisała|napisal|napisala|pisze)",
    r"^[^\S\n]*on .{0,120} wrote:?[^\S\n]*$",
    r"schrieb am",
    r"^[^\S\n]*-{2,}[^\S\n]*(original message|oryginalna wiadomość|wiadomość oryginalna"
    r"|forwarded message|wiadomość przekazana|przekazana wiadomość)",
    r"^[^\S\n]*(from|od|wysłano|sent|data|date):\s.*$\n\s{0,20}(sent|to|do|wysłano|date|data|subject|temat):",
    r"^[^\S\n]*wiadomość napisana przez",
    r"^[^\S\n]*-- ?$",
]
QUOTE_RE = re.compile("|".join(f"(?:{m})" for m in QUOTE_MARKERS), re.I | re.M)
FOLD = str.maketrans({"ł": "l", "Ł": "l"})
FOLD_CASE = str.maketrans({"ł": "l", "Ł": "L"})


@dataclass
class Triage:
    category: str
    label: str
    action: str
    confidence: str
    reply_allowed: bool
    commands: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    scores: dict[str, float] = field(default_factory=dict)
    negated: bool = False  # "I do not confirm", "I have not paid"


def load_rules(path: Path | None = None) -> dict:
    root = Path(path) if path else data_dir()
    return tomllib.loads((root / "triage.toml").read_text(encoding="utf-8"))


def fold(text: str) -> str:
    """Lower-case and drop diacritics, so "zamówienie" and "zamowienie" match alike."""
    text = unicodedata.normalize("NFKD", text.translate(FOLD).lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


FORWARD_RE = re.compile(
    r"^[^\S\n]*-{2,}[^\S\n]*(forwarded message|wiadomość przekazana|przekazana wiadomość)[^\S\n]*-*[^\S\n]*$",
    re.I | re.M,
)
HEADER_RE = re.compile(
    r"^[^\S\n]*(from|od|to|do|cc|subject|temat|date|data|sent|wysłano):.*$\n?", re.I | re.M
)
FORWARD_NOTE_WORDS = 12


def strip_quoted(message: str) -> tuple[str, bool]:
    """Cut a reply at the first quoted earlier message. Returns (new part, was cut).

    A colleague's short note above a forwarded message ("can you answer this?")
    says nothing about the customer, so then the forwarded body is scored instead.
    """
    forward = FORWARD_RE.search(message)
    if forward and len(message[: forward.start()].split()) <= FORWARD_NOTE_WORDS:
        body = HEADER_RE.sub("", message[forward.end() :]).strip()
        if body:
            return strip_quoted(body)[0], True
    match = QUOTE_RE.search(message)
    if match and message[: match.start()].strip():
        return message[: match.start()], True
    return message, False


def _pattern(phrase: str) -> re.Pattern:
    """A phrase matches whole words; a trailing * on a word matches any ending (Polish cases)."""
    parts = []
    for word in fold(phrase).split(" "):
        stem = word.endswith("*") and len(word) > 1
        parts.append(re.escape(word.rstrip("*")) + (r"\w*" if stem else ""))
    return re.compile(r"(?<!\w)" + r"\s+".join(parts) + r"(?!\w)")


_CACHE: dict[str, re.Pattern] = {}


def _find(phrase: str, text: str) -> bool:
    if phrase not in _CACHE:
        _CACHE[phrase] = _pattern(phrase)
    return _CACHE[phrase].search(text) is not None


def _one_typo(a: str, b: str) -> bool:
    """True if b is a with one letter changed, added, dropped or two neighbours swapped."""
    if a == b or abs(len(a) - len(b)) > 1:
        return a == b
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        return len(diff) == 1 or (
            len(diff) == 2
            and diff[1] == diff[0] + 1
            and a[diff[0]] == b[diff[1]]
            and a[diff[1]] == b[diff[0]]
        )
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    return any(long_[:i] + long_[i + 1 :] == short for i in range(len(long_)))


def _find_typo(phrase: str, words: set[str]) -> bool:
    """Typo-tolerant match for single long words, e.g. "ciekine" for "cieknie"."""
    word = fold(phrase)
    if " " in word or len(word.rstrip("*")) < 6:
        return False
    words = {w for w in words if w[:1] == word[:1]}  # typos rarely hit the first letter
    if word.endswith("*"):
        stem = word[:-1]
        return any(
            _one_typo(stem, w[: len(stem)]) or _one_typo(stem, w[: len(stem) + 1])
            for w in words
            if len(w) >= len(stem) - 1
        )
    return any(_one_typo(word, w) for w in words if abs(len(w) - len(word)) <= 1)


# A "no" up to two words before the phrase, with no comma or line end between them.
NEGATION = r"(?<!\w)(?:nie|not|never|cannot|\w+n['’]t|unable to|refuse to)[^\S\n]+(?:\w+[^\S\n]+){0,2}"


def _negated(phrases: list[str], text: str) -> bool:
    return any(re.search(NEGATION + _pattern(p.lstrip("~")).pattern, text) for p in phrases)


PRICE_QUESTION_RE = re.compile(
    r"(?<!\w)(?:ile|cen(?!t)\w*|koszt\w*|wycen\w*|ofert\w*|quote\w*|price\w*|cost\w*|how much)(?!\w)"
)


# Anything else in the question (delivery, payment, dates, fitting) needs a person.
OTHER_TOPIC_RE = re.compile(
    r"(?<!\w)(?:wysylk\w*|dostaw\w*|transport\w*|deliver\w*|shipping|zaplac\w*|platn\w*|pay\w*|rabat\w*"
    r"|discount\w*|kiedy|when|termin\w*|montaz\w*|install\w*|czy)(?!\w)"
)


def _only_price_questions(text: str) -> bool:
    """A quote request asked as a question ("Ile kosztuje Vega 1800x600?") is still just a quote."""
    questions = [q for q in re.split(r"(?<=[.!?\n])", text) if q.strip().endswith("?")]
    return all(PRICE_QUESTION_RE.search(q) and not OTHER_TOPIC_RE.search(q) for q in questions)


ORDER_CATEGORIES = {"order", "order_request"}


def classify(message: str, shop: Shop, rules: dict) -> Triage:
    message, quoted = strip_quoted(message[:MAX_BODY])
    # Words inside links do not count: "http://faktury-pilne.example" is not an invoice request.
    text = re.sub(r"\s+", " ", fold(URL_RE.sub(" ", message)))
    settings = rules.get("settings", {})
    categories = rules.get("categories", {})

    scores: dict[str, float] = {}
    hits: dict[str, list[str]] = {}
    words = set(re.findall(r"\w+", text))
    for name, spec in categories.items():
        found, seen = [], set()
        for phrase, weight in spec.get("phrases", []):
            key = fold(phrase)
            if key in seen:
                continue
            if _find(phrase, text):
                found.append((phrase, weight))
            elif any(k[:5] == key[:5] for k in seen):
                continue  # "faktury" is not a typo of "faktura" when "faktura" was already found
            elif spec.get("typos", True) and _find_typo(phrase, words):
                found.append((f"~{phrase}", weight))
            else:
                continue
            seen.add(key)
        scores[name] = float(sum(w for _, w in found))
        hits[name] = [p for p, _ in found]

    vocabulary = [w for w in settings.get("vocabulary", []) if _find(w, text)]
    links = URL_RE.findall(message)
    extra: dict[str, list[str]] = {name: [] for name in categories}

    if "spam" in scores:
        if len(links) >= 3:
            scores["spam"] += 2
            extra["spam"].append(f"{len(links)} links")
        if scores["spam"] > 0 and not vocabulary:
            scores["spam"] += 1
            extra["spam"].append("nothing about the shop's products")
        if vocabulary and scores["spam"] > 0 and not links:
            # A real customer can write "urgent" or "guaranteed"; shop words pull it back.
            scores["spam"] = max(0.0, scores["spam"] - min(len(vocabulary), 2))
    if "question" in scores and "?" in message and vocabulary:
        scores["question"] += 2
        extra["question"].append("a question that mentions " + ", ".join(vocabulary[:3]))

    ranked = sorted(scores.items(), key=lambda item: -item[1])
    best, best_score = ranked[0]
    # An order from the shop and one by email get the same reply, so they do not compete.
    same = ORDER_CATEGORIES if best in ORDER_CATEGORIES else {best}
    second_score = max((score for name, score in ranked if name not in same), default=0.0)
    reasons = [f'"{p[:-1]}…"' if p.endswith("*") else f'"{p}"' for p in hits.get(best, [])] + extra.get(
        best, []
    )
    if quoted:
        reasons.append("quoted earlier messages ignored")

    if not text.strip():
        label = settings.get("empty_label", "Empty message")
        return Triage(
            "empty", label, settings.get("empty_action", "Nothing to do."), "high", False, scores=scores
        )
    if best_score < settings.get("min_score", 2.0):
        why = "no clear signal" if best_score <= 0 else f"only a weak signal for {best}"
        return Triage(
            "unclear",
            settings.get("unclear_label", "Unclear"),
            settings.get("unclear_action", "Read it yourself. No automatic reply."),
            "low",
            False,
            reasons=[why] + (["mentions " + ", ".join(vocabulary[:3])] if vocabulary else []),
            scores=scores,
        )

    spec = categories[best]
    confident = best_score - second_score >= settings.get("min_margin", 1.0)
    commands = list(spec.get("commands", []))
    if best == "order":
        commands = [_payment_command(text, rules)]
        if scores.get("change", 0) >= 2:
            confident = False
            reasons.append("also looks like a change request")
    if commands and best != "order" and "?" in text and not (best == "quote" and _only_price_questions(text)):
        # "I confirm. Can I still pay for faster shipping?" needs an answer, not the standard reply.
        confident = False
        reasons.append("also asks a question")
    # "I do not confirm the order" must not get the confirmation.
    negated = best in ("confirmation", "payment") and _negated(hits[best], fold(URL_RE.sub(" ", message)))
    if negated:
        confident = False
        reasons.append('a "not" before it')
    commands = [c for c in commands if c in shop.snippets]
    reply_allowed = not spec.get("no_reply", False)
    if not confident:
        commands = []
        reasons.append("close to another category, check it")
    return Triage(
        best,
        spec.get("label", best),
        spec.get("action", ""),
        "high" if confident else "low",
        reply_allowed,
        commands if reply_allowed else [],
        reasons,
        scores,
        negated,
    )


def _payment_command(text: str, rules: dict) -> str:
    for command, words in rules.get("payment_words", {}).items():
        if any(_find(w, text) for w in words):
            return command
    return rules.get("settings", {}).get("payment_unknown", "order")
