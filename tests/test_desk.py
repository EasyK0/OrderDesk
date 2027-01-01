from pathlib import Path

import pytest

from orderdesk.app import create_app
from orderdesk.desk import Desk, demo_inbox
from orderdesk.extract import load_catalog
from orderdesk.mailgen import Generator, OrderCases
from orderdesk.snippets import load_shop
from orderdesk.triage import load_rules

DEMO = Path(__file__).parent.parent / "data" / "demo"


@pytest.fixture(scope="module")
def desk():
    return Desk(load_shop(DEMO), load_rules(DEMO), load_catalog(DEMO))


def test_clean_order_gets_a_draft(desk):
    r = desk.process("Order number: 17310\n1 x Vega radiator 1140x500, white matt, side connection\n"
                     "Payment method: Cash on delivery\nTotal: 812.00 PLN")  # fmt: skip
    assert r.commands == ["cod", "2-4 days"]
    assert "2-4 days" in r.draft_text
    assert not r.blocked


def test_order_with_a_problem_gets_no_draft(desk):
    r = desk.process("Zamawiam Cirrus 1140x500 chrom, SX, zawory Aqua Duo chrom, płatność przelewy24.")
    assert r.draft_text == ""
    assert any("does not fit" in b for b in r.blocked)


@pytest.mark.parametrize(
    "text",
    [
        "Order number: 17310\n1 x Vega radiator 2999x2999, white, side connection\n"
        "Payment method: Cash on delivery",
        "How much is the Vega 2999x2999 in white?",
    ],
)
def test_a_size_outside_the_range_gets_no_draft(desk, text):
    r = desk.process(text)
    assert r.draft_text == ""
    assert "Vega 2999x2999 is outside the size range (height 400-2200 mm, width 150-1000 mm)." in r.blocked


@pytest.mark.parametrize("text", ["Dear Sir, we offer SEO and backlinks: http://a.example http://b.example http://c.example",
                                  "asdf qwer"])  # fmt: skip
def test_spam_and_noise_get_no_draft(desk, text):
    r = desk.process(text)
    assert r.draft_text == "" and r.blocked


def test_whole_simulated_inbox_never_drafts_a_wrong_reply(desk):
    gen, cases = Generator(11), OrderCases(11)
    for _ in range(300):
        mail = gen.any()
        r = desk.process(mail.text)
        if mail.category in ("spam", "unclear"):
            assert not r.draft_text, mail.text
        if r.commands and mail.category not in ("order", "order_request"):
            assert r.commands == mail.commands, mail.text
    for _ in range(300):
        case = cases.make()
        r = desk.process(case.text)
        assert not r.commands or r.commands == case.expect_commands, case.text


def test_demo_inbox_bodies_have_no_test_headers():
    rows = demo_inbox(DEMO)
    assert rows and all(not r["text"].startswith("expect:") for r in rows)


def test_inbox_api():
    client = create_app(load_shop(DEMO)).test_client()
    rows = client.get("/api/inbox?seed=3&n=10").get_json()["messages"]
    assert len(rows) == len(demo_inbox(DEMO)) + 10
    assert {"id", "text", "category", "ready", "flags"} <= set(rows[0])
    assert client.get("/api/inbox?seed=3&n=10").get_json()["messages"] == rows  # same seed, same inbox
    assert len(client.get("/api/inbox?n=100000").get_json()["messages"]) <= len(rows) + 200
    assert client.get("/inbox").status_code == 200


def test_process_api():
    client = create_app(load_shop(DEMO)).test_client()
    data = client.post(
        "/api/process", json={"message": "Hello, I confirm the order. Everything is correct."}
    ).get_json()
    assert data["triage"]["category"] == "confirmation"
    assert data["commands"] == ["confirmed"] and data["draft_html"]
    assert client.post("/api/process", json={}).get_json()["draft_html"] == ""


def test_desk_offers_valves_and_adds_the_ask_line(desk):
    r = desk.process(
        "Dzień dobry, chciałbym zamówić Polar 900x400 biały, dolne 50 mm. Płatność przelewem. Razem 700 zł."
    )
    assert r.commands == ["transfer", "5-7 weeks"]
    assert r.offer_line == "transfer duo white 5-7 weeks"
    assert "phone number" in r.ask and r.ask in r.draft_text


def test_change_request_is_summarised(desk):
    r = desk.process("Proszę zmienić kolor w zamówieniu 16200 na biały mat.")
    assert r.change == {"order_no": "16200", "summary": ["colour: White Matt"]}
    assert r.draft_text == ""


def test_fittings_are_not_asked_twice(desk):
    r = desk.process(
        "Order number: 17311\n1 x Orion radiator 1200x500, white, bottom SX\n"
        "1 x Aqua Trio valve set, white\nPayment method: Bank transfer\nTotal: 900.00 PLN"
    )
    assert r.commands == ["transfer", "trio", "white", "2-4 days"]
    assert "PEX-AL" not in r.ask and "What are your pipes made of" in r.draft_text


ROUND9 = __import__("tomllib").loads(
    (Path(__file__).parent / "data" / "desk_round9.toml").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("case", ROUND9["case"], ids=[c["id"] for c in ROUND9["case"]])
def test_round9_held_out_pipeline(desk, case):
    r = desk.process(case["text"])
    assert r.triage.category in case["category"]
    assert bool(r.draft_text) == case["draft"]
    if case["draft"]:
        assert r.commands == case["commands"]
    codes = (r.card.codes + [f"missing {m.split(': ')[-1]}" for m in r.card.missing]) if r.card else []
    assert all(f in codes for f in case.get("flags", []))


ROUND12 = __import__("tomllib").loads(
    (Path(__file__).parent / "data" / "desk_round12.toml").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("case", ROUND12["case"], ids=[c["id"] for c in ROUND12["case"]])
def test_round12_held_out_pipeline(desk, case):
    r = desk.process(case["text"])
    assert r.triage.category in case["category"]
    assert bool(r.draft_text) == case["draft"]
    if case["draft"]:
        assert r.commands == case["commands"]
    codes = (r.card.codes + [f"missing {m.split(': ')[-1]}" for m in r.card.missing]) if r.card else []
    assert all(f in codes for f in case.get("flags", []))
    assert all(any(x in f for f in r.facts) for x in case.get("facts", []))


ROUND13 = __import__("tomllib").loads(
    (Path(__file__).parent / "data" / "desk_round13.toml").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("case", ROUND13["case"], ids=[c["id"] for c in ROUND13["case"]])
def test_round13_held_out_pipeline(desk, case):
    test_round12_held_out_pipeline(desk, case)


def test_short_note_above_forward_scores_the_forwarded_body():
    from orderdesk.triage import strip_quoted

    text = (
        "Ewa, odpowiesz?\n\n---------- Forwarded message ---------\n"
        "From: A <a@x.example>\nSubject: X\nCzy Lyra jest?"
    )
    assert strip_quoted(text) == ("Czy Lyra jest?", True)
    long_note = (
        " ".join(["słowo"] * 20) + "\n---------- Forwarded message ---------\nFrom: A\nSubject: X\nTreść"
    )
    assert strip_quoted(long_note)[0].startswith("słowo")


def test_customer_note_stops_the_draft(desk):
    r = desk.process(
        "Nowe zamówienie nr 18320\n1. Grzejnik Nova 780x500 biały, podłączenie boczne - 1 szt.\n"
        "Sposób płatności: przelew tradycyjny\nUwagi klienta: proszę o dostawę po 20.11"
    )
    assert r.draft_text == "" and r.card.codes == ["customer_note"]
    empty = desk.process(
        "Nowe zamówienie nr 18321\n1. Grzejnik Nova 780x500 biały, podłączenie boczne - 1 szt.\n"
        "Sposób płatności: przelew tradycyjny\nUwagi klienta: brak"
    )
    assert empty.draft_text
