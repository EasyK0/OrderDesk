"""The browser demo: its glue code and the sample mails it promises answers for."""

import importlib.util
import json
from pathlib import Path

import pytest

WEB = Path(__file__).parents[1] / "web-demo"
SHOPS = {"en": "demo", "pl": "demo-pl"}
SAMPLES = json.loads((WEB / "samples.json").read_text(encoding="utf-8"))
NO_REPLY = {"spam", "unclear", "waiting", "bounce"}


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
