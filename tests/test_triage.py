from pathlib import Path

import pytest

from orderdesk.desk import Desk
from orderdesk.sales import SalesBook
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


def _rows(name):
    path = ROOT / "tests" / "data" / name
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            allowed, message = line.split(" | ", 1)
            rows.append((allowed.split(","), message.replace("\\n", "\n")))
    return rows


REALISTIC = _rows("realistic_messages.txt") + _rows("realistic_messages_2.txt")
# Scored once with rules that had never seen these messages: 49 of 66 right, 10 in "unclear" and these
# seven in a wrong category. The rules were not changed for them, so the misses stay in the set.
MISSED = {0, 10, 39, 43, 48, 50, 53}


@pytest.mark.parametrize(
    ("allowed", "message"),
    [
        pytest.param(*row, id=str(i), marks=[pytest.mark.xfail(strict=True)] if i in MISSED else [])
        for i, row in enumerate(REALISTIC)
    ],
)
def test_realistic_message_is_acceptable_or_unclear(allowed, message, ctx):
    result = classify(message, *ctx)
    assert result.category in {*allowed, "unclear"}


def test_realistic_accuracy(ctx):
    right = sum(classify(message, *ctx).category in allowed for allowed, message in REALISTIC)
    assert right >= 49  # of 66: the first score, see MISSED


def test_a_realistic_message_gets_no_draft_in_the_inbox(ctx):
    desk = Desk(*ctx, book=SalesBook(":memory:"))  # like the panel: the sales book knows none of these orders
    assert [i for i, (_, message) in enumerate(REALISTIC) if desk.process(message).draft_text] == []


def test_a_realistic_message_in_a_wrong_category_gets_no_draft(ctx):
    desk = Desk(*ctx)
    assert [i for i in MISSED if desk.process(REALISTIC[i][1]).draft_text] == []


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_generated_mail(seed, ctx):
    from orderdesk.mailgen import Generator

    mails = Generator(seed).batch(1000)
    results = [(m, classify(m.text, *ctx)) for m in mails]
    right = sum(t.category == m.category for m, t in results)
    wrong = [(m.category, t.category) for m, t in results if t.category not in {m.category, "unclear"}]
    assert right / len(mails) >= 0.97
    assert len(wrong) <= len(mails) * 0.005, wrong[:10]
    for mail, result in results:
        # The one thing that must never happen: a suggested reply that does not fit.
        assert not result.commands or result.commands == mail.commands, (mail.text, result)


def test_quoted_shop_text_is_ignored(ctx):
    message = (
        "Dzień dobry, rurka zasilająca lewa, złączki alupex 16x2.\n\n"
        "W dniu 14.10.2026 o 13:43 Northwind Radiators <orders@northwind-radiators.example> napisał:\n"
        "> Nowe zamówienie, numer zamówienia 10482. Sposób płatności: przelew. Proszę o wycenę."
    )
    result = classify(message, *ctx)
    assert result.category == "details"
    assert "quoted earlier messages ignored" in result.reasons


@pytest.mark.parametrize(
    "message",
    [
        "Dzien dobry, chcialabym zamowic grzejnik Vega bialy.",
        "DZIEŃ DOBRY, CHCIAŁABYM ZAMÓWIĆ GRZEJNIK VEGA.",
    ],
)
def test_polish_letters_and_case_do_not_matter(message, ctx):
    assert classify(message, *ctx).category == "order_request"


def test_typo_is_tolerated(ctx):
    assert classify("Zawór ciekine po montażu.", *ctx).category == "complaint"


def test_waiting_gets_no_reply(ctx):
    result = classify("Dziękuję, porozmawiam z hydraulikiem i odezwę się w przyszłym tygodniu.", *ctx)
    assert result.category == "waiting" and not result.reply_allowed and result.commands == []


def test_words_inside_links_do_not_count(ctx):
    from orderdesk.triage import classify

    shop, rules = ctx
    t = classify(
        "Pilne! Kliknij: http://faktury-pilne.example/faktura http://a.example http://b.example", shop, rules
    )
    assert t.category == "spam"


def test_confirmation_with_a_question_gets_no_commands(ctx):
    from orderdesk.triage import classify

    shop, rules = ctx
    t = classify("Potwierdzam zamówienie. Czy mogę jeszcze dopłacić za szybszą wysyłkę?", shop, rules)
    assert t.commands == [] and "also asks a question" in t.reasons
