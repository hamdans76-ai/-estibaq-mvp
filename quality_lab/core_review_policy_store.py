"""Pinned, authenticated local review-view configuration for the loopback lab.

Only trusted local operators use this store. Key and expected SHA-256 pin
must be retained independently of the mutable configuration file. Never infer
the trusted pin from disk, reuse old pins after a transition, or use this as a
distributed/production configuration or protected external audit service.
"""
from contextlib import contextmanager
import fcntl
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import tempfile

REVIEW_MODES=frozenset({"legacy_view","parallel"})
POLICY_MODES=REVIEW_MODES | frozenset({"legacy_structured","parallel_risk","candidate_text"})
HEX=re.compile(r"[a-f0-9]{64}\Z")
ALIAS=re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
MAX_FILE_BYTES=32768
SCHEMA="estibaq-loopback-route-policy-v1"


def _canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()


def _hex(value):
    return type(value) is str and HEX.fullmatch(value) is not None


def _validate(policies):
    if type(policies) is not dict or not 1<=len(policies)<=64:
        raise ValueError("invalid route policy")
    for alias,entry in policies.items():
        if (type(alias) is not str or ALIAS.fullmatch(alias) is None
                or type(entry) is not list or len(entry)!=2 or type(entry[0]) is not str
                or entry[0] not in POLICY_MODES or type(entry[1]) is not int or not 1<=entry[1]<=10**9):
            raise ValueError("invalid route policy")


@contextmanager
def _file_lock(path,exclusive):
    # Cooperating processes lock the same stable file; never unlink it.
    fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("invalid policy lock")
        fcntl.flock(fd,fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        yield
    finally:
        os.close(fd)


def _read_regular(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError("invalid policy file")
        raw=f.read(limit+1)
    if len(raw)>limit:
        raise ValueError("policy file too large")
    return raw


def _atomic_write(path,raw,exclusive):
    fd,name=tempfile.mkstemp(prefix=".route-policy-",dir=path.parent)
    tmp=Path(name)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        if exclusive:
            os.link(tmp,path)
            tmp.unlink()
        else:
            os.replace(tmp,path)
        directory_fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        tmp.unlink(missing_ok=True)


class PinnedRouteStore:
    def __init__(self,directory,key):
        self.directory=Path(directory).resolve(strict=True)
        if not self.directory.is_dir() or type(key) is not bytes or len(key)<32:
            raise ValueError("invalid trusted policy store")
        self._key=key
        self.path=self.directory/"route-policy.json"
        self._lock_path=self.directory/"route-policy.lock"

    def _locked(self,exclusive):
        return _file_lock(self._lock_path,exclusive)

    def _seal(self,binding,policies):
        if not _hex(binding):
            raise ValueError("invalid route binding")
        _validate(policies)
        body=dict(schema=SCHEMA,binding=binding,policies=policies)
        mac=hmac.new(self._key,b"loopback-route-policy-v1\x00"+_canonical(body),hashlib.sha256).hexdigest()
        raw=_canonical(dict(body=body,mac=mac))
        if len(raw)>MAX_FILE_BYTES:
            raise ValueError("policy too large")
        return raw

    def _read(self,pin,binding):
        if not _hex(pin) or not _hex(binding):
            raise ValueError("independent policy pin required")
        raw=_read_regular(self.path,MAX_FILE_BYTES)
        if len(raw)>MAX_FILE_BYTES or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(),pin):
            raise ValueError("policy checkpoint mismatch")
        try:
            state=json.loads(raw)
            if (type(state) is not dict or set(state)!={"body","mac"}
                    or type(state["body"]) is not dict or set(state["body"])!={"schema","binding","policies"}
                    or state["body"]["schema"]!=SCHEMA or state["body"]["binding"]!=binding
                    or not _hex(state["mac"])):
                raise ValueError("invalid policy state")
            policies=state["body"]["policies"]
            expected=self._seal(binding,policies)
            if not hmac.compare_digest(raw,expected):
                raise ValueError("policy authentication failed")
            return policies
        except (TypeError,ValueError,UnicodeError,RecursionError):
            raise ValueError("invalid authenticated policy state") from None

    def _write(self,raw,exclusive):
        _atomic_write(self.path,raw,exclusive)

    def initialize(self,binding,policies):
        """Explicit trusted provisioning only; never overwrite any saved state."""
        raw=self._seal(binding,policies)
        if any(v[1]!=1 for v in policies.values()):
            raise ValueError("initial revisions must be one")
        with self._locked(True):
            self._write(raw,True)
        return hashlib.sha256(raw).hexdigest()

    @contextmanager
    def guard(self,pin,binding):
        """Shared cooperating-process lock across verification and a local send."""
        with self._locked(False):
            yield self._read(pin,binding)

    def read(self,pin,binding):
        with self.guard(pin,binding) as policies:
            return policies

    def commit(self,pin,binding,alias,expected_revision,mode):
        """Atomic, exact-state transition; no caller-chosen revision or reset."""
        if (type(alias) is not str or type(expected_revision) is not int
                or type(mode) is not str or mode not in POLICY_MODES):
            raise ValueError("invalid route transition")
        with self._locked(True):
            policies=self._read(pin,binding)
            current=policies.get(alias)
            if (current is None or current[1]!=expected_revision or current[0]==mode
                    or current[1]>=10**9):
                raise ValueError("stale or invalid route transition")
            policies[alias]=[mode,expected_revision+1]
            raw=self._seal(binding,policies)
            self._write(raw,False)
        # If crash/failure occurs after replace and before independent pin
        # retention, the old pin will not authorize restart. No auto-adoption.
        return hashlib.sha256(raw).hexdigest()
