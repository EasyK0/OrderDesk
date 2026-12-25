"""Crossed-out text, a price that is not the total, and a heater for one of two radiators."""

from pathlib import Path

import pytest

from orderdesk.desk import Desk
from orderdesk.extract import load_catalog
from orderdesk.plain import plain_text
from orderdesk.snippets import load_shop
from orderdesk.triage import load_rules

DATA = Path(__file__).parents[1] / "data" / "demo"
END = "\nBank transfer\nAnn Sample, 5 Sample Street, 00-001 Demo City, 600 123 456"
HTML_END = "".join(f"<p>{line}</p>" for line in END.split("\n") if line)
VEGA = "Vega 1800x600 white, side"
NOVA = "Nova 780x500 white, side"
SIGMA = "Sigma 1200x500 white, electric"


@pytest.fixture(scope="module")
def desk():
    return Desk(load_shop(DATA), load_rules(DATA), load_catalog(DATA))


def order(desk, text):
    return desk.process(f"I would like to order:\n{text}\n{END}")


def html(desk, text):
    return desk.process(f"<p>I would like to order:</p>{text}{HTML_END}")


def items(result):
    return [(i.name, i.qty) for i in result.card.items]


# -- crossed out -------------------------------------------------------------------
@pytest.mark.parametrize(
    "text",
    [
        f"<p>{VEGA}</p><p><s>{NOVA}</s></p>",
        f"<p>{VEGA}</p><p><strike>{NOVA}</strike></p>",
        f"<p>{VEGA}<br><del>Nova <b>780x500</b><br>white, side</del></p>",
        f"<p>{VEGA}</p><p style='TEXT-DECORATION: LINE-THROUGH'><span>Nova</span> 780x500 white, side</p>",
        "<p>Vega <s>1600x600</s> 1800x600 white, side</p>",
    ],
)
def test_crossed_out_text_is_not_ordered(desk, text):
    result = html(desk, text)
    assert [(i.name, i.size, i.qty) for i in result.card.items] == [("Vega", "1800x600", 1)]
    assert not result.draft_html  # a person sees that something was crossed out
    assert any("crossed out" in line for line in result.blocked)


def test_a_crossed_out_row_of_a_table_is_not_ordered(desk):
    rows = [("Model", "Size", "Colour", "Connection", "Qty"), ("Nova", "780x500", "white", "side", "3")]
    head, nova = ("".join(f"<td>{cell}</td>" for cell in row) for row in rows)
    vega = nova.replace("Nova", "Vega").replace("780x500", "1800x600")
    for struck in (
        f"<tr>{nova.replace('<td>', '<td><s>').replace('</td>', '</s></td>')}</tr>",
        f"<tr style='text-decoration:line-through'>{nova}</tr>",
    ):
        result = html(desk, f"<table><tr>{head}</tr>{struck}<tr>{vega}</tr></table>")
        assert items(result) == [("Vega", 3)]
        assert not result.draft_html


def test_an_empty_crossed_out_tag_changes_nothing(desk):
    assert html(desk, f"<p>{VEGA}<s></s></p><p><s><br>&nbsp;</s></p>").draft_html


def test_text_after_the_crossed_out_part_is_read(desk):
    struck = "<span style='text-decoration:line-through'>Orion <span>1200x500</span></span>"
    assert items(html(desk, f"<p>{struck} {VEGA}</p><p>{NOVA}</p>")) == [("Vega", 1), ("Nova", 1)]


def test_crossed_out_text_in_the_quoted_message_stays_quoted(desk):
    table = "<table><tr><td><s>Orion</s></td><td>1200x500</td></tr></table>"
    text = plain_text(f"<p>{VEGA}</p><blockquote><p><s>{NOVA}</s></p>{table}</blockquote>")
    assert "crossed out" not in text
    assert all(line.startswith(">") for line in text.splitlines()[1:] if line)


# -- a price is not the total --------------------------------------------------------
LYRA = "Lyra 1500x500 white, bottom 50 mm"
UNKNOWN = "Missing: order total (needed to check the budget valve set)"


@pytest.mark.parametrize(
    "text",
    [
        f"{LYRA}, 3 pcs, 900 zł\nLumo Angle white, 3 sets, 200 zł",
        f"{LYRA}, 3 pcs, 900 zł each\nLumo Angle white, 3 sets",
        f"{LYRA}, 3 pcs\n900 zł\n\nLumo Angle white, 3 sets",
        "Model: Lyra\nSize: 1500x500\nColour: white\nConnection: bottom 50 mm\nPrice: 900 zł\nQty: 3\n\n"
        "Lumo Angle white, 3 sets",
        f"{LYRA}, 3 pcs\nLumo Angle white, 3 sets\nPrice per piece 900 zł",
        f"{LYRA}, 3 pcs\nLumo Angle white, 3 sets\nShipping 20 zł",
    ],
)
def test_a_price_is_not_the_order_total(desk, text):
    result = order(desk, text)
    assert result.card.total is None
    assert UNKNOWN in result.blocked
    assert not result.draft_html


@pytest.mark.parametrize(
    "line, total",
    [
        ("Total: 900 zł", 900),
        ("Total with the valves 900 zł", 900),
        ("I will pay 900 zł.", 900),
        ("Rzaem wychodzi 900 zł", 900),
        ("Total 3 pieces, 900 zł", 900),
    ],
)
def test_an_amount_that_is_not_a_price_is_the_total(desk, line, total):
    result = order(desk, f"{LYRA}\nLumo Angle white, 1 set\n{line}")
    assert result.card.total == total
    assert UNKNOWN not in result.blocked


def test_the_total_wins_over_a_price(desk):
    result = order(desk, f"{LYRA}, 3 pcs, 900 zł\nLumo Angle white, 3 sets, 200 zł\nTotal: 3300 zł")
    assert result.card.total == 3300
    assert "Lumo Angle is a budget set, but the order is 3300.00 PLN." in result.blocked


def test_one_price_over_the_limit_is_enough(desk):
    result = order(desk, f"{LYRA}, 2 pcs, 1900 zł\nLumo Angle white, 2 sets, 200 zł")
    assert "Lumo Angle is a budget set, but the order is at least 1900.00 PLN." in result.blocked
    assert UNKNOWN not in result.blocked


def test_the_price_of_the_only_piece_is_the_total(desk):
    assert order(desk, f"{VEGA}, 1200 zł").card.total == 1200
    assert order(desk, f"{VEGA}, 2 pcs, 1200 zł").card.total is None


# -- heaters ---------------------------------------------------------------------------
NOT_ELECTRIC = "Nova cannot take a heater (it is not made as electric)."


@pytest.mark.parametrize(
    "text",
    [
        f"{SIGMA}, heater 600 W\n{NOVA}",
        f"{NOVA}\n{SIGMA}, heater 600 W",
        f"{SIGMA}\n{NOVA}\n1 x heater 600 W",
        f"{SIGMA}, 2 pcs\n2 x heater 600 W\n{NOVA}, 3 pcs",
        "Model | Size | Colour | Connection | Heater | Qty\n"
        "Sigma | 1200x500 | white | electric | 600 W | 1\nNova | 780x500 | white | side | - | 1",
    ],
)
def test_a_heater_belongs_to_the_electric_radiator(desk, text):
    result = order(desk, text)
    assert result.draft_html, result.blocked


@pytest.mark.parametrize(
    "text",
    [
        f"{NOVA}, heater 600 W",
        f"{SIGMA}\n{NOVA}, heater 600 W",
        f"{SIGMA}\n{NOVA}\nheater 600 W",  # one, or one for each?
        f"{SIGMA}\n{NOVA}\n2 x heater 600 W",
        f"{SIGMA}, heater 600 W\n{NOVA}, heater 600 W",
    ],
)
def test_a_heater_that_may_be_for_another_radiator_is_flagged(desk, text):
    result = order(desk, text)
    assert NOT_ELECTRIC in result.blocked
    assert not result.draft_html


def test_the_power_still_has_to_suit_the_electric_radiator(desk):
    result = order(desk, f"{SIGMA}, heater 1200 W\n{NOVA}")
    assert "heater_power" in result.card.codes
    assert NOT_ELECTRIC not in result.blocked


@pytest.mark.parametrize(
    "column, cell, row, extra",
    [
        ("Heater", "600 W", ["Sigma", "1200x500", "white", "electric"], "Heater"),
        ("Valves", "Aqua Duo white", ["Lyra", "1500x500", "white", "bottom 50 mm"], "Aqua Duo"),
    ],
)
def test_the_quantity_of_a_row_is_for_the_radiator(desk, column, cell, row, extra):
    head = ["Model", "Size", "Colour", "Connection", column, "Qty"]
    result = order(desk, "\n".join(" | ".join(line) for line in (head, [*row, cell, "2"])))
    assert items(result)[0] == (row[0], 2)
    assert items(result)[1][0] == extra
