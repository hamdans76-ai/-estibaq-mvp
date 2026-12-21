import json
from pathlib import Path
from sklearn.pipeline import make_pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, accuracy_score
import joblib
def load(p): return [json.loads(x) for x in Path(p).read_text().splitlines()]
train=load("quality_lab/train_1000.jsonl")
test=load("quality_lab/final_candidate.jsonl")
if not (len(train)==1000 and len({r["text"] for r in train})==1000):
    raise ValueError('Lab validation failed')
if not (not ({r["text"] for r in train}&{r["text"] for r in test})):
    raise ValueError('Lab validation failed')
model=make_pipeline(TfidfVectorizer(analyzer="char",ngram_range=(2,5),sublinear_tf=True),LogisticRegression(max_iter=1000,class_weight="balanced",random_state=42))
model.fit([r["text"] for r in train],[r["sentiment"] for r in train])
gold=[r["sentiment"] for r in test]
pred=model.predict([r["text"] for r in test])
report=classification_report(gold,pred,output_dict=True,zero_division=0)
result={"accuracy":accuracy_score(gold,pred),"report":report,"accepted":bool(accuracy_score(gold,pred)>=.85 and report["negative"]["recall"]>=.9),"n_train":len(train),"n_test":len(test)}
out=Path("quality-results");out.mkdir(exist_ok=True)
(out/"local-training.json").write_text(json.dumps(result,indent=2))
joblib.dump(model,out/"experimental-model.joblib")
print(json.dumps(result))
