"""Frozen BGE and lexical intent retrieval pilot on source-defined academic splits.
This is not a complaint-pair benchmark, field evaluation, or deployable model.
No raw records, vectors, or model artifacts are exported.
"""
import hashlib
import json
import time
from collections import defaultdict
from pathlib import Path
import numpy as np
from quality_lab.core_arbanking_eval import read, SOURCE, REVISION, LICENSE

TRAIN_SHA = "27e97bc55773c4077180adca298fd5d9bd9d15ab3974b39833d15b864691fa47"
TEST_SHA = "9c01583810f37152a734197c3bf80b6cf9c6d129be25c9e1eac27bc0cd91af74"
MODEL = "BAAI/bge-m3"
MODEL_REV = "694b61558aea4ae2512ed8d0e189d5cf8adc2259"
MODEL_SHA = "993b2248881724788dcab8c644a91dfd63584b6e5604ff2037cb5541e1e38e7e"
SEED = "estibaq-arbanking-pilot-v1-2026-12-22"
PER_TRAIN, PER_TEST, CLASSES, RRF_K = 8, 4, 77, 60

def stratified(rows, labels, n, partition):
    if n <= 0 or len(set(labels)) != len(labels):
        raise ValueError("invalid sample specification")
    groups = defaultdict(list)
    for text, label in rows:
        groups[label].append(text)
    if set(groups) != set(labels):
        raise ValueError("unexpected label coverage")
    result = []
    for label in sorted(labels):
        if len(set(groups[label])) != len(groups[label]) or len(groups[label]) < n:
            raise ValueError("insufficient unique rows per class")
        ordered = sorted(groups[label], key=lambda text: (
            hashlib.sha256((SEED + "\0" + partition + "\0" + label + "\0" + text).encode()).digest(), text))
        result.extend((text, label) for text in ordered[:n])
    return result

def prepare(train_path, test_path):
    train, tr = read(train_path)
    test, te = read(test_path)
    if tr["sha256"] != TRAIN_SHA or te["sha256"] != TEST_SHA:
        raise ValueError("source changed; do not reuse frozen sample")
    all_train = {t for t, _ in train}
    test = [(t, y) for t, y in test if t not in all_train]
    labels = sorted({y for _, y in train})
    if len(labels) != CLASSES or len(train) != 21550 or len(test) != 3532:
        raise ValueError("unexpected prepared corpus size")
    training = stratified(train, labels, PER_TRAIN, "train")
    testing = stratified(test, labels, PER_TEST, "test")
    if {t for t,y in training} & {t for t,y in testing}:
        raise ValueError("cross split overlap")
    # Aggregate digest of selected rows only, no text released.
    sample_hash = hashlib.sha256(json.dumps([training, testing], ensure_ascii=False,
                                            separators=(",", ":")).encode()).hexdigest()
    return training, testing, labels, sample_hash

def intent_scores(doc_scores, doc_labels, classes):
    matrix = np.asarray(doc_scores, dtype=float)
    if matrix.ndim != 2 or matrix.shape[1] != len(doc_labels) or not np.isfinite(matrix).all():
        raise ValueError("invalid score matrix")
    if len(set(classes)) != len(classes) or set(doc_labels) != set(classes):
        raise ValueError("label coverage mismatch")
    return np.column_stack([matrix[:, [i for i,v in enumerate(doc_labels) if v == c]].max(axis=1)
                            for c in classes])

def ranks(scores):
    scores = np.asarray(scores, dtype=float)
    if scores.ndim != 2 or not np.isfinite(scores).all():
        raise ValueError("invalid ranks")
    # Columns are alphabetically fixed intent labels; stable tie break.
    return np.argsort(-scores, axis=1, kind="stable")

def fusion(a, b, k=RRF_K):
    a,b=np.asarray(a),np.asarray(b)
    if a.shape != b.shape or a.ndim != 2 or k <= 0:
        raise ValueError("incompatible ranks")
    target = np.arange(a.shape[1])
    if not np.all(np.sort(a, axis=1)==target) or not np.all(np.sort(b,axis=1)==target):
        raise ValueError("invalid permutations")
    ar=np.argsort(a,axis=1); br=np.argsort(b,axis=1)
    return ranks(1/(k+ar+1)+1/(k+br+1))

def metrics(order, gold, classes):
    from sklearn.metrics import f1_score
    order=np.asarray(order)
    if order.shape != (len(gold),len(classes)) or len(gold)==0:
        raise ValueError("invalid evaluation shape")
    if len(set(classes))!=len(classes) or not set(gold)<=set(classes):
        raise ValueError("unknown gold")
    if not np.all(np.sort(order,axis=1)==np.arange(len(classes))):
        raise ValueError("invalid ranking")
    lookup={c:i for i,c in enumerate(classes)}
    relevant=np.array([lookup[g] for g in gold])
    pos=np.argmax(order==relevant[:,None],axis=1)+1
    pred=[classes[i] for i in order[:,0]]
    return dict(n=len(gold), correct_at_1=int((pos==1).sum()), recall_at_1=float((pos==1).mean()),
                recall_at_3=float((pos<=3).mean()), mrr_at_3=float(np.where(pos<=3,1/pos,0).mean()),
                macro_f1_at_1=float(f1_score(gold,pred,labels=classes,average="macro",zero_division=0)))

def compare(train, test, classes, encoder):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.svm import LinearSVC
    from sklearn.metrics import accuracy_score,f1_score
    tx,ty=zip(*train); ex,ey=zip(*test)
    if {x for x in tx}&{x for x in ex}:
        raise ValueError("training/eval overlap")
    start=time.perf_counter()
    lex=TfidfVectorizer(analyzer="char",ngram_range=(2,5),sublinear_tf=True)
    ft=lex.fit_transform(tx); fe=lex.transform(ex)
    a=ranks(intent_scores((fe@ft.T).toarray(),ty,classes))
    lexical_seconds=time.perf_counter()-start
    start=time.perf_counter()
    vectors=np.asarray(encoder(list(tx)+list(ex)),dtype=float)
    if vectors.ndim!=2 or vectors.shape[0]!=len(tx)+len(ex) or not np.isfinite(vectors).all():
        raise ValueError("unexpected encoder output")
    norm=np.linalg.norm(vectors,axis=1)
    if np.any(norm<=0):
        raise ValueError("zero embedding")
    vectors=vectors/norm[:,None]
    vt,ve=vectors[:len(tx)],vectors[len(tx):]
    b=ranks(intent_scores(ve@vt.T,ty,classes))
    embedding_seconds=time.perf_counter()-start
    c=fusion(a,b)
    def classifier(t,e):
        est=LinearSVC(random_state=42,max_iter=3000).fit(t,ty)
        pred=est.predict(e)
        return dict(accuracy=float(accuracy_score(ey,pred)),macro_f1=float(f1_score(ey,pred,labels=classes,average="macro",zero_division=0)))
    return dict(retrieval={name:metrics(order,ey,classes) for name,order in [
                    ("lexical",a),("bge_dense",b),("rrf_hybrid",c)]},
                fitted_intent_classifiers={"char_tfidf_svc":classifier(ft,fe),
                                            "frozen_bge_svc":classifier(vt,ve)},
                lexical_seconds=lexical_seconds,embedding_and_dense_seconds=embedding_seconds,
                embedding_dimensions=int(vectors.shape[1]))

def run(train_path,test_path):
    import torch
    from huggingface_hub import snapshot_download
    from transformers import AutoModel,AutoTokenizer
    training,testing,classes,sample_hash=prepare(train_path,test_path)
    torch.set_num_threads(2)
    start=time.perf_counter()
    snap=snapshot_download(MODEL,revision=MODEL_REV,
                           allow_patterns=["*.json","sentencepiece.bpe.model","model.safetensors"])
    with (Path(snap)/"model.safetensors").open("rb") as f:
        digest=hashlib.file_digest(f,"sha256").hexdigest()
    if digest!=MODEL_SHA:
        raise ValueError("weight digest mismatch")
    model=AutoModel.from_pretrained(snap,revision="694b61558aea4ae2512ed8d0e189d5cf8adc2259",
                                    local_files_only=True,trust_remote_code=False,
                                    weights_only=True,use_safetensors=True).eval()
    tok=AutoTokenizer.from_pretrained(snap,revision="694b61558aea4ae2512ed8d0e189d5cf8adc2259",
                                      local_files_only=True,trust_remote_code=False)
    setup_seconds=time.perf_counter()-start
    def encode(texts):
        out=[]
        for i in range(0,len(texts),8):
            inputs=tok(texts[i:i+8],padding=True,truncation=True,max_length=96,return_tensors="pt")
            with torch.inference_mode():
                out.append(model(**inputs).last_hidden_state[:,0].cpu().numpy())
        return np.concatenate(out,axis=0)
    result=compare(training,testing,classes,encode)
    print(json.dumps(dict(source=SOURCE,revision=REVISION,license=LICENSE,
                    train_source_sha256=TRAIN_SHA,test_source_sha256=TEST_SHA,sample_sha256=sample_hash,
                    train=len(training),test=len(testing),classes=len(classes),sampling=SEED,
                    model=MODEL,model_revision=MODEL_REV,weight_sha256=digest,
                    setup_seconds=setup_seconds,normalized_overlap=0,
                    independent_reviewed_pairs=0,approved=False,
                    task="source-defined intent label retrieval and classification, not incident similarity",
                    **result),sort_keys=True))

if __name__=="__main__":
    import sys
    run(sys.argv[1],sys.argv[2])
