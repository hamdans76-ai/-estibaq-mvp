"""Synthetic interactive location snapshot view."""
from datetime import datetime, timezone, timedelta
import streamlit as st
from quality_lab.connect_locations import build_registry
from quality_lab.connect_location_snapshot import snapshot

def render_locations(*, controls_only=False):
    def row(**kw):
        return dict(tenant="demo",synthetic=True,**kw)
    roles={"analyst"}
    now=datetime(2026,12,26,12,tzinfo=timezone.utc)
    cities=[row(id="r",name="الرياض"),row(id="j",name="جدة")]
    branches=[row(id="r1",city_id="r",name="العليا"),row(id="r2",city_id="r",name="النرجس"),row(id="j1",city_id="j",name="الروضة")]
    accounts=[row(id="g1",scope="branch",branch_ids=["r1"],name="Google العليا"),
              row(id="g2",scope="branch",branch_ids=["r2"],name="Google النرجس"),
              row(id="g3",scope="branch",branch_ids=["j1"],name="Google الروضة"),
              row(id="ig",scope="organization",name="Instagram المركزي"),
              row(id="wa",scope="shared",branch_ids=["r1","r2"],name="WhatsApp المشترك")]
    registry=build_registry(cities,branches,accounts,tenant="demo",roles=roles)
    connections=[row(account_id=k,state="connected",last_sync=now-timedelta(hours=h)) for k,h in [("g1",2),("g2",3),("ig",1),("wa",30)]]
    signals=[row(account_id="g1",source_id="s1",verified_branch_id="r1",severity="critical",available_at=now),
             row(account_id="ig",source_id="s2",severity="critical",available_at=now)]
    if not controls_only:
        st.subheader("Pulse | الرصد الجغرافي المتزامن")
    applied=st.session_state.get("connect_lab_scope")
    if applied is not None:
        registry=applied["registry"]
        cities=list(registry["cities"].values())
        branches=list(registry["branches"].values())
        connections=applied["connections"]
        if not controls_only:
            st.info("نطاق التهيئة التجريبي — لا يمثل سجل المخاطر التاريخي")
            st.warning("الأدلة السابقة في السيناريو الأصلي: "+str(len(signals))+" — محفوظة للعرض المستقل أدناه")
            with st.expander("الأدلة السابقة خارج نطاق التهيئة"):
                st.table(signals)
        signals=[]
    city=st.selectbox("المدينة",[None]+[c["id"] for c in cities],format_func=lambda k:registry["cities"][k]["name"] if k else "جميع المدن",key="geo_city")
    branch=st.selectbox("الفرع",[None]+[b["id"] for b in branches if city is None or b["city_id"]==city],format_func=lambda k:registry["branches"][k]["name"] if k else "جميع الفروع",key="geo_branch_"+str(city))
    args=dict(tenant="demo",roles=roles,as_of=now,city=city,branch=branch)
    initial=snapshot(registry,connections,signals,**args)
    ids=[d["channel"] for d in initial["coverage"]["details"]]
    account=st.selectbox("الحساب",[None]+ids,format_func=lambda k:registry["accounts"][k]["name"] if k else "جميع الحسابات",key="geo_account_"+str(city)+"_"+str(branch))
    result=snapshot(registry,connections,signals,account=account,**args)
    from quality_lab.connect_shared_selection import selection
    st.session_state["connect_shared_selection"]=selection(registry,tenant="demo",roles=roles,city=city,branch=branch,account=account)
    st.session_state["connect_scope_labels"]={k:registry[group][v]["name"] if v is not None else "الكل" for k,group,v in (("city","cities",city),("branch","branches",branch),("account","accounts",account))}
    if controls_only:
        return result
    cov=result["coverage"]
    from quality_lab.connect_visual import ring
    for col,label,key in zip(st.columns(2),("اتصال الحسابات","حداثة المزامنة"),("connected","fresh")):
        col.metric(label,f'{cov[key]} / {cov["total"]}')
        col.markdown(ring(label,cov[key]/cov["total"] if cov["total"] else None,"#39D6BE" if key=="connected" else "#EAB308"),unsafe_allow_html=True)
    st.write({"urgent_review":"مراجعة عاجلة","review":"مراجعة","no_observed_signal":"لا خطر محلي مرصود"}[result["risk"]])
    if any(e["severity"]=="critical" for e in result["unassigned_context"]):
        st.warning("إشارة حرجة مركزية غير مسندة للفرع — مراجعة عاجلة على المستوى المركزي")
    st.table([{"الحساب":registry["accounts"][d["channel"]]["name"],"النطاق":registry["accounts"][d["channel"]]["scope"],"المزامنة":"حديثة" if d["fresh"] else "غير حديثة"} for d in cov["details"]])
    st.write(f'أدلة النطاق: {len(result["evidence"])} | سياق غير مسند: {len(result["unassigned_context"])}')
    st.caption("تغطية الحسابات لا تعني تغطية العملاء. بيانات اصطناعية، لا إنذار فعلي.")
