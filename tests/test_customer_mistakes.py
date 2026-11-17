"""Mistakes customers make, and the cases the order desk has to chase.

Each one must stop the draft (or never get one) and tell the operator what is
wrong in a plain sentence.
"""

import tomllib
from datetime import datetime
from pathlib import Path

import pytest

from orderdesk.app import create_app
from orderdesk.desk import Desk
from orderdesk.extract import load_catalog
from orderdesk.sales import SalesBook
from orderdesk.snippets import load_shop
from orderdesk.triage import load_rules, strip_quoted

DEMO = Path(__file__).parent.parent / "data" / "demo"
PL = Path(__file__).parent.parent / "data" / "demo-pl"
ROUND14 = tomllib.loads((Path(__file__).parent / "data" / "desk_round14.toml").read_text(encoding="utf-8"))
TRANSFER_ORDER = """New order no. 18400
1. Radiator Nova 780x500 White, side connection - 1 pc.
Payment method: bank transfer"""


def make_desk(root=DEMO, book=None):
    return Desk(load_shop(root), load_rules(root), load_catalog(root), book=book)


@pytest.fixture(scope="module")
def desk():
    return make_desk()


@pytest.mark.parametrize("case", ROUND14["case"], ids=[c["id"] for c in ROUND14["case"]])
def test_round14_customer_mistakes(desk, case):
    r = desk.process(case["text"])
    assert r.triage.category in case["category"]
    assert bool(r.draft_text) == case["draft"]
    if case["draft"]:
        assert r.commands == case["commands"]
    codes = (r.card.codes + [f"missing {m.split(': ')[-1]}" for m in r.card.missing]) if r.card else []
    assert all(f in codes for f in case.get("flags", [])), codes
    assert all(any(x in f for f in r.facts) for x in case.get("facts", [])), r.facts


# -- contact details ------------------------------------------------------------
@pytest.mark.parametrize(
    ("phone", "flagged"),
    [
        ("600 123 456", False),
        ("+48 600 123 456", False),
        ("0048600123456", False),
        ("600-123-456", False),
        ("600 12 345", True),
        ("600 123 4567", True),
        ("+48 600 12 345", True),
    ],
)
def test_phone_digits(desk, phone, flagged):
    card = desk.reader.card(TRANSFER_ORDER + f"\nPhone: {phone}")
    assert ("phone" in card.codes) == flagged


@pytest.mark.parametrize(
    ("email", "flagged"),
    [
        ("anna@gmail.com", False),
        ("anna@company.example", False),
        ("anna@gmial.com", True),
        ("anna@gmail.cm", True),
        ("anna@wp.p", True),
        ("anna@onet.pll", True),
        ("anna@intreia.pl", True),
    ],
)
def test_mistyped_mail_provider(desk, email, flagged):
    card = desk.reader.card(TRANSFER_ORDER + f"\nE-mail: {email}")
    assert ("email" in card.codes) == flagged


def test_bounce_names_the_address_and_a_likely_fix(desk):
    r = desk.process("Mail Delivery Subsystem\nAddress not found: piotr.test@gmial.com")
    assert r.triage.category == "bounce" and not r.draft_text
    assert r.facts == ["Returned: `piotr.test@gmial.com` (probably `piotr.test@gmail.com`)"]


def test_bounce_quoting_our_order_email_is_still_a_bounce(desk):
    text = (
        "Delivery Status Notification (Failure)\nYour message wasn't delivered to ewa@exmaple.com.\n\n"
        "----- Original message -----\nFrom: orders@northwind-radiators.example\n"
        "Subject: Your order 18400\nThank you for your order. Please pay by bank transfer."
    )
    assert desk.process(text).triage.category == "bounce"


def test_postcode_format(desk):
    base = "I'd like to order a Nova 780x500 white, side, bank transfer. Phone 600 123 456.\nAddress: "
    assert "postcode" in desk.reader.card(base + "Test St 1, 00-95 Testville").codes
    assert "postcode" in desk.reader.card(base + "Test St 1, 00950 Testville").codes
    assert "postcode" not in desk.reader.card(base + "Test St 1, 00-950 Testville").codes


# -- the order itself -----------------------------------------------------------
def test_unusual_quantity_and_zero(desk):
    assert "quantity" in desk.reader.card(TRANSFER_ORDER.replace("1 pc.", "12 pcs.")).codes
    assert "quantity" in desk.reader.card(TRANSFER_ORDER.replace("1 pc.", "0 pcs.")).codes
    assert "quantity" not in desk.reader.card(TRANSFER_ORDER.replace("1 pc.", "3 pcs.")).codes


def test_size_with_spaces_is_not_a_quantity(desk):
    card = desk.reader.card(TRANSFER_ORDER.replace("780x500", "1200 x 500"))
    assert card.items[0].qty == 1 and "quantity" not in card.codes


def test_two_colours_for_one_radiator(desk):
    card = desk.reader.card(TRANSFER_ORDER.replace("White", "White, or maybe black matt"))
    assert card.codes == ["colour_conflict"]
    # One colour written in two words is one colour.
    assert desk.reader.card(TRANSFER_ORDER.replace("White", "biały mat")).codes == []


def test_mistyped_finish_asks_for_the_colour(desk):
    card = desk.reader.card(TRANSFER_ORDER.replace("White", "white mtat"))
    assert "Nova: colour" in card.missing


def test_two_payment_methods(desk):
    card = desk.reader.card(
        "I'd like a Nova 780x500 white, side. I'll pay by bank transfer or cash on delivery. Tel 600 123 456"
    )
    assert "payment_conflict" in card.codes


# -- heaters -----------------------------------------------------------------------
HEATER_ORDER = """New order no. 18600
1. Radiator Sigma 800x500 White, electric - 1 pc.
2. Heating element {power} - 1 pc.
Payment method: bank transfer"""


@pytest.mark.parametrize(
    ("power", "code"),
    [("400 W", None), ("0,4 kW", None), ("1200 W", "heater_power"), ("1000W", "heater_power"),
     ("700 W", "heater_power"), ("200 W", "heater_power")],
)  # fmt: skip
def test_heater_power_against_radiator_size(desk, power, code):
    card = desk.reader.card(HEATER_ORDER.format(power=power))
    assert card.heaters and set(card.codes) == ({code} if code else set())


def test_heater_message_suggests_a_power(desk):
    card = desk.reader.card(HEATER_ORDER.format(power="1200 W"))
    assert "too strong" in card.issues[0] and "Suggest 400 W" in card.issues[0]


def test_heater_needs_an_electric_radiator(desk):
    card = desk.reader.card(HEATER_ORDER.replace("Sigma 800x500 White, electric", "Nova 780x500 White, side"))
    assert "heater_radiator" in card.codes


def test_heater_without_power_is_asked_for(desk):
    r = desk.process(HEATER_ORDER.replace("{power}", "").replace(" - 1 pc.\nPayment", "- 1 pc.\nPayment"))
    assert "heater: power" in r.card.missing and "heater power" in r.ask


def test_heater_is_priced_in_the_sales_system(desk):
    book = SalesBook(":memory:")
    text = HEATER_ORDER.format(power="400 W")
    doc = book.create(text, desk.process(text).card, desk.shop, desk.reader.catalog)
    assert [ln.description for ln in doc.lines][-1] == "Heater 400 W" and doc.lines[-1].unit_price == 299


# -- quotes ------------------------------------------------------------------------
def test_quote_is_priced_from_the_price_list(desk):
    r = desk.process("What is the price of the Vega 1800x600 in black matt?")
    assert r.commands == ["quote", "quote-end"]
    # 350 + 900 * 1.08 m2 = 1322, +15% for a non-standard colour, rounded to ...9.99
    assert "Vega 1800x600, black matt: 1,519.99 PLN" in r.draft_text


def test_quote_with_an_extra_question_goes_to_a_person(desk):
    r = desk.process("How much is a Nova 780x500 white? And can I pay on delivery?")
    assert not r.draft_text


def test_polish_quote_draft():
    r = make_desk(PL).process("Proszę o wycenę: Nova 780x500, kolor biały.")
    assert r.commands == ["wycena", "wycena-koniec"]
    assert "Nova 780x500, biały: 519,99 zł brutto/szt., czas realizacji 2-4 dni" in r.draft_text


# -- payments and reminders ---------------------------------------------------------
def entered(book, desk, text=TRANSFER_ORDER, at=datetime(2026, 11, 5, 14, 30)):
    return book.create(text, desk.process(text).card, desk.shop, desk.reader.catalog, now=at)


def test_unpaid_transfer_gets_a_reminder_after_24_hours():
    book = SalesBook(":memory:")
    desk = make_desk(book=book)
    entered(book, desk)
    # Ordered 5 Nov at 14:30: the next morning is too early, 24 hours later it is due.
    assert desk.reminders(datetime(2026, 11, 6, 9, 0)) == []
    assert desk.reminders(datetime(2026, 11, 6, 14, 29)) == []
    [row] = desk.reminders(datetime(2026, 11, 6, 14, 30))
    assert row["order_no"] == "18400" and row["hours"] == 24
    assert "Should we cancel the order?" in row["draft_text"]
    assert "Order number: 18400, amount: 519.99 PLN." in row["draft_text"]


def test_cash_on_delivery_needs_no_reminder():
    book = SalesBook(":memory:")
    desk = make_desk(book=book)
    entered(book, desk, TRANSFER_ORDER.replace("bank transfer", "cash on delivery"))
    assert desk.reminders(datetime(2026, 12, 1)) == []


def test_payment_email_books_the_payment():
    book = SalesBook(":memory:")
    desk = make_desk(book=book)
    entered(book, desk)
    r = desk.process("Hello, proof of payment for order 18400 attached, 519.99 PLN.")
    assert any("Payment booked" in f for f in r.facts)
    assert desk.reminders(datetime(2026, 12, 1)) == []


def test_wrong_amount_is_not_booked():
    book = SalesBook(":memory:")
    desk = make_desk(book=book)
    entered(book, desk)
    r = desk.process("Hello, proof of payment for order 18400 attached, 159.99 PLN.")
    assert not r.draft_text and "Paid 159.99, but order 18400" in r.blocked[0]
    assert len(desk.reminders(datetime(2026, 12, 1))) == 1


def test_payment_without_a_known_order_goes_to_a_person():
    book = SalesBook(":memory:")
    desk = make_desk(book=book)
    r = desk.process("Hello, proof of payment for order 99999 attached.")
    assert not r.draft_text and "99999" in r.facts[0]


def test_change_for_an_unknown_order_number():
    book = SalesBook(":memory:")
    desk = make_desk(book=book)
    entered(book, desk)
    r = desk.process("Please cancel my order 18401.")
    assert any("18401 is not in the sales system" in f for f in r.facts)
    r = desk.process("Please cancel my order 18400.")
    assert not any("not in the sales system" in f for f in r.facts)


def test_reminders_api(tmp_path, monkeypatch):
    monkeypatch.setenv("ORDERDESK_DB", str(tmp_path / "sales.sqlite"))
    client = create_app(load_shop(DEMO)).test_client()
    assert client.post("/api/sales", json={"message": TRANSFER_ORDER}).status_code == 200
    data = client.get("/api/reminders?at=2099-01-01T08:00").get_json()
    assert data["hours"] == 24 and data["orders"][0]["order_no"] == "18400"
    assert client.get("/api/reminders?at=yesterday").status_code == 400


def test_old_sales_book_gets_the_payment_column(tmp_path):
    import sqlite3

    path = tmp_path / "old.sqlite"
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE documents (id INTEGER PRIMARY KEY, number TEXT UNIQUE NOT NULL, created TEXT NOT NULL, "
        "order_no TEXT, message_hash TEXT UNIQUE NOT NULL, payment TEXT, total REAL NOT NULL, "
        "email_total REAL)"
    )
    db.commit()
    db.close()
    assert SalesBook(path).unpaid(["transfer"], 24) == []


# -- invoices ----------------------------------------------------------------------
@pytest.mark.parametrize(
    ("nip", "valid"),
    [("111-111-11-11", True), ("PL1111111111", True), ("123-456-78-90", False), ("111-111-11-1", False)],
)
def test_tax_number_check_digit(desk, nip, valid):
    r = desk.process(f"Please send an invoice for my order to Test Ltd, NIP {nip}.")
    assert r.triage.category == "invoice"
    assert any(("is valid" in f) == valid for f in r.facts if "NIP" in f), r.facts


def test_forwarded_note_is_unchanged():
    assert strip_quoted("plain")[0] == "plain"
