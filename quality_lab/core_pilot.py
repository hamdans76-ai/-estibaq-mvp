"""Stage H: offline, synthetic one-service pilot measurement; no live authorization.

All counts are transaction-level aggregates. The caller must authenticate tenant
and roles, verify source truth and enforce one eligible invitation/response per
transaction. This module does not establish those claims or causal effects.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from math import sqrt
import re

from quality_lab.core_coverage_ledger import DailyEvidence, summarize
from quality_lab.core_exposure_compare import compare_exposure
from quality_lab.service_quality import Scope

DAYS = 28
MIN_RESPONSES = 30  # exploratory reporting floor, not a power calculation
MAX_COUNT = 10**9
Z95 = 1.959963984540054
DEFINITION = "one eligible transaction; at most one invitation and valid response"
STRATUM = re.compile(r"[a-z][a-z0-9_]{0,31}\Z")


@dataclass(frozen=True)
class PilotPlan:
    scope: Scope
    start: date
    strata: tuple[str, ...]
    synthetic: bool = True


@dataclass(frozen=True)
class SurveyDay:
    scope: Scope
    day: date
    stratum: str
    eligible: int
    invited: int
    valid: int
    favourable: int
    evidence_ref: str
    definition: str = DEFINITION
    synthetic: bool = True


def _ref(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 200


def _ratio(a, b):
    return round(100 * a / b, 2) if b else None


def _wilson(a, n):
    """Conditional binomial interval; not a population/causal confidence claim."""
    p = a / n
    den = 1 + Z95**2 / n
    centre = (p + Z95**2 / (2*n)) / den
    margin = Z95 * sqrt(p*(1-p)/n + Z95**2/(4*n*n)) / den
    return [round(100*max(0, centre-margin), 2),
            round(100*min(1, centre+margin), 2)]


def _survey_stats(counts):
    e, i, v, f = counts
    return dict(eligible=e, invited=i, valid=v, favourable=f,
                invitation_pct=_ratio(i, e), response_pct_of_invited=_ratio(v, i),
                response_pct_of_eligible=_ratio(v, e), respondent_favourable_pct=_ratio(f, v),
                respondent_wilson95_pct=_wilson(f, v) if v >= MIN_RESPONSES else None,
                eligible_favourable_identification_bounds_pct=(
                    [_ratio(f, e), _ratio(f+e-v, e)] if e else None),
                reporting_floor_met=v >= MIN_RESPONSES)


def _sum(rows):
    return tuple(sum(getattr(r, key) for r in rows)
                 for key in ("eligible", "invited", "valid", "favourable"))


def _period(plan, start, end, as_of, coverage, survey, *, tenant, roles):
    if end > as_of:
        return dict(status="period_not_completed", start=start.isoformat(), end=end.isoformat(),
                    survey=None, strata=None, quality=None, exposure=None)
    ledger = summarize(coverage, plan.scope, start, end, as_of, tenant=tenant, roles=roles)
    daily = {r.day:r for r in coverage if start <= r.day < end}
    rows = { (r.day, r.stratum):r for r in survey if start <= r.day < end }
    missing = [(start+timedelta(days=i), s) for i in range(DAYS) for s in plan.strata
               if (start+timedelta(days=i), s) not in rows]
    out = dict(status="incomplete_coverage", start=start.isoformat(), end=end.isoformat(),
               complete_days=ledger["complete_days"], missing_survey_cells=len(missing),
               missing_csat_days=0, survey=None, strata=None, quality=ledger["quality"],
               exposure=ledger)
    # Reconcile available complete days even if another stratum/day is absent.
    missing_csat = 0
    for i in range(DAYS):
        day = start+timedelta(days=i)
        c = daily.get(day)
        if c is None or c.status != "complete":
            continue
        day_rows = [rows.get((day, s)) for s in plan.strata]
        if any(r is None for r in day_rows):
            continue
        e, _, v, f = _sum(day_rows)
        if c.transactions is not None and e != c.transactions:
            raise ValueError("survey eligibility must reconcile with transaction count")
        csat = next((m for m in c.metrics if m.metric == "csat"), None)
        if csat is None:
            missing_csat += 1
        elif (f, v) != (csat.favourable, csat.eligible):
            raise ValueError("survey valid/favourable counts must reconcile with CSAT")
    out["missing_csat_days"] = missing_csat
    if not ledger["exposure_complete"] or missing or missing_csat:
        return out
    all_rows = list(rows.values())
    stats = _survey_stats(_sum(all_rows))
    strata = {s:_survey_stats(_sum([r for r in all_rows if r.stratum == s]))
              for s in plan.strata}
    response_rates = [m["response_pct_of_eligible"] for m in strata.values()
                      if m["eligible"]]
    gap = round(max(response_rates)-min(response_rates), 2) if len(response_rates) >= 2 else None
    return dict(out, status="descriptive_only", survey=stats, strata=strata,
                response_gap_pp=gap, all_strata_floor_met=all(
                    m["reporting_floor_met"] for m in strata.values()))


def evaluate_pilot(plan, coverage, survey, as_of, *, tenant, roles):
    """Compare adjacent fixed 28-day periods; aggregate output, never approval."""
    if (not isinstance(plan, PilotPlan) or not isinstance(plan.scope, Scope)
            or plan.scope.tenant != tenant or not isinstance(roles, (set, frozenset))
            or "analyst" not in roles):
        raise PermissionError("scope denied")
    if (plan.synthetic is not True or not all(_ref(v) for v in
            (plan.scope.tenant, plan.scope.service, plan.scope.channel))
            or type(plan.start) is not date or type(as_of) is not date
            or not isinstance(plan.strata, tuple) or not 2 <= len(plan.strata) <= 20
            or any(not isinstance(s, str) or not STRATUM.fullmatch(s) for s in plan.strata)
            or len(set(plan.strata)) != len(plan.strata)):
        raise ValueError("invalid synthetic plan")
    midpoint = plan.start+timedelta(days=DAYS)
    end = midpoint+timedelta(days=DAYS)
    if as_of < plan.start:
        raise ValueError("as_of before plan")
    covered = []
    surveyed = []
    seen_days, seen_cells = set(), set()
    for row in coverage:
        if not isinstance(row, DailyEvidence):
            raise ValueError("invalid coverage row")
        if row.scope != plan.scope:
            continue
        if type(row.day) is not date:
            raise ValueError("invalid coverage date")
        if not plan.start <= row.day < end:
            continue
        if row.day >= as_of or row.synthetic is not True or row.day in seen_days:
            raise ValueError("future, non-synthetic or duplicate coverage")
        seen_days.add(row.day)
        covered.append(row)
    for row in survey:
        if not isinstance(row, SurveyDay):
            raise ValueError("invalid survey row")
        if row.scope != plan.scope:
            continue
        if type(row.day) is not date:
            raise ValueError("invalid survey date")
        if not plan.start <= row.day < end:
            continue
        if (row.day >= as_of or row.synthetic is not True or row.definition != DEFINITION
                or not isinstance(row.stratum, str) or row.stratum not in plan.strata
                or not _ref(row.evidence_ref)
                or any(type(v) is not int or not 0 <= v <= MAX_COUNT for v in
                       (row.eligible,row.invited,row.valid,row.favourable))
                or not row.favourable <= row.valid <= row.invited <= row.eligible):
            raise ValueError("invalid survey aggregate")
        cell = (row.day, row.stratum)
        if cell in seen_cells:
            raise ValueError("duplicate survey cell")
        seen_cells.add(cell)
        surveyed.append(row)
    # Validate observed daily coverage even while its 28-day period is open.
    if covered:
        summarize(covered, plan.scope, plan.start, min(end, as_of), as_of,
                  tenant=tenant, roles=roles)
    a = _period(plan, plan.start, midpoint, as_of, covered, surveyed, tenant=tenant, roles=roles)
    b = _period(plan, midpoint, end, as_of, covered, surveyed, tenant=tenant, roles=roles)
    exposure = (compare_exposure(a["exposure"],b["exposure"],tenant=tenant,roles=roles)
                if a["exposure"] is not None and b["exposure"] is not None else None)
    # Do not return snapshots or source references, only aggregate diagnostics.
    a.pop("exposure")
    b.pop("exposure")
    result = dict(synthetic=True, status="incomplete_or_pending", before=a, after=b,
                  exposure_comparison=exposure, response_delta_pp=None,
                  respondent_favourable_delta_pp=None, baseline_mix_standardized_delta_pp=None,
                  representativeness_established=False, causality_established=False,
                  human_review_established=False, auto_alert=False, approved=False)
    if a["survey"] is None or b["survey"] is None:
        return result
    result["status"] = "descriptive_only"
    x, y = a["survey"], b["survey"]
    if x["eligible"] and y["eligible"]:
        result["response_delta_pp"] = round(100*(y["valid"]/y["eligible"]-
                                                    x["valid"]/x["eligible"]), 2)
    if x["reporting_floor_met"] and y["reporting_floor_met"]:
        result["respondent_favourable_delta_pp"] = round(100*(y["favourable"]/y["valid"]-
                                                                  x["favourable"]/x["valid"]), 2)
    # Hold baseline eligible-transaction mix fixed, but only among respondents
    # inside each stratum. This does not correct selection/nonresponse bias.
    if x["eligible"] and a["all_strata_floor_met"] and b["all_strata_floor_met"]:
        result["baseline_mix_standardized_delta_pp"] = round(100*sum(
            a["strata"][s]["eligible"]/x["eligible"] *
            (b["strata"][s]["favourable"]/b["strata"][s]["valid"]-
             a["strata"][s]["favourable"]/a["strata"][s]["valid"])
            for s in plan.strata), 2)
    return result
