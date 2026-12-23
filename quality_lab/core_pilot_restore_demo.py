"""Measured restore/rollback drill using only temporary fabricated pilot data."""
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory

from quality_lab.core_membership import Membership
from quality_lab.core_pilot_access import PilotEntry,PilotGrant,PilotBatch,plan_binding
from quality_lab.core_pilot_demo import fixture
from quality_lab.core_pilot_store import PilotStore,PilotConfig,empty_checkpoint
from quality_lab.core_pilot_restore import (
    backup_store,restore_backup,rehearse_migration,verify_clone,SimulatedMigrationFailure,
)


def drill(request_count=1):
    if type(request_count) is not int or not 1<=request_count<=100:
        raise ValueError("bounded synthetic request count required")
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        key=token_bytes(32)
        store=PilotStore(root/"source.sqlite",key,"demo-restore")
        p,c,s,end=fixture("retail")
        now=datetime.combine(end,datetime.min.time(),timezone.utc)
        e=PilotEntry("demo-retail",1,p)
        m=Membership("synthetic-restore",p.scope.tenant,frozenset({"analyst"}),now+timedelta(days=1))
        g=PilotGrant(m.principal,e.pilot_id,plan_binding(e),now-timedelta(days=1),now+timedelta(days=1))
        config=PilotConfig((m,),(e,),(g,))
        head=store.configure(empty_checkpoint(),config,roles={"pilot_admin"})
        batch=PilotBatch(tuple(c),tuple(s))
        for _ in range(request_count):
            r=store.run(head,m.principal,e.pilot_id,now,read_aggregates=lambda _:batch)
            if r.outcome!="completed":
                raise RuntimeError("synthetic baseline failed")
            head=r.checkpoint
        b=backup_store(store,head,root/"backup")
        clone=root/"upgrade.sqlite"
        recovered=restore_backup(store,head,root/"backup",b.manifest_sha256,clone)
        try:
            rehearse_migration(store,head,clone,simulate_failure=True)
        except SimulatedMigrationFailure:
            failure_rolled_back=verify_clone(store,head,clone)
        else:
            raise RuntimeError("migration fault not exercised")
        upgrade_ms=rehearse_migration(store,head,clone)
        migration_verified=verify_clone(store,head,clone,migrated=True)
        rollback=restore_backup(store,head,root/"backup",b.manifest_sha256,root/"rollback.sqlite")
        if not verify_clone(store,head,root/"rollback.sqlite"):
            raise RuntimeError("rollback clone invalid")
        restored=PilotStore(root/"rollback.sqlite",key,"demo-restore")
        h=restored.configure(head,replace(config,grants=(replace(g,revoked=True),)),roles={"pilot_admin"})
        reads=[]
        denied=restored.run(h,m.principal,e.pilot_id,now,
                            read_aggregates=lambda _:reads.append(True))
        # Exercise forward-write compatibility on the separate migrated branch
        # after rollback validation. Its newer head is not replaceable with old backup.
        upgraded=PilotStore(clone,key,"demo-restore")
        migrated_run=upgraded.run(head,m.principal,e.pilot_id,now,read_aggregates=lambda _:batch)
        if migrated_run.outcome!="completed" or not verify_clone(store,migrated_run.checkpoint,clone,migrated=True):
            raise RuntimeError("migrated clone compatibility failed")
        return dict(synthetic=True,synthetic_requests=request_count,backup_ms=b.elapsed_ms,restore_ms=recovered.elapsed_ms,
                    migration_ms=upgrade_ms,rollback_restore_ms=rollback.elapsed_ms,
                    journal_events_before=head[0],journal_events_restored=rollback.checkpoint[0],
                    verified_event_loss=head[0]-rollback.checkpoint[0],database_bytes=b.database_bytes,
                    migration_failure_rolled_back=failure_rolled_back,migration_verified=migration_verified,
                    migrated_forward_read_verified=True,
                    revocation_denied_after_restore=denied.outcome=="denied" and not reads,
                    source_unchanged=store.verify(head),production_recovery_certified=False)


if __name__=="__main__":
    import argparse
    import json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests",type=int,default=1)
    args=parser.parse_args()
    print(json.dumps(drill(args.requests),sort_keys=True))
