from datetime import date, timedelta
import requests
from quality_lab.adaptive_rate_evidence import rate_evidence

URL = "https://hxankhjjxjnmzknekyjm.supabase.co"
SIGNUP_RETURN_URL = "https://estibaq-fb.onrender.com/"
KEY = "sb_publishable_pjzHZIUPMikkLvwGCZezxA_fnCV2rDW"  # Supabase public publishable key


def api(path, token=None, data=None, method=None, **params):
    headers = {"apikey": KEY}
    if token:
        headers["Authorization"] = "Bearer " + token
    response = requests.request(method or ("POST" if data is not None else "GET"),
                                URL + path, headers=headers, json=data,
                                params=params, timeout=12, allow_redirects=False)
    response.raise_for_status()
    return response.json() if response.content else None


def sign_up(credentials):
    # Supabase also checks this URL against the pilot's Auth configuration.
    # Do not derive it from browser parameters or request headers.
    return api("/auth/v1/signup", data=credentials, redirect_to=SIGNUP_RETURN_URL)


def history(table, token, org):
    rows = []
    while True:
        page = api("/rest/v1/" + table, token, org="eq." + org,
                   order="day.desc,branch,issue", limit=500, offset=len(rows))
        rows.extend(page)
        if len(page) < 500:
            return rows


def analyze(rows):
    index = {(r["org"], r["branch"], r["issue"], date.fromisoformat(r["day"])): r
             for r in rows}
    results = []
    for (org, branch, issue, day), row in index.items():
        previous = index.get((org, branch, issue, day - timedelta(days=1)))
        rate = 1000 * row["complaints"] / row["orders"]
        base = None
        signal = "لا يوجد يوم سابق متصل"
        if previous:
            evidence = rate_evidence(previous["orders"], previous["complaints"],
                                     row["orders"], row["complaints"])
            base = evidence["before_rate"]
            p = evidence["increase_p"]
            signal = "مراجعة" if rate > base and p is not None and p <= .05 else "لا إشارة"
        results.append(dict(row, rate=rate, base=base, signal=signal))
    return results
