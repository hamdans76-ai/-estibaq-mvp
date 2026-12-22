"""Real SQLite round trip with fabricated records; no credentials or DB retained."""
from datetime import timedelta
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory
from quality_lab.core_alert_demo import example
from quality_lab.core_case_demo import _time,followup_fixture,next_cycle_fixture
from quality_lab.core_case_store import CaseStore,empty_checkpoint


def run_persistence_demo(as_of):
    day=as_of-timedelta(days=20)
    ledger,rows,scope=example(day)
    analyst=dict(tenant="demo",roles={"analyst"},actor="demo-analyst")
    owner=dict(tenant="demo",roles={"case_owner"},actor="demo-owner")
    verifier=dict(tenant="demo",roles={"analyst","case_verifier"},actor="demo-verifier")
    reviewer=dict(tenant="demo",roles={"case_reviewer"},actor="demo-reviewer")
    key=token_bytes(32)
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/"synthetic.sqlite"
        store=CaseStore(path,key)
        identity=(scope,"persisted-demo","delivery_delay")
        head=store.apply(*identity,empty_checkpoint(),"open",ledger,rows,day,now=_time(day,9),**analyst)
        head=store.apply(*identity,head,"acknowledge",now=_time(day,11),**analyst)
        head=store.apply(*identity,head,"assign","demo-owner","action-1",now=_time(day,13),**analyst)
        head=store.apply(*identity,head,"implement","implementation-1",now=_time(day+timedelta(days=1),13),**owner)
        l,r,end=followup_fixture(day,kind="increase")
        head=store.apply(*identity,head,"measure",l,r,now=_time(end,9),**verifier)
        before=store.summary(*identity,head,**analyst)
        restored=CaseStore(path,key)
        after=restored.summary(*identity,head,**analyst)
        head=restored.apply(*identity,head,"reassign","demo-owner","action-2","revision-2",now=_time(end,11),**analyst)
        implemented=end+timedelta(days=1)
        head=restored.apply(*identity,head,"implement","implementation-2",now=_time(implemented,11),**owner)
        l,r,end=next_cycle_fixture(l,r,implemented)
        head=restored.apply(*identity,head,"measure",l,r,now=_time(end,9),**verifier)
        head=restored.apply(*identity,head,"close","decision-2",now=_time(end,11),**reviewer)
        final=CaseStore(path,key).summary(*identity,head,**analyst)
        return dict(restored=before==after,before=before["state"],after=after["state"],
                    final=final["state"],events=head[0],completed_cycles=final["completed_cycles"],
                    rate=final["followup_rate"],synthetic=True)
