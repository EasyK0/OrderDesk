"""Turn a command line such as ``transfer duo black matt 3-5 weeks`` into an email.

Everything here is deterministic: snippets are pasted word for word and the
operator's facts (colour, lead time, amount) only select or fill in parts of
them. Anything the composer cannot decide becomes a warning instead of a guess.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .snippets import Shop, Snippet

UNITS = r"days?|dni|dzie[nń]|d|weeks?|wks?|tyg\w*|tyd\w*|w"
TIME_RE = re.compile(rf"(?<![\w.,-])(?P<span>\d+(?:-\d+)?)\s*(?P<unit>{UNITS})\b")
BARE_RANGE_RE = re.compile(r"(?<![\w.,-])(?P<span>\d+-\d+)(?![\w-])")
AMOUNT_RE = re.compile(
    r"(?<![\w.,-])(?P<value>\d{1,3}(?: \d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)\s*(?:pln|zł|zl)\b"
)
UNIT_DAYS = {"day", "days", "dni", "d", "dzien", "dzień"}
MAX_LINE = 2000


@dataclass
class Request:
    commands: list[str]
    colour: str | None = None
    lead_time: str | None = None
    amount: float | None = None
    unknown: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class Email:
    paragraphs: list[str]
    warnings: list[str]
    notes: list[str]
    request: Request


def _polish_plural(n: int, one: str, few: str, many: str) -> str:
    if n == 1:
        return one
    return few if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else many


def _normalise_time(span: str, unit: str, language: str = "en") -> str:
    days = unit in UNIT_DAYS
    if language == "pl":
        last = int(span.split("-")[-1])
        if days:
            return f"{span} {'dzień' if span == '1' else 'dni'}"
        return f"{span} {_polish_plural(last, 'tydzień', 'tygodnie', 'tygodni')}"
    word = "day" if days else "week"
    return f"{span} {word}" if span == "1" else f"{span} {word}s"


def _cut(text: str, match: re.Match) -> str:
    return text[: match.start()] + " " + text[match.end() :]


def parse_request(line: str, shop: Shop) -> Request:
    """Split one operator line into commands and facts (lead time, amount, colour)."""
    req = Request(commands=[])
    language = shop.settings.get("shop", {}).get("language", "en")
    text = " " + line[:MAX_LINE].lower().strip() + " "
    text = re.sub(r"[‒-―−]", "-", text)  # en/em dashes typed or pasted
    text = re.sub(r"(?<=\d)\s*-\s*(?=\d)", "-", text)

    # Amounts first, so "1 200 pln" is not read as a lead time or a stray number.
    amounts = list(AMOUNT_RE.finditer(text))
    if amounts:
        req.amount = float(amounts[0]["value"].replace(" ", "").replace(",", "."))
        if len(amounts) > 1:
            req.problems.append("More than one amount given; used the first one.")
        for match in reversed(amounts):
            text = _cut(text, match)

    times = list(TIME_RE.finditer(text))
    if times:
        req.lead_time = _normalise_time(times[0]["span"], times[0]["unit"], language)
        if len(times) > 1:
            req.problems.append(f"More than one lead time given; used {req.lead_time}.")
        for match in reversed(times):
            text = _cut(text, match)
    else:
        match = BARE_RANGE_RE.search(text)
        if match:
            unit = shop.settings.get("rules", {}).get("default_time_unit", "weeks")
            req.lead_time = _normalise_time(match["span"], unit, language)
            req.notes.append(f"Lead time `{match['span']}` had no unit; read as {req.lead_time}.")
            text = _cut(text, match)

    if req.lead_time:
        low, _, high = req.lead_time.split()[0].partition("-")
        if int(low) == 0 or (high and int(high) <= int(low)):
            req.problems.append(f"Lead time {req.lead_time} looks wrong, please check it.")

    colours: list[str] = []
    for alias, canonical in shop.colour_aliases.items():
        pattern = re.compile(rf"(?<![\w-]){re.escape(alias)}(?![\w-])")
        if pattern.search(text):
            text = pattern.sub(" ", text)
            if canonical not in colours:
                colours.append(canonical)
    if colours:
        req.colour = colours[0]
        if len(colours) > 1:
            req.problems.append(f"More than one colour given ({', '.join(colours)}); used {colours[0]}.")

    for raw in re.split(r"[\s,;]+", text):
        token = raw.strip(".!?:")
        if not token:
            continue
        if token in shop.snippets:
            if token in req.commands:
                req.problems.append(f"Command `{token}` was given twice; used once.")
            else:
                req.commands.append(token)
        else:
            req.unknown.append(token)
    return req


def _paragraphs(body: str) -> list[str]:
    return [p.strip("\n") for p in re.split(r"\n\s*\n", body) if p.strip()]


PRICE_WORDS = {
    "en": {"price": "PRICE", "per_set": "per set", "or": "or", "choice": "your choice"},
    "pl": {"price": "CENA", "per_set": "za komplet", "or": "lub", "choice": "do wyboru"},
}


def _valve_paragraphs(
    snippet: Snippet, colour: str | None, warnings: list[str], shop: Shop | None = None
) -> list[str]:
    settings = shop.settings if shop else {}
    words = PRICE_WORDS.get(settings.get("shop", {}).get("language", "en"), PRICE_WORDS["en"])
    words = {**words, **settings.get("texts", {}).get("prices", {})}
    cur = settings.get("shop", {}).get("currency", "PLN")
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
        groups = [(f" {words['or']} ".join(g.colours), g.price) for g in snippet.prices]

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
            out.append(f"{words['price']}: [[{price} {cur}]] {words['per_set']}")
        else:
            out += [
                f"{words['price']} {label.upper()}: [[{p} {cur}]] {words['per_set']}" for label, p in groups
            ]
        return out

    choice = "" if known else f" ({words['choice']})"
    lines = [f"**{name} {label}**{choice} - [[{price} {cur}]] {words['per_set']}" for label, price in groups]
    return ["\n".join(lines), *body_paragraphs]


def compose(line: str, shop: Shop, custom: str = "", closing: str = "") -> Email:
    """`custom` goes after the greeting, `closing` (e.g. what to ask the customer) before the footer."""
    request = parse_request(line, shop)
    warnings: list[str] = list(request.problems)
    notes: list[str] = list(request.notes)
    limit = shop.settings.get("rules", {}).get("budget_limit")

    for token in request.unknown:
        if re.fullmatch(r"\d+(?:[.,]\d+)?", token):
            warnings.append(f"Number `{token}` has no unit (use `pln`, `days` or `weeks`), skipped.")
        else:
            warnings.append(f"Unknown command `{token}`, skipped.")
    if not request.commands:
        warnings.append("No known commands, nothing to compose.")
        return Email([], warnings, notes, request)

    snippets = [shop.snippets[c] for c in request.commands]
    openings = [s for s in snippets if s.kind == "opening"]
    if openings and snippets[0].kind != "opening":
        snippets.sort(key=lambda s: s.kind != "opening")  # stable: openings first
        notes.append("Moved the order opening to the start of the email.")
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
            paragraphs += _valve_paragraphs(snippet, request.colour, warnings, shop)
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
    if closing.strip():
        paragraphs.append(closing.strip())
    if footer:
        paragraphs += _paragraphs(footer.body)
    paragraphs.append(shop.settings.get("shop", {}).get("sign_off", "Kind regards"))
    return Email(paragraphs, warnings, notes, request)
