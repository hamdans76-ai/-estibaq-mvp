from datetime import datetime, timezone, timedelta

def patterns(rows, now=None):
    now = now or datetime.now(timezone.utc)
    groups = {}
    for row in rows:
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

def render(client, st):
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
                "id,source_type,source_url,published_at,sanitized_text,author_token,category,sentiment,root_cause,confidence,urgency_score,evidence_status"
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
        st.write("توزيع المصادر", {s: sum(r["source_type"] == s for r in rows) for s in sources})
    alerts = patterns(rows)
    st.metric("أنماط الإنذار خلال 24 ساعة", len(alerts))
    for category, count, level in alerts:
        st.warning(f"{category}: {count} حسابات مستقلة بحسب الرموز المتاحة — {'برتقالي' if level=='orange' else 'أصفر'}")
    st.caption("العتبات العددية فقط. التصاعد مقابل خط أساس والإنذار الأحمر يحتاجان تحققاً إضافياً. غياب السجلات لا يعني غياب الشكاوى.")
    if rows:
        import pandas as pd
        st.bar_chart(pd.Series([r["sentiment"] for r in rows]).value_counts())
        st.dataframe([{k:v for k,v in r.items() if k not in ("author_token","id")} for r in rows], hide_index=True)
    else:
        st.info("لا توجد سجلات في المجموعة المختارة.")
