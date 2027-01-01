# How it works

## The steps

| Step | Files |
| --- | --- |
| HTML and tables become plain lines | [`plain.py`](../orderdesk/plain.py), [`tables.py`](../orderdesk/tables.py) |
| Weighted phrases pick the category; quoted replies are ignored | [`triage.py`](../orderdesk/triage.py) |
| Products and their details are found anywhere in the text and checked | [`extract.py`](../orderdesk/extract.py) |
| Sentences that nothing accounts for are found | [`unread.py`](../orderdesk/unread.py) |
| All of it is joined: draft, proposed reply or no reply | [`desk.py`](../orderdesk/desk.py), [`composer.py`](../orderdesk/composer.py) |
| Orders, payments and reminders | [`sales.py`](../orderdesk/sales.py) |
| Messages with known answers, and the scored day | [`mailgen.py`](../orderdesk/mailgen.py), [`simulate.py`](../orderdesk/simulate.py) |
| Panel and browser demo | [`app.py`](../orderdesk/app.py), [`web-demo/`](../web-demo/README.md) |

Only words of five letters or more are corrected for typos. Unknown input (binary, emoji, 200,000 characters, a repeated word) never crashes and never gets a draft.

## A shop folder

The demo shops are [`data/demo`](../data/demo) and [`data/demo-pl`](../data/demo-pl). `ORDERDESK_DATA` names the folder to use; your own can go in `data/private/`, which is git-ignored.

- `shop.toml`: name, language, email style, rule limits, colour aliases.
- `catalog.toml`: models with connections and stock colours, size range, valve sets, prices, questions to ask, lead times.
- `triage.toml`: categories with weighted phrases, payment words, and the everyday words a message may contain and still get a draft.
- `replies.toml`: proposed replies and one sentence per problem, with `{placeholders}`.
- `snippets/*.txt`: the texts of the emails, one command per file.
- `inbox/*.txt`: labelled demo messages.

## The composer

Type `transfer duo black matt 3-5 weeks` and you get a finished, formatted email: the bank-transfer order opening, the valve-set introduction, only the black matt price line, the lead time in red, the order desk contact and the sign-off. Snippets are pasted word for word; your facts only select or fill in parts of them. Anything the composer cannot decide becomes a warning, never a guess.

A snippet is a text file with a short header:

```text
kind: valves
summary: Aqua Duo thermostatic set, 50 mm centre connection
name: Aqua Duo All-in-One valve set
intro: valves
---
@price White, Chrome = 470
@price Black Matt, Black Gloss = 499
Have a look at the set:
...
@ifnocolour 3. Which colour would you like?
```

In the text `**bold**` is bold and `!!text!!` is red bold.
