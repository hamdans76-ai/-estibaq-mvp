"""Isolated Arabic UI for the synthetic integrated core."""
from datetime import datetime, timezone
from quality_lab.core_pipeline import run
from quality_lab.core_knowledge import Document

def render(st):
    st.markdown('<style>[data-testid="stAppViewContainer"]{direction:rtl;text-align:right}</style>',unsafe_allow_html=True)
    st.title('استباق | المحرك الموحد')
    st.warning('بيانات اصطناعية فقط')
    now=datetime.now(timezone.utc)
    rows=[dict(tenant='demo',is_test=True,source_type='support',source_id=str(i),
               author_token=str(i),category='التوصيل',sentiment='negative',
               text='ماني راضي',published_at=now.isoformat()) for i in range(5)]
    docs=[Document('demo','demo-policy','سياسة التوصيل',frozenset({'analyst'}))]
    result=run(rows+[rows[0]],docs,'demo',{'analyst'},now,'التوصيل')
    st.metric('الشكاوى المقبولة',result['risk']['accepted'])
    st.metric('الشكاوى المكررة',result['intake']['duplicates'])
    st.subheader('حالة الوحدات الست')
    st.table([{'الوحدة':name,'الحالة':status} for name,status in [
        ('NLP','قواعد تجريبية'),('Knowledge','بحث نصي افتراضي'),
        ('Risk','رصد اصطناعي'),('Quality','عينة غير كافية'),
        ('Agents','توصيات للمراجعة'),('Learning','تدريب مختبري دون اعتماد')]])
    st.caption('التغطية التاريخية غير مؤكدة؛ لا استنتاج عن الاتجاه العام')
    st.subheader('الإنذار المبكر')
    for category,count,level in result['risk']['patterns']:
        st.warning(f'{category}: {count} ({level})')
    st.subheader('المعرفة المؤسسية')
    for hit in result['knowledge']:
        st.write(hit['source'],hit['evidence'])
    st.subheader('التوصيات')
    st.write(result['agents'])
    st.caption('جودة الخدمات: لا توجد عينة كافية')
    st.caption('التعلم: بانتظار بيانات مراجعة مستقلة')

if __name__=='__main__':
    import streamlit as st
    render(st)
