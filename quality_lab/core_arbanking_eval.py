"""Sandboxed external academic corpus evaluation; no raw rows or models persisted."""
import csv
import hashlib
import io
import json
from collections import defaultdict
from pathlib import Path
from quality_lab.core_external_sample import clean

SOURCE = "https://github.com/SinaLab/ArBanking77"
REVISION = "2e3a5639e254bc28828ed0af6d3059d64d3b97fc"
LICENSE = "CC BY-SA 4.0 as stated by Sina Lab, Birzeit University"
PAPER = "https://aclanthology.org/2023.arabicnlp-1.22/"

def read(path):
    path = Path(path)
    if path.stat().st_size > 6_000_000:
        raise ValueError("source exceeds maximum size")
    raw = path.read_bytes()
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if set(rows.fieldnames or ()) != {"label", "text"}:
        raise ValueError("unexpected source columns")
    groups = defaultdict(list)
    total = malformed = 0
    for row in rows:
        total += 1
        label, txt = row.get("label"), row.get("text")
        if not label or not txt or not clean(txt) or len(label) > 120 or len(txt) > 4000:
            malformed += 1
            continue
        groups[clean(txt)].append(label.strip())
    records = []
    conflict = duplicates = 0
    for text, labels in sorted(groups.items()):
        if len(set(labels)) != 1:
            conflict += len(labels)
            continue
        duplicates += len(labels)-1
        records.append((text, labels[0]))
    return records, dict(raw=total, sha256=hashlib.sha256(raw).hexdigest(),
                         malformed=malformed, conflicting=conflict, duplicate=duplicates)

def evaluate(train_path, test_path):
    from sklearn.dummy import DummyClassifier
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics import accuracy_score, f1_score
    from sklearn.pipeline import make_pipeline
    from sklearn.svm import LinearSVC
    train, train_stats = read(train_path)
    test, test_stats = read(test_path)
    train_keys = {x for x, _ in train}
    before = len(test)
    test = [(x, y) for x, y in test if x not in train_keys]
    train_labels = {y for _, y in train}
    if len(train_labels) != 77 or not test or any(y not in train_labels for _, y in test):
        raise ValueError("unexpected label coverage")
    tx, ty = zip(*train)
    ex, ey = zip(*test)
    model = make_pipeline(TfidfVectorizer(analyzer="char", ngram_range=(2,5),
                                           min_df=2, max_features=60000, sublinear_tf=True),
                          LinearSVC(random_state=42, max_iter=3000))
    dummy = DummyClassifier(strategy="most_frequent")
    model.fit(tx, ty)
    dummy.fit(tx, ty)
    def score(est):
        pred = est.predict(ex)
        return dict(accuracy=float(accuracy_score(ey, pred)),
                    macro_f1=float(f1_score(ey, pred, average="macro", zero_division=0)))
    return dict(source=SOURCE, revision=REVISION, license=LICENSE, paper=PAPER,
                training_file="Banking77_Arabized_MSA_PAL_train.csv",
                test_file="Banking77_Arabized_Saudi_test.csv",
                train_source=train_stats, test_source=test_stats,
                train=len(train), saudi_test=len(test), removed_cross_split_overlap=before-len(test),
                classes=len(train_labels), baseline=score(dummy), model=score(model),
                normalized_overlap=0, independent_reviewed_estibaq_pairs=0, approved=False,
                caveat="Source-defined intent classes and split; not Estibaq complaint pairs, not proof of semantic disjointness or field accuracy.")

if __name__ == "__main__":
    import sys
    print(json.dumps(evaluate(sys.argv[1], sys.argv[2]), ensure_ascii=False, sort_keys=True))
