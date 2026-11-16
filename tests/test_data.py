from orderdesk.__main__ import main
from orderdesk.snippets import Shop, load_shop, parse_snippet, validate


def test_demo_data_is_valid():
    assert validate(load_shop()) == []


def test_validate_reports_broken_snippets():
    shop = load_shop()
    snippets = dict(shop.snippets)
    snippets["bad"] = parse_snippet("bad", "kind: valves\nintro: nope\n---\nNo price here.")
    snippets["worse"] = parse_snippet("worse", "kind: opening\n---\nNo placeholder.")
    snippets["odd"] = parse_snippet("odd", "kind: banana\n---\n@price Purple = 5\nx")
    problems = "\n".join(validate(Shop(shop.settings, snippets)))
    for expected in (
        "intro `nope`",
        "no @price",
        "no {lead_time}",
        "unknown kind `banana`",
        "`Purple` is not",
    ):
        assert expected in problems


def test_missing_data_folder_has_a_clear_error(tmp_path):
    try:
        load_shop(tmp_path)
    except FileNotFoundError as error:
        assert "ORDERDESK_DATA" in str(error)
    else:
        raise AssertionError("expected FileNotFoundError")


def test_cli_check_and_compose(capsys):
    assert main(["check"]) == 0
    assert main(["paid", "trio", "white", "2", "weeks"]) == 0
    assert "370 PLN" in capsys.readouterr().out
