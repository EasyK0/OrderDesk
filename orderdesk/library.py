"""The operator's own texts: snippets and proposed replies, edited from the panel.

A shop folder stays plain files: one snippet per `snippets/<name>.txt`, and the
proposed replies in `replies.toml`. These helpers write them the same way a
person would, so a change made in the panel shows up in git as a normal edit.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .composer import parse_request
from .snippets import KINDS, PRICE_RE, Shop, Snippet, parse_snippet

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


class LibraryError(ValueError):
    """A snippet or reply that cannot be saved; the message says why."""


def snippet_text(kind: str, summary: str, body: str, meta: dict[str, str] | None = None) -> str:
    # one line: a line break in the summary would add or change header fields
    head = [f"kind: {kind}", f"summary: {' '.join(summary.split())}"]
    head += [f"{key}: {value}" for key, value in (meta or {}).items()]
    return "\n".join(head) + "\n---\n" + body.strip("\n") + "\n"


def check_snippet(shop: Shop, name: str, kind: str, body: str) -> None:
    if not NAME_RE.match(name):
        raise LibraryError(
            "A snippet name uses lower-case letters, digits and hyphens, e.g. `dostawa-pilna`."
        )
    if name in shop.colour_aliases:
        raise LibraryError(f"`{name}` is a colour word; pick another name.")
    probe = Shop(shop.settings, {name: Snippet(name, kind, "", body)})
    if parse_request(name, probe).commands != [name]:
        raise LibraryError(f"`{name}` reads as a lead time or an amount; pick another name.")
    if kind not in KINDS:
        raise LibraryError(f"Unknown kind `{kind}` (use one of: {', '.join(sorted(KINDS))}).")
    if not body.strip():
        raise LibraryError("The snippet text is empty.")
    if kind == "opening" and "{lead_time}" not in body:
        raise LibraryError("An order opening needs a {lead_time} placeholder for the lead time.")


def put_snippet(
    shop: Shop, name: str, kind: str, summary: str, body: str, root: Path | None = None
) -> Snippet:
    """Add or change a snippet in the loaded shop, and in its folder when `root` is given."""
    name = name.strip().lower()
    check_snippet(shop, name, kind, body)
    old = shop.snippets.get(name)
    if old and old.kind != kind:
        raise LibraryError(f"The kind of `{name}` cannot be changed; add a new snippet instead.")
    text = snippet_text(kind, summary, body, old.meta if old else None)
    new_prices = any(PRICE_RE.match(line.strip()) for line in body.splitlines())
    if old and old.prices and not new_prices:  # keep a valve set's price lines
        prices = "\n".join(f"@price {', '.join(g.colours)} = {g.price}" for g in old.prices)
        text = snippet_text(kind, summary, prices + "\n" + body, old.meta)
    snippet = parse_snippet(name, text)
    if kind == "valves" and not snippet.prices:
        raise LibraryError("A valve set needs a price line, e.g. `@price White, Chrome = 470`.")
    unknown = [c for c in snippet.colours if c not in shop.settings.get("colours", {})]
    if unknown:
        raise LibraryError(f"Unknown colour in a price line: {', '.join(unknown)}.")
    shop.snippets[name] = snippet
    if root:
        (Path(root) / "snippets" / f"{name}.txt").write_text(text, encoding="utf-8")
    return snippet


def _uses(shop: Shop, name: str, rules: dict, catalog: dict) -> list[str]:
    """Where the shop's rules, catalogue and other snippets name this snippet."""
    uses = [
        spec.get("label", key)
        for key, spec in rules.get("categories", {}).items()
        if name in spec.get("commands", [])
    ]
    if name in rules.get("payment_words", {}) or name == rules.get("settings", {}).get("payment_unknown"):
        uses.append("payment methods")
    uses += [valve for valve, spec in catalog.get("valves", {}).items() if spec.get("command") == name]
    if name == shop.settings.get("rules", {}).get("unpaid_reminder"):
        uses.append("payment reminder")
    uses += [
        f"snippet {s.name}"
        for s in shop.snippets.values()
        if name in (s.meta.get("intro"), s.meta.get("footer"))
    ]
    return uses


def remove_snippet(
    shop: Shop, name: str, root: Path | None = None, rules: dict | None = None, catalog: dict | None = None
) -> None:
    used = [s for s, line in shop.settings.get("proposals", {}).items() if name in str(line).split()]
    if used:
        raise LibraryError(
            f"`{name}` is used in the proposed reply for: {', '.join(used)}. Change that first."
        )
    uses = _uses(shop, name, rules or {}, catalog or {})
    if uses:
        raise LibraryError(f"`{name}` is used by: {', '.join(uses)}. It can be edited, but not deleted.")
    if name not in shop.snippets:
        raise LibraryError(f"There is no snippet `{name}`.")
    del shop.snippets[name]
    if root:
        (Path(root) / "snippets" / f"{name}.txt").unlink(missing_ok=True)


def put_replies(
    shop: Shop, proposals: dict[str, str], replies: dict[str, str], root: Path | None = None
) -> None:
    """Replace the proposed-reply settings; every snippet a situation names must exist."""
    for situation, line in proposals.items():
        missing = [c for c in str(line).split() if c not in shop.snippets]
        if missing:
            raise LibraryError(f"`{situation}` uses {', '.join(missing)}, which does not exist.")
    shop.settings["proposals"] = {k: " ".join(str(v).split()) for k, v in proposals.items() if str(v).strip()}
    shop.settings["replies"] = {k: str(v).strip() for k, v in replies.items() if str(v).strip()}
    if root:
        (Path(root) / "replies.toml").write_text(replies_toml(shop), encoding="utf-8")


def _toml_key(key: str) -> str:
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else _toml_string(key)


def _toml_string(value: str) -> str:
    # JSON escapes the control characters TOML forbids, except DEL (0x7f)
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


def replies_toml(shop: Shop) -> str:
    def table(name: str, values: dict[str, str]) -> str:
        rows = [f"{_toml_key(k)} = {_toml_string(v)}" for k, v in values.items()]
        return f"[{name}]\n" + "\n".join(rows) + "\n"

    return (
        "# Proposed replies for messages that need a person. Written by the panel;\n"
        "# editing by hand is fine too.\n\n"
        + table("proposals", shop.settings.get("proposals", {}))
        + "\n"
        + table("replies", shop.settings.get("replies", {}))
    )


# What each problem sentence is for, and the placeholders it can use. English, then Polish.
REPLY_KEYS: dict[str, tuple[str, str, str]] = {
    "connection": (
        "Model not made with that connection",
        "Model nie ma takiego podłączenia",
        "model connection available",
    ),
    "size": ("Size that is not made", "Rozmiar spoza oferty", "model size height width"),
    "electric_valves": (
        "Valves ordered with an electric radiator",
        "Zawory do grzejnika elektrycznego",
        "model",
    ),
    "valve_fit": (
        "Valve set does not fit the connection",
        "Zawór nie pasuje do podłączenia",
        "valve model connection fits suggest",
    ),
    "valve_fit_none": (
        "Valve set does not fit, and none does",
        "Zawór nie pasuje i nie ma pasującego",
        "valve model connection fits",
    ),
    "valve_colour": (
        "Valve set not made in that colour",
        "Zawór nie występuje w tym kolorze",
        "valve colour colours",
    ),
    "colour_mismatch": (
        "Valves and radiator in different colours",
        "Inny kolor zaworów i grzejnika",
        "valve vcolour model rcolour",
    ),
    "budget": ("Budget valve set on a large order", "Tani zestaw przy dużym zamówieniu", "valve"),
    "heater_strong": ("Heater too strong for the radiator", "Za mocna grzałka", "power model size watts fit"),
    "heater_weak": ("Heater too weak for the radiator", "Za słaba grzałka", "power model size watts fit"),
    "heater_made": ("Heater power not made", "Grzałka o takiej mocy nie istnieje", "power powers"),
    "heater_radiator": ("Heater on a radiator that cannot take one", "Grzałka do grzejnika wodnego", "model"),
    "phone": ("Phone number with the wrong number of digits", "Zły numer telefonu", "phone"),
    "postcode": ("Malformed postcode", "Zły kod pocztowy", "postcode"),
    "colour_conflict": ("Two colours for one radiator", "Dwa kolory jednego grzejnika", "model colours"),
    "payment_conflict": ("Two payment methods", "Dwie metody płatności", ""),
    "quantity": ("Unusual quantity", "Nietypowa ilość", "name qty"),
    "nip": ("Invoice: tax number (NIP) not valid", "Faktura: zły NIP", "nip"),
    "amount": ("Payment: too little was paid", "Wpłata: za mała kwota", "paid order_no total rest"),
    "overpaid": ("Payment: too much was paid", "Wpłata: nadpłata", "paid order_no total rest"),
}

SITUATIONS: dict[str, tuple[str, str]] = {
    "order": ("Order with a problem or a missing detail", "Zamówienie z problemem lub brakiem"),
    "quote": ("Quote that needs more details", "Wycena, do której brakuje danych"),
}


def describe(shop: Shop, rules: dict) -> dict:
    """Everything the snippet editor shows, in the shop's language."""
    pl = shop.settings.get("shop", {}).get("language") == "pl"
    categories = rules.get("categories", {})
    situations = [{"key": k, "label": v[1] if pl else v[0]} for k, v in SITUATIONS.items()]
    situations += [
        {"key": k, "label": spec.get("label", k)}
        for k, spec in categories.items()
        if not spec.get("no_reply") and k not in ("order", "order_request")
    ]
    replies = shop.settings.get("replies", {})
    keys = list(dict.fromkeys([*REPLY_KEYS, *replies]))
    return {
        "language": "pl" if pl else "en",
        "kinds": sorted(KINDS),
        "snippets": [
            {
                "name": s.name,
                "kind": s.kind,
                "summary": s.summary,
                "body": s.body,
                "prices": [f"{', '.join(g.colours)} = {g.price}" for g in s.prices],
            }
            for s in sorted(shop.snippets.values(), key=lambda s: s.name)
        ],
        "situations": situations,
        "proposals": shop.settings.get("proposals", {}),
        "replies": [
            {
                "key": k,
                "label": (REPLY_KEYS[k][1] if pl else REPLY_KEYS[k][0]) if k in REPLY_KEYS else k,
                "placeholders": ["{" + p + "}" for p in REPLY_KEYS.get(k, ("", "", ""))[2].split()],
                "text": replies.get(k, ""),
            }
            for k in keys
        ],
    }
