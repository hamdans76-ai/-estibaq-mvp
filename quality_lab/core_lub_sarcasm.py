"""Exploratory class-imbalance repair on already observed LUB source holdouts.
Output aggregate diagnostic flags only; no model persistence or alert decisions.
"""
import argparse
import json
import numpy as np
from sklearn.metrics import average_precision_score
from sklearn.model_selection import StratifiedKFold
from sklearn.svm import LinearSVC
from quality_lab.core_lub_context import read, split, feature_sets, frozen_embeddings

DATA_SHA = "47ffb64315cbcf8d7d48d2b103f91b621fce04417e14fd5ab9c05d098acc76a0"
PARTITION_IDS = {"Dataset4_1000": "1dcd3290c177f8d073d867380766bec7c431185922572683e838023a2749bba9",
                 "V2_500": "b8c1106cff20dfb4eb61f8a1190112d103cc72bc14d94aa8120b7b39a45705bc"}
THRESHOLDS = tuple(i / 10 for i in range(-15, 16))
MIN_SPECIFICITY = 0.80


def labels(rows):
    if any(r.get("Sarcasm") not in ("نعم", "لا") for r in rows):
        raise ValueError("unexpected sarcasm label")
    return np.array([int(r["Sarcasm"] == "نعم") for r in rows])


def metrics(gold, scores, threshold):
    y = np.asarray(gold)
    s = np.asarray(scores, dtype=float)
    if y.ndim != 1 or y.shape != s.shape or set(y.tolist()) != {0, 1} or not np.all(np.isfinite(s)):
        raise ValueError("invalid binary evaluation")
    if not np.isfinite(threshold):
        raise ValueError("invalid threshold")
    pred = s >= threshold
    tp = int(np.sum((y == 1) & pred))
    fp = int(np.sum((y == 0) & pred))
    tn = int(np.sum((y == 0) & ~pred))
    fn = int(np.sum((y == 1) & ~pred))
    divide = lambda a, b: a / b if b else 0.0
    recall = divide(tp, tp + fn)
    specificity = divide(tn, tn + fp)
    precision = divide(tp, tp + fp)
    macro = (divide(2*tp, 2*tp+fp+fn)+divide(2*tn, 2*tn+fp+fn))/2
    return dict(n=len(y), tp=tp, fp=fp, tn=tn, fn=fn, precision=precision, recall=recall,
                specificity=specificity, accuracy=divide(tp+tn, len(y)), macro_f1=macro,
                review_count=tp+fp, threshold=float(threshold))


def select_threshold(gold, oof):
    """Threshold selection sees training OOF labels and margins only."""
    options = [metrics(gold, oof, threshold) for threshold in THRESHOLDS]
    feasible = [m for m in options if m["specificity"] >= MIN_SPECIFICITY]
    if not feasible:
        return None
    return max(feasible, key=lambda m: (m["macro_f1"], m["specificity"], -abs(m["threshold"]), m["threshold"]))


def matrices(train, test, representation, dense):
    features = feature_sets(train, test, dense)
    return features[representation]


def classifier(x, y, balanced):
    return LinearSVC(random_state=42, max_iter=5000, class_weight="balanced" if balanced else None).fit(x, y)


def evaluate(train, test, representation, dense=None):
    if {r["ID"] for r in train} & {r["ID"] for r in test}:
        raise ValueError("cross split overlap")
    y, gold = labels(train), labels(test)
    if min(np.bincount(y, minlength=2)) < 5:
        raise ValueError("insufficient source training minority")
    oof = np.full(len(train), np.nan)
    # Vectorizers are trained afresh in every inner fold, never on validation input.
    for ti, vi in StratifiedKFold(n_splits=5, shuffle=True, random_state=42).split(np.zeros(len(y)), y):
        a, b = matrices([train[i] for i in ti], [train[i] for i in vi], representation, dense)
        oof[vi] = classifier(a, y[ti], True).decision_function(b)
    chosen = select_threshold(y, oof)
    ft, fe = matrices(train, test, representation, dense)
    base = classifier(ft, y, False).decision_function(fe)
    balanced = classifier(ft, y, True).decision_function(fe)
    result = {}
    for name, scores, threshold in (("plain", base, 0.0), ("balanced", balanced, 0.0)):
        result[name] = dict(**metrics(gold, scores, threshold),
                            average_precision=float(average_precision_score(gold, scores)))
    result["balanced_oof"] = None if chosen is None else dict(
        **metrics(gold, balanced, chosen["threshold"]),
        average_precision=float(average_precision_score(gold, balanced)))
    return dict(training_positive=int(y.sum()), training_negative=int(len(y)-y.sum()),
                oof_selection=chosen, test=result, threshold_selection="train_only_5fold")


def run(path, bge):
    rows, digest = read(path)
    if digest != DATA_SHA:
        raise ValueError("publisher CSV differs from measured pilot")
    folds = {source: split(rows, source) for source in sorted(PARTITION_IDS)}
    for k, (_, _, info) in folds.items():
        if info["sample_id_sha256"] != PARTITION_IDS[k]:
            raise ValueError("prior diagnostic partition changed")
    dense, model = frozen_embeddings(rows) if bge else (None, None)
    representation = "bge_text_context" if bge else "lex_text_context"
    for k, (train, test, info) in folds.items():
        answer = evaluate(train, test, representation, dense)
        print("LUB_SARCASM " + json.dumps(dict(source_sha256=digest, holdout=k, **info,
            representation=representation, model=model, result=answer,
            diagnostic_reused_holdout=True, independent_reviewed_pairs=0, approved=False),
            sort_keys=True), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("csv")
    p.add_argument("--bge", action="store_true")
    args = p.parse_args()
    run(args.csv, args.bge)
