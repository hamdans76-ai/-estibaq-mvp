import unittest
from datetime import datetime, timezone
from quality_lab.core_pipeline import run
from quality_lab.core_incident_review import IncidentEvidence

class IncidentPipelineTests(unittest.TestCase):
    def test_review_preserves_intake_and_risk(self):
        now=datetime(2026,12,22,7,tzinfo=timezone.utc)
        rows=[dict(tenant="a",is_test=True,source_type="support",source_id=str(i),
                   text="ما وصل الطلب",category="delivery",sentiment="negative",
                   author_token=str(i),published_at=now.isoformat()) for i in range(3)]
        rows.append(dict(rows[0]))
        baseline=run(rows,[],"a",{"analyst"},now)
        def lookup(tenant,key):
            return IncidentEvidence(tenant,*key,"trusted","same-event",True,True)
        candidate=run(rows,[],"a",{"analyst"},now,incident_review=True,
                      incident_evidence_lookup=lookup,encoder=lambda texts:[[1,0] for _ in texts])
        self.assertNotIn("incident_review",baseline)
        self.assertEqual(candidate["risk"],baseline["risk"])
        self.assertEqual(candidate["intake"],baseline["intake"])
        self.assertEqual(candidate["risk"]["accepted"],3)
        self.assertEqual(candidate["risk"]["patterns"],[("delivery",3,"yellow")])
        self.assertEqual(len(candidate["incident_review"]["incident_links"]),3)
        self.assertFalse(candidate["incident_review"]["auto_merge"])
    def test_explicit_opt_in_required(self):
        with self.assertRaises(ValueError):
            run([],[],"a",{"analyst"},datetime.now(timezone.utc),incident_evidence_lookup=lambda t,k:None)
