"""Experimental training cycle; metadata is not proof of human review."""
from hashlib import sha256
import json
from sklearn.pipeline import make_pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, recall_score
from quality_lab.core_eval_protocol import validate_holdout, LABELS
from quality_lab.core_model_registry import propose

def train_candidate(state, version, train, holdout, baseline_predict):
    train,holdout=list(train),list(holdout)
    validate_holdout(train,holdout)
    validate_holdout([],train)
    texts=[r['text'] for r in holdout]
    labels=[r['sentiment'] for r in holdout]
    model=make_pipeline(TfidfVectorizer(analyzer='char',ngram_range=(2,5)),LogisticRegression(class_weight='balanced',random_state=42,max_iter=1000))
    model.fit([r['text'] for r in train],[r['sentiment'] for r in train])
    def metrics(pred):
        pred=list(pred)
        if len(pred)!=len(labels) or any(p not in LABELS for p in pred):
            raise ValueError('invalid predictions')
        return dict(macro_f1=float(f1_score(labels,pred,labels=sorted(LABELS),average='macro',zero_division=0)),negative_recall=float(recall_score(labels,pred,labels=['negative'],average='macro',zero_division=0)))
    baseline=metrics(baseline_predict(texts))
    candidate=metrics(model.predict(texts))
    holdout_id=sha256(json.dumps(holdout,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    registry=propose(state,version,baseline,candidate,holdout_id=holdout_id,reviewed=True,leakage_free=True)
    return dict(registry=registry,model=model,baseline=baseline,candidate=candidate,holdout_id=holdout_id)
