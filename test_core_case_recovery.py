import copy
import json
import os
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date,timedelta
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory
from unittest.mock import patch

from quality_lab.core_alert_demo import example
from quality_lab.core_alert_review import review_escalation
from quality_lab.core_case_demo import _time,followup_fixture
from quality_lab.core_case_store import CaseStore,empty_checkpoint
from quality_lab.core_case_recovery_demo import recovery_demo

D=date(2026,12,2)
AN=dict(tenant="demo",roles={"analyst"},actor="analyst")
REC=dict(tenant="demo",roles={"case_recovery"},actor="recovery")
OWN=dict(tenant="demo",roles={"case_owner"},actor="owner")
VER=dict(tenant="demo",roles={"case_verifier","analyst"},actor="verifier")


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"case.sqlite"
        self.key=token_bytes(32)
        self.store=CaseStore(self.path,self.key)
        self.l,self.r,self.scope=example(D)
        self.ident=(self.scope,"case-1","delivery_delay")
        self.base=self.store.apply(*self.ident,empty_checkpoint(),"open",self.l,self.r,D,now=_time(D,9),**AN)
        self.ticket=self.store.prepare(*self.ident,self.base,"acknowledge",now=_time(D,11),**AN)

    def recover(self,ticket=None,auth=REC,base=None,store=None):
        return (store or self.store).recover(*self.ident,base or self.base,ticket or self.ticket,**auth)

    def raw(self,query,params=()):
        with closing(sqlite3.connect(self.path)) as db,db:
            return db.execute(query,params).fetchall()

    def test_prepare_has_no_persisted_side_effect(self):
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(1,)])
        self.assertEqual(self.store.summary(*self.ident,self.base,**AN)["state"],"detected")

    def test_before_commit_recovery(self):
        result=self.recover()
        self.assertEqual(result["status"],"applied")
        self.assertEqual(self.store.summary(*self.ident,result["checkpoint"],**AN)["state"],"acknowledged")

    def test_after_commit_recovery_idempotent(self):
        a=self.recover()
        b=self.recover(store=CaseStore(self.path,self.key))
        self.assertEqual(b["status"],"already_committed")
        self.assertEqual(a["checkpoint"],b["checkpoint"])
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(2,)])

    def test_actual_process_exit_after_commit(self):
        # Persist independently retained intent before the child writes.
        journal=Path(self.tmp.name)/"pending.json"
        with journal.open("w",encoding="utf-8") as handle:
            json.dump(self.ticket,handle)
            handle.flush()
            os.fsync(handle.fileno())
        code="""import json,os,sys
from quality_lab.core_case_store import CaseStore
from quality_lab.service_quality import Scope
x=json.load(sys.stdin)
with open(x['journal']) as f: ticket=json.load(f)
CaseStore(x['path'],bytes.fromhex(x['key'])).recover(Scope('demo','delivery','support'),'case-1','delivery_delay',tuple(x['base']),ticket,tenant='demo',roles={'case_recovery'},actor='child')
os._exit(17)"""
        child=subprocess.run([sys.executable,"-c",code],input=json.dumps(dict(journal=str(journal),path=str(self.path),key=self.key.hex(),base=self.base)),capture_output=True,text=True,timeout=10)
        self.assertEqual(child.returncode,17,child.stderr)
        b=self.recover(ticket=json.loads(journal.read_text()),store=CaseStore(self.path,self.key))
        self.assertEqual(b["status"],"already_committed")
        self.assertEqual(self.raw("SELECT count(*) FROM case_events_v1"),[(2,)])

    def test_divergent_valid_event_rejected(self):
        self.store.apply(*self.ident,self.base,"acknowledge",now=_time(D,12),**AN)
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.recover()

    def test_two_prepared_intents_only_exact_one_accepted(self):
        other=self.store.prepare(*self.ident,self.base,"acknowledge",now=_time(D,12),**AN)
        self.recover()
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.recover(ticket=other)

    def test_tampered_ticket_body(self):
        forged=copy.deepcopy(self.ticket)
        forged["body"]["entry"]["event"]["actor"]="other"
        with self.assertRaisesRegex(ValueError,"recovery ticket"):
            self.recover(ticket=forged)

    def test_tampered_ticket_mac(self):
        forged=copy.deepcopy(self.ticket); forged["mac"]="0"*64
        with self.assertRaisesRegex(ValueError,"recovery ticket"):
            self.recover(ticket=forged)

    def test_wrong_case_ticket(self):
        with self.assertRaisesRegex(ValueError,"recovery ticket"):
            self.store.recover(self.scope,"different","delivery_delay",self.base,self.ticket,**REC)

    def test_wrong_taxonomy(self):
        with self.assertRaisesRegex(ValueError,"recovery ticket"):
            self.store.recover(*self.ident,self.base,self.ticket,**REC,categories={"delivery_delay","billing"})

    def test_wrong_role_or_tenant_before_db_read(self):
        with patch.object(CaseStore,"_read") as read:
            for auth in (AN,dict(REC,tenant="other")):
                with self.assertRaises(PermissionError):
                    self.recover(auth=auth)
            read.assert_not_called()

    def test_prepare_role_validation(self):
        with self.assertRaises(PermissionError):
            self.store.prepare(*self.ident,self.base,"acknowledge",now=_time(D,11),**REC)

    def test_prepare_invalid_transition(self):
        with self.assertRaisesRegex(ValueError,"transition"):
            self.store.prepare(*self.ident,self.base,"implement","ref",now=_time(D,11),**OWN)

    def test_retry_with_advanced_head_rejected(self):
        head=self.recover()["checkpoint"]
        with self.assertRaisesRegex(ValueError,"recovery ticket"):
            self.recover(base=head)

    def test_truncated_base_rejected(self):
        self.raw("DELETE FROM case_events_v1")
        with self.assertRaisesRegex(ValueError,"diverged"):
            self.recover()

    def test_corrupted_committed_event_rejected(self):
        self.recover()
        self.raw("UPDATE case_events_v1 SET entry=? WHERE seq=2",("{}",))
        with self.assertRaises(ValueError):
            self.recover()

    def test_demo(self):
        d=recovery_demo(D+timedelta(days=1))
        self.assertEqual((d["first"],d["second"],d["events"],d["state"]),("applied","already_committed",2,"acknowledged"))
        self.assertTrue(d["evidence_bound"])


class EvidenceDigestTests(unittest.TestCase):
    def setUp(self):
        self.l,self.r,self.scope=example(D)

    def review(self,l=None,r=None):
        return review_escalation(self.l if l is None else l,self.r if r is None else r,self.scope,D,D,
                                 tenant="demo",roles={"analyst"},categories={"delivery_delay"})

    def test_order_and_exact_duplicate_invariance(self):
        a=self.review()
        b=self.review(l=list(reversed(self.l)),r=list(reversed(self.r))+[dict(self.r[0])])
        self.assertEqual(a["evidence_digest"],b["evidence_digest"])
        self.assertEqual(b["exact_duplicates"],1)

    def test_same_counts_different_source_id_changes_digest(self):
        r=[dict(x) for x in self.r]; r[-1]["source_id"]="new-source"
        a,b=self.review(),self.review(r=r)
        self.assertEqual(a["category_results"],b["category_results"])
        self.assertNotEqual(a["evidence_digest"],b["evidence_digest"])

    def test_source_reference_changes_digest(self):
        l=list(self.l); l[-1]=replace(l[-1],transaction_ref="different-evidence")
        a,b=self.review(),self.review(l=l)
        self.assertEqual(a["category_results"],b["category_results"])
        self.assertNotEqual(a["evidence_digest"],b["evidence_digest"])

    def test_ignored_text_and_foreign_records_do_not_change_digest(self):
        r=[dict(x,text="different raw text") for x in self.r]
        r.append(dict(self.r[-1],tenant="other",source_id="foreign"))
        self.assertEqual(self.review()["evidence_digest"],self.review(r=r)["evidence_digest"])

    def test_blocked_has_no_digest(self):
        b=self.review(l=self.l[:-1])
        self.assertEqual(b["status"],"blocked")
        self.assertNotIn("evidence_digest",b)

    def test_persisted_baseline_and_followup_digests(self):
        with TemporaryDirectory() as tmp:
            store=CaseStore(Path(tmp)/"evidence.sqlite",token_bytes(32))
            ident=(self.scope,"case-1","delivery_delay")
            cp=store.apply(*ident,empty_checkpoint(),"open",self.l,self.r,D,now=_time(D,9),**AN)
            cp=store.apply(*ident,cp,"acknowledge",now=_time(D,11),**AN)
            cp=store.apply(*ident,cp,"assign","owner","action",now=_time(D,13),**AN)
            cp=store.apply(*ident,cp,"implement","implementation",now=_time(D+timedelta(days=1),13),**OWN)
            l,r,end=followup_fixture(D)
            cp=store.apply(*ident,cp,"measure",l,r,now=_time(end,9),**VER)
            s=store.summary(*ident,cp,**AN)
            measurement=review_escalation(l,r,self.scope,end,end,tenant="demo",roles={"analyst"},categories={"delivery_delay"})
            self.assertEqual(s["baseline_evidence_digest"],self.review()["evidence_digest"])
            self.assertEqual(s["cycles"][0]["evidence_digest"],measurement["evidence_digest"])
            self.assertNotEqual(s["baseline_evidence_digest"],s["cycles"][0]["evidence_digest"])
