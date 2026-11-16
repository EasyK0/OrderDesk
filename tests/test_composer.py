import pytest

from orderdesk.composer import compose, parse_request
from orderdesk.render import to_html, to_text
from orderdesk.snippets import load_shop, parse_snippet


@pytest.fixture(scope="module")
def shop():
    return load_shop()


def test_parse_request_extracts_facts(shop):
    req = parse_request("Transfer duo Black Mat 3 - 5 tyg 1450,50 zł", shop)
    assert req.commands == ["transfer", "duo"]
    assert req.colour == "Black Matt"
    assert req.lead_time == "3-5 weeks"
    assert req.amount == 1450.5
    assert req.unknown == []


def test_days_and_unknown_tokens(shop):
    req = parse_request("paid trio 2-4 days gold", shop)
    assert req.lead_time == "2-4 days"
    assert req.unknown == ["gold"]


def test_order_with_valves_adds_intro_and_single_colour(shop):
    email = compose("transfer duo black matt 3-5 weeks", shop)
    text = to_text(email)
    assert "Lead time is about 3-5 weeks." in text
    assert "complete, decorative valve set" in text
    assert "Aqua Duo All-in-One valve set Black Matt - 499 PLN per set" in text
    assert "470 PLN" not in text
    assert "the valve colour" not in text
    assert "cash on delivery" not in text
    assert text.endswith("Kind regards")
    assert email.warnings == []


def test_snippet_text_is_kept_word_for_word(shop):
    body = shop.snippets["paid"].body.replace("{lead_time}", "2-3 days")
    email = compose("paid 2-3 days", shop)
    assert email.paragraphs[: len(body.split("\n\n"))] == body.split("\n\n")


def test_missing_colour_keeps_all_prices_and_question(shop):
    text = to_text(compose("order trio 2 weeks", shop))
    assert "White or Chrome (your choice) - 370 PLN" in text
    assert "White Matt or Black Matt (your choice) - 390 PLN" in text
    assert "- the valve colour." in text


def test_colour_not_offered_warns(shop):
    email = compose("transfer duo white matt 3 weeks", shop)
    assert any("not available in White Matt" in w for w in email.warnings)
    assert "470 PLN" in to_text(email)


def test_budget_set_above_limit_warns(shop):
    email = compose("paid lumoaxial white 2-3 days 1450 pln", shop)
    text = to_text(email)
    assert "LUMO AXIAL WHITE" in text
    assert "complete valve set:" in text and "decorative" not in text
    assert any("budget set" in w for w in email.warnings)


def test_budget_set_below_limit_is_fine(shop):
    email = compose("paid lumoaxial white 2-3 days 640 pln", shop)
    assert email.warnings == []


def test_no_lead_time_uses_default_with_warning(shop):
    email = compose("transfer", shop)
    assert "Lead time is about 5-7 weeks." in to_text(email)
    assert any("No lead time" in w for w in email.warnings)


def test_quote_without_opening_has_no_intro(shop):
    text = to_text(compose("duo white", shop))
    assert "A radiator is not everything" not in text


def test_two_openings_warn(shop):
    email = compose("transfer cod 3 weeks", shop)
    assert any("More than one opening" in w for w in email.warnings)


def test_custom_sentence_goes_after_greeting(shop):
    email = compose("paid 2 days", shop, custom="We have added the brackets you asked for.")
    assert email.paragraphs[0] == "Dear Customer,"
    assert email.paragraphs[1] == "We have added the brackets you asked for."


def test_unknown_only(shop):
    email = compose("hello there", shop)
    assert email.paragraphs == []
    assert any("No known commands" in w for w in email.warnings)


def test_html_styles_and_links(shop):
    html = to_html(compose("transfer duo black matt 3-5 weeks", shop), shop.settings["style"])
    red = "font-family:Arial,Helvetica,sans-serif;font-size:12pt;color:#ff0000"
    assert f'<b style="{red}">499 PLN</b>' in html
    assert 'href="mailto:orders@northwind-radiators.example"' in html
    assert 'href="https://northwind-radiators.example/valves/aqua-duo"' in html
    assert "**" not in html and "!!" not in html and "[[" not in html


def test_parse_snippet_prices_and_meta():
    snippet = parse_snippet("x", "kind: valves\nname: X set\n---\n@price A, B = 10\n@price C = 12,5\nBody.")
    assert snippet.kind == "valves"
    assert snippet.meta["name"] == "X set"
    assert snippet.price_for("B") == "10"
    assert snippet.price_for("C") == "12,5"
    assert snippet.body == "Body."
