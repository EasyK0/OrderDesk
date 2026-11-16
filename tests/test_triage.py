from pathlib import Path

import pytest

from orderdesk.snippets import load_shop
from orderdesk.triage import classify, load_rules

ROOT = Path(__file__).resolve().parent.parent
INBOX = sorted((ROOT / "data" / "demo" / "inbox").glob("*.txt"))
UNSEEN = [
    tuple(part.strip() for part in line.split(" | ", 1))
    for line in (ROOT / "tests" / "data" / "unseen_messages.txt").read_text(encoding="utf-8").splitlines()
    if line.strip() and not line.startswith("#")
]
NO_REPLY = {"spam", "unclear", "empty"}


@pytest.fixture(scope="module")
def ctx():
    return load_shop(), load_rules()


@pytest.mark.parametrize("path", INBOX, ids=lambda p: p.stem)
def test_demo_inbox(path, ctx):
    head, _, body = path.read_text(encoding="utf-8").partition("\n---\n")
    meta = dict(line.split(": ", 1) for line in head.splitlines())
    result = classify(body, *ctx)
    assert result.category == meta["expect"]
    assert result.commands == meta.get("commands", "").split()


@pytest.mark.parametrize(("expected", "message"), UNSEEN)
def test_unseen_message_is_right_or_handed_to_a_human(expected, message, ctx):
    """A rule set will miss things; a miss must land in "unclear", never in a wrong category."""
    result = classify(message, *ctx)
    assert result.category in {expected, "unclear"}
    if expected in NO_REPLY:
        assert result.commands == []


def test_unseen_accuracy(ctx):
    right = sum(classify(message, *ctx).category == expected for expected, message in UNSEEN)
    assert right / len(UNSEEN) >= 0.9


@pytest.mark.parametrize("message", ["", "   \n ", "?", "!!!", "a" * 50000, "http://x.example " * 500])
def test_junk_never_gets_a_reply(message, ctx):
    result = classify(message, *ctx)
    assert result.commands == []
    assert result.category in NO_REPLY


def test_spam_with_shop_words_still_gets_no_commands(ctx):
    message = "You have won a free radiator in our lottery! Click here to verify your account."
    result = classify(message, *ctx)
    assert result.category == "spam"
    assert not result.reply_allowed


def test_spam_that_says_i_confirm_is_not_confirmed(ctx):
    message = "I confirm you have won bitcoin in the lottery, click here http://a.example http://b.example"
    result = classify(message, *ctx)
    assert result.category == "spam"
    assert result.commands == []


def test_order_mentioning_a_change_is_not_auto_answered(ctx):
    message = "New order no. 5. Payment method: bank transfer. Note: please change the colour to chrome."
    assert classify(message, *ctx).commands == []


def test_real_customer_writing_urgent_is_not_spam(ctx):
    result = classify("Urgent: is the Vega radiator available in white? I need delivery this week.", *ctx)
    assert result.category == "question"
