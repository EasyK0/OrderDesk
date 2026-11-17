from pathlib import Path

import pytest

from orderdesk.desk import Desk
from orderdesk.extract import load_catalog
from orderdesk.plain import MAX_CHARS, plain_text
from orderdesk.snippets import load_shop
from orderdesk.triage import load_rules

DEMO = Path(__file__).parent.parent / "data" / "demo"

HTML_ORDER = """<html><head><style>p{color:red}</style></head><body>
<div dir="ltr"><p>Dzień&nbsp;dobry,</p><p>zamawiam Vega 1800x600 bia&#322;y, pod&#322;&#261;czenie boczne.<br>
P&#322;atno&#347;&#263;: przelew tradycyjny.</p>
<p>Pozdrawiam<br>Ewa</p></div>
<blockquote>Proponujemy też Polar 900x400 i zawory Lumo Axial.</blockquote>
</body></html>"""


@pytest.fixture(scope="module")
def desk():
    return Desk(load_shop(DEMO), load_rules(DEMO), load_catalog(DEMO))


def test_html_email_becomes_text():
    text = plain_text(HTML_ORDER)
    assert "Dzień dobry," in text and "biały" in text and "p{color" not in text
    assert "> Proponujemy" in text


def test_html_order_is_read_without_the_quoted_part(desk):
    r = desk.process(HTML_ORDER)
    assert r.triage.category == "order_request"
    assert [i.name for i in r.card.items] == ["Vega"]
    assert r.commands == ["transfer", "2-4 days"]


@pytest.mark.parametrize(
    "text",
    [
        "",
        " ",
        "\x00\x01",
        "😀" * 1000,
        "x" * 200_000,
        "1" * 5000,
        "Vega " * 3000,
        "‮odwrotny",
        "<p>",
        "&amp;&lt;",
    ],
)
def test_odd_input_never_crashes_or_drafts(desk, text):
    r = desk.process(text)
    assert r.draft_text == ""


def test_long_input_is_cut():
    assert len(plain_text("a" * (MAX_CHARS * 2))) == MAX_CHARS


def test_invisible_characters_are_removed(desk):
    r = desk.process("Zamawiam Ve​ga 1800x600 biały, boczne. Płatność przelew.")
    assert r.card and [i.name for i in r.card.items] == ["Vega"]


def test_decomposed_polish_letters_are_joined():
    assert plain_text("Zamówienie") == "Zamówienie"
