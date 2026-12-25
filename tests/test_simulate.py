from pathlib import Path

import pytest

from orderdesk.__main__ import main
from orderdesk.desk import Desk
from orderdesk.extract import load_catalog
from orderdesk.simulate import simulate
from orderdesk.snippets import load_shop
from orderdesk.triage import load_rules

DEMO = Path(__file__).parent.parent / "data" / "demo"


@pytest.fixture(scope="module")
def desk():
    return Desk(load_shop(DEMO), load_rules(DEMO), load_catalog(DEMO))


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_simulated_day_has_no_wrong_drafts(desk, seed):
    report = simulate(desk, seed=seed, n=400)
    assert report.wrong_drafts == 0, report.examples
    assert report.caught == report.planted
    assert report.sorted_right / report.total > 0.98
    assert report.drafts > 0.18 * report.total  # a sentence that was not understood costs a draft


def test_simulate_command(capsys):
    assert main(["simulate", "--seed", "4", "-n", "40"]) == 0
    out = capsys.readouterr().out
    assert "Wrong drafts:        0" in out


def test_total_with_a_typo_still_blocks_a_budget_set(desk):
    r = desk.process(
        "Chciałbym zamówić Orion 1800x600 czarny mat, dolne 50 mm, zawory Lumo Angle czarny mat. "
        "Płatność: przelew bankowy. Rzaem wychodzi 3044 zł."
    )
    assert r.draft_text == "" and "budget" in r.card.codes


def test_budget_set_without_any_total_asks_for_it(desk):
    r = desk.process(
        "Zamawiam Orion 1800x600 czarny mat, dolne 50 mm, zawory Lumo Angle czarny mat. Przelew bankowy."
    )
    assert r.draft_text == ""
    assert any("order total" in m for m in r.card.missing)
