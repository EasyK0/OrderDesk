# Changelog

## [0.2.0] - 2026-11-17

### Added
- Message triage: paste an incoming email and see whether it is a new order, confirmation, proof of payment, quote request, product question, change or cancellation, complaint, spam or unclear, with the phrases that decided it.
- Spam, unclear and empty messages never get suggested commands; a change request inside an order stops the standard order email.
- Payment method read from order notifications (bank transfer, cash on delivery, paid online) to suggest the opening snippet.
- Demo inbox with 24 labelled messages and 35 unseen messages used as a held-out test.
- `orderdesk check` validates the shop data (missing intros, openings without a lead time, valve sets without prices, unknown colours).
- Polish colour words in the demo shop (`biały`, `czarny mat`, `chrom`).

### Fixed
- Amounts with a thousands space (`1 200 pln`) were read as a lead time.
- En and em dashes in lead times (`3 – 5 weeks`) were not recognised.
- A lead time without a unit (`3-5`) was treated as an unknown command; it is now read in the shop's default unit with a note.
- Duplicate commands produced the same block twice.
- Trailing punctuation (`white,` `weeks.`) became unknown commands.
- An opening typed after other commands ended up in the middle of the email.
- Panel messages and the command list were not HTML-escaped.

### Changed
- Warnings for two colours, two lead times, two amounts, numbers without a unit and suspicious lead times (`0 days`, `5-3 weeks`).
- Request size limits on the web panel.


## [0.1.0] - 2026-11-17

### Added
- Snippet composer: build an email from commands, colour, lead time and order amount.
- Rule warnings for unknown commands, two openings, unavailable colours, budget sets above the limit and missing lead time.
- Email-ready HTML with inline styles and a plain-text version.
- Local web panel with live preview and "Copy with formatting".
- Fictional demo shop "Northwind Radiators".
- Tests, ruff and GitHub Actions CI.
