# Estibaq V2 — baseline evaluation

Verified CI: https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50885376621

1000 training samples, 30 evaluation samples (10 per class). Accuracy 0.70, macro F1 0.673626, macro precision 0.7375, negative recall 0.90, neutral recall 0.90, positive recall 0.30. Normalized exact overlap: 0. Existing acceptance rule returned false. No model promoted.

The evaluation set has been used previously and is not a fresh independent holdout. Do not tune against it or treat exact overlap checks as semantic leakage verification. Next: freeze a new reviewed Saudi dialect holdout, verify provenance and group splits, compare candidates under identical protocol. MARBERTv2 requires a trained classification head; ALLaM and Qwen need resource and license review; BGE-M3 requires retrieval metrics rather than sentiment accuracy. No paid services or deployment.
