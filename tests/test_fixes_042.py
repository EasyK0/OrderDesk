"""Fixes of 0.4.2: nothing is booked, drafted, priced or deleted on a guess."""

import shutil
from pathlib import Path

import pytest

from orderdesk.app import create_app
from orderdesk.composer import parse_request
from orderdesk.desk import Desk
from orderdesk.extract import load_catalog
from orderdesk.library import LibraryError, remove_snippet
from orderdesk.sales import SalesBook
from orderdesk.snippets import load_shop
from orderdesk.triage import classify, load_rules

DEMO = Path(__file__).parent.parent / "data" / "demo"
PL = Path(__file__).parent.parent / "data" / "demo-pl"
ORDER = (
    "New order no. 18400\n1. Vega 1800x600 white, side connection - 1 pcs\nPayment method: bank transfer\n"
    "Phone: 600 123 456\nShipping address: Test 1, 00-950 Testowo"
)


def make(root=DEMO, book=None):
    return Desk(load_shop(root), load_rules(root), load_catalog(root), book=book)


@pytest.fixture(scope="module")
def desk():
    return make()


@pytest.fixture
def booked():
    """A desk with order 18400 entered, and its total."""
    book = SalesBook(":memory:")
    desk = make(book=book)
    doc = book.create(ORDER, desk.process(ORDER).card, desk.shop, desk.reader.catalog)
    return desk, doc.total


def is_paid(desk):
    return desk.book.db.execute("SELECT paid_on FROM documents").fetchone()[0] is not None


# -- payments ----------------------------------------------------------------------------
@pytest.mark.parametrize("amount", ["{t:.2f} PLN", "PLN {t:.2f}", "{t:,.2f} zł", "{t:.2f} złotych"])
def test_a_payment_with_the_right_amount_is_booked(booked, amount):
    desk, total = booked
    r = desk.process("Proof of payment for order 18400: " + amount.format(t=total))
    assert is_paid(desk) and r.draft_text and not r.blocked


@pytest.mark.parametrize(
    "text",
    [
        "Proof of payment for order 18400.",  # no amount to check
        "Proof of payment for order 18400: {t:.2f} EUR",
        "Proof of payment for order 18400: 1,00.00 PLN",
        "Proof of payment for order 18400: I paid 100.00 PLN of the {t:.2f} PLN",
        "Proof of payment for order 18400: 2,500.00 PLN",
        "Nie zapłaciłem jeszcze za zamówienie 18400, kwota {t:.2f} zł.",
    ],
)
def test_an_unclear_payment_is_left_to_a_person(booked, text):
    desk, total = booked
    r = desk.process(text.format(t=total))
    assert not is_paid(desk) and r.draft_text == "" and r.blocked


# -- "I do not confirm" --------------------------------------------------------------------
@pytest.mark.parametrize(
    "root, text",
    [
        (DEMO, "I do not confirm the order 18400."),
        (DEMO, "I can't confirm the order yet."),
        (DEMO, "I can’t confirm the order yet."),
        (PL, "Nie potwierdzam zamówienia, proszę poczekać."),
        (PL, "Nie wszystko się zgadza w zamówieniu."),
    ],
)
def test_a_refusal_is_not_a_confirmation(root, text):
    assert make(root).process(text).draft_text == ""


@pytest.mark.parametrize(
    "text", ["Nie mam uwag, potwierdzam zamówienie.", "No changes.\nI confirm the order."]
)
def test_a_no_in_another_clause_does_not_matter(text):
    assert classify(text, load_shop(DEMO), load_rules(DEMO)).commands == ["confirmed"]


# -- quotes ----------------------------------------------------------------------------------
def test_a_quote_for_two_sizes_of_one_model_names_both(desk):
    r = desk.process("Please send a quote:\nVega 1800x600 white, side\nVega 800x500 white, side")
    assert "Vega 1800x600" in r.draft_text and "Vega 800x500" in r.draft_text


# -- reading the order -----------------------------------------------------------------------
@pytest.mark.parametrize(
    "text, qty",
    [
        ("2 Vega radiators 1800x600 white", [2]),
        ("two Vega radiators 1800x600 white", [2]),
        ("Vega 1800x600 white, 2 pieces", [2]),
        ("dwa grzejniki Vega 1800x600 białe", [2]),
        ("2 białe grzejniki Vega 1800x600", [2]),
        ("Vega 1800x600 white x 3", [3]),
        ("Vega 180 x 60 cm white", [1]),
        ("Vega 1800 x 600 white", [1]),
        ("1. Vega 1800x600 white", [1]),
        ("in 2 weeks a Vega 1800x600 white", [1]),
        ("Vega 1800x600 white and 2 Orion 1800x600 white", [1, 2]),
        ("Vega 1800x600 biały oraz 2 zestawy Aqua Duo biały", [1, 2]),
        ("Vega 1800x600 biały i 2 zawory", [1]),
    ],
)
def test_quantity(desk, text, qty):
    assert [i.qty for i in desk.reader.read(text).items] == qty


@pytest.mark.parametrize(
    "text, order_no",
    [
        ("I would like to order 1800x600 Vega", None),
        ("order 1800 x 600 Vega", None),
        ("Order 18420/2026", "18420"),
    ],
)
def test_a_size_is_not_an_order_number(desk, text, order_no):
    assert desk.reader.read(text).order_no == order_no


@pytest.mark.parametrize(
    "text, total",
    [("1,458.99 PLN", 1458.99), ("1.458,99 zł", 1458.99), ("1 458,99 zł", 1458.99), ("1458.99 PLN", 1458.99),
     ("1,200 PLN", 1200), ("12,50 zł", 12.5), ("1,234,567.00 PLN", 1234567)],
)  # fmt: skip
def test_amounts_are_read_the_same_everywhere(desk, text, total):
    assert desk.reader.read("Total: " + text).total == total
    assert desk.reader.read("I will pay " + text).total == total
    assert parse_request("transfer " + text, desk.shop).amount == total


# -- the panel --------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["transfer", "contact", "confirmed", "quote", "duo", "valves", "nopayment"])
def test_a_snippet_in_use_cannot_be_deleted(name):
    desk = make()
    with pytest.raises(LibraryError, match="is used"):
        remove_snippet(desk.shop, name, rules=desk.rules, catalog=desk.reader.catalog)


@pytest.fixture
def client(tmp_path, monkeypatch):
    shutil.copytree(DEMO, tmp_path / "shop")
    monkeypatch.setenv("ORDERDESK_DATA", str(tmp_path / "shop"))
    monkeypatch.setenv("ORDERDESK_DB", ":memory:")
    return create_app().test_client()


def test_the_panel_refuses_to_delete_a_snippet_in_use(client):
    assert client.delete("/api/snippets/transfer").status_code == 400


@pytest.mark.parametrize("at", ["2027-12-30T10:00", "2027-12-30T10:00Z", "2027-12-30T10:00%2B01:00"])
def test_reminders_take_a_time_with_or_without_a_zone(client, at):
    assert client.post("/api/sales", json={"message": ORDER}).status_code == 200
    answer = client.get(f"/api/reminders?at={at}")
    assert answer.status_code == 200 and len(answer.get_json()["orders"]) == 1


def test_the_inbox_shows_the_warnings_of_a_draft(client):
    assert "d.warnings.forEach" in client.get("/inbox").get_data(as_text=True)


def test_deleting_a_snippet_asks_first(client):
    assert "if (!confirm(" in client.get("/static/library.js").get_data(as_text=True)
