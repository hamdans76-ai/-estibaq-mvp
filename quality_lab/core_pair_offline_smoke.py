"""Public CI synthetic integration smoke only. Never supply actual review files."""
import argparse
import json
from pathlib import Path
from test_core_pair_csv import PairCSVTests
from quality_lab.core_pair_csv import load_batch, packet_files, disagreement_packet, finalize_files
from quality_lab.core_pair_offline import run

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("model_dir",type=Path)
    ap.add_argument("pinned_snapshot")
    args=ap.parse_args()
    fixture=PairCSVTests()
    try:
        fixture.setUp()
        batch=load_batch(fixture.root)
        packet_files(fixture.root,batch)
        fixture.fill("reviewer_1.csv")
        fixture.fill("reviewer_2.csv")
        disagreement_packet(fixture.root,batch,batch.manifest_sha256)
        gold,_=finalize_files(fixture.root,batch,batch.manifest_sha256)
        result=run(fixture.root,args.model_dir,pinned_manifest=batch.manifest_sha256,
                   pinned_gold=gold.gold_sha256,pinned_snapshot=args.pinned_snapshot,
                   evaluator_id="model",procedure_pilot=True)
        if (result["n"]!=2 or not result["procedure_pilot"] or result["pilot_size_met"]
                or not result["model_weights_verified"] or result["embedding_dimensions"]!=1024
                or set(result["baselines"])!={"lexical","dense","hybrid"}):
            raise ValueError("unexpected synthetic integration result")
        # Intentionally omit accuracy statistics on two fabricated fixtures.
        print(json.dumps({k:result[k] for k in ("n","model_revision","model_snapshot_sha256",
              "weight_bytes","model_weights_verified","embedding_dimensions","procedure_pilot","pilot_size_met")}))
        print("PASS: isolated BGE integration on two fabricated pairs; not independent evaluation")
    finally:
        fixture.doCleanups()

if __name__=="__main__":
    main()
