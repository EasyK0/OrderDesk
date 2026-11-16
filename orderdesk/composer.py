"""Turn a command line such as ``transfer duo black matt 3-5 weeks`` into an email.

Everything here is deterministic: snippets are pasted word for word and the
operator's facts (colour, lead time, amount) only select or fill in parts of
them. Anything the composer cannot decide becomes a warning instead of a guess.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .snippets import Shop, Snippet

TIME_RE = re.compile(r"\b(?P<span>\d+(?:\s*-\s*\d+)?)\s*(?P<unit>days?|dni|d|weeks?|wks?|tyg\w*|tyd\w*|w)\b")
AMOUNT_RE = re.compile(r"\b(?P<value>\d+(?:[.,]\d+)?)\s*(?:pln|zł|zl)\b")
UNIT_DAYS = {"day", "days", "dni", "d"}


@dataclass
class Request:
    commands: list[str]
    colour: str | None = None
    lead_time: str | None = None
    amount: float | None = None
    unknown: list[str] = field(default_factory=list)


@dataclass
class Email:
    paragraphs: list[str]
    warnings: list[str]
    notes: list[str]
    request: Request


def _normalise_time(span: str, unit: str) -> str:
    span = re.sub(r"\s*-\s*", "-", span)
    word = "day" if unit in UNIT_DAYS else "week"
    return f"{span} {word}" if span == "1" else f"{span} {word}s"


def parse_request(line: str, shop: Shop) -> Request:
    text = " " + line.lower().strip() + " "
    lead_time = amount = colour = None

    match = TIME_RE.search(text)
    if match:
        lead_time = _normalise_time(match["span"], match["unit"])
        text = text[: match.start()] + " " + text[match.end() :]

    match = AMOUNT_RE.search(text)
    if match:
        amount = float(match["value"].replace(",", "."))
        text = text[: match.start()] + " " + text[match.end() :]

    for alias, canonical in shop.colour_aliases.items():
        pattern = re.compile(rf"(?<![\w-]){re.escape(alias)}(?![\w-])")
        if pattern.search(text):
            colour = canonical
            text = pattern.sub(" ", text, count=1)
            break

    commands, unknown = [], []
    for token in text.replace(",", " ").split():
        (commands if token in shop.snippets else unknown).append(token)
    return Request(commands, colour, lead_time, amount, unknown)


def _paragraphs(body: str) -> list[str]:
    return [p.strip("\n") for p in re.split(r"\n\s*\n", body) if p.strip()]


def _valve_paragraphs(snippet: Snippet, colour: str | None, warnings: list[str]) -> list[str]:
    name = snippet.meta.get("name", snippet.name)
    known = colour if colour and colour in snippet.colours else None
    if colour and not known:
        warnings.append(
            f"`{snippet.name}` is not available in {colour}; "
            f"all colours were left in: {', '.join(snippet.colours)}."
        )

    budget = snippet.meta.get("budget") == "true"
    if known:
        groups = [(known, snippet.price_for(known))]
    else:
        groups = [(" or ".join(g.colours), g.price) for g in snippet.prices]

    body = []
    for line in snippet.body.splitlines():
        if line.startswith("@ifnocolour"):
            if not known:
                body.append(line.removeprefix("@ifnocolour").lstrip())
        else:
            body.append(line)
    body_paragraphs = _paragraphs("\n".join(body))

    if budget:
        colours = known.upper() if known else " / ".join(snippet.colours).upper()
        price = groups[0][1] if len({p for _, p in groups}) == 1 else None
        out = [f"**{name} {colours}**", *body_paragraphs]
        if price:
            out.append(f"PRICE: [[{price} PLN]] per set")
        else:
            out += [f"PRICE {label.upper()}: [[{p} PLN]] per set" for label, p in groups]
        return out

    choice = "" if known else " (your choice)"
    lines = [f"**{name} {label}**{choice} - [[{price} PLN]] per set" for label, price in groups]
    return ["\n".join(lines), *body_paragraphs]


def compose(line: str, shop: Shop, custom: str = "") -> Email:
    request = parse_request(line, shop)
    warnings: list[str] = []
    notes: list[str] = []
    limit = shop.settings.get("rules", {}).get("budget_limit")

    for token in request.unknown:
        warnings.append(f"Unknown command `{token}`, skipped.")
    if not request.commands:
        warnings.append("No known commands, nothing to compose.")
        return Email([], warnings, notes, request)

    snippets = [shop.snippets[c] for c in request.commands]
    openings = [s for s in snippets if s.kind == "opening"]
    standalone = [s for s in snippets if s.meta.get("standalone") == "true"]
    if len(openings) > 1:
        names = ", ".join(f"`{s.name}`" for s in openings)
        warnings.append(f"More than one opening ({names}); pick one payment method.")
    if standalone and len(snippets) > len(standalone):
        warnings.append(f"`{standalone[0].name}` is a complete message; other commands were added to it.")

    paragraphs: list[str] = []
    footer: Snippet | None = None
    used_intro = False
    for snippet in snippets:
        if snippet.kind == "opening":
            body = snippet.body
            lead = request.lead_time or snippet.meta.get("default_lead_time", "")
            if not request.lead_time:
                warnings.append(f"No lead time given; used the snippet default ({lead}).")
            body = body.replace("{lead_time}", lead)
            footer = shop.snippets.get(snippet.meta.get("footer", ""))
            paragraphs += _paragraphs(body)
        elif snippet.kind == "intro":
            used_intro = True
            paragraphs += _paragraphs(snippet.body)
        elif snippet.kind == "valves":
            over_limit = bool(limit and request.amount and request.amount > limit)
            if snippet.meta.get("budget") == "true" and over_limit:
                warnings.append(
                    f"`{snippet.name}` is a budget set, but the order is {request.amount:.2f} PLN "
                    f"(above {limit} PLN). Offer a full valve set instead."
                )
            if openings and not used_intro and snippet.meta.get("intro") in shop.snippets:
                paragraphs += _paragraphs(shop.snippets[snippet.meta["intro"]].body)
                used_intro = True
                notes.append(f"Added the `{snippet.meta['intro']}` introduction before the valve set.")
            paragraphs += _valve_paragraphs(snippet, request.colour, warnings)
        elif snippet.kind == "footer":
            footer = snippet
        else:
            paragraphs += _paragraphs(snippet.body)

    if request.lead_time and not openings:
        warnings.append("Lead time given, but there is no order opening to put it in.")
    if request.colour and not any(s.kind == "valves" for s in snippets):
        notes.append(f"Colour {request.colour} noted, but no valve set uses it.")

    if custom.strip():
        position = 1 if paragraphs and paragraphs[0].rstrip().endswith(",") else 0
        paragraphs.insert(position, custom.strip())
    if footer:
        paragraphs += _paragraphs(footer.body)
    paragraphs.append(shop.settings.get("shop", {}).get("sign_off", "Kind regards"))
    return Email(paragraphs, warnings, notes, request)
