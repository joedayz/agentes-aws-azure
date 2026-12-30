# Evidence: Chapter 25 - cost of the reference architecture

| Key | Value |
|---|---|
| date | 2026-12-30 18:20 |
| python | 3.12.2 |
| model | us.amazon.nova-lite-v1:0 |
| azure model | gpt-5-mini (Global Standard) |
| regions | us-east-1, eastus2 |

## Measured per turn (24 golden cases, Nova Lite)

| measure | value |
|---|---|
| turns measured | 24 |
| input tokens / turn | 1912 |
| output tokens / turn | 101 |
| model calls / turn | 1.79 |
| tool calls / turn | 0.83 |
| duration / turn (mean, p95) s | 1.46, 2.10 |
| telemetry bytes / turn (content off) | 3682 |
| telemetry bytes / turn (content on) | 5302 |
| journal steps / turn | 2.58 |
| audit records / turn | 0.83 |
| state writes / turn (steps + audit + run record) | 6.42 |
| mean KB per write (max step KB) | 0.26 (0.7) |
| state reads / turn | 3.58 |

## Assumptions (not measured, not from a price list)

| name | value | why |
|---|---|---|
| function_memory_gb | 0.50 | memory of the function that runs a turn (both clouds) |
| cosmos_write_ru_per_kb | 6.00 | RU per ~1 KB write with default indexing; Cosmos DB does not publish a fixed value (point reads of 1 KB are 1 RU); measure with x-ms-request-charge |
| azure_tokens_factor | 1.00 | gpt-5-mini tokens per turn relative to the Nova Lite measurement; not measured, different tokenizer and reasoning tokens |

## Cost per turn by component (USD)

| cloud | model | compute | state | telemetry | api | total | model share |
|---|---|---|---|---|---|---|---|
| aws | 0.00013896 | 0.00000994 | 0.00000446 | 0.00000184 | 0.00000100 | 0.00015620 | 89% |
| azure | 0.00067996 | 0.00001939 | 0.00001052 | 0.00001016 | 0.00000350 | 0.00072353 | 94% |

## Monthly cost (USD)

User turns plus 36,720 fixed turns per month (34,560 synthetic probes, 2,160 nightly evaluation turns). Free tiers not applied.

| user turns / month | cloud | model | compute | state | telemetry | api | total | model share |
|---|---|---|---|---|---|---|---|---|
| 10,000 | aws | 6.49 | 0.46 | 0.21 | 0.09 | 0.05 | 7.30 | 89% |
| 10,000 | azure | 31.77 | 0.91 | 0.49 | 0.47 | 0.16 | 33.80 | 94% |
| 100,000 | aws | 19.00 | 1.36 | 0.61 | 0.25 | 0.14 | 21.36 | 89% |
| 100,000 | azure | 92.96 | 2.65 | 1.44 | 1.39 | 0.48 | 98.92 | 94% |
| 1,000,000 | aws | 144.06 | 10.30 | 4.62 | 1.91 | 1.04 | 161.93 | 89% |
| 1,000,000 | azure | 704.93 | 20.10 | 10.91 | 10.54 | 3.63 | 750.10 | 94% |

## Sensitivity at 100,000 turns / month (USD)

| change | aws | azure |
|---|---|---|
| baseline | 21.36 | 98.92 |
| message content in telemetry (Opt-In on) | 21.47 | 99.53 |
| function memory 2 GB instead of 0.5 GB | 25.35 | 106.71 |
| gpt-5-mini uses 2x the measured tokens (reasoning) | 21.36 | 191.88 |
| Cosmos DB writes at 12 RU per KB | 21.36 | 100.24 |

## Prices

Retrieved 2026-12-30 (infra) and from data/prices.json (Bedrock models).

| cloud | item | USD | unit |
|---|---|---|---|
| aws | lambda_request | 2e-07 | per request (Arm) |
| aws | lambda_gb_second | 1.33334e-05 | per GB-second (Arm, first tier) |
| aws | dynamodb_write_request_unit | 6.25e-07 | per write request unit (on-demand) |
| aws | dynamodb_read_request_unit | 1.25e-07 | per read request unit (on-demand) |
| aws | cloudwatch_logs_ingested_gb | 0.5 | per GB of logs ingested (Standard) |
| aws | http_api_request | 1e-06 | per HTTP API request (first 300 M) |
| azure | functions_flex_gb_second | 2.6e-05 | per GB-second (Flex Consumption, on demand) |
| azure | functions_flex_execution | 4e-07 | per execution (Flex Consumption) |
| azure | cosmos_serverless_ru | 2.5e-07 | per request unit (serverless) |
| azure | log_analytics_ingested_gb | 2.76 | per GB ingested (Analytics Logs) |
| azure | apim_consumption_call | 3.5e-06 | per call (Consumption tier) |
| azure | gpt-5-mini_input_1k | 0.00025 | per 1K input tokens (Global Standard) |
| azure | gpt-5-mini_output_1k | 0.002 | per 1K output tokens (Global Standard) |
