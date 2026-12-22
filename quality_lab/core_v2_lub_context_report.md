# LUB V2 research-only context comparison (2026-12-22)

Evidence: [successful workflow/job](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51036180049/job/157572457275), commit e923c390649eda0cb3c9a8d9aeab34e4cb5d4c3d. Actual results, not estimates. Publisher [NABA-AI/LUB-Saudi-Arabic-Intent](https://huggingface.co/datasets/NABA-AI/LUB-Saudi-Arabic-Intent), CC BY 4.0; synthetic 1,500 rows, not real consumer complaints or independently human-reviewed labels. Pin 7aed5acc46227200dac1765cde5f9026c34a2ff6; downloaded CSV SHA256 47ffb64315cbcf8d7d48d2b103f91b621fce04417e14fd5ab9c05d098acc76a0. 134 internally repeated/conflicting inputs removed from Dataset4_1000; 0 cross-source rows removed at the specified normalized exact/hashed char 3–5 cosine >=0.85 filter. Unmeasured paraphrase overlap remains possible. 1,366 unique admitted rows, two directional source holdouts (not 1,366 independent field observations). The model was frozen BGE-M3 1024 dimensions, revision 694b61558aea4ae2512ed8d0e189d5cf8adc2259, weight SHA256 993b2248881724788dcab8c644a91dfd63584b6e5604ff2037cb5541e1e38e7e; LinearSVC fit only on each training source. Context is publisher-generated and may encode the intended meaning; only Text and Context fed to classifiers. Label fields excluded. Raw data deleted; no weights or text saved or shipped.

## Holdout Dataset4_1000: train 500, test 866

Partition ID digest: 1dcd3290c177f8d073d867380766bec7c431185922572683e838023a2749bba9

| Method | Complaint accuracy / macro F1 | Sarcasm accuracy / macro F1 | Intent polarity accuracy / macro F1 |
|---|---:|---:|---:|
| majority | 60.62 / 37.74 | 93.19 / 48.24 | 55.20 / 23.71 |
| lex_text | 67.21 / 62.73 | 92.96 / 58.55 | 67.78 / 46.18 |
| lex_context | 68.82 / 65.18 | 92.61 / 48.08 | 68.94 / 48.09 |
| lex_text_context | 70.21 / 66.79 | 92.73 / 57.19 | 72.52 / 50.80 |
| bge_text | 76.67 / 75.62 | 80.83 / 57.44 | 82.22 / 57.55 |
| bge_context | 79.10 / 78.79 | 87.99 / 51.95 | 85.33 / 63.65 |
| bge_text_context | 79.68 / 79.29 | 87.30 / 61.25 | 87.53 / 65.46 |

Combined BGE complaint confusion (TN FP / FN TP): [[404,121],[55,286]]. Surface-positive complaint probes: 27/33 detected, 29/358 false positives among surface-positive noncomplaints. Service subset accuracy 83.99% (n=481). Margin >=0.5 selected 513/866, correct 471; uncalibrated, not automatic decisions.

Sarcasm confusion: [[733,74],[36,23]]; intended polarity confusion (positive/negative/neutral): [[306,43,0],[29,448,1],[14,21,4]]. Sarcasm minority and neutral intent need improvement; overall accuracy is misleading. 

## Holdout V2_500: train 866, test 500

Partition ID digest: b8c1106cff20dfb4eb61f8a1190112d103cc72bc14d94aa8120b7b39a45705bc

| Method | Complaint accuracy / macro F1 | Sarcasm accuracy / macro F1 | Intent polarity accuracy / macro F1 |
|---|---:|---:|---:|
| majority | 61.40 / 38.04 | 81.00 / 44.75 | 47.60 / 21.50 |
| lex_text | 67.40 / 63.20 | 81.40 / 46.91 | 56.00 / 36.81 |
| lex_context | 70.60 / 64.93 | 81.00 / 44.75 | 64.60 / 44.69 |
| lex_text_context | 70.00 / 64.55 | 81.20 / 45.84 | 64.60 / 43.94 |
| bge_text | 75.00 / 73.39 | 81.60 / 47.96 | 72.60 / 53.11 |
| bge_context | 81.00 / 79.78 | 81.20 / 45.84 | 81.00 / 57.95 |
| bge_text_context | 83.20 / 82.02 | 81.40 / 46.91 | 80.20 / 57.44 |

Combined BGE complaint confusion (TN FP / FN TP): [[272,35],[49,144]]. Surface-positive complaint probes: 23/36 detected, 11/213 false positives among surface-positive noncomplaints. Service subset accuracy 84.36% (n=358). Margin >=0.5 selected 295/500, correct 272; uncalibrated, not automatic decisions.

Sarcasm confusion: [[405,0],[93,2]]; intended polarity confusion (positive/negative/neutral): [[170,45,7],[8,230,0],[3,36,1]]. Sarcasm minority and neutral intent need improvement; overall accuracy is misleading. 

## Decision
Combined BGE is a research candidate for complaint review only; no approval for risk, escalation, or real deployment. Sarcasm performance is particularly poor across source versions; follow-on weighting and training-only threshold calibration is exploratory on these previously observed test sets. Independent reviewed pairs 0/200. Stage 6/7 approval incomplete. No paid inference, no production or main edits.

Regression evidence: [307 executions / 302 distinct, all passed](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51036179910); [browser passed](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51036179962); [security](https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/51036179872) failed current dependency gate for Pillow CVE-2026-137940; static findings 4 low, 0 medium/high. No approved fix or bypass.
