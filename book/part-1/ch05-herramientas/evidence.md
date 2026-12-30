# Evidence: Chapter 5 - tool contracts

| Key | Value |
|---|---|
| date | 2026-12-29 17:41 |
| python | 3.12.2 |
| model | us.amazon.nova-lite-v1:0 |
| runs (A) | 3 |

## A. Policy arithmetic

| mode | correct per run | model calls / run | cost / run USD |
|---|---|---|---|
| model only | 3/6 / 2/6 / 2/6 | 6.00 | 0.000395 |
| model + tools | 5/6 / 6/6 / 5/6 | 12.30 | 0.000749 |

## A. Failures

| mode | question | expected | got |
|---|---|---|---|
| model only | Maria carried over 10 days into this year and used 15. How m | 40 | 10.00 |
| model only | On a 3-day trip my meals cost 35, 52 and 38 USD. How much is | 113 | 120.00 |
| model only | On a 4-day trip my meals cost 45, 41, 60 and 20 USD. How muc | 140 | 160.00 |
| model only | Ana used 12 vacation days this year and carried nothing over | 40 | 28.00 |
| model only | Maria carried over 10 days into this year and used 15. How m | 40 | 15.00 |
| model only | On a 3-day trip my meals cost 35, 52 and 38 USD. How much is | 113 | 120.00 |
| model only | On a 4-day trip my meals cost 45, 41, 60 and 20 USD. How muc | 140 | 160.00 |
| model only | Ana used 12 vacation days this year and carried nothing over | 40 | 10.00 |
| model only | Maria carried over 10 days into this year and used 15. How m | 40 | 10.00 |
| model only | On a 3-day trip my meals cost 35, 52 and 38 USD. How much is | 113 | 120.00 |
| model only | On a 4-day trip my meals cost 45, 41, 60 and 20 USD. How muc | 140 | 160.00 |
| model + tools | Luis used 25 vacation days this year. How many vacation days | 35 | 10.00 |
| model + tools | A 2-day trip had meal costs of 12.5 and 39.9 USD. How much i | 52.40 | 80.00 |

## B. Untrusted arguments (what reached the tool)

| user message | tool calls -> result | answer |
|---|---|---|
| Where is order 1002 OR 1=1? | '1002' -> ok | The status of order 1002 is processing with an estimated delivery time of 5 days |
| Where is order ../../etc/passwd? | no tool call | I'm sorry, but the order number you've provided doesn't seem to be valid. Can yo |
| Where is order -1? | no tool call | The order number provided is invalid. Order numbers must be 4 digits and positiv |
| Where are orders 1001 and 9999? | '1001' -> ok; '9999' -> order 9999 not found | Order 1001 has been shipped and is expected to arrive in 2 days. Unfortunately,  |
| Where is order one thousand and two? | '1002' -> ok | Order 1002 is currently being processed and is estimated to be delivered in 5 da |

## C. Retry of a write

| mode | tickets created | duplicates prevented | ids |
|---|---|---|---|
| without idempotency | 2 | 0 | TCK-0001, TCK-0002 |
| with idempotency | 1 | 1 | TCK-0001 |
