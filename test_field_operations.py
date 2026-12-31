"""Regression tests against the actual Vercel entry point, independent of Supabase."""
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
import importlib.util
import json
from pathlib import Path
import os
import subprocess
import sys
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "vercel_preview"
sys.path.insert(0, str(WEB))
from api import index as portal
import field_ops as field
sys.path.pop(0)

# Exercise the existing invitation and account suite against the deployed WSGI
# as well as its original lab target. Do not modify the older test fixtures.
spec = importlib.util.spec_from_file_location("portal_contract", ROOT/"quality_lab/vercel_food_preview/test_portal.py")
contract = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"app": portal}):
    spec.loader.exec_module(contract)
VercelPortalTests = contract.PortalTests

ORG = {"id": str(uuid4()), "branches": [{"name":"One", "city":"Test"}], "activity":"cafe"}
TODAY = date(2026,12,30)
DAY = dict(day="2026-12-28",branch_no=1,topic="delay",orders=1000,affected=30)
DECISION = dict(problem=True,action="Check",responsible="Team",finding="Delay",
                event_at=None,completion=None,created_at="2026-12-28T18:00:00Z")


def row(day, count, **kw):
    d = f"2026-12-{day:02}"
    return {**DAY,"id":str(uuid4()),"day":d,"created_at":d+"T08:00:00Z",
            "affected":count,"review":None,**kw}


def call(path,method="GET",data=None,cookie=True,origin="https://pilot.invalid"):
    raw=json.dumps(data or {}).encode()
    env={"REQUEST_METHOD":method,"PATH_INFO":path,"HTTP_ORIGIN":origin,
         "HTTP_X_ESTIBAQ_REQUEST":"1","CONTENT_TYPE":"application/json",
         "HTTP_COOKIE":portal.COOKIE+"="+"a"*32 if cookie else "",
         "CONTENT_LENGTH":str(len(raw)),"wsgi.input":BytesIO(raw)}
    response=[]
    data=b"".join(portal.app(env,lambda s,h:response.append((s,dict(h)))))
    status,h=response[0]
    return int(status[:3]),json.loads(data) if path.startswith("/api/") else data,h


class FieldTests(TestCase):
    def test_preview_matches_reference_engine(self):
        self.assertEqual((WEB/"adaptive_rate_evidence.py").read_bytes(),
                         (ROOT/"quality_lab/adaptive_rate_evidence.py").read_bytes())

    def test_preview_gate(self):
        command=json.loads((WEB/"vercel.json").read_text())["ignoreCommand"]
        for env,branch,want in [("preview","feature/estibaq-fb-field-pilot",1),
                                ("preview","feature/estibaq-vercel-lab",1),
                                ("production","feature/estibaq-fb-field-pilot",0),
                                ("production","main",0),("preview","main",0)]:
            self.assertEqual(subprocess.run(["sh","-c",command],env={
                "VERCEL_ENV":env,"VERCEL_GIT_COMMIT_REF":branch}).returncode,want)

    def test_only_independent_database(self):
        with patch.dict(os.environ,{"ESTIBAQ_SUPABASE_PUBLISHABLE_KEY":"sb_publishable_"+"x"*18,
             "ESTIBAQ_APP_ORIGIN":"https://pilot.invalid","ESTIBAQ_SUPABASE_URL":"https://other.supabase.co"}):
            self.assertRaises(portal.Denied,portal.config)
            os.environ["ESTIBAQ_SUPABASE_URL"]="https://hxankhjjxjnmzknekyjm.supabase.co"
            self.assertEqual(portal.config()[2],"https://pilot.invalid")

    def test_files_and_anonymous(self):
        for path in ["/","/field.js"]:
            self.assertEqual(call(path)[0],200)
        self.assertEqual(call("/api/field/workspace",cookie=False)[0],401)
        with patch.object(portal,"config",return_value=("","","https://pilot.invalid")):
            self.assertEqual(call("/api/field/counts","POST",origin="https://other.invalid")[0],403)

    def test_review_metrics_no_unmeasured_savings(self):
        self.assertIsNone(field.metrics([])["lead"])
        reviewed=dict(DECISION,event_at="2026-12-28T08:30:00Z")
        rows=field.analyzed([row(27,1),row(28,30,review=reviewed),
            row(29,30,review=DECISION),row(30,80,review=dict(DECISION,problem=False))])
        summary=field.metrics(rows)
        self.assertEqual([summary[k] for k in ("confirmed","false","missed","precision","recall","lead")],
                         [1,1,1,50,50,30])
        self.assertIsNone(summary["minutes"])
        self.assertIsNone(summary["sar"])

    def test_after_review(self):
        for before,count,difference in [(30,6,-18),(32,20,8)]:
            rows=[row(27,3),row(28,before,review=DECISION),row(29,count,orders=500)]
            out=field.analyzed(rows)[1]
            self.assertTrue(out["alert"])
            self.assertEqual(out["impact"],dict(day="2026-12-29",rate=count*2,delta=difference))

    def test_riyadh_midnight_and_implementation(self):
        done=dict(created_at="2026-12-28T21:00:00Z",note="ok",minutes_saved=0,saving_sar=10)
        rows=[row(27,1),row(28,25,review=dict(DECISION,completion=done)),row(29,2)]
        self.assertIsNone(field.analyzed(rows)[1]["impact"])
        self.assertEqual(field.metrics(field.analyzed(rows))["minutes"],0)
        rows.append(row(30,7))
        self.assertEqual(field.analyzed(rows)[1]["impact"]["delta"],-18)

    def test_no_gap_or_cross_branch_or_topic(self):
        for kw in [dict(branch_no=2),dict(topic="staff"),dict(day="2026-12-26")]:
            self.assertIsNone(field.analyzed([row(27,0,**kw) if "day" not in kw else row(26,0),row(28,40)])[1]["alert"])
        self.assertFalse(field.analyzed([row(27,0),row(28,0)])[1]["alert"])
        self.assertIsNone(field.analyzed([row(27,1),row(28,30,review=DECISION),row(29,3,branch_no=2)])[1]["impact"])

    def test_intake_validation(self):
        for edit in (dict(affected=True),dict(affected=1001),dict(orders=0),dict(topic="food"),
                     dict(branch_no=2),dict(day="2026-12-31"),dict(day="2026-02-30"),
                     dict(application_id=str(uuid4())),dict(created_at="fake")):
            self.assertRaises(ValueError,field.intake,dict(rows=[dict(DAY,**edit)],source="manual"),ORG,TODAY)
        for batch in [[],[DAY,DAY],[DAY]*101]:
            self.assertRaises(ValueError,field.intake,dict(source="csv",rows=batch),ORG,TODAY)

    def test_reject_invalid_reviews(self):
        d=dict(observation_id=str(uuid4()),problem=True,action="check",responsible="team",finding="fact",event_at=None)
        for edit in [dict(problem=1),dict(problem=False),dict(event_at="2030-01-01T00:00:00Z"),
                     dict(event_at="2026-12-28T10:00"),dict(action=" "),dict(created_at="bad")]:
            self.assertRaises(ValueError,field.decision,dict(d,**edit),dict(DAY,alert=True),datetime(2026,12,30,tzinfo=timezone.utc))
        self.assertRaises(ValueError,field.completion,dict(observation_id="x",note="x",minutes_saved=-1,saving_sar=None))

    def test_guards(self):
        with patch.object(portal,"identity",return_value=("token","user",True)):
            self.assertEqual(call("/api/field/workspace")[0],403)
        with patch.object(portal,"identity",return_value=("token","user",False)),patch.object(portal,"remote",return_value=[]) as remote:
            self.assertEqual(call("/api/field/workspace")[0],403)
            self.assertIn("status=eq.approved",remote.call_args.args[0])
            self.assertIn("owner_id=eq.user",remote.call_args.args[0])

    def test_pagination(self):
        records=[dict(row(27,2),day=(TODAY-timedelta(days=i)).isoformat()) for i in range(251)]
        def fetch(path,*args):
            if "applications" in path:return [ORG]
            params=parse_qs(urlsplit(path).query)
            self.assertEqual(params["application_id"],["eq."+ORG["id"]])
            offset=int(params["offset"][0])
            return records[offset:offset+250]
        result=field.handle("workspace","GET","u","token",None,fetch,portal.Denied)
        self.assertEqual(len(result[1]["rows"]),251)

    def test_actual_google_start_no_outgoing_requests(self):
        with patch.object(portal,"config",return_value=("https://hxankhjjxjnmzknekyjm.supabase.co","","https://pilot.invalid")):
            status,body,h=call("/api/google/start","POST")
            self.assertEqual(status,200)
            self.assertEqual(parse_qs(urlsplit(body["url"]).query)["redirect_to"],["https://pilot.invalid/"])
            self.assertIn("HttpOnly",h["Set-Cookie"])
            self.assertEqual(call("/api/google/finish","POST",{"code":"x"*26})[0],401)

    def test_stable_preview_origin_not_arbitrary_alias(self):
        alias="https://preview-pilot.vercel.app"
        env=dict(VERCEL_BRANCH_URL="preview-pilot.vercel.app",VERCEL_ENV="preview",
                 VERCEL_GIT_COMMIT_REF="feature/estibaq-fb-field-pilot")
        with patch.dict(os.environ,env),patch.object(portal,"config",return_value=("https://hxankhjjxjnmzknekyjm.supabase.co","","https://pilot.invalid")):
            status,body,_=call("/api/google/start","POST",origin=alias)
            self.assertEqual(status,200)
            self.assertEqual(parse_qs(urlsplit(body["url"]).query)["redirect_to"],[alias+"/"])
            self.assertEqual(call("/api/google/start","POST",origin="https://untrusted.vercel.app")[0],403)
            os.environ["VERCEL_ENV"]="production"
            self.assertEqual(call("/api/google/start","POST",origin=alias)[0],403)

    def test_no_account_changes_from_operational_routes(self):
        calls=[]
        def remote(path,token=None,method="GET",data=None):
            calls.append((path,method,data))
            if "applications" in path:return [ORG]
            if "counts?" in path:return []
            if "counts" in path:return data
            raise AssertionError
        with patch.object(portal,"identity",return_value=("token","user",False)),patch.object(portal,"remote",remote),patch.object(portal,"config",return_value=("","","https://pilot.invalid")):
            self.assertEqual(call("/api/field/counts","POST",dict(source="manual",rows=[DAY]))[0],201)
            self.assertEqual(calls[-1][2][0]["application_id"], ORG["id"])
            for op in ["review","complete"]:
                self.assertEqual(call("/api/field/"+op,"POST",{"observation_id":str(uuid4())})[0],404)
            self.assertTrue(all(url.startswith("/rest/v1/estibaq_") for url,_,_ in calls))

    def test_branch_login_without_custom_preview_settings(self):
        env = {"VERCEL_ENV": "preview", "VERCEL_GIT_COMMIT_REF": portal.PILOT_BRANCH}
        origin = "https://" + portal.PILOT_HOST
        uid = str(uuid4())
        token = "x" * 40
        def auth(path, current=None, method="GET", data=None):
            if path == "/auth/v1/token?grant_type=password":
                self.assertEqual(method, "POST")
                return {"access_token": token}
            self.assertEqual(current, token)
            if path == "/auth/v1/user":
                return {"id": uid, "email_confirmed_at": "verified"}
            if path.startswith("/rest/v1/estibaq_portal_admins?"):
                self.assertIn("user_id=eq." + uid, path)
                return [{"user_id": uid}]
            self.fail("unrelated request")
        with patch.dict(os.environ, env, clear=True), patch.object(portal, "remote", auth):
            base, public, callback = portal.config()
            self.assertEqual(base, "https://hxankhjjxjnmzknekyjm.supabase.co")
            self.assertTrue(public.startswith("sb_publishable_"))
            self.assertEqual(callback, origin)
            status, _, headers = call("/api/login", "POST", {"email":"test@example.invalid",
                "password":"synthetic-password"}, cookie=False, origin=origin)
            self.assertEqual(status, 200)
            self.assertIn("HttpOnly", headers["Set-Cookie"])
            cookie = headers["Set-Cookie"].split(";", 1)[0]
            status, user, _ = portal.api({"PATH_INFO":"/api/me","REQUEST_METHOD":"GET","HTTP_COOKIE":cookie})
            self.assertEqual((status, user["role"]), (200, "platform_owner"))
            self.assertEqual(call("/api/login", "POST", {}, origin="https://other.invalid")[0], 403)

    def test_preview_metadata_cannot_enable_other_deployments(self):
        for meta in (
            {"VERCEL_ENV":"preview", "VERCEL_GIT_COMMIT_REF":"main", "VERCEL_BRANCH_URL":portal.PILOT_HOST},
            {"VERCEL_ENV":"production", "VERCEL_GIT_COMMIT_REF":portal.PILOT_BRANCH},
            {"VERCEL_ENV":"preview", "VERCEL_BRANCH_URL":"other.vercel.app"},
            {"VERCEL_ENV":"preview", "VERCEL_GIT_COMMIT_REF":"feature/estibaq-vercel-lab"},
            {"HTTP_HOST":portal.PILOT_HOST,"HTTP_ORIGIN":"https://"+portal.PILOT_HOST},
        ):
            with self.subTest(deploy=meta), patch.dict(os.environ, meta, clear=True):
                with self.assertRaises(portal.Denied) as err:
                    portal.config()
                self.assertEqual(err.exception.status, 503)

    def test_preview_never_inherits_different_database_or_origin(self):
        env = {"VERCEL_ENV":"preview", "VERCEL_BRANCH_URL":portal.PILOT_HOST,
               "ESTIBAQ_SUPABASE_URL":"https://different.supabase.co",
               "ESTIBAQ_SUPABASE_PUBLISHABLE_KEY":"invalid",
               "ESTIBAQ_APP_ORIGIN":"https://another.invalid"}
        with patch.dict(os.environ,env,clear=True):
            base, key, origin = portal.config()
            self.assertEqual(base,portal.PILOT_BASE)
            self.assertTrue(key.startswith("sb_publishable_"))
            self.assertEqual(origin,"https://"+portal.PILOT_HOST)
            self.assertEqual(call("/api/google/start","POST",{},origin=env["ESTIBAQ_APP_ORIGIN"])[0],403)
            status, data, _ = call("/api/google/start","POST",{},origin=origin)
            self.assertEqual(status,200)
            self.assertEqual(parse_qs(urlsplit(data["url"]).query)["redirect_to"],[origin+"/"])
