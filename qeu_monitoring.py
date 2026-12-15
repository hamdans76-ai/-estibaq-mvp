from datetime import datetime, timezone, timedelta

def patterns(rows, now=None):
    now = now or datetime.now(timezone.utc)
    groups = {}
    for row in rows:
        if row.get("is_test") is not False:
            continue
        if row.get("source_type") in ("ministry_commerce", "sfda"):
            continue
        if row.get("sentiment") not in ("negative", "mixed") or not row.get("author_token"):
            continue
        try:
            stamp = datetime.fromisoformat(row["published_at"].replace("Z", "+00:00"))
            if not now-timedelta(hours=24) <= stamp <= now:
                continue
        except (ValueError, TypeError, KeyError):
            continue
        groups.setdefault(row["category"], set()).add(row["author_token"])
    return [(category, len(authors), "orange" if len(authors)>=5 else "yellow")
            for category, authors in sorted(groups.items()) if len(authors)>=3]


def historical_alerts(rows, covered_days, now=None):
    """Coverage dates must be independently confirmed; missing days are not zeros."""
    now = now or datetime.now(timezone.utc)
    required = {(now.date()-timedelta(days=i)).isoformat() for i in range(1,30)}
    if not required.issubset(set(covered_days)):
        return []
    groups = {}
    for r in rows:
        if r.get("is_test") is not False:
            continue
        if r.get("source_type") in ("ministry_commerce","sfda") or r.get("sentiment") not in ("negative","mixed") or not r.get("author_token"):
            continue
        try:
            stamp = datetime.fromisoformat(r["published_at"].replace("Z","+00:00"))
            age = (now-stamp).total_seconds()/86400
        except (ValueError,TypeError,KeyError):
            continue
        if not 0 <= age < 29:
            continue
        day = int(age)
        bucket = groups.setdefault(r["category"], {})
        authors = bucket.setdefault(day,{})
        token = r["author_token"]
        severe = r.get("evidence_status") == "verified" and (r.get("urgency_score") or 0) >= 8
        authors[token] = authors.get(token,False) or severe
    alerts = []
    for category, days in sorted(groups.items()):
        current = days.get(0,{})
        baseline = sum(len(days.get(i,{})) for i in range(1,29))/28
        if len(current) >= 5 and len(current) >= 2*max(1,baseline):
            red = sum(current.values()) >= 3 and len(days.get(1,{})) >= 3
            alerts.append((category,len(current),round(baseline,2),"red" if red else "orange"))
    return alerts

def render(client, st):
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
                "id,is_test,source_type,source_url,published_at,sanitized_text,author_token,category,sentiment,root_cause,confidence,urgency_score,evidence_status"
            ).eq("is_test", test).eq("brand_name", "Qeu").order("id").range(offset, offset+499).execute().data or []
            rows.extend(batch)
            if len(batch)<500:
                break
            offset += len(batch)
    except Exception:
        st.error("تعذر قراءة بيانات كيو. تحقق من الاتصال والصلاحيات.")
        return
    st.metric("السجلات المتاحة", len(rows))
    official = [r for r in rows if r.get("source_type") in ("ministry_commerce", "sfda")]
    st.metric("البلاغات الرسمية (منفصلة)", len(official))
    if rows:
        sources = sorted({r["source_type"] for r in rows})
        st.subheader("توزيع المصادر")
        for s in sources:
            st.write(s, sum(r["source_type"] == s for r in rows))
    alerts = [] if test else patterns(rows)
    st.metric("أنماط الإنذار خلال 24 ساعة", len(alerts))
    for category, count, level in alerts:
        st.warning(f"{category}: {count} حسابات مستقلة بحسب الرموز المتاحة — {'برتقالي' if level=='orange' else 'أصفر'}")
    st.caption("العتبات العددية نشطة. المحرك التاريخي يتطلب سجل تغطية موثق لمدة 29 يوماً قبل تفعيله على البيانات الحية. غياب السجلات لا يعني غياب الشكاوى.")
    if rows:
        import pandas as pd
        labels = {"negative":"سلبي","positive":"إيجابي","mixed":"مختلط","neutral":"محايد"}
        counts = pd.Series([labels.get(r["sentiment"],r["sentiment"]) for r in rows]).value_counts().rename_axis("المشاعر").reset_index(name="العدد")
        st.bar_chart(counts, x="المشاعر", y="العدد")
        frame = pd.DataFrame([{k:v for k,v in r.items() if k not in ("author_token","id","is_test")} for r in rows])
        st.dataframe(frame.rename(columns={"source_type":"المصدر","source_url":"الرابط","published_at":"تاريخ النشر","sanitized_text":"النص","category":"التصنيف","sentiment":"المشاعر","root_cause":"السبب المحتمل","confidence":"الثقة","urgency_score":"الخطورة","evidence_status":"حالة الدليل"}), hide_index=True)
    else:
        st.info("لا توجد سجلات في المجموعة المختارة.")
