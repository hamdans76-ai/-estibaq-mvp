"""Synthetic pair diagnostic only: no production deduplication or automatic action."""
from dataclasses import dataclass
from math import hypot, isfinite

@dataclass(frozen=True)
class Pair:
    case_id: str
    left: str
    right: str
    duplicate: bool
    synthetic: bool = True

# Fixed diagnostic threshold declared before running the encoder, not calibrated.
DIAGNOSTIC_THRESHOLD = 0.80

def evaluate_pairs(pairs, encoder, threshold=DIAGNOSTIC_THRESHOLD):
    if type(threshold) not in (int, float) or not isfinite(threshold) or not -1 <= threshold <= 1:
        raise ValueError("invalid threshold")
    pairs = list(pairs)
    if not pairs:
        raise ValueError("empty pairs")
    ids = set()
    for p in pairs:
        if (not isinstance(p, Pair) or p.synthetic is not True
                or type(p.duplicate) is not bool
                or not all(isinstance(x, str) and x.strip() for x in (p.case_id, p.left, p.right))
                or p.case_id in ids):
            raise ValueError("invalid or non-synthetic pair")
        ids.add(p.case_id)
    if {p.duplicate for p in pairs} != {True, False}:
        raise ValueError("both labels required")
    texts = list(dict.fromkeys(t for p in pairs for t in (p.left, p.right)))
    vectors = list(encoder(texts))
    if len(vectors) != len(texts):
        raise ValueError("encoder count mismatch")
    units = {}
    dims = None
    for text, vector in zip(texts, vectors):
        v = tuple(float(x) for x in vector)
        norm = hypot(*v)
        if not v or not norm or not isfinite(norm) or not all(isfinite(x) for x in v):
            raise ValueError("invalid vector")
        if dims is None:
            dims = len(v)
        elif len(v) != dims:
            raise ValueError("dimension mismatch")
        units[text] = tuple(x / norm for x in v)
    tp = fp = tn = fn = 0
    results = []
    for p in pairs:
        score = max(-1.0, min(1.0, sum(a*b for a,b in zip(units[p.left], units[p.right]))))
        predicted = score >= threshold
        tp += int(predicted and p.duplicate)
        fp += int(predicted and not p.duplicate)
        tn += int(not predicted and not p.duplicate)
        fn += int(not predicted and p.duplicate)
        results.append(dict(id=p.case_id, expected=p.duplicate, predicted=predicted, score=score))
    precision = tp/(tp+fp) if tp+fp else 0.0
    recall = tp/(tp+fn)
    f1 = 2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0
    return dict(status="synthetic_diagnostic_unreviewed", n=len(pairs), threshold=threshold,
                tp=tp, fp=fp, tn=tn, fn=fn, precision=precision, recall=recall,
                f1=f1, accuracy=(tp+tn)/len(pairs), cases=results)
