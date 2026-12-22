"""Fabricated crash-gap demonstration with external ticket and actual SQLite."""
import json
import os
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory
from datetime import timedelta
from quality_lab.core_alert_demo import example
from quality_lab.core_case_demo import _time
from quality_lab.core_case_store import CaseStore,empty_checkpoint


def recovery_demo(as_of):
    day=as_of-timedelta(days=1)
    l,r,scope=example(day)
    analyst=dict(tenant="demo",roles={"analyst"},actor="demo-analyst")
    recovery=dict(tenant="demo",roles={"case_recovery"},actor="demo-recovery")
    identity=(scope,"recovery-demo","delivery_delay")
    key=token_bytes(32)
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/"case.sqlite"
        journal=Path(tmp)/"pending.json"
        store=CaseStore(path,key)
        base=store.apply(*identity,empty_checkpoint(),"open",l,r,day,now=_time(day,9),**analyst)
        ticket=store.prepare(*identity,base,"acknowledge",now=_time(day,11),**analyst)
        # Write the exact pending ticket before append. This local file is
        # only a fixture for an independently trusted caller journal.
        with journal.open("w",encoding="utf-8") as file:
            json.dump(ticket,file,ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())
        first=store.recover(*identity,base,ticket,**recovery)
        # Simulate lost acknowledgement, not a real process kill in UI.
        restored=CaseStore(path,key)
        second=restored.recover(*identity,base,json.loads(journal.read_text(encoding="utf-8")),**recovery)
        summary=restored.summary(*identity,second["checkpoint"],**analyst)
        return dict(first=first["status"],second=second["status"],
                    events=second["checkpoint"][0],state=summary["state"],
                    evidence_bound=bool(summary["baseline_evidence_digest"]),synthetic=True)
