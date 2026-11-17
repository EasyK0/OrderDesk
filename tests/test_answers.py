import tomllib
from pathlib import Path

import pytest

from orderdesk import mailgen
from orderdesk.answers import facts
from orderdesk.extract import Reader, load_catalog
from orderdesk.snippets import load_shop

DEMO = Path(__file__).parent.parent / "data" / "demo"


@pytest.fixture(scope="module")
def reader():
    rules = tomllib.loads((DEMO / "triage.toml").read_text(encoding="utf-8"))
    return Reader(load_shop(DEMO), load_catalog(DEMO), rules)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Czy Vega 1800x600 biały jest od ręki?", "Vega in White is in stock: 2-4 days."),
        ("Is the Polar 900x400 available in chrome?", "Polar in Chrome is made to order: about 5-7 weeks."),
        ("Hej, a ten Nova w antracycie to jest od ręki?", "Nova in Anthracite is made to order: about 5-7 weeks."),
        ("Czy Sigma może być na wodę? Czy jest elektryczny?", "Sigma is electric only."),
        ("Can the Fjord work as a fully electric radiator?", "Fjord is also made as a fully electric version."),
        ("Jakie podłączenie ma Atlas?", "Atlas is made with a side or bottom 50 mm connection."),
        ("Which valves fit a bottom 50 mm connection?", "For a bottom 50 mm connection: Aqua Duo (`duo`) or Lumo Angle (`lumoangle`)."),
        ("Jakie zawory pasują? Rurki są 5 cm od siebie.", "For a bottom 50 mm connection: Aqua Duo (`duo`) or Lumo Angle (`lumoangle`)."),
        ("Jakie zawory do Nova?", "No valve set in the catalogue fits a side connection."),
    ],
)  # fmt: skip
def test_fact(reader, text, expected):
    assert expected in facts(text, reader)


def test_no_facts_without_a_named_product(reader):
    assert facts("Do you ship to Germany?", reader) == []
    assert facts("Proszę o telefon.", reader) == []


def test_valves_without_connection_say_to_ask(reader):
    assert any("not known" in f for f in facts("Which valves should I buy?", reader))


def test_quoted_text_is_ignored(reader):
    text = "Is it in stock?\n\nOn Mon, 13 Oct 2026, Northwind Radiators wrote:\n> Vega 1800x600 white"
    assert facts(text, reader) == []


def test_generated_stock_questions_match_the_catalogue(reader):
    gen, checked = mailgen.Generator(21), 0
    for _ in range(1500):
        mail = gen.question()
        p = mail.facts
        for fact in facts(mail.text, reader):
            if fact.startswith(f"{p['model']} in {p['colour']} is in stock"):
                assert p["colour"] in mailgen.IN_STOCK.get(p["model"], [])
                checked += 1
            elif fact.startswith(f"{p['model']} in {p['colour']} is made to order"):
                assert p["colour"] not in mailgen.IN_STOCK.get(p["model"], [])
                checked += 1
    assert checked > 50
