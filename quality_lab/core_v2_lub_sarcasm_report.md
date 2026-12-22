# LUB sarcasm imbalance diagnostic — 2026-12-22

Completed run [51038664251](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51038664251); lexical [job 157580918364](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51038664251/job/157580918364) and BGE [job 157580918974](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51038664251/job/157580918974), code db88e9c1b669db162ac567cf2249ca410133cfc5. The publisher's pinned CSV and the two prior source partitions were hash-checked. Reused holdouts, synthetic data, diagnostic only. Training-only 5-fold out-of-fold selection of margin with specificity target 0.80; target need not generalize. Margin is not probability. No new independent human review or release approval.

| Method | Holdout | Variant | Threshold | TP | FP | TN | FN | Precision % | Recall % | Specificity % | Macro F1 % | AP % |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| lex_text_context | Dataset4_1000 (n=866) | plain | 0 | 7 | 11 | 796 | 52 | 38.89 | 11.86 | 98.64 | 57.19 | 18.90 |
| lex_text_context | Dataset4_1000 (n=866) | balanced | 0 | 7 | 20 | 787 | 52 | 25.93 | 11.86 | 97.52 | 55.95 | 18.54 |
| lex_text_context | Dataset4_1000 (n=866) | balanced_oof | -0.2 | 16 | 68 | 739 | 43 | 19.05 | 27.12 | 91.57 | 57.70 | 18.54 |
| lex_text_context | V2_500 (n=500) | plain | 0 | 1 | 0 | 405 | 94 | 100.00 | 1.05 | 100.00 | 45.84 | 42.62 |
| lex_text_context | V2_500 (n=500) | balanced | 0 | 5 | 0 | 405 | 90 | 100.00 | 5.26 | 100.00 | 50.00 | 42.38 |
| lex_text_context | V2_500 (n=500) | balanced_oof | -0.4 | 16 | 10 | 395 | 79 | 61.54 | 16.84 | 97.53 | 58.16 | 42.38 |
| bge_text_context | Dataset4_1000 (n=866) | plain | 0 | 23 | 74 | 733 | 36 | 23.71 | 38.98 | 90.83 | 61.25 | 23.60 |
| bge_text_context | Dataset4_1000 (n=866) | balanced | 0 | 44 | 216 | 591 | 15 | 16.92 | 74.58 | 73.23 | 55.62 | 22.30 |
| bge_text_context | Dataset4_1000 (n=866) | balanced_oof | 0.1 | 39 | 164 | 643 | 20 | 19.21 | 66.10 | 79.68 | 58.63 | 22.30 |
| bge_text_context | V2_500 (n=500) | plain | 0 | 2 | 0 | 405 | 93 | 100.00 | 2.11 | 100.00 | 46.91 | 50.48 |
| bge_text_context | V2_500 (n=500) | balanced | 0 | 23 | 20 | 385 | 72 | 53.49 | 24.21 | 95.06 | 61.33 | 47.12 |
| bge_text_context | V2_500 (n=500) | balanced_oof | 0.1 | 15 | 11 | 394 | 80 | 57.69 | 15.79 | 97.28 | 57.22 | 47.12 |

## Decision
BGE combined balanced+OOF detects 39/59 vs 23/59 but raises false positives 74 -> 164 in Dataset4_1000 (specificity 79.68%, below the train-only 80% target). In V2_500, 15/95 vs 2/95 with 11 additional false positives. Balanced BGE without margin adjustment detects 44/59 and 23/95 with 216 and 20 false positives respectively. No robust operating point supported; neither new weighting nor the original model is approved for automated sarcasm classification or escalation. No production integration. Follow-up should use genuinely independent licensed/human reviewed examples, not repeatedly optimize these holdouts. Independent reviewed pairs 0/200.

## Previous security follow-up verified
Guard commit b716df11dbc92698221f6ee40e60f8ad82762598 replaces 4 diagnostic asserts with runtime guards and adds 6 tests including optimized Python -O. [Regression](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51038855197): 320 executions, 315 distinct, all pass. [Browser](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51038855316) pass. [Actual BGE incident diagnostic](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51038855322) pass (11 accepted, 1 duplicate, 1 conflict, 2 exclusions, auto_merge false). [Security](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51038855267): Bandit 0 low/medium/high; dependency gate remains failed Pillow CVE-2026-137940. No production or main updates.
