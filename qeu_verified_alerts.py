"""Fail-closed Qeu customer-signal adapter; never sends external notifications.

The ingest operator remains responsible for authenticating source IDs, author
independence, evidence status and complete coverage. Exact normalized cause
grouping is deliberately conservative; not a validated semantic classifier.
"""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import unicodedata
from urllib.parse import urlsplit

OFFICIAL_SOURCES = frozenset({"ministry_commerce", "sfda", "recall", "istidaa"})
CUSTOMER_HOSTS = {
    "x": ("x.com", "twitter.com"),
    "tiktok": ("tiktok.com",),
    "google_play": ("play.google.com",),
    "app_store": ("apps.apple.com",),
    "google_maps": ("maps.google.com", "maps.app.goo.gl", "google.com"),
    "instagram": ("instagram.com",),
    "youtube": ("youtube.com", "youtu.be"),
    "facebook": ("facebook.com", "fb.watch"),
    "reddit": ("reddit.com",),
}


def normalize(value):
    if not isinstance(value, str):
        return ""
    value = unicodedata.normalize("NFKC", value).casefold()
    value = "".join(c for c in value if unicodedata.category(c) != "Mn")
    value = value.replace("ـ", "").translate(str.maketrans("أإآٱى", "ااااي"))
    # Preserve signs and digits: payment codes, negation, prices may matter.
    return " ".join(value.split())


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def source_valid(source, url):
    if source not in CUSTOMER_HOSTS or not nonempty(url):
        return False
    try:
        p = urlsplit(url)
        host = p.hostname or ""
        if p.scheme != "https" or p.username or p.password or p.port not in (None, 443):
            return False
        if source == "google_maps":
            if host in ("google.com", "www.google.com"):
                return p.path == "/maps" or p.path.startswith("/maps/")
            return host in ("maps.google.com", "maps.app.goo.gl")
        return any(host == h or host.endswith("." + h) for h in CUSTOMER_HOSTS[source])
    except (ValueError, TypeError):
        return False


def eligible_rows(rows, now):
    """Validate metadata and discard conflicting duplicate source IDs."""
    from qeu_monitoring import parse_stamp

    if not isinstance(now, datetime) or now.tzinfo is None:
        raise ValueError("aware evaluation timestamp required")
    by_id = defaultdict(list)
    for row in rows:
        # Do not infer missing flags, scope or author independence.
        if not isinstance(row, dict) or row.get("is_test") is not False:
            continue
        if row.get("brand_name") != "Qeu":
            continue
        source = row.get("source_type")
        external = row.get("external_post_id")
        if not isinstance(source, str) or not nonempty(external):
            continue
        # Include all same-ID real rows before validation to catch conflicts
        # even if one has a positive sentiment or malformed URL.
        by_id[(source, external.strip())].append(row)
    accepted = []
    for (source, _), copies in by_id.items():
        r = copies[0]
        if any(copy != r for copy in copies[1:]):
            continue
        if not source_valid(source, r.get("source_url")):
            continue
        if r.get("sentiment") not in ("negative", "mixed"):
            continue
        if r.get("evidence_status") not in ("claim", "verified"):
            continue
        if not nonempty(r.get("author_token")):
            continue
        cause = normalize(r.get("root_cause"))
        category = normalize(r.get("category"))
        body = normalize(r.get("sanitized_text"))
        if not all((cause, category, body)):
            continue
        if cause in {"unknown", "other", "none", "n/a", "غير معروف", "غير محدد",
                     "اخرى", "يحتاج الى مراجعة", "لا يوجد", "غير واضح"}:
            continue
        try:
            stamp = parse_stamp(r.get("published_at"))
            age = now - stamp
        except (ValueError, TypeError):
            continue
        if not timedelta(0) <= age < timedelta(days=29):
            continue
        score = r.get("urgency_score")
        severe = (r["evidence_status"] == "verified" and type(score) in (int, float)
                  and 8 <= score <= 10)
        accepted.append(((category, cause), age, r["author_token"].strip(), body, severe))
    return accepted


def independent_counts(rows):
    """Conservative connected components: same author OR exact normalized text."""
    parent = {}
    severity = {}
    def find(key):
        parent.setdefault(key, key)
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key
    for author, body, severe in rows:
        a, b = find(("author", author)), find(("body", body))
        if a != b:
            parent[b] = a
            severity[a] = severity.get(a, False) or severity.get(b, False)
        severity[a] = severity.get(a, False) or severe
    roots = {find(k) for k in parent}
    return len(roots), sum(severity.get(k, False) for k in roots)


def evaluate(rows, *, now=None, covered_days=()):
    """Return candidates only. The coverage declaration must be independently verified."""
    now = now or datetime.now(timezone.utc)
    if not isinstance(now, datetime) or now.tzinfo is None:
        raise ValueError("aware evaluation timestamp required")
    now = now.astimezone(timezone.utc)
    groups = defaultdict(lambda: defaultdict(list))
    for group, age, author, body, severe in eligible_rows(rows, now):
        # The current window includes the exact 24h boundary.
        day = 0 if age <= timedelta(hours=24) else min(28, (age - timedelta(microseconds=1)).days)
        groups[group][day].append((author, body, severe))
    required = {(now.date() - timedelta(days=i)).isoformat() for i in range(30)}
    covered = required.issubset(set(covered_days))
    patterns, historical = [], []
    for (category, cause), buckets in sorted(groups.items()):
        count, severe_count = independent_counts(buckets[0])
        if count >= 3:
            patterns.append((category, cause, count, "orange" if count >= 5 else "yellow"))
        if not covered:
            continue
        prior = [independent_counts(buckets[i])[0] for i in range(1, 29)]
        baseline = sum(prior) / 28
        if count >= 5 and count >= 2 * max(1, baseline):
            red = severe_count >= 3 and prior[0] >= 3
            historical.append((category, cause, count, round(baseline, 2), "red" if red else "orange"))
    return {"patterns": patterns, "historical": historical, "coverage_complete": covered}
