"""Opt-in Linux synthetic pilot admission and trusted checkpoint coordinator.

Trusted operator provisions one scope per store and an independently retained
checkpoint directory. No HTTP, real identity, production, paid dependencies,
automatic retry, or result redelivery. All cooperating writers must use this
boundary. Limits apply per coordinator process; the file lock spans processes
on one local filesystem, not distributed hosts.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
from pathlib import Path
import os
import sqlite3
from threading import BoundedSemaphore, Lock
from time import monotonic

from quality_lab.core_pilot_access import PilotEntry, plan_binding
from quality_lab.core_pilot_handoff import LocalHandoff
from quality_lab.core_pilot_store import PilotConfig, PilotStore, _fictional
from quality_lab.service_quality import Scope


class AdmissionRejected(RuntimeError):
    """Bounded admission refused before opening a provider or writing audit."""


class RecoveryRequired(RuntimeError):
    """Operation not deliverable until trusted checkpoint state is reconciled."""


@dataclass(frozen=True)
class PilotRoute:
    entry: PilotEntry
    store: PilotStore
    handoff: LocalHandoff
    read_aggregates: object


class _Lane:
    def __init__(self, route, capacity):
        self.route = route
        self.directory = route.handoff.directory.resolve(strict=True)
        self.slots = BoundedSemaphore(capacity)
        self.writer = Lock()


class PilotCoordinator:
    """Server-owned routing, bounded queue and serialized head handoff.

    Callers pass a previously authenticated principal and a pilot identifier,
    not a datastore, provider, checkpoint, clock or result cache. A trusted
    operator authorizes configure/recover separately from the request adapter.
    A rejected admission is not a successful analysis or persisted access
    event. No retries; a client must explicitly submit a new operation.
    """
    def __init__(self, routes, *, max_admitted=16, per_route=4, wait_seconds=2.0,
                 clock=None):
        if (type(routes) is not tuple or not 1 <= len(routes) <= 32
                or type(max_admitted) is not int or not 1 <= max_admitted <= 64
                or type(per_route) is not int or not 1 <= per_route <= min(8, max_admitted)
                or type(wait_seconds) not in (int, float) or not 0 <= wait_seconds <= 5
                or (clock is not None and not callable(clock))):
            raise ValueError("invalid bounded coordinator configuration")
        self._global = BoundedSemaphore(max_admitted)
        self._wait = wait_seconds
        self._clock = clock if clock is not None else lambda: datetime.now(timezone.utc)
        self._lanes = {}
        scopes, files, dirs = set(), set(), set()
        for route in routes:
            if (type(route) is not PilotRoute or type(route.entry) is not PilotEntry
                    or type(route.store) is not PilotStore or type(route.handoff) is not LocalHandoff
                    or not callable(route.read_aggregates)):
                raise ValueError("invalid trusted route")
            plan_binding(route.entry)
            scope = route.entry.plan.scope
            if (type(scope) is not Scope or not _fictional(scope.tenant, "pilot-demo-")
                    or not _fictional(route.entry.pilot_id, "demo-")):
                raise ValueError("synthetic route required")
            # Resolve existing physical paths; inode also detects hardlink aliases.
            db = Path(route.store.path).resolve(strict=True)
            directory = route.handoff.directory.resolve(strict=True)
            identity = (db.stat().st_dev, db.stat().st_ino)
            if (not db.is_file() or not directory.is_dir() or db.parent == directory
                    or route.entry.pilot_id in self._lanes or scope in scopes
                    or identity in files or directory in dirs):
                raise ValueError("route journal, scope and head directory must be distinct")
            scopes.add(scope)
            files.add(identity)
            dirs.add(directory)
            self._lanes[route.entry.pilot_id] = _Lane(route, per_route)

    @contextmanager
    def _admitted(self, pilot_id):
        if type(pilot_id) is not str or pilot_id not in self._lanes:
            raise PermissionError("pilot access denied")
        lane = self._lanes[pilot_id]
        if not lane.slots.acquire(blocking=False):
            raise AdmissionRejected("pilot busy")
        admitted = False
        writer = False
        fd = None
        try:
            admitted = self._global.acquire(blocking=False)
            if not admitted:
                raise AdmissionRejected("pilot busy")
            deadline = monotonic() + self._wait
            writer = lane.writer.acquire(timeout=max(0., deadline-monotonic()))
            if not writer:
                raise AdmissionRejected("pilot busy")
            # Never unlink this file. All independent coordinator instances
            # (including separate processes) cooperate on the same inode.
            fd = os.open(lane.directory / "pilot-coordinator.lock",
                         os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise AdmissionRejected("pilot busy") from None
            yield lane.route
        finally:
            if fd is not None:
                os.close(fd)
            if writer:
                lane.writer.release()
            if admitted:
                self._global.release()
            lane.slots.release()

    @staticmethod
    def _ready(route):
        # A pending intent must be explicitly recovered, never silently retried.
        if route.handoff.pending_path.exists():
            raise RecoveryRequired("pilot recovery required")
        try:
            return route.handoff.checkpoint()
        except (OSError, ValueError, sqlite3.DatabaseError):
            raise RecoveryRequired("pilot recovery required") from None

    @staticmethod
    def _settled(route, expected):
        try:
            rec = route.handoff.settle(route.store)
            if rec.status != "committed" or rec.checkpoint != expected:
                raise ValueError("unexpected committed head")
        except (OSError, ValueError, sqlite3.DatabaseError):
            raise RecoveryRequired("pilot recovery required") from None

    def run(self, principal, pilot_id):
        with self._admitted(pilot_id) as route:
            current = self._ready(route)
            # Evaluate trusted time after waiting, including grant expiry.
            now = self._clock()
            def provider(entry):
                # Route is immutable in scope/ID; revisions may change through
                # trusted configure. Reject wrong journal mapping before read.
                if (entry.pilot_id != route.entry.pilot_id
                        or entry.plan.scope != route.entry.plan.scope):
                    raise ValueError("provider scope mismatch")
                return route.read_aggregates(entry)
            try:
                result = route.store.run(current, principal, pilot_id, now,
                    read_aggregates=provider, handoff_sink=route.handoff.stage)
            except (OSError, ValueError, sqlite3.DatabaseError):
                raise RecoveryRequired("pilot recovery required") from None
            self._settled(route, result.checkpoint)
            return result

    def configure(self, pilot_id, config, *, roles):
        if not isinstance(roles, (set, frozenset)) or "pilot_admin" not in roles:
            raise PermissionError("pilot admin required")
        with self._admitted(pilot_id) as route:
            scope = route.entry.plan.scope
            if (type(config) is not PilotConfig or len(config.registry) != 1
                    or config.registry[0].pilot_id != pilot_id
                    or config.registry[0].plan.scope != scope
                    or any(m.tenant != scope.tenant for m in config.memberships)
                    or any(g.pilot_id != pilot_id for g in config.grants)):
                raise ValueError("configuration outside trusted route")
            current = self._ready(route)
            head = route.store.configure(current, config, roles=roles,
                                         handoff_sink=route.handoff.stage)
            self._settled(route, head)
            return head

    def recover(self, pilot_id, *, roles):
        """Explicit trusted operator settlement only. No provider or result."""
        if not isinstance(roles, (set, frozenset)) or "pilot_admin" not in roles:
            raise PermissionError("pilot admin required")
        with self._admitted(pilot_id) as route:
            try:
                return route.handoff.settle(route.store)
            except (OSError, ValueError, sqlite3.DatabaseError):
                raise RecoveryRequired("pilot recovery required") from None
