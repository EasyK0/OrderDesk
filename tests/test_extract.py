import tomllib
from pathlib import Path

import pytest

from orderdesk import mailgen
from orderdesk.extract import Reader, load_catalog
from orderdesk.snippets import load_shop

DATA = Path(__file__).parent / "data"
DEMO = Path(__file__).parent.parent / "data" / "demo"


@pytest.fixture(scope="module")
def reader():
    rules = tomllib.loads((DEMO / "triage.toml").read_text(encoding="utf-8"))
    return Reader(load_shop(DEMO), load_catalog(DEMO), rules)


def radiators(card):
    return [[r.name, r.size or "", r.colour or "", r.connection or ""] for r in card.radiators]


CASES = tomllib.loads((DATA / "realistic_orders.toml").read_text(encoding="utf-8"))["case"]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_realistic_orders(reader, case):
    card = reader.card(case["text"])
    assert radiators(card) == case["radiators"]
    assert (card.payment or "") == case["payment"]
    assert sorted(card.codes) == sorted(case["codes"])
    assert card.commands == case["commands"]


def test_generator_catalogue_copy_matches(reader):
    cat = load_catalog(DEMO)
    assert {m: s["connections"] for m, s in cat["radiators"].items()} == mailgen.CAT_CONNECTIONS
    for name, (fits, colours, command) in mailgen.CAT_VALVES.items():
        spec = cat["valves"][name]
        assert (spec["fits"], spec["colours"], spec["command"]) == (fits, colours, command)
    assert {m: s["in_stock"] for m, s in cat["radiators"].items() if s["in_stock"]} == mailgen.IN_STOCK


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_generated_orders_never_get_wrong_commands(reader, seed):
    cases = mailgen.OrderCases(seed)
    right = 0
    for _ in range(600):
        case = cases.make()
        card = reader.card(case.text)
        # A wrong suggestion is the one thing that must never happen.
        assert not card.commands or card.commands == case.expect_commands, case.text
        # Every planted mistake is caught.
        if case.expect_codes:
            assert case.expect_codes <= set(card.codes), case.text
        right += card.commands == case.expect_commands and set(card.codes) == case.expect_codes
    assert right / 600 > 0.98


@pytest.mark.parametrize("kind", sorted(set(mailgen.CASES)))
def test_every_planted_mistake_is_caught(reader, kind):
    cases = mailgen.OrderCases(42)
    for _ in range(40):
        case = cases.make(kind)
        card = reader.card(case.text)
        assert case.expect_codes <= set(card.codes), case.text
        if kind != "ok":
            assert card.commands == []


def test_typo_in_model_name_is_read_and_noted(reader):
    card = reader.card("Zamawiam Poalr 900x400 biały, dolne 50 mm, za pobraniem.")
    assert radiators(card) == [["Polar", "900x400", "White", "bottom50"]]
    assert any("polar" in n for n in card.notes)


def test_short_names_are_not_typo_corrected(reader):
    # "nowa" is one letter from "nova", but it is an ordinary Polish word.
    card = reader.card("Chcę nowa wycenę na grzejnik 1200x500.")
    assert card.radiators == []


def test_impossible_size_is_not_read(reader):
    card = reader.card("Vega 18006x00 biały, boczne, przelew")
    assert card.radiators[0].size is None
    assert "Vega: size" in card.missing


@pytest.mark.parametrize("size", ["2999x2999", "2500x600", "1800x1200", "300x300"])
def test_a_size_outside_the_range_is_flagged(reader, size):
    card = reader.card(f"Vega {size} white, side, bank transfer")
    assert card.issues == [f"Vega {size} is outside the size range (height 400-2200 mm, width 150-1000 mm)."]
    assert card.commands == []


@pytest.mark.parametrize("size", ["400x150", "2200x1000", "600x1800", "205x55 cm"])
def test_sizes_at_the_limits_and_with_the_width_first_are_fine(reader, size):
    card = reader.card(f"Vega {size} white, side, bank transfer")
    assert card.issues == [] and card.commands


@pytest.mark.parametrize("sizes", [None, {}, {"height": [], "width": []}, {"height": [400, 2200]}])
def test_without_a_size_range_every_size_is_accepted(reader, sizes):
    catalog = load_catalog(DEMO)
    catalog.pop("sizes", None)
    if sizes is not None:
        catalog["sizes"] = sizes
    assert Reader(reader.shop, catalog).card("Vega 2999x2999 white, side, bank transfer").issues == []


def test_unnamed_valves_block_commands(reader):
    card = reader.card("Sigma 1200x500 biały, zapłacę przelewem. Dodajcie też zawory.")
    assert card.commands == []
    assert any(m.startswith("valve set") for m in card.missing)


def test_przelewy24_is_not_a_bank_transfer(reader):
    assert reader.card("Vega 1800x600 biały boczne, płatność Przelewy24").payment == "paid"


def test_old_generator_notifications_are_read(reader):
    gen = mailgen.Generator(5)
    for _ in range(200):
        mail = gen.order()
        card = reader.read(mail.text)
        assert card.order_no == str(mail.facts["order_no"])
        assert card.payment == mail.facts["payment"]


@pytest.mark.parametrize(
    "text, qty",
    [
        ("Chciałbym zamówić 3 szt. grzejnika Vega 1800x600 biały, boczne.", 3),
        ("2 x Nova radiator 780x500, white, side", 2),
        ("Grzejnik Vega 1800x600 biały, podłączenie boczne - 4 szt.", 4),
        ("Vega 1800x600 white, side connection", 1),
    ],
)
def test_quantity_before_or_after_the_product(reader, text, qty):
    assert reader.read(text).radiators[0].qty == qty


@pytest.mark.parametrize("seed", [4, 5])
def test_generated_order_fields(reader, seed):
    cases, right = mailgen.OrderCases(seed), 0
    for _ in range(300):
        case = cases.make()
        rad, want = reader.read(case.text).radiators, case.items[0]
        got = [(r.name, r.size, r.colour, r.connection, r.qty) for r in rad[:1]]
        right += got == [(want["name"], want["size"], want["colour"], want["connection"], want["qty"])]
    # Typos planted by the generator (e.g. "18006x00") are allowed to cost a field.
    assert right / 300 > 0.98


DESCRIPTIONS = tomllib.loads((DATA / "connection_descriptions.toml").read_text(encoding="utf-8"))["case"]


@pytest.mark.parametrize("case", DESCRIPTIONS, ids=[c["text"][:30] for c in DESCRIPTIONS])
def test_connection_from_the_customers_description(reader, case):
    card = reader.card(case["text"])
    assert (card.radiators[0].connection or "") == case["connection"]
    if not case["connection"]:
        assert any("connection" in a for a in card.ask)


def test_ask_line_lists_only_what_is_missing(reader):
    card = reader.card(
        "Zamawiam Vega 1800x600, boczne, przelew. Tel. 555 123 456, adres: ul. Testowa 1, Testowo"
    )
    assert card.ask_sentence == "Please also let us know the colour."


def test_ask_line_for_valves_with_fittings(reader):
    card = reader.card("Orion 1200x500 white, SX, Aqua Trio white, bank transfer")
    assert any("PEX-AL" in a for a in card.ask)
    stated = reader.card("Orion 1200x500 white, SX, Aqua Trio white, bank transfer, pipes are copper")
    assert not any("PEX-AL" in a for a in stated.ask)


def test_shop_notifications_do_not_ask_for_phone_or_address(reader):
    card = reader.card(
        "Order number: 17310\n1 x Vega radiator 1140x500, white, side connection\n"
        "Payment method: Bank transfer"
    )
    assert card.ask == []


def test_valve_offer_matches_connection_colour_and_budget(reader):
    assert reader.card("Polar 900x400 white, bottom 50 mm, bank transfer, total 600 PLN").offer == [
        "duo",
        "lumoangle",
    ]
    assert reader.card("Polar 900x400 white, bottom 50 mm, bank transfer, total 3000 PLN").offer == ["duo"]
    assert reader.card("Polar 900x400 black gloss, bottom 50 mm, bank transfer").offer == ["duo"]
    assert reader.card("Nova 900x400 white, side, bank transfer").offer == []  # no set for side connections
    assert reader.card("Polar 900x400 white, bottom 50 mm, Aqua Duo white, bank transfer").offer == []


def test_quantities_are_split_between_products(reader):
    card = reader.read(
        "Chciałbym zamówić 3 szt. grzejnika Vega 1800x600 biały oraz 2 szt. grzejnika Nova 780x500 biały."
    )
    assert [(r.name, r.qty) for r in card.radiators] == [("Vega", 3), ("Nova", 2)]


def test_products_keep_the_order_of_the_text(reader):
    card = reader.read("Delta Line 1500x180 white, side and Atlas 1200x500 white, side")
    assert [r.name for r in card.radiators] == ["Delta Line", "Atlas"]


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_generated_multi_radiator_orders(reader, seed):
    cases, right = mailgen.OrderCases(seed), 0
    for _ in range(300):
        case = cases.make_multi()
        card = reader.card(case.text)
        assert not card.commands or card.commands == case.expect_commands, case.text
        assert case.expect_codes <= set(card.codes), case.text
        got = [(r.name, r.size, r.colour, r.connection, r.qty) for r in card.radiators]
        right += got == [(r["name"], r["size"], r["colour"], r["connection"], r["qty"]) for r in case.items]
    assert right / 300 > 0.97
