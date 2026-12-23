import sqlite3
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch
from qeu_verified_alerts import evaluate
from qeu_monitoring import render

NOW = datetime(2026,12,23,12,tzinfo=timezone.utc)
DAYS = [(NOW.date()-timedelta(days=i)).isoformat() for i in range(30)]

def complaint(i, h=1, **changes):
    r = dict(id=i, brand_name="Qeu", is_test=False, source_type="x",
             external_post_id=f"synthetic-{i}", source_url=f"https://x.com/example/status/{i}",
             published_at=(NOW-timedelta(hours=h)).isoformat(),
             sanitized_text=f"تأخر الطلب التجريبي {i}", author_token=f"a{i}",
             category="delivery", sentiment="negative", root_cause="تأخر التوصيل",
             confidence=.8, urgency_score=9, evidence_status="claim")
    return dict(r, **changes)

def rows(n, **changes):
    return [complaint(i, **changes) for i in range(n)]

def alerts(rs, coverage=()):
    return evaluate(rs, now=NOW, covered_days=coverage)

class StrictAlertTests(unittest.TestCase):
    def test_thresholds(self):
        self.assertEqual(alerts(rows(2))["patterns"], [])
        self.assertEqual(alerts(rows(3))["patterns"], [("delivery","تاخر التوصيل",3,"yellow")])
        self.assertEqual(alerts(rows(5))["patterns"][0][2:], (5,"orange"))

    def test_test_never_counts(self):
        self.assertEqual(alerts(rows(6,is_test=True),DAYS)["patterns"], [])
        self.assertEqual(alerts(rows(6,is_test=True),DAYS)["historical"], [])
        self.assertEqual(alerts(rows(2)+[complaint(9,is_test=True)])["patterns"], [])

    def test_missing_or_wrong_type_flag(self):
        bad = rows(3)
        for r in bad: r.pop("is_test")
        for flag in (None, 0, "false", "true"):
            self.assertEqual(alerts(rows(3,is_test=flag))["patterns"], [])
        self.assertEqual(alerts(bad)["patterns"], [])

    def test_foreign_brand(self):
        self.assertEqual(alerts(rows(5,brand_name="other"))["patterns"], [])

    def test_official_and_unclassified(self):
        for source in ("ministry_commerce","sfda","recall","istidaa","other_public","unknown"):
            self.assertEqual(alerts(rows(5,source_type=source),DAYS)["patterns"], [])

    def test_allowlisted_customer_sources(self):
        for source,url in [
            ("tiktok","https://www.tiktok.com/@example/video/1"),
            ("google_play","https://play.google.com/store/apps/details?id=example"),
            ("app_store","https://apps.apple.com/sa/app/id123"),
            ("google_maps","https://www.google.com/maps/place/example"),
            ("youtube","https://youtu.be/example"),
            ("facebook","https://www.facebook.com/example"),
            ("instagram","https://www.instagram.com/p/example"),
            ("reddit","https://www.reddit.com/r/example/comments/id/"),
        ]:
            self.assertEqual(alerts(rows(3,source_type=source,source_url=url))["patterns"][0][2],3)

    def test_untrusted_url(self):
        for url in ("http://x.com/x", "https://x.com.evil.example/x",
                    "https://x.com@evil.example/x", "https://x.com:88/x", None, ""):
            self.assertEqual(alerts(rows(3,source_url=url))["patterns"], [])
        self.assertEqual(alerts(rows(3,source_type="google_maps",source_url="https://mail.google.com/"))["patterns"], [])

    def test_identity_missing(self):
        for key in ("external_post_id","author_token","sanitized_text","category","root_cause"):
            self.assertEqual(alerts(rows(3,**{key:" "}))["patterns"], [])
        self.assertEqual(alerts(rows(3,evidence_status="unknown"))["patterns"], [])

    def test_duplicate_and_conflicting_id(self):
        a = complaint(0)
        self.assertEqual(alerts([a]*8)["patterns"], [])
        self.assertEqual(alerts(rows(3)+[dict(a,sentiment="positive")])["patterns"], [])

    def test_author_duplicate(self):
        self.assertEqual(alerts(rows(5,author_token="same"))["patterns"], [])

    def test_cross_platform_identical_text(self):
        a = complaint(0)
        cross = complaint(9,source_type="tiktok",source_url="https://tiktok.com/@x/video/9",
                          sanitized_text=a["sanitized_text"])
        self.assertEqual(alerts([a,cross,complaint(1)])["patterns"], [])

    def test_transitive_text_and_author_dedup(self):
        a = complaint(0)
        b = complaint(1,author_token=a["author_token"])
        c = complaint(2,sanitized_text=b["sanitized_text"])
        self.assertEqual(alerts([a,b,c,complaint(3)])["patterns"], [])

    def test_same_category_different_causes(self):
        rs = [complaint(0,root_cause="عدم التسليم"),
              complaint(1,root_cause="تلف المنتج"),
              complaint(2,root_cause="تأخر التوصيل")]
        self.assertEqual(alerts(rs)["patterns"], [])

    def test_cause_normalization(self):
        rs = [complaint(0,root_cause="تأخّر التوصيل"),
              complaint(1,root_cause="تاخر  التوصيل"),
              complaint(2,root_cause="تـأخر التوصيل")]
        self.assertEqual(alerts(rs)["patterns"][0][2],3)

    def test_unknown_cause(self):
        self.assertEqual(alerts(rows(5,root_cause="غير معروف"))["patterns"], [])

    def test_window(self):
        self.assertEqual(alerts(rows(3,h=24))["patterns"][0][2],3)
        for h in (24.001,-1,30*24):
            self.assertEqual(alerts(rows(3,h=h))["patterns"], [])
        self.assertEqual(alerts(rows(3,published_at="2026-12-23T10:00:00"))["patterns"], [])

    def test_positive_and_neutral(self):
        for sentiment in ("positive","neutral","unknown"):
            self.assertEqual(alerts(rows(5,sentiment=sentiment))["patterns"], [])

    def test_historical_requires_coverage(self):
        rs = rows(5)+[complaint(i+10,h=25) for i in range(3)]
        for coverage in ([], DAYS[:-1]):
            self.assertEqual(alerts(rs,coverage)["historical"], [])
        self.assertEqual(alerts(rs,DAYS)["historical"][0][-1],"orange")

    def test_verified_red_needs_same_pattern_previous_window(self):
        rs = rows(5,evidence_status="verified")+[complaint(i+10,h=25) for i in range(3)]
        self.assertEqual(alerts(rs,DAYS)["historical"][0][-1],"red")
        rs = rows(5,evidence_status="verified")+[complaint(i+10,h=25,root_cause="تلف المنتج") for i in range(3)]
        self.assertEqual(alerts(rs,DAYS)["historical"][0][-1],"orange")

    def test_historical_requires_increase(self):
        rs = rows(5)
        for day in range(1,29):
            rs.extend(complaint(day*10+i,h=24*day+1) for i in range(5))
        self.assertEqual(alerts(rs,DAYS)["historical"], [])

    def test_database_duplicate_contract_in_memory(self):
        # Mirror the inspected PostgreSQL unique key, without touching production.
        with sqlite3.connect(":memory:") as db:
            db.execute("create table records (source_type text not null, external_post_id text not null, is_test boolean not null, unique(source_type,external_post_id,is_test))")
            sql = "insert into records values (?,?,?) on conflict(source_type,external_post_id,is_test) do nothing"
            db.executemany(sql,[("x","synthetic",False)]*5+[("x","synthetic",True)]*5)
            self.assertEqual(db.execute("select is_test,count(*) from records group by is_test order by is_test").fetchall(),[(0,1),(1,1)])

class RenderTests(unittest.TestCase):
    def run_view(self,rs,test):
        client,st=Mock(),Mock()
        st.checkbox.return_value=test
        query=client.table.return_value.select.return_value
        query.eq.return_value=query
        query.order.return_value=query
        query.range.return_value=query
        query.execute.return_value.data=rs
        with patch("qeu_verified_alerts.evaluate",wraps=lambda r, **kw: evaluate(r,now=NOW,**kw)) as ev:
            render(client,st,DAYS)
        return client,st,ev,query

    def test_test_view_zero_real_warnings(self):
        _,st,ev,query=self.run_view(rows(5,is_test=True),True)
        ev.assert_called_once_with([],covered_days=DAYS)
        st.metric.assert_any_call("السجلات المتاحة",5)
        st.metric.assert_any_call("أنماط الإنذار خلال 24 ساعة",0)
        st.metric.assert_any_call("الإنذارات التاريخية",0)
        query.eq.assert_any_call("is_test",True)
        st.dataframe.assert_called_once()

    def test_real_view(self):
        _,st,ev,query=self.run_view(rows(3),False)
        st.metric.assert_any_call("أنماط الإنذار خلال 24 ساعة",1)
        st.dataframe.assert_called_once()
        query.eq.assert_any_call("is_test",False)
        query.eq.assert_any_call("brand_name","Qeu")

    def test_mixed_backend_rows_fail_closed(self):
        _,st,ev,_=self.run_view(rows(3)+[complaint(9,is_test=True)],False)
        ev.assert_not_called()
        st.dataframe.assert_not_called()
        st.error.assert_called_once()

    def test_official_separate(self):
        _,st,_,_=self.run_view(rows(5,source_type="sfda"),False)
        st.metric.assert_any_call("البلاغات الرسمية (منفصلة)",5)
        st.metric.assert_any_call("أنماط الإنذار خلال 24 ساعة",0)

if __name__ == "__main__":
    unittest.main()
