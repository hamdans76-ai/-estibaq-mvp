import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import date,timedelta
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory
from threading import Barrier

from quality_lab.core_alert_demo import example
from quality_lab.core_alert_review import review_escalation
from quality_lab.core_case_demo import _time,followup_fixture
from quality_lab.core_case_store import empty_checkpoint
from quality_lab.core_linked_case_store import LinkedCaseStore
from quality_lab.core_linked_case_demo import run_linked_demo

D=date(2026,12,2)
REG=dict(tenant="demo",roles={"source_registrar"},actor="registrar")
ORI=dict(tenant="demo",roles={"source_verifier"},actor="origin")
SUB=dict(tenant="demo",roles={"evidence_submitter"},actor="submitter")
REV=dict(tenant="demo",roles={"evidence_reviewer"},actor="reviewer")
AN=dict(tenant="demo",roles={"analyst"},actor="analyst")
OWN=dict(tenant="demo",roles={"case_owner"},actor="owner")
VER=dict(tenant="demo",roles={"analyst","case_verifier"},actor="verifier")
CLOSE=dict(tenant="demo",roles={"analyst","case_reviewer"},actor="closer")


class LinkedCaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"linked.sqlite"
        self.keys=(token_bytes(32),token_bytes(32))
        self.store=LinkedCaseStore(self.path,*self.keys)
        self.l,self.r,self.scope=example(D)
        self.regid="registry"
        self.h=empty_checkpoint()
        self.cp=empty_checkpoint()
        self.ident=(self.scope,"case-1","delivery_delay")
        self.digest=self.review_digest(self.l,self.r,D)
        self.attest("source-1","evidence-1",self.digest,_time(D,8))

    def raw(self,sql,args=()):
        with closing(sqlite3.connect(self.path)) as db,db:
            return db.execute(sql,args).fetchall()

    def review_digest(self,l,r,end):
        return review_escalation(l,r,self.scope,end,end,tenant="demo",roles={"analyst"},categories={"delivery_delay"})["evidence_digest"]

    def source(self,operation,*args,now,auth,**opts):
        self.h=self.store.sources.apply(self.scope,self.regid,self.h,operation,*args,now=now,**auth,**opts)

    def attest(self,source,evidence,digest,now):
        self.source("register",source,"internal_record","identity-"+source,now=now,auth=REG)
        self.source("attest",source,"origin-"+source,now=now,auth=ORI)
        self.source("submit",source,evidence,"weekly_manifest",digest,now=now,auth=SUB)
        self.source("review",evidence,digest,"corroborated","review-"+evidence,now=now,auth=REV)

    def open(self,receipt="evidence-1"):
        self.cp=self.store.apply_linked(*self.ident,self.cp,self.regid,self.h,"open",self.l,self.r,D,
                                        evidence_id=receipt,now=_time(D,9),**AN)

    def implement(self):
        self.open()
        self.cp=self.store.cases.apply(*self.ident,self.cp,"acknowledge",now=_time(D,11),**AN)
        self.cp=self.store.cases.apply(*self.ident,self.cp,"assign","owner","action",now=_time(D,13),**AN)
        self.cp=self.store.cases.apply(*self.ident,self.cp,"implement","implementation",now=_time(D+timedelta(days=1),13),**OWN)

    def measure(self):
        self.implement()
        l,r,end=followup_fixture(D)
        self.attest("source-2","evidence-2",self.review_digest(l,r,end),_time(end,8))
        self.cp=self.store.apply_linked(*self.ident,self.cp,self.regid,self.h,"measure",l,r,
                                        evidence_id="evidence-2",now=_time(end,9),**VER)
        self.end=end

    def summary(self):
        return self.store.cases.summary(*self.ident,self.cp,**AN)

    def impact(self):
        return self.store.impact(self.scope,self.regid,self.h,{"case-1":("delivery_delay",self.cp,None)},**AN)["cases"][0]

    def test_demo_selective_revocation(self):
        d=run_linked_demo(D+timedelta(days=1))
        self.assertEqual((d["before"],d["after"],d["inspected"]),(0,1,2))
        self.assertEqual(d["case_states"],["detected","detected"])

    def test_source_receipt_reopen(self):
        before=self.store.sources.receipt(self.scope,self.regid,self.h,"evidence-1",**AN)
        self.store=LinkedCaseStore(self.path,*self.keys)
        self.assertEqual(before,self.store.sources.receipt(self.scope,self.regid,self.h,"evidence-1",**AN))

    def test_source_stale_head(self):
        old=self.h
        self.source("revoke","source-1","reason",now=_time(D,10),auth=ORI)
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.store.sources.receipt(self.scope,self.regid,old,"evidence-1",**AN)
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.store.sources.apply(self.scope,self.regid,old,"revoke","source-1","reason",now=_time(D,10),**ORI)

    def test_source_tamper(self):
        raw=self.raw("SELECT entry FROM source_events_v1 WHERE seq=1")[0][0]
        e=json.loads(raw); e["event"]["identity_ref"]="changed"
        self.raw("UPDATE source_events_v1 SET entry=? WHERE seq=1",(json.dumps(e),))
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.store.sources.receipt(self.scope,self.regid,self.h,"evidence-1",**AN)

    def test_source_truncation(self):
        self.raw("DELETE FROM source_events_v1 WHERE seq=4")
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.store.sources.receipt(self.scope,self.regid,self.h,"evidence-1",**AN)

    def test_registry_scope_isolation(self):
        with self.assertRaises(PermissionError):
            self.store.sources.receipt(self.scope,self.regid,self.h,"evidence-1",**dict(AN,tenant="other"))
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.store.sources.receipt(replace(self.scope,service="other"),self.regid,self.h,"evidence-1",**AN)

    def test_invalid_operation_no_append(self):
        with self.assertRaisesRegex(ValueError,"unsupported"):
            self.source("receipt","evidence-1",now=_time(D,9),auth=AN)
        self.assertEqual(self.raw("SELECT count(*) FROM source_events_v1"),[(4,)])

    def test_open_links_exact_digest(self):
        self.open()
        self.assertEqual(self.summary()["state"],"detected")
        self.assertEqual(self.impact()["status"],"current")
        row=json.loads(self.raw("SELECT entry FROM case_events_v1")[0][0])["event"]
        self.assertEqual(row["provenance"]["evidence_id"],"evidence-1")
        self.assertEqual(row["provenance"]["registry_head"],list(self.h))

    def test_digest_mismatch_no_case(self):
        l=list(self.l); l[-1]=replace(l[-1],coverage_ref="other")
        with self.assertRaisesRegex(ValueError,"digest mismatch"):
            self.store.apply_linked(*self.ident,self.cp,self.regid,self.h,"open",l,self.r,D,
                                    evidence_id="evidence-1",now=_time(D,9),**AN)
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(0,)])

    def test_revoked_source_cannot_open(self):
        self.source("revoke","source-1","reason",now=_time(D,8),auth=ORI)
        with self.assertRaisesRegex(ValueError,"active corroborated"):
            self.open()

    def test_unreviewed_manifest_cannot_open(self):
        self.source("submit","source-1","unreviewed","weekly_manifest",self.digest,now=_time(D,8),auth=SUB)
        with self.assertRaisesRegex(ValueError,"active corroborated"):
            self.open("unreviewed")

    def test_revocation_after_open_requires_review_without_reopen(self):
        self.open()
        self.source("revoke","source-1","reason",now=_time(D,10),auth=ORI)
        result=self.impact()
        self.assertEqual((result["status"],result["issues"][0]["reason"],result["state"]),
                         ("requires_re_review","revoked_source","detected"))
        self.assertFalse(result["auto_reopened"])

    def test_withdrawal_only_impacts_exact_receipt(self):
        self.source("submit","source-1","other","weekly_manifest",self.digest,now=_time(D,8),auth=SUB)
        self.source("review","other",self.digest,"corroborated","other-review",now=_time(D,8),auth=REV)
        self.open()
        self.source("withdraw","other","reason",now=_time(D,10),auth=REV)
        self.assertEqual(self.impact()["status"],"current")
        self.source("withdraw","evidence-1","reason",now=_time(D,10),auth=REV)
        self.assertEqual(self.impact()["issues"][0]["reason"],"withdrawn_evidence")

    def test_linked_measure_and_close(self):
        self.measure()
        self.cp=self.store.apply_linked(*self.ident,self.cp,self.regid,self.h,"close","decision",now=_time(self.end,11),**CLOSE)
        self.assertEqual(self.summary()["state"],"reviewed_closed")
        self.assertEqual(self.impact()["linked_events"],2)
        self.assertEqual(self.impact()["status"],"current")

    def test_revoked_measurement_blocks_closure(self):
        self.measure()
        self.source("revoke","source-2","reason",now=_time(self.end,10),auth=ORI)
        with self.assertRaisesRegex(ValueError,"re-review"):
            self.store.apply_linked(*self.ident,self.cp,self.regid,self.h,"close","decision",now=_time(self.end,11),**CLOSE)
        self.assertEqual(self.summary()["state"],"measured")

    def test_revocation_after_closed_flags_but_preserves_state(self):
        self.measure()
        self.cp=self.store.apply_linked(*self.ident,self.cp,self.regid,self.h,"close","decision",now=_time(self.end,11),**CLOSE)
        self.source("revoke","source-1","reason",now=_time(self.end,12),auth=ORI)
        r=self.impact()
        self.assertEqual((r["state"],r["status"]),("reviewed_closed","requires_re_review"))
        self.assertFalse(r["auto_reopened"])

    def test_legacy_measure_and_prepare_are_blocked(self):
        self.implement()
        l,r,end=followup_fixture(D)
        for operation in (self.store.cases.apply,self.store.cases.prepare):
            with self.assertRaisesRegex(ValueError,"linked case"):
                operation(*self.ident,self.cp,"measure",l,r,now=_time(end,9),**VER)

    def test_legacy_close_and_prepare_are_blocked(self):
        self.measure()
        for operation in (self.store.cases.apply,self.store.cases.prepare):
            with self.assertRaisesRegex(ValueError,"linked case"):
                operation(*self.ident,self.cp,"close","decision",now=_time(self.end,11),**CLOSE)

    def test_no_measure_using_unlinked_case(self):
        self.cp=self.store.cases.apply(*self.ident,self.cp,"open",self.l,self.r,D,now=_time(D,9),**AN)
        with self.assertRaisesRegex(ValueError,"not opened with"):
            self.store.apply_linked(*self.ident,self.cp,self.regid,self.h,"measure",None,None,
                                    evidence_id="evidence-1",now=_time(D,10),**VER)

    def test_stale_source_head_blocks_case_open(self):
        old=self.h
        self.source("revoke","source-1","reason",now=_time(D,8),auth=ORI)
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.store.apply_linked(*self.ident,self.cp,self.regid,old,"open",self.l,self.r,D,
                                    evidence_id="evidence-1",now=_time(D,9),**AN)

    def test_missing_case_in_trusted_inventory_fails(self):
        self.open()
        self.raw("DELETE FROM case_events_v1")
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.impact()

    def test_impact_inventory_not_complete(self):
        r=self.store.impact(self.scope,self.regid,self.h,{},**AN)
        self.assertFalse(r["inventory_complete"])
        self.assertEqual(r["inspected"],0)

    def test_concurrent_open_and_revocation(self):
        barrier=Barrier(2)
        base=self.h
        def open_case():
            barrier.wait(timeout=5)
            try:
                return self.store.apply_linked(*self.ident,self.cp,self.regid,base,"open",self.l,self.r,D,
                                                evidence_id="evidence-1",now=_time(D,9),**AN)
            except ValueError:
                return None
        def revoke_source():
            barrier.wait(timeout=5)
            return self.store.sources.apply(self.scope,self.regid,base,"revoke","source-1","reason",now=_time(D,10),**ORI)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a=pool.submit(open_case); b=pool.submit(revoke_source)
            cp=a.result(timeout=10); self.h=b.result(timeout=10)
        if cp:
            self.cp=cp
            self.assertEqual(self.impact()["status"],"requires_re_review")
        else:
            self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(0,)])

    def test_future_registry_cannot_justify_backdated_case(self):
        self.source("submit","source-1","later","claim",self.digest,now=_time(D,10),auth=SUB)
        with self.assertRaisesRegex(ValueError,"predates"):
            self.open()
