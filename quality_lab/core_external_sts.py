"""Research-only public Arabic sentence-similarity benchmark. No customer data/training.

Publisher scores are not Estibaq incident or same-operational-issue labels.
The model's pretraining overlap is unknown. Only aggregate metrics are emitted.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import unicodedata
from quality_lab.core_knowledge import tokens
from quality_lab.hybrid import normalize

DATASET="silma-ai/silma-arabic-english-sts-dataset-v1.0"
REVISION="18856908c58bc3779ad089ec327093c8761d2523"
FILE="data/s1_ar_ar-00000-of-00001.parquet"
EXPECTED_SHA="1f6f56b25a9611917e5826ff07bbacbc773039612384ea42f7e53134b0c5e274"
PER_BIN=50
GOLD_THRESHOLD=0.8
PRED_THRESHOLD=0.8
SALT="estibaq-external-sts-v1"
PRIOR_FILES=("audit/saudi_eval_100.jsonl","quality_lab/train_1000.jsonl","quality_lab/holdout.jsonl",
             "quality_lab/final_candidate.jsonl","quality_lab/saudi_review_draft.jsonl",
             "quality_lab/core_duplicate_challenge.jsonl","quality_lab/core_dialect_challenge.jsonl")
ARABIC=re.compile(r"[\u0621-\u063a\u0641-\u064a]")


@dataclass(frozen=True)
class STSPair:
    left: str
    right: str
    score: float


def canonical(text):
    return " ".join(re.findall(r"\w+",normalize(unicodedata.normalize("NFKC",text)).casefold()))


def prior_texts(root):
    """Exclude normalized text matches against tracked local corpora and challenge script."""
    root=Path(root)
    prior=set()
    def visit(value):
        if isinstance(value,str) and ARABIC.search(value):
            prior.add(canonical(value))
        elif isinstance(value,dict):
            for x in value.values(): visit(x)
        elif isinstance(value,list):
            for x in value: visit(x)
    for name in PRIOR_FILES:
        for line in (root/name).read_text(encoding="utf-8").splitlines():
            if line.strip():
                visit(json.loads(line))
    # Previous BGE diagnostic includes twelve inline pairs and four retrieval cases.
    import ast
    import textwrap
    script=(root/".github/workflows/core-v2-bge-eval.yml").read_text(encoding="utf-8")
    code=script.split("python - <<'PY'\n",1)[1].rsplit("\n          PY",1)[0]
    for node in ast.walk(ast.parse(textwrap.dedent(code))):
        if isinstance(node,ast.Constant):
            visit(node.value)
    return prior


def _key(pair):
    return tuple(sorted((canonical(pair.left),canonical(pair.right))))


def _hash(value):
    return sha256(json.dumps(value,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def _bin(score):
    return min(4,int(score*5))


def select(rows,excluded=(),per_bin=PER_BIN):
    """Fixed stratification, normalized unordered dedup and no recurring text.

    Conflicting scores for the same normalized pair are removed, not averaged.
    Selection independent of model output; stable hash order and fixed bin quotas.
    """
    if type(per_bin) is not int or not 1<=per_bin<=100:
        raise ValueError("invalid quota")
    excluded={canonical(x) for x in excluded}
    groups=defaultdict(list)
    counts=Counter()
    for row in rows:
        counts["source_rows"]+=1
        a,b,g=row.get("sentence1"),row.get("sentence2"),row.get("score")
        if (row.get("langs")!="ar-ar" or not isinstance(a,str) or not isinstance(b,str)
            or not 1<=len(a)<=2000 or not 1<=len(b)<=2000 or not ARABIC.search(a) or not ARABIC.search(b)
            or type(g) not in (int,float) or not math.isfinite(g) or not 0<=g<=1):
            counts["malformed"]+=1
            continue
        p=STSPair(a,b,float(g)); key=_key(p)
        if not all(key) or key[0]==key[1]:
            counts["normalized_identity"]+=1
            continue
        if set(key)&excluded:
            counts["prior_text_overlap"]+=1
            continue
        groups[key].append(p)
    bins=defaultdict(list)
    for k,ps in groups.items():
        if len({p.score for p in ps})!=1:
            counts["conflicting_rows"]+=len(ps)
            continue
        counts["duplicate_rows"]+=len(ps)-1
        p=min(ps,key=lambda x:(x.left,x.right))
        bins[_bin(p.score)].append((k,p))
    chosen=[]; used=set()
    for b in range(5):
        available=sorted(bins[b],key=lambda x:(_hash([SALT,*x[0]]),x[0]))
        counts[f"bin_{b}_available"]=len(available)
        n=0
        for k,p in available:
            if set(k)&used:
                counts["shared_text_skipped"]+=1
                continue
            chosen.append(p); used.update(k); n+=1
            if n==per_bin: break
        if n!=per_bin:
            raise ValueError(f"insufficient unique pairs in bin {b}")
        counts[f"bin_{b}_selected"]=n
    counts["selected"]=len(chosen)
    counts["unique_selected_texts"]=len(used)
    return chosen,dict(counts),_hash([[_key(p),p.score] for p in chosen])


def _corr(a,b):
    ma=sum(a)/len(a); mb=sum(b)/len(b)
    va=sum((x-ma)**2 for x in a); vb=sum((x-mb)**2 for x in b)
    if not va or not vb: return None
    return round(sum((x-ma)*(y-mb) for x,y in zip(a,b))/math.sqrt(va*vb),6)


def _ranks(xs):
    ranked=sorted(range(len(xs)),key=lambda i:xs[i]); out=[0.0]*len(xs); at=0
    while at<len(ranked):
        end=at+1
        while end<len(ranked) and xs[ranked[end]]==xs[ranked[at]]: end+=1
        rank=(at+1+end)/2
        for i in ranked[at:end]: out[i]=rank
        at=end
    return out


def metrics(gold,scores):
    if (not gold or len(gold)!=len(scores) or any(type(x) not in (int,float) or not math.isfinite(x)
        for x in list(gold)+list(scores))):
        raise ValueError("invalid scores")
    y=[x>=GOLD_THRESHOLD for x in gold]; flag=[x>=PRED_THRESHOLD for x in scores]
    tp=sum(a and b for a,b in zip(y,flag)); fp=sum(not a and b for a,b in zip(y,flag))
    tn=sum(not a and not b for a,b in zip(y,flag)); fn=sum(a and not b for a,b in zip(y,flag))
    return dict(n=len(gold),pearson=_corr(gold,scores),spearman=_corr(_ranks(gold),_ranks(scores)),
                tp=tp,fp=fp,tn=tn,fn=fn,precision=round(tp/(tp+fp),6) if tp+fp else 0,
                recall=round(tp/(tp+fn),6) if tp+fn else 0,
                f1=round(2*tp/(2*tp+fp+fn),6) if 2*tp+fp+fn else 0,
                accuracy=round((tp+tn)/len(gold),6))


def evaluate(pairs,encoder):
    """Compare fixed Jaccard, dense cosine, 50/50 score fusion, not retrieval RRF."""
    pairs=list(pairs)
    if not pairs or len(pairs)>500:
        raise ValueError("invalid benchmark size")
    ks=set()
    texts=[]
    for p in pairs:
        if not isinstance(p,STSPair) or type(p.score) not in (int,float) or not math.isfinite(p.score) or not 0<=p.score<=1:
            raise ValueError("invalid benchmark pair")
        k=_key(p)
        if len(set(k))!=2 or not all(k) or set(k)&ks: raise ValueError("reused benchmark text")
        ks.update(k); texts.extend((p.left,p.right))
    vectors=list(encoder(texts))
    if len(vectors)!=len(texts): raise ValueError("encoder count mismatch")
    units=[]; dims=None
    for v in vectors:
        v=tuple(float(x) for x in v)
        n=math.hypot(*v)
        if not v or not n or not math.isfinite(n) or not all(math.isfinite(x) for x in v):
            raise ValueError("invalid vector")
        if dims is not None and len(v)!=dims: raise ValueError("dimension mismatch")
        dims=len(v); units.append(tuple(x/n for x in v))
    lexical=[]; dense=[]
    for i,p in enumerate(pairs):
        a,b=tokens(p.left),tokens(p.right)
        lexical.append(len(a&b)/len(a|b) if a|b else 0.0)
        dense.append(max(-1.0,min(1.0,sum(x*y for x,y in zip(units[2*i],units[2*i+1])))))
    hybrid=[(a+max(0.0,b))/2 for a,b in zip(lexical,dense)]
    gold=[p.score for p in pairs]
    return dict(status="external_general_sts_diagnostic_not_estibaq_holdout",n=len(pairs),
                thresholds=dict(gold=GOLD_THRESHOLD,prediction=PRED_THRESHOLD),embedding_dimensions=dims,
                lexical=metrics(gold,lexical),dense=metrics(gold,dense),hybrid=metrics(gold,hybrid),
                estibaq_independent_reviewed_pairs_added=0,training_performed=False)
