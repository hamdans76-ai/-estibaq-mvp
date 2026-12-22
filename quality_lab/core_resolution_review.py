"""Experimental customer-request hints for improvement review.

Research motivated, not a reproduction of published data or categories.
Explicit requests are separate from complaint issue, verified severity, sentiment
and operational outcome. No actions, assignments or alerts are executed.
"""
import re
from quality_lab.core_duplicate_review import canonical
from quality_lab.core_dialect_v3 import inspect_dialect_v3

VERSION = "customer_request_lab_v1"
MARKER = re.compile(r"\b(?:ابي|ابغي|ابغا|اريد|ارجو|اتمني|اتمنى|اتمنا|ياليت|يا ليت|اطلب|احتاج|نبي|نريد|فضلا|لو سمحت(?:وا)?)\b")
NEGATED_REQUEST = re.compile(r"\b(?:ما|لا|مو|مب|ماني|لست|لسنا|مانبي)\s+(?:ابي|ابغي|ابغا|اريد|نريد|نبي|اطلب|احتاج|ارجو)\b")
UNCONFIRMED = re.compile(r"^(?:هل|لو(?!\s+سمحت)|اذا|ماذا لو|في حال|افترض)\b|\b(?:سمعت ان|يقولون ان|قريت ان|قرات ان|قال العميل)\b")
INQUIRY = re.compile(r"\b(?:اعرف|استفسر|اسال|متي|وين|كيف|توضيح|تحديث)\b")
POLITENESS = re.compile(r"\b(?:فضلا|لو سمحت(?:وا)?|الله يعافيكم|يعطيكم العافيه|من فضلكم?)\b")
EMPHASIS = re.compile(r"\b(?:كل شوي|كم مره|للحين|من الصبح|والله|مرات كثيره|لين متي)\b")
# Each signal requires explicit marker followed by an action and context in the
# same short punctuation-delimited clause. Do not infer a request from a topic.
RULES = {
    "refund_request": (r"استرد|استرج|ترجعون|ترجعوا|رد\s+(?:المبلغ|مبلغ|فلوس|القيمه|قيمه)|ارجاع", r"فلوس|مبلغ|قيمه|فاتور", "billing_reviewer", "on_time_resolution"),
    "replacement_request": (r"استبد|تبديل|تبدلون|تغيرون", r"منتج|سلع|جهاز|قطعه|طلب", "returns_reviewer", "successful_service"),
    "technical_repair_request": (r"اصلاح|تصلحون|تحلون|حل", r"تطبيق|موقع|منصه|شاشه|خلل تقني|رمز التحقق", "technical_reviewer", "successful_service"),
    "delivery_status_request": (r"اعرف|تحديث|توضيح|وضحوا|تبينون", r"(?:موعد|حاله|مكان).{0,28}(?:طلب|شحن|طرد|توصيل)|(?:طلب|شحن|طرد).{0,28}(?:موعد|حاله|مكان)", "operations_reviewer", "on_time_resolution"),
    "delivery_completion_request": (r"توصيل|ارسال|ترسلون|توصلون|تكملون", r"طلب|شحن|طرد|اغراض", "operations_reviewer", "on_time_resolution"),
    "support_response_request": (r"رد|يرد|تردون|تواصل|يتواصل|اتصال", r"دعم|موظف|عملاء|خدمه|احد|رقم", "support_reviewer", "on_time_resolution"),
    "billing_review_request": (r"مراجعه|تراجعون|تصحيح|تصححون", r"خصم|فاتور|دفع|مبلغ", "billing_reviewer", "successful_service"),
    "cancellation_request": (r"الغاء|الغي|تلغون", r"طلب|حجز|اشتراك", "operations_reviewer", "on_time_resolution"),
}

def inspect_request(text):
    base=dict(version=VERSION,requested_action=None,issue_hint=None,signals=[],
              review_only=True,verified_severity=None,proposal=None)
    if not isinstance(text,str) or not text.strip() or len(text)>2000:
        return dict(base,status="abstain",reason="invalid_text")
    normalized=canonical(text)
    base["issue_hint"]=inspect_dialect_v3(text)["issue"]
    for pattern,signal in ((POLITENESS,"politeness_marker"),(EMPHASIS,"emphasis_marker")):
        if pattern.search(normalized):
            base["signals"].append(signal)
    # A negated or reported request is ambiguous, even alongside an actual issue.
    if NEGATED_REQUEST.search(normalized) or UNCONFIRMED.search(normalized):
        return dict(base,status="abstain",reason="negated_or_unconfirmed_request")
    hits=set()
    for clause in re.split(r"[،,؛;.!؟?\n]+|\b(?:لكن|بس|مع ذلك)\b",normalized):
        marker=MARKER.search(clause)
        if not marker:
            continue
        tail=clause[marker.end():].strip()
        if not tail or len(tail)>180 or len(tail.split())>22 or re.match(r"^(?:ما|مو|مب|لا|عدم|بدون)\b",tail):
            continue
        for name,(action,context,_,_) in RULES.items():
            if INQUIRY.search(tail) and name != "delivery_status_request":
                continue
            if re.search(action,tail) and re.search(context,tail):
                hits.add(name)
    if len(hits)!=1:
        return dict(base,status="abstain",reason="multiple_requests" if hits else "no_specific_explicit_request")
    name=next(iter(hits))
    _,_,role,metric=RULES[name]
    return dict(base,status="pending_human_review",reason="explicit_action_and_context",
                requested_action=name,
                proposal=dict(suggested_owner_role=role,metric=metric,
                              status="proposed_not_assigned",requires_human_approval=True,
                              execution=False))
