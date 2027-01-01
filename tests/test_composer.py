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
    assert "Please allow about 3-5 weeks for the order." in text
    assert "This decorative set has all the parts" in text
    assert "Aqua Duo All-in-One valve set Black Matt - 499 PLN for the set" in text
    assert "470 PLN" not in text
    assert "Which colour would you like?" not in text
    assert "cash on delivery" not in text
    assert text.endswith("Best regards")
    assert email.warnings == []


def test_snippet_text_is_kept_word_for_word(shop):
    body = shop.snippets["paid"].body.replace("{lead_time}", "2-3 days")
    email = compose("paid 2-3 days", shop)
    assert email.paragraphs[: len(body.split("\n\n"))] == body.split("\n\n")


def test_missing_colour_keeps_all_prices_and_question(shop):
    text = to_text(compose("order trio 2 weeks", shop))
    assert "White or Chrome (same price) - 370 PLN" in text
    assert "White Matt or Black Matt (same price) - 390 PLN" in text
    assert "3. Which colour would you like?" in text


def test_colour_not_offered_warns(shop):
    email = compose("transfer duo white matt 3 weeks", shop)
    assert any("not available in White Matt" in w for w in email.warnings)
    assert "470 PLN" in to_text(email)


def test_budget_set_above_limit_warns(shop):
    email = compose("paid lumoaxial white 2-3 days 1450 pln", shop)
    text = to_text(email)
    assert "LUMO AXIAL WHITE" in text
    assert "This simple set has all the parts" in text and "decorative" not in text
    assert any("budget set" in w for w in email.warnings)


def test_budget_set_below_limit_is_fine(shop):
    email = compose("paid lumoaxial white 2-3 days 640 pln", shop)
    assert email.warnings == []


def test_no_lead_time_uses_default_with_warning(shop):
    email = compose("transfer", shop)
    assert "Please allow about 5-7 weeks for the order." in to_text(email)
    assert any("No lead time" in w for w in email.warnings)


def test_quote_without_opening_has_no_intro(shop):
    text = to_text(compose("duo white", shop))
    assert "Water gets into a radiator" not in text


def test_two_openings_warn(shop):
    email = compose("transfer cod 3 weeks", shop)
    assert any("More than one opening" in w for w in email.warnings)


def test_custom_sentence_goes_after_greeting(shop):
    email = compose("paid 2 days", shop, custom="We have added the brackets you asked for.")
    assert email.paragraphs[0] == "Hello,"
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


@pytest.mark.parametrize(
    ("line", "lead_time"),
    [
        ("paid 3 – 5 weeks", "3-5 weeks"),
        ("paid 3 - 5 tyg", "3-5 weeks"),
        ("paid 2-4dni", "2-4 days"),
        ("paid 3w", "3 weeks"),
        ("paid 1 day", "1 day"),
        ("paid 3-5", "3-5 weeks"),
    ],
)
def test_lead_time_spellings(line, lead_time, shop):
    assert parse_request(line, shop).lead_time == lead_time


@pytest.mark.parametrize(
    ("line", "amount"),
    [("paid 1 200 pln", 1200.0), ("paid 2 300,50 zł", 2300.5), ("paid 999PLN", 999.0), ("paid 1450", None)],
)
def test_amount_spellings(line, amount, shop):
    assert parse_request(line, shop).amount == amount


def test_amount_is_not_read_as_lead_time(shop):
    req = parse_request("paid lumoaxial 1 200 pln 2 days", shop)
    assert (req.amount, req.lead_time, req.unknown) == (1200.0, "2 days", [])


def test_bare_range_gets_a_note(shop):
    email = compose("transfer 3-5", shop)
    assert any("no unit" in n for n in email.notes)


@pytest.mark.parametrize("line", ["paid 5-3 weeks", "paid 0 days", "paid 2 weeks 3 days"])
def test_suspicious_lead_times_warn(line, shop):
    assert compose(line, shop).warnings


def test_polish_colour_words(shop):
    assert parse_request("paid duo czarny mat 3-5 tyg", shop).colour == "Black Matt"


def test_two_colours_warn(shop):
    email = compose("paid trio white chrome 2 days", shop)
    assert any("More than one colour" in w for w in email.warnings)


def test_duplicate_command_used_once(shop):
    email = compose("paid trio trio white 2 days", shop)
    assert to_text(email).count("Aqua Trio All-in-One valve set White") == 1
    assert any("given twice" in w for w in email.warnings)


def test_opening_moves_to_the_start(shop):
    email = compose("trio paid white 2 weeks", shop)
    assert email.paragraphs[0] == "Hello,"
    assert to_text(email).index("only after you say yes") < to_text(email).index("Aqua Trio")


def test_punctuation_and_case_are_ignored(shop):
    req = parse_request("PAID, Duo; white. 2 weeks!", shop)
    assert (req.commands, req.colour, req.unknown) == (["paid", "duo"], "White", [])


def test_number_without_unit_is_explained(shop):
    assert any("has no unit" in w for w in compose("paid 2 weeks 1450", shop).warnings)


def test_html_escapes_operator_text(shop):
    email = compose("paid 2 days", shop, custom="<script>alert(1)</script> & more")
    html = to_html(email, shop.settings["style"])
    assert "<script>" not in html and "&lt;script&gt;" in html and "&amp; more" in html


def test_every_valve_set_in_every_colour_renders_cleanly(shop):
    for snippet in shop.snippets.values():
        if snippet.kind != "valves":
            continue
        for colour in snippet.colours:
            email = compose(f"paid {snippet.name} {colour.lower()} 2 weeks", shop)
            html = to_html(email, shop.settings["style"])
            assert email.warnings == [], (snippet.name, colour)
            assert f"{snippet.price_for(colour)} PLN" in html
            assert not any(
                mark in html for mark in ("**", "!!", "[[", "{lead_time}", "@price", "@ifnocolour")
            )


def test_random_input_never_crashes(shop):
    import random

    rng = random.Random(7)
    words = [
        *shop.snippets,
        *shop.colour_aliases,
        "3-5",
        "weeks",
        "dni",
        "pln",
        "1 200",
        "-",
        "–",
        "?",
        "x" * 40,
    ]
    words += ["2", "0", "99999999999", "zł", ",", ".", "<b>", "{lead_time}", "**", "!!", "[[x]]", "\t", "\n"]
    for _ in range(3000):
        line = " ".join(rng.choice(words) for _ in range(rng.randint(0, 9)))
        email = compose(line, shop, custom=rng.choice(["", "note", "**x** [[y]]"]))
        to_html(email, shop.settings["style"])
        to_text(email)


def test_closing_goes_before_the_footer(shop):
    from orderdesk.render import to_text

    text = to_text(compose("transfer 2-4 days", shop, closing="We still need the colour."))
    assert text.index("Please allow") < text.index("We still need") < text.index("how far your order is")
