"""Research-only LUB V2 source-version holdout. No raw data or models leave CI."""
import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

import numpy as np

SOURCE = "NABA-AI/LUB-Saudi-Arabic-Intent"
REVISION = "7aed5acc46227200dac1765cde5f9026c34a2ff6"
EXPECTED_ROWS = 1500
FIELDS = ("ID", "Text", "Region", "Context", "Surface_Meaning", "Intended_Meaning",
          "Intent_Type", "Emotion", "Emotion_Intensity", "Sarcasm", "Sarcasm_Intensity",
          "Polarity_Surface", "Polarity_Intent", "Relation", "Customer_Service",
          "Complaint", "Escalation_Risk", "Explanation", "Source")
TASKS = {"Complaint": ("لا", "نعم"), "Sarcasm": ("لا", "نعم"),
         "Polarity_Intent": ("إيجابي", "سلبي", "محايد")}
NEAR = 0.85


def normalized(value):
    value = unicodedata.normalize("NFKC", value).casefold()
    value = "".join(c for c in value if not unicodedata.category(c).startswith("M"))
    value = value.translate(str.maketrans("أإآٱىة", "اااايه"))
    value = re.sub(r"\d+", " 0 ", value)
    value = re.sub(r"[^\w\s]", " ", value.replace("ـ", ""))
    return " ".join(value.split())


def read(path):
    raw = Path(path).read_bytes()
    if len(raw) > 2_000_000 or not raw:
        raise ValueError("unexpected file size")
    import io
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    if tuple(reader.fieldnames or ()) != FIELDS:
        raise ValueError("unexpected source schema")
    rows = []
    ids = set()
    for row in reader:
        if set(row) != set(FIELDS) or any(not isinstance(row[k], str) for k in FIELDS):
            raise ValueError("malformed record")
        r = {k: row[k].strip() for k in ("ID", "Text", "Context", "Source", "Region",
             "Polarity_Surface", "Customer_Service", *TASKS)}
        if not all(r.values()) or r["ID"] in ids or any(len(r[k]) > 2000 for k in r):
            raise ValueError("invalid row")
        if not all(normalized(r[k]) for k in ("Text", "Context")):
            raise ValueError("missing normalized input")
        if any(r[k] not in labels for k, labels in TASKS.items()) or r["Polarity_Surface"] not in TASKS["Polarity_Intent"] or r["Customer_Service"] not in TASKS["Complaint"]:
            raise ValueError("unknown target label")
        ids.add(r["ID"])
        rows.append(r)
    if len(rows) != EXPECTED_ROWS or len({r["Source"] for r in rows}) != 2:
        raise ValueError("unexpected corpus size/version groups")
    return sorted(rows, key=lambda r: r["ID"]), hashlib.sha256(raw).hexdigest()


def split(rows, holdout):
    """Remove within-split repeated normalized texts or contexts; reject conflicts.
    Compare held-out text/context separately against training using stateless hashing.
    No learned vocabulary or target annotation is used to decide cross-source proximity.
    """
    from sklearn.feature_extraction.text import HashingVectorizer
    groups = {r["Source"] for r in rows}
    if len(groups) != 2 or holdout not in groups:
        raise ValueError("expected two source versions")
    def unique(part):
        # If repeated inputs give different target labels, omit every conflicting row.
        bad = set()
        for field in ("Text", "Context"):
            mapping = {}
            for r in part:
                key = normalized(r[field])
                mapping.setdefault(key, []).append(r)
            for members in mapping.values():
                if len({tuple(r[t] for t in TASKS) for r in members}) > 1:
                    bad.update(r["ID"] for r in members)
        seen = {k: set() for k in ("Text", "Context")}
        kept = []
        for r in sorted(part, key=lambda r: r["ID"]):
            keys = {k: normalized(r[k]) for k in seen}
            if r["ID"] in bad or any(v in seen[k] for k, v in keys.items()):
                continue
            kept.append(r)
            for k, v in keys.items():
                seen[k].add(v)
        return kept
    tr0 = [r for r in rows if r["Source"] != holdout]
    te0 = [r for r in rows if r["Source"] == holdout]
    train, test = unique(tr0), unique(te0)
    if not train or not test:
        raise ValueError("empty source partition")
    excluded = set()
    vec = HashingVectorizer(analyzer="char", ngram_range=(3, 5), n_features=2**20,
                            alternate_sign=False, norm="l2")
    for k in ("Text", "Context"):
        tx = [normalized(r[k]) for r in train]
        ex = [normalized(r[k]) for r in test]
        seen = set(tx)
        # Bound memory and compare only examples across source versions.
        ft = vec.transform(tx)
        fe = vec.transform(ex)
        scores = (fe @ ft.T).max(axis=1).toarray().ravel()
        excluded.update(i for i, (v, s) in enumerate(zip(ex, scores)) if v in seen or s >= NEAR)
    test = [r for i, r in enumerate(test) if i not in excluded]
    if not test:
        raise ValueError("empty evaluation after overlap filtering")
    for task, labels in TASKS.items():
        if {r[task] for r in train} != set(labels) or {r[task] for r in test} != set(labels):
            raise ValueError("missing label coverage " + task)
    digest = hashlib.sha256(json.dumps([[r["ID"] for r in part] for part in (train, test)],
                                       separators=(",", ":")).encode()).hexdigest()
    return train, test, dict(raw_train=len(tr0), raw_test=len(te0), train=len(train), test=len(test),
                            train_internal_removed=len(tr0)-len(train),
                            test_internal_removed=len(te0)-len(test)-len(excluded),
                            cross_source_removed=len(excluded), sample_id_sha256=digest,
                            exact_normalized_cross_overlap=0)


def evaluate(train, test, feature_sets):
    from sklearn.metrics import accuracy_score, f1_score, confusion_matrix
    from sklearn.svm import LinearSVC
    report = {}
    for task, labels in TASKS.items():
        y = [r[task] for r in train]
        gold = np.array([r[task] for r in test])
        majority = Counter(y).most_common(1)[0][0]
        def score(pred):
            pred = np.asarray(pred)
            result = dict(accuracy=float(accuracy_score(gold, pred)),
                          macro_f1=float(f1_score(gold, pred, labels=labels, average="macro", zero_division=0)),
                          confusion=confusion_matrix(gold, pred, labels=labels).tolist(),
                          labels=list(labels))
            if task == "Complaint":
                service = np.array([r["Customer_Service"] == "نعم" for r in test])
                if service.any():
                    result["customer_service"] = dict(n=int(service.sum()),
                        accuracy=float(accuracy_score(gold[service], pred[service])),
                        macro_f1=float(f1_score(gold[service], pred[service], labels=labels,
                                              average="macro", zero_division=0)))
                subgroup = np.array([r["Polarity_Surface"] == "إيجابي" for r in test])
                positive = subgroup & (gold == "نعم")
                negative = subgroup & (gold == "لا")
                result["surface_positive"] = dict(complaint_n=int(positive.sum()),
                    detected=int((positive & (pred=="نعم")).sum()), noncomplaint_n=int(negative.sum()),
                    false_positive=int((negative & (pred=="نعم")).sum()))
            return result
        out = {"majority": score([majority]*len(test))}
        for name, (ft, fe) in feature_sets.items():
            model = LinearSVC(random_state=42, max_iter=5000).fit(ft, y)
            pred = model.predict(fe)
            margins = model.decision_function(fe)
            gap = np.abs(margins) if margins.ndim == 1 else np.diff(np.sort(margins, axis=1)[:, -2:], axis=1).ravel()
            selected = gap >= 0.5
            out[name] = dict(**score(pred), review_margin_0_5=dict(
                selected=int(selected.sum()), correct=int((selected & (pred == gold)).sum()),
                abstained=int((~selected).sum())))
        report[task] = out
    return report


def feature_sets(train, test, dense=None):
    from scipy.sparse import hstack
    from sklearn.feature_extraction.text import TfidfVectorizer
    result = {}
    fields = ("Text", "Context")
    for field in fields:
        vec = TfidfVectorizer(analyzer="char", ngram_range=(2, 5), sublinear_tf=True)
        result["lex_" + field.lower()] = (vec.fit_transform([r[field] for r in train]),
                                           vec.transform([r[field] for r in test]))
    result["lex_text_context"] = tuple(hstack([result["lex_" + k.lower()][i] for k in fields]).tocsr()
                                       for i in (0, 1))
    if dense is not None:
        for field in fields:
            result["bge_" + field.lower()] = tuple(np.array([dense[r["ID"], field] for r in part])
                                                  for part in (train, test))
        result["bge_text_context"] = tuple(np.hstack([result["bge_" + k.lower()][i] for k in fields]) / np.sqrt(2)
                                           for i in (0, 1))
    return result


def frozen_embeddings(rows):
    import torch
    from huggingface_hub import snapshot_download
    from transformers import AutoModel, AutoTokenizer
    model_id = "BAAI/bge-m3"
    revision = "694b61558aea4ae2512ed8d0e189d5cf8adc2259"
    expected = "993b2248881724788dcab8c644a91dfd63584b6e5604ff2037cb5541e1e38e7e"
    torch.set_num_threads(2)
    snap = snapshot_download(model_id, revision=revision,
        allow_patterns=["*.json", "sentencepiece.bpe.model", "model.safetensors"])
    with (Path(snap)/"model.safetensors").open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != expected:
        raise ValueError("weight digest mismatch")
    model = AutoModel.from_pretrained(snap, revision="694b61558aea4ae2512ed8d0e189d5cf8adc2259",
        local_files_only=True, trust_remote_code=False, weights_only=True, use_safetensors=True).eval()
    tok = AutoTokenizer.from_pretrained(snap, revision="694b61558aea4ae2512ed8d0e189d5cf8adc2259",
        local_files_only=True, trust_remote_code=False)
    keys = [(r["ID"], field) for r in rows for field in ("Text", "Context")]
    texts = [r[field] for r in rows for field in ("Text", "Context")]
    vectors = []
    for i in range(0, len(texts), 8):
        batch = tok(texts[i:i+8], padding=True, truncation=True, max_length=128, return_tensors="pt")
        with torch.inference_mode():
            v = model(**batch).last_hidden_state[:,0].cpu().numpy()
        norm = np.linalg.norm(v, axis=1)
        if v.shape[1] != 1024 or not np.isfinite(v).all() or np.any(norm <= 0):
            raise ValueError("bad embeddings")
        vectors.extend(v / norm[:,None])
    return dict(zip(keys, vectors)), dict(model=model_id, revision=revision, weight_sha256=digest,
                                          dimensions=1024, max_tokens=128)


def run(path, with_bge):
    rows, digest = read(path)
    sources = sorted({r["Source"] for r in rows})
    # Validate and freeze partitions before generating any model features.
    folds = {s: split(rows, s) for s in sources}
    print("LUB_INPUT " + json.dumps(dict(source=SOURCE, revision=REVISION, sha256=digest,
        rows=len(rows), source_counts=dict(Counter(r["Source"] for r in rows)),
        partitions={k:v[2] for k,v in folds.items()}, license="CC BY 4.0",
        synthetic=True, independent_reviewed_pairs=0, near_text_context_threshold=NEAR,
        approved=False), sort_keys=True), flush=True)
    dense, model = frozen_embeddings(rows) if with_bge else (None, None)
    for s, (train, test, profile) in folds.items():
        # The context itself is synthetic and may give away intended labels;
        # context-only is a diagnostic, not an independently established causal benefit.
        result = evaluate(train, test, feature_sets(train, test, dense))
        print("LUB_FOLD " + json.dumps(dict(holdout=s, **profile, model=model, tasks=result,
            scope="synthetic source-version holdout, not independent field validation"), sort_keys=True), flush=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("csv")
    parser.add_argument("--bge", action="store_true")
    args = parser.parse_args()
    run(args.csv, args.bge)
