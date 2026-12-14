"""Offline recovery's cooperating-writer exclusion boundary.

This module does not yet authorize or execute recovery. It must not be used to
release an interrupted assignment. Configuration is trusted deployment state,
not a value supplied by a recovery request. No database is provisioned or
migrated by this module.
"""
from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat

from iot import f03_schema
from iot.f02_b1_preflight import _private_sandbox, _without_symlinks, sandbox_startup_lock
from iot.f02_database import DB_NAME


class RecoveryRefused(f03_schema.OwnershipRecordError):
    pass


@dataclass(frozen=True)
class RecoveryStores:
    """Trusted configured store identities; never infer them from a request."""
    assignment: f03_schema.LedgerAssignment
    f02_root: Path
    f02_identity: str
    owner_path: Path
    owner_identity: str
    owner_schema_sha256: str


def _identity(path):
    path = _without_symlinks(Path(path))
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.geteuid():
        raise RecoveryRefused('store must be an owned singly linked regular file')
    return f'{st.st_dev}:{st.st_ino}'


def _owner_schema_digest(conn):
    rows = conn.execute("SELECT type,name,tbl_name,sql FROM sqlite_schema "
                        "WHERE sql IS NOT NULL ORDER BY type,name").fetchall()
    return hashlib.sha256(json.dumps(rows, separators=(',', ':'), ensure_ascii=True).encode()).hexdigest()


class RecoveryExclusion:
    """F03 flock, F02 flock, then F03/F02/owner SQLite writer reservations.

    Bounded lock acquisition, same entering thread owns each connection; all
    held until exit and rolled back, without using store initialization APIs.
    This is not an atomic transaction across databases or an authorization.
    """
    def __init__(self, stores: RecoveryStores, *, timeout_s=0.5):
        if not isinstance(stores, RecoveryStores) or not isinstance(stores.assignment, f03_schema.LedgerAssignment):
            raise RecoveryRefused('trusted explicit store assignment required')
        if type(timeout_s) not in (int, float) or not 0 <= timeout_s <= 5:
            raise RecoveryRefused('recovery lock timeout out of bounds')
        self.stores=stores; self.timeout_s=float(timeout_s); self._stack=None
        self.f03=None; self.f02=None; self.owner=None; self._used=False

    def __enter__(self):
        if self._used:
            raise RecoveryRefused('recovery exclusion cannot be reused')
        self._used=True
        s=self.stores
        root=f03_schema._check_owned_directory(s.assignment.root)
        f02_root=_private_sandbox(s.f02_root)
        owner_path=_without_symlinks(Path(s.owner_path))
        parent=owner_path.parent.stat()
        if parent.st_uid != os.geteuid() or parent.st_mode & 0o077:
            raise RecoveryRefused('owner store directory must be privately owned')
        f03_path=root/f03_schema.LEDGER_FILENAME; f02_path=f02_root/DB_NAME
        paths=(f03_path,f02_path,owner_path)
        ids=tuple(_identity(p) for p in paths)
        expected=(s.assignment.identity,s.f02_identity,s.owner_identity)
        if ids != expected or len(set(ids)) != len(ids):
            raise RecoveryRefused('store identity mismatch or aliased stores')
        stack=ExitStack()
        try:
            stack.enter_context(f03_schema.ownership_lock(root))
            stack.enter_context(sandbox_startup_lock(f02_root,blocking=False))
            connections=[]
            for path, expected_id in zip(paths,expected):
                if _identity(path) != expected_id:
                    raise RecoveryRefused('store changed before opening')
                conn=sqlite3.connect(path.as_uri()+'?mode=rw',uri=True,
                                     timeout=self.timeout_s,isolation_level=None)
                stack.callback(conn.close)
                conn.execute('PRAGMA foreign_keys=ON')
                conn.execute('PRAGMA busy_timeout='+str(int(self.timeout_s*1000)))
                conn.execute('BEGIN IMMEDIATE')
                conn.execute('PRAGMA query_only=ON')
                if _identity(path) != expected_id:
                    raise RecoveryRefused('store changed after opening')
                connections.append(conn)
            f03,f02,owner=connections
            f03_schema.validate(f03,expected_schema_version=s.assignment.schema_version)
            env=f03.execute("SELECT environment FROM f03_ledger_meta WHERE component='f03_command_ledger'").fetchone()
            if env != (s.assignment.environment,):
                raise RecoveryRefused('F03 assignment environment mismatch')
            from iot.f02_schema import validate_schema
            from iot.f02_registry_extension import validate_extension
            from iot.f02_b23_validation import validate_boundary
            from iot.f02_sessions import validate_replay
            validate_schema(f02,expected_environment=s.assignment.environment)
            validate_extension(f02)
            validate_boundary(f02,required=True)
            validate_replay(f02,environment=s.assignment.environment)
            if _owner_schema_digest(owner) != s.owner_schema_sha256:
                raise RecoveryRefused('owner schema identity mismatch')
            for conn in connections:
                if conn.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                    raise RecoveryRefused('store integrity check failed')
                if conn.execute('PRAGMA foreign_key_check').fetchone() is not None:
                    raise RecoveryRefused('store foreign key check failed')
            self._paths=paths; self._expected=expected
            self._stack=stack.pop_all(); self.f03,self.f02,self.owner=connections
            return self
        except BaseException:
            stack.close()
            raise

    def state_token(self):
        """Bounded-to-held-lock change detector, not a complete reviewed packet.

        SQLite iterdump emits logical table content and schema from the held
        connections. This does not establish provenance, sender quiescence or
        the completeness of external artifacts.
        """
        if self._stack is None:
            raise RecoveryRefused('writer exclusion must be held')
        if tuple(_identity(p) for p in self._paths) != self._expected:
            raise RecoveryRefused('store identity changed during exclusion')
        digest=hashlib.sha256()
        assignment=self.stores.assignment
        configuration={'f03_root':str(assignment.root),'f03_identity':assignment.identity,
                       'environment':assignment.environment,'schema_version':assignment.schema_version,
                       'f02_root':str(self.stores.f02_root),'f02_identity':self.stores.f02_identity,
                       'owner_path':str(self.stores.owner_path),'owner_identity':self.stores.owner_identity,
                       'owner_schema_sha256':self.stores.owner_schema_sha256}
        digest.update(json.dumps(configuration,sort_keys=True,separators=(',',':')).encode('utf-8'))
        from iot.f02_database import RECORD
        from iot.f03_owned_recovery_inspection import _read_source
        for root,name in ((assignment.root,f03_schema.OWNERSHIP_RECORD),(self.stores.f02_root,RECORD)):
            dirfd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|getattr(os,'O_NOFOLLOW',0))
            try: metadata,_=_read_source(dirfd,name,required=True)
            finally: os.close(dirfd)
            digest.update(name.encode('utf-8')+b'\0'+metadata['sha256'].encode('ascii'))
        for name,conn in (('f03',self.f03),('f02',self.f02),('owner',self.owner)):
            digest.update(name.encode('ascii')+b'\0')
            for line in conn.iterdump():
                data=line.encode('utf-8')
                digest.update(len(data).to_bytes(8,'big'));digest.update(data)
        return digest.hexdigest()

    def __exit__(self, *exc):
        if self._stack is not None:
            self._stack.close(); self._stack=None
            self.f03=self.f02=self.owner=None
        return False
