import unittest
from dataclasses import replace
from quality_lab.core_incident_review import IncidentEvidence, review_incidents
from quality_lab.core_incident_diagnostic import diagnostic

class IncidentReviewTests(unittest.TestCase):
    def row(self, i, text="الطلب متأخر", **extra):
        return dict(tenant="a",is_test=True,source_type="support",source_id=str(i),text=text,**extra)
    def ev(self, key, token="event-1", namespace="trusted"):
        return IncidentEvidence("a",*key,namespace,token,True,True)
    def encoder(self,texts):
        return [[1,0] for _ in texts]
    def test_similar_text_and_same_author_do_not_prove_incident(self):
        rows=[self.row(1,author_token="same",incident_token="spoof"),
              self.row(2,author_token="same",incident_token="spoof")]
        r=review_incidents(rows,"a",{"analyst"},encoder=self.encoder)
        self.assertEqual(len(r["issue_links"]),1)
        self.assertEqual(r["incident_links"],[])
        self.assertEqual(r["incident_pair_counts"]["unresolved"],1)
        self.assertFalse(r["auto_merge"])
    def test_same_verified_reference_across_sources_distinct_issues(self):
        rows=[self.row(1),dict(self.row(2,"خصم المبلغ مرتين"),source_type="social")]
        r=review_incidents(rows,"a",{"analyst"},evidence_lookup=lambda tenant,key:self.ev(key))
        self.assertEqual(r["incident_pair_counts"]["same_incident_review"],1)
        self.assertEqual(r["incident_links"][0]["issue_relation"],"different_hint")
        self.assertNotIn("event-1",str(r))
        self.assertEqual(r["accepted"],2)
    def test_same_issue_distinct_events(self):
        rows=[self.row(1),self.row(2)]
        r=review_incidents(rows,"a",{"analyst"},encoder=self.encoder,
                           evidence_lookup=lambda tenant,key:self.ev(key,token=key[1]))
        self.assertEqual(r["issue_links"][0]["incident_relation"],"distinct_incident_reference")
        self.assertEqual(r["incident_links"],[])
    def test_namespaces_and_unverified_unresolved(self):
        rows=[self.row(1),self.row(2)]
        for resolver in (lambda t,k:self.ev(k,namespace=k[1]),
                         lambda t,k:replace(self.ev(k),verified=False)):
            with self.subTest(resolver=resolver):
                r=review_incidents(rows,"a",{"analyst"},evidence_lookup=resolver)
                self.assertEqual(r["incident_pair_counts"]["unresolved"],1)
    def test_scope_and_conflicts_before_callbacks(self):
        rows=[self.row(1),self.row(2),dict(self.row(3),tenant="b",text="FOREIGN"),
              dict(self.row(4),is_test=False,text="LIVE"),self.row(5,"CONFLICT1"),self.row(5,"CONFLICT2")]
        seen=[]
        def lookup(t,k):
            seen.append(k)
            return None
        def encode(texts):
            self.assertEqual(texts,["الطلب متأخر"])
            return [[1,0]]
        r=review_incidents(rows,"a",{"analyst"},encoder=encode,evidence_lookup=lookup)
        self.assertEqual(seen,[("support","1"),("support","2")])
        self.assertEqual((r["excluded"],r["conflicts"],r["accepted"]),(2,1,2))
    def test_denial_before_consumption(self):
        def rows():
            self.fail("unauthorized rows consumed")
            yield {}
        with self.assertRaises(PermissionError):
            review_incidents(rows(),"a",{"viewer"},encoder=self.encoder)
    def test_bad_reference_fails_before_encoding(self):
        rows=[self.row(1),self.row(2)]
        for bad in (lambda key:replace(self.ev(key),tenant="b"),
                    lambda key:replace(self.ev(key),source_id="other")):
            with self.assertRaises(PermissionError):
                review_incidents(rows,"a",{"analyst"},encoder=lambda _:self.fail("encoded"),
                                 evidence_lookup=lambda t,k:bad(k))
        with self.assertRaises(ValueError):
            review_incidents(rows,"a",{"analyst"},encoder=lambda _:self.fail("encoded"),
                             evidence_lookup=lambda t,k:replace(self.ev(k),synthetic=False))
    def test_no_eligible_pairs_no_encode(self):
        r=review_incidents([self.row(1),self.row(2,"عبارة غامضة")],"a",{"analyst"},
                           encoder=lambda _:self.fail("encoded"))
        self.assertEqual(r["semantic_status"],"no_eligible_pairs")
    def test_invalid_vectors(self):
        with self.assertRaises(ValueError):
            review_incidents([self.row(1),self.row(2,"ما وصل الطلب")],"a",{"analyst"},
                             encoder=lambda _: [[float("nan"),0],[1,0]])
    def test_limits_before_embedding(self):
        with self.assertRaises(ValueError):
            review_incidents((self.row(i) for i in range(101)),"a",{"analyst"},
                             encoder=lambda _: self.fail("encoded"))
        with self.assertRaises(ValueError):
            review_incidents((self.row(1) for _ in range(1001)),"a",{"analyst"},
                             encoder=lambda _: self.fail("encoded"))
    def test_diagnostic_and_preservation(self):
        r=diagnostic(self.encoder)
        self.assertEqual(r["accepted"],11)
        self.assertEqual(len(r["incident_links"]),4)
        self.assertGreater(len(r["issue_links"]),0)
