"""Synthetic offline comparison of complaint record rates.
Conditional Poisson test assumes independent counts and comparable exposure.
Not a calibrated alert, causal conclusion, or production authorization.
"""
from math import exp, lgamma, log, log1p, fsum

def rate_evidence(before_n, before_c, after_n, after_c):
    for n,c in ((before_n,before_c),(after_n,after_c)):
        if n is not None and (type(n) is not int or n < 0):
            raise ValueError("invalid exposure")
        if type(c) is not int or c < 0:
            raise ValueError("invalid count")
    out = dict(status="insufficient_exposure", before_rate=None, after_rate=None,
               increase_p=None, auto_alert=False, synthetic=True)
    if not before_n or not after_n:
        return out
    total = before_c + after_c
    out.update(before_rate=1000*before_c/before_n, after_rate=1000*after_c/after_n)
    if not total:
        return dict(out,status="no_observed_records")
    if total > 100000:
        return dict(out,status="outside_exact_test_budget")
    p = after_n/(before_n+after_n)
    if not 0 < p < 1:
        return dict(out,status="outside_numeric_range")
    terms = (exp(lgamma(total+1)-lgamma(k+1)-lgamma(total-k+1)
                 + k*log(p)+(total-k)*log1p(-p))
             for k in range(after_c,total+1))
    return dict(out,status="review_only",increase_p=min(1.0,fsum(terms)))
