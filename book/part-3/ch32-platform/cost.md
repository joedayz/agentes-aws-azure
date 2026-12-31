# Cost: measured model cost per turn x price lists

Model cost per turn measured in chapter 32 (AWS: 0.000131 USD, Azure: 0.000360 USD). Infrastructure per turn from the chapter 25 cost model (state, telemetry, compute, API). User turns plus 36,720 fixed operational turns per month. Free tiers not applied. Prices retrieved 2026-12-31.

| User turns / month | Cloud | Model | Infrastructure | Total USD / month | Model share |
|---|---|---|---|---|---|
| 10,000 | AWS | 6.12 | 0.81 | **6.93** | 88% |
| 10,000 | Azure | 16.82 | 2.04 | **18.85** | 89% |
| 100,000 | AWS | 17.91 | 2.36 | **20.27** | 88% |
| 100,000 | Azure | 49.22 | 5.96 | **55.18** | 89% |
| 1,000,000 | AWS | 135.81 | 17.87 | **153.68** | 88% |
| 1,000,000 | Azure | 373.22 | 45.17 | **418.39** | 89% |

Measured ratio Azure / AWS in model cost per turn: 2.75. Chapter 25 assumed the same tokens on both clouds and estimated 4.6x in total; gpt-5-mini used 825 input tokens per turn against 1,676 for Nova Lite.
