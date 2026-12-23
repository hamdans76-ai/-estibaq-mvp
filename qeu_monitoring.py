from datetime import datetime, timezone, timedelta


def parse_stamp(value):
    if not isinstance(value, str):
        raise ValueError("missing timestamp")
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("timezone required")
    return stamp


def patterns(rows, now=None):
    now = now or datetime.now(timezone.utc)
    groups = {}
    for row in rows:
        if row.get("source_type") in ("ministry_commerce", "sfda"):
            continue
        if row.get("sentiment") not in ("negative", "mixed") or not row.get("author_token"):
            continue
        try:
            stamp = parse_stamp(row.get("published_at"))
            if not now-timedelta(hours=24) <= stamp <= now:
                continue
        except (ValueError, TypeError, KeyError):
            continue
        if row.get("category"):
            groups.setdefault(row["category"], set()).add(row["author_token"])
    return [(category, len(authors), "orange" if len(authors)>=5 else "yellow")
            for category, authors in sorted(groups.items()) if len(authors)>=3]


def historical_alerts(rows, covered_days, now=None):
    """Coverage dates must be independently confirmed; missing days are not zeros."""
    now = now or datetime.now(timezone.utc)
    now = now.astimezone(timezone.utc)
    required = {(now.date()-timedelta(days=i)).isoformat() for i in range(30)}
    if not required.issubset(set(covered_days)):
        return []
    groups = {}
    for r in rows:
        if r.get("source_type") in ("ministry_commerce","sfda") or r.get("sentiment") not in ("negative","mixed") or not r.get("author_token"):
            continue
        try:
            stamp = parse_stamp(r.get("published_at"))
            age = (now-stamp).total_seconds()/86400
        except (ValueError,TypeError,KeyError):
            continue
        if not 0 <= age < 29:
            continue
        day = int(age)
        if not r.get("category"):
            continue
        bucket = groups.setdefault(r["category"], {})
        authors = bucket.setdefault(day,{})
        token = r["author_token"]
        score = r.get("urgency_score")
        severe = r.get("evidence_status") == "verified" and isinstance(score, (int, float)) and not isinstance(score, bool) and 8 <= score <= 10
        authors[token] = authors.get(token,False) or severe
    alerts = []
    for category, days in sorted(groups.items()):
        current = days.get(0,{})
        baseline = sum(len(days.get(i,{})) for i in range(1,29))/28
        if len(current) >= 5 and len(current) >= 2*max(1,baseline):
            red = sum(current.values()) >= 3 and len(days.get(1,{})) >= 3
            alerts.append((category,len(current),round(baseline,2),"red" if red else "orange"))
    return alerts

def render(client, st, covered_days=()):
    from qeu_verified_alerts import evaluate, OFFICIAL_SOURCES, CUSTOMER_HOSTS
    st.markdown('<style>[data-testid="stAppViewContainer"] {direction:rtl;text-align:right;} h1 {font-size:1.8rem!important;}</style>', unsafe_allow_html=True)
    st.title("مراقبة كيو | استباق")
    test = st.checkbox("عرض البيانات الاصطناعية للاختبار", value=False)
    if test:
        st.warning("بيانات اصطناعية لا تمثل شكاوى حقيقية")
    if client is None:
        st.error("اتصال قاعدة البيانات غير متاح")
        return
    rows = []
    try:
        offset = 0
        while True:
            batch = client.table("qeu_social_monitoring").select(
                "id,brand_name,is_test,source_type,external_post_id,source_url,published_at,sanitized_text,author_token,category,sentiment,root_cause,confidence,urgency_score,evidence_status"
            ).eq("is_test", test).eq("brand_name", "Qeu").order("id").range(offset, offset+499).execute().data or []
            if any(not isinstance(r, dict) or r.get("is_test") is not test or r.get("brand_name") != "Qeu" for r in batch):
                st.error("تعذر التحقق من فصل البيانات. لم تعرض السجلات.")
                return
            rows.extend(batch)
            if len(batch)<500:
                break
            offset += len(batch)
    except Exception:
        st.error("تعذر قراءة بيانات كيو. تحقق من الاتصال والصلاحيات.")
        return
    st.metric("السجلات المتاحة", len(rows))
    official = [r for r in rows if r.get("source_type") in OFFICIAL_SOURCES]
    st.metric("البلاغات الرسمية (منفصلة)", len(official))
    st.metric("مصادر تحتاج تصنيفاً", sum(r.get("source_type") not in OFFICIAL_SOURCES and r.get("source_type") not in CUSTOMER_HOSTS for r in rows))
    if rows:
        sources = sorted({r["source_type"] for r in rows})
        st.subheader("توزيع المصادر")
        for s in sources:
            st.write(s, sum(r["source_type"] == s for r in rows))
    # Legacy patterns() is retained for existing synthetic core-risk contracts.
    # The Qeu display uses only the strict real-evidence adapter.
    result = evaluate(rows if not test else [], covered_days=covered_days)
    alerts = result["patterns"]
    st.metric("أنماط الإنذار خلال 24 ساعة", len(alerts))
    for category, cause, count, level in alerts:
        st.warning(f"{category} / {cause}: {count} مجموعات مستقلة بحسب الرموز والنصوص المتاحة — {'برتقالي' if level=='orange' else 'أصفر'}")
    historical = result["historical"]
    st.metric("الإنذارات التاريخية", len(historical))
    for category, cause, count, baseline, level in historical:
        message = f"{category} / {cause}: {count} مقابل متوسط {baseline} — {level}"
        (st.error if level == "red" else st.warning)(message)
    if not result["coverage_complete"]:
        st.caption("المحرك التاريخي ينتظر سجل تغطية موثق. غياب السجلات لا يعني غياب الشكاوى.")
    if rows:
        import pandas as pd
        labels = {"negative":"سلبي","positive":"إيجابي","mixed":"مختلط","neutral":"محايد"}
        counts = pd.Series([labels.get(r["sentiment"],r["sentiment"]) for r in rows]).value_counts().rename_axis("المشاعر").reset_index(name="العدد")
        st.bar_chart(counts, x="المشاعر", y="العدد")
        frame = pd.DataFrame([{k:v for k,v in r.items() if k not in ("author_token","id","brand_name","is_test","external_post_id")} for r in rows])
        st.dataframe(frame.rename(columns={"source_type":"المصدر","source_url":"الرابط","published_at":"تاريخ النشر","sanitized_text":"النص","category":"التصنيف","sentiment":"المشاعر","root_cause":"السبب المحتمل","confidence":"الثقة","urgency_score":"الخطورة","evidence_status":"حالة الدليل"}), hide_index=True)
    else:
        st.info("لا توجد سجلات في المجموعة المختارة.")
