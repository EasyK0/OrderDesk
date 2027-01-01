from datetime import date
from pathlib import Path

import pytest

from orderdesk.app import create_app
from orderdesk.desk import Desk
from orderdesk.extract import load_catalog
from orderdesk.mailgen import OrderCases
from orderdesk.sales import NotReady, SalesBook
from orderdesk.snippets import load_shop
from orderdesk.triage import load_rules

DEMO = Path(__file__).parent.parent / "data" / "demo"
PL = Path(__file__).parent.parent / "data" / "demo-pl"
ORDER = """Nowe zamówienie nr 18802
1. Grzejnik Orion 1200x500 biały, podłączenie dolne SX - 1 szt.
2. Zestaw zaworów Aqua Trio, biały - 1 szt.
Sposób płatności: za pobraniem
Suma: 1 179,99 zł"""


@pytest.fixture()
def desk():
    return Desk(load_shop(DEMO), load_rules(DEMO), load_catalog(DEMO))


def enter(book, desk, text, **kw):
    card = desk.process(text).card
    return book.create(text, card, desk.shop, desk.reader.catalog, **kw)


def test_order_becomes_a_priced_document(desk):
    book = SalesBook(":memory:")
    doc = enter(book, desk, ORDER, today=date(2026, 11, 17))
    assert doc.number == "SO 0001/2026"
    assert [(ln.description, ln.qty, ln.unit_price) for ln in doc.lines] == [
        ("Orion 1200x500 White sx", 1, 809.99),
        ("Aqua Trio All-in-One valve set White", 1, 370.0),
    ]
    assert doc.total == 1179.99 and doc.warnings == []


def test_same_order_is_never_entered_twice(desk):
    book = SalesBook(":memory:")
    first = enter(book, desk, ORDER)
    again = enter(book, desk, ORDER.replace("Suma", "Razem"))  # same order number, slightly different text
    assert again.existing and again.number == first.number
    assert len(book.list()) == 1


def test_numbers_count_up(desk):
    book = SalesBook(":memory:")
    cases = OrderCases(3)
    numbers = []
    while len(numbers) < 5:
        case = cases.make("ok")
        result = desk.process(case.text)
        if result.card and not result.card.missing:
            numbers.append(book.create(case.text, result.card, desk.shop, desk.reader.catalog).number)
    assert numbers == [f"SO {i:04d}/{date.today().year}" for i in range(1, 6)]


def test_card_with_problems_is_refused(desk):
    book = SalesBook(":memory:")
    text = "Zamawiam Cirrus 1140x500 chrom, SX, zawory Aqua Duo chrom, płatność przelewy24."
    with pytest.raises(NotReady):
        enter(book, desk, text)
    assert book.list() == []


def test_a_size_outside_the_range_cannot_be_entered(desk):
    book = SalesBook(":memory:")
    with pytest.raises(NotReady):
        enter(book, desk, ORDER.replace("1200x500", "2999x2999").replace("Suma: 1 179,99 zł", ""))
    assert book.list() == []


def test_price_difference_is_flagged(desk):
    doc = enter(SalesBook(":memory:"), desk, ORDER.replace("1 179,99", "940,00"))
    assert doc.warnings and "940.00" in doc.warnings[0]


def test_colour_surcharge(desk):
    def doc(text):
        return SalesBook(":memory:").create(text, desk.reader.card(text), desk.shop, desk.reader.catalog)

    white = doc("Order number: 18001\nPolar 900x400 white, bottom 50 mm\nPayment method: bank transfer")
    black = doc("Order number: 18002\nPolar 900x400 black matt, bottom 50 mm\nPayment method: bank transfer")
    assert black.lines[0].unit_price > white.lines[0].unit_price


def test_polish_shop_uses_polish_names():
    desk = Desk(load_shop(PL), load_rules(PL), load_catalog(PL))
    doc = enter(
        SalesBook(":memory:"), desk, "Zamawiam Orion 1200x500 biały, dolne SX, Aqua Trio biały, przelew"
    )
    assert doc.lines[1].description == "Zestaw zaworów Aqua Trio Biały"


def test_sales_api(tmp_path, monkeypatch):
    monkeypatch.setenv("ORDERDESK_DB", str(tmp_path / "sales.sqlite"))
    client = create_app(load_shop(DEMO)).test_client()
    ok = client.post("/api/sales", json={"message": ORDER})
    assert ok.status_code == 200 and ok.get_json()["number"].startswith("SO 0001/")
    assert client.post("/api/sales", json={"message": ORDER}).get_json()["existing"] is True
    assert client.post("/api/sales", json={"message": "Proszę o fakturę."}).status_code == 409
    assert client.post("/api/sales", json={"message": "Zamawiam Vega 1800x600, przelew"}).status_code == 409
    assert len(client.get("/api/sales").get_json()["documents"]) == 1


def test_generator_price_list_copy_matches_the_catalogue():
    from orderdesk import mailgen

    cat = load_catalog(DEMO)["pricing"]["radiators"]
    assert {m: (p["base"], p["per_m2"]) for m, p in cat.items()} == mailgen.PRICING


def test_generated_clean_orders_match_the_price_list(desk):
    book, cases, checked = SalesBook(":memory:"), OrderCases(9), 0
    for _ in range(200):
        case = cases.make("ok")
        result = desk.process(case.text)
        if not result.draft_text or not result.card:
            continue
        doc = book.create(case.text, result.card, desk.shop, desk.reader.catalog)
        if not doc.existing:
            assert doc.warnings == [], case.text
            checked += 1
    assert checked > 100


def test_generator_valve_prices_match_the_snippets():
    from orderdesk import mailgen

    shop, cat = load_shop(DEMO), load_catalog(DEMO)
    for name, prices in mailgen.VALVE_PRICES.items():
        snippet = shop.snippets[cat["valves"][name]["command"]]
        assert {c: int(snippet.price_for(c)) for c in snippet.colours} == prices


def test_desk_stops_a_second_order_email_for_a_resent_order():
    book = SalesBook(":memory:")
    desk = Desk(load_shop(DEMO), load_rules(DEMO), load_catalog(DEMO), book=book)
    first = desk.process(ORDER)
    assert first.draft_text
    book.create(ORDER, first.card, desk.shop, desk.reader.catalog)
    again = desk.process(ORDER.replace("Suma", "Razem"))
    assert again.draft_text == "" and again.blocked[0].startswith("Already entered as SO 0001/")


def test_simulation_counts_resent_orders():
    from orderdesk.simulate import simulate

    report = simulate(Desk(load_shop(DEMO), load_rules(DEMO), load_catalog(DEMO)), seed=2, n=400)
    assert report.resent and report.duplicates_stopped >= report.resent
    assert report.wrong_drafts == 0


def test_double_click_enters_the_order_once(desk):
    from concurrent.futures import ThreadPoolExecutor

    book = SalesBook(":memory:")
    card = desk.process(ORDER).card
    with ThreadPoolExecutor(8) as pool:
        docs = list(pool.map(lambda _: book.create(ORDER, card, desk.shop, desk.reader.catalog), range(8)))
    assert {d.number for d in docs} == {"SO 0001/" + docs[0].created[:4]}
    assert len(book.list()) == 1


def test_reading_from_several_threads_at_once(desk):
    from concurrent.futures import ThreadPoolExecutor

    book = SalesBook(":memory:")
    enter(book, desk, ORDER)
    card = desk.process(ORDER).card

    def read(_):
        return [
            (book.find(ORDER, card).number, len(book.list()), len(book.unpaid(["cod"], 0))) for _ in range(60)
        ]

    with ThreadPoolExecutor(8) as pool:
        answers = [a for part in pool.map(read, range(8)) for a in part]
    assert len(answers) == 480 and len(set(answers)) == 1


def test_number_after_a_removed_document_is_not_reused(desk):
    book = SalesBook(":memory:")
    first = enter(book, desk, ORDER, today=date(2026, 11, 17))
    second = enter(book, desk, ORDER.replace("18802", "18803"), today=date(2026, 11, 17))
    book.db.execute("DELETE FROM documents WHERE number = ?", (first.number,))
    third = enter(book, desk, ORDER.replace("18802", "18804"), today=date(2026, 11, 17))
    assert (second.number, third.number) == ("SO 0002/2026", "SO 0003/2026")
