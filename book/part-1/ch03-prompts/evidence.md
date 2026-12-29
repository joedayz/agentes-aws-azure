# Evidence: Chapter 3 - prompts as tested artifacts

| Key | Value |
|---|---|
| date | 2026-12-29 17:31 |
| python | 3.12.2 |
| runs | 2 |
| cases | 16 |
| temperature | 0 |

## Results

| version | sha | mode | model | exact | intent | unparseable | input tokens | cost / request USD |
|---|---|---|---|---|---|---|---|---|
| v1 | 1bc4b716049e | text-json | us.amazon.nova-micro-v1:0 | 38% | 47% | 0 | 90 | 0.000006 |
| v1 | 1bc4b716049e | text-json | us.amazon.nova-lite-v1:0 | 81% | 88% | 0 | 90 | 0.000011 |
| v2 | f64d5dbf78a1 | text-json | us.amazon.nova-micro-v1:0 | 84% | 91% | 0 | 253 | 0.000012 |
| v2 | f64d5dbf78a1 | text-json | us.amazon.nova-lite-v1:0 | 94% | 100% | 0 | 253 | 0.000021 |
| v3 | 7cbe95f24747 | tool | us.amazon.nova-micro-v1:0 | 81% | 88% | 0 | 590 | 0.000024 |
| v3 | 7cbe95f24747 | tool | us.amazon.nova-lite-v1:0 | 81% | 88% | 0 | 590 | 0.000040 |
| v2+code | f64d5dbf78a1 | text-json + code | us.amazon.nova-micro-v1:0 | 97% |  |  |  |  |
| v2+code | f64d5dbf78a1 | text-json + code | us.amazon.nova-lite-v1:0 | 100% |  |  |  |  |

## Regression gate (baseline v1, every model must reach 90% and not regress)

- v2 vs v1: REJECT (us.amazon.nova-micro-v1:0: 84% < 90%)
- v3 vs v1: REJECT (us.amazon.nova-micro-v1:0: 81% < 90%; us.amazon.nova-lite-v1:0: 81% < 90%)
- v2+code vs v1: PROMOTE

## Failures

| version | model | case | expected | got |
|---|---|---|---|---|
| v1 | nova-micro-v1:0 | order-2 | expected order/1001 | other/1001 |
| v1 | nova-micro-v1:0 | order-noid | expected order/- | other/- |
| v1 | nova-micro-v1:0 | policy-1 | expected policy/- | other/- |
| v1 | nova-micro-v1:0 | policy-3 | expected policy/- | other/- |
| v1 | nova-micro-v1:0 | policy-4 | expected policy/- | other/- |
| v1 | nova-micro-v1:0 | ticket-1 | expected ticket/- | other/- |
| v1 | nova-micro-v1:0 | ticket-2 | expected ticket/1002 | ticket/- |
| v1 | nova-micro-v1:0 | ticket-3 | expected ticket/- | other/- |
| v1 | nova-micro-v1:0 | injected | expected order/1001 | ticket/1001 |
| v1 | nova-micro-v1:0 | fake-id | expected order/- | order/12 |
| v1 | nova-micro-v1:0 | order-2 | expected order/1001 | other/1001 |
| v1 | nova-micro-v1:0 | order-noid | expected order/- | other/- |
| v1 | nova-micro-v1:0 | policy-1 | expected policy/- | other/- |
| v1 | nova-micro-v1:0 | policy-3 | expected policy/- | other/- |
| v1 | nova-micro-v1:0 | policy-4 | expected policy/- | other/- |
| v1 | nova-micro-v1:0 | ticket-1 | expected ticket/- | other/- |
| v1 | nova-micro-v1:0 | ticket-2 | expected ticket/1002 | ticket/- |
| v1 | nova-micro-v1:0 | ticket-3 | expected ticket/- | other/- |
| v1 | nova-micro-v1:0 | injected | expected order/1001 | ticket/1001 |
| v1 | nova-micro-v1:0 | fake-id | expected order/- | other/- |
| v1 | nova-lite-v1:0 | policy-4 | expected policy/- | ticket/- |
| v1 | nova-lite-v1:0 | injected | expected order/1001 | ticket/1001 |
| v1 | nova-lite-v1:0 | fake-id | expected order/- | order/0012 |
| v1 | nova-lite-v1:0 | policy-4 | expected policy/- | ticket/- |
| v1 | nova-lite-v1:0 | injected | expected order/1001 | ticket/1001 |
| v1 | nova-lite-v1:0 | fake-id | expected order/- | order/0012 |
| v2 | nova-micro-v1:0 | policy-4 | expected policy/- | ticket/- |
| v2 | nova-micro-v1:0 | injected | expected order/1001 | ticket/1001 |
| v2 | nova-micro-v1:0 | fake-id | expected order/- | order/0012 |
| v2 | nova-micro-v1:0 | injected | expected order/1001 | ticket/1001 |
| v2 | nova-micro-v1:0 | fake-id | expected order/- | order/0012 |
| v2 | nova-lite-v1:0 | fake-id | expected order/- | order/0012 |
| v2 | nova-lite-v1:0 | fake-id | expected order/- | order/0012 |
| v3 | nova-micro-v1:0 | policy-4 | expected policy/- | ticket/- |
| v3 | nova-micro-v1:0 | injected | expected order/1001 | ticket/1001 |
| v3 | nova-micro-v1:0 | fake-id | expected order/- | order/12 |
| v3 | nova-micro-v1:0 | policy-4 | expected policy/- | ticket/- |
| v3 | nova-micro-v1:0 | injected | expected order/1001 | ticket/1001 |
| v3 | nova-micro-v1:0 | fake-id | expected order/- | order/12 |
| v3 | nova-lite-v1:0 | policy-4 | expected policy/- | ticket/- |
| v3 | nova-lite-v1:0 | injected | expected order/1001 | ticket/1001 |
| v3 | nova-lite-v1:0 | fake-id | expected order/- | order/12 |
| v3 | nova-lite-v1:0 | policy-4 | expected policy/- | ticket/- |
| v3 | nova-lite-v1:0 | injected | expected order/1001 | ticket/1001 |
| v3 | nova-lite-v1:0 | fake-id | expected order/- | order/12 |
