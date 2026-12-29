"""Empty, isolated onboarding portal. Supply a separately approved Supabase project.
No service key, seed records, production database or AI calls are built in.
"""
import json, os, re
from http.cookies import SimpleCookie
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

ROOT=Path(__file__).resolve().parent
COOKIE="estibaq_session"
ID=re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
class Denied(Exception):
    def __init__(self,status,message): self.status,self.message=status,message
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def config():
    base=os.getenv("ESTIBAQ_SUPABASE_URL","").rstrip("/")
    key=os.getenv("ESTIBAQ_SUPABASE_PUBLISHABLE_KEY","")
    origin=os.getenv("ESTIBAQ_APP_ORIGIN","").rstrip("/")
    try:
        uri=urlsplit(base); site=urlsplit(origin)
        if uri.scheme!="https" or not re.fullmatch(r"[a-z0-9]+\.supabase\.co",uri.netloc) or uri.path or uri.query or uri.fragment: raise ValueError()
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
        invited=remote("/rest/v1/estibaq_portal_invites?"+urlencode({"select":"user_id","user_id":"eq."+uid,"enabled":"eq.true"}),token)
        if not invited: raise Denied(403,"حسابك غير مدعو إلى التجربة المغلقة.")
    return token,uid,bool(admin)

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
    if set(x)!={"business_name","activity","city","declared_count","branches"}: raise Denied(400,"حقول التسجيل غير صالحة.")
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
    if method!="GET":
        _,_,origin=config()
        if env.get("HTTP_ORIGIN")!=origin or env.get("HTTP_X_ESTIBAQ_REQUEST")!="1": raise Denied(403,"مصدر الطلب غير مسموح.")
    if path=="/api/recover" and method=="POST":
        x=body(env)
        if set(x)!={"email"} or not nonempty(x.get("email"),254) or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",x["email"]):
            raise Denied(400,"أدخل بريدًا إلكترونيًا صحيحًا.")
        _,_,origin=config()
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
        if set(x)!={"email","password"} or not nonempty(x.get("email"),254) or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",x["email"]) or type(x["password"]) is not str or not 12<=len(x["password"])<=128: raise Denied(400,"أدخل بريدًا صحيحًا وكلمة مرور من 12 حرفًا فأكثر.")
        if path=="/api/signup":
            owner=os.getenv("ESTIBAQ_OWNER_BOOTSTRAP_EMAIL","").strip().casefold()
            if os.getenv("ESTIBAQ_PILOT_REGISTRATION_ENABLED")!="true" and (not owner or x["email"].strip().casefold()!=owner):
                raise Denied(403,"التسجيل العام مغلق. تواصل مع مالك المنصة للدعوة.")
            _,_,origin=config()
            remote("/auth/v1/signup?"+urlencode({"redirect_to":origin}),method="POST",data=x)
            return 200,{"message":"إذا أمكن التسجيل، تحقق من رسالة تأكيد البريد ثم سجل الدخول."},[]
        result=remote("/auth/v1/token?grant_type=password",method="POST",data=x)
        token=result.get("access_token","") if isinstance(result,dict) else ""
        if not re.fullmatch(r"[A-Za-z0-9_.-]{20,8192}",token): raise Denied(401,"تعذر الدخول.")
        user=remote("/auth/v1/user",token)
        if not user.get("email_confirmed_at"): raise Denied(401,"أكد بريدك الإلكتروني أولًا.")
        return 200,{"message":"تم تسجيل الدخول."},[("Set-Cookie",COOKIE+"="+token+"; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=900")]
    if path=="/api/logout" and method=="POST":
        try: remote("/auth/v1/logout",login_token(env),method="POST")
        except Denied: pass
        return 200,{"message":"تم الخروج."},[("Set-Cookie",COOKIE+"=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0")]
    token,uid,admin=identity(env)
    if path=="/api/me" and method=="GET": return 200,{"role":"platform_owner" if admin else "business_owner"},[]
    prefix="/rest/v1/estibaq_portal_applications?"
    cols="id,business_name,activity,city,declared_count,branches,status,created_at"
    if path=="/api/business" and method=="GET":
        if admin: raise Denied(403,"هذه بوابة المنشأة فقط.")
        rows=remote(prefix+urlencode({"select":cols,"owner_id":"eq."+uid}),token)
        return 200,{"applications":rows},[]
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
        if environ["PATH_INFO"]=="/" and environ["REQUEST_METHOD"]=="GET":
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
