import json
from pathlib import Path
from transformers import pipeline
from hybrid import hybrid
from sklearn.metrics import accuracy_score, classification_report
rows=[json.loads(x) for x in Path("quality_lab/holdout.jsonl").read_text().splitlines()]
out=Path("quality-results")
out.mkdir(exist_ok=True)
models=["CAMeL-Lab/bert-base-arabic-camelbert-da-sentiment","Ammar-alhaj-ali/arabic-MARBERT-sentiment"]
# MARBERT base is not a sentiment classifier; never score a random head.
results={}
for model in models:
    try:
        clf=pipeline("sentiment-analysis",model=model,device=-1,trust_remote_code=False)
        pred=[x["label"].lower() for x in clf([r["text"] for r in rows],batch_size=8,truncation=True)]
        if not (set(pred)<= {"positive","negative","neutral"},set(pred)):
            raise ValueError('Lab validation failed')
        gold=[r["sentiment"] for r in rows]
        hp=[hybrid(r["text"],p) for r,p in zip(rows,pred)]
        results[model+"+rules"]={"accuracy":accuracy_score(gold,hp),"report":classification_report(gold,hp,labels=["negative","neutral","positive"],output_dict=True,zero_division=0)}
        results[model]={"accuracy":accuracy_score(gold,pred),"report":classification_report(gold,pred,labels=["negative","neutral","positive"],output_dict=True,zero_division=0),"predictions":pred}
    except Exception as e:
        results[model]={"status":"error","error":str(e)}
(out/"sentiment.json").write_text(json.dumps(results,ensure_ascii=False,indent=2))
print(json.dumps(results,ensure_ascii=False))
if any("error" in r for r in results.values()): raise SystemExit(1)
