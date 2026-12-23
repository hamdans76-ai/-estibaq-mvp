"""Linux/local synthetic handoff file helper.

Use a separate trusted directory, existing trusted checkpoint and single
serialized operator. Files are not a protected checkpoint service; the caller
must protect key, directory, head integrity and independent backups. No cloud,
credentials, result payload, or automatic trust of a database head.
"""
import json
import os
from pathlib import Path
import tempfile

from quality_lab.core_pilot_store import _head, _canonical

MAX_FILE_BYTES = 4096


class LocalHandoff:
    def __init__(self,directory):
        self.directory=Path(directory)
        if not self.directory.is_dir():
            raise ValueError("trusted handoff directory required")
        self.head_path=self.directory/"pilot-checkpoint.json"
        self.pending_path=self.directory/"pilot-pending.json"

    def _sync_dir(self):
        fd=os.open(self.directory,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def _write(self,path,data,*,exclusive):
        raw=_canonical(data).encode()
        if len(raw)>MAX_FILE_BYTES:
            raise ValueError("handoff file too large")
        fd,name=tempfile.mkstemp(prefix=".pilot-handoff-",dir=self.directory)
        tmp=Path(name)
        try:
            with os.fdopen(fd,"wb") as file:
                file.write(raw)
                file.flush()
                os.fsync(file.fileno())
            if exclusive:
                # Same-filesystem atomic no-clobber publication.
                os.link(tmp,path)
                tmp.unlink()
            else:
                os.replace(tmp,path)
            self._sync_dir()
        finally:
            tmp.unlink(missing_ok=True)

    @staticmethod
    def _read(path):
        with path.open("rb") as f:
            raw=f.read(MAX_FILE_BYTES+1)
        if len(raw)>MAX_FILE_BYTES:
            raise ValueError("handoff file too large")
        try:
            return json.loads(raw)
        except (ValueError,UnicodeError,RecursionError):
            raise ValueError("invalid handoff file") from None

    def initialize(self,checkpoint):
        """Operator-supplied trusted checkpoint; never discover from SQLite."""
        if self.pending_path.exists():
            raise ValueError("pending intent exists; independent trusted checkpoint required")
        self._write(self.head_path,list(_head(checkpoint)),exclusive=True)

    def checkpoint(self):
        data=self._read(self.head_path)
        if type(data) is not list:
            raise ValueError("invalid external checkpoint")
        return _head(tuple(data))

    def stage(self,ticket):
        """Trusted sink passed to PilotStore; fsync before SQLite commit."""
        if type(ticket) is not dict:
            raise ValueError("invalid handoff ticket")
        # Require the exact independently initialized current head.
        current=self.checkpoint()
        try:
            if list(current)!=ticket["body"]["base"]:
                raise ValueError("pending base differs from external checkpoint")
        except (KeyError,TypeError):
            raise ValueError("invalid handoff ticket") from None
        self._write(self.pending_path,ticket,exclusive=True)

    def pending(self):
        return self._read(self.pending_path)

    def settle(self,store):
        """Verify exact pending intent against DB and trusted file; no replay.

        Persist acknowledged checkpoint before deleting pending intent. If a
        crash occurs between those steps, a retry confirms the exact next head.
        On any conflict or corruption, preserve pending and fail closed.
        """
        current=self.checkpoint()
        ticket=self.pending()
        rec=store.recover_handoff(current,ticket)
        if rec.checkpoint!=current:
            self._write(self.head_path,list(rec.checkpoint),exclusive=False)
        # The operator must serialize writes/settlement of this directory.
        if self.pending()!=ticket:
            raise ValueError("pending ticket changed")
        self.pending_path.unlink()
        self._sync_dir()
        return rec
