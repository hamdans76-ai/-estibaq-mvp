"""Operational pilot, run only with a verified member session. No privileged client."""
from datetime import date, datetime, timedelta, timezone
from statistics import median
from urllib.parse import urlencode
from uuid import UUID
from zoneinfo import ZoneInfo

from adaptive_rate_evidence import rate_evidence

TZ = ZoneInfo("Asia/Riyadh")
TOPICS = {
    "delay": ("تأخر الطلبات", "راجع وقت تجهيز الطلب وتسليمه وقت الذروة."),
    "clean": ("النظافة", "تحقق من سجل النظافة بين الورديات."),
    "staff": ("تعامل الموظفين", "راجع تسليم الورديات وإجراءات استقبال الشكاوى."),
    "price": ("الأسعار", "قارن القائمة بالفاتورة والعروض السارية."),
    "drink": ("جودة المشروبات", "راجع الوصفة ودرجة الحرارة وتوحيد المقادير."),
    "food": ("جودة الطعام", "تحقق من التحضير ووقت الانتظار قبل التقديم."),
    "missing": ("الطلبات الناقصة", "راجع مطابقة الطلب مع المحتويات قبل التسليم."),
    "delivery": ("التوصيل", "قارن وقت خروج الطلب ووقت استلامه."),
}
BASE = "/rest/v1/estibaq_field_"
COLUMNS = ("id,branch_no,topic,day,orders,affected,source,created_at,"
           "review:estibaq_field_reviews(problem,finding,action,responsible,event_at,created_at,"
           "completion:estibaq_field_completions(note,minutes_saved,saving_sar,created_at))")


def topics(activity):
    codes = list(TOPICS)[:4]
    if activity != "restaurant":
        codes.append("drink")
    if activity != "cafe":
        codes += ["food", "missing", "delivery"]
    return {k: TOPICS[k] for k in codes}


def iso_day(value):
    if type(value) is not str or len(value) != 10:
        raise ValueError
    d = date.fromisoformat(value)
    if d.isoformat() != value:
        raise ValueError
    return d


def instant(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError
    return dt.astimezone(TZ)


def text(value, limit=350):
    if type(value) is not str or not 0 < len(value.strip()) <= limit or "\x00" in value:
        raise ValueError
    return value.strip()


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError
    return value


def intake(payload, business, today):
    if set(payload) != {"rows", "source"} or payload["source"] not in ("manual", "csv"):
        raise ValueError
    batch = payload["rows"]
    if type(batch) is not list or not 1 <= len(batch) <= (1 if payload["source"] == "manual" else 100):
        raise ValueError
    seen, output = set(), []
    for row in batch:
        if type(row) is not dict or set(row) != {"day", "branch_no", "topic", "orders", "affected"}:
            raise ValueError
        integer(row["branch_no"], 1, len(business["branches"]))
        integer(row["orders"], 1, 10_000_000)
        integer(row["affected"], 0, min(row["orders"], 50_000))
        if not date(2000, 1, 1) <= iso_day(row["day"]) <= today:
            raise ValueError
        if type(row["topic"]) is not str or row["topic"] not in topics(business["activity"]):
            raise ValueError
        key = row["day"], row["branch_no"], row["topic"]
        if key in seen:
            raise ValueError
        seen.add(key)
        output.append(dict(row, application_id=business["id"], source=payload["source"]))
    return output


def analyzed(rows):
    # Unique day per branch and topic within the already scoped application.
    by_day, latest = {}, {}
    for r in rows:
        group = r["branch_no"], r["topic"]
        by_day[group, iso_day(r["day"])] = r
        if group not in latest or latest[group]["day"] < r["day"]:
            latest[group] = r

    def rate(row):
        return 1000 * row["affected"] / row["orders"]

    result = []
    for r in rows:
        group = r["branch_no"], r["topic"]
        prev = by_day.get((group, iso_day(r["day"]) - timedelta(days=1)))
        entry = dict(r, rate=round(rate(r), 3), before=None, alert=None, p=None,
                     detected_at=None, response_minutes=None, lead_minutes=None, impact=None)
        if prev:
            evidence = rate_evidence(prev["orders"], prev["affected"], r["orders"], r["affected"])
            p = evidence["increase_p"]
            detected = max(instant(r["created_at"]), instant(prev["created_at"]))
            entry.update(before=round(rate(prev), 3), p=p,
                         alert=p is not None and rate(r) > rate(prev) and p <= .05,
                         detected_at=detected.isoformat())
            review = r.get("review")
            if review:
                reviewed = instant(review["created_at"])
                if entry["alert"]:
                    entry["response_minutes"] = round((reviewed - detected).total_seconds() / 60, 1)
                    if review.get("event_at") and review["problem"]:
                        entry["lead_minutes"] = round((instant(review["event_at"]) - detected).total_seconds() / 60, 1)
                # Follow the earlier pilot's strict Riyadh-day boundary, using the
                # later implementation date when completion has been recorded.
                if review["problem"]:
                    done = review.get("completion")
                    start = instant(done["created_at"]) if done else reviewed
                    last = latest[group]
                    if iso_day(last["day"]) > start.date():
                        entry["impact"] = dict(day=last["day"], rate=round(rate(last), 3),
                                               delta=round(rate(last) - rate(r), 3))
        result.append(entry)
    return result


def metrics(rows):
    judged = [r for r in rows if r["review"] and r["alert"] is not None]
    confirmed = sum(r["alert"] and r["review"]["problem"] for r in judged)
    false = sum(r["alert"] and not r["review"]["problem"] for r in judged)
    missed = sum(not r["alert"] and r["review"]["problem"] for r in judged)
    done = [r["review"]["completion"] for r in judged if r["review"].get("completion")]

    def measured(values, reduce):
        available = [v for v in values if v is not None]
        return round(reduce(available), 2) if available else None

    def percent(n, d):
        return round(100 * n / d, 2) if d else None

    return dict(records=len(rows), comparable=sum(r["alert"] is not None for r in rows),
                pending=sum(r["alert"] and not r["review"] for r in rows if r["alert"] is not None),
                reviewed=len(judged), confirmed=confirmed, false=false, missed=missed,
                precision=percent(confirmed, confirmed+false),
                recall=percent(confirmed, confirmed+missed),
                response=measured((r["response_minutes"] for r in judged), median),
                lead=measured((r["lead_minutes"] for r in judged), median),
                completed=len(done),
                minutes=measured((r["minutes_saved"] for r in done), sum),
                sar=measured((r["saving_sar"] for r in done), sum))


def decision(x, row, now):
    if set(x) != {"observation_id", "problem", "finding", "action", "responsible", "event_at"}:
        raise ValueError
    if type(x["problem"]) is not bool or row["alert"] is None:
        raise ValueError
    data = dict(x, finding=text(x["finding"]))
    if x["problem"]:
        data.update(action=text(x["action"]), responsible=text(x["responsible"], 80))
        if x["event_at"] is not None:
            dt = instant(text(x["event_at"], 45))
            if dt.date() < iso_day(row["day"]) or dt > now:
                raise ValueError
            data["event_at"] = dt.isoformat()
    elif any(x[k] is not None for k in ("action", "responsible", "event_at")):
        raise ValueError
    return data


def completion(x):
    if set(x) != {"observation_id", "note", "minutes_saved", "saving_sar"}:
        raise ValueError
    for k, maximum in (("minutes_saved", 1_000_000), ("saving_sar", 100_000_000)):
        if x[k] is not None:
            integer(x[k], 0, maximum)
    return dict(x, note=text(x["note"]))


def handle(path, method, uid, token, payload, remote, denied):
    def fetch(table, **params):
        return remote("/rest/v1/" + table + "?" + urlencode(params), token)

    business = fetch("estibaq_portal_applications", select="id,activity,branches",
                     owner_id="eq."+uid, status="eq.approved")
    if not business or len(business) != 1:
        raise denied(403, "يلزم اعتماد المنشأة أولًا.")
    org = business[0]
    now = datetime.now(TZ)

    def counts(**filters):
        return fetch("estibaq_field_counts", application_id="eq."+org["id"],
                     select=COLUMNS, order="day.desc,id.asc", **filters)

    def save(table, data):
        try:
            saved = remote(BASE+table, token, "POST", data)
        except denied as exc:
            if exc.status == 409:
                raise denied(409, "يوجد سجل سابق. لم يُستبدل أي سجل. حدّث البيانات.") from None
            raise
        if not saved or len(saved) != (len(data) if isinstance(data, list) else 1):
            raise denied(502, "تعذر تأكيد الحفظ. حدّث البيانات قبل إعادة المحاولة.")
        return 201, {"saved": len(saved)}, []

    if path == "workspace" and method == "GET":
        rows = []
        while True:
            page = counts(offset=len(rows), limit=250)
            rows.extend(page)
            if len(page) < 250:
                break
        data = analyzed(rows)
        return 200, {"topics": topics(org["activity"]), "today": now.date().isoformat(),
                     "rows": data, "metrics": metrics(data)}, []
    if method != "POST" or path not in ("counts", "review", "complete"):
        raise denied(405, "العملية غير متاحة.")
    try:
        if path == "counts":
            return save("counts", intake(payload, org, now.date()))
        key = str(UUID(text(payload.get("observation_id"), 36)))
        records = counts(id="eq."+key)
        if not records:
            raise denied(404, "السجل غير متاح.")
        row = records[0]
        review = row["review"]
        if path == "complete":
            if not review or not review["problem"] or review["completion"]:
                raise denied(409, "لا يوجد إجراء مفتوح لهذا الرصد.")
            return save("completions", completion(payload))
        if review:
            raise denied(409, "سبق تسجيل المراجعة.")
        previous = counts(branch_no="eq."+str(row["branch_no"]), topic="eq."+row["topic"],
                          day="eq."+str(iso_day(row["day"])-timedelta(days=1)))
        return save("reviews", decision(payload, analyzed([row]+previous)[0], now))
    except (ValueError, OverflowError):
        raise denied(400, "تحقق من الحقول والأعداد والتاريخ والفرع والموضوع وعدم تكرار الرصد.") from None
