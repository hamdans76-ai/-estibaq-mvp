"""Cross-module release rehearsal; fabricated data only, never live approval."""
import hashlib
import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory
import unittest

from quality_lab.core_access_audit import audited_run
from quality_lab.core_coverage_ledger import summarize
from quality_lab.core_knowledge import Document
from quality_lab.core_learning_job import run_job
from quality_lab.core_membership import Membership
from quality_lab.core_model_registry import Registry, approve
from quality_lab.core_pilot_access import PilotEntry, PilotGrant, PilotBatch, plan_binding
from quality_lab.core_pilot_demo import fixture
from quality_lab.core_pilot_restore import backup_store, restore_backup
from quality_lab.core_pilot_store import PilotConfig, PilotStore, empty_checkpoint


def learning_rows(prefix, pairs):
    # Metadata exercises validation only. No human review is represented.
    return [dict(id=f"{prefix}-{i}", group_id=f"{prefix}-{i}", text=text,
                 sentiment=label, provenance="fabricated integration fixture",
                 reviewer_id="synthetic-placeholder", reviewed=True,
                 rights_confirmed=True)
            for i, (text, label) in enumerate(pairs)]


class ReleaseIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.plan, self.coverage, self.survey, self.end = fixture("retail")
        self.tenant = self.plan.scope.tenant
        self.now = datetime.combine(self.end, datetime.min.time(), timezone.utc)
        self.principal = "synthetic-release"
        self.audit_key = token_bytes(32)
        self.audit = []
        self.roles = {"analyst"}
        self.ledger = summarize(self.coverage, self.plan.scope,
                                self.end-timedelta(days=28), self.end, self.end,
                                tenant=self.tenant, roles=self.roles)
        # Risk consumes structured upstream sentiment/category, not NLP output.
        # The distinct complaint stream is not the aggregate ledger's denominator.
        self.rows = [dict(tenant=self.tenant, is_test=True, source_type="support",
                          source_id=f"row-{i}", text="ماني راضي عن التوصيل",
                          sentiment="negative", category="التوصيل",
                          author_token=f"author-{i}", published_at=self.now.isoformat())
                     for i in range(5)]
        conflict = dict(self.rows[0], source_id="contested", author_token="contested")
        self.rows.extend([dict(self.rows[0]), conflict,
                          dict(conflict, text="تضارب في النص"),
                          dict(self.rows[0], tenant="foreign", source_id="foreign"),
                          dict(self.rows[0], is_test=False, source_id="unverified")])
        self.docs = [Document(self.tenant, "allowed", "سياسة التوصيل", frozenset({"analyst"})),
                     Document("foreign", "foreign", "التوصيل سري", frozenset({"analyst"})),
                     Document(self.tenant, "restricted", "التوصيل خاص", frozenset({"admin"})),
                     Document(self.tenant, "nonfixture", "التوصيل غير تجريبي", frozenset({"analyst"}), False)]

    def membership(self, principal, tenant):
        return self.roles if (principal, tenant) == (self.principal, self.tenant) else set()

    def pipeline(self, principal=None, **options):
        options.setdefault("snapshot", self.ledger["snapshot"])
        return audited_run(principal or self.principal, self.tenant, self.membership,
                           self.rows, self.docs, self.now, audit_sink=self.audit.append,
                           audit_key=self.audit_key, query="التوصيل", **options)

    def test_six_modules_same_scope(self):
        result = self.pipeline()
        self.assertEqual(result["intake"], dict(conflicts=[("support", "contested")],
                                              duplicates=1, excluded=2))
        self.assertEqual(len(result["nlp"]), 5)
        self.assertTrue(all(r["sentiment"] == "negative" for r in result["nlp"]))
        self.assertEqual(len(result["complaint_review"]), 5)
        self.assertEqual([r["source"] for r in result["knowledge"]], ["allowed"])
        self.assertEqual(result["risk"]["accepted"], 5)
        self.assertEqual(result["risk"]["patterns"], [("التوصيل", 5, "orange")])
        self.assertEqual(result["risk"]["historical"], [])
        self.assertEqual(result["quality"], self.ledger["quality"])
        self.assertEqual(len(result["agents"]), 1)
        self.assertEqual(result["agents"][0]["status"], "pending_human_review")
        self.assertEqual(result["learning"], "awaiting_reviewed_holdout")
        self.assertEqual(self.audit[-1]["outcome"], "completed")

    def test_hybrid_filtered_before_encoder(self):
        # Deterministic stand-in tests the boundary, not BGE-M3 quality.
        calls = []
        def encoder(texts):
            calls.append(tuple(texts))
            return [(1.0, 0.0)] * len(texts)
        result = self.pipeline(encoder=encoder)
        self.assertEqual(calls, [("التوصيل", "سياسة التوصيل")])
        self.assertEqual(result["knowledge_mode"], "hybrid_experimental")
        self.assertEqual([r["source"] for r in result["knowledge"]], ["allowed"])

    def test_access_denied_before_retrieval(self):
        calls = []
        with self.assertRaises(PermissionError):
            self.pipeline("unknown", encoder=lambda *args: calls.append(args))
        self.roles = {"viewer"}
        with self.assertRaises(PermissionError):
            self.pipeline(encoder=lambda *args: calls.append(args))
        self.roles = set()
        with self.assertRaises(PermissionError):
            self.pipeline(encoder=lambda *args: calls.append(args))
        self.assertEqual(calls, [])
        self.assertEqual([event["outcome"] for event in self.audit], ["denied"]*3)
        serialized = json.dumps(self.audit, ensure_ascii=False)
        for identifier in (self.principal, self.tenant, "unknown", "ماني راضي"):
            self.assertNotIn(identifier, serialized)

    def test_foreign_coverage_rejected(self):
        foreign, coverage, _, end = fixture("government")
        ledger = summarize(coverage, foreign.scope, end-timedelta(days=28), end, end,
                           tenant=foreign.scope.tenant, roles={"analyst"})
        with self.assertRaises(PermissionError):
            self.pipeline(snapshot=ledger["snapshot"])
        self.assertEqual(self.audit[-1]["outcome"], "denied")

    def test_pipeline_pilot_restore_and_revocation(self):
        result = self.pipeline()
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            key = token_bytes(32)
            source = PilotStore(root/"source.sqlite", key, "demo-release")
            entry = PilotEntry("demo-release", 1, self.plan)
            membership = Membership(self.principal, self.tenant, frozenset(self.roles),
                                    self.now+timedelta(hours=1))
            grant = PilotGrant(self.principal, entry.pilot_id, plan_binding(entry),
                               self.now-timedelta(hours=1), self.now+timedelta(hours=1))
            config = PilotConfig((membership,), (entry,), (grant,))
            head = source.configure(empty_checkpoint(), config, roles={"pilot_admin"})
            reads = []
            def provider(selected):
                self.assertEqual(selected, entry)
                reads.append(selected.pilot_id)
                return PilotBatch(tuple(self.coverage), tuple(self.survey))
            first = source.run(head, self.principal, entry.pilot_id, self.now,
                               read_aggregates=provider)
            self.assertEqual(first.outcome, "completed")
            self.assertEqual(result["quality"], first.result["after"]["quality"])
            self.assertFalse(first.result["approved"])
            self.assertFalse(first.result["causality_established"])
            backup = backup_store(source, first.checkpoint, root/"backup")
            recovered = restore_backup(source, first.checkpoint, root/"backup",
                                       backup.manifest_sha256, root/"recovered.sqlite")
            self.assertEqual(recovered.checkpoint, first.checkpoint)
            clone = PilotStore(root/"recovered.sqlite", key, "demo-release")
            second = clone.run(recovered.checkpoint, self.principal, entry.pilot_id,
                               self.now, read_aggregates=provider)
            self.assertEqual(second.outcome, "completed")
            self.assertEqual(second.result, first.result)
            head = clone.configure(second.checkpoint, replace(
                config, grants=(replace(grant, revoked=True),)), roles={"pilot_admin"})
            blocked = clone.run(head, self.principal, entry.pilot_id, self.now,
                                read_aggregates=provider)
            self.assertEqual(blocked.outcome, "denied")
            self.assertIsNone(blocked.result)
            self.assertEqual(reads, [entry.pilot_id]*2)
            self.assertTrue(source.verify(first.checkpoint))
            self.assertTrue(clone.verify(blocked.checkpoint))
            print("RELEASE_FIXTURE_PILOT", json.dumps(dict(
                pipeline_score=result["quality"]["score"],
                before_score=first.result["before"]["quality"]["score"],
                after_score=first.result["after"]["quality"]["score"],
                journal_events=first.checkpoint[0], restored_events=recovered.checkpoint[0],
                provider_reads=len(reads)), sort_keys=True))

    def test_learning_archive_no_auto_activation(self):
        pipeline = self.pipeline()
        train = learning_rows("t", [("خدمة ممتازة", "positive"),
                                     ("خدمة سيئة", "negative"),
                                     ("متى الطلب", "neutral")])
        holdout = learning_rows("h", [("ممتاز جدا", "positive"),
                                       ("سيئة جدا", "negative"),
                                       ("متى التوصيل", "neutral")])
        with TemporaryDirectory() as tmp:
            base = Registry("active-fixture")
            result = run_job(tmp, base, "candidate-fixture", train, holdout,
                             lambda texts: ["neutral"]*len(texts))
            registry, manifest = result["registry"], result["manifest"]
            candidate_dir = Path(tmp)/"candidate-fixture"
            self.assertEqual(base.active, registry.active)
            self.assertEqual(pipeline["learning"], "awaiting_reviewed_holdout")
            self.assertNotIn(registry.status, {"approved_lab", "idle"})
            self.assertEqual(manifest["sha256"],
                             hashlib.sha256((candidate_dir/"model.joblib").read_bytes()).hexdigest())
            self.assertEqual(json.loads((candidate_dir/"manifest.json").read_text()), manifest)
            with self.assertRaises(PermissionError):
                approve(registry, "candidate-fixture", self.principal, {"analyst"})
            self.assertEqual(registry.active, "active-fixture")
            print("RELEASE_FIXTURE_LEARNING", json.dumps(dict(
                train_rows=len(train), holdout_rows=len(holdout),
                status=registry.status, baseline=manifest["baseline"],
                candidate=manifest["candidate"], active_unchanged=True), sort_keys=True))
            # Inject leaked group/exact text and verify no candidate archive.
            invalid = [dict(holdout[0], group_id=train[0]["group_id"]), *holdout[1:]]
            with self.assertRaises(ValueError):
                run_job(tmp, base, "leaked", train, invalid, lambda texts: ["neutral"]*len(texts))
            self.assertFalse((Path(tmp)/"leaked").exists())
            invalid = [dict(holdout[0], reviewed=False), *holdout[1:]]
            with self.assertRaises(ValueError):
                run_job(tmp, base, "unreviewed", train, invalid, lambda texts: ["neutral"]*len(texts))
            self.assertFalse((Path(tmp)/"unreviewed").exists())


if __name__ == "__main__":
    unittest.main()
