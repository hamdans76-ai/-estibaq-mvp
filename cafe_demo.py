"""Public synthetic F&B showcase. No real accounts or customer data."""
import streamlit as st

st.set_page_config(page_title="استباق | المطاعم والمقاهي",layout="wide")
st.markdown('<style>[data-testid="stAppViewContainer"]{direction:rtl;text-align:right}</style>',unsafe_allow_html=True)
st.title("استباق | المطاعم والمقاهي")
st.warning("عرض افتراضي عام. لا تدخل بيانات حقيقية. الحسابات والصلاحيات الفعلية غير مفعلة.")
page=st.sidebar.radio("مسار العرض",["عن استباق","تجربة المنشأة","حسابات الإدارة"])
if page=="عن استباق":
    st.header("من الرصد إلى القرار")
    st.write("رصد الشكاوى، مراجعة الإنذار، تعيين إجراء التحسين وقياس الأثر.")
    st.info("اختر تجربة المنشأة من القائمة لتجربة سيناريو افتراضي.")
elif page=="حسابات الإدارة":
    st.header("إدارة المنصة")
    st.info("لوحة الإدارة الخاصة غير مفعلة. لا توجد بيانات منشآت متاحة هنا.")
else:
    sector=st.selectbox("نوع النشاط",["مقهى","مطعم"])
    branch=st.selectbox("الفرع الافتراضي",["عرعر 1","عرعر 2","سكاكا 1"])
    issues=["تأخر الطلبات","النظافة","تعامل الموظفين","الأسعار"]
    issues+=["جودة المشروبات"] if sector=="مقهى" else ["جودة الطعام","الطلبات الناقصة","التوصيل"]
    issue=st.selectbox("موضوع الرصد",issues)
    st.header("الرصد والإنذار")
    a,b,c=st.columns(3)
    a.metric("المعدل المرجعي لكل ألف",8)
    b.metric("المعدل الحالي لكل ألف",24)
    c.metric("التغير","+200%")
    st.line_chart({"المعدل الافتراضي":[8,9,12,18,24]})
    st.info("إشارة افتراضية تستدعي مراجعة بشرية: "+issue+" | "+branch)
    st.header("المعالجة والتحسين")
    action=st.selectbox("إجراء افتراضي",["مراجعة توزيع الموظفين","فحص الجودة","مراجعة النظافة","تدريب الفريق","مراجعة الطلبات"])
    owner=st.selectbox("المسؤول الافتراضي",["مدير الفرع","مدير العمليات","مسؤول الجودة"])
    key=(sector,branch,issue)
    if st.button("تسجيل إجراء في جلسة العرض"):
        st.session_state["fb_action"]=(key,action,owner)
    saved=st.session_state.get("fb_action")
    if saved and saved[0]==key:
        st.write("الإجراء:",saved[1]," | المسؤول:",saved[2])
        st.header("قياس الأثر الافتراضي")
        st.metric("المعدل بعد المعالجة لكل ألف",10,"-58.3%")
        st.caption("مثال حسابي وليس نتيجة فعلية أو إثبات علاقة سببية.")
st.caption("لا حفظ دائم أو اتصال بالمحرك أو مصادر العملاء. جميع المؤشرات اصطناعية.")
