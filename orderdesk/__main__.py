"""Command line for OrderDesk.

``orderdesk serve``, ``orderdesk check``, ``orderdesk simulate`` or ``orderdesk "transfer duo 3-5 weeks"``.
"""

from __future__ import annotations

import argparse
import sys

from .composer import compose
from .render import to_text
from .snippets import load_shop, validate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="orderdesk", description=__doc__)
    parser.add_argument(
        "line",
        nargs="*",
        help='commands, "serve" for the web panel, "check" to validate the shop data '
        'or "simulate" for a fictional day',
    )
    parser.add_argument("--custom", default="", help="your own sentence, placed after the greeting")
    parser.add_argument("--port", type=int, default=5050)
    parser.add_argument("--seed", type=int, default=1, help="simulate: which fictional day")
    parser.add_argument("-n", type=int, default=200, help="simulate: number of messages")
    args = parser.parse_args(argv)

    if args.line == ["check"]:
        problems = validate(load_shop())
        for problem in problems:
            print(problem, file=sys.stderr)
        print("Shop data is valid." if not problems else f"{len(problems)} problem(s) found.")
        return 1 if problems else 0
    if args.line == ["simulate"]:
        from .desk import Desk
        from .simulate import simulate
        from .triage import load_rules

        report = simulate(Desk(load_shop(), load_rules()), seed=args.seed, n=args.n)
        print("\n".join(report.lines()))
        return 1 if report.wrong_drafts else 0
    if args.line == ["serve"]:
        from .app import create_app

        create_app().run(host="127.0.0.1", port=args.port)
        return 0
    if not args.line:
        parser.print_help()
        return 1

    email = compose(" ".join(args.line), load_shop(), custom=args.custom)
    print(to_text(email))
    for message in email.warnings:
        print(f"warning: {message}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
