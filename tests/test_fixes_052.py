"""0.5.2: a first name is not a complaint, and a valve set belongs to the radiator it fits."""

from pathlib import Path

import pytest

from orderdesk.desk import Desk
from orderdesk.extract import load_catalog
from orderdesk.snippets import load_shop
from orderdesk.triage import load_rules

DATA = Path(__file__).parents[1] / "data"
END = "\nBank transfer\nAnn Sample, 5 Sample Street, 00-001 Demo City, 600 123 456"


@pytest.fixture(scope="module")
def desks():
    return {
        name: Desk(load_shop(DATA / name), load_rules(DATA / name), load_catalog(DATA / name))
        for name in ("demo", "demo-pl")
    }


@pytest.mark.parametrize(
    "name", ["Ryszard Testowy", "Rysiek Testowy", "Ryszarda Testowa", "Marek Rysiński", "Jan Rys"]
)
def test_a_name_is_not_a_scratch(desks, name):
    confirmed = desks["demo-pl"].process(f"Potwierdzam zamówienie 18400.\n{name}")
    assert confirmed.triage.category == "confirmation"
    assert confirmed.draft_html, confirmed.blocked
    order = desks["demo-pl"].process(
        "Poproszę grzejnik Vega 1800x600 biały, boczne, przelew.\n"
        f"{name}, ul. Testowa 5, 00-001 Testowo, 600 123 456"
    )
    assert order.triage.category == "order_request"
    assert order.draft_html, order.blocked


@pytest.mark.parametrize(
    "text",
    [
        "Grzejnik ma rysę na froncie.",
        "Na grzejniku są rysy.",
        "Grzejnik przyszedł z rysami.",
        "Jest rysa na boku grzejnika.",
        "Grzejnik jest pełen rys.",
        "Na froncie jest kilka rys.",
        "Grzejnik przyszedł porysowany.",
    ],
)
def test_a_scratch_is_still_a_complaint(desks, text):
    assert desks["demo-pl"].process("Dzień dobry.\n" + text).triage.category == "complaint"


def test_a_drawing_is_a_question(desks):
    result = desks["demo-pl"].process("Dzień dobry, poproszę rysunek techniczny grzejnika Vega.")
    assert result.triage.category == "question"
    assert result.triage.confidence == "high"


def order(desks, *lines):
    return desks["demo"].process("\n".join(("I would like to order:", *lines)) + END)


@pytest.mark.parametrize(
    "lines",
    [
        # the second radiator is ordered without valves
        (
            "Orion 1800x600 white, sx, 1 pc",
            "Aqua Trio valve set white, copper, 1 pc",
            "Nova 780x500 white, side",
        ),
        ("Cirrus 780x500 chrome, sx", "Nova 780x500 white, side", "1 x Aqua Trio chrome, copper"),
        (
            "Orion 1800x600 white, sx, 2 pcs",
            "Aqua Trio white, copper, 2 sets",
            "Sigma 1200x500 white, electric",
        ),
        # a set for each
        (
            "Orion 1800x600 white, sx",
            "Lyra 1500x500 white",
            "Aqua Trio white, copper, 1 set",
            "Aqua Duo white, 1 set",
        ),
    ],
)
def test_a_valve_set_belongs_to_the_radiator_it_fits(desks, lines):
    result = order(desks, *lines)
    assert result.card.codes == []
    assert result.draft_html, result.blocked


@pytest.mark.parametrize(
    "lines, code",
    [
        # no number of sets: one, or one for each radiator?
        (
            ("Orion 1800x600 white, sx", "Nova 780x500 white, side", "Aqua Trio valves white, copper"),
            "valve_fit",
        ),
        (
            ("Orion 1800x600 white, sx", "Nova 780x500 white, side", "Aqua Trio white, copper, 2 sets"),
            "valve_fit",
        ),
        # two sets and one radiator that takes them
        (
            (
                "Orion 1800x600 white, sx",
                "Nova 780x500 white, side",
                "Aqua Trio white, copper, 1 set",
                "Lumo Axial white, copper, 1 set",
            ),
            "valve_fit",
        ),
        (("Nova 780x500 white, side", "Aqua Trio white, copper, 1 set"), "valve_fit"),
        (("Orion 1800x600 white, sx", "Aqua Trio chrome, copper, 1 set"), "colour_mismatch"),
        (
            ("Orion 1800x600 white, sx", "Nova 780x500 chrome, side", "Aqua Trio chrome, copper, 1 set"),
            "colour_mismatch",
        ),
        (("Sigma 1200x500 white, electric", "Aqua Trio white, copper, 1 set"), "electric_valves"),
        (
            ("Sigma 1200x500 white, electric", "Orion 1800x600 white, sx", "Aqua Trio white, copper, 2 sets"),
            "electric_valves",
        ),
    ],
)
def test_a_valve_set_without_a_radiator_of_its_own_goes_to_a_person(desks, lines, code):
    result = order(desks, *lines)
    assert code in result.card.codes
    assert not result.draft_html


@pytest.mark.parametrize(
    "lines",
    [
        ("Lyra 1500x500 white, 2 pcs", "Aqua Duo white, 2 sets"),
        ("Lyra 1500x500 white, 2 pcs", "Aqua Duo white", "2 sets"),
        ("Lyra 1500x500 white, 2 pcs", "Aqua Duo white", "2 valve sets"),
        ("Lyra 1500x500 biały, 2 szt.", "Aqua Duo biały, 2 zestawy"),
        ("Lyra 1500x500 biały, 2 szt.", "zestaw Aqua Duo biały", "2 zestawy zaworów"),
        ("Lyra 1500x500 white, 2 pcs", "2 sets of Aqua Duo white"),
    ],
)
def test_a_number_of_sets_is_the_quantity_of_the_valves(desks, lines):
    result = order(desks, *lines)
    assert [(i.name, i.qty) for i in result.card.items] == [("Lyra", 2), ("Aqua Duo", 2)]
    assert result.draft_html, result.blocked


def test_a_number_of_sets_is_not_the_quantity_of_the_radiator(desks):
    result = order(desks, "Lyra 1500x500 white, 2 valve sets")
    assert [(i.name, i.qty) for i in result.card.items] == [("Lyra", 1)]
    assert not result.draft_html
