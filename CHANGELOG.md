# Changelog

## [Unreleased]

### Changed
- Sample messages in the tests and the browser demo use 555 phone numbers only.
- The browser demo is published with a notice of the licences of Pyodide and CPython.
- The README is shorter; the code steps, the shop folder and the snippet format moved to `docs/how-it-works.md`.
- Test sets and test files are named by subject, and the version number is only in `pyproject.toml` (`orderdesk.__version__` is gone).

### Fixed
- The Polish demo showed the lead time with two full stops ("5-7 tyg.."). The catalogue now says "5-7 tygodni".
- The hints for quotes, complaints and discount requests, in both demo shops, now match what the desk prepares. They named a snippet that does not exist and said there was no reply where one is proposed.

## [0.5.7] - 2027-01-01

### Changed
- The two sets of realistic messages (`realistic_messages.txt` and `realistic_messages_2.txt`, 66 messages) were replaced by new messages and scored once: 49 of 66 sorted right, 10 left as "unclear", 7 in a wrong category, no draft in the inbox. The rules were not changed for them. The limit in the test is now this first score, and the seven misses stay in the set.
- New reply texts in both demo shops (the snippets, the sentences in `replies.toml`, the price words and the sign-off). What they tell and ask the customer is the same.
- The README is shorter, with the Windows form of `ORDERDESK_DATA`. The full results moved to `docs/measured-results.md`.
- New screenshots of the current pages and texts.

### Fixed
- Two requests at the same moment, for example the inbox open in two tabs, could end in an error page or miss an order that was already entered. The sales book read its database from several threads at once; reading now waits its turn like writing. New test with eight threads.
- Sizes were never checked against the catalogue, so an order for "Vega 2999x2999" got a ready draft and could be entered as a sale. Both demo catalogues now have a fictional size range (`[sizes]`: height 400-2200 mm, width 150-1000 mm). A size outside it is flagged in the order card, gets no draft and no sales document, and for an order the proposed reply tells the customer which sizes are possible (new sentence `size` in `replies.toml`). A size with the width written first (600x1800) is fine. A catalogue without `[sizes]` works as before. No message in the test sets, demo samples and five simulated days got a different answer.

## [0.5.6] - 2026-12-25

### Fixed
- The Polish shop called a heater "Heater" in its e-mails to customers (quotes and the question about an unusual quantity) and on the sales document. The name now comes from the shop's catalogue (`name` in `[heaters]`); without one it stays "Heater". The Polish question about an unusual quantity is worded so that the name of any product fits in it. A test checks that no e-mail of the Polish shop has English words in it.

## [0.5.5] - 2026-12-25

### Fixed
- The Polish browser demo showed its checks, catalogue facts, change requests, composer warnings and snippet editor errors in English, and connections as codes ("side"). They are in Polish now. The texts are in `web-demo/notes-pl.toml`; a test checks that every note has a translation and that every translation is still used. The English demo and the program itself are unchanged.

## [0.5.4] - 2026-12-25

### Fixed
- A product that was crossed out in an HTML e-mail was read as ordered and could end up in a draft. Crossed-out text is no longer read, and a person is told that something was crossed out. "~~1600x600~~ 1800x600" is read as the second size.
- The price of one piece was taken for the order total when no total was stated, so three radiators at 900 zł passed the limit of 1000 zł for a budget valve set. An amount beside a product, "price", "each" or "shipping", or alone on its line, is now a price: the total counts as missing, unless one price is already over the limit.
- An electric radiator with a heater was flagged when the order also had a radiator that is not electric. The heater now belongs to the electric one when it is named after it, or when the number of heaters is stated and there are not more of them than electric radiators.
- In a table with a "Valves" or "Heater" column before "Qty", the quantity of the row went to the valves or the heater instead of the radiator.
- Crossed-out text in a table of a quoted earlier message lost its quote mark.

## [0.5.3] - 2026-12-25

### Added
- Orders in a table with a header row are read column by column: a bare "2" under "Qty" is the quantity of the product in that row. It works for HTML tables and for text with `|`, tabs, aligned spaces, `;` or `,` between the cells, with the columns in any order and Polish or English names ("Wys. [cm]", "Size (H x W)", "Podł.", "Liczba sztuk"). Until now such a table always went to a person.
- A person still decides when a row has no product or no plain quantity ("-", "2-3", "3*"), a cell is missing, there are two quantity columns, a column has an unknown name and says something, the "Total" is not the sum of the rows, or a row is crossed out.
- A price column is not taken for the order total. Tables in a quoted earlier message are ignored, like the rest of the quote.
- Contact details can be a table too ("Payment | bank transfer"), and "recipient" or "odbiorca" before a name is understood.
- A new test set, `orders_as_tables.toml` (30 e-mails with tables, 16 of them only look like an order), with the results in the README.

## [0.5.2] - 2026-12-25

### Fixed
- The first name Ryszard counted as a word for a scratch ("rysa"), so his mails looked like complaints.
- An order for two radiators with a valve set for one of them was flagged because the set does not fit the other. A set now belongs to the radiator it fits, in its colour. When the number of sets is not stated, or there are more sets than radiators that take them, a person decides as before.
- "2 sets" or "2 zestawy" after the name of a valve set was read as one set.

## [0.5.1] - 2026-12-25

### Added
- Orders written as a list or a form, one detail per line, are read as products: "Model: Vega", "Size - 1800x600", "Colour = white", "Qty.... 2", a label with its value on the next line, or no labels at all. Each line goes to its product, also with several products and valve sets in one message.
- When it is not clear which product a line belongs to ("2 pcs" between two radiators, a second colour further down), a person decides: `Not clear which product "..." belongs to.`
- Sizes written as "h 1800, w 600", "1800 high, 600 wide" or "1800 by 600", in either order, on two lines and in cm.
- A message with a product, its size, a payment method and a delivery address is sorted as an order even when no word says so. If it says anything more, it is marked as not certain and goes to a person.
- More everyday wording: "przy odbiorze", "płacę online", "odbiorca", "PEX-AL", "czarny błyszczący".
- Two new test sets, `orders_as_lists.toml` (24 lists) and `lists_and_lookalikes.toml` (32, of which 18 only look like an order), with the results in the README.

### Fixed
- The draft asked for the delivery address or a phone number that the customer had given without a label ("5 Sample Street, 00-001 Demo City, 600 123 456").
- "2 pcs" on its own line under a product was read as one piece.
- Two sizes or two connections for one product ("1800x600 or 1600x600", "side or bottom 50 mm") got the standard reply with the first one; now they are flagged.
- A quote request that also asked "Can it be bottom centre?" got the quote without an answer: "centre" was taken for the Polish word for price.
- The cells of an HTML table ran together ("ModelVega").

## [0.5.0] - 2026-12-25

### Added
- A draft is made only when every sentence of the message was understood. An extra question, wish or number goes to a person and is quoted in the checks ("Also says: ..."). The words that may appear are in the new `[understood]` table of `triage.toml`; a shop without it works as before.
- Browser demo in English, with a switch to Polish. The sample emails are in `web-demo/samples.json` and tested; `pages.yml` publishes the page from `main`. Uses Pyodide 314.0.8 and loads nothing from other sites.
- Two new test sets: `orders_with_extras.toml` (40 messages) and `everyday_mail.toml` (50), with the results before and after tuning in the README.

### Fixed
- Standard replies to customers who also wrote something else (7 of 40 new messages in 0.4.2).
- An overpayment was answered with "please pay the remaining -500.00 PLN"; it has its own sentence now (`overpaid`).
- A payment is matched by our document number ("SO 0002/2026") and by 4-digit order numbers too.
- "We will pay online" in Polish is no longer read as a proof of payment. "2 komplety" is a quantity.
- A message of 20,000 blank lines froze the panel for half a minute.
- Inbox: "Already entered as ..." was not shown for an order; quick clicks could show one message under the title of another; an order stopped only by an extra sentence can still be entered in the sales system.
- Inbox messages and composer commands can be opened with the keyboard.
- Snippet editor: asks before unsaved changes are lost; refuses a valve set without a price, an unknown colour in a price line, a name that reads as a lead time, and a changed kind.
- A link at the end of a sentence no longer includes the full stop.
- Wrong data sent to the panel's API gives a clear answer (400) instead of an error 500, and can no longer clear all saved replies.

## [0.4.2] - 2026-12-22

### Fixed
- A payment is booked only when the message names exactly one amount in PLN and it matches the order. A message with no amount, several amounts or a foreign currency goes to a person.
- "I do not confirm the order" and "I have not paid yet" no longer get the confirmation or payment reply; a person reads them.
- Amounts such as `1,458.99`, `1.458,99` and `1 458,99` are read correctly everywhere; before, some were read as 1.46 or 458.99.
- Quantities: "2 radiators", "two pieces", "dwa grzejniki" and "2 Vega" are read; a size such as "180 x 60 cm" is not a quantity, and the number of the next product no longer goes to the one before it.
- A quote with two radiators of the same model gives each its own lead time.
- "order 1800x600" is a size, not order number 1800.
- `/api/reminders` accepts a time with a time zone.
- A snippet that a situation, payment method, valve, reminder or another snippet uses cannot be deleted; before, the shop did not load after that. The library asks before deleting.
- The inbox and the browser demo show the warnings of a draft.

## [0.4.1] - 2026-12-16

### Fixed
- A double click on "Enter the order" could enter the order twice or fail with an error: creating a document now runs one at a time. Document numbers continue from the highest number of the year, so a removed document never makes two documents share a number.
- A reply sentence containing the DEL character wrote a `replies.toml` that would not load at the next start; it is now written as `\u007f`.
- A line break in a snippet summary could add or change fields in the snippet file's header; the summary is saved on one line.

## [0.4.0] - 2026-12-09

### Security
- The local panel answers only requests addressed to 127.0.0.1, localhost or ::1 and refuses requests sent by other websites (Origin check), so a web page cannot read or change the snippets through DNS rebinding. Pages also may not be shown in a frame.

### Added
- Proposed replies: a message that needs a person gets a proposed email built from the shop's own texts, never sent or counted as a draft. Orders with a problem (valve set that does not fit, with the sets that do; other colours; heater power, with the power that fits; phone number; postcode; two colours or payment methods; quantity) explain the problem and ask the question; also quotes that need details, complaints (apology and photos), an invalid NIP, a payment with the wrong amount, change requests and chasers. A wrong e-mail address, a customer note or an order already entered get no proposal. The valve-set question lists the sets that fit and asks to swap them in the same colour; the colour question asks whether the valves should stay as ordered.
- The operator's own snippets: `/library` in the panel (and "Formułki" in the browser demo) changes snippet texts, adds new snippets, and sets which snippets answer which situation and the sentence for each problem. Snippets are saved as files in `snippets/`, situations and sentences in the new `replies.toml`; `orderdesk check` validates both. In a proposed reply, snippets can be added or removed by hand with a live preview.
- Browser demo (`web-demo/`): the package runs in Pyodide with clickable example mails for every check, the sales book, a simulated clock, the 24-hour payment reminder and the snippet editor (edits stay in the viewer's browser).
- Customer mistakes the order desk has to catch, each with a plain sentence for the operator and no draft:
  - a phone number with the wrong number of digits (`phone_digits`), a mistyped mail provider in the customer's e-mail ("gmial.com", "wp.p"), a malformed postcode (`postcode`);
  - a quantity of 0 or 10 and more of one product (`unusual_qty`), two colours for one radiator, two payment methods in one message, a mistyped finish ("white mtat") is asked for instead of read as White;
  - heaters (`[heaters]` in the catalogue): a heater on a radiator that cannot run on electricity, a power that is not made, or too strong or too weak for the radiator's size, with the power that fits; heaters are priced in the sales system.
- Returned emails ("bounce" category): never a reply; the address that failed is shown with a likely fix ("probably ...@gmail.com").
- Quotes from the price list: when every product has a model, size and colour, the reply is drafted from the `quote`/`wycena` snippets with prices and lead times; with anything missing, a delivery question or another question, the prices that can be given are shown and a person writes the reply.
- Unpaid orders: a bank-transfer order with no payment `unpaid_hours` (24) after it was entered gets a "have you paid, or should we cancel?" draft (`/api/reminders`, "Unpaid orders" in the inbox). A proof of payment that names the order number books the payment; a wrong amount or an unknown order number is not booked and goes to a person.
- Invoice requests: the tax number (NIP) check digit is verified. Change requests for an order number that is not in the sales system say so.
- `tests/data/customer_mistakes.toml` (23 customer mistakes) and `tests/test_customer_mistakes.py`. Some of the checks were written at the same time as the set, so it is not a before/after measurement for them; for the checks written after it (quantity, postcode, two colours, two payment methods, NIP) it was 18/23 right with 4 wrong drafts before, 23/23 after.
- The day simulation pays for orders that were really entered, plants wrong amounts (all stopped) and checks that a drafted quote prices the radiator that was asked about. It found the "white mtat" bug.
- Simulated sales system (`orderdesk.sales`, SQLite): a checked order card becomes a sales document (`SO 0001/2026`) with catalogue prices, so nobody has to retype it. Only a clean card can be entered, the same order is never entered twice (order number or same message), and a total in the email that differs from the price list is flagged. "Enter the order" button in the inbox, `GET/POST /api/sales`; the database path is `ORDERDESK_DB` (default `.orderdesk/sales.sqlite`, git-ignored).
- An order that is already in the sales system gets no second order email when the customer sends it again (same order number or same text); the desk says which document it is.
- The day simulation now enters clean orders in a simulated sales system and has customers resend some orders; the report shows how many were entered and how many duplicates were stopped.
- On a phone the inbox list is shorter and opening a message scrolls to it.
- Customer notes on an order ("Uwagi klienta: proszę o dostawę po 20.11") stop the standard draft and are shown as a check; empty notes ("brak", "none") are ignored.
- A held-out set (`tests/data/long_threads_and_notes.toml`, 16 messages: long threads, Outlook replies, several questions at once, order notes): 12/16 right and 1 wrong draft before the fixes in this release, 16/16 and none after.
- Fictional price list in both demo catalogues (`[pricing]`: base + per m², 15% for non-standard colours).
- Generated order totals now follow the price list, so clean generated orders enter the sales system without a price warning.
- A new held-out pipeline set (`tests/data/whole_desk.toml`, 22 messages) written before tuning: 19/22 right and 1 wrong draft before the fixes in this release, 22/22 and none after.

### Fixed
- A new held-out set of 16 messages (`tests/data/short_and_unusual_mail.toml`), 12/16 right and 0 wrong drafts before fixes, 16/16 after: a colleague's short note above a forwarded customer message now scores the forwarded body; "confirmed, and I've just paid" was unclear; "W paczce brakowało maskownic" was not read as a complaint; "Could you add … to my order 18440?" was read as a question.
- "We'd like to order …" was unclear; chase messages without Polish letters ("czekam juz 2 tygodnie na odpowiedz") were read as questions; "czy Polar jest w kolorze chrom" gave no catalogue facts.
- A phishing message ("Faktura do zapłaty… kliknij" with links) was sorted as an invoice request: words inside links no longer count, and one word no longer scores several times through typo matching ("faktura", "~faktury", "~fakturę").
- A confirmation that also asks a question ("Potwierdzam. Czy mogę dopłacić za szybszą wysyłkę?") got the standard confirmation draft; it now goes to a person.
- "Poproszę Atlas 1200x500…" was unclear; "poproszę" now counts as an order by email (the order check still asks for what is missing).

## [0.3.0] - 2026-11-17

### Fixed
- A typo in the total ("Rzaem wychodzi 3044 zł") let a budget valve set through on a large order. The largest amount with a currency is now used when no total word is found, and a budget set with no total at all is flagged as missing information. Found by the day simulation.
- The ask line repeated the fitting question that the valve snippet already asks.

### Changed
- The "ask the customer" line goes before the footer, after the order text, instead of after the greeting.
- Triage reasons show word stems as `"uszkodz…"` instead of the raw `uszkodz*` pattern.
- The inbox hides "New batch of fictional mail" when the shop has no generator (Polish demo).
- README rewritten around the simulated inbox, with measured results.
- The mail generator's typos only swap letters; order numbers and sizes are copied by customers, not typed.

### Added
- Triage ignores quoted earlier messages (Polish, English and German reply headers, `>` quotes, forwarded headers).
- Matching ignores Polish letters and case, and `word*` matches any ending (Polish cases).
- One-letter typos are tolerated for long words (not for spam phrases).
- New categories: order by email, order details from the customer, invoice request, customer will get back (no reply), reminder from the customer, discount request.
- `orderdesk.mailgen`: fictional, labelled email generator with noise (no Polish letters, lower case, typos, signatures, quoted replies).
- Two realistic held-out sets (66 messages) with fictional details.
- Order reader (`orderdesk.extract`): finds models, sizes (`1800x600`, `1800 x 600`, `180x60 cm`, `wysokość 1800 ... szerokość 600`), colours (with Polish endings and RAL codes), connection, quantity, valve sets, payment, order number and total anywhere in a message.
- Order check against a fictional catalogue (`data/demo/catalog.toml`): connection the model is not made with, valve set that does not fit the connection, valve colour not made, valve colour different from the radiator, valves on an electric radiator, budget valve set on a large order, missing size, colour, connection, payment or valve set name.
- Typo correction for product, colour and payment words of five letters or more ("Poalr" is read as Polar), with a note; short names are left alone ("nowa" is not "Nova").
- Desk pipeline (`orderdesk.desk`): sort the message, read and check the order, and draft a reply from snippets only when nothing needs a person.
- Simulated inbox page (`/inbox`): demo and generated fictional messages with their category, order card, checks and the draft; "Edit in the composer" opens the draft's commands.
- Order case generator (`mailgen.OrderCases`) that plants known mistakes; tests check every planted mistake is caught and no wrong reply is drafted.
- Connection read from how customers describe their pipes ("5 cm od siebie", "z obu stron", "50mm apart"); 10 held-out descriptions: 5/10 before tuning, 10/10 after, never a wrong connection.
- "Ask the customer" line: one sentence listing only what this order is missing (size, colour, connection, payment, pipe type for valve fittings, phone and address for email orders). It is added to the draft after the greeting.
- Valve offer: when an order has no valves, the sets that fit the connection and colour are suggested (budget sets only under the budget limit), with a link to a draft that includes the offer.
- Catalogue facts for product questions (`orderdesk.answers`): stock or made to order with lead time, connections a model is made with, which valve sets fit, electric versions, valve set connections and colours. Shown in the inbox as "Facts from the catalogue"; nothing is guessed when no product is named.
- Orders with several radiators: products are read in the order of the text and quantities are split between them ("3 szt. grzejnika Vega oraz 2 szt. grzejnika Nova"). Generated multi-radiator orders: 99% of fields right, no wrong suggestion.
- Change reader (`orderdesk.changes`): order number and what the customer wants changed (cancel, refund, colour, size, connection, quantity, address, add or remove an item) with the new value when stated. 12 held-out change messages: 11/12 before tuning, 12/12 after. Shown in the inbox as "Customer wants changed".
- Pasted HTML emails are turned into text (entities, `<br>`, `<blockquote>` kept as a quote so it is ignored); zero-width and direction marks, non-breaking spaces and decomposed Polish letters are cleaned; input is cut at 50,000 characters.
- Stress tests: empty, binary, emoji, 200,000-character and repeated-word messages never crash and never get a draft. 1,000 generated messages are processed in about 4 seconds.
- `orderdesk simulate [--seed N] [-n 200]`: a fictional working day, scored against the generator's right answers (sorted right, drafts ready, planted mistakes caught, wrong drafts). Five days of 1,000 messages: 99.4-99.9% sorted right, 26-30% get a draft, 506/506 planted mistakes caught, 0 wrong drafts.
- Polish demo shop (`data/demo-pl`, fictional "Grzejniki Zorza"): Polish snippets, catalogue, triage labels and command names (`przelew`, `pobranie`, `oplacone`, `potwierdzone`), run with `ORDERDESK_DATA=data/demo-pl`. Same code, other data.
- Shop language setting: Polish lead times with correct plurals (1 tydzień, 2-4 tygodnie, 5-7 tygodni), Polish price lines (`CENA`, `za komplet`, `lub`, `do wyboru`), configurable ask line and triage fallback labels.
- 20 held-out orders (`tests/data/realistic_orders.toml`): 14/20 read right before tuning, 20/20 after, no wrong suggestion at any point.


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
