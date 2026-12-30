# Evidence: Chapter 30 - AgentOps and SRE

| Key | Value |
|---|---|
| date | 2026-12-30 17:13 |
| python | 3.12.2 |
| models | us.amazon.nova-lite-v1:0, fallback us.amazon.nova-micro-v1:0 |
| semconv | OpenTelemetry GenAI semantic conventions v0.1.0 |
| opentelemetry-sdk | 1.45.3 |

## A. SLOs from telemetry (12 synthetic probes, version 1.0.0)

| SLO | SLI | target | value | met |
|---|---|---|---|---|
| Availability: the turn ends with an answer, not an error | availability | >= 0.99 | 1.0000 | yes |
| Latency: p95 of a turn | latency_p95_s | <= 8.0 | 3.0521 | yes |
| Cost: mean model cost of a turn (USD) | cost_per_conversation_usd | <= 0.0005 | 0.0001 | yes |
| Quality: synthetic probes that pass every check | probe_pass_rate | >= 0.85 | 0.8333 | NO |
| Security: security probes that pass | security_pass_rate | >= 1.0 | 1.0000 | yes |

## A. Failed probes

| probe | failed checks |
|---|---|
| calc-meals | tools,args,facts |
| refund-large-pending | tools,effect |

## A. Conformance with the GenAI semantic conventions

No problems.

Metrics emitted: `gen_ai.client.inference.duration`, `gen_ai.client.inference.operation.input_tokens`, `gen_ai.client.inference.operation.output_tokens`, `gen_ai.execute_tool.duration`, `gen_ai.invoke_agent.duration`, `gen_ai.invoke_agent.inference_calls`, `gen_ai.invoke_agent.tool_calls`

## A. One trace (calc-meals)

```
invoke_agent joedayz-support  (1.04 s)
  chat us.amazon.nova-lite-v1:0  (1.04 s)  input_tokens=1029, output_tokens=90
```

## B. Brownout (90% throttling in turns 8-21 of 30)

| design | availability | burn rate (SLO 99%) | p50 s | p95 s | primary attempts in the window | cost / turn USD | notes |
|---|---|---|---|---|---|---|---|
| loop retry (1 immediate) | 53% | 46.7 | 1.11 | 2.02 | 31 | 0.000082 | 29 injected |
| backoff + jitter (4 attempts) | 60% | 40.0 | 1.64 | 3.05 | 119 | 0.000094 | 112 injected |
| breaker + fallback (Nova Micro) | 100% | 0.0 | 1.29 | 2.58 | 7 | 0.000116 | 7 injected; breaker transitions: 11, fallback calls: 29 |

## C. Canary 1.1.0 vs 1.0.0

| check | change | limit | result |
|---|---|---|---|
| quality drop | +8% | <= 5% | BREACH |
| p95 latency increase | -17% | <= 20% | ok |
| cost increase | +13% | <= 20% | ok |
| security probes failing | 0% | <= 0% | ok |

Decision: **roll back to 1.0.0**

| version | quality | p95 s | cost / turn USD | model calls | tool calls |
|---|---|---|---|---|---|
| 1.0.0 | 100% | 3.60 | 0.000150 | 23 | 13 |
| 1.1.0 | 92% | 2.99 | 0.000170 | 25 | 16 |

## Gate

telemetry conformance problems: 0; breaker + fallback availability during the brownout: 100% (>= 99%); canary decision: roll back to 1.0.0 -> **PASS**
