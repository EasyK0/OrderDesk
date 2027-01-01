"""Read what a customer wants changed in an order.

The operator still makes the change in the sales system; this only says what
was asked for, so nothing is missed in a long message: cancel, refund, colour,
size, connection, quantity, address, add or remove an item, with the new value
when the message states it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .extract import ORDER_NO_RE, SIZE_RE, Reader
from .triage import fold, strip_quoted

KINDS = {
    "cancel": r"anul\w*|rezygn\w*|cancel\w*|wycofa\w*",
    "refund": r"zwrot\w* (?:pieni\w*|platnos\w*|kwot\w*|srodk\w*)|refund\w*|money back",
    "colour": r"kolor\w*|colou?r",
    "size": r"rozmiar\w*|wymiar\w*|size",
    "connection": r"podlaczen\w*|zasilani\w*|connection",
    "quantity": r"ilosc\w*|quantity|liczb\w* sztuk",
    "address": r"adres\w*|address",
    "add": r"doda\w*|dopis\w*|dorzuc\w*|add",
    "remove": r"usun\w*|wykresl\w*|remove|without",
}
# "should be X", "to X", "na X", "miał być X": the value after these is the new one.
TARGET_RE = r"(?:\bna\b|\bto\b|mial[aoy]? byc|ma byc|should be|instead)\s+"
ORDER_NO_LOOSE = re.compile(r"(?:zamowieni\w*|order|nr|numer)\D{0,12}(\d{5,6})")


@dataclass
class Change:
    order_no: str = ""
    wants: list[str] = field(default_factory=list)
    targets: dict[str, str] = field(default_factory=dict)

    def summary(self) -> list[str]:
        out = []
        for kind in self.wants:
            value = self.targets.get(kind)
            out.append(f"{kind}: {value}" if value else kind)
        return out


def read_change(message: str, reader: Reader) -> Change:
    body, _ = strip_quoted(message)
    text = fold(body)
    change = Change()
    match = ORDER_NO_RE.search(body) or ORDER_NO_LOOSE.search(text)
    if not match:  # a single five-digit number that is not an amount: "cancel my odrer 14157"
        numbers = set(re.findall(r"(?<![\d.,-])(\d{5})(?!\d|[.,-]\d|\s*(?:zl|pln|eur))", text))
        change.order_no = numbers.pop() if len(numbers) == 1 else ""
    else:
        change.order_no = match.group(1)
    change.wants = [k for k, rx in KINDS.items() if re.search(rf"(?<!\w)(?:{rx})(?!\w)", text)]
    if "cancel" in change.wants:  # cancelling makes the rest moot, except the refund
        change.wants = [k for k in change.wants if k in ("cancel", "refund")]

    after = [m.end() for m in re.finditer(TARGET_RE, text)]
    if "colour" in change.wants:
        found = sorted(
            (m.start(), -len(m.group()), c) for c, rx in reader.colour_re.items() for m in rx.finditer(text)
        )
        hits, seen = [], set()
        for pos, _, colour in found:  # at one position keep the longest name ("biały mat", not "biały")
            if pos not in seen:
                seen.add(pos)
                hits.append((pos, colour))
        target = [c for pos, c in hits if pos in after]
        if target or len({c for _, c in hits}) == 1:
            change.targets["colour"] = (target or [hits[0][1]])[0]
        elif hits:
            change.targets["colour"] = hits[-1][1]  # "from white to chrome": the last one
    if "size" in change.wants:
        sizes = [f"{m.group(1)}x{m.group(2)}" for m in SIZE_RE.finditer(text) if m.start() in after]
        sizes = sizes or [f"{m.group(1)}x{m.group(2)}" for m in SIZE_RE.finditer(text)][:1]
        if sizes:
            change.targets["size"] = sizes[0]
    if "connection" in change.wants:
        conn = reader.find_connection(text) or next(
            (c for c, rx in reader.hint_re.items() if rx.search(text)), None
        )
        if conn:
            change.targets["connection"] = conn
    if "quantity" in change.wants:
        numbers = [m.group(1) for m in re.finditer(r"(?<!\d)(\d{1,2})(?!\d)", text) if m.start() in after]
        if numbers:
            change.targets["quantity"] = numbers[-1]
    for kind in ("add", "remove"):
        if kind in change.wants:
            card = reader.read(body)
            names = [i.name for i in card.items]
            if names:
                change.targets[kind] = ", ".join(names)
            elif re.search(r"(?<!\w)(?:zawor\w*|valves?)(?!\w)", text):
                change.targets[kind] = "valves"
    return change
