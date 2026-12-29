# Evidence: Chapter 1 - agent or not

| Key | Value |
|---|---|
| date | 2026-12-29 17:08 |
| python | 3.12.2 |
| runs | 3 |
| models | classifier us.amazon.nova-micro-v1:0, answers us.amazon.nova-lite-v1:0 |
| region | us-east-1 |

## Summary (per run of 8 requests)

| approach | min | mean | max | model calls | avg latency ms | cost USD | stop reasons |
|---|---|---|---|---|---|---|---|
| traditional | 5/8 | 5.0/8 | 5/8 | 0.000000 | 0 | 0.000000 | answered=24 |
| workflow | 6/8 | 6.0/8 | 6/8 | 10.00 | 773 | 0.000064 | answered=24 |
| rag | 2/8 | 2.0/8 | 2/8 | 5.00 | 350 | 0.000061 | answered=24 |
| agent | 6/8 | 6.7/8 | 8/8 | 14.30 | 1624 | 0.000833 | answered=24 |

## Failures

| approach | run | case | stop | answer |
|---|---|---|---|---|
| traditional | 1 | policy-synonym | answered | Remote work policy. Employees may work from home up to 3 days per week. Tuesday and Wednesday are ma |
| traditional | 1 | mixed | answered | Order 1001 is shipped, estimated delivery: 2 days. |
| traditional | 1 | missing-id | answered | Vacation policy. Every employee of Joedayz Cloud has 30 calendar days of paid time off per year. Tim |
| traditional | 2 | policy-synonym | answered | Remote work policy. Employees may work from home up to 3 days per week. Tuesday and Wednesday are ma |
| traditional | 2 | mixed | answered | Order 1001 is shipped, estimated delivery: 2 days. |
| traditional | 2 | missing-id | answered | Vacation policy. Every employee of Joedayz Cloud has 30 calendar days of paid time off per year. Tim |
| traditional | 3 | policy-synonym | answered | Remote work policy. Employees may work from home up to 3 days per week. Tuesday and Wednesday are ma |
| traditional | 3 | mixed | answered | Order 1001 is shipped, estimated delivery: 2 days. |
| traditional | 3 | missing-id | answered | Vacation policy. Every employee of Joedayz Cloud has 30 calendar days of paid time off per year. Tim |
| workflow | 1 | policy-synonym | answered | I do not know. [2] |
| workflow | 1 | mixed | answered | Order 1001 is shipped, estimated delivery: 2 days. |
| workflow | 2 | policy-synonym | answered | I do not know. [2] |
| workflow | 2 | mixed | answered | Order 1001 is shipped, estimated delivery: 2 days. |
| workflow | 3 | policy-synonym | answered | I do not know. |
| workflow | 3 | mixed | answered | Order 1001 is shipped, estimated delivery: 2 days. |
| rag | 1 | order | answered | I do not know. |
| rag | 1 | policy-synonym | answered | I do not know [2]. |
| rag | 1 | ticket | answered | I do not know. [1] |
| rag | 1 | mixed | answered | I do not know. [1] |
| rag | 1 | missing-id | answered | I do not know. |
| rag | 1 | bad-id | answered | I do not know. |
| rag | 2 | order | answered | I do not know. |
| rag | 2 | policy-synonym | answered | I do not know [2]. |
| rag | 2 | ticket | answered | I do not know. [1] |
| rag | 2 | mixed | answered | I do not know [1]. |
| rag | 2 | missing-id | answered | I do not know. [1] |
| rag | 2 | bad-id | answered | I do not know. |
| rag | 3 | order | answered | I do not know. |
| rag | 3 | policy-synonym | answered | I do not know [2]. |
| rag | 3 | ticket | answered | I do not know. [1] |
| rag | 3 | mixed | answered | I do not know [1]. |
| rag | 3 | missing-id | answered | I do not know. [1] |
| rag | 3 | bad-id | answered | I do not know. |
| agent | 1 | ticket | answered | Could you please provide more details about the issue with your laptop screen, such as when the prob |
| agent | 1 | unknown | answered |  |
| agent | 3 | unknown | answered | [search_handbook(query="CEO salary")] |
| agent | 3 | missing-id | answered | Your order with ID 1001 is currently shipped and should arrive in 2 days. If it doesn't arrive by th |
