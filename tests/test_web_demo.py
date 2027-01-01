"""The browser demo: its glue code and the sample mails it promises answers for."""

import importlib.util
import json
import re
import tomllib
from pathlib import Path

import pytest

WEB = Path(__file__).parents[1] / "web-demo"
SHOPS = {"en": "demo", "pl": "demo-pl"}
SAMPLES = json.loads((WEB / "samples.json").read_text(encoding="utf-8"))
NO_REPLY = {"spam", "unclear", "waiting", "bounce"}
MAILS = [item["text"] for groups in SAMPLES.values() for group in groups for item in group["items"]] + [
    case["text"]
    for path in sorted((Path(__file__).parent / "data").glob("*.toml"))
    for case in tomllib.loads(path.read_text(encoding="utf-8"))["case"]
]
ENGLISH = re.compile(
    r"(?<!@)\b(?:the|is|are|not|for|of|and|or|with|from|made|missing|read|ask|check|customer|order|price|size|colour"
    r"|connection|side|bottom\w*|sx connection|electric|heater|valves?|power|quantity|product|address)\b",
    re.I,
)


@pytest.fixture
def demo():
    spec = importlib.util.spec_from_file_location("web_demo", WEB / "demo.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def outcome(result):
    if result["draft_html"]:
        return "draft"
    return "none" if result["triage"]["category"] in NO_REPLY else "person"


@pytest.mark.parametrize("lang", SHOPS)
def test_every_sample_does_what_its_label_says(demo, lang):
    shop, first = SHOPS[lang], SAMPLES[lang][0]["items"][0]
    wrong = []
    for group in SAMPLES[lang]:
        if group is SAMPLES[lang][-1]:  # the payments come after the first order was entered
            assert "error" not in json.loads(demo.enter(shop, first["text"]))
        for item in group["items"]:
            got = outcome(json.loads(demo.process(shop, item["text"])))
            if got != item["expect"]:
                wrong.append((item["name"], item["expect"], got))
    assert not wrong
    assert [doc["paid"] for doc in json.loads(demo.state())["docs"]] == [True]


def test_both_languages_have_the_same_samples():
    shape = {lang: [[i["expect"] for i in g["items"]] for g in groups] for lang, groups in SAMPLES.items()}
    assert shape["en"] == shape["pl"]


def test_a_payment_can_name_our_document_number(demo):
    first = SAMPLES["en"][0]["items"][0]
    doc = json.loads(demo.enter("demo", first["text"]))
    paid = f"Hello, proof of transfer attached for {doc['number']}, amount {doc['total']:.2f} PLN."
    assert outcome(json.loads(demo.process("demo", paid))) == "draft"
    assert json.loads(demo.state())["docs"][0]["paid"]


@pytest.mark.parametrize(("lang", "words"), [("en", "Already entered as"), ("pl", "Już wpisane jako")])
def test_the_sales_book_answers_in_the_language_of_the_shop(demo, lang, words):
    text = SAMPLES[lang][0]["items"][0]["text"]
    demo.enter(SHOPS[lang], text)
    assert json.loads(demo.enter(SHOPS[lang], text))["warnings"][0].startswith(words)


def test_an_unpaid_order_gets_a_reminder_after_a_day(demo):
    demo.enter("demo", SAMPLES["en"][0]["items"][0]["text"])
    assert json.loads(demo.reminders("demo")) == []
    demo.advance(24)
    assert len(json.loads(demo.reminders("demo"))) == 1


def notes(result):
    card = result["card"] or {}
    return [note for key in ("issues", "missing", "notes") for note in card.get(key, [])] + result["blocked"]


def cells(result):
    items = (result["card"] or {}).get("items", [])
    return [value for item in items for value in (item["name"], item["connection"]) if value]


ORDER = "Dzień dobry, zamawiam {}. Płatność przelewem.\nul. Testowa 5, 00-001 Testowo, tel. 555 123 456"
CHEAP = "Vega 1800x600 biały, dolne 50 mm, 3 szt. za 1900,50 zł, zawory Lumo Angle biały, 3 zestawy"
RARE = [
    ORDER.format("Vega 2999x2999 biały, boczne"),
    ORDER.format("Sigma 1200x500 biały, elektryczny, z grzałką"),
    ORDER.format("Sigma 1200x500 biały, elektryczny, z grzałką 500 W"),
    ORDER.format("Sigma 1200x500 biały, elektryczny, 30 x grzałka 600 W"),
    "Dzień dobry, proszę o wycenę: Sigma 1200x500 biały, elektryczny, z grzałką 600 W",
    ORDER.format("Vega 1800x600 biały, boczne, dolne 50 mm"),
    ORDER.format(CHEAP),
    "Dzień dobry, proszę o wycenę: Sigma 1200x500 biały, elektryczny, z grzałką",
    "Dzień dobry, w załączniku potwierdzenie przelewu za zamówienie 18400, kwota 100 zł i 200 zł",
    "Dzień dobry, czy grzejnik Vega jest dostępny od ręki?",
]
CHANGE = "Dzień dobry, chciałbym zmienić {} w zamówieniu nr 14157."
RARE += [CHANGE.format(what) for what in ("kolor", "rozmiar", "podłączenie", "ilość", "ilość na 3")]
RARE += ["Dzień dobry, proszę usunąć jedną pozycję z zamówienia nr 14157."]
LINES = [
    "",
    "przelew abc 12",
    "przelew pobranie 2 tyg",
    "potwierdzone kontakt",
    "przelew trio antracyt 2 tyg",
    "przelew trio czarny połysk 2 tyg",
    "przelew lumoangle 1500 zł 2 tyg",
    "trio 2 tyg",
    "przelew 100 zł 200 zł 2 tyg",
    "przelew 2 tyg 3 tyg",
    "przelew 5-3 tyg",
    "przelew trio biały chrom 2 tyg",
    "przelew przelew 2 tyg",
]
SNIPPETS = [("Zła nazwa", "text", "a"), ("chrom", "text", "a"), ("2-4", "text", "a"), ("nowa", "text", " ")]
SNIPPETS += [("nowa", "opening", "a"), ("przelew", "text", "a"), ("nowa", "valves", "a")]
SNIPPETS += [("nowa", "valves", "@price Fiolet = 4")]


def test_every_note_of_the_polish_demo_is_in_polish(demo, monkeypatch):
    heard, say = {}, demo.say
    monkeypatch.setattr(demo, "say", lambda shop, note: heard.setdefault(note, say(shop, note)))
    first = SAMPLES["pl"][0]["items"][0]["text"]
    demo.enter("demo-pl", first)
    for text in [*MAILS, *RARE, first]:
        demo.process("demo-pl", text)
    for line in LINES:
        demo.compose("demo-pl", line, "")
    for name, kind, body in SNIPPETS:
        snippet = json.dumps({"name": name, "kind": kind, "body": body})
        assert "error" in json.loads(demo.save_snippet("demo-pl", snippet))
    for name in ("przelew", "wycena-pytanie"):
        assert "error" in json.loads(demo.delete_snippet("demo-pl", name))
    unknown = json.dumps({"proposals": {"quote": "abc"}, "replies": {}})
    assert "error" in json.loads(demo.save_replies("demo-pl", unknown))

    # what the customer wrote stays as it is, in „quotes”
    assert not [note for note in heard.values() if ENGLISH.search(re.sub("„.*”", "", note, flags=re.S))]
    # and every translation is of a note that the program still writes, word for word
    used = {next((polish for rx, polish in demo.NOTES if rx.fullmatch(note)), "") for note in heard}
    assert not [polish for _, polish in demo.NOTES if polish not in used]


def test_no_email_to_a_customer_of_the_polish_shop_has_english_words(demo):
    results = [json.loads(demo.process("demo-pl", text)) for text in [*MAILS, *RARE]]
    emails = [re.sub("<[^>]*>", " ", r["draft_html"] + r["proposal_html"]) for r in results]
    assert [ENGLISH.findall(email) for email in emails if ENGLISH.search(email)] == []


@pytest.mark.parametrize(
    ("order", "note"),
    [
        ("Vega 1800x600, boczne", "Brakuje: Vega: kolor"),
        (
            "Delta Line 1800x500 biały, dolne 50 mm, z zaworami Aqua Trio biały",
            "Aqua Trio nie pasuje do grzejnika Delta Line (podłączenie dolne 50 mm); pasuje do: dolne SX.",
        ),
        (
            "Vega 2999x2999 biały, boczne",
            "Vega 2999x2999: poza zakresem rozmiarów (wysokość 400-2200 mm, szerokość 150-1000 mm).",
        ),
        (CHEAP, "Lumo Angle to tani zestaw, a zamówienie jest na co najmniej 1900,50 zł."),
        ("Vega 1800x600 biały, boczne<br><s>Nova 780x500 biały</s><br>", "„(przekreślone)”"),
    ],
)
def test_a_note_in_the_polish_demo_is_a_polish_sentence(demo, order, note):
    result = json.loads(demo.process("demo-pl", ORDER.format(order)))
    assert note in " ".join(notes(result))


def test_a_missing_detail_is_marked_so_the_page_shows_it_once(demo):
    for lang, word in (("en", "Missing"), ("pl", "Brakuje")):
        result = json.loads(demo.process(SHOPS[lang], ORDER.format("Vega 1800x600, boczne")))
        assert result["card"]["missing"]
        assert {f"{word}: {what}" for what in result["card"]["missing"]} <= set(result["blocked"])
        assert f'missing: "{word}"' in (WEB / "index.html").read_text(encoding="utf-8")


def test_the_card_names_the_connection_and_the_heater_in_polish(demo):
    order = ORDER.format("Sigma 1200x500 biały, elektryczny, z grzałką 600 W")
    assert cells(json.loads(demo.process("demo-pl", order))) == ["Sigma", "elektryczne", "Grzałka"]
    assert cells(json.loads(demo.process("demo", order))) == ["Sigma", "electric", "Heater"]


def test_an_order_entered_twice_is_marked_in_both_languages(demo):
    for lang, shop in SHOPS.items():
        text = SAMPLES[lang][0]["items"][0]["text"]
        assert not json.loads(demo.process(shop, text))["entered"]
        demo.enter(shop, text)
        assert json.loads(demo.process(shop, text))["entered"]
        demo.book.docs.clear()
