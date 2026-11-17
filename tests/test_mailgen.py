import re

from orderdesk.mailgen import Generator


def test_same_seed_same_mail():
    assert [m.text for m in Generator(5).batch(50)] == [m.text for m in Generator(5).batch(50)]


def test_every_kind_is_generated():
    kinds = {m.category for m in Generator(1).batch(600)}
    assert kinds == set(Generator.KINDS)


def test_generated_mail_is_fictional():
    text = "\n".join(m.text for m in Generator(2).batch(800))
    emails = set(re.findall(r"[\w.+-]+@[\w.-]+", text))
    assert all(e.endswith(".example") for e in emails), emails
    links = set(re.findall(r"https?://[^\s]+", text))
    assert all(".example" in link for link in links), links
    phones = re.findall(r"\b\d{3} \d{3} \d{3}\b", text)
    assert all(p.startswith("555") for p in phones)


def test_orders_carry_their_facts():
    for mail in Generator(3).batch(300):
        if mail.category == "order":
            assert mail.commands == [mail.facts["payment"]]
            assert str(mail.facts["order_no"]) in mail.text
