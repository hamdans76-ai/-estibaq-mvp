"""Run with streamlit run quality_lab/core_dashboard_preview.py; synthetic only."""
from datetime import datetime, timezone
from quality_lab.core_dashboard import dashboard_metrics

def render(st):
    now = datetime.now(timezone.utc)
    rows = [dict(tenant='demo', is_test=True, source_type='support',
                 source_id=str(i), author_token=str(i), category='التوصيل',
                 sentiment='negative', published_at=now.isoformat()) for i in range(5)]
    result = dashboard_metrics(rows + [rows[0]], 'demo', now)
    st.title('استباق | لوحة الاختبار')
    st.warning('بيانات اصطناعية فقط')
    for label, key in [('الشكاوى المقبولة','accepted'), ('المكررة','duplicates'),
                       ('المستبعدة','excluded'), ('التعارضات','conflicts')]:
        st.metric(label, result[key])
    for category, count, level in result['patterns']:
        st.warning(f'{category}: {count} — {level}')
    st.caption('التغطية التاريخية غير مؤكدة')

if __name__ == '__main__':
    import streamlit as st
    render(st)
