"""Saudi issue hints v3: polarity guard and additional explicit context cues.

Review-only. V1/V2 remain intact. Known diagnostic cases are development
regressions, not an independent benchmark.
"""
import re
from math import isfinite
from quality_lab.core_duplicate_review import RULES, AMBIGUOUS, REVIEW_FLOOR, canonical
from quality_lab.core_dialect_issue import (
    EXTENSIONS, VETO, inspect_dialect, compare_dialect, _pair_metrics, _utterance_metrics,
)

VERSION = "saudi_issue_v3"

# Negative polarity applied to the defect itself, not to the expected service.
# Bound intervening tokens so unrelated clauses do not imply a complaint.
NEGATED_DEFECT = re.compile(
    r"\b(?:ما|لم|لن|لا)\s+(?:(?:تم|يتم|صار|حصل|يحصل|يصير)\s+)?"
    r"(?:خصم(?:وا|ت|نا)?|انخصم(?:ت)?|يخصم(?:ون)?|سحب(?:وا|ت)?|انسحب(?:ت)?|يسحب(?:ون)?|"
    r"دفع(?:نا|ت|وا)?|ندفع|يدفع|تكرر|يتكرر|تكرار)"
    r"(?:\s+\w+){0,4}\s+(?:مرتين|مرتان|مكرر(?:ه)?|ثاني(?:ه)?|دبل|ضعف)\b|"
    r"\b(?:ما هو|ما هي|مو|مب|ليس|ليست|ما كان|ما كانت)\s+"
    r"(?:متاخر(?:ه)?|ناقص(?:ه)?|تالف(?:ه)?|مكسور(?:ه)?|معطوب(?:ه)?|مكرر(?:ه)?)\b"
)
# Unconfirmed questions, hypothetical and quoted claims are for manual review.
UNCONFIRMED = re.compile(
    r"^(?:هل|لو|في حال|ماذا لو|افترض|نفترض|فرضنا|ممكن لو)\s|"
    r"\b(?:هل صحيح ان|قريت ان|قرات ان|وصلني خبر ان)\b"
)
# Only extend signals with a matching service object. Keep previous vetoes and
# abstain if these cues create multiple plausible issue categories.
ADDITIONS = {
    "delivery_delay": (
        r"طلب|شحن|طرد|توصيل|مندوب|ارساليه|تسليم|اغراض",
        r"\b(?:ولا وصل|وما وصل|ولا استلمت|ولا سلموا|عدي الموعد|راح الموعد)"),
    "support_no_response": (
        r"دعم|عملاء|اتصال|اتصل|دقيت|مكالم|تواصل|خدمه|موظف",
        r"\b(?:و?ما احد يرد|و?ما احد يجاوب|و?محد يرد|و?محد يجاوب|و?ما يعبروني|و?ما يعبرون|ولا يردون)"),
    "app_failure": (
        r"تطبيق|موقع|برنامج|شاشه|صفحه|منصه|ابلكيشن|ابلكشن",
        r"\b(?:تفصل|تطلعني|تخرجني|تنهار|تطفي|تسكر|تتجمد)"),
}

def inspect_dialect_v3(text):
    prior = inspect_dialect(text)
    result = dict(prior, version=VERSION)
    if prior["reason"] == "invalid_text":
        return result
    t = canonical(text)
    if NEGATED_DEFECT.search(t) or UNCONFIRMED.search(t):
        return dict(result, issue=None, status="abstain", reason="negated_or_unconfirmed_defect")
    if VETO.search(t) or AMBIGUOUS.search(t):
        return result
    hits = set()
    for rules in (RULES, EXTENSIONS, ADDITIONS):
        for kind, (obj, problem) in rules.items():
            if rules is RULES and kind == "refund_pending":
                continue
            if re.search(obj, t) and re.search(problem, t):
                hits.add(kind)
    if len(hits) != 1:
        return dict(result, issue=None, status="abstain",
                    reason="mixed_issues" if hits else "missing_specific_context")
    return dict(result, issue=next(iter(hits)), status="review_hint",
                reason="context_and_problem_signal")

def issue_hint_v3(text):
    return inspect_dialect_v3(text)["issue"]

def decision_v3(left, right, score):
    if type(score) not in (float, int) or not isfinite(score) or not -1 <= score <= 1:
        raise ValueError("invalid cosine")
    a, b = issue_hint_v3(left), issue_hint_v3(right)
    if a is None or b is None:
        decision = "abstain"
    elif a != b:
        decision = "different_issue"
    elif score < REVIEW_FLOOR:
        decision = "abstain"
    else:
        decision = "review_candidate"
    return dict(decision=decision, left_issue=a, right_issue=b)

def compare_v3(pairs, labels, encoder):
    """Run the previously seen diagnostic once; reuse identical actual scores."""
    pairs, labels = list(pairs), list(labels)
    result = compare_dialect(pairs, labels, encoder)
    decisions = []
    for p, (_, _, phenomenon), prior in zip(pairs, labels, result["v2"]["pair_flags"]["cases"]):
        decisions.append(dict(id=p.case_id, expected=p.duplicate, phenomenon=phenomenon,
                              score=prior["score"], **decision_v3(p.left, p.right, prior["score"])))
    result["v3"] = dict(pair_flags=_pair_metrics(decisions),
                        utterance_hints=_utterance_metrics(pairs, labels, issue_hint_v3))
    result["status"] = "known_synthetic_regression_not_independent"
    return result
