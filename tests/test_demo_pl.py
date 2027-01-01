"""The Polish demo shop runs on the same code with other data."""

from pathlib import Path

import pytest

from orderdesk.composer import compose
from orderdesk.desk import Desk, demo_inbox
from orderdesk.extract import load_catalog
from orderdesk.render import to_text
from orderdesk.snippets import load_shop, validate
from orderdesk.triage import load_rules

PL = Path(__file__).parent.parent / "data" / "demo-pl"


@pytest.fixture(scope="module")
def shop():
    return load_shop(PL)


@pytest.fixture(scope="module")
def desk(shop):
    return Desk(shop, load_rules(PL), load_catalog(PL))


def test_polish_shop_is_valid(shop):
    assert validate(shop) == []


@pytest.mark.parametrize(
    "span, unit, expected",
    [
        ("1", "tydz", "1 tydzień"),
        ("2-4", "tyg", "2-4 tygodnie"),
        ("5-7", "tyg.", "5-7 tygodni"),
        ("12", "tyg", "12 tygodni"),
        ("22", "tyg", "22 tygodnie"),
        ("1", "dzien", "1 dzień"),
        ("2-4", "dni", "2-4 dni"),
    ],
)
def test_polish_lead_times(shop, span, unit, expected):
    assert expected in to_text(compose(f"przelew {span} {unit}", shop))


def test_polish_valve_prices(shop):
    text = to_text(compose("przelew duo czarny mat 3-5 tyg", shop))
    assert "Zestaw zaworów Aqua Duo Czarny mat - 499 PLN za zestaw" in text
    assert "3-5 tygodni" in text


@pytest.mark.parametrize("row", demo_inbox(PL), ids=lambda r: r["id"])
def test_polish_inbox_is_sorted(desk, row):
    expect = (
        (PL / "inbox" / f"{row['id']}.txt")
        .read_text(encoding="utf-8")
        .split("\n")[0]
        .removeprefix("expect: ")
    )
    assert desk.process(row["text"]).triage.category == expect


def test_polish_order_gets_polish_draft(desk):
    rows = {r["id"]: r["text"] for r in demo_inbox(PL)}
    r = desk.process(rows["zamowienie-przelew"])
    assert r.commands == ["przelew", "2-4 dni"]
    assert "Prosimy liczyć około 2-4 dni na realizację zamówienia." in r.draft_text
    assert r.offer_line == ""  # side connection: no valve set fits


def test_polish_wrong_valve_is_caught(desk):
    rows = {r["id"]: r["text"] for r in demo_inbox(PL)}
    r = desk.process(rows["zamowienie-zly-zawor"])
    assert r.card.codes == ["valve_fit"] and r.draft_text == ""


def test_polish_email_order_asks_in_polish(desk):
    rows = {r["id"]: r["text"] for r in demo_inbox(PL)}
    r = desk.process(rows["zamowienie-mailem"])
    assert [(i.name, i.colour, i.connection, i.qty) for i in r.card.radiators] == [
        ("Polar", "Czarny mat", "bottom50", 2)
    ]
    assert r.commands == ["pobranie", "5-7 tygodni"] or r.commands == ["pobranie", "5-7 tyg."]
    assert r.ask.startswith("W odpowiedzi prosimy podać: numer telefonu dla kuriera oraz adres dostawy")
    assert r.offer_line.startswith("pobranie duo czarny mat")


def test_polish_confirmation_draft(desk):
    r = desk.process("Dzień dobry, potwierdzam zamówienie. Pozdrawiam")
    assert r.commands == ["potwierdzone"] and "potwierdzenie do nas dotarło" in r.draft_text


def test_polish_panel_inbox(shop, monkeypatch):
    from orderdesk.app import create_app

    monkeypatch.setenv("ORDERDESK_DATA", str(PL))
    client = create_app(shop).test_client()
    rows = client.get("/api/inbox?n=20").get_json()["messages"]
    assert len(rows) == len(demo_inbox(PL))
    assert any(r["ready"] for r in rows)
