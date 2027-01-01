"""Desks for the two demo shops, shared by the tests."""

from pathlib import Path

import pytest

from orderdesk.desk import Desk
from orderdesk.extract import load_catalog
from orderdesk.snippets import load_shop
from orderdesk.triage import load_rules

DATA = Path(__file__).parents[1] / "data"


def make_desk(root=DATA / "demo", book=None):
    return Desk(load_shop(root), load_rules(root), load_catalog(root), book=book)


@pytest.fixture(scope="module")
def desk():
    return make_desk()


@pytest.fixture(scope="module")
def desks():
    """Both demo shops, by folder name."""
    return {name: make_desk(DATA / name) for name in ("demo", "demo-pl")}
