"""Local, aggregate-only evaluation with independently pinned BGE model assets.

No downloading, production access, real complaint support or training.
The steward must verify provenance and isolate the machine and private I/O.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
from quality_lab.core_pair_csv import private_dir, private_read, load_batch, finalize_files
from quality_lab.core_pair_holdout import MODEL_REVISION, WEIGHTS_SHA256, Principal, evaluate

FILES = frozenset({"config.json", "tokenizer.json", "tokenizer_config.json",
                   "special_tokens_map.json", "sentencepiece.bpe.model",
                   "model.safetensors"})
WEIGHT_BYTES = 2271064456
DIMENSIONS = 1024
# Recorded from the verified pinned-revision CI fetch 51294615279.
SNAPSHOT_SHA256 = "883e7952b66cb76e41c8df8151376d305df45bed60cd5e124baa57d062a5539b"
MAX_SUPPORT_BYTES = 32_000_000

def snapshot_info(directory):
    root=private_dir(directory)
    if set(p.name for p in root.iterdir())!=FILES:
        raise ValueError("exact six-file model snapshot required")
    files={}
    for name in sorted(FILES):
        path=private_read(root,name)
        size=path.stat().st_size
        if name=="model.safetensors":
            if size!=WEIGHT_BYTES:
                raise ValueError("unexpected model weight size")
        elif not 0<size<=MAX_SUPPORT_BYTES:
            raise ValueError("invalid model support file size")
        with path.open("rb") as f:
            sha=hashlib.file_digest(f,"sha256").hexdigest()
        if name=="model.safetensors" and sha!=WEIGHTS_SHA256:
            raise ValueError("unexpected model weight SHA256")
        files[name]={"bytes":size,"sha256":sha}
    serialized=json.dumps({"revision":MODEL_REVISION,"files":files},sort_keys=True,separators=(",",":"))
    snapshot_sha=hashlib.sha256(serialized.encode()).hexdigest()
    if snapshot_sha!=SNAPSHOT_SHA256:
        raise ValueError("unexpected complete model snapshot SHA256")
    return {"revision":MODEL_REVISION,"weight_bytes":WEIGHT_BYTES,
            "weights_sha256":WEIGHTS_SHA256,
            "snapshot_sha256":snapshot_sha,"files":files}

def require_offline_interfaces():
    # Linux reflects the process network namespace. This alone is not a
    # sandbox: isolate IPC, credentials and disk access separately.
    path=Path("/proc/net/dev")
    if not path.is_file():
        raise PermissionError("Linux network-isolated environment required")
    rows=path.read_text().splitlines()[2:]
    interfaces={line.split(":",1)[0].strip() for line in rows if ":" in line}
    if interfaces!={"lo"}:
        raise PermissionError("network interfaces other than loopback are present")

def _encoder(directory):
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      HF_HUB_DISABLE_TELEMETRY="1", TORCH_FORCE_WEIGHTS_ONLY_LOAD="1")
    import torch
    from transformers import AutoModel, AutoTokenizer
    # Explicit immutable revision as well as local snapshot byte verification.
    tok=AutoTokenizer.from_pretrained(str(directory),
        revision="694b61558aea4ae2512ed8d0e189d5cf8adc2259",
        local_files_only=True,trust_remote_code=False)
    model=AutoModel.from_pretrained(str(directory),
        revision="694b61558aea4ae2512ed8d0e189d5cf8adc2259",
        local_files_only=True,trust_remote_code=False,
        weights_only=True,use_safetensors=True).eval()
    if model.config.hidden_size!=DIMENSIONS:
        raise ValueError("unexpected embedding dimension")
    def encode(texts):
        vectors=[]
        for i in range(0,len(texts),8):
            inputs=tok(texts[i:i+8],padding=True,truncation=True,max_length=256,return_tensors="pt")
            with torch.inference_mode():
                vectors.extend(model(**inputs).last_hidden_state[:,0].tolist())
        return vectors
    return encode

def run(review_dir,model_dir,*,pinned_manifest,pinned_gold,pinned_snapshot,evaluator_id,procedure_pilot=False):
    root=private_dir(review_dir)
    model_root=private_dir(model_dir)
    if root==model_root or root in model_root.parents or model_root in root.parents:
        raise ValueError("review and model directories must be disjoint")
    require_offline_interfaces()
    batch=load_batch(root)
    if batch.manifest_sha256!=pinned_manifest:
        raise ValueError("externally pinned manifest required")
    gold,metadata=finalize_files(root,batch,pinned_manifest)
    if gold.gold_sha256!=pinned_gold:
        raise ValueError("externally pinned gold required")
    if not procedure_pilot and not metadata["pilot_size_met"]:
        raise ValueError("target composition not met; procedure pilot must be explicit")
    info=snapshot_info(model_root)
    if info["snapshot_sha256"]!=pinned_snapshot:
        raise ValueError("externally pinned model snapshot required")
    def encode(texts):
        vectors=_encoder(model_root)(texts)
        if any(len(v)!=DIMENSIONS for v in vectors):
            raise ValueError("unexpected output vector dimension")
        return vectors
    result=evaluate(batch,pinned_manifest,gold,pinned_gold,encode,
                    evaluator=Principal(batch.tenant,evaluator_id,frozenset({"model_evaluator"})),
                    model_revision=MODEL_REVISION,weights_sha256=info["weights_sha256"])
    result.update(model_snapshot_sha256=info["snapshot_sha256"],
                  model_weights_verified=True,weight_bytes=info["weight_bytes"],
                  max_token_length=256,embedding_dimensions=DIMENSIONS,
                  procedure_pilot=procedure_pilot,
                  status="local_review_evaluation_not_release_approval")
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    scan=sub.add_parser("inspect-model")
    scan.add_argument("model_dir")
    ev=sub.add_parser("evaluate")
    ev.add_argument("review_dir")
    ev.add_argument("model_dir")
    for name in ("pinned-manifest","pinned-gold","pinned-snapshot","evaluator-id"):
        ev.add_argument("--"+name,required=True)
    ev.add_argument("--procedure-pilot",action="store_true")
    args=parser.parse_args()
    try:
        if args.action=="inspect-model":
            result=snapshot_info(args.model_dir)
        else:
            result=run(args.review_dir,args.model_dir,pinned_manifest=args.pinned_manifest,
                       pinned_gold=args.pinned_gold,pinned_snapshot=args.pinned_snapshot,
                       evaluator_id=args.evaluator_id,procedure_pilot=args.procedure_pilot)
    except Exception:
        # Parser or inference exceptions may include private text/path fragments.
        parser.exit(1,"Local verification or evaluation failed; inspect privately without exporting review data.\n")
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":
    main()
