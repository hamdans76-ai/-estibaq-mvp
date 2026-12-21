from pathlib import Path
import time
from http.client import HTTPConnection
for attempt in range(60):
    connection=HTTPConnection('127.0.0.1',8501,timeout=2)
    try:
        connection.request('GET','/_stcore/health')
        with connection.getresponse() as response:
            if response.status==200:
                break
    except OSError:
        pass
    finally:
        connection.close()
    time.sleep(1)
else:
    raise RuntimeError('Streamlit did not start')
from playwright.sync_api import sync_playwright
out=Path("quality-results")
out.mkdir(exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch()
    for width,height in [(320,640),(390,844),(412,915)]:
        page=browser.new_page(viewport={"width":width,"height":height},is_mobile=True,has_touch=True)
        page.goto("http://127.0.0.1:8501",wait_until="domcontentloaded")
        page.get_by_text("صوتك مسموع",exact=True).wait_for(timeout=60000)
        page.get_by_role("textbox",name="ملاحظتك").fill("طلبي للحين ما وصل")
        page.get_by_role("button",name="إرسال الملاحظة").click()
        page.get_by_text("التحليل الخارجي معطل في نسخة التدقيق.").wait_for()
        page.screenshot(path=str(out/f"feedback-{width}.png"),full_page=True)
        if not (page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2")):
            raise ValueError('Lab validation failed')
        sidebar=page.get_by_test_id("stSidebar")
        toggle=page.get_by_test_id("stSidebarCollapsedControl")
        if toggle.is_visible():
            toggle.click()
        sidebar.get_by_text("لوحة الإدارة",exact=True).click()
        page.get_by_text("كلمة مرور لوحة الإدارة",exact=True).wait_for()
        page.get_by_role("textbox",name="كلمة مرور لوحة الإدارة").fill("quality-local-only")
        page.get_by_role("button",name="دخول",exact=True).click()
        page.get_by_text("لوحة الإنذار المبكر",exact=True).wait_for()
        page.screenshot(path=str(out/f"admin-{width}.png"),full_page=True)
        page.close()
    browser.close()
