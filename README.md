# OrderDesk

OrderDesk is a simulation of a web shop's order desk: it sorts incoming email, reads and checks orders against the catalogue, and drafts the routine replies from fixed snippets. Nothing is sent: every draft waits for a person.

**Try it in your browser: [easyk0.github.io/OrderDesk](https://easyk0.github.io/OrderDesk/)** (English and Polish; the same Python code, nothing to install).

![Simulated inbox: an order for a radiator that is not made with the wanted connection is stopped, with a proposed reply](docs/inbox-check.png)

## Why

This is a personal project based on the order-desk work I did at a radiator web shop: a dozen or more emails a day, orders checked by hand (payment method, valves that fit the connection, colours, products) and typed into the sales system. Most of those emails are fixed text plus a few facts, so OrderDesk does them with plain code: the same result every time, and rules that can be tested.

Everything in this repository is invented: the shops ("Northwind Radiators" and the Polish "Grzejniki Zorza"), products, prices, customers and messages, the test messages included. Real shop data would live in a separate folder outside the repository (`data/private/` is git-ignored).

## What it does

For each message in the inbox:

1. **Sort it** (`triage`): new order, order by email, order details, confirmation, proof of payment, quote request, product question, change or cancellation, complaint, invoice request, reminder, discount request, customer will get back, returned email (wrong address), spam or unclear. Rules are weighted phrases in `triage.toml`; quoted replies are ignored, Polish letters and word endings do not matter, single typos in long words are tolerated.
2. **Read the order** (`extract`): model, size (`1800x600`, `180x60 cm`, `wysokość 1800, szerokość 600`, `1800 high, 600 wide`), colour (with Polish endings and RAL codes), connection, quantity, valve sets, payment, order number and total, in any layout: shop notification, customer's own email, list or form with one detail per line, table with a header row, running text, HTML. In a list each line goes to its product, in a table each column gives one detail of the product in that row; when it is not clear which product is meant, a person decides.
3. **Check it** against the catalogue: a connection the model is not made with, a valve set that fits none of the radiators it could be for, a valve colour that is not made or differs from the radiator, a size outside the range the shop sells, valves with an electric radiator, a budget valve set on a large order, a heater on a radiator that cannot take one or with the wrong power for its size, missing size, colour, connection or payment.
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
- A draft is made only when every sentence was understood. An order with "can the courier carry it upstairs?" at the end, or a confirmation with "but in black, please", goes to a person, with that sentence quoted.
- A message that matches nothing well goes to "unclear" for a person instead of a wrong guess.
- Unknown input (binary, emoji, 200,000 characters, a repeated word) never crashes and never gets a draft.
- A typo is only corrected in words of five letters or more and is always shown as a note ("nowa" is not read as the model "Nova").
- A mistyped colour finish ("white mtat") is asked for, never read as the shorter colour.
- In a list, a line that fits two products, or repeats a detail with another value, stops the draft.
- A payment is booked only when the order number (the shop's or our document number) and the amount both match.

## Measured results

The generator in `orderdesk/mailgen.py` writes fictional messages with their right answers and plants mistakes in orders (wrong valve for the connection, colour not made, valves on an electric radiator, a budget set on a large order, missing colour or payment). `orderdesk simulate` runs a whole day and scores it:

```text
$ python -m orderdesk simulate --seed 1 -n 1000
Messages:            1000
Sorted right:        997 (99.7%)
Draft ready:         247 (24.7%)
Needs a person:      624
No reply (spam etc): 129
Planted order mistakes caught: 94/94
Wrong drafts:        0
Entered in sales:    123 (customers resent 25, duplicates stopped 26)
Payments booked:     43 (wrong amounts stopped 6/6)
```

Over five simulated days of 1,000 messages: 99.6-99.9% sorted right, 21-25% with a draft ready, 495/495 planted mistakes caught, no wrong draft, and every resent order stopped before a second order email. The simulation also found a real bug (a typo in the word "total" let a budget set through), which is now fixed and tested.

Generated messages share the generator's habits, so the more honest numbers come from separate sets, each scored once before the rules were tuned on it:

| Held-out set | Before tuning | After |
| --- | --- | --- |
| Orders (`tests/data/realistic_orders.toml`, 20) | 14/20 right, 0 wrong suggestions | 20/20 |
| Connection descriptions (10) | 5/10 right, 0 wrong | 10/10 |
| Change requests (12) | 11/12 | 12/12 |
| Everyday and rarer mail (`realistic_messages.txt` and `realistic_messages_2.txt`, 66) | 49/66 sorted, 10 left as "unclear", 7 in a wrong category, 0 drafts | rules not changed |
| Customers who add something (`desk_round15.toml`, 40) | 17/40 sorted, 7 wrong drafts | 40/40, 0 wrong drafts |
| Everyday mail, written without seeing the rules (`desk_round16.toml`, 50) | 31/50 sorted, 0 wrong drafts, 4 of 20 possible drafts made | 48/50, 0 wrong drafts, 16 of 20 made |
| Orders as a list or a form (`desk_round17.toml`, 24) | 12 of 18 clear orders read right, 2 drafted, 0 wrong drafts | 18 of 18, 16 drafted, 0 wrong drafts |
| Lists, 18 of them only look like an order (`desk_round18.toml`, 32) | 11 of 14 clear orders read right, 3 drafted, 0 wrong drafts | 14 of 14, 7 drafted, 0 wrong drafts |
| Tables with a header row, 16 of them only look like an order (`desk_round19.toml`, 30) | 13 of 14 clear orders read right, 1 drafted, 0 wrong drafts | 14 of 14, 5 drafted, 0 wrong drafts |

The set of 40 found the seven wrong drafts of version 0.4.2: standard replies to customers who had also asked for something else. That led to the rule that every sentence must be understood. On the 50 new messages version 0.4.2 made 4 wrong drafts and the new rule none, but it also stopped 16 of the 20 replies that would have been fine; adding everyday words brought back 11 of them. That is the intended trade: a reply that was not drafted takes a minute to write, a wrong one has to be explained to the customer.

Version 0.5.0 read none of the 18 clear orders in the first list set. The second one was written after the rules were tuned on the first, to see whether a list with a complaint, a condition or a "not yet" in it could slip through; none did.

Version 0.5.2 read 2 of the 14 clear orders in the table set and drafted none. Four of the nine that still wait for a person name a budget valve set without the order total; the others say something else around the table ("I have already paid online").

These sets are small and made up, so they show the method rather than a guarantee.

## Run it

```bash
python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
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
- `catalog.toml`: models and their connections and stock colours, the size range, valve sets (what they fit, colours, budget), connection words and descriptions, questions to ask, lead times.
- `triage.toml`: categories, weighted phrases, payment words, and under `[understood]` the everyday words a message may contain and still get the standard reply. Without that table the every-sentence check is off.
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
3. Simulated sales system: the order card becomes a sales document, so the hand retyping step is modelled too (v0.4). Done.
4. Drafts only when every sentence was understood, demo in the browser (v0.5). Done.

## Development

```bash
ruff check . && ruff format --check . && pytest -q
```

About 1,290 tests run in about a minute; CI runs them on Python 3.11, 3.13 and 3.15.

## License

MIT
