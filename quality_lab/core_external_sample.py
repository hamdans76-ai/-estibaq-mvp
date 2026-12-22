"""Isolated experiment on the publisher's free synthetic dialogue sample.
Never imports data into the application store or the independent pair holdout.
No model or raw texts are written to artifacts; only aggregate evidence.
"""
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

SOURCE = "https://huggingface.co/datasets/dev-hussein/saudi-arabic-cs-conversations"
REVISION = "c256760b6c4e641a65585196793e9a2bb9fb7d85"
FILE = "data/sample_100.jsonl"
LICENSE = "Apache-2.0 (publisher-declared for free synthetic sample)"
MAX_BYTES = 1_000_000

def clean(text):
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"https?://\S+|\S+@\S+|@\w+", " ", text)
    text = re.sub(r"\d+", " ", text)
    text = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", text)
    text = re.sub(r"[^\u0621-\u063a\u0641-\u064a\s]", " ", text)
    return " ".join(text.split())

def prepare(rows):
    groups = defaultdict(list)
    ids = set()
    invalid = 0
    for row in rows:
        if not isinstance(row, dict):
            invalid += 1
            continue
        ident, meta, conv = row.get("id"), row.get("metadata"), row.get("conversation")
        if not isinstance(ident, str) or not ident or ident in ids:
            raise ValueError("missing or duplicate dialogue identifiers")
        ids.add(ident)
        if not isinstance(meta, dict) or not isinstance(conv, list):
            invalid += 1
            continue
        label = meta.get("sentiment")
        first = next((t.get("content") for t in conv
                      if isinstance(t, dict) and t.get("role") == "user"), None)
        if not isinstance(label, str) or not label.strip() or not isinstance(first, str):
            invalid += 1
            continue
        if len(label) > 80 or len(first) > 4000:
            invalid += 1
            continue
        key = clean(first)
        if len(key) < 8:
            invalid += 1
            continue
        groups[key].append((ident, label.strip()))
    result = []
    conflicts = duplicates = 0
    for key, members in sorted(groups.items()):
        if len({label for _, label in members}) != 1:
            conflicts += len(members)
            continue
        duplicates += len(members) - 1
        result.append((key, members[0][1]))
    return result, dict(invalid=invalid, conflicts=conflicts, duplicates=duplicates)

def experiment(path):
    from sklearn.dummy import DummyClassifier
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, f1_score
    from sklearn.model_selection import train_test_split
    from sklearn.pipeline import make_pipeline

    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("file exceeds bound")
    raw = path.read_bytes()
    rows = [json.loads(line) for line in raw.decode("utf-8-sig").splitlines() if line.strip()]
    if len(rows) != 100:
        raise ValueError("expected exactly 100 publisher sample dialogues")
    prepared, counts = prepare(rows)
    if counts["invalid"] or counts["conflicts"]:
        raise ValueError("invalid or conflicting sample rows")
    distribution = Counter(label for _, label in prepared)
    if len(distribution) < 2 or min(distribution.values()) < 5:
        raise ValueError("insufficient examples per label")
    train, test = train_test_split(prepared, test_size=.3,
                                   stratify=[label for _, label in prepared], random_state=42)
    tx, ty = zip(*train)
    ex, ey = zip(*test)
    if set(tx) & set(ex):
        raise ValueError("normalized-text overlap")
    model = make_pipeline(TfidfVectorizer(analyzer="char", ngram_range=(2,5), sublinear_tf=True),
                          LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42))
    dummy = DummyClassifier(strategy="most_frequent")
    model.fit(tx, ty)
    dummy.fit(tx, ty)
    def metrics(estimator):
        pred = estimator.predict(ex)
        return {"accuracy": float(accuracy_score(ey, pred)),
                "macro_f1": float(f1_score(ey, pred, average="macro", zero_division=0))}
    return dict(source=SOURCE, revision=REVISION, file=FILE, license=LICENSE,
                sha256=hashlib.sha256(raw).hexdigest(), source_dialogues=len(rows),
                prepared=len(prepared), train=len(train), internal_test=len(test),
                normalized_overlap=0, label_counts=dict(sorted(distribution.items())),
                train_label_counts=dict(Counter(ty)), test_label_counts=dict(Counter(ey)),
                exclusions=counts, baseline=metrics(dummy), model=metrics(model),
                label_scope="publisher dialogue sentiment metadata; first customer turn is input",
                synthetic=True, independent_reviewed_pairs=0, approved=False)

if __name__ == "__main__":
    import sys
    print(json.dumps(experiment(sys.argv[1]), ensure_ascii=False, sort_keys=True))
