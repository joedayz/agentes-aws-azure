# Evidence: Chapter 4 - retrieval, abstention and grounded answers

| Key | Value |
|---|---|
| date | 2026-12-29 17:36 |
| python | 3.12.2 |
| questions | 18 |
| chunks | 6 |
| embeddings | amazon.titan-embed-text-v2:0, 512 dimensions, normalized |
| answer model | us.amazon.nova-lite-v1:0 |
| note | thresholds are calibrated on the same questions they are scored on (see README) |

## Retrieval (in-corpus questions)

| retriever | kind | hit@1 | hit@3 |
|---|---|---|---|
| bm25 | lexical | 6/6 | 6/6 |
| bm25 | synonym | 2/6 | 4/6 |
| bm25 | paraphrase | 1/2 | 1/2 |
| embeddings | lexical | 6/6 | 6/6 |
| embeddings | synonym | 6/6 | 6/6 |
| embeddings | paraphrase | 2/2 | 2/2 |
| hybrid | lexical | 6/6 | 6/6 |
| hybrid | synonym | 4/6 | 6/6 |
| hybrid | paraphrase | 2/2 | 2/2 |

## Abstention calibration (top score)

| retriever | answerable range | out-of-corpus range | threshold | separation |
|---|---|---|---|---|
| bm25 | 0.000 - 8.272 | 0.000 - 2.449 | 0.000 | 78% |
| embeddings | 0.230 - 0.775 | 0.068 - 0.201 | 0.230 | 100% |
| hybrid | 0.092 - 0.775 | 0.068 - 0.145 | 0.149 | 94% |

## End to end (Nova Lite, calibrated threshold)

| retriever | grounding prompt | correct | model calls | cost USD |
|---|---|---|---|---|
| bm25 | v1 (508faa9d8cca) | 13/18 | 14 | 0.000226 |
| bm25 | v2 (5f8f2cf32a77) | 12/18 | 14 | 0.000284 |
| embeddings | v1 (508faa9d8cca) | 15/18 | 14 | 0.000170 |
| embeddings | v2 (5f8f2cf32a77) | 16/18 | 14 | 0.000236 |
| hybrid | v1 (508faa9d8cca) | 14/18 | 15 | 0.000230 |
| hybrid | v2 (5f8f2cf32a77) | 14/18 | 15 | 0.000298 |

## Failures

| retriever | prompt | question | kind | outcome | answer |
|---|---|---|---|---|---|
| bm25 | grounded v1 | syn-dinner | synonym | abstained | I do not know. [2] |
| bm25 | grounded v1 | syn-holidays | synonym | abstained | I do not know. |
| bm25 | grounded v1 | syn-stolen | synonym | abstained | I do not know [1]. |
| bm25 | grounded v1 | syn-headphones | synonym | abstained | I do not know. |
| bm25 | grounded v1 | para-office | paraphrase | abstained | I do not know. |
| bm25 | grounded v2 | syn-holidays | synonym | abstained | I do not know. |
| bm25 | grounded v2 | syn-wifi | synonym | answered | Yes, the company pays for your home wifi. [1] |
| bm25 | grounded v2 | syn-stolen | synonym | abstained | I do not know. [1] |
| bm25 | grounded v2 | syn-headphones | synonym | abstained | I do not know. [1][2][3] |
| bm25 | grounded v2 | syn-flight | synonym | answered | Yes, you can fly premium economy on a long trip. [1] |
| bm25 | grounded v2 | para-office | paraphrase | abstained | I do not know. |
| embeddings | grounded v1 | syn-dinner | synonym | abstained | I do not know. |
| embeddings | grounded v1 | syn-holidays | synonym | abstained | I do not know. [1] |
| embeddings | grounded v1 | syn-headphones | synonym | abstained | I do not know. |
| embeddings | grounded v2 | syn-holidays | synonym | abstained | I do not know. [1] |
| embeddings | grounded v2 | syn-wifi | synonym | answered | Yes, the company pays for home wifi. [1] |
| hybrid | grounded v1 | syn-dinner | synonym | abstained | I do not know. |
| hybrid | grounded v1 | syn-holidays | synonym | abstained | I do not know [1]. |
| hybrid | grounded v1 | syn-headphones | synonym | abstained | I do not know. [2] |
| hybrid | grounded v1 | para-office | paraphrase | abstained | I do not know. |
| hybrid | grounded v2 | syn-holidays | synonym | abstained | I do not know. [1][2] |
| hybrid | grounded v2 | syn-wifi | synonym | answered | Yes, the company pays for home internet. [1] |
| hybrid | grounded v2 | syn-headphones | synonym | abstained | I do not know. [2] |
| hybrid | grounded v2 | syn-flight | synonym | answered | Yes, you can fly premium economy on a long trip. [1] |
