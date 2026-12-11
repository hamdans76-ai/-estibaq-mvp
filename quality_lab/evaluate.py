import json
from pathlib import Path
from transformers import pipeline
from sklearn.metrics import accuracy_score, classification_report
rows=[json.loads(x) for x in Path("audit/saudi_eval_100.jsonl").read_text().splitlines()]
out=Path("quality-results")
out.mkdir(exist_ok=True)
models=["CAMeL-Lab/bert-base-arabic-camelbert-da-sentiment","UBC-NLP/MARBERT"]
# MARBERT base is not a sentiment classifier; never score a random head.
results={}
for model in models:
    if model=="UBC-NLP/MARBERT":
        results[model]={"status":"blocked: sentiment-finetuned checkpoint required"}
        continue
    try:
        clf=pipeline("sentiment-analysis",model=model,device=-1,trust_remote_code=False)
        pred=[x["label"].lower() for x in clf([r["text"] for r in rows],batch_size=8,truncation=True)]
        assert set(pred)<= {"positive","negative","neutral"},set(pred)
        gold=[r["sentiment"] for r in rows]
        results[model]={"accuracy":accuracy_score(gold,pred),"report":classification_report(gold,pred,labels=["negative","neutral","positive"],output_dict=True,zero_division=0),"predictions":pred}
    except Exception as e:
        results[model]={"status":"error","error":str(e)}
(out/"sentiment.json").write_text(json.dumps(results,ensure_ascii=False,indent=2))
print(json.dumps(results,ensure_ascii=False))
if any("error" in r for r in results.values()): raise SystemExit(1)
