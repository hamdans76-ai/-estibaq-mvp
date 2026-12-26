"""Local synthetic organization profile validation."""
import unicodedata

COUNTRIES=("SA","AE","QA","KW","BH","OM")
SECTORS=("food","retail","hospitality","health","government","finance","ecommerce","other")

def profile(name, country, sector, branch_count, *, tenant, roles):
    if not isinstance(tenant,str) or not tenant.strip() or not isinstance(roles,(set,frozenset)) or "owner" not in roles:
        raise PermissionError("scope denied")
    if not isinstance(name,str) or any(unicodedata.category(c).startswith("C") for c in name):
        raise ValueError("invalid name")
    name=" ".join(unicodedata.normalize("NFC",name).split())
    if not 2<=len(name)<=160 or not any(c.isalnum() for c in name):
        raise ValueError("invalid name")
    if country not in COUNTRIES or sector not in SECTORS:
        raise ValueError("invalid classification")
    if type(branch_count) is not int or not 1<=branch_count<=100000:
        raise ValueError("invalid branch count")
    return dict(tenant=tenant,synthetic=True,name=name,country=country,sector=sector,
                declared_branch_count=branch_count,identity_verified=False)

def reconcile_count(profile, registry):
    if profile.get("tenant")!=registry.get("tenant") or profile.get("synthetic") is not True:
        raise PermissionError("scope denied")
    actual=len(registry["branches"])
    expected=profile["declared_branch_count"]
    return dict(declared=expected,registered=actual,match=expected==actual,
                decision_authorized=False)
