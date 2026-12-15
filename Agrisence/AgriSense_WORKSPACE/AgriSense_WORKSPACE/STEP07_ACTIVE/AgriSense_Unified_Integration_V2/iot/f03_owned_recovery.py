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

    def review_coupled(self, binding):
        return _review_coupled(self, binding)

    def __exit__(self, *exc):
        if self._stack is not None:
            self._stack.close(); self._stack=None
            self.f03=self.f02=self.owner=None
        return False


# D50: review-only boundary. This deliberately supplies no recovery executor or
# admission capability. A verified signature is not a consumed authorization.
_REVIEW_FORMAT = 'f04-coupled-review/1'
_AUTH_DOMAIN = 'f04-coupled-review-authorization/1'
_REVIEW_ACTION = 'recover_ownership_only'
_REVIEW_POLICY = 'f04-coupled-review-policy/1'
_UNREVIEWABLE = 'CONTRADICTORY_OR_UNREVIEWABLE_STATE'


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False).encode('ascii')


def _validated_ed25519_public_key(pem):
    """Require the canonical SubjectPublicKeyInfo form of an Ed25519 key."""
    import base64
    if not isinstance(pem, bytes) or len(pem) > 256:
        raise RecoveryRefused('configured recovery public key is invalid')
    lines = pem.splitlines()
    if len(lines) != 3 or lines[0] != b'-----BEGIN PUBLIC KEY-----' or lines[2] != b'-----END PUBLIC KEY-----':
        raise RecoveryRefused('configured recovery public key is invalid')
    try:
        der = base64.b64decode(lines[1], validate=True)
    except ValueError as exc:
        raise RecoveryRefused('configured recovery public key is invalid') from exc
    if len(der) != 44 or der[:12] != bytes.fromhex('302a300506032b6570032100'):
        raise RecoveryRefused('configured recovery public key must be Ed25519')
    return b'-----BEGIN PUBLIC KEY-----\n' + base64.b64encode(der) + b'\n-----END PUBLIC KEY-----\n'


class SupervisedRecoveryBinding:
    """Launch-time cooperating deployment binding, not a recovery request.

    The trusted caller configures the supported supervised gateway AND its
    review key before starting it. Only that exact direct child, after pidfd
    death confirmation, is eligible for inspection. This is an in-memory,
    same-supervisor qualification boundary, not durable deployment identity
    and not an authentication boundary against hostile same-UID Python.
    """
    def __init__(self, *, assignment, gateway_config, review_public_key):
        if not isinstance(assignment, f03_schema.LedgerAssignment):
            raise RecoveryRefused('configured F03 assignment required')
        if type(gateway_config) is not dict:
            raise RecoveryRefused('configured gateway required')
        try:
            # Round-trip so subsequent caller mutations cannot select stores or key.
            config = json.loads(_canonical(gateway_config))
            f02_root = _private_sandbox(Path(config['f02_root']))
            owner_path = _without_symlinks(Path(config['domain_config']['owner_db']))
            if assignment.environment != 'broker' or not config['domain_factory']:
                raise ValueError('unsupported gateway configuration')
        except (KeyError, TypeError, ValueError) as exc:
            raise RecoveryRefused('configured gateway/store relationship missing') from exc
        owner = sqlite3.connect(owner_path.as_uri()+'?mode=ro', uri=True)
        try:
            owner_digest = _owner_schema_digest(owner)
        finally:
            owner.close()
        self._stores = RecoveryStores(assignment, f02_root, _identity(f02_root/DB_NAME),
                                      owner_path, _identity(owner_path), owner_digest)
        self._config_bytes = _canonical(config)
        self._public_key = _validated_ed25519_public_key(review_public_key)
        self._process = None
        self._started = False

    def start(self, *, stdout=None, stderr=None):
        """Launch the only gateway this configuration can ever review."""
        if self._started:
            raise RecoveryRefused('configured gateway may only be started once')
        self._started = True
        from iot.f04_gateway_supervision import start_gateway
        self._process = start_gateway(assignment=self._stores.assignment,
            config=json.loads(self._config_bytes), stdout=stdout, stderr=stderr)
        return self._process

    def _assert_terminated(self):
        import select
        process = self._process
        if (process is None or process._disposed or not process.death_confirmed or
                process.process.poll() is None or
                'BROKER_SUBSCRIPTIONS_READY' not in process.observations):
            raise RecoveryRefused('configured supervised sender is not confirmed terminated')
        try:
            ready, _, _ = select.select([process.pidfd], [], [], 0)
        except (OSError, ValueError) as exc:
            raise RecoveryRefused('supervisor pidfd is not available') from exc
        if not ready:
            raise RecoveryRefused('supervisor pidfd does not confirm termination')
        return process.process.pid

    def exclusion(self, *, timeout_s=0.5):
        """Return the bound exclusion; a requester cannot substitute store paths."""
        self._assert_terminated()
        return RecoveryExclusion(self._stores, timeout_s=timeout_s)


def _safe_record(root, name):
    from iot.f03_owned_recovery_inspection import _read_source, _no_duplicate_keys
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0))
    try:
        metadata, data = _read_source(fd, name, required=True, capture=True)
    finally:
        os.close(fd)
    try:
        value = json.loads(data, object_pairs_hook=_no_duplicate_keys)
    except (ValueError, UnicodeError) as exc:
        raise RecoveryRefused('invalid interrupted ownership record') from exc
    if type(value) is not dict:
        raise RecoveryRefused('invalid interrupted ownership record')
    return value, metadata['sha256']


def _review_scalar(value):
    import base64
    if isinstance(value, bytes):
        return {'sqlite_blob_base64': base64.b64encode(value).decode('ascii')}
    if value is None or type(value) in (str, int, float):
        return value
    raise RecoveryRefused('unsupported SQLite value in review')


def _review_database(conn):
    """Capture all persistent SQL schema and table content, without writes."""
    result = []
    objects = conn.execute("SELECT type,name,tbl_name,sql FROM sqlite_schema "
                           "WHERE sql IS NOT NULL ORDER BY type,name").fetchall()
    for typ, name, table, sql in objects:
        entry = {'type': typ, 'name': name, 'table': table, 'sql': sql}
        if typ == 'table':
            quoted = '"' + name.replace('"', '""') + '"'
            cursor = conn.execute('SELECT * FROM ' + quoted)
            entry['columns'] = [d[0] for d in cursor.description]
            rows = [[_review_scalar(v) for v in row] for row in cursor]
            rows.sort(key=_canonical)
            entry['rows'] = rows
        result.append(entry)
    return result



def _observed_pump_semantics(f03, owner):
    """Validate supported stored pump facts; never reconcile or invent totals.

    This is intentionally not a complete provenance/accounting audit. Each
    selected accounting scalar is checked by the existing owner validator;
    it is not summed or claimed as delivered. Issued RUN wire is revalidated
    by the existing F03/F01 boundary where present.
    """
    from services.pump_simulation import PumpSimulation, NON_TERMINAL_STATES
    from iot.f03_connected import _durable_run_for_operation, _revalidated_command
    observations = []
    commands = f03.execute("SELECT command_id,operation_id,operation_version,resource_key,wire_sha256 "
                           "FROM f03_command_ledger WHERE intent='pump_run' ORDER BY command_id").fetchall()
    for command_id, operation_id, version, resource_key, wire_sha in commands:
        row = owner.execute("SELECT resource_key,status,version,reservation_ml,delivered_ml,uncertain_ml,payload "
                            "FROM pump_simulation_operations WHERE operation_id=?", (operation_id,)).fetchone()
        if row is None:
            raise RecoveryRefused('pump command has no owner operation')
        try:
            record = json.loads(row[6])
            if type(record) is not dict:
                raise ValueError('operation payload is not an object')
            for name, actual in zip(('resource_key','status','version','reservation_ml','delivered_ml','uncertain_ml'),row[:6]):
                if record.get(name) != actual:
                    raise ValueError('owner operation relational/payload mismatch: '+name)
            if (row[0] != resource_key or type(row[2]) is not int or
                    type(record.get('version')) is not int or row[2] < version):
                raise ValueError('command/owner operation identity mismatch')
            quantity = PumpSimulation._selected_accounting_value(record)
            if wire_sha is not None:
                run = _durable_run_for_operation(f03, operation_id)
                if run['command_id'] != command_id:
                    raise ValueError('issued command correlation mismatch')
                _revalidated_command(f03, run)
        except Exception as exc:
            raise RecoveryRefused('pump command/owner semantic validation failed') from exc
        field = ('reservation_ml' if row[1] in NON_TERMINAL_STATES else
                 'delivered_ml' if row[1] == 'confirmed' else 'uncertain_ml')
        observations.append({'command_id': command_id, 'operation_id': operation_id,
            'owner_status': row[1], 'owner_version': row[2], 'accounting_field': field,
            'stored_accounting_value': quantity, 'issued_wire_revalidated': wire_sha is not None})
    return observations

def _review_coupled(self, binding):
    """Capture a conservative, explicitly unreviewable packet under all locks.

    The snapshot and existing validators are real. Until complete receipt
    provenance and owner accounting semantics are validated this boundary never
    declares a state consistent or eligible for a recovery authorization.
    """
    if self._stack is None or type(binding) is not SupervisedRecoveryBinding:
        raise RecoveryRefused('bound held recovery exclusion required')
    if self.stores != binding._stores:
        raise RecoveryRefused('configured store assignment mismatch')
    sender_pid = binding._assert_terminated()
    if tuple(_identity(p) for p in self._paths) != self._expected:
        raise RecoveryRefused('store identity changed during review')
    from iot.f02_database import RECORD, _record_read
    f03_record, f03_hash = _safe_record(self.stores.assignment.root, f03_schema.OWNERSHIP_RECORD)
    f02_record, f02_hash = _safe_record(self.stores.f02_root, RECORD)
    if _record_read(self.stores.f02_root/RECORD) != f02_record:
        raise RecoveryRefused('F02 provisioning record changed during review')
    import iot.f02c_schema as f02c_schema
    if f02c_schema.extension_present(self.f02):
        f02c_schema.validate_extension(self.f02)
    if f03_record.get('state') != 'active' or f03_record.get('holder_pid') != sender_pid:
        raise RecoveryRefused('interrupted F03 holder does not match supervised sender')
    runtime = f02_record.get('managed_runtime')
    if (f02_record.get('state') != 'ready' or
            f02_record.get('environment') != self.stores.assignment.environment or
            type(runtime) is not dict or runtime.get('state') != 'active' or
            type(runtime.get('generation')) is not int or runtime['generation'] < 1):
        raise RecoveryRefused('F02 interrupted managed ownership is inconsistent')
    # This rejects an existing incomplete or malformed F03 journal; no journal
    # is created and no ordinary admission state is changed.
    journal_tail = f03_schema._assert_completed_recovery_journal(self.stores.assignment.root)
    if f03_record.get('recovery_journal_tail') != journal_tail:
        raise RecoveryRefused('F03 recovery journal binding is missing or changed')
    observations = _observed_pump_semantics(self.f03, self.owner)
    attempts = [list(row) for row in self.f03.execute(
        'SELECT command_id,attempt_no,state,reserved_at_utc,sent_at_utc '
        'FROM f03_command_outbox ORDER BY command_id,attempt_no')]
    unresolved = [row for row in attempts if row[3] is not None and row[4] is None]
    for row in attempts:
        if row[2] == 'SENT' and (row[3] is None or row[4] is None):
            raise RecoveryRefused('contradictory outbox send history')
        if row[3] is not None:
            issued = self.f03.execute('SELECT wire_sha256 FROM f03_command_ledger WHERE command_id=?',
                                      (row[0],)).fetchone()
            if issued is None or issued[0] is None:
                raise RecoveryRefused('reserved publication lacks issued wire identity')
    assignment = self.stores.assignment
    packet = {'format': _REVIEW_FORMAT, 'policy': _REVIEW_POLICY,
        'action': _REVIEW_ACTION, 'disposition': _UNREVIEWABLE,
        'eligible_for_authorization': False,
        'unreviewed': ['receipt_and_owner_provenance', 'exact_owner_accounting',
                       'configured_domain_factory_store_binding', 'external_f04_artifacts'],
        'assignment': {'f03_root': str(assignment.root), 'f03_identity': assignment.identity,
            'environment': assignment.environment, 'schema_version': assignment.schema_version,
            'f02_root': str(self.stores.f02_root), 'f02_identity': self.stores.f02_identity,
            'owner_path': str(self.stores.owner_path), 'owner_identity': self.stores.owner_identity,
            'owner_schema_sha256': self.stores.owner_schema_sha256},
        'gateway_config_sha256': hashlib.sha256(binding._config_bytes).hexdigest(),
        'authority_sha256': hashlib.sha256(binding._public_key).hexdigest(),
        'sender': {'pid': sender_pid, 'supervised_death_confirmed': True},
        'records': {'f03': f03_record, 'f03_sha256': f03_hash,
                    'f02': f02_record, 'f02_sha256': f02_hash},
        'unresolved_possible_publications': unresolved,
        'validated_pump_observations': observations,
        'databases': {'f03': _review_database(self.f03), 'f02': _review_database(self.f02),
                      'owner': _review_database(self.owner)}}
    encoded = _canonical(packet)
    if len(encoded) > 16 * 1024 * 1024:
        raise RecoveryRefused('review packet exceeds supported size; no truncation permitted')
    return encoded



def verify_coupled_review_signature(exclusion, binding, authorization):
    """Re-review while locked and verify external Ed25519 input, without consuming it.

    The return value never grants or consumes recovery authority. In particular,
    this incremental implementation classifies the review unreviewable pending
    semantic validation; the verifier exposes signature validity, not permission.
    """
    import base64
    import re
    import subprocess
    import time
    # Time is observed by the verifier, never chosen by the requester.
    now = int(time.time())
    packet = exclusion.review_coupled(binding)
    if type(authorization) is not dict or set(authorization) != {'payload', 'signature_base64'}:
        raise RecoveryRefused('missing or malformed signed authorization')
    payload = authorization['payload']
    fields = {'domain', 'review_sha256', 'authority_sha256', 'action', 'policy',
              'authorization_id', 'issued', 'expires'}
    if type(payload) is not dict or set(payload) != fields:
        raise RecoveryRefused('malformed authorization payload')
    if (payload['domain'] != _AUTH_DOMAIN or payload['action'] != _REVIEW_ACTION or
        payload['policy'] != _REVIEW_POLICY or
        payload['review_sha256'] != hashlib.sha256(packet).hexdigest() or
        payload['authority_sha256'] != hashlib.sha256(binding._public_key).hexdigest()):
        raise RecoveryRefused('authorization does not match fresh review or authority')
    if (not isinstance(payload['authorization_id'], str) or
            re.fullmatch('[0-9a-f]{64}', payload['authorization_id']) is None):
        raise RecoveryRefused('invalid authorization identity')
    if (type(now) is not int or type(payload['issued']) is not int or
            type(payload['expires']) is not int or
            not payload['issued'] <= now < payload['expires']):
        raise RecoveryRefused('authorization expired or not yet valid')
    try:
        signature = base64.b64decode(authorization['signature_base64'], validate=True)
    except (ValueError, TypeError) as exc:
        raise RecoveryRefused('invalid signature encoding') from exc
    if len(signature) != 64:
        raise RecoveryRefused('invalid signature length')
    fds = []
    try:
        for name, content in (('key', binding._public_key), ('payload', _canonical(payload)),
                              ('signature', signature)):
            fd = os.memfd_create('f04-review-'+name, flags=os.MFD_CLOEXEC)
            fds.append(fd)
            with os.fdopen(os.dup(fd), 'wb') as out:
                out.write(content)
            os.lseek(fd, 0, os.SEEK_SET)
        result = subprocess.run(['openssl', 'pkeyutl', '-verify', '-pubin', '-rawin',
            '-inkey', f'/proc/self/fd/{fds[0]}', '-in', f'/proc/self/fd/{fds[1]}',
            '-sigfile', f'/proc/self/fd/{fds[2]}'], pass_fds=tuple(fds),
            capture_output=True, timeout=10)
        if result.returncode:
            raise RecoveryRefused('authorization signature refused')
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RecoveryRefused('signature verifier unavailable') from exc
    finally:
        for fd in fds:
            os.close(fd)
    return {'signature_verified': True, 'fresh_review_sha256': hashlib.sha256(packet).hexdigest(),
            'eligible_for_authorization': False, 'authorization_consumed': False,
            'recovery_permitted': False}
