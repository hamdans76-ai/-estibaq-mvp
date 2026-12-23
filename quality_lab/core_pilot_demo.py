"""Fabricated Stage H scenarios; no real tenant, upload, storage or network."""
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from secrets import token_bytes

from quality_lab.core_coverage_ledger import DailyEvidence, MetricEvidence, DEFINITIONS
from quality_lab.core_pilot import DAYS, PilotPlan, SurveyDay
from quality_lab.core_membership import Membership
from quality_lab.core_pilot_access import PilotEntry, PilotGrant, PilotBatch, plan_binding, run_pilot_authorized
from quality_lab.service_quality import Scope

SECTORS = {
    "retail": ("التجزئة", "خدمة التوصيل", Scope("pilot-demo-retail","delivery","support")),
    "government": ("القطاع الحكومي", "خدمة المواعيد", Scope("pilot-demo-government","appointments","portal")),
}
SCENARIOS = {
    "complete": "تغطية مكتملة",
    "missing_coverage": "يوم تغطية مفقود",
    "missing_survey": "خلية استبيان مفقودة",
    "open_period": "الفترة الثانية قيد الجمع",
    "zero_response": "لا استجابات صالحة",
    "inconsistent": "تعارض في المقامات",
    "denied": "صلاحية العرض غير كافية",
}
# Deliberately not controls that can be ticked to certify field readiness.
FIELD_GATES = (
    ("تفويض المنشأة ونطاق الخدمة", "يتطلب موافقة مستقلة"),
    ("مصدر المقامات وحدود مجتمع القياس", "يتطلب تحققًا ميدانيًا"),
    ("منع تكرار الدعوات والإجابات والتحقق من الحقوق", "يتطلب تحققًا ميدانيًا"),
    ("الخصوصية وعزل بيانات المنشآت وهوية المستخدم", "يتطلب اعتمادًا مؤسسيًا"),
    ("كفاية العينة والانحياز وحجم الأثر", "يتطلب تصميم تقييم مستقل"),
    ("شروط اعتماد المرحلة السادسة", "لم يثبت اكتمالها"),
    ("قرار التشغيل الميداني", "لم يصدر"),
)


def fixture(sector):
    """56 daily records and 112 stratum aggregates; counts change by fixed mix."""
    _, _, scope = SECTORS[sector]
    plan = PilotPlan(scope, date(2026, 1, 1), ("standard","assisted"))
    end = plan.start + timedelta(days=2*DAYS)
    coverage, survey = [], []
    for index in range(2*DAYS):
        day = plan.start+timedelta(days=index)
        a,b = (80,20) if index < DAYS else (20,80)
        x = SurveyDay(scope,day,"standard",a,a,a//2,a*2//5,"synthetic-a")
        y = SurveyDay(scope,day,"assisted",b,b,b//4,b//20,"synthetic-b")
        survey.extend((x,y))
        counts = tuple(MetricEvidence(k, x.favourable+y.favourable if k=="csat" else 80,
                                  x.valid+y.valid if k=="csat" else 100,
                                  definition,"synthetic-metric")
                       for k,definition in DEFINITIONS.items())
        coverage.append(DailyEvidence(scope,day,"complete","synthetic-cover",counts,
                                      100,2,"synthetic-exposure","synthetic-complaints"))
    return plan, coverage, survey, end


def scenario(sector, state):
    if sector not in SECTORS or state not in SCENARIOS:
        raise ValueError("unknown synthetic scenario")
    plan, coverage, survey, as_of = fixture(sector)
    roles = {"analyst"}
    if state=="missing_coverage":
        coverage.pop()
    elif state=="missing_survey":
        survey.pop()
    elif state=="open_period":
        coverage, survey = coverage[:30], survey[:60]
        as_of = plan.start+timedelta(days=30)
    elif state=="zero_response":
        survey = [replace(r,valid=0,favourable=0) for r in survey]
        coverage = [replace(r,metrics=tuple(replace(m,eligible=0,favourable=0)
                                            if m.metric=="csat" else m for m in r.metrics))
                    for r in coverage]
    elif state=="inconsistent":
        coverage[-1] = replace(coverage[-1],transactions=101)
    elif state=="denied":
        roles = {"viewer"}
    # The preview creates only fictional, server-owned identity and grants.
    # No UI identity, token, password or real authorization is asserted.
    now=datetime.combine(as_of,datetime.min.time(),timezone.utc)
    principal="synthetic-analyst"
    entry=PilotEntry("demo-"+sector,1,plan)
    member=Membership(principal,plan.scope.tenant,frozenset(roles),now+timedelta(hours=1))
    grant=PilotGrant(principal,entry.pilot_id,plan_binding(entry),
                     now-timedelta(hours=1),now+timedelta(hours=1))
    audit_events=[]
    def read_aggregates(selected):
        if selected!=entry:
            raise ValueError("unexpected demo scope")
        return PilotBatch(tuple(coverage),tuple(survey))
    try:
        report=run_pilot_authorized(principal,entry.pilot_id,now,
                   memberships=[member],registry=[entry],grants=[grant],
                   read_aggregates=read_aggregates,audit_sink=audit_events.append,
                   audit_key=token_bytes(32))
    except PermissionError:
        # Never include aggregate data, raw exceptions, or scope IDs for denied access.
        return {"status":"denied","report":None}
    except RuntimeError:
        # A known contradictory fixture is a blocked demonstration, not a report.
        if state!="inconsistent":
            raise
        return {"status":"inconsistent","report":None}
    return {"status":report["status"],"report":report}
