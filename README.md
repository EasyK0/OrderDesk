# OrderDesk

OrderDesk composes the everyday emails of a web shop's order desk from short commands, checks them against shop rules.

Type `transfer duo black matt 3-5 weeks` and you get a finished, formatted email: the bank-transfer order opening, the valve-set introduction, only the black matt price line, the lead time in red, the order desk contact and the sign-off. Snippets are pasted word for word; your facts only select or fill in parts of them. Anything the composer cannot decide becomes a warning, never a guess.

![OrderDesk panel](docs/panel.png)

## Why

This is a personal project based on the order-desk work I did at a radiator web shop. Most of those emails are fixed text plus a few facts, so OrderDesk does them with plain code: zero tokens, same result every time, and rules you can test.

All data in this repository is fictional (the "Northwind Radiators" demo shop). Real shop data lives in a separate folder outside the repository.

## Message triage

Before anything replies, OrderDesk sorts the incoming message with plain rules from `data/demo/triage.toml`: new order, confirmation, proof of payment, quote request, product question, change or cancellation, complaint, spam, or unclear. It shows the phrases that decided it and suggests snippet commands only when that is safe.

![Spam recognised in the panel](docs/triage-spam.png)

Safety rules, all covered by tests:

- Spam, empty and unclear messages never get suggested commands.
- A message that matches nothing well goes to "unclear" for a human, instead of a wrong guess.
- An order notification that also asks for a change does not get the standard order email.
- A real customer who writes "urgent" or "guaranteed" is not marked as spam when the message is about the shop's products.

On 35 held-out messages written after the rules (English and Polish), 33 were classified correctly and the other 2 went to "unclear"; none went to a wrong category. After adding two phrases all 35 pass, and the test suite keeps that set as a regression check.

## Features

- Command line in, email out: snippet commands in the order you type them.
- Facts read from the same line: colour (with aliases such as `black mat`), lead time (`2-3 days`, `3-5 tyg`), order amount (`1450 pln`).
- Valve-set snippets keep only the price line for the chosen colour and drop the "which colour?" question.
- The introduction before a valve set is added automatically in order emails.
- Rule checks with warnings: unknown command, two payment openings, colour not offered, budget set on an order above the limit, missing lead time.
- Email-ready HTML with inline styles (Arial 12 pt, red prices and lead time, links), plus plain text.
- Local web panel with live preview, editable result and "Copy with formatting".

## Run it

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"      # Windows: .venv\Scripts\pip
python -m orderdesk serve              # http://127.0.0.1:5050
python -m orderdesk "paid trio white 2 weeks"
python -m orderdesk check              # validate the shop data
```

Use your own data folder (same layout as `data/demo`):

```bash
ORDERDESK_DATA=/path/to/private-shop python -m orderdesk serve
```

## Data format

`data/demo/shop.toml` holds the shop name, email style, rule limits and colour aliases. Each file in `snippets/` is one command:

```text
kind: valves
summary: Aqua Duo thermostatic set, 50 mm centre connection
name: Aqua Duo All-in-One valve set
intro: valves
---
@price White, Chrome = 470
@price Black Matt, Black Gloss = 499
The Aqua Duo set includes ...
@ifnocolour - the valve colour.
```

Kinds: `opening` (order email start with `{lead_time}`), `intro`, `valves`, `text`, `footer`. In the body, `**bold**` is bold and `!!text!!` is red bold.

## Roadmap

1. Snippet composer (v0.1) and message triage (v0.2).
2. Order check: read an order email in any layout, fill an order card from dictionaries and patterns, flag mismatches (valve vs connection, colour, payment).
3. Simulated inbox and sales system with a stream of demo emails.
5. Results screen: emails handled, errors caught.

## Development

```bash
ruff check . && ruff format --check . && pytest -q
```

## License

MIT
