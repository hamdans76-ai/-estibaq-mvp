"""Synthetic read-only risk and impact view; temporary storage per render."""
import tempfile
from pathlib import Path
from datetime import date
import streamlit as st
from quality_lab.connect_risk_memory import RiskMemory
from quality_lab.connect_impact import assess_incident
from quality_lab.core_coverage_demo import scenario

def render_impact():
    st.subheader("سجل المخاطر ونتائج المعالجة | Impact")
    st.caption("محاكاة مستقلة ببيانات اصطناعية")
    connected=st.checkbox("المصدر متصل",value=True,key="impact_connected")
    complete=st.checkbox("بيانات المقارنة مكتملة",value=True,key="impact_complete")
    ids=dict(incident_id="demo-impact-1",branch_id="r1",account_id="g1")
    with tempfile.TemporaryDirectory() as d:
        store=RiskMemory(str(Path(d)/"risk.sqlite"),b"x"*32,"demo")
        cp=store.record(dict(ids,tenant="demo",synthetic=True,city_id="r",evidence_id="e1",severity="critical"),(0,"0"*64),roles={"analyst"})
        incident=store.history(cp,roles={"analyst"},active_accounts={"g1"} if connected else set(),active_branches={"r1"})[0]
        a,b,_=scenario(date(2026,12,22),complete=complete and connected)
        result=assess_incident(incident,dict(a,**ids),dict(b,**ids),tenant="demo",roles={"analyst"},intervention_day=a["snapshot"].end)
    st.write("الحادث: demo-impact-1 | الفرع: r1 | الحساب: g1")
    st.metric("حالة الخطر","مفتوح")
    if not incident["source_active"]:
        st.warning("المصدر غير متصل، والخطر محفوظ")
    comparison=result["comparison"]
    if comparison["before"] is None:
        st.info("بيانات غير كافية لقياس المعالجة")
    else:
        a,b=st.columns(2)
        a.metric("قبل التدخل لكل ألف",comparison["before"]["rate_per_1000"])
        b.metric("بعد التدخل لكل ألف",comparison["after"]["rate_per_1000"])
        st.write("تغير المعدل: "+str(comparison["relative_rate_change_pct"])+"%")
    st.caption("لا تحقق مستقل من الأدلة، ولا إثبات سببي أو إغلاق تلقائي")
