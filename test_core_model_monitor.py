"""Synthetic declared cohort checks, not an independent human benchmark."""
import json
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from quality_lab.core_model_monitor import Window, monitor, reference_fingerprint, train_monitored
from quality_lab.core_model_registry import Registry
from quality_lab.service_quality import Scope

SCOPE=Scope("monitor-demo","delivery","support")
MODEL="fixture-v1"
DIGEST="a"*64
NOW=datetime(2026,12,23,12,tzinfo=timezone.utc)
ROLES={"analyst","model_reviewer"}
START=date(2026,12,9)


def window(start,prefix,mode="stable",n=20,scope=SCOPE):
    rows=[]
    for label in ("negative","neutral","positive"):
        for i in range(n):
            pred=label
            if label=="negative" and mode=="degraded" and i<10:
                pred="positive" if i<5 else None
            if mode=="abstain":
                pred=None
            stamp=datetime.combine(start,datetime.min.time(),timezone.utc)
            rows.append(dict(scope=scope,tenant=scope.tenant,is_test=True,split="monitor_only",
                             id=f"{prefix}-{label}-{i}",group_id=f"group-{prefix}-{label}-{i}",
                             text=f"مثال مختبري {prefix} {label} {i}",provenance="fabricated fixture",
                             reviewed=True,rights_confirmed=True,reviewer_id="fixture-reviewer",
                             sentiment=label,prediction=pred,model_version=MODEL,model_digest=DIGEST,
                             observed_at=stamp.isoformat(),reviewed_at=(stamp+timedelta(hours=1)).isoformat()))
    return Window(scope,start,start+timedelta(days=7),MODEL,DIGEST,tuple(rows))


def mutate(w,index,**kwargs):
    rows=list(w.rows)
    rows[index]=dict(rows[index],**kwargs)
    return replace(w,rows=tuple(rows))


def partition(prefix,split):
    pairs=(("خدمه ممتازه","positive"),("خدمه سيئه","negative"),("متى الطلب","neutral")) if split=="training_only" else (
        ("ممتاز جدا","positive"),("سيئه جدا","negative"),("متى التوصيل","neutral"))
    return [dict(scope=SCOPE,tenant=SCOPE.tenant,is_test=True,split=split,
                 id=f"{prefix}-{i}",group_id=f"group-{prefix}-{i}",text=t,sentiment=l,
                 provenance="fabricated fixture",reviewed=True,rights_confirmed=True,
                 reviewer_id="fixture-reviewer") for i,(t,l) in enumerate(pairs)]


class MonitorTests(TestCase):
    def setUp(self):
        self.a=window(START,"reference")
        self.b=window(START+timedelta(days=7),"current")
        self.pin=reference_fingerprint(self.a,tenant=SCOPE.tenant,roles=ROLES,now=NOW)
        self.train=partition("train","training_only")
        self.holdout=partition("holdout","independent_holdout")

    def run_monitor(self,a=None,b=None,**options):
        params=dict(tenant=SCOPE.tenant,roles=ROLES,now=NOW,active_version=MODEL,
                    active_digest=DIGEST,pinned_reference=self.pin)
        params.update(options)
        return monitor(a or self.a,b or self.b,**params)

    def run_train(self,root,**options):
        params=dict(tenant=SCOPE.tenant,roles=ROLES,now=NOW,active_digest=DIGEST,
                    reference=self.a,current=self.b,pinned_reference=self.pin)
        params.update(options)
        return train_monitored(root,Registry(MODEL),"candidate",
                               self.train,self.holdout,lambda texts:["neutral"]*len(texts),**params)

    def test_stable_no_automatic_training_or_activation(self):
        r=self.run_monitor()
        self.assertEqual(r["status"],"no_threshold_breach")
        self.assertEqual((r["reference"]["macro_f1"],r["current"]["macro_f1"]),(1,1))
        self.assertTrue(r["training_gate_open"])
        self.assertFalse(r["auto_train"])
        self.assertFalse(r["auto_activate"])
        self.assertFalse(r["human_review_established"])
        self.assertFalse(r["representativeness_established"])

    def test_degraded_recall_counts_abstentions(self):
        b=window(self.b.start,"degraded","degraded")
        r=self.run_monitor(b=b)
        self.assertEqual(r["status"],"review_required")
        self.assertFalse(r["training_gate_open"])
        self.assertEqual(r["current"]["negative_recall"],.5)
        self.assertAlmostEqual(r["current"]["macro_f1"],(2/3+1+8/9)/3)
        self.assertEqual(r["current"]["prediction_counts"]["abstain"],5)
        self.assertIn("macro_f1_drop",r["flags"])
        self.assertIn("negative_recall_drop",r["flags"])
        print("MONITOR_DEGRADED",json.dumps(dict(reference=r["reference"],current=r["current"],
            flags=r["flags"],status=r["status"]),sort_keys=True))

    def test_all_abstained_detected(self):
        r=self.run_monitor(b=window(self.b.start,"abstained","abstain"))
        self.assertEqual(r["current"]["macro_f1"],0)
        self.assertEqual(r["current"]["negative_recall"],0)
        self.assertEqual(r["prediction_tvd"],1)
        self.assertIn("prediction_distribution_shift",r["flags"])
        self.assertIn("prediction_coverage_drop",r["flags"])

    def test_stable_but_poor_cohorts_fail_absolute_floor(self):
        a=window(self.a.start,"poor-reference","abstain")
        b=window(self.b.start,"poor-current","abstain")
        pin=reference_fingerprint(a,tenant=SCOPE.tenant,roles=ROLES,now=NOW)
        r=self.run_monitor(a=a,b=b,pinned_reference=pin)
        self.assertEqual(r["macro_f1_drop"],0)
        self.assertEqual(r["negative_recall_drop"],0)
        self.assertEqual(r["status"],"review_required")
        self.assertIn("macro_f1_below_lab_floor",r["flags"])
        self.assertIn("negative_recall_below_lab_floor",r["flags"])
        self.assertIn("prediction_coverage_below_lab_floor",r["flags"])

    def test_unreviewed_observation_retained_and_metrics_blocked(self):
        b=mutate(self.b,0,reviewed=False,sentiment=None,reviewer_id=None,reviewed_at=None)
        r=self.run_monitor(b=b)
        self.assertEqual(r["current"]["n"],60)
        self.assertEqual(r["current"]["reviewed"],59)
        self.assertIsNone(r["current"]["macro_f1"])
        self.assertEqual(r["status"],"insufficient_evidence")
        self.assertFalse(r["training_gate_open"])
        with self.assertRaises(ValueError):
            self.run_monitor(b=mutate(self.b,0,reviewed=False))

    def test_small_class_floor(self):
        r=self.run_monitor(b=window(self.b.start,"small",n=19))
        self.assertEqual(r["status"],"insufficient_evidence")
        self.assertIsNone(r["current"]["negative_recall"])

    def test_scope_and_identity(self):
        for scope in (replace(SCOPE,tenant="foreign"),replace(SCOPE,service="other"),
                      replace(SCOPE,channel="x")):
            with self.assertRaises(PermissionError):
                self.run_monitor(b=window(self.b.start,"foreign",scope=scope))
        with self.assertRaises(PermissionError):
            self.run_monitor(roles={"viewer"})
        with self.assertRaises(ValueError):
            self.run_monitor(b=mutate(self.b,0,tenant="foreign"))
        with self.assertRaises(ValueError):
            self.run_monitor(b=mutate(self.b,0,is_test=False))

    def test_reference_pin_tamper_and_order_independence(self):
        with self.assertRaises(ValueError):
            self.run_monitor(a=mutate(self.a,0,prediction="positive"))
        self.assertEqual(self.run_monitor(a=replace(self.a,rows=tuple(reversed(self.a.rows))))["status"],
                         "no_threshold_breach")

    def test_model_and_time_binding(self):
        for options in ({"active_digest":"b"*64},{"active_version":"other"},
                        {"now":NOW.replace(tzinfo=None)},{"pinned_reference":"b"*64}):
            with self.assertRaises(ValueError):
                self.run_monitor(**options)
        with self.assertRaises(ValueError):
            self.run_monitor(b=window(self.b.start+timedelta(days=1),"later"))
        with self.assertRaises(ValueError):
            self.run_monitor(b=mutate(self.b,0,reviewed_at=(NOW+timedelta(days=1)).isoformat()))
        with self.assertRaises(ValueError):
            self.run_monitor(b=mutate(self.b,0,observed_at=NOW.isoformat()))

    def test_leakage_and_duplicates_within_and_between_windows(self):
        for field in ("id","group_id","text"):
            with self.subTest(field=field),self.assertRaises(ValueError):
                self.run_monitor(b=mutate(self.b,1,**{field:self.b.rows[0][field]}))
            with self.subTest(field=field),self.assertRaises(ValueError):
                self.run_monitor(b=mutate(self.b,1,**{field:self.a.rows[0][field]}))

    def test_invalid_prediction_or_rights_rejected(self):
        for changes in ({"prediction":"wrong"},{"rights_confirmed":False},{"split":"training_only"},
                        {"model_digest":"b"*64},{"reviewer_id":""}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                self.run_monitor(b=mutate(self.b,0,**changes))

    def test_no_raw_text_or_reviewer_id_in_diagnostics(self):
        rendered=json.dumps(self.run_monitor(),ensure_ascii=False)
        for value in (self.a.rows[0]["text"],self.a.rows[0]["id"],"fixture-reviewer",SCOPE.tenant):
            self.assertNotIn(value,rendered)

    @patch("quality_lab.core_model_monitor.train_reviewed")
    def test_guard_decline_blocks_training_before_job(self,job):
        b=window(self.b.start,"degraded","degraded")
        with TemporaryDirectory() as root:
            with self.assertRaisesRegex(ValueError,"review_required"):
                self.run_train(root,current=b)
            self.assertFalse(list(Path(root).iterdir()))
        job.assert_not_called()

    @patch("quality_lab.core_model_monitor.train_reviewed")
    def test_monitor_overlap_cannot_train_or_evaluate(self,job):
        for partition in (self.train,self.holdout):
            original=dict(partition[0])
            for field in ("id","group_id","text"):
                partition[0]=dict(original,**{field:self.a.rows[0][field]})
                with self.assertRaisesRegex(ValueError,"monitor observation"):
                    self.run_train(None)
            partition[0]=original
        job.assert_not_called()

    @patch("quality_lab.core_model_monitor.train_reviewed")
    def test_guard_requires_reviewer_and_exact_scoped_partitions(self,job):
        with self.assertRaises(PermissionError):
            self.run_train(None,roles={"analyst"})
        self.train[0]=dict(self.train[0],scope=replace(SCOPE,service="other"))
        with self.assertRaises(ValueError):
            self.run_train(None)
        job.assert_not_called()

    @patch("quality_lab.core_model_monitor.train_reviewed")
    def test_guard_snapshot_blocks_iterator_mutation(self,job):
        old=self.a.rows[0]["text"]
        def records():
            self.a.rows[0]["text"]="mutated after monitoring"
            yield dict(self.train[0],text=old)
        with self.assertRaisesRegex(ValueError,"monitor observation"):
            train_monitored(None,Registry(MODEL),"candidate",records(),self.holdout,None,
                tenant=SCOPE.tenant,roles=ROLES,now=NOW,active_digest=DIGEST,
                reference=self.a,current=self.b,pinned_reference=self.pin)
        job.assert_not_called()

    def test_guard_actual_training_stays_pending(self):
        with TemporaryDirectory() as root:
            result=self.run_train(root)
            self.assertEqual(result["registry"].active,MODEL)
            self.assertEqual(result["monitor_status"],"no_threshold_breach")
            self.assertFalse(result["auto_activate"])
            self.assertTrue((Path(root)/"candidate"/"manifest.json").is_file())
            print("MONITOR_GUARDED_JOB",json.dumps(dict(status=result["registry"].status,
                active_unchanged=result["registry"].active==MODEL,monitor_status=result["monitor_status"])))
