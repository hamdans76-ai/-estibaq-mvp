"""Standalone Streamlit lab preview, synthetic data only."""
from quality_lab.core_pilot_demo import SECTORS, SCENARIOS, FIELD_GATES, scenario

PERIOD_STATES = {
    "period_not_completed":"الفترة لم تكتمل",
    "incomplete_coverage":"القياس محجوب لنقص البيانات",
    "descriptive_only":"القياس الوصفي متاح",
}
STRATA = {"standard":"المسار المعتاد", "assisted":"المسار المساعد"}


def pct(value):
    return "غير متاح" if value is None else f"{value:.2f}%"


def pp(value):
    return "غير متاح" if value is None else f"{value:.2f} نقطة مئوية"


def interval(value):
    return "غير متاح" if value is None else f"{value[0]:.2f}% – {value[1]:.2f}%"


def render_period(st, title, period):
    st.subheader(title)
    st.caption(f"{period['start']} إلى {period['end']} (النهاية غير مشمولة)")
    st.write(PERIOD_STATES[period["status"]])
    if "complete_days" in period:
        st.write(f"أيام التغطية المكتملة: {period['complete_days']}/28")
        st.write(f"خلايا الاستبيان المفقودة: {period['missing_survey_cells']}")
        st.write(f"أيام رضا العملاء المفقودة: {period['missing_csat_days']}")
    quality=period.get("quality")
    if quality is not None:
        score=quality["score"]
        st.write("ESQI: "+("غير متاح" if score is None else f"{score:.2f}"))
    s=period["survey"]
    if s is None:
        st.info("مؤشرات الاستجابة والرضا: غير متاحة")
        return
    for label,value in (
        ("المعاملات المؤهلة",s["eligible"]),
        ("الدعوات",s["invited"]),
        ("الاستجابات الصالحة",s["valid"]),
        ("الاستجابة من المؤهلين",pct(s["response_pct_of_eligible"])),
        ("الاستجابة من المدعوين",pct(s["response_pct_of_invited"])),
        ("الرضا لدى المستجيبين",pct(s["respondent_favourable_pct"])),
        ("فاصل ويلسون الشرطي 95%",interval(s["respondent_wilson95_pct"])),
        ("حدود رضا المؤهلين مع عدم الاستجابة",interval(s["eligible_favourable_identification_bounds_pct"])),
        ("فجوة الاستجابة بين المسارين",pp(period["response_gap_pp"])),
    ):
        st.write(f"{label}: {value}")
    if not period["all_strata_floor_met"]:
        st.info("عينة أحد المسارين لا تبلغ حد 30 استجابة؛ المقارنة المعيارية محجوبة")
    with st.expander("تفصيل المسارين"):
        for code,m in period["strata"].items():
            st.write(f"{STRATA[code]}: {m['valid']}/{m['eligible']} | {pct(m['response_pct_of_eligible'])}")


def render(st):
    st.set_page_config(page_title="استباق | تجربة مؤسسية",layout="centered")
    st.markdown('<style>[data-testid="stAppViewContainer"]{direction:rtl;text-align:right}</style>',
                unsafe_allow_html=True)
    st.title("استباق | التجربة المؤسسية")
    st.warning("مختبر اصطناعي فقط — لا اتصال بالمنشآت أو بيانات العملاء")
    sector_label=st.selectbox("القطاع التجريبي",[value[0] for value in SECTORS.values()])
    state_label=st.selectbox("حالة الاختبار",list(SCENARIOS.values()),index=1)
    sector=next(key for key,value in SECTORS.items() if value[0]==sector_label)
    state=next(key for key,value in SCENARIOS.items() if value==state_label)
    st.caption(f"{SECTORS[sector][1]} | 28 يومًا + 28 يومًا")
    result=scenario(sector,state)
    if result["status"]=="denied":
        st.error("الوصول محظور: صلاحية المحلل مطلوبة")
    elif result["status"]=="inconsistent":
        st.error("القياس محظور: تعارض المقامات")
    else:
        r=result["report"]
        if r["status"]!="descriptive_only":
            st.info("المقارنة النهائية غير متاحة")
        render_period(st,"الفترة الأولى",r["before"])
        render_period(st,"الفترة الثانية",r["after"])
        st.subheader("مقارنة الفترتين")
        for label,key in [
            ("تغير الاستجابة من المؤهلين","response_delta_pp"),
            ("تغير الرضا لدى المستجيبين","respondent_favourable_delta_pp"),
            ("التغير بعد تثبيت مزيج المعاملات","baseline_mix_standardized_delta_pp"),
        ]:
            st.write(f"{label}: {pp(r[key])}")
        exposure=r["exposure_comparison"]
        if exposure and exposure["status"]=="descriptive_review_only":
            a,b=exposure["before"]["rate_per_1000"],exposure["after"]["rate_per_1000"]
            st.write(f"معدل الشكاوى لكل 1000 معاملة: {a:.2f} ثم {b:.2f}")
        else:
            st.write("معدل الشكاوى: المقارنة غير متاحة")
        st.caption("فاصل ويلسون مشروط بافتراضات العينة؛ لا يثبت تمثيل المجتمع أو أثرًا سببيًا.")
        st.caption("تثبيت المزيج لا يعالج انحياز عدم الاستجابة داخل المسارات.")
    st.subheader("شروط الانتقال للتجربة الميدانية")
    for label,status in FIELD_GATES:
        st.write(f"{label}: {status}")
    st.warning("الجاهزية الميدانية والاعتماد النهائي غير معتمدين")


if __name__=="__main__":
    import streamlit as st
    render(st)
