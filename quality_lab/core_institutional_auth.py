"""Signed access-token verification for the isolated institutional lab.

Strict private token profile for a configured HTTPS issuer, audience and client.
Uses real RS256 signatures, no network discovery, password login, refresh token,
production IdP, or claims-derived authorization. Trusted local public keys and
directory snapshots are supplied out of band. Only synthetic principals.
"""
from base64 import urlsafe_b64decode, urlsafe_b64encode
from dataclasses import dataclass
from datetime import datetime
import json
import re
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey

MAX_TOKEN=4096
MAX_TTL=300
MAX_IDENTITIES=1000
MAX_KEYS=32
TOKEN=re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\Z")
ID=re.compile(r"[A-Za-z0-9_.:-]{1,200}\Z")
CLAIMS={"iss","aud","sub","client_id","jti","iat","nbf","exp"}


def token_syntax(value):
    return type(value) is str and 0<len(value)<=MAX_TOKEN and TOKEN.fullmatch(value) is not None


def valid_id(value):
    return type(value) is str and ID.fullmatch(value) is not None


def _issuer(value):
    if type(value) is not str or not 1<=len(value)<=512 or any(c.isspace() for c in value):
        return False
    try:
        parsed=urlsplit(value)
        return (parsed.scheme=="https" and bool(parsed.hostname) and parsed.username is None
                and parsed.password is None and not parsed.query and not parsed.fragment)
    except ValueError:
        return False


def _unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:
            raise ValueError("duplicate JSON key")
        result[k]=v
    return result


def _nonfinite(value):
    raise ValueError("nonfinite JSON")


def _parse(part):
    raw=urlsafe_b64decode(part+"="*((-len(part))%4))
    if urlsafe_b64encode(raw).decode("ascii").rstrip("=")!=part:
        raise ValueError("noncanonical token segment")
    value=json.loads(raw.decode("utf-8"),object_pairs_hook=_unique,parse_constant=_nonfinite)
    if type(value) is not dict:
        raise ValueError("invalid token segment")
    return value


@dataclass(frozen=True)
class VerificationKey:
    kid: str
    public_key: object


@dataclass(frozen=True)
class Identity:
    subject: str
    principal: str
    enabled: bool = True


@dataclass(frozen=True)
class IdentitySnapshot:
    identities: tuple
    revoked_jtis: tuple


class InstitutionalSessions:
    """Verify each request and reverify immediately before synchronous delivery.

    Revocation uses a fresh trusted directory snapshot. No token or private
    key is persisted here. Bearer replay within validity is not prevented.
    This is a lab-only adapter, not a general-purpose OAuth/SSO service.
    """
    def __init__(self,*,issuer,audience,client_id,keys,directory):
        if (not _issuer(issuer) or not valid_id(audience) or not valid_id(client_id)
                or not callable(keys) or not callable(directory)):
            raise ValueError("invalid trusted issuer configuration")
        self._issuer=issuer
        self._audience=audience
        self._client=client_id
        self._keys=keys
        self._directory=directory

    def _key(self,kid):
        keys=self._keys()
        if type(keys) is not tuple or not 1<=len(keys)<=MAX_KEYS:
            raise ValueError("invalid trusted keys")
        registry={}
        for item in keys:
            if (type(item) is not VerificationKey or not valid_id(item.kid)
                    or item.kid in registry or not isinstance(item.public_key,RSAPublicKey)
                    or not 2048<=item.public_key.key_size<=4096):
                raise ValueError("invalid trusted key")
            registry[item.kid]=item.public_key
        if kid not in registry:
            raise ValueError("unknown key")
        return registry[kid]

    def _identity(self,sub,jti):
        snapshot=self._directory()
        if (type(snapshot) is not IdentitySnapshot
                or type(snapshot.identities) is not tuple or type(snapshot.revoked_jtis) is not tuple
                or max(len(snapshot.identities),len(snapshot.revoked_jtis))>MAX_IDENTITIES):
            raise ValueError("invalid identity snapshot")
        registry={}
        principals=set()
        for item in snapshot.identities:
            if (type(item) is not Identity or not valid_id(item.subject) or not valid_id(item.principal)
                    or not item.principal.startswith("synthetic-") or type(item.enabled) is not bool
                    or item.subject in registry or item.principal in principals):
                raise ValueError("invalid trusted identity")
            registry[item.subject]=item
            principals.add(item.principal)
        revoked=snapshot.revoked_jtis
        if any(not valid_id(x) for x in revoked) or len(set(revoked))!=len(revoked):
            raise ValueError("invalid trusted revocations")
        if sub not in registry or not registry[sub].enabled or jti in revoked:
            raise ValueError("identity denied")
        return registry[sub].principal

    def authenticate(self,token,now):
        try:
            if not token_syntax(token) or not isinstance(now,datetime) or now.utcoffset() is None:
                raise ValueError("invalid token")
            h,p,s=token.split(".")
            signature=urlsafe_b64decode(s+"="*((-len(s))%4))
            if urlsafe_b64encode(signature).decode("ascii").rstrip("=")!=s:
                raise ValueError("noncanonical signature")
            header,claims=_parse(h),_parse(p)
            if (set(header)!={"alg","typ","kid"} or header["alg"]!="RS256"
                    or header["typ"]!="at+jwt" or not valid_id(header["kid"])
                    or set(claims)!=CLAIMS or claims["iss"]!=self._issuer
                    or claims["aud"]!=self._audience or claims["client_id"]!=self._client
                    or not valid_id(claims["sub"]) or not valid_id(claims["jti"])
                    or any(type(claims[v]) is not int for v in ("iat","nbf","exp"))):
                raise ValueError("invalid profile")
            iat,nbf,exp=(claims[v] for v in ("iat","nbf","exp"))
            stamp=now.timestamp()
            if not 0<=iat<=nbf<=stamp<exp or exp-iat>MAX_TTL:
                raise ValueError("invalid token time")
            # PyJWT verifies signature, configured issuer and strict audience.
            # Numeric dates were verified above using the trusted request clock
            # rather than PyJWT's process clock; no omitted time validation.
            key=self._key(header["kid"])
            if len(signature)!=(key.key_size+7)//8:
                raise ValueError("invalid signature length")
            decoded=jwt.decode_complete(token,key,algorithms=["RS256"],
                        audience=self._audience,issuer=self._issuer,
                        options=dict(require=sorted(CLAIMS),strict_aud=True,verify_signature=True,
                                     verify_exp=False,verify_iat=False,verify_nbf=False,
                                     verify_aud=True,verify_iss=True))
            if decoded["header"]!=header or decoded["payload"]!=claims:
                raise ValueError("inconsistent token parser")
            return self._identity(claims["sub"],claims["jti"])
        except Exception:
            # No claims, key IDs or provider error details leave the boundary.
            raise PermissionError("institutional access denied") from None
