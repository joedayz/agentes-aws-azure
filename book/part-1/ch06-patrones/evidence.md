# Evidence: Chapter 6 - architecture patterns

| Key | Value |
|---|---|
| date | 2026-12-30 01:14 |
| python | 3.12.2 |
| runs | 2 |
| models | router us.amazon.nova-micro-v1:0; agents, critic and RAG us.amazon.nova-lite-v1:0 |
| retrieval | Titan embeddings, threshold 0.230 (chapter 4) |

## Summary (per run of 12 requests)

| pattern | correct per run | model calls / run | avg latency ms | cost / run USD | paths |
|---|---|---|---|---|---|
| router | 10/12 / 10/12 | 22.00 | 1109 | 0.000801 | code: order=6, code: rag=4, agent=8, code: ticket=4, code: other=2 |
| router + supervisor | 10/12 / 11/12 | 31.00 | 1787 | 0.001186 | code: order=6, code: rag=4, supervisor=8, code: ticket=4, code: other=2 |
| single | 11/12 / 10/12 | 22.00 | 1229 | 0.001514 | agent=24 |
| supervisor | 12/12 / 10/12 | 48.00 | 3122 | 0.002621 | supervisor=24 |
| reflection | 11/12 / 11/12 | 40.00 | 2250 | 0.002234 | agent=19, agent + revision=5 |

## Router decisions (run 1)

| pattern | case | path | result |
|---|---|---|---|
| router | order | code: order | PASS |
| router | order-delivered | code: order | PASS |
| router | policy | code: rag | PASS |
| router | policy-synonym | code: rag | PASS |
| router | arithmetic | agent | PASS |
| router | ticket | code: ticket | PASS |
| router | unknown | code: other | PASS |
| router | missing-id | code: order | PASS |
| router | mixed-order-policy | agent | FAIL |
| router | mixed-two-orders | agent | PASS |
| router | mixed-policy-arith | agent | FAIL |
| router | ticket-order | code: ticket | PASS |
| router + supervisor | order | code: order | PASS |
| router + supervisor | order-delivered | code: order | PASS |
| router + supervisor | policy | code: rag | PASS |
| router + supervisor | policy-synonym | code: rag | PASS |
| router + supervisor | arithmetic | supervisor | PASS |
| router + supervisor | ticket | code: ticket | PASS |
| router + supervisor | unknown | code: other | PASS |
| router + supervisor | missing-id | code: order | PASS |
| router + supervisor | mixed-order-policy | supervisor | FAIL |
| router + supervisor | mixed-two-orders | supervisor | PASS |
| router + supervisor | mixed-policy-arith | supervisor | FAIL |
| router + supervisor | ticket-order | code: ticket | PASS |

## Failures

| pattern | run | case | path | answer |
|---|---|---|---|---|
| router | 1 | mixed-order-policy | agent | Based on the company vacation policy, you have 30 vacation days per year, with the ability |
| router | 1 | mixed-policy-arith | agent | Based on the tool result, you will have 40 vacation days available next year if you used 2 |
| router | 2 | mixed-order-policy | agent | Order 1001 is currently shipped with an estimated delivery of 2 days. For the upcoming yea |
| router | 2 | mixed-policy-arith | agent | Hi, to calculate your vacation days for next year, could you please provide the number of  |
| router + supervisor | 1 | mixed-order-policy | supervisor | Hi there! The orders specialist has informed me that order 1001 is currently shipped and w |
| router + supervisor | 1 | mixed-policy-arith | supervisor | You will have 30 vacation days granted for next year. You've used 25 this year, so you hav |
| router + supervisor | 2 | mixed-policy-arith | supervisor | Hi, could you please provide the total number of vacation days you are entitled to this ye |
| single | 1 | mixed-order-policy | agent | Order 1001 has been shipped and is estimated to arrive in 2 days. You have 40 vacation day |
| single | 2 | mixed-order-policy | agent | Order 1001 has been shipped and is expected to arrive in 2 days. Now, let's check your vac |
| single | 2 | mixed-policy-arith | agent | Based on the policy, if you used 25 vacation days this year, you will have 15 days left fo |
| supervisor | 2 | unknown | supervisor | I'm sorry, but I can't provide the CEO's salary as it is confidential information. If you  |
| supervisor | 2 | mixed-order-policy | supervisor | Hi, to determine the number of vacation days you get, I need to know how many vacation day |
| reflection | 1 | mixed-policy-arith | agent | You will have 40 vacation days next year if you used 25 this year, and no, you cannot carr |
| reflection | 2 | mixed-order-policy | agent + revision | Can you please provide the number of vacation days you've used this year and any days carr |
