"""Command line: ``python -m orderdesk serve`` or ``python -m orderdesk "transfer duo 3-5 weeks"``."""

from __future__ import annotations

import argparse
import sys

from .composer import compose
from .render import to_text
from .snippets import load_shop


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="orderdesk", description=__doc__)
    parser.add_argument("line", nargs="*", help='commands, or "serve" to start the web panel')
    parser.add_argument("--custom", default="", help="your own sentence, placed after the greeting")
    parser.add_argument("--port", type=int, default=5050)
    args = parser.parse_args(argv)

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
