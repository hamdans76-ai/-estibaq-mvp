"""Run with Python + Playwright and Chromium. Local WSGI, simulated Auth/REST only."""
import sys
from pathlib import Path
from datetime import datetime,timedelta
from threading import Thread
from uuid import uuid4
from wsgiref.simple_server import make_server, WSGIRequestHandler
from urllib.parse import urlsplit, parse_qs
from unittest.mock import patch
from playwright.sync_api import sync_playwright, expect

WEB = Path(__file__).resolve().parents[2] / "vercel_preview"
sys.path.insert(0, str(WEB))
from api import index as portal
import field_ops

TODAY = datetime.now(field_ops.TZ).date()
CLOCK = (TODAY-timedelta(days=2)).isoformat()+"T08:00:00+03:00"
USERS = {}
for i, name in enumerate(("مقهى الاختبار", "مطعم الاختبار")):
    USERS[str(uuid4())] = dict(
        uid=str(uuid4()), email=f"pilot{i}@example.invalid", rows=[],
        business=dict(id=str(uuid4()), business_name=name, city="الرياض", status="approved",
                      activity=("cafe","restaurant")[i], declared_count=1,
                      branches=[dict(name="الأول",city="الرياض")]))


def stub(path,token=None,method="GET",data=None):
    p = urlsplit(path)
    q = parse_qs(p.query)
    if p.path=="/auth/v1/token":
        return {"access_token":next(k for k,u in USERS.items() if u["email"]==data["email"])}
    user = USERS[token]
    if p.path=="/auth/v1/user":
        return dict(id=user["uid"],email=user["email"],email_confirmed_at=CLOCK)
    if p.path=="/auth/v1/logout":return None
    table=p.path.split("/")[-1]
    if table=="estibaq_portal_admins":return []
    if table=="estibaq_portal_slots":
        return [dict(claimed_by=user["uid"],email=user["email"])]
    if table=="estibaq_portal_applications":
        assert q["owner_id"]==["eq."+user["uid"]]
        return [user["business"]]
    rows=user["rows"]
    if table=="estibaq_field_counts":
        if method=="GET":
            assert q["application_id"]==["eq."+user["business"]["id"]]
            results=[r for r in rows if all(str(r[k])==q[k][0][3:] for k in ("day","id","topic","branch_no") if k in q)]
            return sorted(results,key=lambda r:r["day"],reverse=True)
        for item in data:
            assert item["application_id"]==user["business"]["id"]
            if any(all(item[k]==r[k] for k in ("branch_no","day","topic")) for r in rows):
                raise portal.Denied(409,"duplicate")
        rows.extend(dict(item,id=str(uuid4()),review=None,created_at=CLOCK) for item in data)
        return data
    if method=="POST":
        record=next(r for r in rows if r["id"]==data["observation_id"])
        if table=="estibaq_field_reviews":
            record["review"]=dict(data,created_at=CLOCK,completion=None)
        elif table=="estibaq_field_completions":
            record["review"]["completion"]=dict(data,created_at=CLOCK)
        else: raise AssertionError(table)
        return [data]
    raise AssertionError(table)


class Quiet(WSGIRequestHandler):
    def log_message(self,*args): pass


def journey(page,i):
    def button(label):
        return page.get_by_role("button",name=label,exact=True)
    def tab(label):
        button(label).click()
        expect(page.locator("#fieldModules h3")).to_have_text(label)
    def field(name):
        return page.locator('#fieldModules [name="'+name+'"]')
    count, baseline, difference = ((6,30,"-18"),(20,32,"+8"))[i]
    user=list(USERS.values())[i]
    def login():
        if not page.locator("#email").is_visible():page.locator("#login summary").click()
        page.locator("#email").fill(user["email"])
        page.locator("#password").fill("mock-password-local")
        button("دخول").click()
        expect(page.locator("#fieldModules h3")).to_have_text("مركز القيادة")
        expect(page.locator("#businessStatus")).to_contain_text(user["business"]["business_name"])
    login()
    root=page.locator("#fieldModules")
    expect(root).to_contain_text("ابدأ بإضافة")
    tab("مصادر الرصد")
    csv="day,branch_no,topic,orders,affected\n"
    for n,c in [(3,2),(2,baseline)]:csv+=f"{TODAY-timedelta(days=n)},1,delay,1000,{c}\n"
    file=dict(name="data.csv",mimeType="text/csv",buffer=csv.encode())
    field("upload").set_input_files(file)
    button("استيراد وتحليل").click()
    expect(root).to_contain_text("تم حفظ 2")
    field("upload").set_input_files(file)
    button("استيراد وتحليل").click()
    expect(root).to_contain_text("يوجد سجل سابق")
    tab("مركز الإنذار المبكر")
    root.get_by_text("مراجعة الإنذار",exact=True).click()
    field("problem").select_option("yes")
    field("finding").fill("تأخر التحضير")
    field("action").fill("تعديل الوردية")
    field("responsible").fill("التشغيل")
    button("اعتماد المراجعة").click()
    expect(root).to_contain_text("إنذار مؤكد")
    tab("المعالجة والتحسين")
    field("note").fill("اكتمل التنفيذ")
    field("minutes_saved").fill("12")
    button("تسجيل الإنجاز").click()
    expect(root).to_contain_text("بانتظار رصد")
    expect(root).to_contain_text("اكتمل التنفيذ")
    tab("مصادر الرصد")
    field("day").fill((TODAY-timedelta(days=1)).isoformat())
    field("orders").fill("500")
    field("affected").fill(str(count))
    button("حفظ وتحليل").click()
    expect(root).to_contain_text("تم حفظ 1")
    tab("المعالجة والتحسين")
    expect(root).to_contain_text("الفرق "+difference)
    tab("قياس التميز")
    expect(root).to_contain_text("100٪")
    tab("التحليل الذكي")
    expect(root).to_contain_text("تقييم يوم بلا إنذار")
    tab("رادار المخاطر")
    expect(root).to_contain_text("بلا إنذار")
    tab("الفروع والخدمات")
    expect(root).to_contain_text("3 سجل")
    tab("التقارير")
    assert page.locator("table tr").count()==4
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    with page.expect_download() as d:button("تنزيل تقرير الأداء CSV").click()
    raw=d.value.path().read_text(encoding="utf-8-sig")
    assert "تعديل الوردية" in raw and '"'+difference.replace("+","")+'"' in raw
    button("خروج").click()
    expect(page.locator("#login")).to_be_visible()
    assert not root.inner_text()
    login()
    tab("المعالجة والتحسين")
    expect(root).to_contain_text("الفرق "+difference)
    button("خروج").click()
    expect(page.locator("#login")).to_be_visible()


def run():
    with make_server("127.0.0.1",0,portal.app,handler_class=Quiet) as httpd, sync_playwright() as p:
        origin=f"http://localhost:{httpd.server_port}"
        with patch.object(portal,"remote",stub),patch.object(portal,"config",return_value=("", "", origin)):
            Thread(target=httpd.serve_forever,daemon=True).start()
            browser=p.chromium.launch(executable_path="/usr/bin/chromium",headless=True)
            page=browser.new_page(viewport={"width":390,"height":844})
            errors=[]
            page.on("pageerror",lambda error:errors.append(str(error)))
            page.set_default_timeout(5000)
            try:
                page.goto(origin)
                for i,width in enumerate((390,1320)):
                    page.set_viewport_size({"width":width,"height":850})
                    journey(page,i)
                    assert not errors,errors
                    print("PASS",width,"nine tabs, CSV, duplicate, manual, decision, completion, impact, download, logout and re-login")
            finally:
                browser.close()
                httpd.shutdown()


if __name__=="__main__":run()
