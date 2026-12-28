from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from fb import analyze


def record(org, day, complaints, branch="A"):
    return dict(org=org, branch=branch, issue="النظافة", day="2025-01-0"+str(day),
                orders=1000, complaints=complaints)


def test_boundaries():
    rows = [record("a",1,1), record("b",2,40), record("a",2,40,"B"), record("a",3,40)]
    assert all(r["base"] is None for r in analyze(rows))
    assert analyze([record("a",1,0),record("a",2,0)])[1]["signal"] == "لا إشارة"


def test_login_screen():
    app = AppTest.from_file("cafe_demo.py").run()
    assert not app.exception and len(app.text_input)==2 and not app.dataframe


def test_journeys():
    for org, sector in [("a","مطعم"),("b","مقهى")]:
        rows = [record(org,3,3),record(org,2,24),record(org,1,2)]
        reviews = []
        def api(path, token=None, data=None, **kwargs):
            assert token == org
            if path.endswith("user"):
                return dict(id=org)
            if path.endswith("orgs"):
                return [dict(id=org,name=org,sector=sector)]
            if path.endswith("team"):
                return []
            assert path.endswith("reviews") and data["org"] == org
            reviews.append(dict(data,created="2025-01-02T10:00:00+00:00"))
        def history(table, token, tenant):
            assert token == tenant == org
            return rows if table=="fb_counts" else reviews
        with patch("fb.api",api), patch("fb.history",history):
            app = AppTest.from_file("cafe_demo.py")
            app.session_state["token"] = org
            app.run()
            assert not app.exception and app.metric[0].value=="1"
            for field in app.text_input:
                if field.label in ("المسؤول","الإجراء أو سبب الاستبعاد"):
                    field.set_value("اختبار")
            next(b for b in app.button if b.label=="اعتماد المراجعة").click().run()
            assert not app.exception and app.metric[0].value=="0"
            assert float(app.metric[1].delta)==-21
