"""Hand-authored synthetic incident/issue separation diagnostic.
No real customer identifiers, retrieved content, or external services.
"""
from datetime import datetime, timezone
from quality_lab.core_incident_review import IncidentEvidence, review_incidents

def diagnostic(encoder):
    items = [
        ("support","d1","الشحنة متأخرة ولم يصل الطرد للعنوان","delivery","event-a","author-1"),
        ("social","d2","انتظر طلبي والمندوب ما سلم الشحنة","delivery","event-a","author-2"),
        ("support","d3","ما وصل الطرد للبيت بعد الموعد","delivery","event-b","author-1"),
        ("support","d4","التوصيل تأخر عن موعد التسليم","delivery",None,"author-4"),
        ("support","r1","استرجاع قيمة الحجز تأخر إلى الآن","refund","event-a","author-5"),
        ("support","b1","دفع قيمة الفاتورة مرتين","payment","event-c","author-6"),
        ("social","b2","خصم مكرر من حسابي","payment","event-d","author-7"),
        ("support","x1","جهاز استلمته مكسور","product","event-e","author-8"),
        ("social","x2","وصلت البضاعة تالفة","product","event-e","author-9"),
        ("support","a1","برنامج المتجر يتوقف عند الاستخدام","technical","event-f","author-10"),
        ("support","a2","نسيت الرقم السري لحسابي","technical",None,"author-11"),
    ]
    now = datetime(2026,12,22,7,tzinfo=timezone.utc).isoformat()
    rows, refs = [], {}
    for source_type, source_id, text, category, token, author in items:
        row = dict(tenant="lab",is_test=True,source_type=source_type,source_id=source_id,
                   text=text,category=category,sentiment="negative",author_token=author,published_at=now)
        rows.append(row)
        if token is not None:
            refs[(source_type,source_id)]=IncidentEvidence("lab",source_type,source_id,
                                                         "trusted-fixture",token,True,True)
    allowed = {row["text"] for row in rows}
    rows += [dict(rows[0]), dict(rows[0],tenant="foreign",source_id="foreign",text="FOREIGN_MARKER"),
             dict(rows[0],is_test=False,source_id="live",text="LIVE_MARKER"),
             dict(rows[0],source_id="conflict",text="CONFLICT_MARKER_A"),
             dict(rows[0],source_id="conflict",text="CONFLICT_MARKER_B")]
    seen = []
    def lookup(tenant, key):
        if tenant != "lab" or key[1] in {"foreign","live","conflict"}:
            raise PermissionError("out-of-scope lookup")
        seen.append(key)
        return refs.get(key)
    def scoped_encode(texts):
        if any(t not in allowed for t in texts):
            raise PermissionError("out-of-scope embedding")
        return encoder(texts)
    result = review_incidents(rows,"lab",{"analyst"},encoder=scoped_encode,evidence_lookup=lookup)
    validate_diagnostic(seen, result)
    return result


def validate_diagnostic(seen, result):
    """Retain scope and expected-result guards when Python runs with -O."""
    if len(seen)!=11 or len(set(seen))!=11:
        raise RuntimeError("unexpected scoped lookup count")
    if (result["accepted"],result["exact_duplicates"],result["excluded"],result["conflicts"])!=(11,1,2,1):
        raise RuntimeError("unexpected admission counts")
    if result["incident_pair_counts"]!=dict(same_incident_review=4,distinct_incident_reference=32,unresolved=19):
        raise RuntimeError("unexpected incident pair counts")
    if result["auto_merge"] is not False:
        raise RuntimeError("automatic merge forbidden in diagnostic")
