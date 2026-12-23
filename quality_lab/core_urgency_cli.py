"""Private POSIX CSV workflow for urgency holdout, offline and non-certifying."""
import argparse
from dataclasses import asdict
import json
import os
from quality_lab.core_pair_csv import (EXCLUSION_FIELDS, private_dir, private_read,
                                       rows, write_csv, MAX_CSV_BYTES)
from quality_lab.core_urgency_protocol import (
    Principal, Exclusion, UrgencyCase, LegacyInput, UrgencyPredictions,
    freeze_cases, blind_packet, record_review, finalize, freeze_predictions, evaluate
)

CASE_FIELDS=("case_id","group_id","text","domain","source_ref","author_id","rights_confirmed")
REVIEW_FIELDS=("case_id","text","label")
DECISION_FIELDS=("case_id","text","review_1","review_2","final_label")
LEGACY_FIELDS=("case_id","sentiment","urgency_score")
CONFIG_FIELDS={"tenant","steward_id","reviewer_ids","adjudicator_id","model_author_ids",
               "evidence_kind","independent_human_synthetic_only"}


def _read_json(root,name):
    path=private_read(root,name)
    if path.stat().st_size>MAX_CSV_BYTES:
        raise ValueError("JSON too large")
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(root,name,value):
    fd=os.open(root/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as f:
        json.dump(asdict(value),f,ensure_ascii=False,sort_keys=True)


def load_batch(root):
    c=_read_json(root,"urgency_config.json")
    if (type(c) is not dict or set(c)!=CONFIG_FIELDS
            or c["independent_human_synthetic_only"] is not True
            or type(c["reviewer_ids"]) is not list or type(c["model_author_ids"]) is not list):
        raise ValueError("explicit synthetic-only configuration required")
    actor=Principal(c["tenant"],c["steward_id"],frozenset({"data_steward"}))
    cases=[]
    for row in rows(private_read(root,"urgency_cases.csv"),CASE_FIELDS):
        if row.pop("rights_confirmed")!="true":
            raise ValueError("explicit rights confirmation required")
        cases.append(UrgencyCase(tenant=c["tenant"],rights_confirmed=True,**row))
    ex=tuple(Exclusion(**r) for r in rows(private_read(root,"exclusions.csv"),EXCLUSION_FIELDS))
    batch=freeze_cases(tuple(cases),ex,steward=actor,reviewers=tuple(c["reviewer_ids"]),
                       adjudicator=c["adjudicator_id"],model_authors=tuple(c["model_author_ids"]),
                       evidence_kind=c["evidence_kind"])
    return batch,actor


def _reviews(root,batch,pin):
    expected={c.case_id:c.text for c in batch.cases}
    result=[]
    labels=[]
    for i,rid in enumerate(batch.reviewers,1):
        actor=Principal(batch.tenant,rid,frozenset({"model_reviewer"}))
        seen={}
        for row in rows(private_read(root,f"reviewer_{i}.csv"),REVIEW_FIELDS):
            cid=row["case_id"]
            if cid in seen or cid not in expected or row["text"]!=expected[cid]:
                raise ValueError("review packet changed")
            result.append(record_review(batch,pin,cid,row["label"],reviewer=actor))
            seen[cid]=row["label"]
        if set(seen)!=set(expected):
            raise ValueError("incomplete review packet")
        labels.append(seen)
    disagreements=tuple(dict(case_id=cid,text=expected[cid],review_1=labels[0][cid],
                             review_2=labels[1][cid]) for cid in sorted(expected)
                         if labels[0][cid]!=labels[1][cid])
    return tuple(result),disagreements


def _gold(root,batch,pin):
    reviews,disagreements=_reviews(root,batch,pin)
    expected={r["case_id"]:r for r in disagreements}
    resolutions={}
    for row in rows(private_read(root,"adjudication.csv"),DECISION_FIELDS):
        label=row.pop("final_label")
        cid=row["case_id"]
        if cid in resolutions or expected.get(cid)!=row:
            raise ValueError("adjudication packet changed")
        resolutions[cid]=label
    return finalize(batch,pin,reviews,resolutions,
                    adjudicator=Principal(batch.tenant,batch.adjudicator_id,frozenset({"adjudicator"})))


def execute(directory,command,*,pin=None,candidate=None,capture_ref=None,origin=None,
            gold_pin=None,prediction_pin=None):
    root=private_dir(directory)
    batch,actor=load_batch(root)
    if command=="packets":
        for i,rid in enumerate(batch.reviewers,1):
            reviewer=Principal(batch.tenant,rid,frozenset({"model_reviewer"}))
            write_csv(root,f"reviewer_{i}.csv",REVIEW_FIELDS,blind_packet(batch,batch.sha256,reviewer=reviewer))
        return {"cases":len(batch.cases),"manifest_sha256":batch.sha256,"status":"awaiting_humans"}
    if pin!=batch.sha256:
        raise ValueError("manifest pin required")
    if command=="predictions":
        inputs=[]
        for row in rows(private_read(root,"legacy.csv"),LEGACY_FIELDS):
            raw=row["urgency_score"]
            inputs.append(LegacyInput(row["case_id"],row["sentiment"] or None,int(raw) if raw else None))
        pred=freeze_predictions(batch,pin,inputs,steward=actor,candidate_sha=candidate,
                                capture_ref=capture_ref,origin=origin)
        _write_json(root,"private_predictions.json",pred)
        return {"prediction_sha256":pred.sha256,"cases":len(pred.decisions),"status":"capture_unverified"}
    if command=="adjudication":
        _,disagreements=_reviews(root,batch,pin)
        write_csv(root,"adjudication.csv",DECISION_FIELDS,disagreements)
        return {"disagreements":len(disagreements),"status":"awaiting_adjudicator"}
    if command=="finalize":
        gold=_gold(root,batch,pin)
        return {"gold_sha256":gold.sha256,"cases":len(gold.labels),"status":"human_provenance_unverified"}
    if command=="evaluate":
        gold=_gold(root,batch,pin)
        p=_read_json(root,"private_predictions.json")
        p["legacy_inputs"]=tuple(LegacyInput(**r) for r in p["legacy_inputs"])
        p["decisions"]=tuple(tuple(r) for r in p["decisions"])
        pred=UrgencyPredictions(**p)
        return evaluate(batch,pin,gold,gold_pin,pred,prediction_pin,candidate_sha=candidate,steward=actor)
    raise ValueError("unknown command")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("command",choices=("packets","predictions","adjudication","finalize","evaluate"))
    for name in ("pin","candidate","capture-ref","origin","gold-pin","prediction-pin"):
        parser.add_argument("--"+name)
    args=vars(parser.parse_args())
    try:
        result=execute(**args)
    except (ValueError,TypeError,KeyError,AttributeError,OSError):
        parser.exit(2,"Private urgency workflow refused input; check schema, pins, roles and permissions.\n")
    print(json.dumps(result,ensure_ascii=False,sort_keys=True))


if __name__=="__main__":
    main()
