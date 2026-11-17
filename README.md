# OrderDesk

OrderDesk is a simulation of a web shop's order desk: it sorts incoming email, reads and checks orders against the catalogue, and drafts the routine replies from fixed snippets. Nothing is sent: every draft waits for a person.

![Simulated inbox: an order with a budget valve set on a large order is stopped](docs/inbox-check.png)

## Why

This is a personal project based on the order-desk work I did at a radiator web shop: a dozen or more emails a day, orders checked by hand (payment method, valves that fit the connection, colours, products) and typed into the sales system. Most of those emails are fixed text plus a few facts, so OrderDesk does them with plain code: the same result every time, and rules that can be tested.

Everything in this repository is fictional: the shops ("Northwind Radiators" and the Polish "Grzejniki Zorza"), products, prices, customers and messages. Real shop data would live in a separate folder outside the repository (`data/private/` is git-ignored).

## What it does

For each message in the inbox:

1. **Sort it** (`triage`): new order, order by email, order details, confirmation, proof of payment, quote request, product question, change or cancellation, complaint, invoice request, reminder, discount request, customer will get back, returned email (wrong address), spam or unclear. Rules are weighted phrases in `triage.toml`; quoted replies are ignored, Polish letters and word endings do not matter, single typos in long words are tolerated.
2. **Read the order** (`extract`): model, size (`1800x600`, `180x60 cm`, `wysokość 1800, szerokość 600`), colour (with Polish endings and RAL codes), connection, quantity, valve sets, payment, order number and total, in any layout: shop notification, customer's own email, list, running text, HTML.
3. **Check it** against the catalogue: a connection the model is not made with, a valve set that does not fit the connection, a valve colour that is not made or differs from the radiator, valves with an electric radiator, a budget valve set on a large order, a heater on a radiator that cannot take one or with the wrong power for its size, missing size, colour, connection or payment.
   It also catches the customer's own mistakes: a phone number with the wrong number of digits, a mistyped e-mail provider ("gmial.com"), a malformed postcode, two colours for one radiator, two payment methods, an unusual quantity.
4. **Help with the reply**: when nothing needs a person, a draft built from snippets; otherwise the problems in plain sentences, an "ask the customer" line with only what is missing, the valve sets that fit (when the order has none), catalogue facts for product questions, and a summary of what a change request asks for.

5. **Enter it in the sales system** (simulated, SQLite): a clean order card becomes a sales document with catalogue prices, so nothing is retyped by hand. The same order is never entered twice, and a total in the email that differs from the price list is flagged.
6. **Chase what is owed**: a bank-transfer order with no payment 24 hours after it was placed gets a "have you paid, or should we cancel?" draft. A proof of payment naming the order books it; a wrong amount or an unknown order goes to a person.

When something does not match, there is no draft, but there is a **proposed reply** for the person to read and send: it names the problem in the customer's terms and asks the question ("The Aqua Trio set does not fit the Orion with a bottom 50 mm connection; for this radiator we suggest the Aqua Duo or Lumo Angle set. May we change it?"). The texts are the shop's own and can be changed in the panel (`/library`): snippet texts, new snippets, which snippets answer which situation, and the sentence for each problem.

Other everyday cases: a quote request is priced from the price list (drafted only when model, size and colour are all known), a returned email shows the failed address with a likely fix, and an invoice request has its tax number (NIP) check digit verified.

![Unpaid orders: the reminder draft 24 hours after the order](docs/inbox-unpaid.png)

Customers rarely name their connection. "Rurki są 5 cm od siebie" or "pipes on both sides" is read as a connection, with a note saying so.

![Entering a checked order in the simulated sales system](docs/inbox-sales.png)

![Polish demo: email order with the connection read from the customer's description](docs/inbox-pl.png)

## Safety rules

All covered by tests:

- Spam, empty, unclear and "will get back" messages never get a draft.
- An order with any problem or missing information never gets a draft.
- A message that matches nothing well goes to "unclear" for a person instead of a wrong guess.
- Unknown input (binary, emoji, 200,000 characters, a repeated word) never crashes and never gets a draft.
- A typo is only corrected in words of five letters or more and is always shown as a note ("nowa" is not read as the model "Nova").
- A mistyped colour finish ("white mtat") is asked for, never read as the shorter colour.
- A payment is booked only when the order number and the amount both match.

## Measured results

The generator in `orderdesk/mailgen.py` writes fictional messages with their right answers and plants mistakes in orders (wrong valve for the connection, colour not made, valves on an electric radiator, a budget set on a large order, missing colour or payment). `orderdesk simulate` runs a whole day and scores it:

```text
$ python -m orderdesk simulate --seed 1 -n 1000
Messages:            1000
Sorted right:        996 (99.6%)
Draft ready:         265 (26.5%)
Needs a person:      605
No reply (spam etc): 130
Planted order mistakes caught: 94/94
Wrong drafts:        0
Entered in sales:    135 (customers resent 25, duplicates stopped 26)
Payments booked:     44 (wrong amounts stopped 6/6)
```

Over five simulated days of 1,000 messages: 99.4-99.9% sorted right, 495/495 planted mistakes caught, no wrong draft, and every resent order stopped before a second order email. The simulation also found a real bug (a typo in the word "total" let a budget set through), which is now fixed and tested.

Generated messages share the generator's habits, so the more honest numbers come from hand-written sets that were written before the rules were tuned on them:

| Held-out set | Before tuning | After |
| --- | --- | --- |
| Orders (`tests/data/realistic_orders.toml`, 20) | 14/20 right, 0 wrong suggestions | 20/20 |
| Connection descriptions (10) | 5/10 right, 0 wrong | 10/10 |
| Change requests (12) | 11/12 | 12/12 |
| Realistic messages, set 2 (30) | 15/30 sorted, 1 wrong | 30/30 |

Misses before tuning went to "missing" or "unclear", not to a wrong answer. These sets are small and written by me, so they show the method rather than a guarantee.

## Run it

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"      # Windows: .venv\Scripts\pip
python -m orderdesk serve              # http://127.0.0.1:5050 (composer), /inbox (simulated inbox)
python -m orderdesk simulate           # a fictional day, scored
python -m orderdesk "paid trio white 2 weeks"
python -m orderdesk check              # validate the shop data
```

The Polish demo shop runs on the same code with another data folder:

```bash
ORDERDESK_DATA=data/demo-pl python -m orderdesk serve
ORDERDESK_DATA=data/demo-pl python -m orderdesk "przelew duo czarny mat 3-5 tyg"
```

## The composer

Type `transfer duo black matt 3-5 weeks` and you get a finished, formatted email: the bank-transfer order opening, the valve-set introduction, only the black matt price line, the lead time in red, the order desk contact and the sign-off. Snippets are pasted word for word; your facts only select or fill in parts of them. Anything the composer cannot decide becomes a warning, never a guess.

![OrderDesk composer](docs/panel.png)

## Data format

A shop is a folder:

- `shop.toml`: name, language, email style, rule limits, colour aliases.
- `snippets/*.txt`: one command per file (kinds: `opening`, `intro`, `valves`, `text`, `footer`).
- `catalog.toml`: models and their connections and stock colours, valve sets (what they fit, colours, budget), connection words and descriptions, questions to ask, lead times.
- `triage.toml`: categories, weighted phrases, payment words.
- `replies.toml`: proposed replies, which snippets answer which situation and one sentence per problem with `{placeholders}`.
- `inbox/*.txt`: labelled demo messages.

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

In a snippet body `**bold**` is bold and `!!text!!` is red bold.

## Roadmap

1. Snippet composer (v0.1) and message triage (v0.2). Done.
2. Order reading and checks, simulated inbox, day simulation, Polish demo shop (v0.3). Done.
3. Simulated sales system: the order card becomes a sales document, so the hand retyping step is modelled too. Done (unreleased).

## Development

```bash
ruff check . && ruff format --check . && pytest -q
```

About 510 tests run in about 20 seconds; CI runs them on Python 3.11 and 3.13.

## License

MIT
