"""Orders in a table with a header row: every row is one product, every column one detail."""

from pathlib import Path

import pytest

from orderdesk.desk import Desk
from orderdesk.extract import load_catalog
from orderdesk.plain import plain_text
from orderdesk.snippets import load_shop
from orderdesk.triage import load_rules

DATA = Path(__file__).parents[1] / "data"
END = "\n\nBank transfer\nAnn Sample, 5 Sample Street, 00-001 Demo City, 600 123 456"
HEAD = ["Model", "Size", "Colour", "Connection", "Qty"]
VEGA = ["Vega", "1800x600", "white", "side", "2"]
NOVA = ["Nova", "780x500", "white", "side", "3"]
READ = [("Vega", "1800x600", "White", "side", 2), ("Nova", "780x500", "White", "side", 3)]


@pytest.fixture(scope="module")
def desks():
    return {
        name: Desk(load_shop(DATA / name), load_rules(DATA / name), load_catalog(DATA / name))
        for name in ("demo", "demo-pl")
    }


def pipes(*rows):
    return "\n".join(" | ".join(row) for row in rows)


def markdown(*rows):
    head, *body = ("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join([head, "|" + "---|" * len(rows[0]), *body])


def tabs(*rows):
    return "\n".join("\t".join(row) for row in rows)


def aligned(*rows):
    return "\n".join("".join(cell.ljust(16) for cell in row).rstrip() for row in rows)


def semicolons(*rows):
    return "\n".join(";".join(row) for row in rows)


def commas(*rows):
    return "\n".join(", ".join(row) for row in rows)


def html(*rows, cell="<td><p class=MsoNormal><span>{}</span></p></td>\n"):
    lines = ("<tr>\n" + "".join(cell.format(c) for c in row) + "</tr>\n" for row in rows)
    return "<table border=1><tbody>\n" + "".join(lines) + "</tbody></table>"


def ask(desks, table, intro="I would like to order:", end=END, shop="demo"):
    text = f"{intro}\n\n{table}{end}"
    if "<table" in table:
        text = f"<html><body><p>{intro}</p>{table}" + "".join(f"<p>{x}</p>" for x in end.split("\n") if x)
    result = desks[shop].process(text)
    card = result.card or desks[shop].reader.read(plain_text(text))
    return result, [(i.name, i.size, i.colour, i.connection, i.qty) for i in card.items]


@pytest.mark.parametrize("form", [pipes, markdown, tabs, aligned, semicolons, commas, html])
def test_a_table_is_read_in_columns(desks, form):
    result, items = ask(desks, form(HEAD, VEGA, NOVA))
    assert items == READ
    assert result.draft_html, result.blocked


@pytest.mark.parametrize("form", [pipes, tabs, html])
@pytest.mark.parametrize(
    "rows",
    [
        # the quantity and a row number before the product
        [
            ["No.", "Qty", "Product", "Size", "Colour", "Connection"],
            ["1", "2", *VEGA[:4]],
            ["2", "3", *NOVA[:4]],
        ],
        [["", "Qty", "Product", *HEAD[1:4]], ["1", "2", *VEGA[:4]], ["2", "3", *NOVA[:4]]],
        # height and width in columns of their own, in mm or cm
        [
            ["Item", "Height", "Width", "Finish", "Fitting", "Pcs"],
            ["Vega", "1800", "600", "white", "side", "2"],
            ["Nova", "780", "500", "white", "side", "3"],
        ],
        [
            ["Item", "Width (cm)", "Height (cm)", "Colour", "Connection", "Quantity"],
            ["Vega", "60", "180", "white", "side", "2"],
            ["Nova", "50", "78", "white", "side", "3"],
        ],
        [["Radiator", "Size (H x W, mm)", "Colour", "Connection", "Number of pieces"], VEGA, NOVA],
        [["Name", "HxW [mm]", "Color", "Pipe connection", "No. of units"], VEGA, NOVA],
        [["Model", "Height / width", "Colour", "Connection type", "Units"], VEGA, NOVA],
        [[*HEAD[:3], "Conn.", "Qty", "Room"], [*VEGA, "bathroom"], [*NOVA, "kitchen"]],
        # a price for one piece, with or without a currency
        [[*HEAD, "Unit price"], [*VEGA, "1322"], [*NOVA, "980.00"]],
        [["Price/pc", *HEAD], ["1 322 zł", *VEGA], ["980 zł", *NOVA]],
        # everything about the product in one column
        [["Product", "Quantity"], ["Vega 1800x600 white, side", "2"], ["Nova 780x500 white, side", "3 pcs"]],
    ],
)
def test_other_columns(desks, form, rows):
    result, items = ask(desks, form(*rows))
    assert items == READ
    assert result.draft_html, result.blocked


@pytest.mark.parametrize(
    "head",
    [
        ["Produkt", "Wymiar", "Kolor", "Podłączenie", "Szt."],
        ["Nazwa", "Rozmiar [mm]", "Kolor", "Przyłącze", "Ilość [szt.]"],
        ["Grzejnik", "Wymiary (wys. x szer.)", "Wykończenie", "Podłączenie", "Ilość sztuk"],
        ["MODEL", "ROZMIAR", "KOLOR", "PODŁĄCZENIE", "ILE"],
        ["Asortyment", "Rozmiar WxS (mm)", "Barwa", "Podł.", "Liczba sztuk"],
        ["Nazwa", "Wysokość / szerokość (mm)", "Kolor", "Rodzaj podłączenia", "Sztuki"],
    ],
)
def test_polish_columns(desks, head):
    rows = [["Vega", "1800x600", "biały", "boczne", "2"], ["Nova", "780x500", "biały", "boczne", "3"]]
    result, items = ask(desks, pipes(head, *rows), intro="Zamawiam:", shop="demo-pl")
    assert items == [("Vega", "1800x600", "Biały", "side", 2), ("Nova", "780x500", "Biały", "side", 3)]
    assert result.draft_html, result.blocked


@pytest.mark.parametrize("form", [markdown, tabs, html])
def test_a_valve_set_has_a_row_of_its_own(desks, form):
    rows = [["Lyra", "1500x500", "white", "bottom 50 mm", "2"], ["Aqua Duo", "-", "white", "", "2"]]
    result, items = ask(desks, form(HEAD, *rows))
    assert items == [("Lyra", "1500x500", "White", "bottom50", 2), ("Aqua Duo", None, "White", None, 2)]
    assert result.draft_html, result.blocked


@pytest.mark.parametrize("form", [pipes, tabs, html])
def test_a_total_row_is_not_a_product(desks, form):
    head = ["Lp.", *HEAD, "Price"]
    rows = [["1", *VEGA, "1 200 zł"], ["2", *NOVA, "900 zł"], ["", "Total", "", "", "", "5", "2 100 zł"]]
    result, items = ask(desks, form(head, *rows))
    assert items == READ
    assert result.card.total == 2100
    assert result.draft_html, result.blocked


def test_the_price_of_one_piece_is_not_the_order_total(desks):
    rows = [["Lyra", "1500x500", "white", "bottom 50 mm", "3"], ["Lumo Angle", "-", "white", "-", "3"]]
    table = pipes([*HEAD, "Price"], [*rows[0], "900 zł"], [*rows[1], "200 zł"])
    result, _ = ask(desks, table)
    assert result.card.total is None
    assert result.blocked == ["Missing: order total (needed to check the budget valve set)"]
    result, _ = ask(desks, table + "\nTotal | | | | 6 | 3 300 zł")
    assert result.card.total == 3300
    assert not result.draft_html


@pytest.mark.parametrize(
    "struck", ["<s>{}</s>", "<del>{}</del>", '<span style="text-decoration: line-through">{}</span>']
)
def test_a_crossed_out_row_goes_to_a_person(desks, struck):
    result, _ = ask(desks, html(HEAD, VEGA, [struck.format(cell) for cell in NOVA]))
    assert not result.draft_html
    assert "crossed out" in result.blocked[0]


@pytest.mark.parametrize(
    "shop, intro",
    [
        ("demo", "Please find my order below:"),
        ("demo", "I am ordering the radiators in the table below:"),
        ("demo", "Order for our flat:"),
        ("demo-pl", "Zamawiam grzejniki do mieszkania według tabeli:"),
        ("demo-pl", "Zamawiam do domu jak niżej:"),
        ("demo-pl", "Poniżej moje zamówienie:"),
    ],
)
def test_words_that_point_to_the_table(desks, shop, intro):
    result, _ = ask(desks, tabs(HEAD, VEGA, NOVA), intro=intro, shop=shop)
    assert result.draft_html, result.blocked


@pytest.mark.parametrize(
    "shop, intro",
    [
        ("demo", "Please find my order in the attached table:"),
        ("demo", "I would like to order the radiators in the table below, if they fit in a flat:"),
        ("demo-pl", "Zamawiam według tabeli w załączniku, poniżej tylko część:"),
        ("demo-pl", "Zamawiam, jeśli wyjdzie poniżej 3000 zł:"),
    ],
)
def test_words_that_say_more_than_the_table(desks, shop, intro):
    result, _ = ask(desks, tabs(HEAD, VEGA, NOVA), intro=intro, shop=shop)
    assert not result.draft_html


def test_a_table_needs_no_word_that_says_order(desks):
    result, items = ask(desks, tabs(HEAD, VEGA, NOVA), intro="Hello,")
    assert items == READ
    assert result.triage.category == "order_request"
    assert result.draft_html, result.blocked


def test_a_quote_can_be_a_table(desks):
    result = desks["demo"].process("Hello, please send me a quote:\n\n" + tabs(HEAD, VEGA, NOVA))
    assert result.triage.category == "quote"
    assert [i.qty for i in result.card.items] == [2, 3]
    assert result.draft_html, result.blocked


def test_the_contact_details_can_be_a_table_too(desks):
    contact = [
        ["Payment", "bank transfer"],
        ["Recipient", "Ann Sample"],
        ["Address", "Ann Sample<br>5 Sample Street<br>00-001 Demo City"],
        ["Phone", "600 123 456"],
    ]
    result = desks["demo"].process(f"<p>I would like to order:</p>{html(HEAD, VEGA)}<br>{html(*contact)}")
    assert result.draft_html, result.blocked
    assert result.ask == ""
    text = "I would like to order:\n\n" + pipes(HEAD, VEGA) + "\n\nPayment | bank transfer\n"
    result = desks["demo"].process(
        text + "Address | Ann Sample, 5 Sample Street, 00-001 Demo City\nPhone | 600 123 456"
    )
    assert result.draft_html, result.blocked


@pytest.mark.parametrize("form", [pipes, tabs, aligned, semicolons, commas, html])
@pytest.mark.parametrize(
    "rows",
    [
        [HEAD, VEGA, ["Nova", "780x500", "white", "side", ""]],  # how many?
        [HEAD, VEGA, ["Nova", "780x500", "white", "side", "-"]],
        [HEAD, VEGA, ["Nova", "780x500", "white", "side", "?"]],
        [HEAD, VEGA, ["Nova", "780x500", "white", "side", "2-3"]],
        [HEAD, VEGA, ["Nova", "780x500", "white", "side", "150"]],
        [HEAD, VEGA, ["Nova", "780x500", "white", "side", "-1"]],
        [HEAD, VEGA, ["Nova", "780x500", "white", "side", "3*"]],
        [HEAD, VEGA, ["Nova", "780x500", "white", "side", "ok. 3"]],  # "about 3" in Polish
        [HEAD, VEGA, ["", "780x500", "white", "side", "3"]],  # which model?
        [HEAD, VEGA, ["", *VEGA[1:]]],
        [HEAD, VEGA, VEGA[1:]],
        [[*HEAD[1:], "Model"], ["1800x600", "white", "2", "side"]],  # and with a cell missing as well
        [["Qty", "Colour", "Model", *HEAD[3:0:-2]], ["2", "white", "side", "1800x600"]],
        [HEAD, VEGA, ["Nova", "780x500", "", "side", "3"]],  # no colour
        [HEAD, VEGA, ["Nova", "780x500", "white", "side"]],  # a cell is missing
        [HEAD, VEGA, ["Nova", "780x500", "white", "3", "side"]],  # cells changed places
        [HEAD, VEGA, ["Total", "", "", "", "9"]],
        [["No.", *HEAD[:4]], ["1", *VEGA[:4]], ["2", *NOVA[:4]]],  # a row number or how many?
        [HEAD[:4], VEGA[:4], NOVA[:4], ["Total", "", "", "5"]],
        [[*HEAD[:4], ""], [*VEGA[:4], "1"], [*NOVA[:4], "2"]],
        [
            ["Model", "Size (W x H)", "Colour", "Connection", "Qty"],
            ["Vega", "600x1800", "white", "side", "2"],
        ],
        [[*HEAD, "Notes"], [*VEGA, "only if in stock"]],
        [["Model", "Size", "Colour", "Connection", "Ordered", "Received"], [*VEGA, "1"]],
        [["Model", "Old size", "New size", "Colour", "Connection", "Qty"], ["Vega", "1600x600", *VEGA[1:]]],
        [["Model", "Size", "Colour", "Connection", "Qty", "Qty needed"], [*VEGA, "3"]],
        [["", "Option A", "Option B"], ["Model", "Vega", "Nova"], ["Size", "1800x600", "780x500"]],
    ],
)
def test_an_unclear_table_goes_to_a_person(desks, form, rows):
    result, _ = ask(desks, form(*rows))
    assert not result.draft_html


@pytest.mark.parametrize("sum_row", [["", "", "", "5", "Total"], ["Total pcs:", "", "", "5", ""]])
def test_the_word_total_can_stand_anywhere(desks, sum_row):
    head, *rows = ([row[1], row[2], row[3], row[4], row[0]] for row in (HEAD, VEGA, NOVA))
    result, items = ask(desks, pipes(head, *rows, sum_row))
    assert items == READ
    assert result.draft_html, result.blocked


def test_a_quote_with_an_unclear_quantity_goes_to_a_person(desks):
    table = pipes([*HEAD, "Price"], [*VEGA[:4], "", "1 200 zł"])
    result = desks["demo"].process("Hello, please send me a quote:\n\n" + table)
    assert result.triage.category == "quote"
    assert not result.draft_html


@pytest.mark.parametrize("form", [pipes, markdown, tabs, aligned, html])
def test_a_table_in_the_quoted_message_is_not_ordered_again(desks, form):
    table = form(HEAD, VEGA, NOVA)
    if form is html:
        text = f"<p>I would like to order:</p>Vega 1800x600 white, side<blockquote>{table}</blockquote>"
    else:
        quoted = "\n".join("> " + line for line in table.split("\n"))
        text = f"I would like to order:\nVega 1800x600 white, side\n\n{quoted}"
    card = desks["demo"].reader.read(plain_text(text))
    assert [(i.name, i.qty) for i in card.items] == [("Vega", 1)]


def test_quoted_lines_under_a_table_stay_quoted(desks):
    text = plain_text(tabs(HEAD, VEGA) + "\n> " + tabs(NOVA))
    assert text.splitlines()[1].startswith(">")


def test_text_that_only_looks_like_a_header_stays(desks):
    text = "Model, size, colour\nare in the attachment, please check"
    assert plain_text(text) == text


def test_a_layout_table_keeps_its_paragraphs():
    letter = "<p>Hello,</p><p>first paragraph</p><p>second paragraph</p>"
    text = plain_text(f"<table><tr><td>{letter}</td><td><img src=x></td></tr></table>")
    assert text.splitlines()[0] == "Hello," and "\n\nsecond paragraph" in text
