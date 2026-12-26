"""Isolated onboarding journey using existing lab contracts."""
from datetime import datetime, timezone, timedelta
import streamlit as st
from quality_lab.connect_location_import import stage, reconcile, review
from quality_lab.connect_permission_coverage import evaluate
from quality_lab.connect_visual import ring

def render_onboarding():
    def row(**kw):
        return dict(tenant="demo",synthetic=True,**kw)
    now=datetime(2026,12,26,12,tzinfo=timezone.utc)
    st.subheader("Connect | تهيئة المنشأة")
    st.caption("محاكاة فقط، لا اتصال أو حفظ في سجل الإنتاج")
    from quality_lab.connect_org_profile import profile, reconcile_count, COUNTRIES, SECTORS
    with st.expander("ملف المنشأة",expanded=True):
        name=st.text_input("اسم المنشأة",value="منشأة تجريبية",key="org_name")
        country=st.selectbox("الدولة",COUNTRIES,format_func=lambda k:dict(zip(COUNTRIES,("السعودية","الإمارات","قطر","الكويت","البحرين","عمان")))[k],key="org_country")
        sector=st.selectbox("النشاط",SECTORS,format_func=lambda k:dict(zip(SECTORS,("المطاعم","التجزئة","الضيافة","الصحة","الحكومة","المالية","التجارة الإلكترونية","أخرى")))[k],key="org_sector")
        count=st.number_input("عدد الفروع المتوقع",min_value=1,max_value=100000,value=3,step=1,key="org_count")
    try:
        draft=profile(name,country,sector,count,tenant="demo",roles={"owner"})
    except ValueError:
        draft=None
        st.warning("راجع اسم المنشأة والحقول المطلوبة")
    locations=[row(provider="google",account_id="g",location_id=str(i),name=n,city_id=c)
               for i,(n,c) in enumerate([("العليا","r"),("النرجس","r"),("الروضة","j")],1)]
    staged=stage(locations,tenant="demo",roles={"analyst"})
    existing=[row(id="r1",source_key=("google","g","1"))]
    matches=reconcile(staged,existing,tenant="demo",roles={"owner"})["matches"]
    decisions={}
    for match in matches:
        key=match["source_key"]
        loc=staged[key]
        if st.checkbox(loc["name"]+" | "+("مسجل سابقا" if match["existing_branch_id"] else "جديد"),value=True,key="import_"+key[2]):
            decisions[key]=dict(accept=True,branch_id=match["existing_branch_id"] or "new_"+key[2],city_id=loc["city_id"])
    reviewed=review(staged,decisions,tenant="demo",roles={"owner"},cities={"r","j"})
    st.write(f'مرشحات الفروع المختارة: {len(reviewed["candidates"])}')
    st.caption("اختيار تجريبي وليس اعتماد مالك حقيقي")
    targets=[row(account_id=k,provider=k,capability="read") for k in ("google","instagram","tiktok")]
    policies=[dict(synthetic=True,provider=k,commercial_approved=k!="tiktok",capabilities=["read"]) for k in ("google","instagram","tiktok")]
    grants=[]
    connections=[]
    for target in targets:
        k=target["account_id"]
        if st.checkbox("محاكاة تفويض "+k,value=k=="google",key="grant_"+k):
            grants.append(dict(target,customer_approved=True,capabilities=["read"],expires_at=now+timedelta(days=1)))
        connections.append(row(account_id=k,state="connected",last_sync=now))
    result=evaluate(targets,policies,grants,connections,tenant="demo",roles={"analyst"},as_of=now)
    cov=result["coverage"]
    for col,label,key,color in zip(st.columns(2),("اتصال الحسابات","حداثة المزامنة"),("connected","fresh"),("#39D6BE","#EAB308")):
        col.metric(label,f'{cov[key]} / {cov["total"]}')
        col.markdown(ring(label,cov[key]/cov["total"],color),unsafe_allow_html=True)
    st.table([{"الحساب":k,"حالة التفويض":v} for k,v in result["permissions"].items()])
    st.info("لا يبدأ الرصد الحقيقي من هذه المحاكاة")

    scope_ready=draft is not None and len(reviewed["candidates"])==draft["declared_branch_count"]
    if not scope_ready:
        st.warning("طابق عدد الفروع مع الملف قبل تطبيق نطاق الرصد")
    if st.button("تطبيق نطاق الرصد التجريبي",disabled=not scope_ready):
        from quality_lab.connect_onboarding_scope import build_scope
        cities=[row(id="r",name="الرياض"),row(id="j",name="جدة")]
        accounts=[row(id=k,scope="organization",name=k) for k in ("google","instagram","tiktok")]
        scoped=build_scope(cities,reviewed,accounts,targets,policies,grants,connections,
                           tenant="demo",roles={"analyst"},as_of=now)
        st.session_state["connect_lab_scope"]=scoped
        st.session_state["connect_org_profile"]=draft
        st.session_state.pop("connect_shared_selection",None)
        st.session_state.pop("connect_scope_labels",None)
        for key in list(st.session_state.keys()):
            if key=="geo_city" or key.startswith(("geo_branch_","geo_account_")):
                del st.session_state[key]
        st.success("تم تطبيق النطاق في جلسة الاختبار فقط")
    with st.expander("اختبار الحفظ المؤسسي الموقع"):
        st.caption("قاعدة مؤقتة مستقلة وهوية اصطناعية، لا تستخدم بيانات حقيقية")
        if st.button("اختبار حفظ الملف واسترجاعه",disabled=draft is None,key="signed_profile_test"):
            from quality_lab.core_onboarding_demo import DemoLab,OWNER,TENANT
            lab=DemoLab()
            try:
                from quality_lab.core_onboarding import OPERATOR
                lab.api.create_org(lab.token(OPERATOR),TENANT,draft['name'],OWNER)
                saved=lab.api.save_profile(lab.token(OWNER),TENANT,draft["name"],draft["country"],draft["sector"],draft["declared_branch_count"])
                branches=tuple((v["id"],v["name"]) for v in reviewed["candidates"])
                if branches:
                    lab.api.import_branches(lab.token(OWNER),TENANT,branches)
                    if lab.reopen().import_branches(lab.token(OWNER),TENANT,branches)!=0:
                        raise RuntimeError("branch roundtrip mismatch")
                city_rows=tuple((v["id"],{"r":"الرياض","j":"جدة"}[v["city_id"]]) for v in reviewed["candidates"])
                for branch,city in city_rows:
                    lab.api.set_branch_city(lab.token(OWNER),TENANT,branch,city)
                if sorted(lab.reopen().branch_cities(lab.token(OWNER),TENANT))!=sorted(city_rows):
                    raise RuntimeError("city roundtrip mismatch")
                actual=lab.reopen().structure(lab.token(OWNER),TENANT)["branches"]
                if sorted(actual)!=sorted(branches):
                    raise RuntimeError("unexpected persisted branches")
                st.caption(f"تم اختبار حفظ {len(actual)} من الفروع المختارة دون تكرار")
                if len(branches)!=draft["declared_branch_count"]:
                    st.warning("عدد الفروع المختارة لا يطابق العدد المعلن")
                restored=lab.reopen().read_profile(lab.token(OWNER),TENANT)
                if restored!=saved:
                    raise RuntimeError("profile roundtrip mismatch")
                st.success("نجح الحفظ والاسترجاع بالهوية الموقعة في المختبر")
            finally:
                lab.close()
    with st.expander("اختبار استيراد الشكاوى"):
        st.caption("بيانات شكاوى اصطناعية فقط، تستخدم ملف المنشأة والفروع المختارة في قاعدة مؤقتة")
        candidates=reviewed["candidates"]
        branch_ids=[v["id"] for v in candidates]
        selected_branch=st.selectbox("فرع اختبار الشكاوى",branch_ids,format_func=lambda k:next(v["name"] for v in candidates if v["id"]==k),key="csv_branch") if branch_ids else None
        ready=draft is not None and bool(branch_ids) and len(branch_ids)==draft["declared_branch_count"]
        if not ready:
            st.warning("طابق عدد الفروع المختارة مع الملف قبل اختبار الشكاوى")
        if st.button("اختبار الاستيراد والتحليل",key="signed_csv_test",disabled=not ready):
            from quality_lab.core_onboarding_demo import DemoLab,ANALYST,VIEWER,REVIEWER,OWNER,APPROVER,TENANT,SERVICE,SOURCE,PILOT
            lab=DemoLab()
            try:
                from quality_lab.core_onboarding import OPERATOR
                a=lab.api;t=lab.token
                a.create_org(t(OPERATOR),TENANT,draft["name"],OWNER)
                a.save_profile(t(OWNER),TENANT,draft["name"],draft["country"],draft["sector"],draft["declared_branch_count"])
                a.import_branches(t(OWNER),TENANT,tuple((v["id"],v["name"]) for v in candidates))
                for v in candidates:
                    a.set_branch_city(t(OWNER),TENANT,v["id"],{"r":"الرياض","j":"جدة"}[v["city_id"]])
                a.add_department(t(OWNER),TENANT,selected_branch,"dept-1","قسم العمليات")
                a.add_service(t(OWNER),TENANT,"dept-1",SERVICE,"التوصيل التجريبي")
                for principal,role in ((ANALYST,"analyst"),(APPROVER,"source_approver"),(REVIEWER,"reviewer"),(VIEWER,"viewer")):
                    a.assign(t(OWNER),TENANT,SERVICE,principal,role)
                a.register_source(t(OWNER),TENANT,SERVICE,SOURCE,"support","الدعم التجريبي","synthetic-consent-1")
                lab.start()
                scope=lab.reopen().source_scope(t(VIEWER),TENANT,SERVICE)
                if len(scope)!=1 or scope[0]["branch"]!=selected_branch:
                    raise RuntimeError("source branch mismatch")
                st.caption("فرع الشكاوى المختار: "+next(v["name"] for v in candidates if v["id"]==selected_branch))
                payload=("id,author,text,synthetic\n"+"".join(
                    f"csv-{i},synthetic-author-{i},طلبي ما وصل,true\n" for i in range(5))).encode("utf-8")
                accepted=lab.api.ingest_csv(lab.token(ANALYST),TENANT,SERVICE,PILOT,SOURCE,payload)
                repeated=lab.api.ingest_csv(lab.token(ANALYST),TENANT,SERVICE,PILOT,SOURCE,payload)
                result=lab.api.analyze(lab.token(ANALYST),TENANT,SERVICE,PILOT,"support")
                report=lab.reopen().report(lab.token(VIEWER),TENANT,SERVICE)
                if accepted!=5 or repeated!=0 or result["accepted"]!=5 or not report["alerts"]:
                    raise RuntimeError("synthetic CSV journey mismatch")
                st.metric("الشكاوى المقبولة",accepted)
                st.metric("الشكاوى المكررة المستبعدة",5-repeated)
                st.metric("مرشحات الإنذار للمراجعة",len(report["alerts"]))
                aid=report["alerts"][0][0]
                lab.api.record_action(lab.token(ANALYST),TENANT,SERVICE,aid,"مراجعة الطلبات","synthetic-csv-action")
                lab.api.verify_action(lab.token(REVIEWER),TENANT,SERVICE,aid,5,2,"synthetic-csv-review")
                final=lab.reopen().report(lab.token(VIEWER),TENANT,SERVICE)
                if final["reviewed"]!=1 or not any(a[0]==aid and a[3]=="reviewed" for a in final["alerts"]):
                    raise RuntimeError("synthetic review persistence mismatch")
                restored=lab.restore_snapshot()
                if restored.report(t(VIEWER),TENANT,SERVICE)!=final or restored.source_scope(t(VIEWER),TENANT,SERVICE)!=scope:
                    raise RuntimeError("snapshot recovery mismatch")
                st.caption("استعادة نسخة مختبرية مستقلة: تطابق التقرير ونطاق المصدر")
                st.metric("الإنذارات التي تمت مراجعتها",final["reviewed"])
                st.caption("الأعداد قبل وبعد الإجراء افتراضية وليست قياس أثر فعلي أو إثبات سببي")
                st.success("نجح اختبار الاستيراد والتحليل المختبري")
            finally:
                lab.close()
    applied=st.session_state.get("connect_lab_scope")
    if applied is not None:
        from quality_lab.connect_intake_readiness import readiness
        from quality_lab.connect_coverage import summarize
        coverage=summarize([dict(c,channel=c["account_id"]) for c in applied["connections"]],tenant="demo",roles={"analyst"},as_of=now)
        gate=readiness(applied["registry"],coverage,tenant="demo",roles={"analyst"})
        st.subheader("مراجعة جاهزية البيانات")
        saved=st.session_state.get("connect_org_profile")
        if saved is not None:
            comparison=reconcile_count(saved,applied["registry"])
            if not comparison["match"]:
                st.warning(f'عدد الفروع المعلن {comparison["declared"]} والمسجل {comparison["registered"]} — راجع الفرق')
            st.caption("هوية المنشأة غير متحققة خارجيا")
            from quality_lab.first_tenant_journey import review_journey
            journey=review_journey(saved,applied["registry"],coverage,tenant="demo",roles={"analyst"})
            st.session_state["connect_journey_gate"]=journey
            if journey["recommendation_mode"]=="withheld":
                st.warning("التوصية غير متاحة حتى استكمال مراجعة جودة المدخلات")
        labels={"no_branches":"أضف فرعا","no_accounts":"حدد مصادر البيانات","missing_branch_name":"أكمل أسماء الفروع","incomplete_connection":"أكمل تفويض الحسابات","stale_connection":"حدّث مزامنة الحسابات"}
        for issue in gate["issues"]:
            st.warning(labels[issue])
        if not gate["issues"]:
            st.success("اجتازت البيانات فحص الجاهزية المختبري")
        st.caption("فحص النطاق المطبق فقط، لا اعتماد لصحة البيانات الفعلية أو القرار")
