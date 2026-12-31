"""Test the real Vercel build gate and WSGI endpoints without customer data."""
import json
import os
import subprocess
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from test_field_operations import WEB, call, portal

PRODUCTION = "https://pilot.example.org"
PREVIEW = "https://release-check.vercel.app"
REF = "release/estibaq-fb"
METADATA = {
    "VERCEL_PROJECT_PRODUCTION_URL": "pilot.example.org",
    "VERCEL_BRANCH_URL": "release-check.vercel.app",
    "VERCEL_GIT_COMMIT_REF": REF,
    "VERCEL_GIT_COMMIT_SHA": "1"*40,
    "ESTIBAQ_SUPABASE_URL": "https://other.supabase.co",
    "ESTIBAQ_APP_ORIGIN": "https://unrelated.invalid",
    "ESTIBAQ_SUPABASE_PUBLISHABLE_KEY": "not-for-this-project",
}


class FieldRelease(TestCase):
    def test_only_release_can_build_for_production(self):
        command = json.loads((WEB/"vercel.json").read_text())["ignoreCommand"]
        for target in ("preview", "production", "development", ""):
            for branch in (REF, REF+"-test", "main", portal.PILOT_BRANCH,
                           "feature/estibaq-vercel-lab", ""):
                allowed = ((target == "production" and branch == REF) or
                           (target == "preview" and branch in
                            (REF, portal.PILOT_BRANCH, "feature/estibaq-vercel-lab")))
                env = {"VERCEL_ENV": target, "VERCEL_GIT_COMMIT_REF": branch}
                result = subprocess.run(["sh", "-c", command], env=env)
                self.assertEqual(result.returncode, int(allowed), (target, branch))

    def test_release_origin_and_database_isolation(self):
        for target,origin in (("production",PRODUCTION),("preview",PREVIEW)):
            with patch.dict(os.environ,dict(METADATA,VERCEL_ENV=target),clear=True):
                base,public,site=portal.config()
                self.assertEqual(base,"https://hxankhjjxjnmzknekyjm.supabase.co")
                self.assertTrue(public.startswith("sb_publishable_"))
                self.assertEqual(site,origin)
                status,data,_=call("/api/google/start","POST",{},origin=origin)
                self.assertEqual(status,200)
                self.assertEqual(parse_qs(urlsplit(data["url"]).query)["redirect_to"],[origin+"/"])
                for wrong in {PRODUCTION,PREVIEW,"https://"+portal.PILOT_HOST,
                              "https://untrusted.invalid"}-{origin}:
                    self.assertEqual(call("/api/google/start","POST",{},origin=wrong)[0],403)
                with patch.object(portal,"remote",return_value={}) as send:
                    status,_,_=call("/api/recover","POST",{"email":"a@example.invalid"},origin=origin)
                    self.assertEqual(status,200)
                    self.assertEqual(parse_qs(urlsplit(send.call_args.args[0]).query)["redirect_to"],[origin])
                self.assertEqual(call("/api/field/workspace",cookie=False)[0],401)

    def test_fail_closed_on_wrong_branch_or_invalid_domain(self):
        for branch,host in [("main","valid.example"),(portal.PILOT_BRANCH,"valid.example"),
                            (REF,portal.PILOT_HOST),(REF,""),(REF,"localhost"),
                            (REF,"host.invalid/path"),(REF,"user@other.invalid"),
                            (REF,"https://wrong.invalid"),(REF,"wrong.invalid?query")]:
            env=dict(METADATA,VERCEL_ENV="production",VERCEL_GIT_COMMIT_REF=branch,
                     VERCEL_PROJECT_PRODUCTION_URL=host)
            with patch.dict(os.environ,env,clear=True):
                self.assertRaises(portal.Denied,portal.config)

    def test_public_version_check_discloses_no_credentials(self):
        for stage in ("production","preview"):
            with patch.dict(os.environ,dict(METADATA,VERCEL_ENV=stage),clear=True), \
                    patch.object(portal,"remote") as remote:
                s,data,h=call("/api/release",cookie=False)
                self.assertEqual((s,data),(200,{"channel":stage,"revision":"1"*40}))
                self.assertEqual(h["Cache-Control"],"no-store")
                remote.assert_not_called()
