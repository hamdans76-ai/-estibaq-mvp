"""Versioned Saudi dialect issue hints, review-only; not verified root cause or sentiment."""
import json
import re
from pathlib import Path
from quality_lab.core_duplicate_review import (
    RULES, AMBIGUOUS, REVIEW_FLOOR, canonical, issue_hint, review_decision, load_forward_challenge
)
from quality_lab.core_similarity_eval import evaluate_pairs

VERSION = "saudi_issue_v2"
# Require context objects plus problem signals; never infer from an idiom alone.
EXTENSIONS = {
    "delivery_delay": (
        r"طلب|شحن|طرد|توصيل|مندوب|ارساليه|اغراض|تسليم",
        r"انلطعت|انلطعنا|انلطع|يماطلون|ماطلوا|طولوا|طولت|طول علينا|"
        r"ضايع|ضاعت|ما جاب|ما جت|ما جات|ما شفت|متى يجي|ما وصل|لم يصل"),
    "delivery_incomplete": (
        r"طلب|شحن|طرد|منتج|سلع|قطع|كرتون|اغراض",
        r"ما حطوا|نسوا|ما حطو|مفقود|ناقص|نص الطلب|بدون ملحق|فاضي"),
    "wrong_item": (
        r"طلب|منتج|سلع|قطعه|بضاعه|غرض",
        r"مو اللي|مب اللي|ماهو اللي|غير طلبي|غير اختياري|بدلوه|غلط"),
    "damaged_item": (
        r"طلب|منتج|سلع|قطعه|بضاعه|جهاز|غرض",
        r"مهدود|مبعوص|مضروب|معطوب|مكسور|تالف|مخدوش|خربان"),
    "double_charge": (
        r"خصم|دفع|مبلغ|فاتور|حساب|سحب",
        r"دبل|مره ثانيه|مره ثاني|خصمين|دفع ثاني|خصم ثاني|مرتين|مكرر"),
    "refund_pending": (
        r"استرد|استرج|رد المبلغ|رد قيم|فلوس|ارجاع|رجع.*المبلغ|اعاده.*المبلغ",
        r"ما رجع|ما استرج|ما استرد|لم استرج|لم استرد|لم يتم رد|ما جاني|ما نزل|لم ينزل|"
        r"للحين|لا يزال|مطول|يماطل|ما عطوني|معلق|تاخر|بدون رد"),
    "support_no_response": (
        r"دعم|عملاء|اتصال|مكالم|دقيت|اتصل|تواصل|خدمه|موظف|رقمهم",
        r"سحبوا علي|يسحبون علي|ساحبين|ما عطوني وجه|ما عبروني|مطنش|طنش|يطنش|تطنيش|"
        r"ما لقيت تجاوب|ما يجاوب|ما يردون|ولا حس ولا خبر|لا تجيب|لا تجاوب|ما رد"),
    "app_failure": (
        r"تطبيق|موقع|برنامج|شاشه|صفحه|منصه|ابلكيشن|ابلكشن",
        r"علق|هنق|يفصل|يطلعني|يخرجني|قفلت|تعلق|تتوقف|ما يشتغل|مب راضي يفتح|بيضاء|بيضا"),
    "login_failure": (
        r"كلمه المرور|رقم سري|الرقم السري|رمز التحقق|تسجيل الدخول|حسابي|الكود",
        r"مب راضي يدخل|ما اقدر ادخل|ما يدخل|مرفوض|ضعت|نسيت|ما جاني|ما يوصل|ما وصل"),
}
# Conservative veto for negated defects, resolved/non-complaint statements and
# mixed informational or contradictory wording. Do not assign negative sentiment.
VETO = re.compile(
    r"\b(?:لكن|بس|مع ذلك)\b|"
    r"(?:مو|مب|مش|غير|ليس|ما كان)\s+(?:مكسور|تالف|ناقص|غلط|متاخر|معلق|مكرر|معطوب)|"
    r"(?:ما|مو|مب|مش|لا)\s+(?:فيه مشكله|عندي شكوي|يعلق|يهنق|يتوقف|يفصل)|"
    r"ما تاخر|لم يتاخر|ما انخصم مرتين|لم يخصم مرتين|لم يخصم المبلغ مرتين|"
    r"ما فيه تاخير|مافيه مشكله|ما فيه اي مشكله|بدون مشاكل|ما فيه خلل|"
    r"وصل.{0,30}(?:بدري|قبل الموعد|بالوقت|في الموعد)|"
    r"(?:حليتوا|حلوها|انحلت|تم حل|تم استرداد|تم ارجاع|رجعت لي فلوسي)|"
    r"حسب ما سمعت|سمعت ان|يقولون ان"
)
IMPLICIT = re.compile(r"انلطع|سحبوا علي|يسحبون علي|يماطل|ماطل|ما عطوني وجه|ما عبروني|طنش|ولا حس ولا خبر|للحين|لين متي|طفشت")
SARCASM = re.compile(r"يا سلام|ما شاء الله|خمس نجوم|يعطيكم العافيه|خدمه ولا اروع")

def inspect_dialect(text):
    if not isinstance(text,str) or not text.strip() or len(text)>2000:
        return dict(version=VERSION,issue=None,status="abstain",reason="invalid_text",signals=[],review_only=True)
    t=canonical(text)
    signals=[]
    if IMPLICIT.search(t):
        signals.append("implicit_language")
    if SARCASM.search(t):
        signals.append("possible_sarcasm_or_praise")
    # Retain the older vetoes; do not turn resolved/praise or mixed text into a verified complaint.
    if AMBIGUOUS.search(t) or VETO.search(t):
        return dict(version=VERSION,issue=None,status="abstain",reason="negated_resolved_or_mixed",
                    signals=signals,review_only=True)
    hits=set()
    for kind,(obj,problem) in RULES.items():
        # Replace the old overly broad refund cue: substring "ما" can occur in other words.
        if kind != "refund_pending" and re.search(obj,t) and re.search(problem,t):
            hits.add(kind)
    for kind,(obj,problem) in EXTENSIONS.items():
        if re.search(obj,t) and re.search(problem,t):
            hits.add(kind)
    if len(hits)!=1:
        return dict(version=VERSION,issue=None,status="abstain",reason="mixed_issues" if hits else "missing_specific_context",
                    signals=signals,review_only=True)
    return dict(version=VERSION,issue=next(iter(hits)),status="review_hint",
                reason="context_and_problem_signal",signals=signals,review_only=True)

def issue_hint_v2(text):
    return inspect_dialect(text)["issue"]

def decision_v2(left,right,score):
    a,b=issue_hint_v2(left),issue_hint_v2(right)
    if a is None or b is None:
        decision="abstain"
    elif a!=b:
        decision="different_issue"
    elif score < REVIEW_FLOOR:
        decision="abstain"
    else:
        decision="review_candidate"
    return dict(decision=decision,left_issue=a,right_issue=b)

def load_dialect_challenge(path,development_pairs,excluded_texts=()):
    pairs=load_forward_challenge(path,development_pairs)
    excluded={canonical(t) for t in excluded_texts if isinstance(t,str)}
    rows=[json.loads(line) for line in Path(path).read_text(encoding="utf8").splitlines()]
    labels=[]
    for pair,row in zip(pairs,rows):
        left,right=row.get("left_issue"),row.get("right_issue")
        if (left is not None and left not in RULES) or (right is not None and right not in RULES):
            raise ValueError("invalid issue label")
        if "left_issue" not in row or "right_issue" not in row:
            raise ValueError("missing issue label")
        if pair.duplicate != (left is not None and left==right):
            raise ValueError("inconsistent pair label")
        if {canonical(pair.left),canonical(pair.right)} & excluded:
            raise ValueError("prior exact normalized text overlap")
        labels.append((left,right,row["phenomenon"]))
    return pairs,labels

def _pair_metrics(decisions):
    tp=sum(d["expected"] and d["decision"]=="review_candidate" for d in decisions)
    fp=sum(not d["expected"] and d["decision"]=="review_candidate" for d in decisions)
    tn=sum(not d["expected"] and d["decision"]!="review_candidate" for d in decisions)
    fn=sum(d["expected"] and d["decision"]!="review_candidate" for d in decisions)
    abstain=sum(d["decision"]=="abstain" for d in decisions)
    return dict(tp=tp,fp=fp,tn=tn,fn=fn,precision=tp/(tp+fp) if tp+fp else 0.0,
                recall=tp/(tp+fn),f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0,
                flag_accuracy=(tp+tn)/len(decisions),abstentions=abstain,coverage=1-abstain/len(decisions),
                cases=decisions)

def _utterance_metrics(pairs,labels,hint):
    expected=[]; predicted=[]
    for p,(a,b,_) in zip(pairs,labels):
        expected.extend((a,b))
        predicted.extend((hint(p.left),hint(p.right)))
    covered=sum(v is not None for v in predicted)
    known=sum(v is not None for v in expected)
    correct_known=sum(e is not None and e==p for e,p in zip(expected,predicted))
    false_hint=sum(e is None and p is not None for e,p in zip(expected,predicted))
    return dict(n=len(expected),known_issue=known,unknown=len(expected)-known,
                exact_agreement=sum(e==p for e,p in zip(expected,predicted))/len(expected),
                issue_recall=correct_known/known if known else 0.0,
                coverage=covered/len(expected),false_hint_on_unknown=false_hint,
                covered_accuracy=sum(e==p and p is not None for e,p in zip(expected,predicted))/covered if covered else 0.0)

def compare_dialect(pairs, labels, encoder):
    pairs,labels=list(pairs),list(labels)
    if len(pairs)!=len(labels) or not pairs:
        raise ValueError("label count mismatch")
    for pair,(left,right,phenomenon) in zip(pairs,labels):
        if (left is not None and left not in RULES) or (right is not None and right not in RULES):
            raise ValueError("invalid issue label")
        if pair.duplicate != (left is not None and left==right) or not isinstance(phenomenon,str) or not phenomenon.strip():
            raise ValueError("invalid label evidence")
    embedding_results=evaluate_pairs(pairs,encoder)
    results={}
    for name,decide,hint in (("v1",review_decision,issue_hint),("v2",decision_v2,issue_hint_v2)):
        decisions=[]
        for p,(_,_,phenomenon),score in zip(pairs,labels,embedding_results["cases"]):
            decisions.append(dict(id=p.case_id,expected=p.duplicate,phenomenon=phenomenon,score=score["score"],
                                  **decide(p.left,p.right,score["score"])))
        results[name]=dict(pair_flags=_pair_metrics(decisions),utterance_hints=_utterance_metrics(pairs,labels,hint))
    return dict(status="synthetic_unreviewed_dialect_diagnostic",n=len(pairs),floor=REVIEW_FLOOR,
                auto_merge=False,auto_alert=False,**results)
