"""Isolated visual showcase. Synthetic examples only; no production access."""
import streamlit as st
from quality_lab.competitive_lead_time import replay_snapshots, compare, replay_cases

SECTIONS = ("نظرة عامة","تهيئة المنشأة","الرصد الجغرافي","مركز الإنذار","التحليل والأثر","المعالجة","التحقق والجودة","التقارير","إدارة المنشأة","الاشتراكات")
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
    if section=="التحقق والجودة" and st.checkbox("تعديل نطاق الرصد هنا",key="impact_edit_scope"):
        with st.expander("تغيير نطاق الرصد",expanded=True):
            from quality_lab.connect_location_preview import render_locations
            render_locations(controls_only=True)
    selected_scope=st.session_state.get("connect_shared_selection")
    if selected_scope is not None:
        labels=st.session_state.get("connect_scope_labels",{})
        st.caption("سياق الرصد المحفوظ | المدينة: "+labels.get("city",str(selected_scope["city"] or "الكل"))+" | الفرع: "+labels.get("branch",str(selected_scope["branch"] or "الكل"))+" | الحساب: "+labels.get("account",str(selected_scope["account"] or "الكل")))
        if section not in ("الرصد الجغرافي","التحقق والجودة"):
            st.caption("هذا القسم لا يطبق المرشح المشترك بعد")
        def clear_scope():
            st.session_state.pop("connect_shared_selection",None)
            st.session_state.pop("connect_scope_labels",None)
            st.session_state.pop("impact_edit_scope",None)
            for key in list(st.session_state.keys()):
                if key=="geo_city" or key.startswith(("geo_branch_","geo_account_")):
                    del st.session_state[key]
        st.button("الانتقال إلى جميع النطاقات",key="clear_shared_scope",on_click=clear_scope)
    st.divider()
    journey=st.session_state.get("connect_journey_gate")
    if journey is not None and journey["recommendation_mode"]=="withheld" and section in ("التحليل والأثر","المعالجة","التقارير"):
        st.warning("مخرجات التوصية محجوبة: استكمل مراجعة جودة المدخلات في تهيئة المنشأة")
        return
    if section=="نظرة عامة":
        st.subheader("استباق Pulse | القرار أولا")
        st.caption("بيانات ومسؤوليات افتراضية، لا اتصال بمنشأة حقيقية")
        cases = {
            "التوصيل": ("الرياض","العمليات","مدير العمليات",2000,54,8,[8,9,11,14,20,24,27],"تراكم الطلبات فرضية تحتاج تحققاً","مراجعة الطاقة التشغيلية"),
            "خدمة العملاء": ("جدة","مركز الاتصال","مدير خدمة العملاء",1500,24,10,[10,9,11,12,14,15,16],"ارتفاع الانتظار فرضية تحتاج تحققاً","مراجعة توزيع الموظفين"),
            "الفوترة": ("الدمام","المالية",None,1000,7,6,[6,7,5,6,7,6,7],"أدلة غير كافية لتحديد السبب","جمع أدلة وتعيين مسؤول"),
        }
        selected = st.selectbox("اختر الإشارة", tuple(cases), key="pulse_selection")
        branch, unit, owner, n, count, baseline, trend, reason, action = cases[selected]
        rate = 1000 * count / n
        st.subheader(f"{selected} | {branch}")
        for col,label,value in zip(st.columns(3),("المعدل لكل ألف","المعدل المرجعي","الشكاوى"),(f"{rate:g}",str(baseline),str(count))):
            col.metric(label,value)
        st.line_chart({"المعدل":trend,"المرجع":[baseline]*len(trend)})
        st.write(f"الفرع: {branch} | القسم: {unit}")
        st.write(f"المسؤول: {owner or 'غير معين'}")
        st.write(f"السبب المحتمل: {reason}")
        st.write(f"الإجراء: {action}")
        st.caption(f"حجم المعاملات: {n} | لقطة اصطناعية واحدة")
    elif section=="تهيئة المنشأة":
        from quality_lab.connect_onboarding_preview import render_onboarding
        render_onboarding()
    elif section=="الرصد الجغرافي":
        from quality_lab.connect_location_preview import render_locations
        render_locations()
    elif section=="مركز الإنذار":
        st.subheader("مختبر السبق الزمني")
        st.caption("سيناريو اصطناعي ثابت، ليس أداء العملاء أو المحرك المنشور")
        rows=[("a",30,35,150,4),("a",40,45,200,10),
              ("b",45,50,150,4),("x",20,20,2000,10),("sparse",25,25,10,3)]
        replay=replay_snapshots(rows,start=0,end=100)
        result=compare([("a",50),("b",65)],replay["candidate"],replay["baseline"],0,100,20)
        for col,key,label in zip(st.columns(2),("candidate","baseline"),("سياسة المعدل التجريبية","خط الأساس العددي")):
            m=result[key]
            col.metric(label, f'{m["early_detected"]} / {m["eligible_events"]}')
            col.write(f'وسيط السبق: {m["median_lead_seconds"]} ثانية')
            col.write(f'إنذارات خاطئة: {m["false_event_alerts"]}')
        st.info(f'لقطات امتناع لقلة المعاملات: {replay["abstentions"]}')
        st.table([{"الحالة":k,"وقت الرصد":o,"وقت توفر البيانات":a,"المعاملات":n,"الشكاوى":c} for k,o,a,n,c in rows])
        st.markdown("#### مصفوفة السيناريوهات")
        labels={"gradual":"تصاعد تدريجي","sudden":"تصاعد مفاجئ","volume_growth":"زيادة المعاملات","sparse":"قلة البيانات","false_rate_signal":"إشارة معدل خاطئة","late_availability":"تأخر البيانات","seasonal_proxy":"زيادة حجم دورية افتراضية"}
        st.table([{"السيناريو":labels[name],"استباق: اكتشاف مبكر":v["metrics"]["candidate"]["early_detected"],"خط الأساس: اكتشاف مبكر":v["metrics"]["baseline"]["early_detected"],"استباق: إنذارات خاطئة":v["metrics"]["candidate"]["false_event_alerts"],"خط الأساس: إنذارات خاطئة":v["metrics"]["baseline"]["false_event_alerts"],"امتناع":v["abstentions"]} for name,v in replay_cases().items()])
        st.warning("حدود تجريبية غير معايرة. لا إثبات تفوق أو اعتماد نشر.")
        with st.expander("Adaptive | مقارنة السياسات وحالات الفشل"):
            from quality_lab.adaptive_policy_benchmark import benchmark, failure_cases
            labels = {"count":"العدد الثابت","rate":"المعدل","adaptive":"التكيف والتأكيد"}
            metrics = benchmark()["metrics"]
            st.dataframe([{"السياسة":labels[k],"اكتشاف مبكر":v["early_detected"],
                           "إنذارات خاطئة":v["false_event_alerts"],"وسيط السبق":v["median_lead_seconds"]}
                          for k,v in metrics.items()], hide_index=True)
            names = {"sudden_noncritical":"أزمة مفاجئة","sparse_real_crisis":"أزمة قليلة البيانات",
                     "seasonal_reference_mismatch":"مرجع موسمي غير ملائم","late_data":"بيانات متأخرة"}
            st.dataframe([{"الحالة":names[k],"حالات فائتة":v["missed"],
                           "إنذارات خاطئة":v["false_event_alerts"],"متأخر أو خارج النافذة":v["late_or_outside"]}
                          for k,v in failure_cases().items()], hide_index=True)
            st.caption("حسابات المحرك المختبري على بيانات اصطناعية، لا نتائج عملاء أو إثبات تفوق.")
    elif section=="التحقق والجودة":
        from quality_lab.connect_impact_preview import render_impact
        render_impact()
    elif section=="إدارة المنشأة":
        from datetime import datetime, timezone, timedelta
        from quality_lab.connect_coverage import summarize
        st.subheader("تغطية قنوات المنشأة | Connect")
        st.caption("حسابات افتراضية فقط، لا تفويض أو اتصال فعلي")
        now=datetime(2026,12,26,12,tzinfo=timezone.utc)
        rows=[dict(tenant="demo",synthetic=True,channel=c,state=s,last_sync=now-timedelta(hours=h) if h is not None else None)
              for c,s,h in [("Google Business","connected",2),("Instagram","connected",4),
                            ("WhatsApp Business","connected",30),("TikTok","pending",None),
                            ("X","disconnected",None)]]
        result=summarize(rows,tenant="demo",roles={"analyst"},as_of=now)
        a,b=st.columns(2)
        a.metric("القنوات المتصلة",f'{result["connected"]} / {result["total"]}')
        b.metric("القنوات حديثة المزامنة",f'{result["fresh"]} / {result["total"]}')
        from quality_lab.connect_visual import ring
        a.markdown(ring("القنوات المتصلة",result["connected_fraction"],"#39D6BE"),unsafe_allow_html=True)
        b.markdown(ring("حداثة المزامنة",result["fresh_fraction"],"#EAB308"),unsafe_allow_html=True)
        st.progress(result["fresh_fraction"])
        labels={"connected":"متصل","pending":"بانتظار الصلاحية","disconnected":"غير متصل"}
        st.table([{"القناة":d["channel"],"الاتصال":labels[d["state"]],
                   "المزامنة":"حديثة" if d["fresh"] else "متأخرة" if d["state"]=="connected" else "غير متاحة"}
                  for d in result["details"]])
        st.warning("التغطية تخص القنوات المحددة فقط، ولا تقيس نسبة آراء العملاء. حد الحداثة 24 ساعة افتراضي.")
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
