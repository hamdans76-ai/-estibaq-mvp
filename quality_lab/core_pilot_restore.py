"""Stage 9 local backup/restore and schema rehearsal for the synthetic pilot.

Only dedicated lab SQLite journals. Independent trusted head and manifest pin,
store key and operator-controlled directories required. Never overwrite a DB,
infer a trusted head, replace production, or accept an older recovery point.
"""
from contextlib import closing
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import sqlite3
from time import perf_counter_ns

from quality_lab.core_pilot_store import _head, _canonical, _hex

MAX_DB_BYTES=64*1024*1024
MAX_MANIFEST_BYTES=4096
SCHEMA="estibaq-pilot-backup-v1"
INDEX="pilot_event_kind_v2"


@dataclass(frozen=True)
class BackupReceipt:
    checkpoint: tuple
    manifest_sha256: str
    database_bytes: int
    elapsed_ms: float


@dataclass(frozen=True)
class RestoreReceipt:
    checkpoint: tuple
    database_bytes: int
    elapsed_ms: float


def _ms(start):
    return round((perf_counter_ns()-start)/1_000_000,3)


def _regular(path):
    p=Path(path)
    if p.is_symlink() or not p.is_file():
        raise ValueError("regular lab file required")
    return p


def _db_size(path):
    n=_regular(path).stat().st_size
    if not 0<n<=MAX_DB_BYTES:
        raise ValueError("invalid backup database size")
    return n


def _sha(path):
    with _regular(path).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def _sync_dir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _sync_file(path):
    with Path(path).open("rb") as f:
        os.fsync(f.fileno())


def _readonly(path):
    return sqlite3.connect(_regular(path).resolve().as_uri()+"?mode=ro",uri=True,timeout=5)


def _manifest_mac(store,body):
    # Distinct domain; chain key already binds logical store identity.
    return hmac.new(store._chain_key,b"pilot-backup-manifest-v1\x00"+_canonical(body).encode(),
                    hashlib.sha256).hexdigest()


def _check_schema(db,*,allow_migrated=False):
    if db.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:
        raise ValueError("SQLite integrity check failed")
    version=db.execute("PRAGMA user_version").fetchone()[0]
    allowed={("table","pilot_events_v1")}
    if allow_migrated and version==2:
        allowed.add(("index",INDEX))
    elif version!=0:
        raise ValueError("unexpected lab schema version")
    objects=set(db.execute("SELECT type,name FROM sqlite_master"))
    if objects!=allowed:
        raise ValueError("not a dedicated expected pilot journal schema")
    cols=db.execute("PRAGMA table_info(pilot_events_v1)").fetchall()
    if [(c[1],c[2],c[3],c[5]) for c in cols]!=[("seq","INTEGER",0,1),("entry","TEXT",1,0)]:
        raise ValueError("unexpected pilot journal columns")
    if version==2:
        sql=db.execute("SELECT sql FROM sqlite_master WHERE type='index' AND name=?",(INDEX,)).fetchone()
        if sql is None or sql[0]!="CREATE INDEX pilot_event_kind_v2 ON pilot_events_v1(json_extract(entry,'$.event.kind'))":
            raise ValueError("unexpected rehearsal index")
    return version


def _verify_database(store,path,checkpoint,*,allow_migrated=False):
    _db_size(path)
    try:
        with closing(_readonly(path)) as db:
            version=_check_schema(db,allow_migrated=allow_migrated)
            store._load(db,_head(checkpoint))
            return version
    except sqlite3.DatabaseError:
        raise ValueError("invalid lab database") from None


def _exclusive_file(path):
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)


def backup_store(store,checkpoint,bundle):
    """SQLite online backup into a new local bundle, verify exact trusted head.

    Publish signed manifest only after copy verification and fsync. Caller
    retains independent digest; incomplete bundle is not accepted for restore.
    """
    start=perf_counter_ns()
    checkpoint=_head(checkpoint)
    source=Path(store.path)
    _verify_database(store,source,checkpoint)
    root=Path(bundle)
    root.mkdir(mode=0o700,exist_ok=False)
    data=root/"pilot.sqlite"
    manifest=root/"manifest.json"
    _exclusive_file(data)
    with closing(_readonly(source)) as src, closing(sqlite3.connect(data,timeout=5)) as dst:
        # SQLite backup API, not a filesystem copy of a live database.
        src.backup(dst)
        if dst.execute("PRAGMA journal_mode=DELETE").fetchone()[0].lower()!="delete":
            raise ValueError("standalone backup journal mode required")
    size=_db_size(data)
    _verify_database(store,data,checkpoint)
    _sync_file(data)
    body=dict(schema=SCHEMA,checkpoint=list(checkpoint),database_sha256=_sha(data),
              database_bytes=size,schema_version=0)
    signed=dict(body=body,mac=_manifest_mac(store,body))
    raw=_canonical(signed).encode()
    _exclusive_file(manifest)
    with manifest.open("wb") as f:
        f.write(raw);f.flush();os.fsync(f.fileno())
    _sync_dir(root)
    _sync_dir(root.parent)
    return BackupReceipt(checkpoint,hashlib.sha256(raw).hexdigest(),size,_ms(start))


def verify_backup(store,checkpoint,bundle,pinned_manifest):
    """Require independently trusted latest head and exact manifest digest."""
    checkpoint=_head(checkpoint)
    if not _hex(pinned_manifest):
        raise ValueError("trusted backup manifest pin required")
    root=Path(bundle)
    if root.is_symlink() or not root.is_dir() or {p.name for p in root.iterdir()}!={"pilot.sqlite","manifest.json"}:
        raise ValueError("incomplete or unexpected backup bundle")
    with _regular(root/"manifest.json").open("rb") as f:
        raw=f.read(MAX_MANIFEST_BYTES+1)
    if len(raw)>MAX_MANIFEST_BYTES or hashlib.sha256(raw).hexdigest()!=pinned_manifest:
        raise ValueError("backup manifest digest mismatch")
    try:
        signed=json.loads(raw)
        b=signed["body"]
        if (type(signed) is not dict or set(signed)!={"body","mac"} or not _hex(signed["mac"])
                or type(b) is not dict or set(b)!={"schema","checkpoint","database_sha256","database_bytes","schema_version"}
                or b["schema"]!=SCHEMA or type(b["checkpoint"]) is not list
                or _head(tuple(b["checkpoint"]))!=checkpoint or type(b["schema_version"]) is not int
                or b["schema_version"]!=0 or not _hex(b["database_sha256"])
                or type(b["database_bytes"]) is not int or not 0<b["database_bytes"]<=MAX_DB_BYTES
                or raw!=_canonical(signed).encode()
                or not hmac.compare_digest(signed["mac"],_manifest_mac(store,b))):
            raise ValueError()
    except (KeyError,TypeError,ValueError,RecursionError,UnicodeError):
        raise ValueError("invalid backup manifest or recovery point") from None
    data=root/"pilot.sqlite"
    if _db_size(data)!=b["database_bytes"] or _sha(data)!=b["database_sha256"]:
        raise ValueError("backup database digest mismatch")
    _verify_database(store,data,checkpoint)
    return b


def restore_backup(store,checkpoint,bundle,pinned_manifest,target):
    """Restore only to an exclusive new target file; never overwrite or promote."""
    start=perf_counter_ns()
    checkpoint=_head(checkpoint)
    body=verify_backup(store,checkpoint,bundle,pinned_manifest)
    dest=Path(target)
    if dest.resolve()==Path(store.path).resolve() or dest.resolve()==(Path(bundle)/"pilot.sqlite").resolve():
        raise ValueError("restore target must be a separate new file")
    _exclusive_file(dest)
    # Already verified static file; copy then independently verify target.
    with _regular(Path(bundle)/"pilot.sqlite").open("rb") as src, dest.open("wb") as out:
        remaining=body["database_bytes"]
        while remaining:
            chunk=src.read(min(remaining,1024*1024))
            if not chunk:
                raise ValueError("backup changed during restore")
            out.write(chunk)
            remaining-=len(chunk)
        if src.read(1):
            raise ValueError("backup changed during restore")
        out.flush();os.fsync(out.fileno())
    if _db_size(dest)!=body["database_bytes"] or _sha(dest)!=body["database_sha256"]:
        raise ValueError("restored database digest mismatch")
    _verify_database(store,dest,checkpoint)
    _sync_dir(dest.parent)
    return RestoreReceipt(checkpoint,body["database_bytes"],_ms(start))


class SimulatedMigrationFailure(RuntimeError):
    """Deliberate fault used only in isolated rehearsal."""


def rehearse_migration(store,checkpoint,clone,*,simulate_failure=False):
    """Transactional compatible index + schema-version change on restored clone.

    Does not change the journal schema or promote the clone. A deliberate
    failure after DDL tests SQLite rollback. This is a rehearsal migration,
    not an approved production schema change.
    """
    start=perf_counter_ns()
    checkpoint=_head(checkpoint)
    clone=Path(clone)
    if _regular(clone).samefile(_regular(store.path)):
        raise ValueError("migration must use a separate restored clone")
    _verify_database(store,clone,checkpoint)
    with closing(sqlite3.connect(clone,timeout=5)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        _check_schema(db)
        store._load(db,checkpoint)
        db.execute("CREATE INDEX pilot_event_kind_v2 ON pilot_events_v1(json_extract(entry,'$.event.kind'))")
        db.execute("PRAGMA user_version=2")
        _check_schema(db,allow_migrated=True)
        store._load(db,checkpoint)
        if simulate_failure:
            raise SimulatedMigrationFailure("isolated failure after schema change")
    _verify_database(store,clone,checkpoint,allow_migrated=True)
    return _ms(start)


def verify_clone(store,checkpoint,clone,*,migrated=False):
    if _regular(clone).samefile(_regular(store.path)):
        raise ValueError("separate rehearsal clone required")
    actual=_verify_database(store,clone,checkpoint,allow_migrated=migrated)
    return actual==(2 if migrated else 0)
