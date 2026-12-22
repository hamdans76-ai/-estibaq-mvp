"""Private offline CSV adapter for independently authored synthetic pair review.

The steward maps authenticated human submissions to the two private files.
This adapter does not authenticate users, verify rights or certify independence.
Do not use in public CI with actual review files, real complaints or identifiers.
"""
import argparse
import csv
import json
import os
from pathlib import Path
from collections import Counter
from quality_lab.core_pair_preflight import lexical_matches, MATCH_FIELDS, MIN_PERCENT
from quality_lab.core_pair_holdout import (
    Principal, Exclusion, Case, Label, freeze, blind_packet, record_review, finalize
)

PAIR_FIELDS=("case_id","left","right","left_group","right_group","source_ref","author_id","rights_confirmed")
EXCLUSION_FIELDS=("partition","case_id","group_id","text")
REVIEW_FIELDS=("case_id","left","right","left_issue","right_issue","relation")
GOLD_FIELDS=("case_id","left_issue","right_issue","relation")
MAX_CSV_BYTES=20_000_000

def safe_cell(value):
    # Spreadsheet software may interpret leading formula characters or controls.
    if not isinstance(value,str) or value.lstrip().startswith(("=","+","-","@")) or (
            value and value[0] in "\t\r\n"):
        raise ValueError("unsafe CSV field")
    return value

def rows(path,fields):
    if Path(path).stat().st_size>MAX_CSV_BYTES:
        raise ValueError("CSV exceeds safe size")
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        if tuple(reader.fieldnames or ())!=fields:
            raise ValueError("CSV headers mismatch")
        result=[]
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError("invalid CSV columns")
            result.append({k:safe_cell(v) for k,v in row.items()})
    return result

def private_dir(path):
    p=Path(path).expanduser().resolve(strict=True)
    if not p.is_dir() or any((a/".git").exists() for a in (p,*p.parents)):
        raise ValueError("private review directory must be outside Git")
    if os.name!="posix" or p.stat().st_mode & 0o077:
        raise PermissionError("use a private POSIX directory (chmod 700)")
    return p

def private_read(root,name):
    p=root/name
    if p.is_symlink() or not p.is_file() or p.stat().st_mode & 0o077:
        raise PermissionError("review input must be a private regular file (chmod 600)")
    return p

def write_csv(root,name,fields,data):
    # No overwrite, no follow of pre-existing symlink, private by construction.
    fd=os.open(root/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        for row in data:
            w.writerow({k:safe_cell(row.get(k,"")) for k in fields})

def load_inputs(root):
    conf=json.loads(private_read(root,"config.json").read_text(encoding="utf-8"))
    if not isinstance(conf,dict) or conf.get("independent_human_synthetic_only") is not True:
        raise ValueError("explicit synthetic-only attestation required")
    required={"tenant","steward_id","reviewer_ids","adjudicator_id","model_author_ids",
              "independent_human_synthetic_only"}
    if set(conf)!=required:
        raise ValueError("unexpected config fields")
    tenant=conf["tenant"]
    steward=Principal(tenant,conf["steward_id"],frozenset({"data_steward"}))
    cases=[]
    for row in rows(private_read(root,"pairs.csv"),PAIR_FIELDS):
        if row.pop("rights_confirmed")!="true":
            raise ValueError("explicit rights confirmation required")
        cases.append(Case(tenant=tenant,rights_confirmed=True,**row))
    ex=[Exclusion(**r) for r in rows(private_read(root,"exclusions.csv"),EXCLUSION_FIELDS)]
    batch=freeze(cases,ex,steward=steward,reviewers=conf["reviewer_ids"],
                 adjudicator=conf["adjudicator_id"],model_authors=conf["model_author_ids"])
    return batch, ex

def load_batch(root):
    batch, ex = load_inputs(root)
    if next(lexical_matches(batch,ex),None) is not None:
        raise ValueError("possible lexical leakage; run private screen and revise sample before freezing")
    return batch

def screen_files(root):
    batch, ex = load_inputs(root)
    matches=0
    affected=set()
    by_partition=Counter()
    def findings():
        nonlocal matches
        for finding in lexical_matches(batch,ex):
            matches+=1
            affected.add(finding["case_id"])
            if finding["other_partition"]=="candidate":
                affected.add(finding["other_case_id"])
            by_partition[finding["other_partition"]]+=1
            yield finding
    write_csv(root,"private_lexical_screen.csv",MATCH_FIELDS,findings())
    return {"pairs":len(batch.cases),"exclusion_rows":len(ex),
            "threshold_percent":MIN_PERCENT,"near_matches":matches,
            "affected_candidate_pairs":len(affected),"by_partition":dict(by_partition),
            "status":"blocked_possible_lexical_overlap" if matches else
                     "no_lexical_hits_not_proof_of_independence"}

def packet_files(root,batch):
    for i,rid in enumerate(batch.reviewer_ids,1):
        principal=Principal(batch.tenant,rid,frozenset({"model_reviewer"}))
        packet=blind_packet(batch,batch.manifest_sha256,reviewer=principal)
        write_csv(root,f"reviewer_{i}.csv",REVIEW_FIELDS,packet)
    return {"pairs":len(batch.cases),"packets":2,"manifest_sha256":batch.manifest_sha256,
            "status":"awaiting_human_reviews_not_certified"}

def label(row):
    return Label(row["left_issue"] or None,row["right_issue"] or None,row["relation"])

def submitted_reviews(root,batch,pinned,*,partial=False):
    packet={c.case_id:(c.left,c.right) for c in batch.cases}
    all_reviews=[]
    for i,rid in enumerate(batch.reviewer_ids,1):
        reviewer=Principal(batch.tenant,rid,frozenset({"model_reviewer"}))
        name=f"reviewer_{i}.csv"
        path=root/name
        if partial and not path.exists() and not path.is_symlink():
            continue
        review_rows=rows(private_read(root,name),REVIEW_FIELDS)
        seen=set()
        for row in review_rows:
            cid=row["case_id"]
            if cid not in packet or cid in seen or (row["left"],row["right"])!=packet[cid]:
                raise ValueError("reviewer packet tampered, foreign or duplicate row")
            seen.add(cid)
            if partial and not any(row[k] for k in ("left_issue","right_issue","relation")):
                continue
            all_reviews.append(record_review(batch,pinned,cid,label(row),reviewer=reviewer))
        if not partial and seen!=set(packet):
            raise ValueError("complete independent review files required")
    return all_reviews

def review_progress(root,batch,pinned):
    if pinned!=batch.manifest_sha256:
        raise ValueError("externally pinned manifest required")
    blind_packet(batch,pinned,reviewer=Principal(batch.tenant,batch.reviewer_ids[0],frozenset({"model_reviewer"})))
    revs=submitted_reviews(root,batch,pinned,partial=True)
    groups=Counter(r.reviewer_id for r in revs)
    by_case=Counter(r.case_id for r in revs)
    both=sum(n==2 for n in by_case.values())
    # No label breakdown or disagreement disclosure before both are complete.
    return {"candidate_pairs":len(batch.cases),"target_pairs":200,
            "reviewer_1_valid":groups[batch.reviewer_ids[0]],
            "reviewer_2_valid":groups[batch.reviewer_ids[1]],
            "both_reviewed_pairs":both,"awaiting_second_or_both":len(batch.cases)-both,
            "candidate_pair_shortfall":max(0,200-len(batch.cases)),
            "both_reviewed_shortfall":max(0,200-both),
            "status":"awaiting_finalize_not_certified" if both==len(batch.cases)
                     else "reviews_in_progress_not_certified"}

def disagreement_packet(root,batch,pinned):
    revs=submitted_reviews(root,batch,pinned)
    indexed={(r.case_id,r.reviewer_id):r.label for r in revs}
    disagreements=[]
    for c in batch.cases:
        a,b=[indexed[c.case_id,r] for r in batch.reviewer_ids]
        if a!=b:
            disagreements.append({"case_id":c.case_id,"left":c.left,"right":c.right,
                                  "review_1_left":a.left_issue or "","review_1_right":a.right_issue or "",
                                  "review_1_relation":a.relation,"review_2_left":b.left_issue or "",
                                  "review_2_right":b.right_issue or "","review_2_relation":b.relation})
    fields=("case_id","left","right","review_1_left","review_1_right","review_1_relation",
            "review_2_left","review_2_right","review_2_relation")
    write_csv(root,"private_disagreements.csv",fields,disagreements)
    write_csv(root,"adjudication.csv",GOLD_FIELDS,[{"case_id":r["case_id"]} for r in disagreements])
    return {"pairs":len(batch.cases),"disagreements":len(disagreements),
            "status":"awaiting_adjudication_not_certified"}

def finalize_files(root,batch,pinned):
    revs=submitted_reviews(root,batch,pinned)
    resolutions={}
    for row in rows(private_read(root,"adjudication.csv"),GOLD_FIELDS):
        if row["case_id"] in resolutions:
            raise ValueError("duplicate adjudication")
        resolutions[row["case_id"]]=label(row)
    adjudicator=Principal(batch.tenant,batch.adjudicator_id,frozenset({"adjudicator"}))
    gold=finalize(batch,pinned,revs,resolutions,adjudicator=adjudicator)
    counts=Counter(v.relation for _,v in gold.labels)
    return gold,{"complete_pairs":len(batch.cases),"review_submissions":len(gold.reviews),
                 "counts":{"same_issue":counts["same_issue"],"different_issue":counts["different_issue"],
                           "uncertain":counts["uncertain"]},
                 "exact_agreement":gold.agreement_count/len(batch.cases),
                 "pilot_size_met":counts["same_issue"]>=100 and counts["different_issue"]+counts["uncertain"]>=100,
                 "gold_sha256":gold.gold_sha256,"status":"review_metadata_only_not_certified"}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action",choices=("screen","prepare","progress","disagreements","finalize"))
    ap.add_argument("private_dir")
    ap.add_argument("--pinned-manifest")
    args=ap.parse_args()
    root=private_dir(args.private_dir)
    if args.action=="screen":
        print(json.dumps(screen_files(root),sort_keys=True))
        return
    batch=load_batch(root)
    if args.action=="prepare":
        result=packet_files(root,batch)
    else:
        if args.pinned_manifest!=batch.manifest_sha256:
            raise ValueError("externally pinned manifest required")
        if args.action=="progress":
            result=review_progress(root,batch,args.pinned_manifest)
        elif args.action=="disagreements":
            result=disagreement_packet(root,batch,args.pinned_manifest)
        else:
            _,result=finalize_files(root,batch,args.pinned_manifest)
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":
    main()
