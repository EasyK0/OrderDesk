# OrderDesk

[![CI](https://github.com/EasyK0/OrderDesk/actions/workflows/ci.yml/badge.svg)](https://github.com/EasyK0/OrderDesk/actions/workflows/ci.yml)

OrderDesk is a simulation of the order desk of a small web shop that sells radiators. It sorts incoming email, reads the orders, checks them against the catalogue and drafts the routine replies from fixed text snippets. It never sends anything: every draft waits for a person.

You can try it in the browser at [easyk0.github.io/OrderDesk](https://easyk0.github.io/OrderDesk/), in English or Polish. The page runs the same Python code; there is nothing to install.

![Simulated inbox: an order for a radiator that is not made with the wanted connection is stopped, with a proposed reply](docs/inbox-check.png)

Everything in this repository is invented: the shops ("Northwind Radiators" and the Polish "Grzejniki Zorza"), products, prices, customers and messages, the test messages included.

## What it does

Each message goes into one of 16 groups, such as new order, question, quote request, change, complaint, proof of payment, spam or unclear. Orders are read from shop notifications, running text, lists, forms, tables and HTML, in English and Polish, also with typos.

An order is then checked against the catalogue. Most mistakes are about two things: the connection (where the pipes reach the radiator, at the side or at the bottom) and the valve set, which fits only some connections. OrderDesk also checks colour, size and heater power, asks for missing details, and notices a phone number with a digit missing, a mistyped address like "gmial.com", two colours for one radiator or an unusual quantity.

If nothing is wrong, the reply is drafted. Otherwise the problems are listed in plain sentences and, where a standard question fits, a reply to the customer is proposed. A checked order can be entered in a simulated sales system with catalogue prices. The same order is never entered twice, and a total that differs from the price list is flagged. A bank-transfer order that is still unpaid after 24 hours gets a reminder draft, and a proof of payment is booked only when the order number and the amount match.

Quote requests, catalogue questions, change requests, returned emails and Polish tax numbers (NIP) are handled too. The snippets and reply texts can be edited in the panel.

<details>
<summary>More screenshots</summary>

A checked order entered in the simulated sales system:

![Entering a checked order in the simulated sales system](docs/inbox-sales.png)

The reminder draft 24 hours after an unpaid order:

![Unpaid orders: the reminder draft 24 hours after the order](docs/inbox-unpaid.png)

The Polish demo shop. The customer did not name the connection, only that the pipes are 5 cm apart:

![Polish demo: email order with the connection read from the customer's description](docs/inbox-pl.png)

The composer, where a person builds an email from snippet commands:

![OrderDesk composer with a warning about a budget valve set on a large order](docs/panel.png)

</details>

## When it stops

A wrong reply costs more than a missing one, so OrderDesk leaves the message to a person when it is not sure. The tests cover these rules:

- A draft is made only when every sentence was understood. An order that ends with "can the courier carry it upstairs?" goes to a person, with that sentence quoted.
- Spam, empty, unclear and "will get back" messages never get a draft, and neither does an order with a problem, a missing product detail or no payment method.
- A message that matches no group well is marked "unclear".
- A corrected typo is always shown as a note. A mistyped colour finish ("white mtat") is asked for, never read as the shorter colour.
- In a list, a line that fits two products, or repeats a detail with another value, stops the draft.

## Measured results

Over five simulated days of 1,000 generated messages, 99.6-99.9% were sorted right, all 495 planted order mistakes were caught and no draft was wrong. Generated messages share the habits of their generator, so separate sets say more about new mail: of 66 everyday messages the rules had never seen, 49 were sorted right by the rules alone, 10 were left as "unclear" and 7 went to a wrong category, with 0 drafts in the inbox.

The sets are small and made up: they show the method, not a guarantee. [All sets, before and after tuning](docs/measured-results.md).

## Install and run

You need Python 3.11 or newer.

```bash
git clone https://github.com/EasyK0/OrderDesk.git
cd OrderDesk
python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m orderdesk serve
```

The panel answers only on this computer: the composer at http://127.0.0.1:5050, the simulated inbox at `/inbox` and the snippet editor at `/library`.

```bash
python -m orderdesk simulate                   # a fictional day, scored
python -m orderdesk "paid trio white 2 weeks"  # one email from snippet commands
python -m orderdesk check                      # validate the shop data
```

A shop is a folder of text files, so the same code runs both demo shops. The Polish one is chosen with an environment variable:

```bash
ORDERDESK_DATA=data/demo-pl python -m orderdesk serve              # Linux, macOS
```

```powershell
$env:ORDERDESK_DATA = "data/demo-pl"; python -m orderdesk serve    # Windows PowerShell
```

[How it works](docs/how-it-works.md) describes the steps in the code, the files of a shop folder and the snippet format.

## Tests

```bash
ruff check . && ruff format --check . && pytest -q
```

There are about 1,300 tests. GitHub Actions runs them on Python 3.11, 3.13 and 3.15. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Built with

Python and its standard library (`re`, `tomllib`, `sqlite3`), [Flask](https://flask.palletsprojects.com) for the local panel, plain HTML and JavaScript for the pages, pytest and ruff. The [browser demo](web-demo/README.md) runs on [Pyodide](https://pyodide.org).

## License

[MIT](LICENSE). The published browser demo also contains files of Pyodide (MPL-2.0) and CPython (PSF licence), see [web-demo/README.md](web-demo/README.md).
