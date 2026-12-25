"""Turn a table with a header row into one labelled line per product.

"Model | Size | Qty" over "Vega | 1800x600 | 2" becomes "model: Vega, size: 1800x600, qty: 2",
which the rest of the desk reads like any other list. A column it does not know keeps its own
name, so what is in it still has to be understood before anything is drafted.
"""

from __future__ import annotations

import re

from .extract import LABEL_WORD, NUMBER_WORDS, UNITS
from .triage import fold

HXW = r"(?:(?:h|height|wys\w*)\.? ?[x/] ?(?:w|width|szer\w*)|wxs)"
CONNECTION = r"connections?|conn|fittings?|podl(?:aczeni\w*)?|przylacz\w*"
COLUMNS = {
    "model": r"model\w*|asortyment|produkt\w*|products?|product name|items?|articles?|towar\w*|artykul\w*"
    r"|name|description|nazwa(?: (?:produktu|towaru))?|opis|grzejnik\w*|radiators?",
    "height": r"height|h|wysokosc|wys",
    "width": r"width|w|szerokosc|szer",
    "size": rf"(?:sizes?|dimensions?|rozmiar\w*|wymiar\w*)(?:\W+{HXW})?|{HXW}",
    "colour": r"colou?rs?|kolor\w*|barwa|finish|wykonczenie",
    "connection": rf"(?:pipe |rodzaj |typ )?(?:{CONNECTION})(?: type)?",
    "power": r"power|moc",
    "qty": r"qty|quantity|ilosc|liczba|ile|how many|(?:number|no\.) of|amount|count|units|pcs|pieces|szt\w*",
    "price": r"(?:unit )?price.*|cena.*|value|wartosc.*",
    "room": r"room|pomieszczenie",
}
UNIT = r"(?:\W+(?:w |in )?(mm|cm|kw|w|units|pcs|pieces|szt\w*))?"
PRICE = re.compile(r"\d[\d .,]*(?:zl|pln)?")
FIRST = ("model", "height", "width")  # details follow their product, the width its height
SEPARATORS = (r" *\| *", r" *\t *", r" {2,}", r" *; *", r" *, *")
QTY = re.compile(rf"(?:x ?)?\(?(\d+|{'|'.join(NUMBER_WORDS)})\)?(?: ?(?:{UNITS}|sets?|zestaw\w*))?\.?")
RULE = re.compile(r"(?=[^=-]*[=-])[\s|+:=-]+")
TOTAL = re.compile(r"\W*(?:total|sum|razem|suma|lacznie)(?: \w+)?\W*")
LABEL = rf"{LABEL_WORD}(?: {LABEL_WORD}){{0,3}}"


def _cells(line: str, separator: str, framed: bool) -> list[str]:
    line = line.strip(" ")
    return re.split(separator, re.sub(r"^\| *| *\|$", "", line) if framed else line)


def _column(cell: str) -> tuple[str, str]:
    """What a header cell stands for, and the unit in it: "Wys. [cm]" is ("height", "cm")."""
    for column, names in COLUMNS.items():
        match = re.fullmatch(rf"\W*(?:{names}){UNIT}\W*", fold(cell))
        if match:
            return column, match.group(1) if match.group(1) in ("mm", "cm", "kw", "w") else ""
    return "", ""


def _number(cell: str) -> int | None:
    """The quantity in a cell that says nothing else: "2", "2 pcs", "two"."""
    match = QTY.fullmatch(fold(cell))
    return int(NUMBER_WORDS.get(match.group(1), match.group(1))) if match else None


def _rows(lines: list[str], start: int, separator: str, framed: bool, width: int) -> tuple[list, int]:
    """The rows below a header, and the line after the last one."""
    rows, end, gap = [], start, False
    for i, line in enumerate(lines[start:], start):
        if not line.strip() or RULE.fullmatch(line):
            gap = gap or not line.strip()
            continue
        if line.lstrip().startswith(">"):
            break
        cells = _cells(line, separator, framed)
        # An empty cell at the end of a row is often not there at all.
        short = len(cells) < width and gap
        if not 1 < len(cells) <= width or short or re.fullmatch(rf"{LABEL}:?", cells[0], re.I):
            break  # the last one is "Payment | bank transfer", right below the products
        rows.append(cells + [""] * (width - len(cells)))
        end, gap = i + 1, False
    return rows, end


def _row_numbers(head: str, first: bool, counted: bool, cells: list[str]) -> bool:
    """Is it the "No." column? One that could be a quantity as well is not, unless there is another."""
    named = re.fullmatch(r"l\.?p|poz\w*|(no|nr|pos|item)?", fold(head).strip(" .#:"))
    sure = named and (named.group(1) is None and named.group() or counted and (first or named.group()))
    return bool(sure) and [cell.strip(" .)") for cell in cells] == [str(n + 1) for n in range(len(cells))]


def _table(lines: list[str], i: int) -> tuple[list[str], int] | None:
    """The lines that say what the table at line i says, and the line after it."""
    if lines[i].lstrip().startswith(">"):  # quoted: not ordered again
        return None
    framed = bool(re.fullmatch(r" *\|.*\| *", lines[i]))  # "| Model | Qty |"
    for separator in SEPARATORS:
        head = _cells(lines[i], separator, framed)
        known = [_column(cell) for cell in head]
        names = [name for name, _unit in known if name]
        once = [name for name in names if name not in ("model", "price")]
        if "model" not in names or not once or len(once) != len(set(once)):
            continue  # no table, or one with two quantities: a person decides
        rows, end = _rows(lines, i + 1, separator, framed, len(head))
        if "qty" not in names and not any(all(row) for row in rows):
            continue  # "Model, size, colour" over a sentence
        total = rows.pop() if rows and any(TOTAL.fullmatch(fold(cell)) for cell in rows[-1]) else []
        columns = [
            (name or cell.strip(" :").lower(), unit, [row[n] for row in rows])
            for n, (cell, (name, unit)) in enumerate(zip(head, known, strict=True))
            if not _row_numbers(cell, n == 0, "qty" in names, [row[n] for row in rows])
        ]
        if not rows:
            continue
        # a column with another product ("Valves") comes last, or it would take the quantity of the row
        order = (*FIRST, *(name for name in COLUMNS if name not in FIRST))
        columns.sort(key=lambda column: order.index(column[0]) if column[0] in order else len(order))
        out, pieces = [], 0
        for n in range(len(rows)):
            said = []
            for label, unit, values in columns:
                value = values[n].strip()
                empty = not re.search(r"[\w?]", value)
                if label == "qty":
                    pieces += _number(value) or 0
                    empty = _number(value) is None
                if empty and label in ("model", "qty"):
                    value += " (unclear)"  # a quantity left empty is not one piece
                elif empty or label == "price" and PRICE.fullmatch(fold(value)):
                    continue  # a price for one piece would be read as the order total
                elif unit and not re.search(r"[^\W\d_]", value.replace("x", "")):
                    value += f" {unit}"
                said.append(value if label in ("", "room") else f"{label}: {value}")
            out.append(", ".join(said))
        if total:  # a number of pieces that is not the sum of the rows stays, for a person to see
            out.append(" ".join(cell for cell in total if cell and _number(cell) != pieces))
        return out, end
    return None


def label_tables(text: str) -> str:
    lines, out, i = text.split("\n"), [], 0
    while i < len(lines):
        rows, i = _table(lines, i) or ([lines[i]], i + 1)
        out += rows
    # a table of two columns, the names in the first one
    return re.sub(rf"(?im)^({LABEL}):?\t+(?=[^\t\n]+$)", r"\1: ", "\n".join(out))
