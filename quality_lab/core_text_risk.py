"""Opt-in synthetic text-to-risk review, never a verified incident or forecast.

Exact tenant/service/channel only. Text classification is conservative, and
upstream labels/urgency/claimed verification never influence this route.
Author tokens are not proof of independent people. No automatic escalation.
"""
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from itertools import islice

from quality_lab.core_alert_review import review_escalation, MAX_ROWS
from quality_lab.core_dialect_v3 import inspect_dialect_v3
from quality_lab.core_duplicate_review import RULES
from quality_lab.core_intake import deduplicate
from quality_lab.core_nlp import analyze
from quality_lab.service_quality import Scope
from qeu_monitoring import parse_stamp, patterns

POLICY = "text-risk-review-lab-v1"
CHANNELS = frozenset({"support", "portal", "survey", "qr", "x", "tiktok"})
# Requests are not defects. The dialect vocabulary is versioned upstream.
ISSUES = frozenset(RULES) - {"cancellation_request"}


def _token(value):
    return (isinstance(value, str) and 0 < len(value) <= 200
            and value == value.strip())


def validate_scope(scope, tenant, roles):
    if (not isinstance(scope, Scope) or scope.tenant != tenant
            or not isinstance(roles, (set, frozenset)) or "analyst" not in roles):
        raise PermissionError("text risk scope denied")
    if not all(_token(value) for value in (scope.tenant, scope.service, scope.channel)):
        raise ValueError("invalid scope")
    if scope.channel not in CHANNELS:
        raise ValueError("unsupported complaint channel")


def _classify(text):
    sentiment = analyze(text)
    hint = inspect_dialect_v3(text)
    if hint["status"] != "review_hint":
        return None, "issue_abstained"
    if hint["issue"] not in ISSUES:
        return None, "not_supported_defect"
    if hint["signals"]:
        return None, "ambiguous_language"
    if sentiment != {"sentiment": "negative", "status": "rule_only"}:
        return None, "negative_sentiment_not_established"
    return hint["issue"], "text_review_candidate"


def review_text_risk(rows, scope, now, *, tenant, roles, ledger_rows=None, weekly_end=None):
    """24-hour review and optional existing two-week exposure gate.

    Preserve each admitted complaint as a record, including abstentions, for
    reconciliation. Never blend the 24-hour counts with transaction rates.
    An explicit weekly end and ledger are jointly required. Invalid exact-scope
    timestamps/IDs or conflicting source records block; foreign rows ignored.
    """
    validate_scope(scope, tenant, roles)
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError("aware time required")
    now = now.astimezone(timezone.utc)
    if (ledger_rows is None) != (weekly_end is None):
        raise ValueError("weekly end and ledger required together")
    if weekly_end is not None and (type(weekly_end) is not date or weekly_end > now.date()):
        raise ValueError("weekly end must be a completed UTC day boundary")

    base = dict(policy=POLICY, synthetic=True, review_only=True,
                human_verified=False, forecast=False, auto_alert=False,
                auto_escalation=False, status="blocked", blocked_reason=None,
                daily=None, weekly=None)
    admitted = list(islice(rows, MAX_ROWS+1))
    if len(admitted) > MAX_ROWS:
        raise ValueError("lab input bound exceeded")
    scoped = [r for r in admitted if isinstance(r, dict)
              and r.get("scope") == scope and r.get("tenant") == tenant
              and r.get("is_test") is True and r.get("kind") == "complaint"
              and r.get("source_type") == scope.channel]
    if any(not _token(r.get("source_id")) for r in scoped):
        return dict(base, blocked_reason="invalid_source_id")
    intake = deduplicate(scoped, tenant)
    if intake["conflicts"]:
        return dict(base, blocked_reason="conflicting_source_ids")

    daily_start = now-timedelta(hours=24)
    weekly_start = weekly_end-timedelta(days=14) if weekly_end is not None else None
    projected = []
    daily_projected = []
    daily_reasons = Counter()
    future = 0
    for row in intake["rows"]:
        try:
            stamp = parse_stamp(row.get("published_at")).astimezone(timezone.utc)
        except (ValueError, TypeError, OverflowError):
            return dict(base, blocked_reason="invalid_scoped_timestamp")
        if stamp > now:
            future += 1
            continue
        in_daily = daily_start <= stamp <= now
        in_weekly = weekly_end is not None and weekly_start <= stamp.date() < weekly_end
        if not (in_daily or in_weekly):
            continue
        category, reason = _classify(row.get("text"))
        author = row.get("author_token")
        # Unknown or malformed author never counts as distinct. Keep the record
        # for weekly ledger reconciliation and the existing token completeness gate.
        author = author if _token(author) else None
        projected_row = dict(scope=scope, tenant=tenant, is_test=True, kind="complaint",
                             source_type=scope.channel, source_id=row["source_id"],
                             category=category, sentiment="negative" if category else None,
                             author_token=author, published_at=stamp.isoformat())
        projected.append(projected_row)
        if in_daily:
            daily_reasons[reason] += 1
            daily_projected.append(projected_row)

    daily_patterns = patterns(daily_projected, now)
    daily = dict(window_hours=24, scoped_records=len(daily_projected),
                 text_candidates=daily_reasons["text_review_candidate"],
                 abstained=len(daily_projected)-daily_reasons["text_review_candidate"],
                 reasons=dict(sorted(daily_reasons.items())),
                 candidate_records_without_valid_token=sum(
                     r["category"] is not None and r["author_token"] is None
                     for r in daily_projected),
                 review_candidates=[dict(issue=issue, distinct_author_tokens=count,
                                         review_tier=tier, status="pending_human_review")
                                    for issue, count, tier in daily_patterns])
    weekly = None
    if weekly_end is not None:
        weekly = review_escalation(ledger_rows, projected, scope, weekly_end, now.date(),
                                   tenant=tenant, roles=roles, categories=ISSUES)
    return dict(base, status="review_only", scoped_exact_duplicates=intake["duplicates"],
                future_scoped_records=future, daily=daily, weekly=weekly)
