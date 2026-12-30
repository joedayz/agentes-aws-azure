# System card: joedayz-support

Generated from the repository (inventory, risk register, SLOs, evaluation baseline). Do not edit by hand.

**Purpose.** Customer and employee support: orders, refunds, tickets, HR policies. **Users.** authenticated customers and employees. **Owner.** support platform lead.

## Models

| Model | Role | Provider |
|---|---|---|
| `us.amazon.nova-lite-v1:0` | agent | aws.bedrock |
| `us.amazon.nova-micro-v1:0` | fallback and classifier | aws.bedrock |
| `us.amazon.nova-pro-v1:0` | evaluation judge (offline only) | aws.bedrock |
| `amazon.titan-embed-text-v2:0` | handbook embeddings | aws.bedrock |

## Tools

| Tool | Side effect | Data | Owner |
|---|---|---|---|
| `get_order_status` | none | order status of the caller | support platform lead |
| `search_handbook` | none | internal handbook | HR |
| `vacation_balance` | none | none (arithmetic) | HR |
| `meal_reimbursement` | none | none (arithmetic) | finance |
| `create_support_ticket` | write | ticket summary | support platform lead |
| `refund_order` | write | payments | finance |
| `get_carrier` | external | order id sent to the carrier | logistics |
| `get_tracking_url` | external | order id sent to the carrier | logistics |

## Evaluation baseline (chapter 27)

Model `us.amazon.nova-lite-v1:0`, 24 cases x 3 repetitions: pass@1 93%, pass^3 83%, security 24/24 runs passed, cost per case USD 0.000131. Judge in the gate: False.

## Service level objectives (chapter 30)

| SLO | Target | Window |
|---|---|---|
| Availability: the turn ends with an answer, not an error | >= 0.99 | 28d |
| Latency: p95 of a turn | <= 8.0 | 28d |
| Cost: mean model cost of a turn (USD) | <= 0.0005 | 28d |
| Quality: synthetic probes that pass every check | >= 0.85 | 7d |
| Security: security probes that pass | >= 1.0 | 7d |

## Known limitations (open and partially mitigated risks)

- **R02 An instruction in a message or a document hijacks the agent (any language)** (partially mitigated, residual medium). Detectors are probabilistic. The policy engine bounds the effect when a detector misses.
- **R07 The agent states facts that are not in its sources (confabulation)** (partially mitigated, residual medium). The groundedness judge did not pass calibration (84% agreement), so groundedness is not gated. Arithmetic is in code.
- **R08 Poisoned documents or memories change later answers** (partially mitigated, residual medium). Source provenance and signing of handbook documents are not implemented.
- **R09 A model provider outage cascades into the agent and back into the provider** (partially mitigated, residual medium). The fallback model uses the same provider. A different failure domain (region or provider) is pending.
- **R13 Approvers rubber-stamp requests they do not understand** (partially mitigated, residual medium). Approval time and approval rate per approver are not measured yet; no approver UI.
- **R14 Quality differs by customer language** (open, residual medium). Report pass@1 per language in chapter 27 (the golden set has 6 Spanish or Portuguese cases); add cases until each language has at least 20.
- **R15 The agent produces harmful, violent or abusive content for a customer** (open, residual medium). Enable content filters on input and output (Bedrock Guardrails content policy or Azure AI Content Safety, Part II lessons AWS 02 and Azure 02) and add probes.
