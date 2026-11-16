"""Load snippet files and shop settings from a data folder."""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_DATA = Path(__file__).resolve().parent.parent / "data" / "demo"
PRICE_RE = re.compile(r"^@price\s+(?P<colours>[^=]+?)\s*=\s*(?P<price>\d+(?:[.,]\d+)?)\s*$")


@dataclass
class PriceGroup:
    colours: list[str]
    price: str


@dataclass
class Snippet:
    name: str
    kind: str
    summary: str
    body: str
    meta: dict[str, str] = field(default_factory=dict)
    prices: list[PriceGroup] = field(default_factory=list)

    @property
    def colours(self) -> list[str]:
        return [c for group in self.prices for c in group.colours]

    def price_for(self, colour: str) -> str | None:
        for group in self.prices:
            if colour in group.colours:
                return group.price
        return None


@dataclass
class Shop:
    settings: dict
    snippets: dict[str, Snippet]

    @property
    def colour_aliases(self) -> dict[str, str]:
        """Alias typed by the operator -> canonical colour name, longest first."""
        aliases: dict[str, str] = {}
        for canonical, words in self.settings.get("colours", {}).items():
            aliases[canonical.lower()] = canonical
            for word in words:
                aliases[word.lower()] = canonical
        return dict(sorted(aliases.items(), key=lambda item: -len(item[0])))


def parse_snippet(name: str, text: str) -> Snippet:
    head, sep, body = text.partition("\n---\n")
    if not sep:
        head, body = "", text
    meta: dict[str, str] = {}
    for line in head.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip()
    prices: list[PriceGroup] = []
    kept: list[str] = []
    for line in body.strip("\n").splitlines():
        match = PRICE_RE.match(line.strip())
        if match:
            colours = [c.strip() for c in match["colours"].split(",") if c.strip()]
            prices.append(PriceGroup(colours, match["price"]))
        else:
            kept.append(line)
    return Snippet(
        name=name,
        kind=meta.pop("kind", "text"),
        summary=meta.pop("summary", ""),
        body="\n".join(kept).strip("\n"),
        meta=meta,
        prices=prices,
    )


def data_dir() -> Path:
    return Path(os.environ.get("ORDERDESK_DATA", DEFAULT_DATA))


def load_shop(path: Path | None = None) -> Shop:
    root = Path(path) if path else data_dir()
    settings = tomllib.loads((root / "shop.toml").read_text(encoding="utf-8"))
    snippets = {}
    for file in sorted((root / "snippets").glob("*.txt")):
        snippets[file.stem] = parse_snippet(file.stem, file.read_text(encoding="utf-8"))
    return Shop(settings, snippets)
