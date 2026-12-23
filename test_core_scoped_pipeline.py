from contextlib import closing
from dataclasses import replace
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
from secrets import token_bytes
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from time import perf_counter

from quality_lab.core_alert_review import MAX_ROWS
from quality_lab.core_knowledge import Document
from quality_lab.core_membership import Membership
from quality_lab.core_pipeline import run
from quality_lab.core_scoped_feed import SCHEMA, SQLiteScopedFeed
from quality_lab.core_scoped_pipeline import ScopedBatch, ScopedDocument, ScopeGrant, scoped_run
from quality_lab.core_coverage_ledger import DailyEvidence
from quality_lab.service_quality import Scope, Snapshot, WEIGHTS

NOW=datetime(2026,12,23,12,tzinfo=timezone.utc)
OWN=Scope("pilot-demo-own","delivery","support")
FOREIGN=Scope("pilot-demo-other","delivery","support")
SIBLING=Scope(OWN.tenant,"returns","support")
CHANNEL=Scope(OWN.tenant,"delivery","portal")
PRINCIPAL="synthetic-scope-analyst"
ROLE=frozenset({"analyst"})


def complaints(scope=OWN):
    return tuple(dict(scope=scope,tenant=scope.tenant,is_test=True,kind="complaint",
                 source_type=scope.channel,source_id=f"shared-{i}",
                 text="ماني راضي طلبي ما وصل",sentiment="neutral",category="claimed",
                 author_token=f"same-token-{i}",published_at=NOW.isoformat()) for i in range(5))


def insert_rows(db,scope,rows,synthetic=1):
    db.executemany("INSERT INTO complaint VALUES (?,?,?,?,?)",
                  [(scope.tenant,scope.service,scope.channel,synthetic,
                    json.dumps({k:v for k,v in r.items() if k!="scope"},ensure_ascii=False))
                   for r in rows])


def insert_doc(db,scope,source,text,*,analyst=1,viewer=0,reviewer=0,synthetic=1):
    db.execute("INSERT INTO knowledge VALUES (?,?,?,?,?,?,?,?,?)",
               (scope.tenant,scope.service,scope.channel,synthetic,source,text,analyst,viewer,reviewer))


def prepare(path):
    with closing(sqlite3.connect(path)) as db,db:
        db.executescript(SCHEMA)
        rows=complaints()
        insert_rows(db,OWN,rows+(rows[0],))
        insert_doc(db,OWN,"shared-doc","سياسة التوصيل")


def expand(path):
    with closing(sqlite3.connect(path)) as db,db:
        # Individually valid and invalid excluded rows; total exceeds global
        # legacy MAX_ROWS. Unselected malformed JSON must never be decoded.
        for scope in (FOREIGN,SIBLING,CHANNEL):
            insert_rows(db,scope,complaints(scope))
            insert_doc(db,scope,"shared-doc","سياسة التوصيل foreign-marker")
        db.executemany("INSERT INTO complaint VALUES (?,?,?,?,?)",
                       [(FOREIGN.tenant,FOREIGN.service,FOREIGN.channel,1,"NOT JSON") for _ in range(MAX_ROWS+1)])
        db.execute("INSERT INTO complaint VALUES (?,?,?,?,?)",
                   (OWN.tenant,OWN.service,OWN.channel,0,"NOT JSON restored"))
        insert_doc(db,OWN,"restricted","سياسة التوصيل role-marker",analyst=0,reviewer=1)
        insert_doc(db,OWN,"non-test","سياسة التوصيل real-marker",synthetic=0)


def scoped_matrix(tenants=16):
    """Execute entire output and audit invariance for a fixed multi-scope corpus."""
    if type(tenants) is not int or not 2<=tenants<=16:
        raise ValueError("bounded fixture")
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/"matrix.sqlite"
        scopes=[Scope(f"pilot-demo-matrix-{i}","delivery","support") for i in range(tenants)]
        principals=[f"synthetic-matrix-{i}" for i in range(tenants)]
        memberships=tuple(Membership(p,s.tenant,ROLE,NOW+timedelta(days=1)) for p,s in zip(principals,scopes))
        grants=tuple(ScopeGrant(p,s,NOW-timedelta(days=1),NOW+timedelta(days=1)) for p,s in zip(principals,scopes))
        key=token_bytes(32)
        with closing(sqlite3.connect(path)) as db,db:
            db.executescript(SCHEMA)
            for i,scope in enumerate(scopes):
                rows=complaints(scope)
                rows=rows+(rows[0],)
                insert_rows(db,scope,rows)
                insert_doc(db,scope,"shared-doc",f"سياسة التوصيل marker-{i}")
        feed=SQLiteScopedFeed(path)
        worlds=[]
        encodings=[]
        elapsed=[]
        for world in range(2):
            if world:
                with closing(sqlite3.connect(path)) as db,db:
                    for scope in scopes:
                        sibling=replace(scope,service="ungranted")
                        insert_rows(db,sibling,complaints(sibling))
                        insert_doc(db,sibling,"shared-doc","hidden sibling")
                        insert_doc(db,scope,"hidden","hidden restricted",analyst=0,reviewer=1)
                    db.executemany("INSERT INTO complaint VALUES (?,?,?,?,?)",
                        [("pilot-demo-unrelated","delivery","support",1,"not JSON") for _ in range(MAX_ROWS+1)])
            start=perf_counter()
            items=[]
            traces=[]
            for i,(p,scope) in enumerate(zip(principals,scopes)):
                for mode in ("structured","text"):
                    for hybrid in (False,True):
                        audit=[]
                        def encode(texts):
                            if tuple(texts)!=("التوصيل",f"سياسة التوصيل marker-{i}"):
                                raise RuntimeError("unscoped encoder input")
                            traces.append(tuple(texts))
                            return [(1.,0.)]*len(texts)
                        result=scoped_run(p,scope,NOW,memberships=memberships,grants=grants,
                            read_scoped=feed,audit_sink=audit.append,audit_key=key,query="التوصيل",
                            mode=mode,encoder=encode if hybrid else None)
                        if (result["risk"]["accepted"]!=5 or result["intake"]["duplicates"]!=1
                                or result["knowledge"][0]["evidence"]!=f"سياسة التوصيل marker-{i}"):
                            raise RuntimeError("incorrect scope result")
                        items.append((result,audit))
            elapsed.append(round((perf_counter()-start)*1000,3))
            worlds.append(items)
            encodings.append(traces)
        if worlds[0]!=worlds[1] or encodings[0]!=encodings[1]:
            raise RuntimeError("result or audit changed after unrelated input")
        return dict(synthetic=True,tenants=tenants,executed_requests=tenants*8,
                    matching_full_response_pairs=tenants*4,matching_audit_pairs=tenants*4,
                    matching_encoder_call_pairs=tenants*2,unrelated_rows_added=MAX_ROWS+1+tenants*5,
                    unrelated_documents_added=tenants*2,unexpected_differences=0,
                    wall_ms_by_world=elapsed,mock_encoder=True,production_isolation_established=False)


class ScopedTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db=Path(self.temp.name)/"feed.sqlite"
        prepare(self.db)
        self.feed=SQLiteScopedFeed(self.db)
        self.members=(Membership(PRINCIPAL,OWN.tenant,ROLE,NOW+timedelta(days=1)),)
        self.grants=(ScopeGrant(PRINCIPAL,OWN,NOW-timedelta(days=1),NOW+timedelta(days=1)),)
        self.audit=[]
        self.key=token_bytes(32)
        self.enc=[]
        self.reads=[]

    def encoder(self,texts):
        self.enc.append(tuple(texts))
        return [(1.,0.) for text in texts]

    def provider(self,scope,roles):
        self.reads.append((scope,roles))
        return self.feed(scope,roles)

    def execute(self,scope=OWN,principal=PRINCIPAL,**kwargs):
        params=dict(memberships=self.members,grants=self.grants,read_scoped=self.provider,
                    audit_sink=self.audit.append,audit_key=self.key,query="التوصيل")
        params.update(kwargs)
        return scoped_run(principal,scope,NOW,**params)

    def test_multi_scope_invariance_matrix(self):
        result=scoped_matrix(3)
        self.assertEqual((result["matching_full_response_pairs"],result["matching_encoder_call_pairs"]),(12,6))

    def test_granted_sibling_result_is_distinct(self):
        with closing(sqlite3.connect(self.db)) as db,db:
            insert_rows(db,SIBLING,complaints(SIBLING)[:3])
            insert_doc(db,SIBLING,"shared-doc","سياسة التوصيل sibling")
        result=self.execute(SIBLING,grants=self.grants+(replace(self.grants[0],scope=SIBLING),))
        self.assertEqual(result["risk"]["accepted"],3)
        self.assertEqual(result["knowledge"][0]["evidence"],"سياسة التوصيل sibling")
        self.assertEqual(self.execute()["risk"]["accepted"],5)

    def test_legacy_exclusion_count_leak_reproduced(self):
        own=complaints()
        a=run(own,(),OWN.tenant,ROLE,NOW)
        b=run(own+complaints(FOREIGN),(),OWN.tenant,ROLE,NOW)
        self.assertEqual(a["intake"]["excluded"],0)
        self.assertEqual(b["intake"]["excluded"],5)
        self.assertEqual(a["nlp"],b["nlp"])

    def test_full_result_invariance_for_both_modes_and_retrieval(self):
        combos=[(mode,encoder) for mode in ("structured","text") for encoder in (None,self.encoder)]
        before=[self.execute(mode=m,encoder=e,compare_dialect=True) for m,e in combos]
        audited_before=list(self.audit)
        encoded_before=list(self.enc)
        self.audit.clear()
        self.enc.clear()
        expand(self.db)
        after=[self.execute(mode=m,encoder=e,compare_dialect=True) for m,e in combos]
        self.assertEqual(before,after)
        self.assertEqual(self.audit,audited_before)
        self.assertEqual(self.enc,encoded_before)
        self.assertEqual(self.enc,[("التوصيل","سياسة التوصيل")]*2)
        for result in after:
            self.assertEqual(result["intake"],dict(conflicts=[],duplicates=1))
            self.assertNotIn("excluded",result["risk"])
            self.assertEqual(result["risk"]["accepted"],5)
            self.assertEqual(result["risk"]["patterns"],[])
            self.assertEqual([hit["source"] for hit in result["knowledge"]],["shared-doc"])
        self.assertEqual(after[2]["text_risk_review"]["daily"]["text_candidates"],5)
        self.assertEqual(after[2]["text_risk_review"]["daily"]["review_candidates"][0]["distinct_author_tokens"],5)

    def test_same_tenant_sibling_scope_without_grant(self):
        for scope in (FOREIGN,SIBLING,CHANNEL):
            with self.assertRaises(PermissionError):
                self.execute(scope)
        self.assertEqual(self.reads,[])
        self.assertEqual([a["outcome"] for a in self.audit],["attempt","denied"]*3)

    def test_expired_revoked_ambiguous_grants_and_members(self):
        g=self.grants[0]
        for grants in ((replace(g,expires_at=NOW),),(replace(g,revoked=True),),(g,g),()):
            with self.assertRaises(PermissionError):
                self.execute(grants=grants)
        for members in ((replace(self.members[0],revoked=True),),
                        (replace(self.members[0],roles=frozenset({"viewer"})),),
                        (self.members[0],self.members[0])):
            with self.assertRaises(PermissionError):
                self.execute(memberships=members)
        self.assertEqual(self.reads,[])

    def test_provider_wrong_scope_rejected_before_model(self):
        correct=self.feed(OWN,ROLE)
        for scope in (FOREIGN,SIBLING,CHANNEL):
            for batch in (replace(correct,scope=scope),
                          replace(correct,rows=correct.rows+complaints(scope)),
                          replace(correct,documents=correct.documents+(ScopedDocument(scope,
                                  Document(scope.tenant,"out","secret",ROLE)),))):
                with self.assertRaisesRegex(RuntimeError,"^scoped pipeline unavailable$"):
                    self.execute(read_scoped=lambda s,r:batch,encoder=self.encoder)
        self.assertEqual(self.enc,[])

    def test_restricted_and_non_test_provider_objects_rejected(self):
        correct=self.feed(OWN,ROLE)
        for doc in (Document(OWN.tenant,"x","secret",frozenset({"model_reviewer"})),
                    Document(OWN.tenant,"x","secret",ROLE,False),
                    Document(FOREIGN.tenant,"x","secret",ROLE)):
            batch=replace(correct,documents=correct.documents+(ScopedDocument(OWN,doc),))
            with self.assertRaises(RuntimeError):
                self.execute(read_scoped=lambda s,r:batch,encoder=self.encoder)
        for row in (dict(correct.rows[0],is_test=False),dict(correct.rows[0],source_type="portal"),
                    dict(correct.rows[0],unapproved_payload="secret")):
            with self.assertRaises(RuntimeError):
                self.execute(read_scoped=lambda s,r:replace(correct,rows=(row,)),encoder=self.encoder)
        self.assertEqual(self.enc,[])

    def test_snapshot_and_weekly_ledger_scope(self):
        batch=self.feed(OWN,ROLE)
        good=Snapshot(OWN,NOW.date()-timedelta(days=7),NOW.date(),
                      {k:(75,100) for k in WEIGHTS},True)
        r=self.execute(read_scoped=lambda s,t:replace(batch,snapshot=good))
        self.assertEqual(r["quality"]["score"],75)
        for scope in (FOREIGN,SIBLING,CHANNEL):
            with self.assertRaises(RuntimeError):
                self.execute(read_scoped=lambda s,t:replace(batch,snapshot=replace(good,scope=scope)),
                             encoder=self.encoder)
            day=DailyEvidence(scope,NOW.date()-timedelta(days=1),"complete","ref",())
            with self.assertRaises(RuntimeError):
                self.execute(read_scoped=lambda s,t:replace(batch,ledger=(day,)),
                             mode="text",weekly_end=NOW.date(),encoder=self.encoder)
        self.assertEqual(self.enc,[])

    def test_authorized_weekly_reconciliation_unchanged(self):
        from quality_lab.core_alert_demo import example
        ledger,rows,_=example(NOW.date())
        batch=ScopedBatch(OWN,
            tuple(dict(r,scope=OWN,tenant=OWN.tenant,text="طلبي ما وصل",sentiment="positive") for r in rows),
            (),ledger=tuple(replace(r,scope=OWN) for r in ledger))
        result=self.execute(mode="text",weekly_end=NOW.date(),read_scoped=lambda s,r:batch)
        weekly=result["text_risk_review"]["weekly"]
        self.assertEqual(weekly["daily_reconciliation"],"passed")
        self.assertEqual(weekly["review_candidates"],["delivery_delay"])
        self.assertFalse(weekly["auto_alert"])

    def test_same_scope_oversize_is_blocked(self):
        with closing(sqlite3.connect(self.db)) as db,db:
            db.executemany("INSERT INTO complaint VALUES (?,?,?,?,?)",
                           [(OWN.tenant,OWN.service,OWN.channel,1,"{}") for _ in range(MAX_ROWS+1)])
        with self.assertRaisesRegex(RuntimeError,"^scoped pipeline unavailable$"):
            self.execute(encoder=self.encoder)
        self.assertEqual(self.enc,[])

    def test_malformed_selected_payload_fails_closed(self):
        with closing(sqlite3.connect(self.db)) as db,db:
            db.execute("INSERT INTO complaint VALUES (?,?,?,?,?)",
                       (OWN.tenant,OWN.service,OWN.channel,1,"private-invalid-payload"))
        with self.assertRaisesRegex(RuntimeError,"^scoped pipeline unavailable$"):
            self.execute(encoder=self.encoder)
        self.assertEqual(self.enc,[])
        self.assertNotIn("private-invalid-payload",json.dumps(self.audit))

    def test_audit_failure_before_read_and_at_delivery(self):
        def bad(event):
            if event["outcome"]=="authorized":
                raise OSError("audit failed")
        with self.assertRaises(OSError):
            self.execute(audit_sink=bad)
        self.assertEqual(self.reads,[])
        def failed_delivery(event):
            if event["outcome"]=="completed":
                raise OSError("audit failed")
        with self.assertRaises(OSError):
            self.execute(audit_sink=failed_delivery)
        self.assertEqual(len(self.reads),1)

    def test_scope_token_separates_same_tenant_and_is_pseudonymous(self):
        self.execute()
        self.assertEqual(len({a["scope_token"] for a in self.audit}),1)
        own_token=self.audit[0]["scope_token"]
        with self.assertRaises(PermissionError):
            self.execute(SIBLING)
        self.assertNotEqual(own_token,self.audit[-1]["scope_token"])
        self.assertNotIn(PRINCIPAL,json.dumps(self.audit))
        self.assertNotIn(OWN.tenant,json.dumps(self.audit))
        self.assertNotIn("التوصيل",json.dumps(self.audit,ensure_ascii=False))

    def test_sql_binding_does_not_expand_query(self):
        injection=Scope(OWN.tenant,"delivery' OR 1=1 --",OWN.channel)
        g=replace(self.grants[0],scope=injection)
        result=self.execute(injection,grants=(g,),encoder=self.encoder)
        self.assertEqual(result["risk"]["accepted"],0)
        self.assertEqual(result["knowledge"],[])
        self.assertEqual(self.enc,[])

    def test_conflict_retained_and_text_path_blocks(self):
        batch=self.feed(OWN,ROLE)
        row=dict(batch.rows[0],text="نص مختلف")
        result=self.execute(mode="text",read_scoped=lambda s,r:replace(batch,rows=batch.rows+(row,)))
        self.assertEqual(result["intake"]["conflicts"],[("support","shared-0")])
        self.assertEqual(result["risk"]["accepted"],4)
        self.assertEqual(result["text_risk_review"]["blocked_reason"],"conflicting_source_ids")


if __name__=="__main__":
    unittest.main()
