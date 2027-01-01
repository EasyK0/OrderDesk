# Measured results

How well OrderDesk sorts mail, reads orders and avoids wrong replies, and how that was measured. All messages are invented. A short version is in the [README](../README.md#measured-results).

## Simulated days

The generator in [`orderdesk/mailgen.py`](../orderdesk/mailgen.py) writes messages with their right answers and plants mistakes in orders (wrong valve for the connection, colour not made, valves on an electric radiator, a budget set on a large order, missing colour or payment). `orderdesk simulate` runs a whole day and scores it:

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

Over five simulated days of 1,000 messages (seeds 1 to 5): 99.6-99.9% sorted right, 21-25% with a draft ready, 495/495 planted mistakes caught, no wrong draft, and every resent order stopped before a second order email. The simulation also found a real bug (a typo in the word "total" let a budget set through), which is now fixed and tested.

## Separate test sets

Generated messages share the generator's habits, so the more honest numbers come from separate sets in [`tests/data`](../tests/data), each scored once before the rules were tuned on it:

| Held-out set | Before tuning | After |
| --- | --- | --- |
| Everyday and rarer mail (`realistic_messages.txt` and `realistic_messages_2.txt`, 66) | 49/66 sorted by the rules alone, 10 left as "unclear", 7 in a wrong category; 0 drafts in the inbox | rules not changed |
| Orders (`realistic_orders.toml`, 20) | 14/20 right, 0 wrong suggestions | 20/20 |
| Connection descriptions (`connection_descriptions.toml`, 10) | 5/10 right, 0 wrong | 10/10 |
| Change requests (`change_messages.toml`, 12) | 11/12 | 12/12 |
| Customers who add something (`orders_with_extras.toml`, 40) | 17/40 sorted, 7 wrong drafts | 40/40, 0 wrong drafts |
| Everyday mail, written without seeing the rules (`everyday_mail.toml`, 50) | 31/50 sorted, 0 wrong drafts, 4 of 20 possible drafts made | 48/50, 0 wrong drafts, 16 of 20 made |
| Orders as a list or a form (`orders_as_lists.toml`, 24) | 12 of 18 clear orders read right, 2 drafted, 0 wrong drafts | 18 of 18, 16 drafted, 0 wrong drafts |
| Lists, 18 of them only look like an order (`lists_and_lookalikes.toml`, 32) | 11 of 14 clear orders read right, 3 drafted, 0 wrong drafts | 14 of 14, 7 drafted, 0 wrong drafts |
| Tables with a header row, 16 of them only look like an order (`orders_as_tables.toml`, 30) | 13 of 14 clear orders read right, 1 drafted, 0 wrong drafts | 14 of 14, 5 drafted, 0 wrong drafts |

**The 66 messages** were written in January 2027 from the list of categories and the demo catalogue only, without looking at the rules. They ramble, mix topics and have typos. The rules were not changed for them: the test keeps the first score as its limit, and the seven messages in a wrong category stay in the set. In the inbox none of the 66 gets a draft (the sales book knows none of the orders they mention), so none of the seven gets a wrong reply, but the easy ones have to be answered by a person too.

**The set of 40** found the seven wrong drafts of version 0.4.2: standard replies to customers who had also asked for something else. That led to the rule that every sentence must be understood. On the 50 new messages version 0.4.2 made 4 wrong drafts and the new rule none, but it also stopped 16 of the 20 replies that would have been fine; adding everyday words brought back 11 of them. That is the intended trade: a reply that was not drafted takes a minute to write, a wrong one has to be explained to the customer.

**Lists.** Version 0.5.0 read none of the 18 clear orders in the first list set. The second one was written after the rules were tuned on the first, to see whether a list with a complaint, a condition or a "not yet" in it could slip through; none did.

**Tables.** Version 0.5.2 read 2 of the 14 clear orders in the table set and drafted none. Four of the nine that still wait for a person name a budget valve set without the order total; the others say something else around the table ("I have already paid online").

These sets are small and made up, so they show the method rather than a guarantee.
