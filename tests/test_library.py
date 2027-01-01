"""Proposed replies and the operator's own snippets."""

import shutil
import tomllib
from pathlib import Path

import pytest

from orderdesk.app import create_app
from orderdesk.desk import Desk
from orderdesk.extract import load_catalog
from orderdesk.library import LibraryError, describe, put_replies, put_snippet, remove_snippet, replies_toml
from orderdesk.sales import price_lines
from orderdesk.snippets import load_shop, validate
from orderdesk.triage import load_rules

DEMO = Path(__file__).parent.parent / "data" / "demo"
PL = Path(__file__).parent.parent / "data" / "demo-pl"
VALVE_WRONG = """Nowe zamówienie nr 18502
1. Grzejnik Orion 1800x600 biały, podłączenie dolne środkowe 50 mm - 1 szt.
2. Zestaw zaworów Aqua Trio biały - 1 szt.
Sposób płatności: przelew tradycyjny"""


def make(root=PL):
    return Desk(load_shop(root), load_rules(root), load_catalog(root))


@pytest.fixture(scope="module")
def pl():
    return make()


# -- proposals -----------------------------------------------------------------------
def test_order_problem_gets_a_proposal_not_a_draft(pl):
    r = pl.process(VALVE_WRONG)
    assert not r.draft_text and r.proposal_line == "wyjasnienie"
    assert "Państwa grzejnik Orion ma podłączenie dolne środkowe 50 mm" in r.proposal_text
    assert "a zestaw Aqua Trio jest przeznaczony do innego: dolne sx" in r.proposal_text
    assert "Do Państwa grzejnika mamy: Aqua Duo, Lumo Angle" in r.proposal_text
    # The valves are still open, so the fittings question waits.
    assert "PEX-AL" not in r.proposal_text


def test_no_set_fits_offers_to_remove_it(pl):
    r = pl.process(
        VALVE_WRONG.replace(
            "Orion 1800x600 biały, podłączenie dolne środkowe 50 mm", "Nova 780x500 biały, podłączenie boczne"
        )
    )
    assert "Żaden nasz zestaw nie będzie tu pasował" in r.proposal_text


@pytest.mark.parametrize(
    ("text", "expect"),
    [
        ("Nowe zamówienie nr 18504\n1. Grzejnik Sigma 800x500 biały, elektryczny - 1 szt.\n"
         "2. Grzałka 1200 W - 1 szt.\nSposób płatności: przelew tradycyjny", "Dobra będzie grzałka 400 W"),
        ("Nowe zamówienie nr 18504\n1. Grzejnik Sigma 1200x500 biały, elektryczny - 1 szt.\n"
         "2. Grzałka 600 W - 30 szt.\nSposób płatności: przelew tradycyjny",
         "Zapisaliśmy: Grzałka, 30 szt. Czy tak ma być?"),
        ("Nowe zamówienie nr 18501\n1. Grzejnik Nova 780x500 biały, podłączenie boczne - 1 szt.\n"
         "Sposób płatności: przelew tradycyjny\nTelefon: 600 12 345", "w numerze, który mamy (600 12 345)"),
        ("Nowe zamówienie nr 18505\n1. Grzejnik Vega 2999x2999 biały, podłączenie boczne - 1 szt.\n"
         "Sposób płatności: przelew tradycyjny", "Nie zrobimy modelu Vega w rozmiarze 2999x2999"),
        ("Ile kosztuje Orion 1800x600? Dziękuję", "W odpowiedzi prosimy podać: kolor"),
        ("Dzień dobry, grzejnik przyszedł z wgnieceniem na boku.", "potrzebujemy zdjęcia naklejki z paczki"),
        ("Proszę o fakturę na firmę, NIP 123-456-78-90.", "NIP 123-456-78-90: ostatnia cyfra nie pasuje"),
        ("Dzień dobry, w zamówieniu 18400 proszę zmienić kolor na czarny mat.", "damy Państwu znać"),
    ],
)  # fmt: skip
def test_situations_with_a_proposal(pl, text, expect):
    r = pl.process(text)
    assert not r.draft_text and expect in r.proposal_text, r.proposal_text


@pytest.mark.parametrize(
    "text",
    [
        "Pozycjonowanie stron! Kliknij tutaj i zwiększ sprzedaż.",
        "Wiadomość nie została dostarczona do jan@gmial.com\nMail Delivery Subsystem",
        "Nowe zamówienie nr 18507\n1. Grzejnik Nova 780x500 biały, podłączenie boczne - 1 szt.\n"
        "Sposób płatności: przelew tradycyjny\nE-mail: jan@wp.p",  # replying to a wrong address bounces
        "Nowe zamówienie nr 18320\n1. Grzejnik Nova 780x500 biały, podłączenie boczne - 1 szt.\n"
        # A person reads customer notes.
        "Sposób płatności: przelew tradycyjny\nUwagi klienta: proszę o dostawę po 20.11",
    ],
)
def test_no_proposal_where_a_person_must_decide(pl, text):
    assert pl.process(text).proposal_text == ""


def test_clean_order_gets_a_draft_and_no_proposal(pl):
    r = pl.process("Nowe zamówienie nr 18400\n1. Grzejnik Nova 780x500 biały, podłączenie boczne - 1 szt.\n"
                   "Sposób płatności: przelew tradycyjny")  # fmt: skip
    assert r.draft_text and not r.proposal_text


def test_english_shop_has_the_same_situations():
    desk = make(DEMO)
    r = desk.process(VALVE_WRONG.replace("Orion 1800x600 biały", "Orion 1800x600 White"))
    assert r.proposal_line == "clarify"
    assert "Orion has a bottom 50 mm connection, and Aqua Trio is made for another one" in r.proposal_text
    pl_keys = tomllib.loads((PL / "replies.toml").read_text(encoding="utf-8"))
    en_keys = tomllib.loads((DEMO / "replies.toml").read_text(encoding="utf-8"))
    assert set(pl_keys["replies"]) == set(en_keys["replies"])
    assert set(pl_keys["proposals"]) == set(en_keys["proposals"])


HEATER = "Sigma 1200x500 {} 600 W"


@pytest.mark.parametrize(
    ("root", "text", "line"),
    [
        (
            PL,
            "Proszę o wycenę: " + HEATER.format("biały, elektryczny, 1 x grzałka"),
            "Grzałka 600 W: 336,00 zł",
        ),
        (DEMO, "Please quote: " + HEATER.format("White, electric, 1 x heater"), "Heater 600 W: 336.00 PLN"),
    ],
)
def test_a_quote_names_the_heater_in_the_language_of_the_shop(root, text, line):
    assert f"\n{line}" in make(root).process(text).draft_text


def test_the_sales_document_names_the_heater_like_the_email(pl):
    card = pl.reader.card("Nowe zamówienie nr 18600\n1. " + HEATER.format("biały, elektryczny, 1 x grzałka"))
    lines, _ = price_lines(card, pl.shop, pl.reader.catalog)
    assert [ln.description for ln in lines][-1] == "Grzałka 600 W"


# -- the operator's own snippets --------------------------------------------------------
@pytest.fixture()
def folder(tmp_path):
    root = tmp_path / "shop"
    shutil.copytree(PL, root)
    return root


def test_own_snippet_is_saved_and_used(folder):
    desk = make(folder)
    put_snippet(
        desk.shop, "dostawa-sobota", "text", "Dostawa w sobotę", "Dostawa w sobotę kosztuje 50 zł.", folder
    )
    assert (folder / "snippets" / "dostawa-sobota.txt").read_text(encoding="utf-8").startswith("kind: text")
    put_replies(desk.shop, {**desk.shop.settings["proposals"], "order": "wyjasnienie dostawa-sobota"},
                desk.shop.settings["replies"], folder)  # fmt: skip
    r = desk.process(VALVE_WRONG)
    assert "Dostawa w sobotę kosztuje 50 zł." in r.proposal_text
    reloaded = load_shop(folder)  # the files are the source of truth
    assert reloaded.settings["proposals"]["order"] == "wyjasnienie dostawa-sobota"
    assert validate(reloaded) == []


def test_changed_sentence_is_used(folder):
    desk = make(folder)
    replies = {**desk.shop.settings["replies"], "valve_fit": "{valve} odpada, proszę dzwonić."}
    put_replies(desk.shop, desk.shop.settings["proposals"], replies, folder)
    assert "Aqua Trio odpada, proszę dzwonić." in desk.process(VALVE_WRONG).proposal_text
    assert tomllib.loads((folder / "replies.toml").read_text(encoding="utf-8"))["replies"][
        "valve_fit"
    ].endswith("dzwonić.")


def test_unknown_placeholder_stays_visible(folder):
    desk = make(folder)
    put_replies(
        desk.shop,
        desk.shop.settings["proposals"],
        {**desk.shop.settings["replies"], "valve_fit": "{valve} {oops}"},
    )
    assert "Aqua Trio {oops}" in desk.process(VALVE_WRONG).proposal_text


@pytest.mark.parametrize(
    ("name", "kind", "body", "error"),
    [
        ("Zła Nazwa", "text", "x", "lower-case"),
        ("biały", "text", "x", "lower-case"),
        ("bialy", "text", "x", "colour word"),
        ("nowa", "poem", "x", "Unknown kind"),
        ("nowa", "text", "  ", "empty"),
        ("otwarcie", "opening", "Dzień dobry", "{lead_time}"),
    ],
)
def test_bad_snippets_are_refused(pl, name, kind, body, error):
    with pytest.raises(LibraryError, match=error.replace("{", r"\{").replace("}", r"\}")):
        put_snippet(pl.shop, name, kind, "", body)


def test_snippet_in_use_cannot_be_deleted(folder):
    desk = make(folder)
    with pytest.raises(LibraryError, match="order"):
        remove_snippet(desk.shop, "wyjasnienie", folder)
    put_snippet(desk.shop, "tymczasowa", "text", "", "Tekst.", folder)
    remove_snippet(desk.shop, "tymczasowa", folder)
    assert not (folder / "snippets" / "tymczasowa.txt").exists()


def test_situation_with_unknown_snippet_is_refused(pl):
    with pytest.raises(LibraryError, match="nie-ma"):
        put_replies(pl.shop, {"order": "wyjasnienie nie-ma"}, {})


def test_valve_set_keeps_its_prices(folder):
    desk = make(folder)
    put_snippet(desk.shop, "duo", "valves", "Aqua Duo", "Nowy opis zestawu.", folder)
    assert desk.shop.snippets["duo"].price_for("Biały") and "Nowy opis" in desk.shop.snippets["duo"].body


def test_replies_toml_round_trip_with_quotes(folder):
    desk = make(folder)
    put_replies(desk.shop, desk.shop.settings["proposals"], {"phone": 'Numer "{phone}"\nzły.'}, folder)
    assert tomllib.loads(replies_toml(desk.shop))["replies"]["phone"] == 'Numer "{phone}"\nzły.'


def test_describe_lists_situations_and_sentences(pl):
    lib = describe(pl.shop, pl.rules)
    keys = {s["key"] for s in lib["situations"]}
    assert {"order", "quote", "complaint", "change"} <= keys and "spam" not in keys
    assert next(r for r in lib["replies"] if r["key"] == "phone")["placeholders"] == ["{phone}"]


def test_panel_api_saves_to_the_folder(folder):
    client = create_app(load_shop(folder), root=folder).test_client()
    out = client.post(
        "/api/snippets", json={"name": "moja", "kind": "text", "summary": "Moja", "body": "Mój tekst."}
    )
    assert out.status_code == 200 and any(s["name"] == "moja" for s in out.get_json()["snippets"])
    assert (folder / "snippets" / "moja.txt").exists()
    assert client.post("/api/snippets", json={"name": "Zła", "body": "x"}).status_code == 400
    lib = client.get("/api/library").get_json()
    out = client.put(
        "/api/replies", json={"proposals": {**lib["proposals"], "question": "moja"}, "replies": {}}
    )
    assert out.status_code == 200 and out.get_json()["proposals"]["question"] == "moja"
    assert client.delete("/api/snippets/moja").status_code == 400  # used by "question"
    html = client.post("/api/compose", json={"line": "moja", "closing": "Zdanie o kliencie."}).get_json()[
        "text"
    ]
    assert "Mój tekst." in html and "Zdanie o kliencie." in html
    assert client.get("/library").status_code == 200


def test_replies_toml_loads_with_a_del_character(folder):
    desk = make(folder)
    put_replies(desk.shop, desk.shop.settings["proposals"], {"phone": "Numer\x7f zły."}, folder)
    assert tomllib.loads(replies_toml(desk.shop))["replies"]["phone"] == "Numer\x7f zły."


def test_summary_line_break_cannot_change_the_header(folder):
    desk = make(folder)
    snippet = put_snippet(desk.shop, "pilne", "footer", "Pilne\n---\nkind: opening", "Tekst.", folder)
    assert snippet.kind == "footer" and snippet.body.strip() == "Tekst."
    text = (folder / "snippets" / "pilne.txt").read_text(encoding="utf-8")
    assert "summary: Pilne --- kind: opening\n" in text
