"""Simulate a working day: generate fictional mail, run the desk, score it.

Every generated message carries its right answer, so the report can say how
many were sorted right, how many got a draft, and, most importantly, whether
any draft was wrong.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .desk import Desk
from .mailgen import Generator, OrderCases

NO_REPLY = {"spam", "unclear", "waiting"}


@dataclass
class Report:
    total: int = 0
    sorted_right: int = 0
    drafts: int = 0
    needs_person: int = 0
    no_reply: int = 0
    wrong_drafts: int = 0
    planted: int = 0
    caught: int = 0
    by_category: Counter = field(default_factory=Counter)
    examples: list[str] = field(default_factory=list)

    def lines(self) -> list[str]:
        pct = lambda a, b: f"{100 * a / b:.1f}%" if b else "-"  # noqa: E731
        out = [
            f"Messages:            {self.total}",
            f"Sorted right:        {self.sorted_right} ({pct(self.sorted_right, self.total)})",
            f"Draft ready:         {self.drafts} ({pct(self.drafts, self.total)})",
            f"Needs a person:      {self.needs_person}",
            f"No reply (spam etc): {self.no_reply}",
            f"Planted order mistakes caught: {self.caught}/{self.planted}",
            f"Wrong drafts:        {self.wrong_drafts}",
            "",
            "By category: " + ", ".join(f"{k} {v}" for k, v in self.by_category.most_common()),
        ]
        if self.examples:
            out += ["", "Wrong drafts:"] + self.examples
        return out


def simulate(desk: Desk, seed: int = 1, n: int = 100) -> Report:
    gen, cases = Generator(seed), OrderCases(seed)
    report = Report()
    for i in range(n):
        roll = i % 4
        if roll == 3:  # one in four is an order with a known right answer
            case = cases.make() if i % 8 == 3 else cases.make_multi()
            label, text, expect = "order", case.text, case.expect_commands
            planted = case.expect_codes
        else:
            mail = gen.any()
            label, text, expect, planted = mail.category, mail.text, None, set()
        result = desk.process(text)
        got = result.triage.category
        report.total += 1
        report.by_category[got] += 1
        report.sorted_right += got == label or {got, label} <= {"order", "order_request"}
        if planted:
            report.planted += 1
            report.caught += planted <= set(result.card.codes if result.card else [])
        if result.draft_text:
            report.drafts += 1
            wrong = (
                label in NO_REPLY
                or (expect is not None and result.commands != expect)
                or (
                    expect is None
                    and label in ("confirmation", "payment")
                    and result.commands != mail.commands
                )
                or (expect is None and label == "order" and result.commands[:1] != mail.commands[:1])
            )
            if wrong:
                report.wrong_drafts += 1
                report.examples.append(f"- [{label} -> {got}] {' '.join(text.split())[:100]}")
        elif got in NO_REPLY:
            report.no_reply += 1
        else:
            report.needs_person += 1
    return report
