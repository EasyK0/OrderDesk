"""Sort an incoming message into a category with plain rules, before anything replies.

The point is safety as much as speed: spam, unrelated messages and anything
unclear must never get an automatic reply, and a change request must stop the
standard order email. Every decision comes with the phrases that caused it.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .snippets import Shop, data_dir

URL_RE = re.compile(r"https?://\S+|www\.\S+", re.I)
MAX_BODY = 20000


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


def load_rules(path: Path | None = None) -> dict:
    root = Path(path) if path else data_dir()
    return tomllib.loads((root / "triage.toml").read_text(encoding="utf-8"))


def _find(phrase: str, text: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(phrase.lower())}(?!\w)", text) is not None


def classify(message: str, shop: Shop, rules: dict) -> Triage:
    text = re.sub(r"\s+", " ", message[:MAX_BODY].lower())
    settings = rules.get("settings", {})
    categories = rules.get("categories", {})

    scores: dict[str, float] = {}
    hits: dict[str, list[str]] = {}
    for name, spec in categories.items():
        found = [(p, w) for p, w in spec.get("phrases", []) if _find(p, text)]
        scores[name] = float(sum(w for _, w in found))
        hits[name] = [p for p, _ in found]

    vocabulary = [w for w in settings.get("vocabulary", []) if _find(w, text)]
    links = URL_RE.findall(message[:MAX_BODY])
    extra: dict[str, list[str]] = {name: [] for name in categories}

    if "spam" in scores:
        if len(links) >= 3:
            scores["spam"] += 2
            extra["spam"].append(f"{len(links)} links")
        if scores["spam"] > 0 and not vocabulary:
            scores["spam"] += 1
            extra["spam"].append("nothing about the shop's products")
        if vocabulary and scores["spam"] > 0:
            # A real customer can write "urgent" or "guaranteed"; shop words pull it back.
            scores["spam"] = max(0.0, scores["spam"] - min(len(vocabulary), 2))
    if "question" in scores and "?" in message and vocabulary:
        scores["question"] += 2
        extra["question"].append("a question that mentions " + ", ".join(vocabulary[:3]))

    ranked = sorted(scores.items(), key=lambda item: -item[1])
    (best, best_score), (_, second_score) = ranked[0], (ranked[1] if len(ranked) > 1 else ("", 0.0))
    reasons = [f'"{p}"' for p in hits.get(best, [])] + extra.get(best, [])

    if not text.strip():
        return Triage("empty", "Empty message", "Nothing to do.", "high", False, scores=scores)
    if best_score < settings.get("min_score", 2.0):
        why = "no clear signal" if best_score <= 0 else f"only a weak signal for {best}"
        return Triage(
            "unclear",
            "Unclear",
            "Read it yourself. No automatic reply.",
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
    )


def _payment_command(text: str, rules: dict) -> str:
    for command, words in rules.get("payment_words", {}).items():
        if any(_find(w, text) for w in words):
            return command
    return "order"
