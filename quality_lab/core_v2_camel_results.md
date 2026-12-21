# CAMeLBERT diagnostic evaluation

Verified CI: https://github.com/hamdans76-ai/-estibaq-mvp/actions/runs/50888361258

Same reused 30-case final_candidate dataset as local baseline. Local accuracy 70%, macro F1 67.36%, negative recall 90%, positive recall 30%. CAMeLBERT raw and hybrid both accuracy 73.33%, macro F1 72.86%, negative recall 60%, positive recall 60%, neutral recall 100%. Reject promotion due to negative recall regression. No independent human-reviewed holdout. Do not claim production accuracy. Next: evaluate disagreement-based human review on fresh reviewed data; do not tune on reused holdout. BGE-M3 retrieval evaluation separately.
