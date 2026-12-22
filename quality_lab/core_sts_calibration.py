"""Calibration research on public general Arabic STS, never complaint matching.

Do not train BGE-M3 or choose policies on the new evaluation sample. No raw
sentence/embedding export. Prior external diagnostic remains immutable.
"""
from collections import Counter,defaultdict
import math
from quality_lab.core_external_sts import STSPair,canonical,select,PER_BIN,GOLD_THRESHOLD
from quality_lab.core_knowledge import tokens

PREVIOUS_DIGEST="c09fa3bff3313cd9000f639e245eedc452c2542a9983e87728fc4dfd4fd4d320"
NEAR_THRESHOLD=0.85
THRESHOLDS=tuple(x/100 for x in range(40,97,2))
DENSE_WEIGHTS=(0.25,0.5,0.75)
PRECISION_FLOOR=0.70


def _texts(pairs):
    return {canonical(t) for p in pairs for t in (p.left,p.right)}


def _grams(text):
    return {text[i:i+3] for i in range(len(text)-2)} if len(text)>=3 else {text}


class NearIndex:
    """Exact and lexical near-match filter; not a semantic leakage proof."""
    def __init__(self,texts):
        self.texts={canonical(x) for x in texts if isinstance(x,str) and canonical(x)}
        self.sizes=[]
        self.lookup=defaultdict(list)
        for i,t in enumerate(sorted(self.texts)):
            grams=_grams(t)
            self.sizes.append(len(grams))
            for g in grams: self.lookup[g].append(i)

    def contains(self,text):
        t=canonical(text)
        if t in self.texts: return True
        if not t: return False
        grams=_grams(t)
        hits=Counter(i for g in grams for i in self.lookup.get(g,()))
        return any(n/(len(grams)+self.sizes[i]-n)>=NEAR_THRESHOLD for i,n in hits.items())


def _filter(rows,excluded):
    index=NearIndex(excluded)
    cache={}
    def blocked(text):
        if not isinstance(text,str): return False
        t=canonical(text)
        if t not in cache: cache[t]=index.contains(t)
        return cache[t]
    filtered=[]; rejected=0
    for r in rows:
        if blocked(r.get("sentence1")) or blocked(r.get("sentence2")):
            rejected+=1
        else:
            filtered.append(r)
    return filtered,rejected


def split(rows,prior,*,per_bin=PER_BIN,previous_per_bin=PER_BIN,expected_previous=PREVIOUS_DIGEST):
    """Recreate and verify prior manifest; exclude previous/dev before next selection.

    Both new samples fixed and stratified before model scoring. Source provides no
    event/group identity; exact and character-trigram separation is not proof of
    semantic/pretraining disjointness.
    """
    rows=list(rows); prior=set(prior)
    old,_,old_digest=select(rows,prior,previous_per_bin)
    if old_digest!=expected_previous: raise ValueError("previous benchmark digest mismatch")
    old_texts=_texts(old)
    blocked=prior|old_texts
    filtered,removed_dev=_filter(rows,blocked)
    dev,dev_counts,dev_digest=select(filtered,blocked,per_bin)
    blocked=blocked|_texts(dev)
    filtered,removed_test=_filter(rows,blocked)
    test,test_counts,test_digest=select(filtered,blocked,per_bin)
    dev_texts=_texts(dev); test_texts=_texts(test)
    if old_texts&dev_texts or old_texts&test_texts or dev_texts&test_texts:
        raise ValueError("split leakage")
    index_dev=NearIndex(old_texts|prior)
    index_test=NearIndex(old_texts|prior|dev_texts)
    if any(index_dev.contains(t) for t in dev_texts) or any(index_test.contains(t) for t in test_texts):
        raise ValueError("near-match split leakage")
    return dev,test,dict(previous_digest=old_digest,development_digest=dev_digest,evaluation_digest=test_digest,
                         previous_n=len(old),development_n=len(dev),evaluation_n=len(test),
                         prior_normalized_texts=len(prior),near_filter=NEAR_THRESHOLD,
                         dev_excluded_source_rows=removed_dev,test_excluded_source_rows=removed_test,
                         dev_counts=dev_counts,test_counts=test_counts,
                         across_split_exact_overlap=0)


def score(pairs,encoder):
    pairs=list(pairs)
    if not pairs or len(pairs)>500 or any(not isinstance(p,STSPair) or type(p.score) not in (int,float)
                                         or not math.isfinite(p.score) or not 0<=p.score<=1 for p in pairs):
        raise ValueError("invalid pairs")
    if len(_texts(pairs))!=2*len(pairs) or "" in _texts(pairs):
        raise ValueError("reused text")
    texts=[t for p in pairs for t in (p.left,p.right)]
    vectors=list(encoder(texts))
    if len(vectors)!=len(texts): raise ValueError("encoder count mismatch")
    units=[]; dim=None
    for v in vectors:
        v=tuple(float(x) for x in v); norm=math.hypot(*v)
        if not v or not norm or not math.isfinite(norm) or not all(math.isfinite(x) for x in v):
            raise ValueError("invalid vector")
        if dim is not None and len(v)!=dim: raise ValueError("dimension mismatch")
        dim=len(v); units.append(tuple(x/norm for x in v))
    lexical=[]; dense=[]
    for i,p in enumerate(pairs):
        a,b=tokens(p.left),tokens(p.right)
        lexical.append(len(a&b)/len(a|b) if a|b else 0.0)
        dense.append(max(-1.0,min(1.0,sum(x*y for x,y in zip(units[2*i],units[2*i+1])))))
    return [p.score for p in pairs],lexical,dense,dim


def classification(gold,scores,threshold):
    if (not gold or len(gold)!=len(scores) or type(threshold) not in (int,float)
        or not math.isfinite(threshold) or not -1<=threshold<=1 or
        any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=1 for x in gold)
        or any(type(x) not in (int,float) or not math.isfinite(x) or not -1<=x<=1 for x in scores)):
        raise ValueError("invalid classification scores")
    y=[g>=GOLD_THRESHOLD for g in gold]
    if not any(y) or all(y): raise ValueError("both gold classes required")
    flags=[s>=threshold for s in scores]
    tp=sum(a and b for a,b in zip(y,flags)); fp=sum(not a and b for a,b in zip(y,flags))
    tn=sum(not a and not b for a,b in zip(y,flags)); fn=sum(a and not b for a,b in zip(y,flags))
    return dict(n=len(y),threshold=threshold,tp=tp,fp=fp,tn=tn,fn=fn,
                precision=tp/(tp+fp) if tp+fp else 0.0,recall=tp/(tp+fn),
                f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0,accuracy=(tp+tn)/len(y))


def fusion(lexical,dense,weight):
    if len(lexical)!=len(dense) or weight not in DENSE_WEIGHTS:
        raise ValueError("invalid fusion")
    return [(1-weight)*a+weight*max(0.0,b) for a,b in zip(lexical,dense)]


def choose(gold,lexical,dense):
    """Fit only on the explicitly provided development scores, not evaluation."""
    dense_options=[classification(gold,dense,t) for t in THRESHOLDS]
    f1_key=lambda x:(x["f1"],x["precision"],x["threshold"])
    best=max(dense_options,key=f1_key)
    hybrids=[dict(dense_weight=w,**classification(gold,fusion(lexical,dense,w),t))
             for w in DENSE_WEIGHTS for t in THRESHOLDS]
    # Ties: F1, higher precision, higher threshold, then prefer lower dense weight.
    hybrid=max(hybrids,key=lambda x:(*f1_key(x),-x["dense_weight"]))
    conservative=[x for x in dense_options if x["tp"] and x["precision"]>=PRECISION_FLOOR]
    conservative=max(conservative,key=lambda x:(x["recall"],x["precision"],x["threshold"])) if conservative else None
    return dict(dense_threshold=best["threshold"],hybrid_threshold=hybrid["threshold"],
                hybrid_dense_weight=hybrid["dense_weight"],conservative_threshold=conservative["threshold"] if conservative else None,
                development_dense=best,development_hybrid=hybrid,development_conservative=conservative,
                development_fixed_dense=classification(gold,dense,0.8),
                development_fixed_hybrid=classification(gold,fusion(lexical,dense,0.5),0.8))


def evaluate_policy(gold,lexical,dense,policy):
    """Apply frozen development choices; nothing is selected by these labels."""
    t=policy["dense_threshold"]; h=policy["hybrid_threshold"]; w=policy["hybrid_dense_weight"]; c=policy["conservative_threshold"]
    if t not in THRESHOLDS or h not in THRESHOLDS or w not in DENSE_WEIGHTS or (c is not None and c not in THRESHOLDS):
        raise ValueError("invalid frozen policy")
    return dict(fixed_lexical=classification(gold,lexical,0.8),
                fixed_dense=classification(gold,dense,0.8),
                calibrated_dense=classification(gold,dense,t),
                fixed_hybrid=classification(gold,fusion(lexical,dense,0.5),0.8),
                calibrated_hybrid=dict(dense_weight=w,**classification(gold,fusion(lexical,dense,w),h)),
                conservative_dense=classification(gold,dense,c) if c is not None else None,
                estibaq_independent_reviewed_pairs_added=0,weights_trained=False,
                status="general_external_sts_only")
