"""Isolated visual showcase. Synthetic examples only; no production access."""
import streamlit as st

SECTIONS = ("نظرة عامة","مركز الإنذار","التحليل والأثر","المعالجة","التحقق والجودة","التقارير","إدارة المنشأة","الاشتراكات")
COPY = {
"مركز الإنذار": ("تزايد شكاوى التأخير","مراجعة الأدلة قبل اعتماد الإنذار","المعدل الافتراضي: 18 لكل ألف مقابل 7"),
"التحليل والأثر": ("تحليل الأسباب","ضغط الذروة فرضية تحتاج تحققاً","التكلفة تقديرية وليست خسارة مثبتة"),
"المعالجة": ("متابعة الإجراء","مراجعة توزيع الموظفين","تعيين المسؤول والمهلة بعد اعتماد الإنذار"),
"التحقق والجودة": ("قياس النتائج","مقارنة فترتين متكافئتين","لا استنتاج سببي من الفرق الخام"),
"التقارير": ("ملخص تنفيذي","المؤشرات والأدلة والإجراءات","لا تقرير مؤسسي معتمد من هذه الواجهة"),
"إدارة المنشأة": ("تهيئة الحساب","الفروع والخدمات والأدوار","التهيئة الفعلية المختبرية في الواجهة المستقلة"),
"الاشتراكات": ("الباقات","التسعير قيد الدراسة","لا تفعيل أو دفع أو سعر معتمد")
}
def render():
    st.markdown("""<style>
    [data-testid="stAppViewContainer"]{direction:rtl;text-align:right;background:#0B1425;color:#E8F0FA}
    [data-testid="stHeader"]{background:#0B1425}
    [data-testid="stSidebar"]{direction:rtl;background:#111F32}
    [data-testid="stAppViewContainer"] h1,[data-testid="stAppViewContainer"] h2,[data-testid="stAppViewContainer"] h3{color:#F4F8FC}
    [data-testid="stMetric"]{background:#14253A;border:1px solid #294059;border-radius:16px;padding:16px}
    [data-testid="stMetricValue"]{color:#39D6BE}
    [data-testid="stMarkdownContainer"] p{color:#B9C9DA}
    [data-testid="stAlert"]{border-radius:12px}
    </style>""",unsafe_allow_html=True)
    st.title("استباق | ESTIBAQ")
    st.caption("رؤية مبكرة. قرار أفضل. | عرض تصميم اصطناعي مستقل")
    section=st.radio("أقسام العرض",SECTIONS,horizontal=True)
    st.divider()
    if section=="نظرة عامة":
        st.subheader("مركز ذكاء جودة الخدمة")
        cols=st.columns(3)
        for col,(label,value) in zip(cols,(("معدل الشكاوى الافتراضي","18 / 1000"),("إنذارات للمراجعة","3"),("إجراءات افتراضية","2"))):
            col.metric(label,value)
        st.markdown("#### اتجاه الشكاوى — بيانات توضيحية")
        st.line_chart({"المعدل الافتراضي":[7,8,7,10,13,16,18],"خط الأساس":[7]*7})
        st.warning("مؤشر تصاعد افتراضي: تأخر الخدمة. يحتاج إلى مراجعة بشرية.")
    else:
        title,subtitle,detail=COPY[section]
        st.subheader(title)
        st.info(subtitle)
        st.write(detail)
    st.divider()
    st.caption("لا بيانات حقيقية، لا نتائج محرك فعلية، لا اشتراك أو تغيير في الإنتاج. هذه طبقة عرض فقط.")
if __name__=="__main__":
    st.set_page_config(page_title="استباق | عرض التصميم",layout="wide")
    render()
