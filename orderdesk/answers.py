"""Catalogue facts for product questions.

A question still needs a person, but most of them ask the same few things:
is it in stock, which connections it comes with, which valves fit, is there an
electric version. The facts below come from the catalogue, word for word, so
the operator can paste them instead of looking them up. Nothing is guessed: a
model or colour that is not named gives no fact.
"""

from __future__ import annotations

import re

from .extract import Reader
from .triage import fold, strip_quoted

CONNECTION_NAMES = {
    "side": "side",
    "bottom50": "bottom 50 mm",
    "sx": "bottom SX",
    "electric": "electric",
}

INTENTS = {
    "stock": r"od rek\w*|na stan\w*|dostepn\w*|in stock|available|czas\w* oczekiwania|lead time"
    r"|czekac|how long|kiedy|spiesz\w*|w kolorze|available in|do you have|czy (?:jest|sa|macie|maja)",
    "valves": r"zawor\w*|valves?",
    "electric": r"elektry\w*|electric\w*|grzalk\w*|heating element|heater",
    "connection": r"podlaczen\w*|zasilan\w*|connection|rozstaw\w*",
}


def _names(codes: list[str]) -> str:
    names = [CONNECTION_NAMES.get(c, c) for c in codes]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]


def facts(message: str, reader: Reader) -> list[str]:
    body, _ = strip_quoted(message)
    text = fold(body)
    asked = {name for name, rx in INTENTS.items() if re.search(rf"(?<!\w)(?:{rx})(?!\w)", text)}
    card = reader.read(body)
    cat = reader.catalog
    rads, valves = cat.get("radiators", {}), cat.get("valves", {})
    times = cat.get("lead_times", {})
    out: list[str] = []

    seen = set()
    for rad in card.radiators:
        if rad.name in seen:
            continue
        seen.add(rad.name)
        spec = rads.get(rad.name, {})
        conns = spec.get("connections", [])
        if "stock" in asked:
            if rad.colour and rad.colour in spec.get("in_stock", []):
                out.append(f"{rad.name} in {rad.colour} is in stock: {times.get('in_stock')}.")
            elif rad.colour:
                out.append(
                    f"{rad.name} in {rad.colour} is made to order: about {times.get('made_to_order')}."
                )
            else:
                stock = spec.get("in_stock", [])
                out.append(
                    f"{rad.name} is in stock in {', '.join(stock)} ({times.get('in_stock')}); "
                    f"other colours about {times.get('made_to_order')}."
                    if stock
                    else f"{rad.name} is made to order in every colour: about {times.get('made_to_order')}."
                )
        if "connection" in asked or "valves" in asked:
            water = [c for c in conns if c != "electric"]
            if water:
                out.append(f"{rad.name} is made with a {_names(water)} connection.")
        if "electric" in asked:
            if conns == ["electric"]:
                out.append(f"{rad.name} is electric only.")
            elif "electric" in conns:
                out.append(f"{rad.name} is also made as a fully electric version.")
            else:
                out.append(f"{rad.name} is not listed as electric in the catalogue.")

    for valve in dict.fromkeys(v.name for v in card.valves):
        spec = valves.get(valve, {})
        out.append(
            f"{valve} (`{spec.get('command')}`) fits a {_names(spec.get('fits', []))} connection; "
            f"colours: {', '.join(spec.get('colours', []))}."
        )

    if "valves" in asked and not card.valves:
        conns = {r.connection for r in card.radiators if r.connection and r.connection != "electric"}
        if not card.radiators:
            described = reader.find_connection(text) or next(
                (c for c, rx in reader.hint_re.items() if rx.search(text)), None
            )
            conns = {described} if described and described != "electric" else set()
        if not conns and len(card.radiators) == 1:
            conns = {
                c for c in rads.get(card.radiators[0].name, {}).get("connections", []) if c != "electric"
            }
        for conn in sorted(conns):
            fit = [
                f"{name} (`{spec['command']}`)"
                for name, spec in valves.items()
                if conn in spec.get("fits", [])
            ]
            if fit:
                out.append(f"For a {CONNECTION_NAMES[conn]} connection: {' or '.join(fit)}.")
            else:
                out.append(f"No valve set in the catalogue fits a {CONNECTION_NAMES[conn]} connection.")
        if not conns:
            out.append(
                "The connection is not known: ask how the pipes come out (wall or floor, side, distance)."
            )
    return out
