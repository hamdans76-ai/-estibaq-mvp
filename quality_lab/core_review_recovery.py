"""Explicit crash recovery for the local synthetic review gateway.

The separate, trusted checkpoint directory and independent HMAC key form the
recovery authority. Never expose it to HTTP or store either key in this repo.
This is NOT external immutable storage, independent host or distributed lock.
If both directories can be rolled back together, an old authentic pair can
replay. Ordinary requests never repair, adopt or restore files.
"""
from contextlib import contextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path

from quality_lab.core_review_policy_store import (
    PinnedRouteStore, REVIEW_MODES, MAX_FILE_BYTES, _atomic_write, _canonical,
    _file_lock, _hex, _read_regular, _validate,
)

CHECKPOINT_SCHEMA="estibaq-loopback-recovery-v1"
MAX_CHECKPOINT_BYTES=2*MAX_FILE_BYTES+4096


def _pin(raw):
    return hashlib.sha256(raw).hexdigest()


class RecoverableRouteStore(PinnedRouteStore):
    """Optional trusted local operator path with a two-state write-ahead record."""
    def __init__(self,directory,key,checkpoint_directory,checkpoint_key):
        super().__init__(directory,key)
        self.checkpoint_directory=Path(checkpoint_directory).resolve(strict=True)
        if (not self.checkpoint_directory.is_dir()
                or self.checkpoint_directory==self.directory
                or self.checkpoint_directory in self.directory.parents
                or self.directory in self.checkpoint_directory.parents
                or type(checkpoint_key) is not bytes or len(checkpoint_key)<32
                or hmac.compare_digest(key,checkpoint_key)):
            raise ValueError("separate trusted checkpoint configuration required")
        self.checkpoint_path=self.checkpoint_directory/"route-checkpoint.json"
        self._checkpoint_lock=self.checkpoint_directory/"route-checkpoint.lock"
        self._checkpoint_key=checkpoint_key

    @contextmanager
    def _both(self,exclusive):
        # Fixed order. Stable lock files and non-overlapping trusted directories.
        with self._locked(exclusive), _file_lock(self._checkpoint_lock,exclusive):
            yield

    def _checkpoint_bytes(self,binding,current,pending):
        if not _hex(binding):
            raise ValueError("invalid checkpoint binding")
        _validate(current)
        if pending is not None:
            _validate(pending)
            if set(pending)!=set(current):
                raise ValueError("invalid prepared route set")
            changed=[a for a in current if current[a]!=pending[a]]
            if len(changed)!=1:
                raise ValueError("exactly one prepared transition required")
            a=changed[0]
            if pending[a][0]==current[a][0] or pending[a][1]!=current[a][1]+1:
                raise ValueError("invalid prepared transition")
        # Verify that both snapshots can be sealed by the configured policy key.
        # Their pins bind the actual policy key, not only the checkpoint key.
        current_pin=_pin(self._seal(binding,current))
        pending_pin=None if pending is None else _pin(self._seal(binding,pending))
        body=dict(schema=CHECKPOINT_SCHEMA,binding=binding,current=current,pending=pending,
                  current_pin=current_pin,pending_pin=pending_pin)
        mac=hmac.new(self._checkpoint_key,b"loopback-checkpoint-v1\x00"+_canonical(body),
                     hashlib.sha256).hexdigest()
        raw=_canonical(dict(body=body,mac=mac))
        if len(raw)>MAX_CHECKPOINT_BYTES:
            raise ValueError("checkpoint too large")
        return raw

    def _read_checkpoint(self,binding):
        try:
            raw=_read_regular(self.checkpoint_path,MAX_CHECKPOINT_BYTES)
            state=json.loads(raw)
            if (type(state) is not dict or set(state)!={"body","mac"}
                    or type(state["body"]) is not dict
                    or set(state["body"])!={"schema","binding","current","pending","current_pin","pending_pin"}
                    or state["body"]["schema"]!=CHECKPOINT_SCHEMA
                    or state["body"]["binding"]!=binding):
                raise ValueError("checkpoint structure")
            body=state["body"]
            if not hmac.compare_digest(raw,self._checkpoint_bytes(binding,body["current"],body["pending"])):
                raise ValueError("checkpoint authentication")
            return body
        except (ValueError,TypeError,UnicodeError,RecursionError):
            raise ValueError("invalid authenticated checkpoint") from None

    def _write_checkpoint(self,binding,current,pending,exclusive=False):
        _atomic_write(self.checkpoint_path,self._checkpoint_bytes(binding,current,pending),exclusive)

    def initialize(self,binding,policies):
        raw=self._seal(binding,policies)
        if any(v[1]!=1 for v in policies.values()):
            raise ValueError("initial revisions must be one")
        with self._both(True):
            # Never adopt an existing policy without its independently created record.
            if os.path.lexists(self.path) or os.path.lexists(self.checkpoint_path):
                raise FileExistsError("existing policy or checkpoint")
            self._write_checkpoint(binding,policies,None,exclusive=True)
            self._write(raw,True)
        return _pin(raw)

    def _committed(self,pin,binding):
        body=self._read_checkpoint(binding)
        if (body["pending"] is not None or not _hex(pin)
                or not hmac.compare_digest(pin,body["current_pin"])):
            raise ValueError("pending or stale checkpoint")
        policies=self._read(pin,binding)
        if policies!=body["current"]:
            raise ValueError("policy and checkpoint disagree")
        return policies

    @contextmanager
    def guard(self,pin,binding):
        with self._both(False):
            yield self._committed(pin,binding)

    def commit(self,pin,binding,alias,expected_revision,mode):
        if (type(alias) is not str or type(expected_revision) is not int
                or type(mode) is not str or mode not in REVIEW_MODES):
            raise ValueError("invalid route transition")
        with self._both(True):
            current=self._committed(pin,binding)
            old=current.get(alias)
            if (old is None or old[1]!=expected_revision or old[0]==mode or old[1]>=10**9):
                raise ValueError("stale or invalid route transition")
            pending=dict(current)
            pending[alias]=[mode,expected_revision+1]
            raw=self._seal(binding,pending)
            # Durable prepare, policy replacement, durable finalize. A failed
            # step never triggers automatic recovery or permits ordinary reads.
            self._write_checkpoint(binding,current,pending)
            self._write(raw,False)
            self._write_checkpoint(binding,pending,None)
            return _pin(raw)

    def recover(self,binding,*,restore_missing=False):
        """Explicit local operator recovery, returning the verified latest pin.

        With a prepared transition and missing policy, outcome is ambiguous:
        never guess. With a settled checkpoint and missing policy the operator
        may explicitly restore that authenticated snapshot, never overwrite.
        """
        if type(restore_missing) is not bool:
            raise ValueError("invalid recovery request")
        with self._both(True):
            body=self._read_checkpoint(binding)
            current,pending=body["current"],body["pending"]
            if pending is None:
                try:
                    existing=self._read(body["current_pin"],binding)
                except FileNotFoundError:
                    if not restore_missing:
                        raise
                    self._write(self._seal(binding,current),True)
                    existing=self._read(body["current_pin"],binding)
                if existing!=current:
                    raise ValueError("policy and checkpoint disagree")
                return body["current_pin"]
            # Only one of the exact authenticated before/after files is acceptable.
            # Missing file or mismatch with both states stays blocked.
            if restore_missing:
                raise ValueError("prepared transition cannot restore missing policy")
            try:
                existing=self._read(body["current_pin"],binding)
            except ValueError:
                existing=self._read(body["pending_pin"],binding)
                if existing!=pending:
                    raise ValueError("invalid prepared policy")
                self._write_checkpoint(binding,pending,None)
                return body["pending_pin"]
            if existing!=current:
                raise ValueError("invalid previous policy")
            self._write_checkpoint(binding,current,None)
            return body["current_pin"]
