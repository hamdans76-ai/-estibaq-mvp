"""Invitation-only onboarding and field operations on the independent F&B pilot.
No service key, seed records, production database or AI calls are built in.
"""
import json, os, re, secrets, hashlib, base64
from http.cookies import SimpleCookie
import field_ops
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

ROOT=Path(__file__).resolve().parents[1]
COOKIE="estibaq_session"
PKCE_COOKIE="estibaq_google_pkce"
ID=re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
class Denied(Exception):
    def __init__(self,status,message): self.status,self.message=status,message
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

# Public client configuration shared with fb.py at ef8cd35. This key identifies
# the pilot application only. Supabase Auth, the user's JWT and RLS enforce access.
PILOT_BASE = "https://hxankhjjxjnmzknekyjm.supabase.co"
PILOT_BRANCH = "feature/estibaq-fb-field-pilot"
RELEASE_BRANCH = "release/estibaq-fb"
PILOT_HOST = "estibaq-mvp-git-feature-estibaq-fb-field-pilot-estibak.vercel.app"
PILOT_PUBLIC_KEY = "sb_publishable_pjzHZIUPMikkLvwGCZezxA_fnCV2rDW"


def field_preview():
    # Vercel system metadata only. Request headers cannot enable the pilot.
    ref = os.getenv("VERCEL_GIT_COMMIT_REF")
    alias = os.getenv("VERCEL_BRANCH_URL")
    return os.getenv("VERCEL_ENV") == "preview" and (
        ref == PILOT_BRANCH or (not ref and alias == PILOT_HOST)
    )


def release_origin():
    """Vercel deployment channel and database target are independent."""
    channel = os.getenv("VERCEL_ENV")
    ref = os.getenv("VERCEL_GIT_COMMIT_REF")
    if ref != RELEASE_BRANCH:
        if channel == "production":
            raise Denied(503, "فرع التشغيل غير معتمد.")
        return None
    # Never accept Host, forwarded headers, or a development callback as a
    # replacement for the domain selected by Vercel for this deployment.
    variable = {"preview": "VERCEL_BRANCH_URL",
                "production": "VERCEL_PROJECT_PRODUCTION_URL"}.get(channel)
    host = os.getenv(variable, "").lower() if variable else ""
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if (len(host) > 253 or not re.fullmatch(rf"(?:{label}\.)+[a-z]{{2,63}}", host)
            or host == PILOT_HOST or
            (channel == "preview" and not host.endswith(".vercel.app"))):
        raise Denied(503, "عنوان نسخة التشغيل غير متاح.")
    return "https://" + host


def config():
    release = release_origin()
    if release:
        # Retain existing pilot accounts and RLS. Never select a live database
        # or privileged key from inherited Production environment variables.
        return PILOT_BASE, PILOT_PUBLIC_KEY, release
    if field_preview():
        # Keep the target, public key and callback together, even if this preview
        # inherited incomplete settings from another branch of the same project.
        return PILOT_BASE, PILOT_PUBLIC_KEY, "https://" + PILOT_HOST
    base=os.getenv("ESTIBAQ_SUPABASE_URL","").rstrip("/")
    key=os.getenv("ESTIBAQ_SUPABASE_PUBLISHABLE_KEY","")
    origin=os.getenv("ESTIBAQ_APP_ORIGIN","").rstrip("/")
    try:
        site=urlsplit(origin)
        if base != PILOT_BASE: raise ValueError()
        if not key.startswith("sb_publishable_") or not 20<=len(key)<=512: raise ValueError()
        if site.scheme!="https" or not site.hostname or site.username or site.password or site.path or site.query or site.fragment: raise ValueError()
    except ValueError: raise Denied(503,"لم يتم إعداد بيئة التسجيل المعزولة بعد.")
    return base,key,origin

def remote(path,token=None,method="GET",data=None):
    base,key,_=config()
    headers={"apikey":key,"Accept":"application/json","Cache-Control":"no-store"}
    if token: headers["Authorization"]="Bearer "+token
    if data is not None: headers["Content-Type"]="application/json"
    if method in ("POST","PATCH") and path.startswith("/rest/"): headers["Prefer"]="return=representation"
    request=Request(base+path,data=json.dumps(data,ensure_ascii=False).encode() if data is not None else None,headers=headers,method=method)
    try:
        with build_opener(NoRedirect()).open(request,timeout=12) as res:
            raw=res.read(1_000_001)
            if len(raw)>1_000_000: raise Denied(502,"تعذرت قراءة النتيجة.")
            return json.loads(raw) if raw else None
    except HTTPError as e:
        if e.code==400 and path.startswith("/auth/v1/token?grant_type=password"):
            raise Denied(401,"تحقق من البريد وكلمة المرور وتأكيد الحساب.") from None
        if e.code==429: raise Denied(429,"تجاوزت حد المحاولات. انتظر قبل إعادة الطلب.") from None
        raise Denied(401 if e.code==401 else 403 if e.code==403 else 409 if e.code==409 else 502,"تعذر تنفيذ العملية. تحقق من البيانات والصلاحية.") from None
    except (URLError, TimeoutError, ValueError):
        raise Denied(503,"خدمة التسجيل غير متاحة حاليًا.") from None

def login_token(env):
    try:
        jar=SimpleCookie(); jar.load(env.get("HTTP_COOKIE","")); token=jar[COOKIE].value
        if not re.fullmatch(r"[A-Za-z0-9_.-]{20,8192}",token): raise ValueError()
    except (KeyError,ValueError): raise Denied(401,"سجل الدخول أولًا.") from None
    return token

def identity(env):
    token=login_token(env); user=remote("/auth/v1/user",token)
    if not isinstance(user,dict) or not user.get("email_confirmed_at") or not ID.fullmatch(str(user.get("id",""))):
        raise Denied(401,"يتطلب الدخول تأكيد البريد.")
    uid=user["id"]
    admin=remote("/rest/v1/estibaq_portal_admins?"+urlencode({"select":"user_id","user_id":"eq."+uid}),token)
    if not admin:
        email=str(user.get("email","")).strip().casefold()
        slots=member_slots(token,email)
        if len(slots)!=1: raise Denied(403,"حسابك غير مدعو أو تم إيقافه.")
        s=slots[0]
        if s.get("claimed_by") is None:
            remote("/rest/v1/estibaq_portal_slots?"+urlencode({"seat":"eq."+str(s["seat"]),"claimed_by":"is.null"}),token,"PATCH",{"claimed_by":uid})
            slots=member_slots(token,email)
        if len(slots)!=1 or slots[0].get("claimed_by")!=uid: raise Denied(403,"تعذر ربط الدعوة بحسابك.")
    return token,uid,bool(admin)

SLOT_FIELDS="seat,email,invite_code,claimed_by,enabled,mode,draft,created_at"
def member_slots(token,email):
    if not email or len(email)>254: return []
    return remote("/rest/v1/estibaq_portal_slots?"+urlencode({"select":SLOT_FIELDS,"email":"eq."+email,"enabled":"eq.true"}),token) or []

def body(env):
    try:
        if env.get("CONTENT_TYPE","").split(";")[0]!="application/json": raise ValueError()
        n=int(env.get("CONTENT_LENGTH","0"))
        if not 0<n<=32768: raise ValueError()
        x=json.loads(env["wsgi.input"].read(n))
        if type(x) is not dict: raise ValueError()
        return x
    except (KeyError,ValueError,TypeError): raise Denied(400,"طلب غير صالح.") from None

def nonempty(value,maxlen):
    return type(value) is str and 0<len(value.strip())<=maxlen

def submission(x):
    if type(x) is not dict or set(x)!={"business_name","activity","city","declared_count","branches"}: raise Denied(400,"حقول التسجيل غير صالحة.")
    if not nonempty(x["business_name"],150) or x["activity"] not in ("restaurant","cafe","restaurant_cafe") or not nonempty(x["city"],100):
        raise Denied(400,"أكمل اسم المنشأة والنشاط والمدينة.")
    n=x["declared_count"]; branches=x["branches"]
    if type(n) is not int or not 1<=n<=50 or type(branches) is not list or len(branches)!=n: raise Denied(400,"عدد الفروع لا يطابق القائمة.")
    if any(type(b) is not dict or set(b)!={"name","city"} or not nonempty(b["name"],120) or not nonempty(b["city"],100) for b in branches): raise Denied(400,"أكمل اسم ومدينة كل فرع.")
    if len({(b["name"].strip().casefold(),b["city"].strip().casefold()) for b in branches})!=n: raise Denied(400,"لا تكرر الفرع.")
    return dict(business_name=x["business_name"].strip(),activity=x["activity"],city=x["city"].strip(),declared_count=n,branches=[{"name":b["name"].strip(),"city":b["city"].strip()} for b in branches])

def api(env):
    path=env["PATH_INFO"]; method=env["REQUEST_METHOD"]
    if method not in ("GET","POST","PATCH"): raise Denied(405,"الطريقة غير متاحة.")
    if path == "/api/release" and method == "GET":
        # A version check only, without accounts, tokens or database requests.
        if not release_origin():
            raise Denied(404, "نسخة التشغيل غير متاحة.")
        revision = os.getenv("VERCEL_GIT_COMMIT_SHA", "")
        return 200, {"channel": os.environ["VERCEL_ENV"],
                     "revision": revision if re.fullmatch("[0-9a-f]{40}", revision) else None}, []
    if method!="GET":
        base,_,configured=config()
        origins={configured}
        # Only trust the stable branch alias supplied by Vercel itself. Do not
        # build auth callbacks from Host, forwarded headers or request bodies.
        branch=os.getenv("VERCEL_BRANCH_URL","")
        if (field_preview() and
            re.fullmatch(r"[a-z0-9-]+\.vercel\.app",branch)):
            origins.add("https://"+branch)
        origin=env.get("HTTP_ORIGIN")
        if origin not in origins or env.get("HTTP_X_ESTIBAQ_REQUEST")!="1":
            raise Denied(403,"مصدر الطلب غير مسموح.")
    if path=="/api/google/start" and method=="POST":
        x=body(env)
        if x: raise Denied(400,"طلب غير صالح.")
        verifier=secrets.token_urlsafe(48)
        challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        url=base+"/auth/v1/authorize?"+urlencode({"provider":"google","redirect_to":origin+"/","code_challenge":challenge,"code_challenge_method":"s256","prompt":"select_account"})
        return 200,{"url":url},[("Set-Cookie",PKCE_COOKIE+"="+verifier+"; Path=/api/google; HttpOnly; Secure; SameSite=Lax; Max-Age=600")]
    if path=="/api/google/finish" and method=="POST":
        x=body(env)
        try:
            jar=SimpleCookie();jar.load(env.get("HTTP_COOKIE",""));verifier=jar[PKCE_COOKIE].value
            if not re.fullmatch(r"[A-Za-z0-9_-]{43,128}",verifier): raise ValueError()
        except (KeyError,ValueError): raise Denied(401,"انتهت جلسة الدخول عبر Google. ابدأ من جديد.") from None
        if set(x)!={"code"} or not isinstance(x["code"],str) or not re.fullmatch(r"[A-Za-z0-9_-]{16,256}",x["code"]): raise Denied(400,"رمز الدخول غير صالح.")
        result=remote("/auth/v1/token?grant_type=pkce",method="POST",data={"auth_code":x["code"],"code_verifier":verifier})
        token=result.get("access_token","") if isinstance(result,dict) else ""
        if not re.fullmatch(r"[A-Za-z0-9_.-]{20,8192}",token): raise Denied(401,"تعذر الدخول عبر Google.")
        user=remote("/auth/v1/user",token)
        if not isinstance(user,dict) or not user.get("email_confirmed_at") or not ID.fullmatch(str(user.get("id",""))): raise Denied(401,"تعذر التحقق من البريد.")
        email=str(user.get("email","")).strip().casefold()
        google=[i for i in (user.get("identities") or []) if i.get("provider")=="google" and str((i.get("identity_data") or {}).get("email","")).casefold()==email and (i.get("identity_data") or {}).get("email_verified") is True]
        if not google: raise Denied(403,"اختر حساب Google ببريد مؤكد.")
        # Never grant admin by email alone: only the existing DB role. The
        # owner-created, enabled email slot is required for every member.
        identity({"HTTP_COOKIE":COOKIE+"="+token})
        return 200,{"message":"تم تسجيل الدخول عبر Google."},[("Set-Cookie",COOKIE+"="+token+"; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=900"),("Set-Cookie",PKCE_COOKIE+"=; Path=/api/google; HttpOnly; Secure; SameSite=Lax; Max-Age=0")]
    if path=="/api/recover" and method=="POST":
        x=body(env)
        if set(x)!={"email"} or not nonempty(x.get("email"),254) or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",x["email"]):
            raise Denied(400,"أدخل بريدًا إلكترونيًا صحيحًا.")
        remote("/auth/v1/recover?"+urlencode({"redirect_to":origin}),method="POST",data={"email":x["email"].strip()})
        return 200,{"message":"إذا كان الحساب موجودًا، ستصلك رسالة تعيين كلمة المرور. افتح أحدث رسالة فقط."},[]
    if path=="/api/reset-password" and method=="POST":
        x=body(env)
        if set(x)!={"access_token","password"} or type(x["access_token"]) is not str or not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",x["access_token"]) or not 40<=len(x["access_token"])<=8192 or type(x["password"]) is not str or not 12<=len(x["password"])<=128:
            raise Denied(400,"رابط الاستعادة أو كلمة المرور غير صالحين.")
        token=x["access_token"]
        user=remote("/auth/v1/user",token)
        if not isinstance(user,dict) or not user.get("email_confirmed_at") or not ID.fullmatch(str(user.get("id",""))):
            raise Denied(401,"رابط الاستعادة غير صالح أو انتهت صلاحيته.")
        remote("/auth/v1/user",token,"PUT",{"password":x["password"]})
        try: remote("/auth/v1/logout?scope=global",token,method="POST")
        except Denied: pass
        return 200,{"message":"تم تعيين كلمة المرور. سجل الدخول الآن."},[("Set-Cookie",COOKIE+"=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0")]
    if path in ("/api/signup","/api/login") and method=="POST":
        x=body(env)
        signup=path=="/api/signup"
        if set(x) not in ({"email","password"},{"email","password","invite_code"}) or (not signup and set(x)!={"email","password"}) or not nonempty(x.get("email"),254) or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",x["email"]) or type(x["password"]) is not str or not 12<=len(x["password"])<=128: raise Denied(400,"أدخل بريدًا صحيحًا وكلمة مرور من 12 حرفًا فأكثر.")
        data={"email":x["email"].strip().casefold(),"password":x["password"]}
        if signup:
            owner=os.getenv("ESTIBAQ_OWNER_BOOTSTRAP_EMAIL","").strip().casefold()
            if data["email"]!=owner or not owner:
                code=x.get("invite_code","")
                if not isinstance(code,str) or not ID.fullmatch(code): raise Denied(403,"أدخل رمز الدعوة من مالك استباق.")
                allowed=remote("/rest/v1/rpc/estibaq_portal_invite_check",method="POST",data={"p_email":data["email"],"p_code":code})
                if allowed is not True: raise Denied(403,"الدعوة غير صالحة لهذا البريد أو تم إيقافها.")
            remote("/auth/v1/signup?"+urlencode({"redirect_to":origin}),method="POST",data=data)
            return 200,{"message":"تحقق من رسالة تأكيد البريد ثم سجل الدخول."},[]
        result=remote("/auth/v1/token?grant_type=password",method="POST",data=data)
        token=result.get("access_token","") if isinstance(result,dict) else ""
        if not re.fullmatch(r"[A-Za-z0-9_.-]{20,8192}",token): raise Denied(401,"تعذر الدخول.")
        user=remote("/auth/v1/user",token)
        if not user.get("email_confirmed_at"): raise Denied(401,"أكد بريدك الإلكتروني أولًا.")
        return 200,{"message":"تم تسجيل الدخول."},[("Set-Cookie",COOKIE+"="+token+"; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=900")]
    if path=="/api/logout" and method=="POST":
        try: remote("/auth/v1/logout?scope=local",login_token(env),method="POST")
        except Denied: pass
        return 200,{"message":"تم الخروج."},[("Set-Cookie",COOKIE+"=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0")]
    token,uid,admin=identity(env)
    if path.startswith("/api/field/"):
        if admin: raise Denied(403,"الرصد خاص بصاحب المنشأة المعتمدة.")
        return field_ops.handle(path[len("/api/field/"):],method,uid,token,
                                body(env) if method=="POST" else None,remote,Denied)
    if path=="/api/me" and method=="GET": return 200,{"role":"platform_owner" if admin else "business_owner"},[]
    if path=="/api/platform/slots":
        if not admin: raise Denied(403,"هذه الصلاحية لمالك استباق فقط.")
        base="/rest/v1/estibaq_portal_slots?"
        if method=="GET":
            rows=remote(base+urlencode({"select":SLOT_FIELDS,"order":"seat.asc"}),token) or []
            return 200,{"slots":rows,"limit":30},[]
        if method=="POST":
            x=body(env)
            if set(x)!={"email","mode","draft"} or x["mode"] not in ("invite","direct") or not nonempty(x.get("email"),254) or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",x["email"].strip()):
                raise Denied(400,"أدخل بريد صاحب المنشأة وطريقة الإضافة.")
            email=x["email"].strip().casefold()
            if email==os.getenv("ESTIBAQ_OWNER_BOOTSTRAP_EMAIL","").strip().casefold(): raise Denied(400,"لا تستخدم بريد مالك المنصة.")
            draft=submission(x["draft"]) if x["mode"]=="direct" else None
            if x["mode"]=="invite" and x["draft"] is not None: raise Denied(400,"بيانات غير صالحة.")
            rows=remote(base+urlencode({"select":"seat,email"}),token) or []
            if any(s["email"]==email for s in rows): raise Denied(409,"هذا البريد لديه دعوة أو منشأة مسجلة.")
            seat=next((n for n in range(1,31) if n not in {s["seat"] for s in rows}),None)
            if seat is None: raise Denied(409,"اكتملت المقاعد الثلاثون.")
            result=remote(base+urlencode({"select":SLOT_FIELDS}),token,"POST",{"seat":seat,"email":email,"mode":x["mode"],"draft":draft})
            return 201,{"slots":result},[]
        if method=="PATCH":
            x=body(env)
            if set(x)!={"seat","enabled"} or type(x["seat"]) is not int or not 1<=x["seat"]<=30 or type(x["enabled"]) is not bool: raise Denied(400,"بيانات الصلاحية غير صالحة.")
            result=remote(base+urlencode({"select":SLOT_FIELDS,"seat":"eq."+str(x["seat"])}),token,"PATCH",{"enabled":x["enabled"]})
            if not result: raise Denied(404,"الدعوة غير موجودة.")
            return 200,{"slots":result},[]
    prefix="/rest/v1/estibaq_portal_applications?"
    cols="id,business_name,activity,city,declared_count,branches,status,created_at"
    if path=="/api/business" and method=="GET":
        if admin: raise Denied(403,"هذه بوابة المنشأة فقط.")
        rows=remote(prefix+urlencode({"select":cols,"owner_id":"eq."+uid}),token)
        slot=remote("/rest/v1/estibaq_portal_slots?"+urlencode({"select":"draft","claimed_by":"eq."+uid,"enabled":"eq.true"}),token) or []
        return 200,{"applications":rows,"draft":slot[0].get("draft") if slot and not rows else None},[]
    if path=="/api/business" and method=="POST":
        if admin: raise Denied(403,"هذه بوابة المنشأة فقط.")
        values=submission(body(env)); values["owner_id"]=uid
        return 201,{"applications":remote(prefix+urlencode({"select":cols}),token,"POST",values)},[]
    if path=="/api/platform" and method=="GET":
        if not admin: raise Denied(403,"هذه بوابة مالك استباق فقط.")
        return 200,{"applications":remote(prefix+urlencode({"select":cols,"order":"created_at.desc","limit":"100"}),token)},[]
    if path=="/api/platform/review" and method=="PATCH":
        if not admin: raise Denied(403,"هذه بوابة مالك استباق فقط.")
        x=body(env)
        if set(x)!={"id","status"} or not ID.fullmatch(str(x["id"])) or x["status"] not in ("approved","rejected"): raise Denied(400,"قرار غير صالح.")
        result=remote(prefix+urlencode({"id":"eq."+x["id"],"status":"eq.pending","select":cols}),token,"PATCH",{"status":x["status"]})
        if not result: raise Denied(409,"الطلب غير متاح للمراجعة.")
        return 200,{"applications":result},[]
    raise Denied(404,"الصفحة غير موجودة.")

def app(environ,start_response):
    try:
        if environ["PATH_INFO"]=="/field.js" and environ["REQUEST_METHOD"]=="GET":
            result=(ROOT/"field.js").read_bytes(); code=200; headers=[("Content-Type","text/javascript; charset=utf-8")]
        elif environ["PATH_INFO"]=="/" and environ["REQUEST_METHOD"]=="GET":
            result=(ROOT/"index.html").read_bytes(); code=200; headers=[("Content-Type","text/html; charset=utf-8")]
        else:
            code,payload,more=api(environ);result=json.dumps(payload,ensure_ascii=False).encode();headers=[("Content-Type","application/json; charset=utf-8")]+more
    except Denied as e:
        code=e.status;result=json.dumps({"error":e.message},ensure_ascii=False).encode();headers=[("Content-Type","application/json; charset=utf-8")]
    except Exception:
        code=500;result=b'{"error":"Internal error"}';headers=[("Content-Type","application/json")]
    from http import HTTPStatus
    headers.extend([("Cache-Control","no-store"),("X-Content-Type-Options","nosniff"),("Referrer-Policy","no-referrer"),("X-Frame-Options","DENY"),("Content-Security-Policy","default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"),("Content-Length",str(len(result)))])
    start_response(str(code)+" "+HTTPStatus(code).phrase,headers);return [result]
