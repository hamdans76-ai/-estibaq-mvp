"""Lab-only issue similarity triage. Never merge incidents or drop complaint evidence.

A match denotes a review suggestion about a shared operational issue, not proof
that two customers reported the same event. Unknown or mixed intent abstains.
"""
import json
import re
from math import isfinite
from pathlib import Path
from quality_lab.hybrid import normalize
from quality_lab.core_similarity_eval import Pair, evaluate_pairs

# Exploratory floor fixed before the forward diagnostic. Not a production threshold.
REVIEW_FLOOR = 0.45

def canonical(text):
    return " ".join(normalize(text).replace("ة", "ه").split())

# Require both an object and a problem signal, rather than a broad topic alone.
RULES = {
    "delivery_delay": (
        r"طلب|شحن|طرد|توصيل|مندوب|ارساليه",
        r"تاخر|متاخر|ما وصل|لم يصل|ما استلم|لم استلم|ما جاني|ما جانا|انتظر|ما سلم|لم يسلم|ما استلمت"),
    "delivery_incomplete": (
        r"طلب|شحن|طرد|منتج|سلع|قطع|كرتون",
        r"ناقص|ينقص|مفقود|جزء غير موجود|كرتون فاضي|علبه فاضيه"),
    "wrong_item": (
        r"طلب|منتج|سلع|قطعه|بضاعه",
        r"مختلف|غلط|غير اللي|غير المطلوب|ليس الذي|غير الي"),
    "damaged_item": (
        r"طلب|منتج|سلع|قطعه|بضاعه|جهاز",
        r"مكسور|تالف|خربان|متضرر|مخدوش|تحطم"),
    "double_charge": (
        r"خصم|دفع|مبلغ|فاتور|حساب|سحب",
        r"مرتين|مرتان|مكرر|تكرار|خصم ثاني|دفع ثاني|ضعف"),
    "refund_pending": (
        r"استرداد|استرجاع|رد المبلغ|رد قيم|فلوس|رجع.*المبلغ|اعاده.*المبلغ",
        r"ما|لم|للحين|تاخر|معلق|بدون|لا يزال"),
    "support_no_response": (
        r"دعم|عملاء|اتصال|مكالم|دقيت|اتصل|تواصل|خدمه",
        r"ما رد|ولا رد|لم يرد|لا يرد|لا يجيب|لم يجب|ما جاوب|بدون رد|بدون اجابه|يتجاهل|ما احد رد"),
    "app_failure": (
        r"تطبيق|موقع|برنامج|شاشه",
        r"يعلق|يتجمد|يهنق|يطفي|ينهار|يقفل|لا يعمل|يتوقف|ما يفتح|يعلق|تعلق"),
    "login_failure": (
        r"كلمه المرور|رقم سري|الرقم السري|رمز التحقق|تسجيل الدخول|حسابي",
        r"نسيت|ضاع|ضعت|لا استطيع|ما اقدر|ما يدخل|لا يصل|ما وصل|خطا|مرفوض"),
    "cancellation_request": (
        r"الغاء|الغي",
        r"احتاج|ابي|ابغي|ارغب|اطلب|ودي"),
    "unauthorized_cancellation": (
        r"الغ|انلغ",
        r"دون اذن|بدون اذن|دون موافقتي|بدون موافقتي|من غير اذني|من نفسهم|ما طلبت"),
}

# Explicit non-complaint/contradictory status; avoid treating negated resolutions
# as positive, by abstaining rather than inferring an issue.
AMBIGUOUS = re.compile(
    r"مو مكسور|مب مكسور|غير مكسور|مو تالف|مب تالف|ليس تالف|"
    r"ما انحلت|لم يتم حل|ما تم حل|انحلت المشكله|تم حل المشكله|"
    r"رد وحل|ردوا وحلوا|ردوا علي وحلوا|وصلني الطلب سليم|وصل الطلب سليم|"
    r"ما عندي شكوي|ما فيه مشكله|لا توجد مشكله"
)

def issue_hint(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 2000:
        return None
    t = canonical(text)
    if AMBIGUOUS.search(t):
        return None
    hits = [kind for kind, (obj, signal) in RULES.items()
            if re.search(obj, t) and re.search(signal, t)]
    return hits[0] if len(hits) == 1 else None

def review_decision(left, right, cosine, floor=REVIEW_FLOOR):
    if (type(cosine) not in (float, int) or not isfinite(cosine) or not -1 <= cosine <= 1
            or type(floor) not in (int, float) or not isfinite(floor) or not -1 <= floor <= 1):
        raise ValueError("invalid score or floor")
    a, b = issue_hint(left), issue_hint(right)
    if a is None or b is None:
        return dict(decision="abstain", reason="unknown_or_mixed_issue", left_issue=a, right_issue=b)
    if a != b:
        return dict(decision="different_issue", reason="different_specific_issue", left_issue=a, right_issue=b)
    if cosine < floor:
        return dict(decision="abstain", reason="insufficient_semantic_support", left_issue=a, right_issue=b)
    return dict(decision="review_candidate", reason="same_issue_with_semantic_support", left_issue=a, right_issue=b)

def compare_review(pairs, encoder):
    """Compare the fixed cosine baseline with a human-review candidate gate.
    Abstentions are NOT positive flags; report them separately.
    """
    pairs = list(pairs)
    baseline = evaluate_pairs(pairs, encoder)
    decisions = []
    for p, score in zip(pairs, baseline["cases"]):
        d = review_decision(p.left, p.right, score["score"])
        decisions.append(dict(id=p.case_id, expected=p.duplicate, score=score["score"], **d))
    flagged = [d["decision"] == "review_candidate" for d in decisions]
    gold = [p.duplicate for p in pairs]
    tp = sum(y and flag for y, flag in zip(gold, flagged))
    fp = sum(not y and flag for y, flag in zip(gold, flagged))
    tn = sum(not y and not flag for y, flag in zip(gold, flagged))
    fn = sum(y and not flag for y, flag in zip(gold, flagged))
    abstain = sum(d["decision"] == "abstain" for d in decisions)
    return dict(status="synthetic_review_triage_only", n=len(pairs),
                baseline=baseline, candidate=dict(floor=REVIEW_FLOOR, tp=tp, fp=fp, tn=tn, fn=fn,
                    precision=tp/(tp+fp) if tp+fp else 0.0, recall=tp/(tp+fn),
                    f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0,
                    flag_accuracy=(tp+tn)/len(pairs), abstentions=abstain,
                    coverage=(len(pairs)-abstain)/len(pairs), review_candidates=tp+fp, cases=decisions),
                auto_merge=False)

def load_forward_challenge(path, development_pairs):
    """Reject exact normalized text overlap with prior development fixtures.
    This does not establish external provenance or human independence.
    """
    previous = {canonical(t) for p in development_pairs for t in (p.left, p.right)}
    seen = set()
    ids = {p.case_id for p in development_pairs}
    result = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if (row.get("source") != "assistant_generated_synthetic" or row.get("reviewed") is not False
                or row.get("synthetic") is not True or type(row.get("same_issue")) is not bool
                or any(not isinstance(row.get(k), str) or not row[k].strip()
                       for k in ("id", "left", "right", "phenomenon"))):
            raise ValueError("invalid or non-synthetic challenge metadata")
        left, right = canonical(row["left"]), canonical(row["right"])
        if row["id"] in ids or left == right or {left, right} & (previous | seen):
            raise ValueError("challenge ID or exact normalized text overlap")
        ids.add(row["id"])
        seen.update((left, right))
        result.append(Pair(row["id"], row["left"], row["right"], row["same_issue"], True))
    if {p.duplicate for p in result} != {True, False}:
        raise ValueError("both labels required")
    return result
