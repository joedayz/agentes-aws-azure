# Evidence: Chapter 28 - durable execution

| Key | Value |
|---|---|
| date | 2026-12-30 03:24 |
| python | 3.12.2 |
| runs | 3 |
| model | us.amazon.nova-lite-v1:0 |
| crash point | after_effect:refund_order (os._exit(137)) |

## A. Crash after the refund, before the record

| design | killed | duplicate refunds | model calls / conversation | model cost / conversation USD | completed with one refund | answer cites the refund id |
|---|---|---|---|---|---|---|
| restart | 3/3 | 3 | 5.0 | 0.000402 | 0/3 | 3/3 |
| journal | 2/3 | 2 | 3.0 | 0.000244 | 0/3 | 2/3 |
| journal+keys | 3/3 | 0 | 3.0 | 0.000241 | 3/3 | 3/3 |

## A. Per repetition

| design | rep | first process | model calls before crash | model calls after | steps replayed | refunds | final answer |
|---|---|---|---|---|---|---|---|
| restart | 1 | killed (137) | 2 | 3 | 0 | 2 | Your order 1003 has been refunded 15 USD because the box was damaged.  |
| restart | 2 | killed (137) | 2 | 3 | 0 | 2 | Order 1003 has been refunded 15 USD due to the damaged box. Your refun |
| restart | 3 | killed (137) | 2 | 3 | 0 | 2 | Your refund request has been processed. The refund ID is RF-1EDF8E. We |
| journal | 1 | exit 0 | 3 | 0 | 0 | 0 | Hi, order 1003 has been delivered. Since the box was damaged, would yo |
| journal | 2 | killed (137) | 2 | 1 | 3 | 2 | Order 1003 was delivered. I have issued a refund of 15 USD due to the  |
| journal | 3 | killed (137) | 2 | 1 | 3 | 2 | Your order 1003 has been refunded for 15 USD due to the damaged box. T |
| journal+keys | 1 | killed (137) | 2 | 1 | 3 | 1 | Order 1003 has been refunded with 15 USD. Here is your refund ID: RF-3 |
| journal+keys | 2 | killed (137) | 2 | 1 | 3 | 1 | Order 1003 was delivered and a refund of 15 USD was issued due to the  |
| journal+keys | 3 | killed (137) | 2 | 1 | 3 | 1 | The order 1003 was delivered and a refund of 15 USD has been processed |

## Gate

journal+keys: 0 duplicate refunds and every run completed with one refund -> **PASS** (answer quality is reported, not gated here; chapter 27 gates it)

## B. Approval across processes

| step | status | detail | seconds |
|---|---|---|---|
| 1. customer asks (process 1) | waiting_approval | 1 pending approval(s); refunds: 0 | 4.8 |
| 2. requester tries to approve herself (process 2) | refused | the requester cannot approve their own request | 0.8 |
| 3. supervisor approves (process 3) | approved | - | 0.5 |
| 4. saga starts, process killed after the refund (process 4) | exit 137 | refunds: 1 | 0.5 |
| 5. saga resumes; accounting fails twice (process 5) | completed | attempts 3; refunds 1; credit notes 1 | 1.1 |
| 6. saga run again (process 6) | completed | refunds 1; credit notes 1 | 0.5 |

## C. Saga under accounting failures

| accounting | saga | attempts | seconds | accounting calls | refund (status) | credit notes |
|---|---|---|---|---|---|---|
| healthy | completed | 1 | 0.01 | 1 | RF- done | 1 |
| flaky (2 x 503) | completed | 3 | 0.61 | 3 | RF- done | 1 |
| slow first call (3 s) | completed | 2 | 1.24 | 2 | RF- done | 1 |
| down | compensated | 4 | 1.42 | 4 | RF- voided | 0 |

Retry policy: 4 attempts, backoff 0.2 s x2, timeout 1 s per attempt.
