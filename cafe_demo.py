"""Cafe-only synthetic showcase; no customer data or external connections."""
import streamlit as st

st.set_page_config(page_title="استباق | المقاهي",layout="wide")
st.markdown('<style>[data-testid="stAppViewContainer"]{direction:rtl;text-align:right}</style>',unsafe_allow_html=True)
st.title("استباق | المقاهي والكافيهات")
st.warning("عرض افتراضي فقط. لا تدخل بيانات منشأة أو عملاء حقيقية. لا حفظ دائم.")
branch=st.selectbox("الفرع التجريبي",["عرعر 1","عرعر 2","سكاكا 1"])
issue=st.selectbox("موضوع الرصد",["تأخر الطلبات","جودة المشروبات","النظافة","تعامل الموظفين","الأسعار"])
st.header("الرصد والإنذار")
a,b,c=st.columns(3)
a.metric("المعدل المرجعي لكل ألف",8)
b.metric("المعدل الحالي لكل ألف",24)
c.metric("التغير", "+200%")
st.line_chart({"المعدل الافتراضي":[8,9,12,18,24]})
st.info("إشارة افتراضية تستدعي مراجعة بشرية: "+issue+" | "+branch)
st.header("المعالجة والتحسين")
action=st.selectbox("إجراء افتراضي",["مراجعة توزيع الموظفين","فحص الجودة","مراجعة إجراءات النظافة","تدريب الفريق","مراجعة التسعير"])
owner=st.selectbox("المسؤول الافتراضي",["مدير الفرع","مدير العمليات","مسؤول الجودة"])
if st.button("تسجيل إجراء في جلسة العرض"):
    st.session_state["cafe_action"]=(branch,issue,action,owner)
saved=st.session_state.get("cafe_action")
if saved and saved[:2]==(branch,issue):
    st.write("الإجراء:",saved[2]," | المسؤول:",saved[3])
    st.header("قياس الأثر الافتراضي")
    st.metric("المعدل بعد المعالجة لكل ألف",10,"-58.3%")
    st.caption("مثال حسابي وليس نتيجة فعلية أو إثبات علاقة سببية.")
st.caption("المحرك العام محفوظ في فرع مستقل. هذه واجهة عرض لا تشغل المحرك أو المصادر الفعلية.")
