"""Local-only guided synthetic onboarding; never expose as a live login."""
import json
import sqlite3
import streamlit as st
from quality_lab.core_onboarding import CHANNELS, OPERATOR, ROLES
from quality_lab.core_onboarding_demo import (DemoLab,records,IDENTITIES,OWNER,ANALYST,APPROVER,REVIEWER,VIEWER,TENANT,SERVICE,SOURCE,PILOT)

LABELS={OPERATOR:"مشغل المختبر",OWNER:"مسؤول المنشأة",ANALYST:"محلل الشكاوى",
        APPROVER:"معتمد المصدر",REVIEWER:"مراجع المعالجة",VIEWER:"قارئ التقارير"}
STATUS={"pending":"بانتظار المراجعة","approved":"معتمد","revoked":"مسحوب",
        "active":"نشط","closed":"مغلق","action_recorded":"إجراء مسجل","reviewed":"تمت المراجعة"}
TIERS={"orange":"برتقالي","red":"أحمر","yellow":"أصفر"}

def render():
    st.markdown('<style>[data-testid="stAppViewContainer"]{direction:rtl;text-align:right;overflow-wrap:anywhere}</style>',unsafe_allow_html=True)
    st.title("استباق | انضمام منشأة")
    st.caption("مختبر محلي ببيانات اصطناعية فقط. اختيار الأدوار هنا محاكاة وليس دخولاً مؤسسياً حقيقياً.")
    if "onboarding_demo" not in st.session_state:
        st.session_state.onboarding_demo=DemoLab()
    d=st.session_state.onboarding_demo
    a=d.api
    role=st.radio("هوية المختبر",tuple(LABELS),format_func=LABELS.get,key="identity")
    t=d.token(role)
    tenant=st.text_input("معرّف المنشأة التجريبية",TENANT,key="tenant")
    service=st.text_input("معرّف الخدمة",SERVICE,key="service")
    source=st.text_input("معرّف المصدر",SOURCE,key="source")
    pilot=st.text_input("معرّف الفترة التجريبية",PILOT,key="pilot")
    def action(fn,*args):
        try:
            value=fn(t,*args)
            st.success("تم حفظ العملية في المختبر")
            return value
        except (PermissionError,ValueError,sqlite3.Error,RuntimeError):
            st.error("لم تُنفذ العملية. تحقق من الصلاحية وحالة المرحلة والمعرّفات.")
            return None
    if role==OPERATOR:
        st.subheader("فتح حساب المنشأة")
        name=st.text_input("اسم المنشأة الافتراضية","منشأة افتراضية",key="orgname")
        if st.button("فتح حساب تجريبي",key="create_org"):
            action(a.create_org,tenant,name,OWNER)
        return
    if role==OWNER:
        st.subheader("الهيكل التنظيمي")
        with st.form("profile"):
            orgname=st.text_input("اسم ملف المنشأة","منشأة افتراضية")
            count=st.number_input("عدد الفروع المعلن",1,100000,1)
            if st.form_submit_button("حفظ ملف المنشأة"):
                action(a.save_profile,tenant,orgname,"SA","food",int(count))
        with st.form("branch"):
            branch=st.text_input("معرّف الفرع","branch-1")
            name=st.text_input("اسم الفرع","فرع تجريبي")
            if st.form_submit_button("إضافة فرع"):action(a.add_branch,tenant,branch,name)
        with st.form("city"):
            citybranch=st.text_input("معرّف فرع المدينة","branch-1")
            city=st.text_input("مدينة الفرع","الرياض")
            if st.form_submit_button("حفظ مدينة الفرع"):
                action(a.set_branch_city,tenant,citybranch,city)
        with st.form("department"):
            parent=st.text_input("الفرع التابع له","branch-1")
            department=st.text_input("معرّف القسم","dept-1")
            name=st.text_input("اسم القسم","العمليات")
            if st.form_submit_button("إضافة قسم"):action(a.add_department,tenant,parent,department,name)
        with st.form("service"):
            parent=st.text_input("القسم التابع له","dept-1")
            name=st.text_input("اسم الخدمة","التوصيل")
            if st.form_submit_button("إضافة خدمة"):action(a.add_service,tenant,parent,service,name)
        try:
            structure=a.structure(t,tenant)
            for title,key in (("الفروع","branches"),("الأقسام","departments"),("الخدمات","services")):
                st.write(title+": "+", ".join(x[-1] for x in structure[key]))
        except PermissionError:pass
        st.subheader("منح وسحب الصلاحيات")
        principal=st.radio("المسؤول",IDENTITIES,format_func=LABELS.get,key="principal")
        grant=st.radio("الصلاحية",sorted(ROLES),key="grant")
        c1,c2=st.columns(2)
        if c1.button("منح الصلاحية"):action(a.assign,tenant,service,principal,grant)
        if c2.button("سحب الصلاحية"):action(a.assign,tenant,service,principal,grant,False)
        st.subheader("مصدر البيانات")
        channel=st.selectbox("قناة المصدر",sorted(CHANNELS),index=sorted(CHANNELS).index("support"),key="register_channel")
        name=st.text_input("اسم المصدر","الدعم التجريبي")
        permission=st.text_input("مرجع الإذن الاصطناعي","synthetic-consent-1")
        if st.button("تسجيل المصدر للمراجعة"):action(a.register_source,tenant,service,source,channel,name,permission)
        if st.button("سحب اعتماد المصدر"):action(a.revoke_source,tenant,service,source)
        st.subheader("الفترة التجريبية")
        days=st.number_input("عدد الأيام",7,90,14,step=1)
        if st.button("بدء الفترة التجريبية"):action(a.start_pilot,tenant,service,pilot,int(days))
        if st.button("إنهاء الفترة التجريبية"):action(a.end_pilot,tenant,service,pilot)
    elif role==APPROVER:
        st.subheader("اعتماد مصدر البيانات")
        if st.button("اعتماد المصدر"):action(a.approve_source,tenant,service,source)
        if st.button("سحب اعتماد المصدر"):action(a.revoke_source,tenant,service,source)
    elif role==ANALYST:
        st.subheader("استقبال وتحليل الشكاوى")
        if st.button("إدخال خمس شكاوى اصطناعية"):
            value=action(a.ingest,tenant,service,pilot,source,records())
            if value is not None:st.write(f"الشكاوى الجديدة: {value}")
        channel=st.selectbox("قناة التحليل",sorted(CHANNELS),index=sorted(CHANNELS).index("support"))
        if st.button("تشغيل المحركين المحليين"):
            result=action(a.analyze,tenant,service,pilot,channel)
            if result:st.write(f"السجلات المقبولة: {result['accepted']}")
    try:
        report=a.report(t,tenant,service)
    except PermissionError:
        st.info("لا توجد صلاحية لعرض هذه الخدمة أو لم تُنشأ بعد.")
        return
    st.subheader("المصادر والفترات")
    for sid,name,channel,status,permission in report["sources"]:
        st.write(f"{name} | {channel} | {STATUS.get(status,status)}")
        if role in (OWNER,APPROVER):st.caption("مرجع الإذن: "+permission)
    if role==APPROVER:return
    if role==OWNER:
        for principal,grant,enabled in report["roles"]:
            st.write(f"{LABELS.get(principal,principal)} | {grant} | "+("ممنوحة" if enabled else "مسحوبة"))
    for pid,start,end,status in report["pilots"]:
        st.write(f"{pid} | {start[:10]} إلى {end[:10]} | {STATUS.get(status,status)}")
    st.subheader("جاهزية القرار")
    scopes=a.source_scope(t,tenant,service)
    for scope in scopes:
        st.caption(f"نطاق المصدر: {scope['branch']} | {scope['city']} | {scope['channel']} | {STATUS.get(scope['status'],scope['status'])}")
    if role==OWNER:
        readiness=a.intake_readiness(t,tenant,service)
        st.write("جاهزية المدخلات: "+("اجتازت الفحص المختبري" if readiness["lab_ready"] else "تحتاج مراجعة"))
        for issue in readiness["issues"]:
            st.caption(issue)
    st.info("التقييم اللغوي المستقل والاعتماد الأمني والأثر السببي غير مثبتة في هذا التقرير.")
    st.subheader("الإنذارات والتقارير")
    c1,c2=st.columns(2)
    c1.metric("قيد المراجعة",report["pending"])
    c2.metric("تمت مراجعتها",report["reviewed"])
    for r in report["runs"]:
        st.write(f"السجلات المقبولة: {r['accepted']} | مخرجات GPT الأصلية غير المتاحة: {r['legacy_missing']}")
        st.write("BGE-M3: "+("تشخيص فقط" if r["semantic"]["dimensions"] else "غير مهيأ في هذه الجلسة"))
    for aid,issue,tier,status,recorded,result in report["alerts"]:
        with st.container(border=True):
            st.markdown("#### بطاقة الإنذار")
            st.text(issue)
            severity, state = st.columns(2)
            severity.metric("درجة الخطورة", TIERS.get(tier,tier))
            state.metric("حالة المراجعة", STATUS.get(status,status))
            st.caption("معرّف الإنذار: "+aid)
            st.caption("النطاق: الخدمة المصرح بها في المختبر")
            st.info("الثقة وزمن السبق وخط الأساس: غير مقاسة في هذا التقرير. لا تُستنتج من درجة الخطورة.")
            st.caption("الأسباب المحتملة تحتاج أدلة مستقلة. لا يمثل الإنذار إثباتاً سببياً.")
        if recorded:
            details=json.loads(recorded)
            st.write("المعالجة: "+details["action"])
            st.caption("دليل الإجراء: "+details["evidence"])
        if result:
            outcome=json.loads(result)
            st.write(f"العدد قبل المعالجة: {outcome['before']} | بعد المعالجة: {outcome['after']}")
            st.write(f"الفرق المرصود: {outcome['observed_change']}")
            st.caption("مرجع المراجعة: "+outcome["evidence"])
        if role==ANALYST and status=="pending":
            with st.form("act-"+aid):
                description=st.text_input("إجراء المعالجة الاصطناعي","مراجعة الطلبات")
                evidence=st.text_input("مرجع دليل الإجراء","synthetic-action-ref")
                if st.form_submit_button("حفظ إجراء المعالجة"):
                    action(a.record_action,tenant,service,aid,description,evidence)
        if role==REVIEWER and status=="action_recorded":
            with st.form("verify-"+aid):
                before=st.number_input("عدد الشكاوى قبل الإجراء",0,100000,5)
                after=st.number_input("عدد الشكاوى بعد الإجراء",0,100000,2)
                evidence=st.text_input("مرجع الدليل الاصطناعي","synthetic-outcome-ref")
                if st.form_submit_button("مراجعة نتيجة المعالجة"):
                    action(a.verify_action,tenant,service,aid,int(before),int(after),evidence)
    st.caption("لا إرسال تلقائي للإنذارات ولا إثبات للأثر السببي أو اعتماد نهائي.")

if __name__=="__main__":
    st.set_page_config(page_title="استباق | انضمام منشأة",layout="centered")
    render()
