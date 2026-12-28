import datetime as dt
from zoneinfo import ZoneInfo
import streamlit as st
import requests
from fb import api, analyze, history, sign_up

st.set_page_config(page_title="استباق | المطاعم والمقاهي", layout="wide")
st.markdown('<style>[data-testid="stAppViewContainer"]{direction:rtl;text-align:right}</style>', unsafe_allow_html=True)
st.title("استباق | المطاعم والمقاهي")
state = st.session_state


def reset():
    state.clear()
    st.rerun()


def login():
    with st.form("login", clear_on_submit=True):
        email = st.text_input("البريد الإلكتروني").strip()
        password = st.text_input("كلمة المرور", type="password")
        enter = st.form_submit_button("دخول")
        signup = st.form_submit_button("إنشاء حساب")
    if enter or signup:
        credentials = dict(email=email, password=password)
        if signup:
            try:
                sign_up(credentials)
            except requests.HTTPError as exc:
                if exc.response.status_code != 429:
                    raise
                st.error("بلغت الخدمة حدّ محاولات التسجيل أو إرسال البريد. انتظر قبل إعادة المحاولة.")
            else:
                st.info("تحقق من بريدك وافتح أحدث رابط تأكيد، ثم سجّل الدخول عند العودة إلى استباق.")
        else:
            session = api("/auth/v1/token", data=credentials, grant_type="password")
            state.token = session["access_token"]
            st.rerun()
    st.stop()


def main():
    if "token" not in state:
        login()
    token = state.token
    if st.sidebar.button("خروج"):
        try:
            api("/auth/v1/logout", token, method="POST", scope="local")
        finally:
            reset()
    uid = api("/auth/v1/user", token)["id"]
    st.sidebar.caption("معرّفك للانضمام إلى فريق")
    st.sidebar.code(uid)
    orgs = {r["id"]: r for r in api("/rest/v1/fb_orgs", token)}
    if uid not in orgs:
        with st.sidebar.form("new"):
            name = st.text_input("اسم المنشأة", max_chars=100).strip()
            sector = st.selectbox("النشاط", ["مقهى", "مطعم"])
            if st.form_submit_button("تأسيس منشأة") and name:
                api("/rest/v1/fb_orgs", token, dict(name=name, sector=sector))
                st.rerun()
    if not orgs:
        st.info("أنشئ منشأتك أو شارك معرّفك مع مالك المنشأة ثم حدّث الصفحة.")
        st.stop()
    org = st.sidebar.selectbox("المنشأة", list(orgs),
                               format_func=lambda k: orgs[k]["name"]+" · "+k[:8])
    owner = org == uid
    st.sidebar.write("مالك" if owner else "عضو رصد")
    if owner:
        with st.sidebar.expander("إدارة أعضاء الرصد"):
            member = st.text_input("معرّف المستخدم").strip()
            if st.button("إضافة") and member:
                api("/rest/v1/fb_team", token, dict(org=org, member=member))
                st.rerun()
            for m in api("/rest/v1/fb_team", token, org="eq."+org):
                if st.button("إزالة "+m["member"]):
                    api("/rest/v1/fb_team", token, method="DELETE",
                        org="eq."+org, member="eq."+m["member"])
                    st.rerun()
    issues = ["تأخر الطلبات", "النظافة", "تعامل الموظفين", "الأسعار"]
    issues += ["جودة المشروبات"] if orgs[org]["sector"] == "مقهى" else ["جودة الطعام", "الطلبات الناقصة", "التوصيل"]
    today = dt.datetime.now(ZoneInfo("Asia/Riyadh")).date()
    with st.form("intake"+org, clear_on_submit=True):
        st.subheader("الرصد اليومي")
        branch = st.text_input("اسم الفرع", max_chars=80).strip()
        issue = st.selectbox("الموضوع", issues)
        day = st.date_input("تاريخ الرصد", today, max_value=today)
        orders = st.number_input("إجمالي الطلبات", 1, 10000000)
        complaints = st.number_input("الطلبات المتأثرة بالموضوع", 0, 50000)
        if st.form_submit_button("حفظ وتحليل"):
            if not branch or complaints > orders:
                st.error("أدخل الفرع وتحقق من عدد الطلبات المتأثرة.")
            else:
                api("/rest/v1/fb_counts", token, dict(org=org, branch=branch, issue=issue,
                    day=day.isoformat(), orders=orders, complaints=complaints))
                st.success("تم الحفظ")
    rows = analyze(history("fb_counts", token, org))
    if not rows:
        st.info("أدخل يومين متتاليين للفرع والموضوع نفسيهما لبدء المقارنة.")
        return
    def key(r):
        return r["branch"], r["issue"], r["day"]
    reviews = {key(r): r for r in history("fb_reviews", token, org)}
    pending = [r for r in rows if r["signal"] == "مراجعة" and key(r) not in reviews]
    st.metric("إنذارات تنتظر المراجعة", len(pending))
    st.caption("معدل لكل ألف طلب مقارنة باليوم السابق. الإشارة للمراجعة البشرية عند ارتفاع باحتمال اختباري ≤ 0.05، ولا تثبت السببية.")
    st.dataframe([{"التاريخ":r["day"], "الفرع":r["branch"], "الموضوع":r["issue"],
                   "الطلبات":r["orders"], "المتأثرة":r["complaints"],
                   "السابق":r["base"], "الحالي":r["rate"],
                   "الحالة":"تمت المراجعة" if key(r) in reviews else r["signal"]} for r in rows])
    if pending and owner:
        row = st.selectbox("الإنذار", pending, format_func=lambda r:" | ".join(key(r)), key=org)
        with st.form(str((org,key(row)))):
            action = st.text_input("الإجراء أو سبب الاستبعاد", max_chars=500).strip()
            responsible = st.text_input("المسؤول", max_chars=100).strip()
            if st.form_submit_button("اعتماد المراجعة") and action and responsible:
                api("/rest/v1/fb_reviews", token, dict(org=org, branch=row["branch"],
                    issue=row["issue"], day=row["day"], action=action, responsible=responsible))
                st.rerun()
    st.subheader("الإجراءات وقياس الأثر")
    rates = {key(r):r["rate"] for r in rows}
    for (branch, issue, day), review in reviews.items():
        st.text(" | ".join([branch, issue, day, review["action"], review["responsible"]]))
        start = dt.datetime.fromisoformat(review["created"]).astimezone(ZoneInfo("Asia/Riyadh")).date()
        after = [r for r in rows if key(r)[:2] == (branch, issue) and r["day"] > start.isoformat()]
        if after and (branch, issue, day) in rates:
            last = after[0]
            st.metric("آخر معدل بعد المراجعة · "+last["day"], round(last["rate"],2),
                      round(last["rate"]-rates[branch,issue,day],2), delta_color="inverse")
        else:
            st.caption("بانتظار بيانات يوم لاحق للمراجعة.")


try:
    main()
except requests.HTTPError as exc:
    if exc.response.status_code == 401 and "token" in state:
        reset()
    st.error("السجل موجود مسبقاً." if exc.response.status_code == 409 else
             "تعذر تنفيذ الطلب. تحقق من المدخلات وبيانات الدخول والصلاحيات.")
except requests.RequestException:
    st.error("تعذر الاتصال. تحقق من السجلات قبل إعادة المحاولة.")
