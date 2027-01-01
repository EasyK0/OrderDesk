# OrderDesk

[![CI](https://github.com/EasyK0/OrderDesk/actions/workflows/ci.yml/badge.svg)](https://github.com/EasyK0/OrderDesk/actions/workflows/ci.yml)

OrderDesk is a simulation of a web shop's order desk. It sorts incoming email, reads the orders, checks them against the catalogue and drafts the routine replies from fixed snippets. Nothing is sent: every draft waits for a person.

**Try it in your browser: [easyk0.github.io/OrderDesk](https://easyk0.github.io/OrderDesk/)** (English and Polish; the same Python code, nothing to install).

![Simulated inbox: an order for a radiator that is not made with the wanted connection is stopped, with a proposed reply](docs/inbox-check.png)

## Why

This is a personal project based on the order-desk work I did at a radiator web shop: a dozen or more emails a day, orders checked by hand (payment method, valves that fit, colours, products) and typed into the sales system. Most of those emails are fixed text plus a few facts, so OrderDesk does them with plain code: the same result every time, and rules that can be tested.

Everything in this repository is invented: the shops ("Northwind Radiators" and the Polish "Grzejniki Zorza"), products, prices, customers and messages, the test messages included.

Two words from the trade: the **connection** is the place where the pipes reach a radiator (at the side, at the bottom), and a **valve set** fits only some connections. Most order mistakes are about these two.

## What it does

1. **Sorts** each message into one of 16 groups: new order, question, quote request, change, complaint, proof of payment, spam, unclear and so on.
2. **Reads the order** in any layout: shop notification, running text, list, form, table or HTML, in English and Polish, with typos.
3. **Checks it** against the catalogue: connection, valve set, colour, size, heater power, missing details. It also catches the customer's own mistakes, such as a phone number with a digit missing, "gmial.com", two colours for one radiator or an unusual quantity.
4. **Drafts the reply** from snippets when nothing needs a person. Otherwise it lists the problems in plain sentences and proposes a reply that asks the customer the right question.
5. **Enters the order** in a simulated sales system with catalogue prices. The same order is never entered twice, and a total that differs from the price list is flagged.
6. **Follows the payment**: a bank-transfer order with no payment after 24 hours gets a reminder draft, and a proof of payment is booked only when the order number and the amount match.

It also prices quote requests, answers catalogue questions with facts for the operator, sums up what a change request asks for, finds the failed address in a returned email and verifies the check digit of a Polish tax number (NIP). Snippets and reply texts can be changed in the panel (`/library`).

<details>
<summary>More screenshots</summary>

A checked order entered in the simulated sales system:

![Entering a checked order in the simulated sales system](docs/inbox-sales.png)

The reminder draft 24 hours after an unpaid order:

![Unpaid orders: the reminder draft 24 hours after the order](docs/inbox-unpaid.png)

The Polish demo shop. The customer did not name the connection, only that the pipes are 5 cm apart:

![Polish demo: email order with the connection read from the customer's description](docs/inbox-pl.png)

</details>

## Safety rules

A wrong reply costs more than a missing one, so the desk stops when it is not sure. All of this is covered by tests:

- Spam, empty, unclear and "will get back" messages never get a draft, and neither does an order with a problem, a missing product detail or no payment method.
- A draft is made only when every sentence was understood. An order with "can the courier carry it upstairs?" at the end goes to a person, with that sentence quoted.
- A message that matches nothing well goes to "unclear" instead of a wrong guess.
- A typo is only corrected in words of five letters or more and is always shown as a note. A mistyped colour finish ("white mtat") is asked for, never read as the shorter colour.
- In a list, a line that fits two products, or repeats a detail with another value, stops the draft.
- Unknown input (binary, emoji, 200,000 characters, a repeated word) never crashes and never gets a draft.

## Measured results

| What was measured | Result |
| --- | --- |
| Five simulated days of 1,000 generated messages | 99.6-99.9% sorted right, 495 of 495 planted order mistakes caught, 0 wrong drafts |
| 66 everyday messages the rules had never seen | 49 sorted right by the rules alone, 10 left as "unclear", 7 in a wrong category; 0 drafts in the inbox |
| 50 everyday messages, before and after tuning | 31, then 48 sorted right; 0 wrong drafts both times |
| 46 clear orders written as lists, forms and tables, before and after tuning | 36, then 46 read right; 0 wrong drafts both times |

Generated messages share the habits of their generator, so the second row says more about new mail than the first. The sets are small and made up: they show the method, not a guarantee. [All sets, and what each one changed in the program](docs/measured-results.md).

## How it works

Python 3.11+ and its standard library (`re`, `tomllib`, `sqlite3`), Flask for the local panel, plain HTML and JavaScript for the pages, pytest and ruff in GitHub Actions. The browser demo runs the same package with [Pyodide](https://pyodide.org) on GitHub Pages.

| Step | Files |
| --- | --- |
| HTML and tables become plain lines | [`plain.py`](orderdesk/plain.py), [`tables.py`](orderdesk/tables.py) |
| Weighted phrases pick the category; quoted replies are ignored | [`triage.py`](orderdesk/triage.py) |
| Products and their details are found anywhere in the text and checked | [`extract.py`](orderdesk/extract.py) |
| Sentences that nothing accounts for are found | [`unread.py`](orderdesk/unread.py) |
| All of it is joined: draft, proposed reply or no reply | [`desk.py`](orderdesk/desk.py), [`composer.py`](orderdesk/composer.py) |
| Orders, payments and reminders | [`sales.py`](orderdesk/sales.py) |
| Messages with known answers, and the scored day | [`mailgen.py`](orderdesk/mailgen.py), [`simulate.py`](orderdesk/simulate.py) |
| Panel and browser demo | [`app.py`](orderdesk/app.py), [`web-demo/`](web-demo/README.md) |

A shop is a folder, so the same code runs both demo shops ([`data/demo`](data/demo), [`data/demo-pl`](data/demo-pl)):

- `shop.toml`: name, language, email style, rule limits, colour aliases.
- `catalog.toml`: models with connections and stock colours, size range, valve sets, prices, questions to ask, lead times.
- `triage.toml`: categories with weighted phrases, payment words, and the everyday words a message may contain and still get a draft.
- `replies.toml`: proposed replies and one sentence per problem, with `{placeholders}`.
- `snippets/*.txt`: the texts of the emails, one command per file.
- `inbox/*.txt`: labelled demo messages.

Real shop data would live in `data/private/`, which is git-ignored.

## Install

```bash
git clone https://github.com/EasyK0/OrderDesk.git
cd OrderDesk
python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Use

```bash
python -m orderdesk serve              # http://127.0.0.1:5050 (composer), /inbox (simulated inbox)
python -m orderdesk simulate           # a fictional day, scored
python -m orderdesk "paid trio white 2 weeks"
python -m orderdesk check              # validate the shop data
```

The Polish demo shop is another data folder:

```bash
ORDERDESK_DATA=data/demo-pl python -m orderdesk serve              # Linux, macOS
```

```powershell
$env:ORDERDESK_DATA = "data/demo-pl"; python -m orderdesk serve    # Windows PowerShell
```

### The composer

Type `transfer duo black matt 3-5 weeks` and you get a finished, formatted email: the bank-transfer order opening, the valve-set introduction, only the black matt price line, the lead time in red, the order desk contact and the sign-off. Snippets are pasted word for word; your facts only select or fill in parts of them. Anything the composer cannot decide becomes a warning, never a guess.

![OrderDesk composer with a warning about a budget valve set on a large order](docs/panel.png)

A snippet is a text file with a short header:

```text
kind: valves
summary: Aqua Duo thermostatic set, 50 mm centre connection
name: Aqua Duo All-in-One valve set
intro: valves
---
@price White, Chrome = 470
@price Black Matt, Black Gloss = 499
Every part comes in the same colour: ...
@ifnocolour 3. Which colour would you like?
```

In the text `**bold**` is bold and `!!text!!` is red bold.

## Tests

```bash
ruff check . && ruff format --check . && pytest -q
```

About 1,300 tests. CI runs them on Python 3.11, 3.13 and 3.15. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE)
