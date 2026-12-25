"""Orders written as a list or a form, one detail per line."""

import re
import tomllib
from pathlib import Path

import pytest

from orderdesk.desk import Desk
from orderdesk.extract import Card, load_catalog
from orderdesk.snippets import load_shop
from orderdesk.triage import load_rules

DATA = Path(__file__).parents[1] / "data"
PL = "\n\nPłatność: przelew\nTelefon: 600 123 456\nAdres dostawy: ul. Testowa 5, 00-001 Testowo"
EN = "\n\nPayment: bank transfer\nPhone: 600 123 456\nDelivery address: 5 Sample Street, 00-001 Demo City"
ROUNDS = [
    pytest.param(case, id=f"{number}-{case['id']}")
    for number in (17, 18)
    for case in tomllib.loads((DATA.parent / f"tests/data/desk_round{number}.toml").read_text("utf-8"))[
        "case"
    ]
]
VEGA = ("Vega", "1800x600", "white", "side", 1)


@pytest.fixture(scope="module")
def desks():
    return {
        name: Desk(load_shop(DATA / name), load_rules(DATA / name), load_catalog(DATA / name))
        for name in ("demo", "demo-pl")
    }


def read(desks, text):
    """The result, and the products as (name, size, colour, connection, quantity) with English colours."""
    shop, end = ("demo-pl", PL) if any(w in text.lower() for w in ("zamawiam", "zamówi")) else ("demo", EN)
    result = desks[shop].process(text + end)
    english = {"Biały": "white", "Biały mat": "white matt", "Czarny mat": "black matt", "Chrom": "chrome"}
    items = [
        (i.name, i.size, english.get(i.colour, i.colour and i.colour.lower()), i.connection, i.qty)
        for i in result.card.items
    ]
    return result, items


@pytest.mark.parametrize(
    "text, expected",
    [
        (
            "ZAMÓWIENIE\n\nModel: Delta Line\nWymiar: 1800 x 500 mm\nKolor: biały mat\nPodłączenie: boczne\n"
            "Ilość: 3 szt.",
            [("Delta Line", "1800x500", "white matt", "side", 3)],
        ),
        (
            "Order:\n\nModel: Vega\nSize: 1800x600\nColour: white\nConnection: side\nQuantity: 2",
            [("Vega", "1800x600", "white", "side", 2)],
        ),
        (
            "Zamawiam:\n- model Vega\n- wymiar 1800x600\n- kolor biały\n- podłączenie boczne\n- 2 sztuki",
            [("Vega", "1800x600", "white", "side", 2)],
        ),
        ("I would like to order:\n\nVega\n1800x600\nwhite\nside connection", [VEGA]),
        # height and width on their own lines, in either order, in mm or cm
        (
            "Zamawiam:\nGrzejnik: Vega\nWysokość: 1800\nSzerokość: 600\nKolor: biały\nPodłączenie: boczne",
            [VEGA],
        ),
        (
            "I would like to order:\nModel: Vega\nWidth: 60 cm\nHeight: 180 cm\nWhite\nConnection: side",
            [VEGA],
        ),
        # an empty line after every line
        (
            "I would like to order:\n\nModel: Vega\n\nSize: 1800x600\n\nColour: white\n\nConnection: side",
            [VEGA],
        ),
        # the details come before the model
        ("Zamawiam:\nRozmiar: 1800x600\nKolor: biały\nModel: Vega\nPodłączenie: boczne", [VEGA]),
        # two products, with and without an empty line between them
        (
            "Zamawiam:\n\nModel: Vega\nRozmiar: 1800x600\nKolor: biały\nPodłączenie: boczne\nIlość: 1\n\n"
            "Model: Nova\nRozmiar: 780x500\nKolor: biały\nPodłączenie: boczne\nIlość: 2",
            [VEGA, ("Nova", "780x500", "white", "side", 2)],
        ),
        (
            "I would like to order:\nModel: Vega\nSize: 1800x600\nColour: white\nConnection: side\nQty: 1\n"
            "Model: Nova\nSize: 780x500\nColour: white\nConnection: side\nQty: 2",
            [VEGA, ("Nova", "780x500", "white", "side", 2)],
        ),
        (
            "I would like to order:\nSize: 1800x600\nColour: white\nModel: Vega\nConnection: side\n"
            "Size: 780x500\nColour: white\nModel: Nova\nConnection: side",
            [VEGA, ("Nova", "780x500", "white", "side", 1)],
        ),
        # valve sets
        (
            "Zamawiam:\nModel: Lyra\nRozmiar: 1500x500\nPodłączenie: dolne środkowe 50 mm\n"
            "Zawory: Aqua Duo\nKolor grzejnika: biały\nKolor zaworów: biały",
            [("Lyra", "1500x500", "white", "bottom50", 1), ("Aqua Duo", None, "white", None, 1)],
        ),
        (
            "I would like to order:\n\nRadiator: Orion\nSize: 1800x600\nColor: white\n"
            "Connection: bottom centre 50 mm\nQty: 2\n\nValves: Aqua Duo\nColor: white\nQty: 2",
            [("Orion", "1800x600", "white", "bottom50", 2), ("Aqua Duo", None, "white", None, 2)],
        ),
        # one line can say two things, or sit next to a product line that says the rest
        ("I would like to order:\nVega 1800x600\nColour: white, connection: side", [VEGA]),
    ],
)
def test_the_details_go_to_their_product(desks, text, expected):
    result, items = read(desks, text)
    assert items == expected
    assert result.draft_html, result.blocked


@pytest.mark.parametrize(
    "text, line",
    [
        ("I would like to order:\nVega 1800x600 white, side connection\nSize: 780x500", "size: 780x500"),
        (
            "Zamawiam:\nModel: Vega\nRozmiar: 1800x600\nKolor: biały\nKolor: czarny mat\nPodłączenie: boczne",
            "kolor: czarny mat",
        ),
        # two of the radiators, the valve sets or both?
        (
            "I would like to order:\nModel: Lyra\nSize: 1500x500\nColour: white\nConnection: bottom 50 mm\n"
            "Valves: Aqua Duo white\nQuantity: 2",
            "quantity: 2",
        ),
        (
            "Zamawiam:\nVega 1800x600 biały, podłączenie boczne\nNova 780x500 biały, podłączenie boczne\n\n"
            "Ilość: 2",
            "ilosc: 2",
        ),
        ("I would like to order:\nVega 1800x600 white, side connection\nPower: 600 W", "power: 600 w"),
    ],
)
def test_a_line_that_fits_no_product_goes_to_a_person(desks, text, line):
    result, _ = read(desks, text)
    assert not result.draft_html
    assert f'Not clear which product "{line}" belongs to.' in result.blocked


@pytest.mark.parametrize(
    "text",
    [
        "Zamawiam:\nModel: Vega\nRozmiar: 1800x600\nPodłączenie: boczne",  # no colour
        "Zamawiam:\nModel: Vega\nRozmiar: 1800x600\nKolor: biały albo czarny mat\nPodłączenie: boczne",
        "I would like to order:\nModel: Vega\nSize: 1800x600, will it fit a 70 cm wall?\nColour: white\n"
        "Connection: side",
        "I would like to order:\nModel: Vega\nWidth: 60\nHeight: 180\nColour: white\nConnection: side",
        "I would like to order:\nModel: Vega\nSize: 1800x600\nColour: pink\nConnection: side",
    ],
)
def test_an_unclear_list_goes_to_a_person(desks, text):
    result, _ = read(desks, text)
    assert not result.draft_html


def test_a_quantity_can_have_a_label_on_the_product_line(desks):
    result, items = read(desks, "I would like to order: Vega 1800x600 white, side connection, quantity: 2.")
    assert items == [("Vega", "1800x600", "white", "side", 2)]
    assert result.draft_html, result.blocked


def test_bottom_centre_is_not_a_price_question(desks):
    text = "Please send me a quote for a Vega 1800x600 white. Can it be bottom centre?"
    assert not desks["demo"].process(text).draft_html


def test_a_quote_can_be_a_list(desks):
    text = "Hello, please send me a quote:\nModel: Vega\nSize: 1800x600\nColour: white\nQuantity: 2"
    result = desks["demo"].process(text)
    assert result.draft_html, result.blocked
    assert (result.card or desks["demo"].reader.read(text)).items[0].qty == 2


@pytest.mark.parametrize(
    "text",
    [
        "I would like to order a Vega 1800x600 or 1600x600 white, side connection.",
        "I would like to order a Vega 1800x600 / 1600x600 white, side connection.",
        "Zamawiam Vega 1800x600, 1600x600 biały, podłączenie boczne.",
        "I would like to order:\nModel: Vega\nSize: 1800x600 / 1600x600\nColour: white\nConnection: side",
        "I would like to order:\nModel: Vega\nSize: 1800x600\nWhite\nConnection: side or bottom 50 mm",
        "Zamawiam:\nModel: Vega\nRozmiar: 1800x600\nKolor: biały\nPodłączenie: boczne / dolne sx",
    ],
)
def test_two_sizes_or_connections_go_to_a_person(desks, text):
    result, _ = read(desks, text)
    assert not result.draft_html


@pytest.mark.parametrize(
    "text",
    [
        "I would like to order a Vega 1800x600 mm (180x60 cm) white, side connection.",
        "Zamawiam Vega 1800x600 biały, podłączenie dolne, rozstaw 50 mm.",
    ],
)
def test_the_same_thing_said_twice_is_fine(desks, text):
    result, _ = read(desks, text)
    assert result.draft_html, result.blocked


def test_a_quantity_can_name_its_product(desks):
    result, items = read(
        desks,
        "Zamawiam:\nModel: Lyra\nRozmiar: 1500x500\nKolor: biały\nPodłączenie: dolne środkowe 50 mm\n"
        "Zawory: Aqua Duo biały\nIlość grzejników: 1\nIlość zaworów: 2",
    )
    assert [i[-1] for i in items] == [1, 2]
    assert result.draft_html, result.blocked


PL_BARE = "\n\nPłatność przelewem\nJan Testowy\nul. Testowa 5\n00-001 Testowo\n600 123 456"
EN_BARE = "\n\nBank transfer\nJohn Sample\n5 Sample Street\n00-001 Demo City\n600 123 456"


def bare(desks, text, end=EN_BARE):
    """Like read(), for a message in which no word says that it is an order."""
    result = desks["demo"].process(text + end)
    return result, [(i.name, i.size, i.colour, i.connection, i.qty) for i in (result.card or Card()).items]


@pytest.mark.parametrize(
    "text",
    [
        "I would like to order:\nModel - Vega\nHeight - 1800\nWidth - 600\nColour - white\nConnection - side",
        "I would like to order:\nitem = Vega\nsize = 1800x600\ncolour = white\nconnection = side\n"
        "amount = one",
        "I would like to order:\nModel........ Vega\nDimensions... 1800x600\nFinish....... white\n"
        "Fitting...... side\nHow many..... 1",
        # the label on one line, the value on the next one
        "I would like to order:\n\nModel\nVega\n\nSize (H x W)\n1800 x 600\n\nColour\nwhite\n\n"
        "Connection\nside\n\nQty\n1",
        "Zamawiam:\nModel – Vega\nWymiary – 1800x600\nWykończenie – biały\nPrzyłącze – boczne\nIle – 1 szt.",
    ],
)
def test_a_label_can_be_set_off_in_any_way(desks, text):
    result, items = read(desks, text)
    assert items == [VEGA]
    assert result.draft_html, result.blocked


def test_the_quantity_can_stand_under_its_label(desks):
    _, items = read(desks, "I would like to order:\n\nQty\n3\n\nModel\nVega\n\nSize\n1800x600")
    assert items == [("Vega", "1800x600", None, None, 3)]


def test_a_table_keeps_its_cells_apart(desks):
    rows = [
        ("Model", "Vega"),
        ("Size", "1800x600"),
        ("Colour", "white"),
        ("Connection", "side"),
        ("Qty", "2"),
    ]
    table = "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in rows)
    end = "".join(f"<p>{line}</p>" for line in EN.split("\n") if line)
    text = f"<html><body><p>I would like to order:</p><table>{table}</table>{end}</body></html>"
    result = desks["demo"].process(text)
    assert [(i.name, i.size, i.colour, i.connection, i.qty) for i in result.card.items] == [
        ("Vega", "1800x600", "White", "side", 2)
    ]
    assert result.draft_html, result.blocked


@pytest.mark.parametrize(
    "size",
    [
        "1800 by 600",
        "h 1800\nw 600",
        "W: 600\nH: 1800",
        "1800 high, 600 wide",
        "600 mm width\n1800 mm height",
        "180 cm high\n60 cm wide",
        "1. Height: 1800\n2. Width: 600",
    ],
)
def test_height_and_width_in_other_words(desks, size):
    result, items = read(desks, f"I would like to order:\nVega\n{size}\nwhite\nside")
    assert items == [VEGA]
    assert result.draft_html, result.blocked


def test_a_size_in_words_in_polish(desks):
    result, items = read(desks, "Zamawiam:\n1) Vega biała, 1800 na 600, boczne")
    assert items == [VEGA]
    assert result.draft_html, result.blocked


def test_a_second_height_goes_to_a_person(desks):
    text = "I would like to order:\nModel - Vega\nHeight - 1800\nWidth - 600\nWhite\nSide\nHeight - 1600"
    result, _ = read(desks, text)
    assert not result.draft_html


@pytest.mark.parametrize(
    "text, end",
    [
        ("Hello,\n\nVega\n1800x600\nwhite\nside", EN_BARE),
        ("Vega\n1800x600\nwhite\nside\nHow many: 1", EN_BARE),
        ("Dzień dobry,\n\n1 x Vega\n1800x600\nbiały\nboczne", PL_BARE),
        ("Vega, white, 1800x600, side connection, 1 pc", EN_BARE),
    ],
)
def test_a_product_with_payment_and_address_is_an_order(desks, text, end):
    result, items = bare(desks, text, end)
    assert result.triage.category == "order_request"
    assert items == [("Vega", "1800x600", "White", "side", 1)]
    assert result.draft_html, result.blocked


@pytest.mark.parametrize(
    "text, end",
    [
        ("Vega\n1800x600\nwhite\nside", "\n\nJohn Sample\n5 Sample Street\n00-001 Demo City"),  # no payment
        ("Vega\n1800x600\nwhite\nside", "\n\nBank transfer\nJohn Sample"),  # nowhere to send it
        ("Vega\nwhite\nside", EN_BARE),  # no size
        ("Vega\n1800x600\nwhite\nside\nStill the same after a month.", EN_BARE),
        ("Vega\n1800x600\nwhite\nside\nThis is what I have at home.", EN_BARE),
        ("Vega 1800x600 white, side. It came without the brackets.", EN_BARE),
        ("Vega 1800x600 biały, boczne. Dalej nie przyszedł.", PL_BARE),
        ("Vega\n1800x600\nwhite\nside\nReceived.", EN_BARE),
        ("Vega\n1800x600\nwhite\nside\nPrice:", EN_BARE),
        ("Vega\n1800x600\nwhite\nside\nHow many pieces have you", EN_BARE),
        ("Vega\n1800x600\nbiały\nboczne\nIle za to", PL_BARE),
        ("Vega\n1800x600\nbiały\nboczne\nCena", PL_BARE),
    ],
)
def test_a_product_alone_is_not_an_order(desks, text, end):
    result, _ = bare(desks, text, end)
    assert not result.draft_html


@pytest.mark.parametrize(
    "text",
    [
        "I would like to order:\nVega 1800x600 white side\n2 pcs\nNova 780x500 white side",
        "I would like to order:\nVega 1800x600 white side\nx3\nNova 780x500 white side",
        "Zamawiam:\n- Lyra 1500x500 biały\n- 2 szt.\n- Aqua Duo biały",
        "I would like to order:\n\nVega\n1800x600\nwhite\nside\n\n2 pcs\n\nNova\n780x500\nwhite\nside",
        "I would like to order:\n\nQty: 2\n\nVega 1800x600 white side\n\nNova 780x500 white side",
        "I would like to order:\n\nQty: 2\nVega 1800x600 white side\nNova 780x500 white side",
    ],
)
def test_a_quantity_between_two_products_goes_to_a_person(desks, text):
    result, _ = read(desks, text)
    assert not result.draft_html
    assert any("Not clear which product" in b for b in result.blocked)


def test_a_quantity_above_every_product_is_clear(desks):
    text = "I would like to order:\nQty: 2\nVega 1800x600 white side\nQty: 3\nNova 780x500 white side"
    result, items = read(desks, text)
    assert [i[-1] for i in items] == [2, 3]
    assert result.draft_html, result.blocked


def test_a_quantity_under_every_product_is_clear(desks):
    text = (
        "I would like to order:\nVega\n1800x600\nwhite\nside\n2 pcs\n"
        "Nova\n780x500\nwhite\nside\n3 pcs\nDelta Line\n1800x500\nwhite\nside\n1 pc"
    )
    result, items = read(desks, text)
    assert [i[-1] for i in items] == [2, 3, 1]
    assert result.draft_html, result.blocked


@pytest.mark.parametrize(
    "line",
    [
        "Payment: online\nShip to: Ann Sample, 5 Sample Street, 00-001 Demo City",
        "Pay: online\nName and address: Ann Sample, 5 Sample Street, 00-001 Demo City",
        "Payment = transfer\nDelivery = Ann Sample, 5 Sample Street, 00-001 Demo City",
        "Płatność: online\nDostawa: Anna Testowa, ul. Testowa 5, 00-001 Testowo",
        "Forma płatności: przelew\nWysyłka na: Anna Testowa, ul. Testowa 5, 00-001 Testowo",
    ],
)
def test_payment_and_address_labels(desks, line):
    text = "I would like to order:\nVega 1800x600 white, side\n" + line + "\nPhone: 600 123 456"
    result = desks["demo"].process(text)
    assert result.draft_html, result.blocked


def test_width_before_height_goes_to_a_person(desks):
    result, _ = read(desks, "I would like to order:\nVega\nSize (W x H): 600 x 1800\nwhite\nside")
    assert not result.draft_html


def test_a_delivery_date_is_not_an_address(desks):
    result, _ = read(desks, "I would like to order:\nVega 1800x600 white, side\nDelivery: Monday 5 January")
    assert not result.draft_html


@pytest.mark.parametrize(
    "text",
    [
        "Order please:\nVega 1800x600 white, side",
        "Please prepare:\nVega 1800x600 white, side",
        "Proszę o:\nVega 1800x600 biały, boczne",
        "Proszę o realizację:\nVega 1800x600 biały, boczne",
        "Poproszę następujące zamówienie\nVega 1800x600 biały, boczne",
    ],
)
def test_a_line_can_introduce_the_list(desks, text):
    result, _ = bare(desks, text)
    assert result.draft_html, result.blocked


def test_bottom_centre_is_not_a_price(desks):
    result, items = bare(desks, "Orion\n1800x600\nwhite\nbottom centre 50 mm")
    assert items == [("Orion", "1800x600", "White", "bottom50", 1)]
    assert result.draft_html, result.blocked


def test_an_introduction_that_says_more_goes_to_a_person(desks):
    result, _ = bare(desks, "Please do not send yet:\nVega 1800x600 white, side")
    assert not result.draft_html


def test_the_valves_have_a_label_of_their_own(desks):
    text = (
        "I would like to order:\nRadiator: Lyra\nSize: 1500x500\nRadiator colour: white\n"
        "Connection: bottom centre 50 mm\n\nValve set: Aqua Duo\nValve colour: white\nHow many: 1 set"
    )
    result, items = read(desks, text)
    assert items == [("Lyra", "1500x500", "white", "bottom50", 1), ("Aqua Duo", None, "white", None, 1)]
    assert result.draft_html, result.blocked


def test_the_pipe_type_and_sets_in_polish(desks):
    text = (
        "Zamawiam:\nPolar 1500x500 biały, dolne sx\nilość 2 szt\n\nAqua Trio biały, rury PEX-AL\nilość 2 kpl"
    )
    result, items = read(desks, text)
    assert [i[-1] for i in items] == [2, 2]
    assert result.draft_html, result.blocked
    assert "PEX" not in result.ask


@pytest.mark.parametrize(
    "text",
    [
        "Zamawiam:\nModel: Vega\nWymiary (wys. x szer.): 1800 x 600 mm\nKolor: biały\nPodłączenie: boczne",
        "I would like to order:\nModel: Vega\nSize (height x width): 1800 x 600\nWhite\nConnection: side",
    ],
)
def test_the_label_can_say_height_by_width(desks, text):
    result, items = read(desks, text)
    assert items == [VEGA]
    assert result.draft_html, result.blocked


@pytest.mark.parametrize(
    "line, command",
    [
        ("Cash on delivery", "cod"),  # "delivery" above an address is not its label here
        ("Płatność przy odbiorze", "cod"),
        ("Płacę online", "paid"),
        ("Zapłata: przelew", "transfer"),
    ],
)
def test_ways_to_pay_above_the_address(desks, line, command):
    address = "Ann Sample\n5 Sample Street\n00-001 Demo City\n600 123 456"
    result = desks["demo"].process(f"I would like to order:\nVega 1800x600 white, side\n{line}\n\n{address}")
    assert result.card.payment == command
    assert result.draft_html, result.blocked


@pytest.mark.parametrize("label", ["Odbiorca", "Recipient", "Wysyłka", "Delivery"])
def test_the_address_label(desks, label):
    text = "I would like to order:\nVega 1800x600 white, side\nBank transfer\n"
    end = "Ann Sample, 5 Sample Street, 00-001 Demo City\n600 123 456\nPozdrawiam serdecznie\nAnn Sample"
    result = desks["demo"].process(f"{text}{label}: {end}")
    assert result.draft_html, result.blocked


ORDER = "I would like to order:\nVega 1800x600 white, side, 2 pcs\nBank transfer\n"


@pytest.mark.parametrize(
    "contact",
    [
        "Ann Sample, 5 Sample Street, 00-001 Demo City, 600 123 456",
        "Ann Sample\n5 Sample Street\n00-001 Demo City\n600123456",
        "Anna Testowa\nul. Testowa 5/12\n00-001 Testowo\n+48 600-123-456",
        "Flat 2, 19 Sample Walk, 00-001 Demo City\nPhone: 600 123 456",
        "os. Testowe 5 m. 12, 00-001 Testowo, tel 600 123 456",
    ],
)
def test_an_address_and_phone_without_a_label_are_not_asked_for(desks, contact):
    result = desks["demo"].process(ORDER + contact)
    assert result.draft_html, result.blocked
    assert result.ask == ""


@pytest.mark.parametrize(
    "contact, asked",
    [
        ("Ann Sample\n00-001 Demo City\n600 123 456", "the delivery address"),  # no street
        ("600 123 456\n00-001 Demo City", "the delivery address"),
        ("Ann Sample, 5 Sample Street, 00-001 Demo City", "a phone number"),
    ],
)
def test_half_an_address_or_no_phone_is_asked_for(desks, contact, asked):
    result = desks["demo"].process(ORDER + contact)
    assert asked in result.ask


def test_a_table_with_a_header_goes_to_a_person(desks):
    rows = [("Model", "Size", "Colour", "Connection", "Qty"), ("Vega", "1800x600", "white", "side", "3")]
    table = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    result = desks["demo"].process(f"<p>I would like to order:</p><table>{table}</table>" + EN)
    assert not result.draft_html


def test_a_list_that_says_more_is_not_surely_an_order(desks):
    result, _ = bare(desks, "Vega 1800x600 white, side\nNothing has come so far.")
    assert result.triage.confidence == "low"
    assert result.blocked == ['Also says: "Nothing has come so far." Read it before answering.']


@pytest.mark.parametrize("case", ROUNDS)
def test_rounds_17_and_18(desks, case):
    result = desks[case["shop"]].process(case["text"])
    assert bool(result.draft_html) == (case["draft"] and not case.get("held", False)), result.blocked
    if not case["draft"] or case.get("unread"):
        return
    assert not result.draft_html or not re.search("address|adres|phone|telefon", result.ask)  # all are stated
    english = {"Biały": "White", "Biały mat": "White Matt", "Czarny mat": "Black Matt"}
    english |= {"Czarny połysk": "Black Gloss", "Chrom": "Chrome", "Antracyt": "Anthracite"}
    card = result.card or desks[case["shop"]].reader.read(case["text"])
    items = [(i.name, i.size, english.get(i.colour, i.colour), i.connection, i.qty) for i in card.items]
    assert items == [
        (i["name"], i.get("size"), i.get("colour"), i.get("connection"), i.get("qty", 1))
        for i in case["items"]
    ]
