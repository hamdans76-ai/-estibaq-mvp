"""Actual isolated BGE-M3 diagnostic on a newly onboarded synthetic source."""
import json
import sys
from pathlib import Path
from quality_lab.core_pair_offline import (_encoder,private_dir,require_offline_interfaces,snapshot_info)
from quality_lab.core_onboarding_demo import DemoLab,records,ANALYST,TENANT,SERVICE,SOURCE,PILOT

def main():
    require_offline_interfaces()
    root=private_dir(Path(sys.argv[1]))
    info=snapshot_info(root)
    if info["snapshot_sha256"]!=sys.argv[2]:
        raise ValueError("unexpected snapshot")
    encoder=_encoder(root)
    phrases=("طلبي ما وصل","طلبي للحين ما وصل","تأخر وصول الطلب","ما وصل الطلب","الطلب ما وصل")
    def scoped_encode(texts):
        if tuple(texts)!=phrases:
            raise ValueError("unexpected authorized snapshot")
        return encoder(texts)
    d=DemoLab(encoder=scoped_encode)
    try:
        d.provision();d.start()
        if d.api.ingest(d.token(ANALYST),TENANT,SERVICE,PILOT,SOURCE,records(phrases))!=5:
            raise ValueError("unexpected ingestion")
        r=d.api.analyze(d.token(ANALYST),TENANT,SERVICE,PILOT,"support")
        if (r["accepted"]!=5 or r["legacy_missing"]!=5 or r["semantic"]["dimensions"]!=1024
                or not 0<=r["semantic"]["count"]<=10 or r["candidate"]["status"]!="review_only"
                or r["local_arms"]!=["legacy_structured","candidate_text"] or r["release_authorized"]):
            raise ValueError("unexpected diagnostic")
        print("ESTIBAQ_ONBOARDING_BGE "+json.dumps(dict(accepted=r["accepted"],legacy_missing=r["legacy_missing"],
              local_arms=r["local_arms"],semantic=r["semantic"],model_snapshot_sha256=info["snapshot_sha256"],
              weight_bytes=info["weight_bytes"],model_weights_verified=True,release_authorized=False)))
    finally:d.close()

if __name__=="__main__":main()
