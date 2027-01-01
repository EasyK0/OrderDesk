"""Simulate a working day: generate fictional mail, run the desk, score it.

Every generated message carries its right answer, so the report can say how
many were sorted right, how many got a draft, and, most importantly, whether
any draft was wrong.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from .desk import Desk
from .mailgen import Generator, OrderCases
from .sales import SalesBook

NO_REPLY = {"spam", "unclear", "waiting", "bounce"}


@dataclass
class Report:
    total: int = 0
    sorted_right: int = 0
    drafts: int = 0
    needs_person: int = 0
    no_reply: int = 0
    wrong_drafts: int = 0
    entered: int = 0
    duplicates_stopped: int = 0
    resent: int = 0
    planted: int = 0
    caught: int = 0
    paid: int = 0
    wrong_amounts: int = 0
    wrong_amounts_stopped: int = 0
    by_category: Counter = field(default_factory=Counter)
    examples: list[str] = field(default_factory=list)

    def lines(self) -> list[str]:
        def pct(a, b):
            return f"{100 * a / b:.1f}%" if b else "-"

        out = [
            f"Messages:            {self.total}",
            f"Sorted right:        {self.sorted_right} ({pct(self.sorted_right, self.total)})",
            f"Draft ready:         {self.drafts} ({pct(self.drafts, self.total)})",
            f"Needs a person:      {self.needs_person}",
            f"No reply (spam etc): {self.no_reply}",
            f"Planted order mistakes caught: {self.caught}/{self.planted}",
            f"Wrong drafts:        {self.wrong_drafts}",
            f"Entered in sales:    {self.entered} (customers resent {self.resent}, "
            f"duplicates stopped {self.duplicates_stopped})",
            f"Payments booked:     {self.paid} (wrong amounts stopped {self.wrong_amounts_stopped}/"
            f"{self.wrong_amounts})",
            "",
            "By category: " + ", ".join(f"{k} {v}" for k, v in self.by_category.most_common()),
        ]
        if self.examples:
            out += ["", "Wrong drafts:"] + self.examples
        return out


def _quote_matches(result, product: dict) -> bool:
    """A drafted quote prices exactly the radiator that was asked about."""
    rads = result.card.radiators if result.card else []
    return [(r.name, r.size, r.colour) for r in rads] == [
        (product["model"], product["size"], product["colour"])
    ] and product["model"] in result.draft_text


def simulate(desk: Desk, seed: int = 1, n: int = 100) -> Report:
    gen, cases = Generator(seed), OrderCases(seed)
    report, book, sent = Report(), SalesBook(":memory:"), []
    desk = Desk(desk.shop, desk.rules, desk.reader.catalog, book=book)
    for i in range(n):
        roll = i % 4
        if roll == 3 and sent and i % 40 == 7:  # a customer sends the same order again
            label, text, expect, gen_cmds = sent[-1]
            planted, quoted, wrong_amount = set(), None, False
            report.resent += 1
        elif roll == 3:  # one in four is an order with a known right answer
            case = cases.make() if i % 8 == 3 else cases.make_multi()
            label, text, expect, gen_cmds = "order", case.text, case.expect_commands, []
            planted, quoted, wrong_amount = case.expect_codes, None, False
        else:
            mail = gen.any()
            label, text, expect, gen_cmds, planted = mail.category, mail.text, None, mail.commands, set()
            quoted = mail.facts if label == "quote" else None
            wrong_amount = False
            orders = [d for d in book.list(500) if d["order_no"]]
            number = re.search(r"(?<!\d)\d{5}(?!\d)", text)
            if label == "payment" and orders and number:
                # The customer pays for an order that was really entered; one in five pays the wrong amount.
                doc = orders[i % len(orders)]
                wrong_amount = i % 5 == 0
                amount = doc["total"] / 2 if wrong_amount else doc["total"]
                text = text[: number.start()] + f"{doc['order_no']} ({amount:.2f} PLN)" + text[number.end() :]
                report.wrong_amounts += wrong_amount
        result = desk.process(text)
        got = result.triage.category
        report.paid += any(f.startswith("Payment booked") for f in result.facts)
        report.wrong_amounts_stopped += wrong_amount and any(b.startswith("Paid ") for b in result.blocked)
        report.total += 1
        report.by_category[got] += 1
        report.sorted_right += got == label or {got, label} <= {"order", "order_request"}
        if planted:
            report.planted += 1
            report.caught += planted <= set(result.card.codes if result.card else [])
        if any(b.startswith("Already entered") for b in result.blocked):
            report.duplicates_stopped += 1
        elif result.draft_text and result.card and label in ("order", "order_request"):
            book.create(text, result.card, desk.shop, desk.reader.catalog)
            report.entered += 1
            sent.append((label, text, expect, gen_cmds))
        if result.draft_text:
            report.drafts += 1
            wrong = (
                label in NO_REPLY
                or (expect is not None and result.commands != expect)
                or (expect is None and label in ("confirmation", "payment") and result.commands != gen_cmds)
                or (expect is None and label == "order" and result.commands[:1] != gen_cmds[:1])
                or (got == "quote" and label != "quote")
                or (quoted is not None and not _quote_matches(result, quoted))
                or wrong_amount
            )
            if wrong:
                report.wrong_drafts += 1
                report.examples.append(f"- [{label} -> {got}] {' '.join(text.split())[:100]}")
        elif got in NO_REPLY:
            report.no_reply += 1
        else:
            report.needs_person += 1
    return report
