import tomllib
from pathlib import Path

import pytest

from orderdesk import mailgen
from orderdesk.changes import read_change
from orderdesk.extract import Reader, load_catalog
from orderdesk.snippets import load_shop

DEMO = Path(__file__).parent.parent / "data" / "demo"
CASES = tomllib.loads((Path(__file__).parent / "data" / "change_messages.toml").read_text(encoding="utf-8"))[
    "case"
]


@pytest.fixture(scope="module")
def reader():
    rules = tomllib.loads((DEMO / "triage.toml").read_text(encoding="utf-8"))
    return Reader(load_shop(DEMO), load_catalog(DEMO), rules)


@pytest.mark.parametrize("case", CASES, ids=[c["text"][:40] for c in CASES])
def test_change_messages(reader, case):
    change = read_change(case["text"], reader)
    assert change.order_no == case["order_no"]
    assert change.wants == case["wants"]
    if "target" in case:
        assert change.targets.get(case["wants"][0], "") == case["target"]


def test_generated_change_messages(reader):
    gen, found = mailgen.Generator(8), 0
    for _ in range(300):
        mail = gen.change()
        change = read_change(mail.text, reader)
        found += bool(change.wants)  # planted typos ("cnacel") may hide the kind
        body = mail.text.split("\nW dniu")[0].split("\nOn ")[0]
        if str(mail.facts["order_no"]) in body:
            assert change.order_no == str(mail.facts["order_no"]), mail.text
        else:
            assert change.order_no == "", mail.text  # never the number from the quoted shop reply
    assert found / 300 > 0.95


def test_summary(reader):
    change = read_change("Please change the colour in order 13002 to chrome.", reader)
    assert change.summary() == ["colour: Chrome"]
