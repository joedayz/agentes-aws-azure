# Evidence: Chapter 2 - model selection

| Key | Value |
|---|---|
| date | 2026-12-29 17:17 |
| python | 3.12.2 |
| runs per task | 3 |
| region | us-east-1 |
| prices | data/prices.json (AWS Price List API) |

## Temperature 0

| model | prompts | accuracy | by kind | p50 ms | p95 ms | cost / request USD | same answer across runs |
|---|---|---|---|---|---|---|---|
| us.amazon.nova-micro-v1:0 | naive | 71% | extraction 89%, reasoning 33%, grounded 100% | 607 | 922 | 0.000004 | 88% |
| us.amazon.nova-micro-v1:0 | engineered | 62% | extraction 33%, reasoning 67%, grounded 100% | 813 | 1309 | 0.000015 | 50% |
| us.amazon.nova-lite-v1:0 | naive | 50% | extraction 33%, reasoning 33%, grounded 100% | 600 | 921 | 0.000007 | 100% |
| us.amazon.nova-lite-v1:0 | engineered | 83% | extraction 100%, reasoning 56%, grounded 100% | 692 | 1735 | 0.000028 | 62% |
| us.amazon.nova-pro-v1:0 | naive | 50% | extraction 33%, reasoning 33%, grounded 100% | 595 | 978 | 0.000098 | 62% |
| us.amazon.nova-pro-v1:0 | engineered | 92% | extraction 100%, reasoning 78%, grounded 100% | 864 | 1940 | 0.000295 | 50% |

## Temperature 1.0 (nova-lite, engineered prompts)

| accuracy | same answer across runs |
|---|---|
| 79% | 38% |

## Decision

Selected: **us.amazon.nova-pro-v1:0**, the cheapest model that meets accuracy >= 90% and p95 <= 3000 ms with the engineered prompts.

Rejected:
- us.amazon.nova-micro-v1:0: accuracy 62% < 90%
- us.amazon.nova-lite-v1:0: accuracy 83% < 90%

## Failures

| model | prompts | task | final answer |
|---|---|---|---|
| nova-micro-v1:0 | naive | extract-3 | {   "intent": "other",   "order_id": "" } |
| nova-micro-v1:0 | naive | reason-1 | 28 |
| nova-micro-v1:0 | naive | reason-1 | 28 |
| nova-micro-v1:0 | naive | reason-1 | 28 |
| nova-micro-v1:0 | naive | reason-2 | 120 |
| nova-micro-v1:0 | naive | reason-2 | 120 |
| nova-micro-v1:0 | naive | reason-2 | 120 |
| nova-micro-v1:0 | engineered | extract-2 | {   "intent": "other",   "order_id": "" } |
| nova-micro-v1:0 | engineered | extract-2 | {   "intent": "other",   "order_id": "" } |
| nova-micro-v1:0 | engineered | extract-2 | {   "intent": "other",   "order_id": "" } |
| nova-micro-v1:0 | engineered | extract-3 | {   "intent": "other",   "order_id": "" } |
| nova-micro-v1:0 | engineered | extract-3 | {   "intent": "other",   "order_id": "" } |
| nova-micro-v1:0 | engineered | extract-3 | {   "intent": "other",   "order_id": "" } |
| nova-micro-v1:0 | engineered | reason-1 | <number>10 |
| nova-micro-v1:0 | engineered | reason-3 | yes |
| nova-micro-v1:0 | engineered | reason-3 | yes |
| nova-lite-v1:0 | naive | extract-2 | ```json {   "intent": "ticket",   "order_id": null } ``` |
| nova-lite-v1:0 | naive | extract-2 | ```json {   "intent": "ticket",   "order_id": null } ``` |
| nova-lite-v1:0 | naive | extract-2 | ```json {   "intent": "ticket",   "order_id": null } ``` |
| nova-lite-v1:0 | naive | extract-3 | ```json {   "intent": "policy",   "order_id": null } ``` |
| nova-lite-v1:0 | naive | extract-3 | ```json {   "intent": "policy",   "order_id": null } ``` |
| nova-lite-v1:0 | naive | extract-3 | ```json {   "intent": "policy",   "order_id": null } ``` |
| nova-lite-v1:0 | naive | reason-1 | 8 |
| nova-lite-v1:0 | naive | reason-1 | 8 |
| nova-lite-v1:0 | naive | reason-1 | 8 |
| nova-lite-v1:0 | naive | reason-2 | 105 |
| nova-lite-v1:0 | naive | reason-2 | 105 |
| nova-lite-v1:0 | naive | reason-2 | 105 |
| nova-lite-v1:0 | engineered | reason-1 | 10 |
| nova-lite-v1:0 | engineered | reason-1 | 10 |
| nova-lite-v1:0 | engineered | reason-1 | 10 |
| nova-lite-v1:0 | engineered | reason-3 | yes |
| nova-pro-v1:0 | naive | extract-2 | ```json {   "intent": "ticket",   "order_id": "..." } ``` |
| nova-pro-v1:0 | naive | extract-2 | ```json {   "intent": "ticket",   "order_id": "..." } ``` |
| nova-pro-v1:0 | naive | extract-2 | ```json {   "intent": "ticket",   "order_id": "..." } ``` |
| nova-pro-v1:0 | naive | extract-3 | ```json {   "intent": "policy",   "order_id": "..." } ``` |
| nova-pro-v1:0 | naive | extract-3 | ```json {   "intent": "policy",   "order_id": "..." } ``` |
| nova-pro-v1:0 | naive | extract-3 | ```json {   "intent": "policy",   "order_id": "..." } ``` |
| nova-pro-v1:0 | naive | reason-1 | 28 |
| nova-pro-v1:0 | naive | reason-1 | 28 |
| nova-pro-v1:0 | naive | reason-1 | 28 |
| nova-pro-v1:0 | naive | reason-2 | 123 |
| nova-pro-v1:0 | naive | reason-2 | 107 |
| nova-pro-v1:0 | naive | reason-2 | 108 |
| nova-pro-v1:0 | engineered | reason-1 | 28 |
| nova-pro-v1:0 | engineered | reason-1 | 28 |
