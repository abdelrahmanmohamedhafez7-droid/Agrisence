"""Offline recovery's cooperating-writer exclusion and complete coupled review boundary.

This module implements:
- Bounded exclusive lock acquisition across F03, F02, and the configured owner
  database (``RecoveryExclusion``) in deterministic order with ``PRAGMA query_only=ON``.
- Launch-time factory-to-store binding (``SupervisedRecoveryBinding``) that wraps
  the supervised gateway entry to validate instantiated domain adapters and their
  actual runtime SQLite stores (including live ``PRAGMA database_list`` identity,
  schema digest, resource scope, and trusted farm timezone semantics) BEFORE
  enabling effecting MQTT dispatch, and freezes trusted external F04 artifact
  bindings before gateway start.
- Complete authoritative offline coupled review (``RecoveryExclusion.review_coupled``)
  across all four review boundaries:
    1. Factory-to-store binding and timezone/scope consistency.
    2. Complete F02/F03/owner receipt, command, issuance, STOP, and confirmation
       provenance (refusing unimplemented domain state such as vent/camera).
    3. Complete exact ``Fraction`` owner accounting reusing read-only
       ``services.pump_simulation.PumpSimulation`` methods on the held owner
       connection without calling mutating convenience methods.
    4. Durable external F04 artifacts (F03/F02/owner durable files/sidecars,
       broker TLS public certs & publication uncertainty without reading private
       key bytes, and applicable device-side ``DurablePumpReceiver`` SQLite
       stores under writer exclusion).
- Independent external Ed25519 signature verification over the fresh revalidated
  review packet (``verify_coupled_review_signature``).

Unsupported supervisor-loss scope:
- If the supervisor process itself dies or restarts, or if a gateway was started
  outside ``SupervisedRecoveryBinding``, no trusted in-process child pidfd handle
  or launch-time nonce-bound factory attestation exists. This module refuses
  closed rather than fabricating process death or factory binding.

Non-authorization scope:
- This module does NOT replace durable F03/F02 baselines, consume authorization
  durably, execute takeover, or admit interrupted ownership. Verified output
  always reports ``authorization_consumed=False`` and ``recovery_permitted=False``.
"""
from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
from datetime import timezone
from fractions import Fraction
import base64
import copy
import hashlib
import importlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import stat
import subprocess
import tempfile
import time
import weakref
from zoneinfo import ZoneInfo

from iot import f01_contracts as F01
from iot import f02_sessions
from iot import f03_connected, f03_contracts, f03_domain, f03_inbox, f03_ledger
from iot import f03_schema, f03_wire, f04_recovery_index
from iot.f02_b1_preflight import _private_sandbox, _without_symlinks, sandbox_startup_lock
from iot.f02_database import DB_NAME
from services import persistence
from services.pump_simulation import (
    NON_TERMINAL_STATES as PUMP_NON_TERMINAL_STATES,
    PumpSimulation,
    _fingerprint as _pump_fingerprint,
    _parse_time as _pump_parse_time,
    _trusted_farm_timezone,
    _utc_iso as _pump_utc_iso,
    resolve_effective_policy,
    resource_key as pump_resource_key,
)


class RecoveryRefused(f03_schema.OwnershipRecordError):
    """Fail-closed refusal of exclusion, binding, review, or verification."""


CONSISTENT_CONFIRMED = 'CONSISTENT_CONFIRMED_STATE'
CONSISTENT_UNRESOLVED = 'CONSISTENT_UNRESOLVED_STATE'
CONTRADICTORY_OR_UNREVIEWABLE = 'CONTRADICTORY_OR_UNREVIEWABLE_STATE'
_UNREVIEWABLE = CONTRADICTORY_OR_UNREVIEWABLE

_REVIEW_FORMAT = 'f04-coupled-review/1'
_AUTH_DOMAIN = 'f04-coupled-review-authorization/1'
_REVIEW_ACTION = 'recover_ownership_only'
_REVIEW_POLICY = 'f04-coupled-review-policy/1'
_CONSERVING_ACTIONS = frozenset({_REVIEW_ACTION})

_SUPPORTED_BROKER_PERSISTENCE = frozenset({'ephemeral_unconfirmed'})
_SHA256_RE = re.compile(r'^[0-9a-f]{64}$')
_PEM_CERT_RE = re.compile(
    r'-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----', re.DOTALL
)

_DEVICE_BASE_DDL_CACHE: dict[tuple[str, str], str] | None = None
_DEVICE_FLOW_DDL_CACHE: dict[tuple[str, str], str] | None = None


@dataclass(frozen=True)
class RecoveryStores:
    """Trusted configured store identities; never infer them from a request."""
    assignment: f03_schema.LedgerAssignment
    f02_root: Path
    f02_identity: str
    owner_path: Path
    owner_identity: str
    owner_schema_sha256: str


def _identity(path) -> str:
    path = _without_symlinks(Path(path))
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.geteuid():
        raise RecoveryRefused('store must be an owned singly linked regular file')
    return f'{st.st_dev}:{st.st_ino}'


def _owner_schema_digest(conn: sqlite3.Connection) -> str:
    rows = conn.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_schema "
        "WHERE sql IS NOT NULL ORDER BY type,name"
    ).fetchall()
    return hashlib.sha256(
        json.dumps([list(r) for r in rows], separators=(',', ':'), ensure_ascii=True).encode()
    ).hexdigest()


def _canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False).encode('ascii')


def _valid_tz_name(value) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise RecoveryRefused(f'invalid timezone name: {value!r}')
    if value == 'UTC':
        return 'UTC'
    try:
        ZoneInfo(value)
    except Exception as exc:
        raise RecoveryRefused(f'unknown IANA timezone {value!r}: {exc}') from exc
    return value


def _tz_name(tz) -> str:
    if tz == timezone.utc:
        return 'UTC'
    return _valid_tz_name(getattr(tz, 'key', None))


def _tz_obj(name: str):
    if name == 'UTC':
        return timezone.utc
    return ZoneInfo(name)


def _load_symbol(dotted: str):
    if not isinstance(dotted, str) or dotted.count(':') != 1 or not all(dotted.split(':')):
        raise RecoveryRefused(f'invalid factory symbol: {dotted!r}')
    mod_name, attr_name = dotted.split(':', 1)
    fn = getattr(importlib.import_module(mod_name), attr_name, None)
    if fn is None or not callable(fn):
        raise RecoveryRefused(f'factory symbol is not callable: {dotted!r}')
    return fn


def _file_metadata(path: Path, *, include_sha256: bool = True,
                   redact_content: bool = False) -> dict:
    """Capture owned regular-file metadata without exposing secret key bytes."""
    p = Path(path)
    if not p.exists() and not p.is_symlink():
        return {'path': str(p), 'present': False}
    p = _without_symlinks(p)
    st = p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.geteuid():
        raise RecoveryRefused(f'artifact must be an owned singly linked regular file: {p}')
    mode = stat.S_IMODE(st.st_mode)
    info: dict = {
        'path': str(p),
        'present': True,
        'identity': f'{st.st_dev}:{st.st_ino}',
        'size': int(st.st_size),
        'owner_only_mode': (mode & 0o077) == 0,
    }
    if include_sha256 and not redact_content:
        info['sha256'] = hashlib.sha256(p.read_bytes()).hexdigest()
    return info


def _expected_device_ddls() -> tuple[dict[tuple[str, str], str], dict[tuple[str, str], str]]:
    """Build canonical expected schema maps for DurablePumpReceiver & synthetic flow tables."""
    global _DEVICE_BASE_DDL_CACHE, _DEVICE_FLOW_DDL_CACHE
    if _DEVICE_BASE_DDL_CACHE is None or _DEVICE_FLOW_DDL_CACHE is None:
        from iot.f04_main_node import DurablePumpReceiver
        base_conn = sqlite3.connect(':memory:')
        try:
            for ddl in DurablePumpReceiver._DDL:
                base_conn.execute(ddl)
            _DEVICE_BASE_DDL_CACHE = {
                (r[0], r[1]): r[2]
                for r in base_conn.execute(
                    "SELECT type, name, sql FROM sqlite_schema "
                    "WHERE name NOT LIKE 'sqlite_%'"
                ).fetchall()
            }
        finally:
            base_conn.close()
        flow_conn = sqlite3.connect(':memory:')
        try:
            flow_conn.execute(
                'CREATE TABLE synthetic_flow_config '
                '(singleton INTEGER PRIMARY KEY CHECK(singleton=1), rate REAL NOT NULL)'
            )
            flow_conn.execute(
                'CREATE TABLE synthetic_flow_samples '
                '(command_id TEXT PRIMARY KEY, operation_id TEXT NOT NULL, '
                'boundary TEXT NOT NULL, observed_at TEXT NOT NULL, rate REAL NOT NULL)'
            )
            flow_conn.execute(
                'CREATE TABLE synthetic_flow_frames '
                '(operation_id TEXT PRIMARY KEY, run_command_id TEXT NOT NULL, '
                'stop_command_id TEXT NOT NULL, owner_version INTEGER NOT NULL, '
                'frame BLOB NOT NULL)'
            )
            for table in ('synthetic_flow_config', 'synthetic_flow_samples', 'synthetic_flow_frames'):
                for action in ('UPDATE', 'DELETE'):
                    flow_conn.execute(
                        f"CREATE TRIGGER {table}_no_{action.lower()} BEFORE {action} ON {table} "
                        "BEGIN SELECT RAISE(ABORT,'synthetic flow history immutable'); END"
                    )
            _DEVICE_FLOW_DDL_CACHE = {
                (r[0], r[1]): r[2]
                for r in flow_conn.execute(
                    "SELECT type, name, sql FROM sqlite_schema "
                    "WHERE name NOT LIKE 'sqlite_%'"
                ).fetchall()
            }
        finally:
            flow_conn.close()
    return _DEVICE_BASE_DDL_CACHE, _DEVICE_FLOW_DDL_CACHE


def _validated_ed25519_public_key(pem: bytes) -> bytes:
    """Require the canonical SubjectPublicKeyInfo form of an Ed25519 key."""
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


def _snapshot_broker_artifact(path: Path) -> dict:
    """Capture non-symlink broker artifact identity and content digest for exclusion checks."""
    p = _without_symlinks(path)
    if not p.exists():
        return {'path': str(p), 'exists': False}
    st = p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
        raise RecoveryRefused('external broker artifact must be a singly-linked regular file')
    return {
        'path': str(p),
        'exists': True,
        'identity': [st.st_dev, st.st_ino],
        'size': st.st_size,
        'mtime_ns': st.st_mtime_ns,
        'sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
    }


def _canonical_external_artifacts(raw) -> dict | None:
    """Validate and freeze trusted launch-time external F04 artifact bindings."""
    if raw is None:
        return None
    if type(raw) is not dict:
        raise RecoveryRefused('external_artifacts must be a dict when supplied')
    try:
        copied = json.loads(_canonical(raw))
    except (TypeError, ValueError) as exc:
        raise RecoveryRefused('external_artifacts must be canonical JSON data') from exc
    extra = set(copied) - {'device_stores', 'broker_persistence'}
    if extra:
        raise RecoveryRefused(f'unknown external_artifacts field(s): {sorted(extra)}')
    bp = copied.get('broker_persistence', 'ephemeral_unconfirmed')
    if bp not in _SUPPORTED_BROKER_PERSISTENCE:
        raise RecoveryRefused(f'unsupported broker_persistence posture: {bp!r}')
    stores_in = copied.get('device_stores')
    if not isinstance(stores_in, list):
        raise RecoveryRefused('external_artifacts.device_stores must be a list')
    seen_nodes: set[str] = set()
    seen_paths: set[str] = set()
    normalized: list[dict] = []
    for entry in stores_in:
        if type(entry) is not dict:
            raise RecoveryRefused('device_store entry must be a dict')
        if set(entry) - {'node_id', 'path', 'resource_key', 'required'}:
            raise RecoveryRefused('unknown device_store entry fields')
        nid = entry.get('node_id')
        rkey = entry.get('resource_key')
        path_raw = entry.get('path')
        required = entry.get('required', True)
        if not isinstance(nid, str) or not nid.strip() or nid != nid.strip():
            raise RecoveryRefused('device_store.node_id must be a non-empty string')
        if not isinstance(rkey, str) or not rkey.strip() or rkey != rkey.strip():
            raise RecoveryRefused('device_store.resource_key must be a non-empty string')
        if not isinstance(path_raw, str) or not path_raw:
            raise RecoveryRefused('device_store.path must be an absolute path string')
        if not isinstance(required, bool):
            raise RecoveryRefused('device_store.required must be a bool')
        try:
            p = _without_symlinks(Path(path_raw))
        except Exception as exc:
            raise RecoveryRefused(f'invalid device_store.path {path_raw!r}: {exc}') from exc
        ident = _identity(p)
        if nid in seen_nodes:
            raise RecoveryRefused(f'duplicate device_store binding for node {nid!r}')
        if str(p) in seen_paths:
            raise RecoveryRefused(f'duplicate device_store path {str(p)!r}')
        seen_nodes.add(nid)
        seen_paths.add(str(p))
        normalized.append({
            'node_id': nid,
            'path': str(p),
            'resource_key': rkey,
            'required': required,
            'expected_identity': ident,
        })
    normalized.sort(key=lambda item: item['node_id'])
    return {'broker_persistence': bp, 'device_stores': normalized}


# --------------------------------------------------------------------------- #
# Boundary 1: Launch-time factory-to-store binding
# --------------------------------------------------------------------------- #

def validate_instantiated_domain_bindings(
    *,
    domains: dict,
    expected_owner_db: str | Path,
    expected_owner_identity: str,
    expected_owner_schema_sha256: str,
    expected_farm_timezone: str | None = None,
) -> list[dict]:
    """Validate instantiated domain adapters and their actual runtime SQLite stores.

    Executed at the trusted launch boundary BEFORE constructing ``MqttTransport``
    or enabling effecting broker dispatch (and usable directly for standalone unit
    verification). Proves both ``store.db_path`` AND the live connection returned
    by ``store._connect()`` (via ``PRAGMA database_list``) open the exact
    authoritative configured owner database with the expected schema and timezone.
    """
    if not isinstance(domains, dict) or not domains:
        raise RecoveryRefused('domain factory must instantiate a non-empty domains mapping')
    exp_path = _without_symlinks(Path(expected_owner_db))
    if _identity(exp_path) != expected_owner_identity:
        raise RecoveryRefused('configured owner_db identity changed before binding check')
    exp_tz = _valid_tz_name(expected_farm_timezone) if expected_farm_timezone is not None else None

    attested: list[dict] = []
    seen_rkeys: set[str] = set()

    def _check_store(store, *, label: str) -> None:
        if not isinstance(store, persistence.GreenhouseStore):
            raise RecoveryRefused(
                f'{label}: adapter store must be GreenhouseStore, got {type(store).__name__}'
            )
        raw_db = getattr(store, 'db_path', None)
        if not isinstance(raw_db, (str, Path)) or not str(raw_db):
            raise RecoveryRefused(f'{label}: store.db_path missing')
        actual_path = _without_symlinks(Path(raw_db))
        actual_ident = _identity(actual_path)
        if str(actual_path) != str(exp_path) or actual_ident != expected_owner_identity:
            raise RecoveryRefused(
                f'{label}: instantiated adapter store {actual_path} ({actual_ident}) '
                f'does not match configured authoritative owner_db {exp_path} '
                f'({expected_owner_identity})'
            )
        # Prove store._connect() itself opens the exact authoritative SQLite file
        # (catches spoofed store.db_path attributes backed by a foreign SQLite DB).
        with store._connect() as conn:
            conn.execute('PRAGMA query_only=ON')
            dblist = conn.execute('PRAGMA database_list').fetchall()
            main_rows = [r for r in dblist if r[1] == 'main']
            if len(main_rows) != 1 or not main_rows[0][2]:
                raise RecoveryRefused(f'{label}: store._connect() did not open a file-backed main DB')
            live_path = _without_symlinks(Path(main_rows[0][2]))
            live_ident = _identity(live_path)
            if str(live_path) != str(exp_path) or live_ident != expected_owner_identity:
                raise RecoveryRefused(
                    f'{label}: store._connect() opened unrelated database '
                    f'{live_path} ({live_ident}) instead of {exp_path} '
                    f'({expected_owner_identity})'
                )
            live_schema = _owner_schema_digest(conn)
            if live_schema != expected_owner_schema_sha256:
                raise RecoveryRefused(f'{label}: connected owner store schema digest mismatch')

    for rtype, entry in sorted(domains.items()):
        if rtype == 'pump':
            if not isinstance(entry, dict) or entry.get('kind') != 'pump':
                raise RecoveryRefused('pump domain binding must be a pump binding dict')
            service = entry.get('service')
            if not isinstance(service, PumpSimulation):
                raise RecoveryRefused(
                    f'pump adapter service must be PumpSimulation, got {type(service).__name__}'
                )
            store = getattr(service, 'store', None)
            _check_store(store, label='pump')
            farm = entry.get('farm')
            plot = entry.get('plot')
            if (not isinstance(farm, str) or not farm.strip() or
                    not isinstance(plot, str) or not plot.strip()):
                raise RecoveryRefused('pump adapter requires explicit non-empty farm and plot scope')
            rkey = pump_resource_key(farm, plot)
            if rkey in seen_rkeys:
                raise RecoveryRefused(f'duplicate pump adapter resource_key {rkey!r}')
            seen_rkeys.add(rkey)
            try:
                tz = service._timezone(farm)
                tz_name = _tz_name(tz)
            except Exception as exc:
                raise RecoveryRefused(
                    f'pump adapter trusted farm timezone resolution failed: {exc}'
                ) from exc
            store_tz_name = _tz_name(store.trusted_tz)
            farm_tz = _trusted_farm_timezone(farm)
            expected_effective = _tz_name(farm_tz) if farm_tz is not None else store_tz_name
            if tz_name != expected_effective:
                raise RecoveryRefused(
                    f'pump adapter timezone mismatch: service={tz_name!r} expected={expected_effective!r}'
                )
            if exp_tz is not None and tz_name != exp_tz:
                raise RecoveryRefused(
                    f'pump adapter timezone {tz_name!r} contradicts configured '
                    f'expected_farm_timezone {exp_tz!r}'
                )
            attested.append({
                'kind': 'pump',
                'supported': True,
                'farm': farm,
                'plot': plot,
                'resource_key': rkey,
                'owner_db': str(exp_path),
                'owner_identity': expected_owner_identity,
                'owner_schema_sha256': expected_owner_schema_sha256,
                'timezone': tz_name,
                'store_trusted_tz': store_tz_name,
                'service_class': f'{type(service).__module__}.{type(service).__qualname__}',
                'store_class': f'{type(store).__module__}.{type(store).__qualname__}',
            })
        elif rtype == 'window':
            if not isinstance(entry, dict) or not entry:
                raise RecoveryRefused('window domain binding must be a non-empty lane mapping')
            for lane, wbind in sorted(entry.items()):
                if not isinstance(wbind, dict) or wbind.get('kind') != 'window':
                    raise RecoveryRefused(f'window lane {lane!r} binding invalid')
                service = wbind.get('service')
                store = getattr(service, 'store', None)
                if store is None:
                    raise RecoveryRefused(f'window lane {lane!r} adapter lacks store')
                _check_store(store, label=f'window:{lane}')
                attested.append({
                    'kind': 'window',
                    'supported': False,
                    'lane': str(lane),
                    'farm': wbind.get('farm'),
                    'plot': wbind.get('plot'),
                    'owner_db': str(exp_path),
                    'owner_identity': expected_owner_identity,
                    'owner_schema_sha256': expected_owner_schema_sha256,
                    'service_class': f'{type(service).__module__}.{type(service).__qualname__}',
                    'store_class': f'{type(store).__module__}.{type(store).__qualname__}',
                })
        else:
            raise RecoveryRefused(f'unsupported domain adapter kind in factory output: {rtype!r}')

    if not attested:
        raise RecoveryRefused('domain factory produced no verifiable adapters')
    return attested


def _attested_domain_factory(holder, domain_config: dict, clock) -> dict:
    """Child-side launch wrapper validating instantiated adapters before MqttTransport."""
    if not isinstance(domain_config, dict) or '_recovery_binding' not in domain_config:
        raise RecoveryRefused('launch-time factory attestation metadata missing')
    clean = dict(domain_config)
    meta = clean.pop('_recovery_binding')
    if not isinstance(meta, dict):
        raise RecoveryRefused('malformed launch-time factory attestation metadata')
    orig_symbol = meta['df']
    factory = _load_symbol(orig_symbol)
    domains = factory(holder, clean, clock)
    adapters = validate_instantiated_domain_bindings(
        domains=domains,
        expected_owner_db=meta['odb'],
        expected_owner_identity=meta['oid'],
        expected_owner_schema_sha256=meta['osh'],
        expected_farm_timezone=meta.get('tz'),
    )
    att_path = Path(meta['ap'])
    _private_sandbox(att_path.parent)
    payload = _canonical({
        'format': 'f04-launch-factory-attestation/1',
        'nonce': meta['n'],
        'pid': os.getpid(),
        'domain_factory': orig_symbol,
        'owner_db': meta['odb'],
        'owner_identity': meta['oid'],
        'owner_schema_sha256': meta['osh'],
        'adapters': adapters,
    })
    fd = os.open(
        att_path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        0o600,
    )
    try:
        os.write(fd, payload)
        os.fsync(fd)
    finally:
        os.close(fd)
    return domains


def _bound_supervised_gateway(holder, config: dict, report):
    """Trusted GatewayProcess factory enforcing launch-time factory-to-store binding."""
    if not isinstance(config, dict) or '_rb' not in config:
        raise RecoveryRefused('supervised recovery binding launch metadata missing')
    child_cfg = copy.deepcopy(config)
    meta = child_cfg.pop('_rb')
    dc = dict(child_cfg.get('domain_config') or {})
    dc['_recovery_binding'] = meta
    child_cfg['domain_config'] = dc
    child_cfg['domain_factory'] = 'iot.f03_owned_recovery:_attested_domain_factory'
    from iot import f04_supervised_gateway
    return f04_supervised_gateway.run(holder, child_cfg, report)


# --------------------------------------------------------------------------- #
# RecoveryExclusion
# --------------------------------------------------------------------------- #

class RecoveryExclusion:
    """F03 flock, F02 flock, then F03/F02/owner SQLite writer reservations.

    Bounded lock acquisition, same entering thread owns each connection; all
    held until exit and rolled back, without using store initialization APIs.
    This is not an atomic transaction across databases or an authorization.
    """
    def __init__(self, stores: RecoveryStores, *, timeout_s=0.5,
                 external_artifacts: dict | None = None, hold_external: bool = False):
        if not isinstance(stores, RecoveryStores) or not isinstance(stores.assignment, f03_schema.LedgerAssignment):
            raise RecoveryRefused('trusted explicit store assignment required')
        if type(timeout_s) not in (int, float) or not 0 <= timeout_s <= 5:
            raise RecoveryRefused('recovery lock timeout out of bounds')
        if type(hold_external) is not bool:
            raise RecoveryRefused('hold_external must be boolean')
        self.stores = stores
        self.timeout_s = float(timeout_s)
        self._external_artifacts = copy.deepcopy(external_artifacts) if external_artifacts is not None else None
        self._hold_external = hold_external
        self._stack = None
        self.f03 = None
        self.f02 = None
        self.owner = None
        self._device_conns: dict[tuple[str, str], tuple[sqlite3.Connection, list[int]]] = {}
        self._broker_snapshot: dict | None = None
        self._used = False

    def __enter__(self):
        if self._used:
            raise RecoveryRefused('recovery exclusion cannot be reused')
        self._used = True
        s = self.stores
        root = f03_schema._check_owned_directory(s.assignment.root)
        f02_root = _private_sandbox(s.f02_root)
        owner_path = _without_symlinks(Path(s.owner_path))
        parent = owner_path.parent.stat()
        if parent.st_uid != os.geteuid() or parent.st_mode & 0o077:
            raise RecoveryRefused('owner store directory must be privately owned')
        f03_path = root / f03_schema.LEDGER_FILENAME
        f02_path = f02_root / DB_NAME
        paths = (f03_path, f02_path, owner_path)
        ids = tuple(_identity(p) for p in paths)
        expected = (s.assignment.identity, s.f02_identity, s.owner_identity)
        if ids != expected or len(set(ids)) != len(ids):
            raise RecoveryRefused('store identity mismatch or aliased stores')
        stack = ExitStack()
        device_conns: dict[tuple[str, str], tuple[sqlite3.Connection, list[int]]] = {}
        broker_snapshot: dict | None = None
        try:
            stack.enter_context(f03_schema.ownership_lock(root))
            stack.enter_context(sandbox_startup_lock(f02_root, blocking=False))
            connections = []
            for path, expected_id in zip(paths, expected):
                if _identity(path) != expected_id:
                    raise RecoveryRefused('store changed before opening')
                conn = sqlite3.connect(path.as_uri() + '?mode=rw', uri=True,
                                       timeout=self.timeout_s, isolation_level=None)
                stack.callback(conn.close)
                conn.execute('PRAGMA foreign_keys=ON')
                conn.execute('PRAGMA busy_timeout=' + str(int(self.timeout_s * 1000)))
                conn.execute('BEGIN IMMEDIATE')
                conn.execute('PRAGMA query_only=ON')
                if _identity(path) != expected_id:
                    raise RecoveryRefused('store changed after opening')
                connections.append(conn)
            f03, f02, owner = connections
            # Register deterministic F04 recovery index UDFs before integrity_check
            # so expression-indexed F03 ledgers validate cleanly.
            f04_recovery_index.register(f03)
            f03_schema.validate(f03, expected_schema_version=s.assignment.schema_version)
            env = f03.execute(
                "SELECT environment FROM f03_ledger_meta WHERE component='f03_command_ledger'"
            ).fetchone()
            if env != (s.assignment.environment,):
                raise RecoveryRefused('F03 assignment environment mismatch')
            from iot.f02_schema import validate_schema
            from iot.f02_registry_extension import validate_extension
            from iot.f02_b23_validation import validate_boundary
            from iot.f02_sessions import validate_replay
            validate_schema(f02, expected_environment=s.assignment.environment)
            validate_extension(f02)
            validate_boundary(f02, required=True)
            validate_replay(f02, environment=s.assignment.environment)
            if _owner_schema_digest(owner) != s.owner_schema_sha256:
                raise RecoveryRefused('owner schema identity mismatch')
            for conn in connections:
                if conn.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                    raise RecoveryRefused('store integrity check failed')
                if conn.execute('PRAGMA foreign_key_check').fetchone() is not None:
                    raise RecoveryRefused('store foreign key check failed')
            if self._hold_external and self._external_artifacts is not None:
                # Maintain external device store SQLite writer exclusions across
                # the ENTIRE review-to-commit interval in deterministic order.
                ext_entries = sorted(
                    self._external_artifacts.get('device_stores', []),
                    key=lambda e: (e['node_id'], e['path']),
                )
                seen_ids = set(ids)
                for d_entry in ext_entries:
                    nid = d_entry['node_id']
                    dpath = Path(d_entry['path'])
                    if not dpath.exists() and not dpath.is_symlink():
                        raise RecoveryRefused(f'required external device store missing for node {nid!r}')
                    actual_id = _identity(dpath)
                    if actual_id != d_entry['expected_identity']:
                        raise RecoveryRefused(f'external device store replaced for node {nid!r}')
                    if actual_id in seen_ids:
                        raise RecoveryRefused(f'external device store aliased for node {nid!r}')
                    seen_ids.add(actual_id)
                    dconn, locked_ident = _open_device_exclusive(
                        dpath, stack, timeout_s=self.timeout_s
                    )
                    if locked_ident != d_entry['expected_identity']:
                        raise RecoveryRefused(f'external device store changed during lock for node {nid!r}')
                    for suffix in ('-wal', '-shm'):
                        if Path(str(dpath) + suffix).is_symlink():
                            raise RecoveryRefused(f'external device store sidecar is symlink for node {nid!r}')
                    device_conns[(nid, str(dpath))] = (dconn, locked_ident)
                bp = self._external_artifacts.get('broker_persistence')
                if isinstance(bp, dict) and bp.get('path'):
                    broker_snapshot = _snapshot_broker_artifact(Path(bp['path']))
            self._paths = paths
            self._expected = expected
            self._device_conns = device_conns
            self._broker_snapshot = broker_snapshot
            self._stack = stack.pop_all()
            self.f03, self.f02, self.owner = connections
            return self
        except BaseException:
            stack.close()
            raise

    def _assert_external_unchanged(self) -> None:
        """Verify all held external device stores and broker artifacts stayed unchanged."""
        if self._stack is None:
            raise RecoveryRefused('writer exclusion must be held')
        for (nid, dpath_str), (_, locked_ident) in sorted(self._device_conns.items()):
            dpath = Path(dpath_str)
            if _identity(dpath) != locked_ident:
                raise RecoveryRefused(f'external device store changed during exclusion for node {nid!r}')
            for suffix in ('-wal', '-shm'):
                if Path(dpath_str + suffix).is_symlink():
                    raise RecoveryRefused(f'external device store sidecar became symlink for node {nid!r}')
        if self._broker_snapshot is not None:
            bpath = Path(self._broker_snapshot['path'])
            if _snapshot_broker_artifact(bpath) != self._broker_snapshot:
                raise RecoveryRefused('external broker persistence artifact changed during exclusion')

    def _checkpoint_and_fingerprint_f02(self, environment: str) -> dict:
        """Checkpoint F02 WAL under D48 protected boundary and verify logical/physical conservation."""
        if self._stack is None or self.f02 is None:
            raise RecoveryRefused('held F02 exclusion required for WAL checkpoint')
        from iot.f02_database import _fingerprint, _readonly, _readonly_f02
        import iot.f02c_schema as f02c_schema

        f02_path = self.stores.f02_root / DB_NAME
        if _identity(f02_path) != self.stores.f02_identity:
            raise RecoveryRefused('F02 database identity changed before WAL checkpoint')
        pre_snapshot = _review_database(self.f02)
        pre_dump_sha = hashlib.sha256(
            '\n'.join(self.f02.iterdump()).encode('utf-8')
        ).hexdigest()
        has_f02c = f02c_schema.extension_present(self.f02)
        if has_f02c:
            f02c_schema.validate_extension(self.f02)

        # Release the read-only BEGIN IMMEDIATE reservation, execute WAL truncate
        # checkpoint while F02 flock + coupled F02 guard + D48 GreenhouseStore
        # boundary exclude concurrent writers, then close the last connection.
        self.f02.execute('ROLLBACK')
        self.f02.execute('PRAGMA query_only=OFF')
        cp = self.f02.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
        if cp is None or cp[0] != 0 or cp[1] != cp[2]:
            raise RecoveryRefused(f'F02 WAL checkpoint incomplete: {cp!r}')
        self.f02.close()
        self.f02 = None

        # Validate quiescent no-sidecar physical DB & logical state conservation.
        validated_hash = _readonly_f02(f02_path, environment)
        fp = _fingerprint(f02_path)
        if fp['sha256'] != validated_hash:
            raise RecoveryRefused('F02 database changed between validation and fingerprint')
        if f"{fp['device']}:{fp['inode']}" != self.stores.f02_identity:
            raise RecoveryRefused('F02 database inode changed during WAL checkpoint')
        ro = _readonly(f02_path)
        try:
            if has_f02c:
                if not f02c_schema.extension_present(ro):
                    raise RecoveryRefused('F02-C extension lost during WAL checkpoint')
                f02c_schema.validate_extension(ro)
            post_snapshot = _review_database(ro)
            post_dump_sha = hashlib.sha256(
                '\n'.join(ro.iterdump()).encode('utf-8')
            ).hexdigest()
        finally:
            ro.close()
        if post_snapshot != pre_snapshot or post_dump_sha != pre_dump_sha:
            raise RecoveryRefused('F02 logical business state changed during WAL checkpoint')
        if _fingerprint(f02_path) != fp:
            raise RecoveryRefused('F02 physical fingerprint changed after logical verification')
        return fp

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
        digest = hashlib.sha256()
        assignment = self.stores.assignment
        configuration = {
            'f03_root': str(assignment.root), 'f03_identity': assignment.identity,
            'environment': assignment.environment, 'schema_version': assignment.schema_version,
            'f02_root': str(self.stores.f02_root), 'f02_identity': self.stores.f02_identity,
            'owner_path': str(self.stores.owner_path), 'owner_identity': self.stores.owner_identity,
            'owner_schema_sha256': self.stores.owner_schema_sha256,
        }
        digest.update(json.dumps(configuration, sort_keys=True, separators=(',', ':')).encode('utf-8'))
        from iot.f02_database import RECORD
        from iot.f03_owned_recovery_inspection import _read_source
        for root, name in ((assignment.root, f03_schema.OWNERSHIP_RECORD), (self.stores.f02_root, RECORD)):
            dirfd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0))
            try:
                metadata, _ = _read_source(dirfd, name, required=True)
            finally:
                os.close(dirfd)
            digest.update(name.encode('utf-8') + b'\0' + metadata['sha256'].encode('ascii'))
        for name, conn in (('f03', self.f03), ('f02', self.f02), ('owner', self.owner)):
            digest.update(name.encode('ascii') + b'\0')
            for line in conn.iterdump():
                data = line.encode('utf-8')
                digest.update(len(data).to_bytes(8, 'big'))
                digest.update(data)
        return digest.hexdigest()

    def review_coupled(self, binding):
        return _review_coupled(self, binding)

    def __exit__(self, *exc):
        if self._stack is not None:
            self._stack.close()
            self._stack = None
            self.f03 = self.f02 = self.owner = None
            self._device_conns = {}
            self._broker_snapshot = None
        return False


# --------------------------------------------------------------------------- #
# SupervisedRecoveryBinding
# --------------------------------------------------------------------------- #

def _cleanup_dir(path: Path) -> None:
    try:
        shutil.rmtree(path, ignore_errors=True)
    except Exception:
        pass


class SupervisedRecoveryBinding:
    """Launch-time cooperating deployment binding, not a recovery request.

    The trusted caller configures the supported supervised gateway, its review
    public key, and optional trusted external F04 artifact bindings before
    starting it. ``start()`` launches the direct child through a launch-time
    attestation wrapper that validates instantiated domain adapters and actual
    SQLite store identities BEFORE enabling broker dispatch. Only that exact
    direct child, after pidfd death confirmation and nonce-bound attestation
    verification, is eligible for offline review.

    Unsupported supervisor-loss scope: if the supervisor process itself dies or
    restarts, no trusted pidfd handle or launch-time nonce exists; this binding
    cannot be reconstructed after supervisor loss and fails closed.
    """
    def __init__(self, *, assignment, gateway_config, review_public_key,
                 external_artifacts=None):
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
        exp_tz = config['domain_config'].get('expected_farm_timezone')
        if exp_tz is not None:
            _valid_tz_name(exp_tz)
        owner = sqlite3.connect(owner_path.as_uri() + '?mode=ro', uri=True)
        try:
            owner_digest = _owner_schema_digest(owner)
        finally:
            owner.close()
        self._stores = RecoveryStores(
            assignment, f02_root, _identity(f02_root / DB_NAME),
            owner_path, _identity(owner_path), owner_digest,
        )
        self._config_bytes = _canonical(config)
        self._public_key = _validated_ed25519_public_key(review_public_key)
        self._external_artifacts = _canonical_external_artifacts(external_artifacts)
        self._process = None
        self._started = False
        self._nonce: str | None = None
        self._attestation_dir: Path | None = None
        self._attestation_path: Path | None = None
        self._finalizer = None

    @property
    def stores(self) -> RecoveryStores:
        return self._stores

    @property
    def external_artifacts(self) -> dict | None:
        return copy.deepcopy(self._external_artifacts)

    def close(self) -> None:
        if self._finalizer is not None and self._finalizer.alive:
            self._finalizer()
        self._attestation_dir = None
        self._attestation_path = None

    def start(self, *, stdout=None, stderr=None):
        """Launch the only gateway this configuration can ever review."""
        if self._started:
            raise RecoveryRefused('configured gateway may only be started once')
        self._started = True
        att_dir = Path(tempfile.mkdtemp(prefix='f04-b-'))
        os.chmod(att_dir, 0o700)
        self._attestation_dir = att_dir
        self._finalizer = weakref.finalize(self, _cleanup_dir, att_dir)
        self._nonce = secrets.token_hex(16)
        self._attestation_path = att_dir / 'a.json'

        cfg = json.loads(self._config_bytes)
        meta = {
            'n': self._nonce,
            'df': cfg['domain_factory'],
            'odb': str(self._stores.owner_path),
            'oid': self._stores.owner_identity,
            'osh': self._stores.owner_schema_sha256,
            'ap': str(self._attestation_path),
        }
        exp_tz = cfg['domain_config'].get('expected_farm_timezone')
        if exp_tz is not None:
            meta['tz'] = exp_tz
        cfg['_rb'] = meta

        from iot.f04_gateway_supervision import GatewayProcess
        self._process = GatewayProcess(
            assignment=self._stores.assignment,
            factory='iot.f03_owned_recovery:_bound_supervised_gateway',
            config=cfg,
            stdout=stdout,
            stderr=stderr,
        )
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

    def _verify_launch_attestation(self, *, expected_pid: int) -> dict:
        if self._attestation_path is None or self._nonce is None:
            raise RecoveryRefused('launch-time factory attestation was never initialized')
        if not self._attestation_path.exists():
            raise RecoveryRefused(
                'launch-time factory attestation missing (factory did not complete store binding)'
            )
        p = _without_symlinks(self._attestation_path)
        st = p.lstat()
        if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or
                st.st_uid != os.geteuid() or (stat.S_IMODE(st.st_mode) & 0o077)):
            raise RecoveryRefused('launch-time factory attestation file permissions/ownership invalid')
        raw = p.read_bytes()
        try:
            att = json.loads(raw.decode('ascii'))
        except Exception as exc:
            raise RecoveryRefused('launch-time factory attestation unreadable') from exc
        cfg = json.loads(self._config_bytes)
        if (type(att) is not dict or
                att.get('format') != 'f04-launch-factory-attestation/1' or
                att.get('nonce') != self._nonce or
                att.get('pid') != expected_pid or
                att.get('domain_factory') != cfg['domain_factory'] or
                att.get('owner_db') != str(self._stores.owner_path) or
                att.get('owner_identity') != self._stores.owner_identity or
                att.get('owner_schema_sha256') != self._stores.owner_schema_sha256):
            raise RecoveryRefused('launch-time factory attestation identity mismatch')
        adapters = att.get('adapters')
        if not isinstance(adapters, list) or not adapters:
            raise RecoveryRefused('launch-time factory attestation lacks instantiated adapters')
        for ad in adapters:
            if (type(ad) is not dict or
                    ad.get('owner_db') != str(self._stores.owner_path) or
                    ad.get('owner_identity') != self._stores.owner_identity or
                    ad.get('owner_schema_sha256') != self._stores.owner_schema_sha256):
                raise RecoveryRefused('attested adapter store identity mismatch')
        return {'sha256': hashlib.sha256(raw).hexdigest(), 'attestation': att}

    def exclusion(self, *, timeout_s=0.5, hold_external: bool = False):
        """Return the bound exclusion; a requester cannot substitute store paths."""
        self._assert_terminated()
        return RecoveryExclusion(
            self._stores,
            timeout_s=timeout_s,
            external_artifacts=self._external_artifacts if hold_external else None,
            hold_external=hold_external,
        )


# --------------------------------------------------------------------------- #
# Snapshot & low-level helpers
# --------------------------------------------------------------------------- #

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
    if isinstance(value, bytes):
        return {'sqlite_blob_base64': base64.b64encode(value).decode('ascii')}
    if value is None or type(value) in (str, int, float):
        return value
    raise RecoveryRefused('unsupported SQLite value in review')


def _review_database(conn: sqlite3.Connection) -> list[dict]:
    """Capture all persistent SQL schema and table content, without writes."""
    result = []
    objects = conn.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_schema "
        "WHERE sql IS NOT NULL ORDER BY type,name"
    ).fetchall()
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


def _add_finding(findings: list[dict], boundary: str, code: str, detail: str) -> None:
    findings.append({'boundary': boundary, 'code': code, 'detail': detail})


def _add_unresolved(unresolved: list[dict], source: str, code: str, detail: str) -> None:
    unresolved.append({'source': source, 'code': code, 'detail': detail})


def _frac_str(val: Fraction) -> str:
    return f'{val.numerator}/{val.denominator}'


def _parse_json_obj(raw) -> dict | None:
    if isinstance(raw, bytes):
        try:
            raw = raw.decode('utf-8')
        except UnicodeDecodeError:
            return None
    if not isinstance(raw, str):
        return None
    try:
        obj = json.loads(raw)
    except (ValueError, TypeError):
        return None
    return obj if type(obj) is dict else None


def _dict_rows(conn: sqlite3.Connection, sql: str, params=()) -> list[dict]:
    cur = conn.execute(sql, params)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def _finite_number(val) -> float | None:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    try:
        f = float(val)
    except (OverflowError, ValueError, TypeError):
        return None
    return f if math.isfinite(f) else None


# --------------------------------------------------------------------------- #
# Preserved D50 observed pump semantics helper
# --------------------------------------------------------------------------- #

def _observed_pump_semantics(f03: sqlite3.Connection, owner: sqlite3.Connection) -> list[dict]:
    """Validate stored pump RUN observations without mutating or reconciling."""
    observations = []
    commands = f03.execute(
        "SELECT command_id,operation_id,operation_version,resource_key,wire_sha256 "
        "FROM f03_command_ledger WHERE intent='pump_run' ORDER BY command_id"
    ).fetchall()
    for command_id, operation_id, version, resource_key, wire_sha in commands:
        row = owner.execute(
            "SELECT resource_key,status,version,reservation_ml,delivered_ml,uncertain_ml,payload "
            "FROM pump_simulation_operations WHERE operation_id=?",
            (operation_id,),
        ).fetchone()
        if row is None:
            continue
        record = _parse_json_obj(row[6])
        if record is None:
            continue
        try:
            quantity = PumpSimulation._selected_accounting_value(record)
            wire_ok = False
            if wire_sha is not None:
                run = f03_connected._durable_run_for_operation(f03, operation_id)
                if run['command_id'] == command_id:
                    f03_connected._revalidated_command(f03, run)
                    wire_ok = True
        except Exception:
            continue
        field = (
            'reservation_ml' if row[1] in PUMP_NON_TERMINAL_STATES else
            'delivered_ml' if row[1] == 'confirmed' else 'uncertain_ml'
        )
        observations.append({
            'command_id': command_id,
            'operation_id': operation_id,
            'owner_status': row[1],
            'owner_version': row[2],
            'accounting_field': field,
            'stored_accounting_value': quantity,
            'issued_wire_revalidated': wire_ok,
        })
    return observations


# --------------------------------------------------------------------------- #
# Boundary 1 review: Factory-to-store binding & timezone/scope verification
# --------------------------------------------------------------------------- #

def _review_factory_store_binding(
    exclusion: RecoveryExclusion,
    binding: SupervisedRecoveryBinding,
    sender_pid: int,
    findings: list[dict],
) -> dict:
    att_info = binding._verify_launch_attestation(expected_pid=sender_pid)
    att = att_info['attestation']
    if _identity(exclusion.stores.owner_path) != att['owner_identity']:
        raise RecoveryRefused('owner database identity drifted after launch attestation')
    if _owner_schema_digest(exclusion.owner) != att['owner_schema_sha256']:
        raise RecoveryRefused('owner database schema drifted after launch attestation')

    adapters = att['adapters']
    bound_pump_by_rkey: dict[str, dict] = {}
    unsupported_adapters: list[dict] = []
    for ad in adapters:
        if ad.get('kind') == 'pump' and ad.get('supported') is True:
            rkey = ad['resource_key']
            bound_pump_by_rkey[rkey] = ad
            # Re-verify trusted farm timezone semantics haven't drifted since launch
            try:
                farm_tz = _trusted_farm_timezone(ad['farm'])
                current_tz = _tz_name(farm_tz) if farm_tz is not None else _valid_tz_name(ad.get('store_trusted_tz') or 'UTC')
            except Exception as exc:
                _add_finding(findings, 'factory_store_binding', 'invalid_trusted_timezone', str(exc))
            else:
                if current_tz != ad['timezone']:
                    _add_finding(
                        findings, 'factory_store_binding', 'timezone_semantics_drift',
                        f'farm {ad["farm"]!r} timezone drifted from attested {ad["timezone"]!r} to {current_tz!r}',
                    )
        else:
            unsupported_adapters.append(ad)
            _add_finding(
                findings, 'factory_store_binding', 'unsupported_domain_adapter',
                f'domain adapter kind={ad.get("kind")!r} is not supported for authoritative F04 recovery review',
            )

    f03_rkeys = {
        r[0] for r in exclusion.f03.execute(
            'SELECT DISTINCT resource_key FROM f03_command_ledger'
        ).fetchall()
    }
    owner_rkeys = {
        r[0] for r in exclusion.owner.execute(
            'SELECT DISTINCT resource_key FROM pump_simulation_operations '
            'UNION SELECT DISTINCT resource_key FROM pump_simulation_cycles '
            'UNION SELECT DISTINCT resource_key FROM pump_simulation_policies'
        ).fetchall()
    }
    observed_rkeys = sorted(f03_rkeys | owner_rkeys)
    unbound = [rk for rk in observed_rkeys if rk not in bound_pump_by_rkey]
    if unbound:
        _add_finding(
            findings, 'factory_store_binding', 'unbound_resource_scope',
            f'observed resource scope(s) not bound by launch-attested pump adapter: {unbound}',
        )

    return {
        'verified': not any(f['boundary'] == 'factory_store_binding' for f in findings),
        'attestation_sha256': att_info['sha256'],
        'domain_factory': att['domain_factory'],
        'owner_db': att['owner_db'],
        'owner_identity': att['owner_identity'],
        'owner_schema_sha256': att['owner_schema_sha256'],
        'bound_pump_adapters': [bound_pump_by_rkey[k] for k in sorted(bound_pump_by_rkey)],
        'unsupported_adapters': unsupported_adapters,
        'observed_resource_keys': observed_rkeys,
        'supervisor_loss_policy': 'refuse_closed_without_in_process_pidfd_and_launch_attestation',
    }


# --------------------------------------------------------------------------- #
# Boundary 2 review: Complete receipt, issuance, STOP, and owner provenance
# --------------------------------------------------------------------------- #

def _check_unsupported_domains(
    f03: sqlite3.Connection,
    f02: sqlite3.Connection,
    owner: sqlite3.Connection,
    findings: list[dict],
) -> dict:
    """Explicitly detect and refuse unimplemented domain state (vent, camera, legacy)."""
    counts = {
        'owner_vent_operations': owner.execute('SELECT COUNT(*) FROM vent_simulation_operations').fetchone()[0],
        'owner_vent_events': owner.execute('SELECT COUNT(*) FROM vent_simulation_events').fetchone()[0],
        'owner_vent_states': owner.execute('SELECT COUNT(*) FROM vent_simulation_states').fetchone()[0],
        'owner_vent_overrides': owner.execute('SELECT COUNT(*) FROM vent_overrides').fetchone()[0],
        'owner_vent_override_events': owner.execute('SELECT COUNT(*) FROM vent_override_events').fetchone()[0],
        'owner_vent_legacy_reconciliation': owner.execute('SELECT COUNT(*) FROM vent_legacy_reconciliation').fetchone()[0],
        'owner_legacy_irrigation_events': owner.execute('SELECT COUNT(*) FROM irrigation_events').fetchone()[0],
        'owner_legacy_irrigation_states': owner.execute('SELECT COUNT(*) FROM irrigation_states').fetchone()[0],
        'f03_non_pump_commands': f03.execute(
            "SELECT COUNT(*) FROM f03_command_ledger WHERE resource_type!='pump' OR intent NOT IN ('pump_run','pump_stop')"
        ).fetchone()[0],
        'f02_camera_nodes': f02.execute(
            "SELECT COUNT(*) FROM iot_node WHERE node_role!='main'"
        ).fetchone()[0],
        'f02_camera_grants': f02.execute(
            "SELECT COUNT(*) FROM iot_node_grant WHERE grant_kind='camera_capture'"
        ).fetchone()[0],
        'f02_window_bindings': f02.execute(
            "SELECT COUNT(*) FROM iot_resource_binding WHERE resource_type!='pump'"
        ).fetchone()[0],
    }
    present = {k: v for k, v in counts.items() if v > 0}
    if present:
        _add_finding(
            findings, 'provenance_review', 'unsupported_domain_state',
            f'authoritative recovery review is restricted to pump domain; unimplemented domain state present: {present}',
        )
    return {'supported_domains': ['pump'], 'unsupported_state_counts': counts}


def _verify_f04_recovery_index(f03: sqlite3.Connection, findings: list[dict]) -> dict:
    has_meta = f03.execute(
        "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='f04_recovery_meta'"
    ).fetchone() is not None
    if not has_meta:
        return {'installed': False}
    uv = f03.execute('PRAGMA user_version').fetchone()[0]
    meta = f03.execute(
        'SELECT version, installed_at_utc, f03_schema_version FROM f04_recovery_meta WHERE singleton=1'
    ).fetchone()
    if uv != f04_recovery_index.INSTALL_VERSION or meta is None or meta[0] != 1:
        _add_finding(
            findings, 'provenance_review', 'invalid_f04_recovery_index',
            f'f04_recovery_index metadata/version mismatch: user_version={uv}, meta={meta}',
        )
    for kind, name, expected_sql in f04_recovery_index.OBJECTS:
        row = f03.execute(
            'SELECT sql FROM sqlite_schema WHERE type=? AND name=?', (kind, name)
        ).fetchone()
        if row is None or row[0] != expected_sql:
            _add_finding(
                findings, 'provenance_review', 'invalid_f04_recovery_index_ddl',
                f'f04_recovery_index object {kind} {name!r} missing or modified',
            )
    return {'installed': True, 'user_version': uv}


def _reconstruct_inbox_receipt_id(kind: str, payload: dict) -> tuple[str | None, str | None]:
    """Recompute exact F03 receipt_id using f03_contracts dataclasses."""
    if kind == 'ack':
        if payload.get('kind') != 'ack':
            return None, 'ack payload.kind mismatch'
        try:
            ack = f03_contracts.AcknowledgementIdentity(
                command_id=payload['command_id'],
                command_sha256=payload['command_sha256'],
                status=payload['status'],
                source_id=payload.get('source'),
            )
        except Exception as exc:
            return None, f'invalid ack payload fields: {exc}'
        return ack.receipt_id, None
    if kind == 'result':
        if payload.get('kind') != 'result':
            return None, 'result payload.kind mismatch'
        ev_ver = payload.get('evidence_version', 1)
        kwargs = {
            'command_id': payload.get('command_id'),
            'command_sha256': payload.get('command_sha256'),
            'outcome': payload.get('outcome'),
            'observed_at_utc': payload.get('observed_at_utc'),
            'evidence_source': payload.get('source'),
            'evidence_quality': payload.get('quality'),
            'reported_state': payload.get('reported_state'),
            'provenance': payload.get('provenance'),
            'synthetic': payload.get('synthetic'),
        }
        if ev_ver in (2, 3):
            kwargs.update({
                'reported_quality': payload.get('reported_quality'),
                'result_kind': payload.get('result_kind'),
                'delivered_ml': payload.get('delivered_ml'),
                'flow_ml_per_min': payload.get('flow_ml_per_min'),
                'execution_duration_s': payload.get('execution_duration_s'),
            })
        if ev_ver == 3:
            kwargs.update({
                'evidence_kind': payload.get('evidence_kind'),
                'operation_id': payload.get('operation_id'),
                'operation_version': payload.get('operation_version'),
                'calibration_provenance': payload.get('calibration_provenance'),
                'evidence_timestamp': payload.get('evidence_timestamp'),
            })
        try:
            res = f03_contracts.ResultEvidenceIdentity(**kwargs)
        except Exception as exc:
            return None, f'invalid result payload fields: {exc}'
        if res.evidence_version != ev_ver:
            return None, f'result evidence_version mismatch: payload={ev_ver}, computed={res.evidence_version}'
        return res.receipt_id, None
    return None, f'unknown inbox kind {kind!r}'


def _review_provenance(
    exclusion: RecoveryExclusion,
    binding: SupervisedRecoveryBinding,
    findings: list[dict],
    unresolved: list[dict],
) -> dict:
    f03, f02, owner = exclusion.f03, exclusion.f02, exclusion.owner
    env = exclusion.stores.assignment.environment
    cfg = json.loads(binding._config_bytes)
    domain_coverage = _check_unsupported_domains(f03, f02, owner, findings)
    index_status = _verify_f04_recovery_index(f03, findings)

    # 1. F02 deployment, configured enrollments, and F03 current authority vs F02 sessions
    dep = f02.execute(
        "SELECT status FROM iot_deployment WHERE mode='simulation' AND environment=?", (env,)
    ).fetchone()
    if dep is None or dep[0] != 'active':
        _add_finding(
            findings, 'provenance_review', 'f02_deployment_inactive',
            f'F02 deployment for simulation/{env} missing or not active: {dep}',
        )

    cfg_enrollments = cfg.get('enrollments')
    if isinstance(cfg_enrollments, list):
        for enr in cfg_enrollments:
            if type(enr) is not dict:
                _add_finding(findings, 'provenance_review', 'invalid_enrollment_config',
                             'enrollment entry is not a dict')
                continue
            nid = enr.get('node_id')
            pref = enr.get('principal_ref')
            cver = enr.get('credential_version')
            node_row = f02.execute(
                "SELECT lifecycle, node_role FROM iot_node "
                "WHERE mode='simulation' AND environment=? AND node_id=?",
                (env, nid),
            ).fetchone()
            cred_row = f02.execute(
                "SELECT principal_ref, status FROM iot_credential_ref "
                "WHERE mode='simulation' AND environment=? AND node_id=? AND credential_version=?",
                (env, nid, cver),
            ).fetchone()
            if node_row is None or node_row[0] != 'active' or node_row[1] != 'main':
                _add_finding(
                    findings, 'provenance_review', 'enrollment_node_mismatch',
                    f'configured enrollment node {nid!r} not active main node in F02: {node_row}',
                )
            if cred_row is None or cred_row[0] != pref or cred_row[1] != 'active':
                _add_finding(
                    findings, 'provenance_review', 'enrollment_credential_mismatch',
                    f'configured enrollment credential for node {nid!r} mismatch in F02: {cred_row}',
                )

    all_auth_rows = _dict_rows(
        f03, 'SELECT * FROM f03_current_authority ORDER BY node_id, authority_revision'
    )
    live_auth_by_node: dict[str, dict] = {}
    for auth in all_auth_rows:
        nid = auth['node_id']
        f02_sess = f02.execute(
            "SELECT boot_id, credential_version, binding_revision, state "
            "FROM iot_session WHERE mode='simulation' AND environment=? AND node_id=? AND session_id=?",
            (env, nid, auth['session_id']),
        ).fetchone()
        if f02_sess is None:
            _add_finding(
                findings, 'provenance_review', 'f03_authority_session_missing_in_f02',
                f'node {nid!r} rev {auth["authority_revision"]}: session {auth["session_id"]!r} absent from F02',
            )
        else:
            if f02_sess[0] != auth['boot_id'] or f02_sess[2] != auth['binding_revision']:
                _add_finding(
                    findings, 'provenance_review', 'f03_f02_session_binding_conflict',
                    f'node {nid!r} rev {auth["authority_revision"]}: F03 boot/binding '
                    f'({auth["boot_id"]}, {auth["binding_revision"]}) != F02 ({f02_sess[0]}, {f02_sess[2]})',
                )
            if auth['superseded_at_utc'] is None:
                if nid in live_auth_by_node:
                    _add_finding(
                        findings, 'provenance_review', 'multiple_live_f03_authorities',
                        f'node {nid!r} has multiple unsuperseded f03_current_authority rows',
                    )
                live_auth_by_node[nid] = auth
                if f02_sess[3] != 'active':
                    _add_finding(
                        findings, 'provenance_review', 'f03_f02_live_session_inactive',
                        f'node {nid!r}: live F03 authority session {auth["session_id"]!r} is {f02_sess[3]!r} in F02',
                    )
                f02_live_rows = f02.execute(
                    "SELECT session_id, boot_id, credential_version, binding_revision "
                    "FROM iot_session WHERE mode='simulation' AND environment=? AND node_id=? AND state='active'",
                    (env, nid),
                ).fetchall()
                f02_boot_ok = f02.execute(
                    "SELECT state FROM iot_boot WHERE mode='simulation' AND environment=? AND node_id=? AND boot_id=?",
                    (env, nid, auth['boot_id']),
                ).fetchone()
                f02_bind_ok = f02.execute(
                    "SELECT status FROM iot_binding_revision "
                    "WHERE mode='simulation' AND environment=? AND node_id=? AND binding_revision=?",
                    (env, nid, auth['binding_revision']),
                ).fetchone()
                if (len(f02_live_rows) != 1 or
                        f02_live_rows[0][0] != auth['session_id'] or
                        f02_live_rows[0][1] != auth['boot_id'] or
                        f02_live_rows[0][3] != auth['binding_revision'] or
                        f02_boot_ok is None or f02_boot_ok[0] != 'active' or
                        f02_bind_ok is None or f02_bind_ok[0] != 'active'):
                    _add_finding(
                        findings, 'provenance_review', 'f03_f02_live_session_mismatch',
                        f'node {nid!r}: live F03 authority disagrees with F02 active session/boot/binding',
                    )

    # 2. Load owner operations, events, stop lineage, provenance tables
    owner_ops = {
        r['operation_id']: r
        for r in _dict_rows(owner, 'SELECT * FROM pump_simulation_operations ORDER BY operation_id')
    }
    owner_events_by_op: dict[str, list[dict]] = {}
    for ev in _dict_rows(
        owner,
        'SELECT event_id, operation_id, resource_key, event_type, expected_version, '
        'timestamp_utc, outcome, cycle_number, payload, rowid '
        'FROM pump_simulation_events ORDER BY operation_id, expected_version, rowid',
    ):
        owner_events_by_op.setdefault(ev['operation_id'], []).append(ev)

    stop_auths_by_id = {
        r['authorization_id']: r
        for r in _dict_rows(owner, 'SELECT * FROM pump_stop_authorizations ORDER BY authorization_id')
    }
    stop_admissions = {
        r['authorization_id']: r['admission_digest']
        for r in _dict_rows(owner, 'SELECT * FROM pump_stop_admissions')
    }
    stop_bindings_by_auth = {
        r['authorization_id']: r
        for r in _dict_rows(owner, 'SELECT * FROM pump_stop_command_bindings')
    }
    stop_bindings_by_cmd = {r['command_id']: r for r in stop_bindings_by_auth.values()}
    stop_intents_by_auth = {
        r['authorization_id']: r
        for r in _dict_rows(owner, 'SELECT * FROM pump_stop_publication_intents')
    }
    stop_pub_adm_by_auth = {
        r['authorization_id']: r
        for r in _dict_rows(owner, 'SELECT * FROM pump_stop_publication_admissions')
    }
    stop_consumptions_by_auth = {
        r['authorization_id']: r
        for r in _dict_rows(owner, 'SELECT * FROM pump_stop_publication_consumptions')
    }
    stop_receipt_prov_by_cmd = {
        r['command_id']: r
        for r in _dict_rows(owner, 'SELECT * FROM pump_stop_receipt_provenance')
    }
    meas_prov_by_run = {
        r['run_command_id']: r
        for r in _dict_rows(owner, 'SELECT * FROM pump_measurement_provenance')
    }

    # 3. Load F03 commands, preparations, links, outbox, attempts, inbox
    cmd_rows = _dict_rows(f03, 'SELECT * FROM f03_command_ledger ORDER BY command_id')
    cmd_by_id = {r['command_id']: r for r in cmd_rows}
    prep_rows = _dict_rows(f03, 'SELECT * FROM f03_preparation_intent ORDER BY request_id')
    preps_by_cmd = {r['command_id']: r for r in prep_rows if r['command_id'] is not None}
    preps_by_req = {r['request_id']: r for r in prep_rows}
    links_by_cmd = {
        r['command_id']: r for r in _dict_rows(f03, 'SELECT * FROM f03_domain_link')
    }
    outbox_by_cmd: dict[str, list[dict]] = {}
    for ob in _dict_rows(f03, 'SELECT * FROM f03_command_outbox ORDER BY command_id, attempt_no'):
        outbox_by_cmd.setdefault(ob['command_id'], []).append(ob)
    attempts_by_cmd: dict[str, list[dict]] = {}
    for at in _dict_rows(f03, 'SELECT * FROM f03_dispatch_attempt ORDER BY command_id, attempt_no, seq'):
        attempts_by_cmd.setdefault(at['command_id'], []).append(at)
    inbox_rows = _dict_rows(f03, 'SELECT * FROM f03_operation_inbox ORDER BY receipt_id')
    inbox_by_id = {r['receipt_id']: r for r in inbox_rows}

    seen_wire_seq: set[tuple[str, str, int]] = set()
    run_cmd_by_device_op: dict[str, str] = {}
    verified_commands = 0

    for row in cmd_rows:
        cid = row['command_id']
        params = _parse_json_obj(row['parameters_json'])
        if params is None:
            _add_finding(findings, 'provenance_review', 'invalid_command_parameters_json',
                         f'command {cid}: invalid parameters_json')
            continue
        if row['mode'] != 'simulation' or row['environment'] != env:
            _add_finding(findings, 'provenance_review', 'command_env_mismatch',
                         f'command {cid}: scope {row["mode"]}/{row["environment"]} != simulation/{env}')
        expected_rkey = pump_resource_key(row['farm'], row['plot'])
        if row['resource_key'] != expected_rkey:
            _add_finding(findings, 'provenance_review', 'command_resource_key_mismatch',
                         f'command {cid}: resource_key {row["resource_key"]!r} != {expected_rkey!r}')
        # Verify canonical command_sha256 and request_digest
        try:
            exp_cmd_sha = f03_contracts.command_digest(
                command_id=cid,
                operation_id=row['operation_id'],
                operation_version=row['operation_version'],
                resource_key=row['resource_key'],
                intent=row['intent'],
                parameters=params,
                expires_at_utc=row['expires_at_utc'],
                request_id=row['request_id'],
            )
            exp_req_digest = f03_contracts.content_digest({
                'request_id': row['request_id'],
                'scope': [row['mode'], row['environment'], row['tenant_id'], row['farm'], row['plot']],
                'node_id': row['node_id'],
                'device_id': row['device_id'],
                'resource_key': row['resource_key'],
                'operation_id': row['operation_id'],
                'operation_version': int(row['operation_version']),
                'intent': row['intent'],
                'parameters': params,
                'expires_at_utc': row['expires_at_utc'],
            })
        except Exception as exc:
            _add_finding(findings, 'provenance_review', 'command_digest_error',
                         f'command {cid}: canonical digest computation failed: {exc}')
            exp_cmd_sha = exp_req_digest = None
        if exp_cmd_sha is not None and row['command_sha256'] != exp_cmd_sha:
            _add_finding(findings, 'provenance_review', 'command_sha256_mismatch',
                         f'command {cid}: command_sha256 mismatches canonical recomputation')
        if exp_req_digest is not None and row['request_digest'] != exp_req_digest:
            _add_finding(findings, 'provenance_review', 'request_digest_mismatch',
                         f'command {cid}: request_digest mismatches canonical recomputation')

        # Revalidate issued F01 wire bytes & F02 session/grant at issuance
        if row['wire_sha256'] is not None or row['wire_payload'] is not None:
            if (row['wire_payload'] is None or row['wire_sha256'] is None or
                    row['wire_payload_sha256'] != row['wire_sha256']):
                _add_finding(findings, 'provenance_review', 'incomplete_issued_wire',
                             f'command {cid}: partial or mismatched wire_payload/wire_sha256')
            else:
                try:
                    frame = f03_connected._revalidated_command(f03, {
                        'command_id': cid,
                        'node_id': row['node_id'],
                        'wire_payload': bytes(row['wire_payload']),
                        'wire_sha256': row['wire_sha256'],
                    })
                except Exception as exc:
                    _add_finding(findings, 'provenance_review', 'issued_wire_invalid',
                                 f'command {cid}: issued wire revalidation failed: {exc}')
                else:
                    wseq = (frame.node_id, frame.boot_id, frame.sequence)
                    if wseq in seen_wire_seq:
                        _add_finding(findings, 'provenance_review', 'duplicate_wire_sequence',
                                     f'command {cid}: duplicate wire sequence {wseq}')
                    seen_wire_seq.add(wseq)
                    f02_iss = f02.execute(
                        "SELECT boot_id, binding_revision FROM iot_session "
                        "WHERE mode='simulation' AND environment=? AND node_id=? AND session_id=?",
                        (env, row['node_id'], row['wire_session_id']),
                    ).fetchone()
                    if (f02_iss is None or f02_iss[0] != frame.boot_id or
                            f02_iss[1] != frame.binding_revision):
                        _add_finding(
                            findings, 'provenance_review', 'issued_wire_f02_session_mismatch',
                            f'command {cid}: issued wire boot/session/binding mismatches F02 iot_session',
                        )
                    f02_node = f02.execute(
                        "SELECT node_role, lifecycle, tenant_id FROM iot_node "
                        "WHERE mode='simulation' AND environment=? AND node_id=?",
                        (env, row['node_id']),
                    ).fetchone()
                    f02_plot = f02.execute(
                        "SELECT status FROM iot_plot "
                        "WHERE mode='simulation' AND environment=? AND tenant_id=? AND farm_key=? AND plot_key=?",
                        (env, row['tenant_id'], row['farm'], row['plot']),
                    ).fetchone()
                    f02_bind = f02.execute(
                        "SELECT tenant_id FROM iot_binding_revision "
                        "WHERE mode='simulation' AND environment=? AND node_id=? AND binding_revision=?",
                        (env, row['node_id'], frame.binding_revision),
                    ).fetchone()
                    if (f02_node is None or f02_node[0] != 'main' or f02_node[2] != row['tenant_id'] or
                            f02_plot is None or f02_plot[0] != 'active' or
                            f02_bind is None or f02_bind[0] != row['tenant_id']):
                        _add_finding(
                            findings, 'provenance_review', 'issued_wire_f02_scope_mismatch',
                            f'command {cid}: F02 node/plot/binding_revision disagrees with command scope',
                        )
                    has_res_bindings = f02.execute(
                        "SELECT COUNT(*) FROM iot_resource_binding "
                        "WHERE mode='simulation' AND environment=? AND node_id=? AND binding_revision=?",
                        (env, row['node_id'], frame.binding_revision),
                    ).fetchone()[0] > 0
                    if has_res_bindings:
                        f02_grant = f02.execute(
                            "SELECT status FROM iot_resource_grant "
                            "WHERE mode='simulation' AND environment=? AND node_id=? AND binding_revision=? "
                            "AND resource_type='pump' AND resource_key=? AND grant_kind='pump_resource'",
                            (env, row['node_id'], frame.binding_revision, row['resource_key']),
                        ).fetchone()
                        if f02_grant is None:
                            _add_finding(
                                findings, 'provenance_review', 'issued_wire_f02_grant_missing',
                                f'command {cid}: F02 pump_resource grant absent at binding_revision={frame.binding_revision}',
                            )
                    else:
                        chan_scope = f02.execute(
                            "SELECT COUNT(*) FROM iot_channel_revision "
                            "WHERE mode='simulation' AND environment=? AND node_id=? AND binding_revision=? "
                            "AND tenant_id=? AND farm_key=? AND plot_key=? AND status='enabled'",
                            (env, row['node_id'], frame.binding_revision,
                             row['tenant_id'], row['farm'], row['plot']),
                        ).fetchone()[0]
                        if chan_scope == 0:
                            _add_finding(
                                findings, 'provenance_review', 'issued_wire_f02_plot_binding_missing',
                                f'command {cid}: F02 node has no enabled plot binding for {row["farm"]}/{row["plot"]}',
                            )
                    body = frame.body
                    exp_wire_intent = f03_wire.INTENT_TO_WIRE.get(row['intent'], (None, None))[1]
                    if (not isinstance(body, F01.CommandV2) or
                            body.command_id != cid or
                            body.operation_id != row['operation_id'] or
                            body.operation_version != row['operation_version'] or
                            body.resource.resource_type != row['resource_type'] or
                            body.resource.resource_key != row['resource_key'] or
                            body.intent != exp_wire_intent or
                            body.expires_at != row['expires_at_utc']):
                        _add_finding(
                            findings, 'provenance_review', 'issued_wire_ledger_mismatch',
                            f'command {cid}: F01 CommandV2 body disagrees with f03_command_ledger row',
                        )

        # Intent-specific provenance checks
        if row['intent'] == 'pump_run':
            if row['operation_id'] in run_cmd_by_device_op:
                _add_finding(
                    findings, 'provenance_review', 'duplicate_run_for_operation',
                    f'device operation_id {row["operation_id"]!r} has multiple pump_run commands',
                )
            run_cmd_by_device_op[row['operation_id']] = cid
            prep = preps_by_cmd.get(cid) or preps_by_req.get(row['request_id'])
            if prep is None:
                _add_finding(
                    findings, 'provenance_review', 'missing_preparation_intent',
                    f'pump_run command {cid} lacks f03_preparation_intent',
                )
            else:
                if (prep['request_id'] != row['request_id'] or
                        prep['resource_key'] != row['resource_key'] or
                        (prep['command_id'] is not None and prep['command_id'] != cid)):
                    _add_finding(
                        findings, 'provenance_review', 'preparation_intent_mismatch',
                        f'pump_run command {cid}: f03_preparation_intent disagrees with command ledger',
                    )
                domain_op_id = prep['domain_operation_id']
                if domain_op_id is None or domain_op_id not in owner_ops:
                    _add_finding(
                        findings, 'provenance_review', 'missing_owner_operation',
                        f'pump_run command {cid}: prepared domain_operation_id {domain_op_id!r} absent from owner DB',
                    )
                else:
                    op_row = owner_ops[domain_op_id]
                    if (op_row['resource_key'] != row['resource_key'] or
                            op_row['farm'] != row['farm'] or
                            op_row['plot'] != row['plot'] or
                            op_row['environment'] != prep['environment'] or
                            op_row['created_by_event_id'] != prep['event_id'] or
                            domain_op_id != row['operation_id']):
                        _add_finding(
                            findings, 'provenance_review', 'owner_operation_scope_or_event_mismatch',
                            f'pump_run command {cid}: owner op {domain_op_id!r} disagrees with preparation/command',
                        )
            link = links_by_cmd.get(cid)
            if link is not None:
                if (link['resource_key'] != row['resource_key'] or
                        (link['resolved'] and link['operation_id'] is None) or
                        (prep is not None and link['operation_id'] is not None and
                         link['operation_id'] != prep['domain_operation_id'])):
                    _add_finding(
                        findings, 'provenance_review', 'domain_link_mismatch',
                        f'pump_run command {cid}: f03_domain_link disagrees with command/preparation',
                    )
                if not link['resolved']:
                    _add_unresolved(
                        unresolved, 'f03_domain_link', 'unresolved_domain_link_attempt',
                        f'pump_run command {cid}: f03_domain_link resolved=0 (interrupted before link resolution)',
                    )
                if link['operation_id'] is not None and link['operation_id'] not in owner_ops:
                    _add_finding(
                        findings, 'provenance_review', 'domain_link_missing_owner_op',
                        f'pump_run command {cid}: linked operation_id {link["operation_id"]!r} absent from owner DB',
                    )
        elif row['intent'] == 'pump_stop':
            cmd_rec = f03_ledger.get_command(f03, cid)

            class _ReadOnlyLinks:
                @staticmethod
                def get(run_cid: str):
                    lk = links_by_cmd.get(run_cid)
                    if lk is None:
                        return None
                    return f03_domain.DomainLink(
                        command_id=lk['command_id'],
                        operation_id=lk['operation_id'],
                        resource_key=lk['resource_key'],
                        event_id=lk['event_id'],
                        resolved=bool(lk['resolved']),
                        duplicate=bool(lk['duplicate']),
                    )

            try:
                orig_run, _stop_target, _stop_ver = f03_domain.validate_original_stop_link(
                    cmd_rec, _ReadOnlyLinks
                )
            except Exception as exc:
                _add_finding(
                    findings, 'provenance_review', 'invalid_stop_original_run_link',
                    f'pump_stop command {cid}: validate_original_stop_link failed: {exc}',
                )
                orig_run = None
            stop_bind = stop_bindings_by_cmd.get(cid)
            if stop_bind is None:
                _add_finding(
                    findings, 'provenance_review', 'stop_command_missing_owner_binding',
                    f'pump_stop command {cid} lacks pump_stop_command_bindings row in owner DB',
                )
            else:
                auth_id = stop_bind['authorization_id']
                sauth = stop_auths_by_id.get(auth_id)
                if sauth is None:
                    _add_finding(
                        findings, 'provenance_review', 'stop_binding_missing_authorization',
                        f'pump_stop command {cid}: authorization_id {auth_id!r} missing from pump_stop_authorizations',
                    )
                else:
                    if (stop_bind['wire_sha256'] != row['wire_sha256'] or
                            stop_bind['authority_revision'] != row['wire_authority_revision'] or
                            stop_bind['session_id'] != row['wire_session_id']):
                        _add_finding(
                            findings, 'provenance_review', 'stop_binding_wire_mismatch',
                            f'pump_stop command {cid}: pump_stop_command_bindings mismatches issued F03 wire',
                        )
                    if orig_run is not None and sauth['run_command_id'] != orig_run.command_id:
                        _add_finding(
                            findings, 'provenance_review', 'stop_auth_run_mismatch',
                            f'pump_stop command {cid}: authorization run_command_id disagrees with F03 original run',
                        )
                    if (sauth['device_operation_id'] != row['operation_id'] or
                            sauth['resource_key'] != row['resource_key'] or
                            sauth['node_id'] != row['node_id'] or
                            sauth['deployment_mode'] != row['mode'] or
                            sauth['deployment_environment'] != row['environment'] or
                            sauth['tenant_id'] != row['tenant_id'] or
                            sauth['expires_at_utc'] != row['expires_at_utc'] or
                            sauth['request_digest'] != row['request_digest']):
                        _add_finding(
                            findings, 'provenance_review', 'stop_auth_command_mismatch',
                            f'pump_stop command {cid}: pump_stop_authorizations disagrees with F03 stop command',
                        )
                    expected_scoped_key = hashlib.sha256(_pump_fingerprint({
                        'scope': [row['mode'], row['environment'], row['tenant_id'], row['farm'], row['plot']],
                        'request_id': row['request_id'],
                    }).encode()).hexdigest()
                    auth_fields = [
                        sauth['authorization_id'], sauth['request_key'], sauth['run_command_id'],
                        sauth['device_operation_id'], sauth['domain_operation_id'], sauth['owner_version'],
                        sauth['creation_event_id'], sauth['resource_key'], sauth['deployment_mode'],
                        sauth['deployment_environment'], sauth['tenant_id'], sauth['node_id'],
                        sauth['issuance_session_id'], sauth['expires_at_utc'], sauth['request_digest'],
                    ]
                    exp_adm_digest = hashlib.sha256(_pump_fingerprint(auth_fields).encode()).hexdigest()
                    if (sauth['request_key'] != expected_scoped_key or
                            sauth['authorization_id'] != 'stop-' + expected_scoped_key or
                            stop_admissions.get(auth_id) != exp_adm_digest):
                        _add_finding(
                            findings, 'provenance_review', 'stop_admission_digest_mismatch',
                            f'pump_stop command {cid}: pump_stop_admissions digest or request_key mismatch',
                        )
                    s_intent = stop_intents_by_auth.get(auth_id)
                    s_pub_adm = stop_pub_adm_by_auth.get(auth_id)
                    s_cons = stop_consumptions_by_auth.get(auth_id)
                    ob_rows = outbox_by_cmd.get(cid, [])
                    if sauth['state'] in ('possibly_sent', 'observed', 'resolved'):
                        if s_intent is None or s_pub_adm is None:
                            _add_finding(
                                findings, 'provenance_review', 'stop_publication_lineage_missing',
                                f'pump_stop {cid}: state={sauth["state"]!r} lacks publication intent/admission',
                            )
                        else:
                            if (s_pub_adm['command_id'] != cid or
                                    s_pub_adm['wire_sha256'] != row['wire_sha256'] or
                                    s_pub_adm['attempt_no'] != s_intent['attempt_no'] or
                                    s_pub_adm['owner_token_sha256'] != s_intent['owner_token_sha256']):
                                _add_finding(
                                    findings, 'provenance_review', 'stop_publication_admission_mismatch',
                                    f'pump_stop {cid}: pump_stop_publication_admissions mismatches intent/wire',
                                )
                            if len(ob_rows) == 1:
                                ob0 = ob_rows[0]
                                if (ob0['attempt_no'] != s_pub_adm['attempt_no'] or
                                        ob0['reserved_at_utc'] != s_pub_adm['reserved_at_utc']):
                                    _add_finding(
                                        findings, 'provenance_review', 'stop_outbox_reservation_mismatch',
                                        f'pump_stop {cid}: outbox reservation disagrees with stop publication admission',
                                    )
                    if sauth['state'] in ('observed', 'resolved'):
                        if s_cons is None or s_cons['command_id'] != cid:
                            _add_finding(
                                findings, 'provenance_review', 'stop_consumption_missing',
                                f'pump_stop {cid}: state={sauth["state"]!r} lacks pump_stop_publication_consumptions',
                            )
                        if cid not in stop_receipt_prov_by_cmd:
                            _add_finding(
                                findings, 'provenance_review', 'stop_receipt_provenance_missing',
                                f'pump_stop {cid}: state={sauth["state"]!r} lacks pump_stop_receipt_provenance',
                            )
                    if sauth['state'] not in ('resolved', 'invalidated'):
                        _add_unresolved(
                            unresolved, 'owner_stop_authorization', 'unresolved_stop_authorization',
                            f'stop authorization {auth_id} for command {cid} is in state {sauth["state"]!r}',
                        )
        verified_commands += 1

    # 4. Check for orphan preparation/link/stop rows
    for p in prep_rows:
        if p['command_id'] is not None and p['command_id'] not in cmd_by_id:
            _add_finding(findings, 'provenance_review', 'orphan_preparation_intent',
                         f'f03_preparation_intent {p["request_id"]!r} references missing command {p["command_id"]!r}')
        if p['state'] in ('preparing', 'prepared'):
            _add_unresolved(
                unresolved, 'f03_preparation_intent', 'unlinked_preparation_intent',
                f'f03_preparation_intent {p["request_id"]!r} is in state {p["state"]!r}',
            )
    for cid in sorted(set(links_by_cmd) - set(cmd_by_id)):
        _add_finding(findings, 'provenance_review', 'orphan_domain_link',
                     f'f03_domain_link references missing command {cid!r}')
    for auth_id, sauth in sorted(stop_auths_by_id.items()):
        if sauth['run_command_id'] not in cmd_by_id:
            _add_finding(findings, 'provenance_review', 'orphan_stop_authorization_run',
                         f'stop authorization {auth_id} references missing run command {sauth["run_command_id"]!r}')
        if sauth['domain_operation_id'] not in owner_ops:
            _add_finding(findings, 'provenance_review', 'orphan_stop_authorization_op',
                         f'stop authorization {auth_id} references missing owner op {sauth["domain_operation_id"]!r}')
        if auth_id not in stop_admissions:
            _add_finding(findings, 'provenance_review', 'stop_authorization_missing_admission',
                         f'stop authorization {auth_id} lacks pump_stop_admissions row')
        if sauth['state'] != 'authorized' and auth_id not in stop_bindings_by_auth:
            _add_finding(findings, 'provenance_review', 'stop_authorization_missing_binding',
                         f'stop authorization {auth_id} in state {sauth["state"]!r} lacks binding')
    for cid in sorted(set(stop_bindings_by_cmd) - set(cmd_by_id)):
        _add_finding(findings, 'provenance_review', 'orphan_stop_binding',
                     f'pump_stop_command_bindings references missing command {cid!r}')

    # 5. Validate F03 outbox & dispatch attempts (conserving genuine unresolved uncertainty!)
    unresolved_publications: list[dict] = []
    for cid, ob_rows in sorted(outbox_by_cmd.items()):
        if cid not in cmd_by_id:
            _add_finding(findings, 'provenance_review', 'orphan_outbox_row',
                         f'f03_command_outbox references missing command {cid!r}')
            continue
        cmd = cmd_by_id[cid]
        reserved_rows = [r for r in ob_rows if r['reserved_at_utc'] is not None]
        if len(reserved_rows) > 1:
            _add_finding(
                findings, 'provenance_review', 'multiple_dispatch_reservations',
                f'command {cid} has {len(reserved_rows)} reserved outbox attempts',
            )
        for ob in ob_rows:
            st = ob['state']
            if ob['reserved_at_utc'] is not None and cmd['wire_sha256'] is None:
                _add_finding(
                    findings, 'provenance_review', 'reserved_without_issued_wire',
                    f'command {cid} attempt {ob["attempt_no"]} reserved without issued wire_sha256',
                )
            if st == 'SENT':
                if ob['reserved_at_utc'] is None or ob['sent_at_utc'] is None:
                    _add_finding(
                        findings, 'provenance_review', 'sent_missing_timestamps',
                        f'command {cid} attempt {ob["attempt_no"]} SENT without reserved_at_utc/sent_at_utc',
                    )
            elif ob['reserved_at_utc'] is not None and ob['sent_at_utc'] is None:
                unresolved_publications.append({
                    'command_id': cid,
                    'operation_id': cmd['operation_id'],
                    'intent': cmd['intent'],
                    'resource_key': cmd['resource_key'],
                    'attempt_no': ob['attempt_no'],
                    'outbox_state': st,
                    'reserved_at_utc': ob['reserved_at_utc'],
                    'sent_at_utc': None,
                    'wire_sha256': cmd['wire_sha256'],
                })
                _add_unresolved(
                    unresolved, 'f03_outbox', 'unresolved_possible_publication',
                    f'command {cid} ({cmd["intent"]}) attempt {ob["attempt_no"]} is {st} with '
                    f'reserved_at_utc={ob["reserved_at_utc"]} and sent_at_utc=NULL',
                )
            elif st in ('PENDING', 'CLAIMED'):
                _add_unresolved(
                    unresolved, 'f03_outbox', 'pending_or_claimed_outbox',
                    f'command {cid} attempt {ob["attempt_no"]} is in non-terminal outbox state {st!r}',
                )
        ob_nums = {r['attempt_no'] for r in ob_rows}
        for at in attempts_by_cmd.get(cid, []):
            if at['attempt_no'] not in ob_nums:
                _add_finding(
                    findings, 'provenance_review', 'orphan_dispatch_attempt',
                    f'command {cid} f03_dispatch_attempt {at["attempt_no"]} lacks outbox row',
                )

    # 6. Validate every F03 inbox receipt identity, content digest, command correlation, conflict freedom
    seen_logical_obs: dict[tuple, str] = {}
    for rec in inbox_rows:
        rid = rec['receipt_id']
        cid = rec['command_id']
        if cid not in cmd_by_id:
            _add_finding(findings, 'provenance_review', 'orphan_inbox_receipt',
                         f'receipt {rid} references missing command {cid!r}')
            continue
        cmd = cmd_by_id[cid]
        payload = _parse_json_obj(rec['payload_json'])
        if payload is None:
            _add_finding(findings, 'provenance_review', 'invalid_receipt_payload_json',
                         f'receipt {rid}: payload_json is not a JSON object')
            continue
        if rec['payload_sha256'] != f03_contracts.content_digest(payload):
            _add_finding(findings, 'provenance_review', 'receipt_payload_sha256_mismatch',
                         f'receipt {rid}: payload_sha256 mismatch')
        if payload.get('command_id') != cid or payload.get('command_sha256') != rec['command_sha256']:
            _add_finding(findings, 'provenance_review', 'receipt_command_field_mismatch',
                         f'receipt {rid}: payload command_id/command_sha256 disagrees with inbox row')
        if cmd['wire_sha256'] is None or rec['command_sha256'] != cmd['wire_sha256']:
            _add_finding(
                findings, 'provenance_review', 'receipt_wire_digest_mismatch',
                f'receipt {rid}: command_sha256 {rec["command_sha256"]!r} != issued wire_sha256 {cmd["wire_sha256"]!r}',
            )
        exp_rid, err = _reconstruct_inbox_receipt_id(rec['kind'], payload)
        if err is not None:
            _add_finding(findings, 'provenance_review', 'receipt_schema_invalid',
                         f'receipt {rid}: {err}')
        else:
            if rid != exp_rid:
                _add_finding(
                    findings, 'provenance_review', 'receipt_id_mismatch',
                    f'receipt {rid!r} does not match canonical recomputed id {exp_rid!r}',
                )
            if rec['kind'] == 'ack' and 'stable_receipt_id' in payload:
                srid = payload.get('stable_receipt_id')
                if (not isinstance(srid, str) or not srid.startswith('ack-stable:') or
                        _SHA256_RE.match(srid[len('ack-stable:'):]) is None):
                    _add_finding(findings, 'provenance_review', 'invalid_stable_receipt_id',
                                 f'receipt {rid}: malformed stable_receipt_id')
        if rec['kind'] == 'result':
            lkey = f03_inbox._logical_observation_key(payload)
            if lkey in seen_logical_obs and seen_logical_obs[lkey] != rec['payload_sha256']:
                _add_finding(
                    findings, 'provenance_review', 'conflicting_logical_receipts',
                    f'command {cid}: conflicting result receipts for logical observation {lkey}',
                )
            seen_logical_obs[lkey] = rec['payload_sha256']
        if not any(ob['reserved_at_utc'] is not None for ob in outbox_by_cmd.get(cid, [])):
            _add_finding(
                findings, 'provenance_review', 'receipt_for_unreserved_command',
                f'receipt {rid} references command {cid} with no reserved outbox attempt',
            )

    # 7. Validate pump_stop_receipt_provenance
    validated_stop_proofs: dict[str, dict] = {}
    for cid, proof in sorted(stop_receipt_prov_by_cmd.items()):
        cmd = cmd_by_id.get(cid)
        if cmd is None or cmd['intent'] != 'pump_stop':
            _add_finding(findings, 'provenance_review', 'orphan_stop_receipt_provenance',
                         f'pump_stop_receipt_provenance references missing/non-stop command {cid!r}')
            continue
        encoded = proof['evidence_json']
        if hashlib.sha256(encoded.encode('utf-8')).hexdigest() != proof['evidence_sha256']:
            _add_finding(findings, 'provenance_review', 'stop_provenance_digest_mismatch',
                         f'pump_stop {cid}: evidence_sha256 mismatch')
            continue
        ev_meta = _parse_json_obj(encoded)
        if ev_meta is None:
            _add_finding(findings, 'provenance_review', 'stop_provenance_json_invalid',
                         f'pump_stop {cid}: evidence_json invalid')
            continue
        inbox_row = inbox_by_id.get(proof['receipt_id'])
        sauth = stop_auths_by_id.get(proof['authorization_id'])
        if inbox_row is None or sauth is None:
            _add_finding(findings, 'provenance_review', 'stop_provenance_missing_refs',
                         f'pump_stop {cid}: receipt or stop authorization missing')
            continue
        raw = bytes(proof['raw_message'])
        try:
            msg = F01.validate_message(
                raw,
                expected_deployment=F01.Deployment(cmd['mode'], cmd['environment']),
                expected_protocol_version=F01.PROTOCOL_VERSION_V3,
            )
        except Exception as exc:
            _add_finding(findings, 'provenance_review', 'stop_provenance_f01_invalid',
                         f'pump_stop {cid}: F01.validate_message failed: {exc}')
            continue
        inb_payload = _parse_json_obj(inbox_row['payload_json']) or {}
        body = msg.body
        ev_obj = getattr(body, 'evidence', None)
        ok = (
            proof['version'] == 1 and
            inbox_row['kind'] == 'result' and
            inbox_row['command_id'] == cid and
            inbox_row['applied'] == 1 and
            inbox_row['command_sha256'] == cmd['wire_sha256'] and
            inbox_row['command_sha256'] == ev_meta.get('issued_sha256') and
            inbox_row['payload_sha256'] == ev_meta.get('inbox_payload_sha256') and
            hashlib.sha256(raw).hexdigest() == ev_meta.get('raw_wrapper_sha256') and
            msg.content_sha256 == ev_meta.get('content_sha256') and
            (msg.kind, msg.event_id, msg.sequence, msg.sent_at, msg.node_id, msg.session_id,
             msg.boot_id, msg.binding_revision) == (
                'result', ev_meta.get('event_id'), ev_meta.get('sequence'), ev_meta.get('sent_at'),
                ev_meta.get('node_id'), ev_meta.get('session_id'), ev_meta.get('boot_id'),
                ev_meta.get('binding_revision')
            ) and
            (ev_meta.get('version'), ev_meta.get('receipt_id'), ev_meta.get('kind'),
             ev_meta.get('command_id'), ev_meta.get('credential_id'), ev_meta.get('session_id'),
             ev_meta.get('authority_revision'), ev_meta.get('node_id'), ev_meta.get('device_id'),
             ev_meta.get('mode'), ev_meta.get('environment'), ev_meta.get('tenant_id'),
             ev_meta.get('resource_key'), ev_meta.get('operation_id'), ev_meta.get('operation_version')) == (
                1, proof['receipt_id'], 'result', cid, cmd['wire_credential_id'], cmd['wire_session_id'],
                cmd['wire_authority_revision'], cmd['node_id'], cmd['device_id'], cmd['mode'],
                cmd['environment'], cmd['tenant_id'], cmd['resource_key'], cmd['operation_id'],
                cmd['operation_version']
            ) and
            isinstance(ev_meta.get('principal_ref'), str) and bool(ev_meta['principal_ref']) and
            isinstance(ev_meta.get('broker_subject'), str) and bool(ev_meta['broker_subject']) and
            type(ev_meta.get('credential_version')) is int and ev_meta['credential_version'] >= 1 and
            (ev_meta.get('farm'), ev_meta.get('plot'), ev_meta.get('resource_type'),
             ev_meta.get('source_topic')) == (
                cmd['farm'], cmd['plot'], 'pump', 'agrisense/up/' + cmd['node_id']
            ) and
            ev_meta.get('ordering') == 'f02-exclusive-lease-at-f03-receipt-admission' and
            type(ev_meta.get('lease_generation')) is int and ev_meta['lease_generation'] >= 1 and
            ev_meta.get('admitted_at') == inbox_row['received_at_utc'] and
            (body.command_id, body.command_sha256, body.resource.resource_type,
             body.resource.resource_key, body.result_kind, body.outcome, body.observed_at) == (
                cid, inbox_row['command_sha256'], 'pump', cmd['resource_key'],
                'pump_stop', 'completed', ev_meta.get('observed_at')
            ) and
            ev_obj is not None and
            getattr(ev_obj, 'reported_state', None) == 'stopped' and
            getattr(ev_obj, 'synthetic', None) is True and
            getattr(ev_obj, 'quality', None) == 'good' and
            inb_payload.get('reported_state') == 'stopped' and
            inb_payload.get('result_kind') == 'pump_stop' and
            inb_payload.get('observed_at_utc') == body.observed_at and
            inb_payload.get('outcome') == body.outcome and
            inb_payload.get('synthetic') is True
        )
        if not ok:
            _add_finding(
                findings, 'provenance_review', 'stop_provenance_correspondence_failed',
                f'pump_stop {cid}: pump_stop_receipt_provenance fails full F01/F03/owner correspondence',
            )
        else:
            validated_stop_proofs[cid] = {
                'receipt_id': proof['receipt_id'],
                'authorization_id': proof['authorization_id'],
                'observed_at': body.observed_at,
                'meta': ev_meta,
                'raw_wrapper_sha256': ev_meta['raw_wrapper_sha256'],
            }

    # 8. Validate pump_measurement_provenance
    validated_meas_by_op: dict[str, dict] = {}
    for run_cid, proof in sorted(meas_prov_by_run.items()):
        run_cmd = cmd_by_id.get(run_cid)
        stop_cid = proof['stop_command_id']
        stop_cmd = cmd_by_id.get(stop_cid)
        if run_cmd is None or run_cmd['intent'] != 'pump_run' or stop_cmd is None or stop_cmd['intent'] != 'pump_stop':
            _add_finding(
                findings, 'provenance_review', 'orphan_measurement_provenance',
                f'pump_measurement_provenance references missing run {run_cid!r} or stop {stop_cid!r}',
            )
            continue
        encoded = proof['evidence_json']
        if hashlib.sha256(encoded.encode('utf-8')).hexdigest() != proof['evidence_sha256']:
            _add_finding(findings, 'provenance_review', 'measurement_provenance_digest_mismatch',
                         f'run {run_cid}: measurement evidence_sha256 mismatch')
            continue
        ev_meta = _parse_json_obj(encoded)
        if ev_meta is None:
            _add_finding(findings, 'provenance_review', 'measurement_provenance_json_invalid',
                         f'run {run_cid}: measurement evidence_json invalid')
            continue
        inbox_row = inbox_by_id.get(proof['receipt_id'])
        sauth = stop_auths_by_id.get(proof['authorization_id'])
        stop_checked = validated_stop_proofs.get(stop_cid)
        if inbox_row is None or sauth is None or stop_checked is None:
            _add_finding(
                findings, 'provenance_review', 'measurement_provenance_missing_refs',
                f'run {run_cid}: measurement receipt, stop auth, or validated stop proof missing',
            )
            continue
        raw = bytes(proof['raw_message'])
        try:
            msg = F01.validate_message(
                raw,
                expected_deployment=F01.Deployment(run_cmd['mode'], run_cmd['environment']),
                expected_protocol_version=F01.PROTOCOL_VERSION_V3,
            )
        except Exception as exc:
            _add_finding(findings, 'provenance_review', 'measurement_provenance_f01_invalid',
                         f'run {run_cid}: measurement F01.validate_message failed: {exc}')
            continue
        inb_payload = _parse_json_obj(inbox_row['payload_json']) or {}
        body = msg.body
        ev_obj = getattr(body, 'evidence', None)
        stop_meta = stop_checked['meta']
        ok = (
            proof['version'] == 1 and
            inbox_row['kind'] == 'result' and
            inbox_row['command_id'] == run_cid and
            inbox_row['applied'] == 0 and
            run_cmd['disposition'] == 'SUPERSEDED' and
            inbox_row['command_sha256'] == run_cmd['wire_sha256'] and
            inbox_row['command_sha256'] == ev_meta.get('issued_sha256') and
            inbox_row['payload_sha256'] == ev_meta.get('inbox_payload_sha256') and
            hashlib.sha256(raw).hexdigest() == ev_meta.get('raw_wrapper_sha256') and
            msg.content_sha256 == ev_meta.get('content_sha256') and
            (msg.kind, msg.event_id, msg.sequence, msg.sent_at, msg.node_id, msg.boot_id,
             msg.session_id, msg.binding_revision) == (
                'operation_evidence', ev_meta.get('event_id'), ev_meta.get('sequence'),
                ev_meta.get('sent_at'), ev_meta.get('node_id'), ev_meta.get('boot_id'),
                ev_meta.get('session_id'), ev_meta.get('binding_revision')
            ) and
            (ev_meta.get('version'), ev_meta.get('receipt_id'), ev_meta.get('kind'),
             ev_meta.get('run_command_id'), ev_meta.get('stop_command_id'), ev_meta.get('authorization_id'),
             ev_meta.get('credential_id'), ev_meta.get('session_id'), ev_meta.get('authority_revision'),
             ev_meta.get('node_id'), ev_meta.get('device_id'), ev_meta.get('mode'),
             ev_meta.get('environment'), ev_meta.get('tenant_id'), ev_meta.get('farm'),
             ev_meta.get('plot'), ev_meta.get('resource_type'), ev_meta.get('resource_key'),
             ev_meta.get('operation_id'), ev_meta.get('admitted_at')) == (
                1, proof['receipt_id'], 'operation_evidence', run_cid, stop_cid, proof['authorization_id'],
                run_cmd['wire_credential_id'], run_cmd['wire_session_id'], run_cmd['wire_authority_revision'],
                run_cmd['node_id'], run_cmd['device_id'], run_cmd['mode'], run_cmd['environment'],
                run_cmd['tenant_id'], run_cmd['farm'], run_cmd['plot'], 'pump',
                run_cmd['resource_key'], run_cmd['operation_id'], inbox_row['received_at_utc']
            ) and
            ev_meta.get('source_topic') == 'agrisense/up/' + run_cmd['node_id'] and
            ev_meta.get('ordering') == 'f02-exclusive-lease-at-f03-receipt-admission' and
            type(ev_meta.get('lease_generation')) is int and ev_meta['lease_generation'] >= 1 and
            type(ev_meta.get('credential_version')) is int and ev_meta['credential_version'] >= 1 and
            bool(ev_meta.get('principal_ref')) and bool(ev_meta.get('broker_subject')) and
            bool(ev_meta.get('transport_received_at')) and
            isinstance(ev_meta.get('synthetic_source_identity'), str) and
            _SHA256_RE.match(ev_meta['synthetic_source_identity']) is not None and
            ev_obj is not None and
            body.operation_id == run_cmd['operation_id'] and
            body.resource.resource_key == run_cmd['resource_key'] and
            body.resource.resource_type == 'pump' and
            body.operation_version == ev_meta.get('operation_version') and
            body.observed_at == ev_meta.get('observed_at') and
            inb_payload.get('evidence_kind') == 'operation_evidence' and
            inb_payload.get('operation_id') == body.operation_id and
            inb_payload.get('operation_version') == body.operation_version and
            inb_payload.get('observed_at_utc') == body.observed_at and
            ev_obj.synthetic is True and ev_obj.quality == 'ok' and
            ev_obj.calibration_provenance == 'synthetic_fixture' and
            ev_obj.source == 'synthetic-flow-' + run_cmd['node_id'] and
            stop_checked['authorization_id'] == proof['authorization_id'] and
            stop_checked['receipt_id'] == ev_meta.get('stop_receipt_id') and
            sauth['state'] in ('observed', 'resolved') and
            (stop_meta.get('principal_ref'), stop_meta.get('credential_id'),
             stop_meta.get('credential_version'), stop_meta.get('boot_id'),
             stop_meta.get('binding_revision')) == (
                ev_meta.get('principal_ref'), ev_meta.get('credential_id'),
                ev_meta.get('credential_version'), ev_meta.get('boot_id'),
                ev_meta.get('binding_revision')
            ) and
            body.operation_version == sauth['owner_version'] + 1 and
            body.observed_at == stop_checked['observed_at'] and
            ev_obj.evidence_timestamp == body.observed_at
        )
        if ok:
            for attr, key in (('source', 'source'), ('quality', 'quality'), ('synthetic', 'synthetic'),
                              ('calibration_provenance', 'calibration_provenance'),
                              ('evidence_timestamp', 'evidence_timestamp'),
                              ('delivered_ml', 'delivered_ml'), ('flow_ml_per_min', 'flow_ml_per_min'),
                              ('execution_duration_s', 'execution_duration_s')):
                if getattr(ev_obj, attr, None) != ev_meta.get(key) or (
                        key != 'source' and inb_payload.get(key) != getattr(ev_obj, attr, None)):
                    ok = False
                    break
        if not ok:
            _add_finding(
                findings, 'provenance_review', 'measurement_provenance_correspondence_failed',
                f'run {run_cid}: pump_measurement_provenance fails full F01/F03/stop correspondence',
            )
        else:
            validated_meas_by_op[sauth['domain_operation_id']] = {
                'receipt_id': proof['receipt_id'],
                'run_command_id': run_cid,
                'stop_command_id': stop_cid,
                'authorization_id': proof['authorization_id'],
                'content_sha256': msg.content_sha256,
                'delivered_ml': ev_obj.delivered_ml,
                'flow_ml_per_min': ev_obj.flow_ml_per_min,
                'execution_duration_s': ev_obj.execution_duration_s,
                'observed_at': body.observed_at,
                'operation_version': body.operation_version,
            }

    # 9. Validate every owner operation's relational/payload consistency, event timeline & confirmation provenance
    prep_by_domain_op = {
        p['domain_operation_id']: p for p in prep_rows if p['domain_operation_id'] is not None
    }
    for op_id, op_row in sorted(owner_ops.items()):
        rec = _parse_json_obj(op_row['payload'])
        if rec is None:
            _add_finding(findings, 'provenance_review', 'owner_op_invalid_json',
                         f'owner op {op_id}: payload invalid JSON object')
            continue
        for col in ('operation_id', 'resource_key', 'farm', 'plot', 'environment',
                    'status', 'version', 'created_by_event_id', 'cycle_number'):
            if op_row[col] != rec.get(col):
                _add_finding(
                    findings, 'provenance_review', 'owner_op_column_payload_mismatch',
                    f'owner op {op_id}: column {col}={op_row[col]!r} != payload {rec.get(col)!r}',
                )
        for fcol in ('reservation_ml', 'delivered_ml', 'uncertain_ml'):
            if (_finite_number(op_row[fcol]) is None or _finite_number(rec.get(fcol)) is None or
                    Fraction(float(op_row[fcol])) != Fraction(float(rec[fcol]))):
                _add_finding(
                    findings, 'provenance_review', 'owner_op_numeric_payload_mismatch',
                    f'owner op {op_id}: numeric column {fcol} disagrees with payload',
                )
        evs = owner_events_by_op.get(op_id, [])
        if not evs:
            _add_finding(findings, 'provenance_review', 'owner_op_missing_events',
                         f'owner op {op_id}: has no pump_simulation_events history')
            continue
        first = evs[0]
        if (first['event_type'] != 'create' or first['expected_version'] != 0 or
                first['event_id'] != op_row['created_by_event_id']):
            _add_finding(
                findings, 'provenance_review', 'owner_op_create_event_mismatch',
                f'owner op {op_id}: initial event does not match created_by_event_id/create/v0',
            )
        expected_versions = [e['expected_version'] for e in evs]
        if expected_versions != list(range(len(evs))) or len(evs) != op_row['version']:
            _add_finding(
                findings, 'provenance_review', 'owner_op_version_sequence_mismatch',
                f'owner op {op_id}: event expected_versions {expected_versions} mismatch version={op_row["version"]}',
            )
        last_payload = _parse_json_obj(evs[-1]['payload']) or {}
        if evs[-1]['event_type'] != 'create':
            if last_payload.get('to_state') != op_row['status']:
                _add_finding(
                    findings, 'provenance_review', 'owner_op_final_event_state_mismatch',
                    f'owner op {op_id}: last event to_state {last_payload.get("to_state")!r} != status {op_row["status"]!r}',
                )
        elif op_row['status'] != 'command_created':
            _add_finding(
                findings, 'provenance_review', 'owner_op_create_only_unexpected_status',
                f'owner op {op_id}: create-only history has status {op_row["status"]!r}',
            )
        if op_row['status'] == 'confirmed' and op_id in prep_by_domain_op:
            mproof = validated_meas_by_op.get(op_id)
            if mproof is None:
                _add_finding(
                    findings, 'provenance_review', 'confirmed_op_missing_measurement_provenance',
                    f'connected confirmed owner op {op_id} lacks validated pump_measurement_provenance',
                )
            else:
                confirm_evs = [e for e in evs if e['event_type'] == 'confirm']
                if len(confirm_evs) != 1:
                    _add_finding(
                        findings, 'provenance_review', 'confirmed_op_event_count_invalid',
                        f'owner op {op_id}: expected 1 confirm event, found {len(confirm_evs)}',
                    )
                else:
                    ce = confirm_evs[0]
                    cp = _parse_json_obj(ce['payload']) or {}
                    cev = cp.get('evidence') or {}
                    cev_del = _finite_number(cev.get('delivered_ml'))
                    if (ce['event_id'] != 'f04-authenticated-measurement:' + mproof['receipt_id'] or
                            cev.get('measurement_receipt_id') != mproof['receipt_id'] or
                            cev.get('measurement_content_sha256') != mproof['content_sha256'] or
                            cev_del is None or
                            Fraction(cev_del) != Fraction(float(mproof['delivered_ml'])) or
                            Fraction(float(op_row['delivered_ml'])) != Fraction(float(mproof['delivered_ml']))):
                        _add_finding(
                            findings, 'provenance_review', 'confirmed_op_measurement_mismatch',
                            f'owner op {op_id}: confirm event disagrees with validated measurement provenance',
                        )
        if op_row['status'] in PUMP_NON_TERMINAL_STATES:
            _add_unresolved(
                unresolved, 'owner_operation', 'active_non_terminal_operation',
                f'owner op {op_id} ({op_row["resource_key"]}) is in non-terminal state {op_row["status"]!r}',
            )

    return {
        'verified': not any(f['boundary'] == 'provenance_review' for f in findings),
        'domain_coverage': domain_coverage,
        'f04_recovery_index': index_status,
        'f03_authorities_reviewed': len(all_auth_rows),
        'commands_reviewed': verified_commands,
        'inbox_receipts_reviewed': len(inbox_rows),
        'owner_operations_reviewed': len(owner_ops),
        'stop_authorizations_reviewed': len(stop_auths_by_id),
        'validated_stop_receipt_proofs': sorted(validated_stop_proofs),
        'validated_measurement_proofs': sorted(validated_meas_by_op),
        'unresolved_possible_publications': unresolved_publications,
    }


# --------------------------------------------------------------------------- #
# Boundary 3 review: Exact owner accounting review (reusing PumpSimulation)
# --------------------------------------------------------------------------- #

def _deterministic_review_as_of(f03: sqlite3.Connection, owner: sqlite3.Connection) -> str:
    """Compute a deterministic UTC instant from durable stores (never live wall-clock)."""
    candidates: list[str] = []
    hw = f03.execute(
        "SELECT trusted_high_water_utc FROM f03_ledger_meta WHERE component='f03_command_ledger'"
    ).fetchone()
    if hw and hw[0]:
        candidates.append(hw[0])
    for sql, conn in (
        ('SELECT MAX(created_at_utc) FROM f03_command_ledger', f03),
        ('SELECT MAX(received_at_utc) FROM f03_operation_inbox', f03),
        ('SELECT MAX(updated_at) FROM pump_simulation_operations', owner),
        ('SELECT MAX(timestamp_utc) FROM pump_simulation_events', owner),
        ('SELECT MAX(opened_at) FROM pump_simulation_cycles', owner),
    ):
        r = conn.execute(sql).fetchone()
        if r and r[0]:
            candidates.append(r[0])
    if not candidates:
        return '1970-01-01T00:00:00Z'
    parsed = [_pump_parse_time(c, 'durable_timestamp') for c in candidates]
    return _pump_utc_iso(max(parsed))


def _review_exact_accounting(
    exclusion: RecoveryExclusion,
    bound_adapters: list[dict],
    findings: list[dict],
    unresolved: list[dict],
) -> dict:
    """Complete exact Fraction accounting review reusing read-only PumpSimulation methods."""
    owner = exclusion.owner
    as_of_iso = _deterministic_review_as_of(exclusion.f03, owner)
    as_of_dt = _pump_parse_time(as_of_iso, 'review_as_of')
    sim = PumpSimulation(None)

    prev_factory = owner.row_factory
    owner.row_factory = sqlite3.Row
    resources_report: dict[str, dict] = {}
    try:
        tz_by_rkey = {ad['resource_key']: ad['timezone'] for ad in bound_adapters}
        rkeys = sorted(
            set(tz_by_rkey) |
            {r[0] for r in owner.execute(
                'SELECT DISTINCT resource_key FROM pump_simulation_operations '
                'UNION SELECT DISTINCT resource_key FROM pump_simulation_cycles '
                'UNION SELECT DISTINCT resource_key FROM pump_simulation_policies'
            ).fetchall()}
        )

        for rkey in rkeys:
            tz_name = tz_by_rkey.get(rkey)
            if tz_name is None:
                _add_finding(
                    findings, 'exact_accounting_review', 'unbound_accounting_resource',
                    f'resource {rkey!r} lacks attested timezone binding for accounting review',
                )
                continue
            tz = _tz_obj(tz_name)
            try:
                policy, policy_source = resolve_effective_policy(owner, rkey)
            except Exception as exc:
                _add_finding(
                    findings, 'exact_accounting_review', 'invalid_resource_policy',
                    f'resource {rkey!r}: policy validation failed: {exc}',
                )
                continue

            rows_raw = owner.execute(
                'SELECT * FROM pump_simulation_operations WHERE resource_key=? '
                'ORDER BY created_at, operation_id',
                (rkey,),
            ).fetchall()
            cycles_raw = owner.execute(
                'SELECT * FROM pump_simulation_cycles WHERE resource_key=? '
                'ORDER BY cycle_number',
                (rkey,),
            ).fetchall()

            if (rows_raw or cycles_raw) and policy_source != 'persisted':
                _add_finding(
                    findings, 'exact_accounting_review', 'missing_persisted_policy',
                    f'resource {rkey!r}: operations/cycles exist without persisted policy',
                )

            # Reuse ACTUAL PumpSimulation read-only accounting methods on held query_only connection!
            try:
                usage = sim._usage_today_and_lifetime(
                    owner, rkey, as_of_dt, tz, exact_authorization=True
                )
                carried_uncertain = sim._carried_unresolved_uncertainty(owner, rkey)
            except Exception as exc:
                _add_finding(
                    findings, 'exact_accounting_review', 'pump_simulation_usage_error',
                    f'resource {rkey!r}: PumpSimulation._usage_today_and_lifetime failed: {exc}',
                )
                continue

            today_key = usage['today']
            events_by_op = sim._events_by_op(owner, [r['operation_id'] for r in rows_raw]) if rows_raw else {}
            confirm_payloads: dict[str, list[dict]] = {}
            for cev_row in owner.execute(
                "SELECT operation_id, outcome, payload FROM pump_simulation_events "
                "WHERE resource_key=? AND event_type='confirm' ORDER BY timestamp_utc ASC, rowid ASC",
                (rkey,),
            ).fetchall():
                confirm_payloads.setdefault(cev_row['operation_id'], []).append(
                    {'outcome': cev_row['outcome'], 'payload': _parse_json_obj(cev_row['payload']) or {}}
                )
            cycles_by_num = {int(c['cycle_number']): dict(c) for c in cycles_raw}
            active_cycles = [c for c in cycles_by_num.values() if c['status'] == 'active']
            if len(active_cycles) > 1:
                _add_finding(
                    findings, 'exact_accounting_review', 'multiple_active_cycles',
                    f'resource {rkey!r} has {len(active_cycles)} active cycles',
                )

            max_daily = Fraction(float(policy['max_daily_ml']))
            tol_pct = Fraction(float(policy['tolerance_pct']))
            policy_max_run_s = Fraction(float(policy['max_run_s']))

            day_totals: dict[str, dict[str, Fraction]] = {}
            cycle_totals: dict[int, dict[str, Fraction]] = {}
            life_reserved = Fraction(0)
            life_delivered = Fraction(0)
            life_uncertain = Fraction(0)
            active_ops: list[str] = []

            for raw_row in rows_raw:
                op_id = raw_row['operation_id']
                rec = _parse_json_obj(raw_row['payload'])
                if rec is None:
                    _add_finding(findings, 'exact_accounting_review', 'malformed_operation_payload',
                                 f'op {op_id}: payload invalid')
                    continue
                status = rec.get('status')
                if status in PUMP_NON_TERMINAL_STATES:
                    active_ops.append(op_id)

                try:
                    sim._validate_cycle_identity(rec, raw_row['cycle_number'])
                    cnum = rec['cycle_number']
                    sim._verify_persisted_authorization(rec)
                    auth_runtime_s = sim._authorized_runtime_from_snapshot(rec)
                except Exception as exc:
                    _add_finding(
                        findings, 'exact_accounting_review', 'invalid_operation_authority_or_cycle',
                        f'op {op_id}: {exc}',
                    )
                    continue

                if Fraction(auth_runtime_s) > policy_max_run_s:
                    _add_finding(
                        findings, 'exact_accounting_review', 'authorized_runtime_exceeds_policy',
                        f'op {op_id}: authorized_runtime_s={auth_runtime_s} > max_run_s={policy["max_run_s"]}',
                    )
                if cnum not in cycles_by_num:
                    _add_finding(
                        findings, 'exact_accounting_review', 'operation_references_missing_cycle',
                        f'op {op_id}: references nonexistent cycle_number={cnum}',
                    )

                snap = (rec.get('authorization') or {}).get('decision_snapshot') or {}
                auth_dose_f = _finite_number(snap.get('authorized_dose_ml'))
                if auth_dose_f is None or auth_dose_f <= 0:
                    _add_finding(
                        findings, 'exact_accounting_review', 'invalid_authorized_dose',
                        f'op {op_id}: missing/non-positive decision_snapshot.authorized_dose_ml',
                    )
                    continue
                if status in PUMP_NON_TERMINAL_STATES:
                    try:
                        sim._authorized_dose_from_snapshot(rec)
                    except Exception as exc:
                        _add_finding(
                            findings, 'exact_accounting_review', 'reservation_authorization_mismatch',
                            f'op {op_id}: {exc}',
                        )

                res_f = _finite_number(rec.get('reservation_ml'))
                del_f = _finite_number(rec.get('delivered_ml'))
                unc_f = _finite_number(rec.get('uncertain_ml'))
                if (res_f is None or del_f is None or unc_f is None or
                        res_f < 0 or del_f < 0 or unc_f < 0):
                    _add_finding(
                        findings, 'exact_accounting_review', 'invalid_accounting_buckets',
                        f'op {op_id}: negative/non-finite accounting bucket',
                    )
                    continue
                res_q, del_q, unc_q = Fraction(res_f), Fraction(del_f), Fraction(unc_f)
                if status in PUMP_NON_TERMINAL_STATES:
                    if res_q <= 0 or del_q != 0 or unc_q != 0:
                        _add_finding(
                            findings, 'exact_accounting_review', 'non_terminal_bucket_violation',
                            f'op {op_id} ({status}): expected reservation>0, delivered=0, uncertain=0',
                        )
                elif status == 'confirmed':
                    if res_q != 0 or del_q <= 0 or unc_q != 0:
                        _add_finding(
                            findings, 'exact_accounting_review', 'confirmed_bucket_violation',
                            f'op {op_id}: confirmed op expected reservation=0, delivered>0, uncertain=0',
                        )
                    auth_dose_q = Fraction(auth_dose_f)
                    tol_low = auth_dose_q * (Fraction(100) - tol_pct) / Fraction(100)
                    tol_high = auth_dose_q * (Fraction(100) + tol_pct) / Fraction(100)
                    if del_q > auth_dose_q or del_q < tol_low or del_q > tol_high:
                        _add_finding(
                            findings, 'exact_accounting_review', 'confirmed_delivery_out_of_bounds',
                            f'op {op_id}: delivered={del_q} violates authorized={auth_dose_q} / tolerance={tol_pct}%',
                        )
                elif status in ('failed', 'cancelled'):
                    if res_q != 0 or del_q != 0:
                        _add_finding(
                            findings, 'exact_accounting_review', 'terminal_failure_bucket_violation',
                            f'op {op_id} ({status}): expected reservation=0, delivered=0',
                        )
                    evs_for_op = events_by_op.get(op_id, [])
                    ever_started = any(e.get('event_type') == 'start' for e in evs_for_op)
                    if status == 'failed' and ever_started and unc_q <= 0:
                        _add_finding(
                            findings, 'exact_accounting_review', 'failed_running_lost_uncertainty',
                            f'op {op_id}: failed after start without preserving uncertain_ml > 0',
                        )
                    if status == 'cancelled' and unc_q != 0:
                        _add_finding(
                            findings, 'exact_accounting_review', 'cancelled_has_uncertain_ml',
                            f'op {op_id}: cancelled op must have uncertain_ml == 0',
                        )
                else:
                    _add_finding(
                        findings, 'exact_accounting_review', 'unknown_operation_status',
                        f'op {op_id}: unknown status {status!r}',
                    )
                    continue

                # Reuse ACTUAL PumpSimulation._selected_accounting_value and _op_day_evidence!
                try:
                    selected = sim._selected_accounting_value(rec)
                    confirmed_day, failed_day = sim._op_day_evidence(rec, events_by_op.get(op_id, []), tz)
                    created_day = sim._local_day(_pump_parse_time(rec['created_at'], 'created_at'), tz)
                except Exception as exc:
                    _add_finding(
                        findings, 'exact_accounting_review', 'day_attribution_error',
                        f'op {op_id}: {exc}',
                    )
                    continue

                sel_q = Fraction(float(selected))
                expected_sel = (
                    res_q if status in PUMP_NON_TERMINAL_STATES else
                    del_q if status == 'confirmed' else unc_q
                )
                if sel_q != expected_sel:
                    _add_finding(
                        findings, 'exact_accounting_review', 'selected_value_mismatch',
                        f'op {op_id}: _selected_accounting_value={sel_q} != expected {expected_sel}',
                    )

                if status == 'confirmed':
                    cevs = [e for e in confirm_payloads.get(op_id, [])
                            if (e.get('outcome') or '').strip().lower() == 'confirmed']
                    if len(cevs) != 1 or confirmed_day is None:
                        _add_finding(
                            findings, 'exact_accounting_review', 'confirmed_missing_confirm_event',
                            f'op {op_id}: confirmed op lacks unique confirmed confirm event',
                        )
                    else:
                        cev = (cevs[0].get('payload') or {}).get('evidence') or {}
                        cev_del = _finite_number(cev.get('delivered_ml'))
                        cev_dur = _finite_number(cev.get('execution_duration_s'))
                        if cev_del is None or Fraction(cev_del) != del_q:
                            _add_finding(
                                findings, 'exact_accounting_review', 'confirm_event_delivered_mismatch',
                                f'op {op_id}: confirm event delivered_ml={cev_del} != record {del_f}',
                            )
                        if cev_dur is not None and Fraction(cev_dur) > Fraction(auth_runtime_s):
                            _add_finding(
                                findings, 'exact_accounting_review', 'confirm_duration_exceeds_authorized',
                                f'op {op_id}: execution_duration_s={cev_dur} > authorized_runtime_s={auth_runtime_s}',
                            )

                life_reserved += res_q
                life_delivered += del_q
                life_uncertain += unc_q
                if status in PUMP_NON_TERMINAL_STATES:
                    d_key = today_key
                elif status == 'confirmed':
                    d_key = confirmed_day
                else:
                    d_key = failed_day or created_day
                if d_key is not None:
                    db = day_totals.setdefault(
                        d_key, {'reserved': Fraction(0), 'delivered': Fraction(0), 'uncertain': Fraction(0)}
                    )
                    db['reserved'] += res_q
                    db['delivered'] += del_q
                    db['uncertain'] += unc_q
                cb = cycle_totals.setdefault(
                    cnum, {'reserved': Fraction(0), 'delivered': Fraction(0), 'uncertain': Fraction(0)}
                )
                cb['reserved'] += res_q
                cb['delivered'] += del_q
                cb['uncertain'] += unc_q

            if len(active_ops) > 1:
                _add_finding(
                    findings, 'exact_accounting_review', 'multiple_active_operations',
                    f'resource {rkey!r} has {len(active_ops)} concurrent non-terminal ops: {active_ops}',
                )

            today_buckets = day_totals.get(
                today_key, {'reserved': Fraction(0), 'delivered': Fraction(0), 'uncertain': Fraction(0)}
            )
            exact_today_sum = (
                today_buckets['reserved'] + today_buckets['delivered'] + today_buckets['uncertain']
            )
            if exact_today_sum != usage['_exact_daily_used']:
                _add_finding(
                    findings, 'exact_accounting_review', 'daily_exact_sum_mismatch',
                    f'resource {rkey!r} day {today_key}: recomputed {exact_today_sum} != PumpSimulation {usage["_exact_daily_used"]}',
                )
            for d_key, db in sorted(day_totals.items()):
                if db['delivered'] + db['reserved'] > max_daily:
                    _add_finding(
                        findings, 'exact_accounting_review', 'daily_limit_exceeded',
                        f'resource {rkey!r} day {d_key}: delivered+reserved={db["delivered"] + db["reserved"]} > max_daily_ml={max_daily}',
                    )

            for cnum, cyc in sorted(cycles_by_num.items()):
                budget_f = _finite_number(cyc.get('budget_ml'))
                if budget_f is None or budget_f <= 0:
                    _add_finding(
                        findings, 'exact_accounting_review', 'invalid_cycle_budget',
                        f'resource {rkey!r} cycle {cnum}: invalid budget_ml={cyc.get("budget_ml")!r}',
                    )
                    continue
                budget_q = Fraction(budget_f)
                cb = cycle_totals.get(
                    cnum, {'reserved': Fraction(0), 'delivered': Fraction(0), 'uncertain': Fraction(0)}
                )
                if cb['delivered'] + cb['reserved'] > budget_q:
                    _add_finding(
                        findings, 'exact_accounting_review', 'cycle_budget_exceeded',
                        f'resource {rkey!r} cycle {cnum}: delivered+reserved={cb["delivered"] + cb["reserved"]} > budget={budget_q}',
                    )
                if cyc['status'] == 'active':
                    c_sum = cb['reserved'] + cb['delivered'] + cb['uncertain']
                    if c_sum != usage['_exact_cycle_used']:
                        _add_finding(
                            findings, 'exact_accounting_review', 'active_cycle_exact_sum_mismatch',
                            f'resource {rkey!r} active cycle {cnum}: recomputed {c_sum} != PumpSimulation {usage["_exact_cycle_used"]}',
                        )
                elif cyc['status'] == 'closed':
                    if cb['reserved'] != 0:
                        _add_finding(
                            findings, 'exact_accounting_review', 'closed_cycle_has_active_reservation',
                            f'resource {rkey!r} closed cycle {cnum} still has reserved_ml={cb["reserved"]}',
                        )
                    stored_u = _finite_number(cyc.get('unresolved_uncertainty_ml'))
                    if stored_u is None or stored_u != float(cb['uncertain']):
                        _add_finding(
                            findings, 'exact_accounting_review', 'closed_cycle_uncertainty_mismatch',
                            f'resource {rkey!r} closed cycle {cnum}: stored unresolved_uncertainty_ml={stored_u} != {float(cb["uncertain"])}',
                        )
                else:
                    _add_finding(
                        findings, 'exact_accounting_review', 'unknown_cycle_status',
                        f'resource {rkey!r} cycle {cnum}: unknown status {cyc["status"]!r}',
                    )

            if life_uncertain > 0 or carried_uncertain > 0:
                _add_unresolved(
                    unresolved, 'owner_accounting', 'unresolved_water_uncertainty',
                    f'resource {rkey!r}: lifetime_uncertain={_frac_str(life_uncertain)}, '
                    f'carried_unresolved_uncertainty={carried_uncertain}',
                )

            resources_report[rkey] = {
                'timezone': tz_name,
                'policy_source': policy_source,
                'max_daily_ml': _frac_str(max_daily),
                'max_cycle_ml': _frac_str(Fraction(float(policy['max_cycle_ml']))),
                'tolerance_pct': _frac_str(tol_pct),
                'today_date': today_key,
                'today_exact': {
                    'reserved_ml': _frac_str(today_buckets['reserved']),
                    'delivered_ml': _frac_str(today_buckets['delivered']),
                    'uncertain_ml': _frac_str(today_buckets['uncertain']),
                    'total_used_ml': _frac_str(exact_today_sum),
                },
                'lifetime_exact': {
                    'reserved_ml': _frac_str(life_reserved),
                    'delivered_ml': _frac_str(life_delivered),
                    'uncertain_ml': _frac_str(life_uncertain),
                },
                'carried_unresolved_uncertainty_ml': _frac_str(Fraction(float(carried_uncertain))),
                'days_exact': {
                    dk: {k: _frac_str(v) for k, v in db.items()}
                    for dk, db in sorted(day_totals.items())
                },
                'cycles_exact': {
                    str(cn): {
                        'status': cycles_by_num[cn]['status'],
                        'budget_ml': _frac_str(Fraction(float(cycles_by_num[cn]['budget_ml']))),
                        'reserved_ml': _frac_str(cycle_totals.get(cn, {}).get('reserved', Fraction(0))),
                        'delivered_ml': _frac_str(cycle_totals.get(cn, {}).get('delivered', Fraction(0))),
                        'uncertain_ml': _frac_str(cycle_totals.get(cn, {}).get('uncertain', Fraction(0))),
                    }
                    for cn in sorted(cycles_by_num)
                },
                'active_operations': active_ops,
            }
    finally:
        owner.row_factory = prev_factory

    return {
        'verified': not any(f['boundary'] == 'exact_accounting_review' for f in findings),
        'as_of_utc': as_of_iso,
        'resources': resources_report,
    }


# --------------------------------------------------------------------------- #
# Boundary 4 review: External durable F04 artifacts, TLS & device stores
# --------------------------------------------------------------------------- #

def _validate_device_store_schema(conn: sqlite3.Connection) -> tuple[bool, list[str]]:
    base_ddl, flow_ddl = _expected_device_ddls()
    actual = {
        (r[0], r[1]): r[2]
        for r in conn.execute(
            "SELECT type, name, sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'"
        ).fetchall()
    }
    errors: list[str] = []
    for key, exp_sql in base_ddl.items():
        if actual.get(key) != exp_sql:
            errors.append(f'device base schema object {key} missing or modified')
    extra_keys = set(actual) - set(base_ddl)
    if extra_keys:
        if extra_keys != set(flow_ddl):
            errors.append(f'unexpected device schema objects: {sorted(extra_keys - set(flow_ddl))}')
        else:
            for key, exp_sql in flow_ddl.items():
                if actual.get(key) != exp_sql:
                    errors.append(f'device synthetic_flow schema object {key} modified')
    return (not errors), errors


def _open_device_exclusive(path: Path, stack: ExitStack, *, timeout_s: float) -> tuple[sqlite3.Connection, str]:
    before = _identity(path)
    conn = sqlite3.connect(
        path.as_uri() + '?mode=rw', uri=True, timeout=timeout_s, isolation_level=None
    )
    stack.callback(conn.close)
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA busy_timeout=' + str(int(timeout_s * 1000)))
    try:
        conn.execute('BEGIN IMMEDIATE')
    except sqlite3.OperationalError as exc:
        raise RecoveryRefused(f'device store write lock busy: {path}: {exc}') from exc

    def _rollback():
        if conn.in_transaction:
            try:
                conn.execute('ROLLBACK')
            except sqlite3.Error:
                pass

    stack.callback(_rollback)
    conn.execute('PRAGMA query_only=ON')
    after = _identity(path)
    if after != before:
        raise RecoveryRefused(f'device store replaced during lock acquisition: {path}')
    return conn, after


def _review_external_artifacts(
    exclusion: RecoveryExclusion,
    binding: SupervisedRecoveryBinding,
    provenance_summary: dict,
    findings: list[dict],
    unresolved: list[dict],
) -> dict:
    """Bind & verify durable external F04 artifacts under writer exclusion."""
    f03, f02, owner = exclusion.f03, exclusion.f02, exclusion.owner
    s = exclusion.stores
    env = s.assignment.environment
    cfg = json.loads(binding._config_bytes)

    # 1. Core store durable files & SQLite sidecars (never checkpointed or deleted!)
    from iot.f02_database import RECORD as F02_RECORD
    f03_root = s.assignment.root
    f02_root = s.f02_root
    f03_db = f03_root / f03_schema.LEDGER_FILENAME
    f02_db = f02_root / DB_NAME
    def _db_identity_meta(p: Path) -> dict:
        meta = _file_metadata(p, include_sha256=False)
        # Logical DB bytes are hashed canonically in databases.{f02,f03,owner};
        # drop physical size so post-crash SQLite WAL auto-checkpointing on
        # read-only open/close does not falsely perturb byte-identical logical state.
        meta.pop('size', None)
        return meta

    def _sidecar_meta(p: Path) -> dict:
        meta = _file_metadata(p, include_sha256=False)
        return {'path': meta['path'], 'is_symlink': bool(meta.get('is_symlink', False))}

    store_files = {
        'f03_ownership_record': _file_metadata(f03_root / f03_schema.OWNERSHIP_RECORD),
        'f03_recovery_journal': _file_metadata(f03_root / f03_schema.RECOVERY_JOURNAL),
        'f03_db': _db_identity_meta(f03_db),
        'f03_wal': _sidecar_meta(Path(str(f03_db) + '-wal')),
        'f03_shm': _sidecar_meta(Path(str(f03_db) + '-shm')),
        'f02_runtime_record': _file_metadata(f02_root / F02_RECORD),
        'f02_db': _db_identity_meta(f02_db),
        'f02_wal': _sidecar_meta(Path(str(f02_db) + '-wal')),
        'f02_shm': _sidecar_meta(Path(str(f02_db) + '-shm')),
        'owner_db': _db_identity_meta(s.owner_path),
        'owner_wal': _sidecar_meta(Path(str(s.owner_path) + '-wal')),
        'owner_shm': _sidecar_meta(Path(str(s.owner_path) + '-shm')),
    }
    for sc_name in ('f03_wal', 'f03_shm', 'f02_wal', 'f02_shm', 'owner_wal', 'owner_shm'):
        if store_files[sc_name]['is_symlink']:
            _add_finding(findings, 'external_artifacts_review', 'symlinked_sqlite_sidecar',
                         f'SQLite sidecar {sc_name} is a symlink')

    # 2. Broker TLS materials & broker QoS1 uncertainty (NEVER read/leak private key bytes!)
    broker_cfg = cfg.get('broker')
    broker_report: dict = {
        'temporary_broker_logs_authoritative': False,
        'unresolved_publications_count': len(provenance_summary['unresolved_possible_publications']),
        'broker_delivery_uncertainty': [
            {
                'command_id': u['command_id'],
                'attempt_no': u['attempt_no'],
                'wire_sha256': u['wire_sha256'],
                'broker_state': 'unresolved_possible_publication_no_manufactured_ack',
            }
            for u in provenance_summary['unresolved_possible_publications']
        ],
    }
    if type(broker_cfg) is not dict:
        _add_finding(
            findings, 'external_artifacts_review', 'missing_broker_config',
            'trusted gateway configuration lacks broker identity and TLS bindings',
        )
    else:
        broker_report.update({
            'host': broker_cfg.get('host'),
            'port': broker_cfg.get('port'),
            'client_id': broker_cfg.get('client_id'),
            'trusted_prefix': broker_cfg.get('trusted_prefix'),
            'require_trusted_forwarding': broker_cfg.get('require_trusted_forwarding'),
        })
        if broker_cfg.get('require_trusted_forwarding') is not True:
            _add_finding(
                findings, 'external_artifacts_review', 'broker_trusted_forwarding_disabled',
                'gateway broker config must enforce require_trusted_forwarding=True',
            )
        tls_meta: dict[str, dict] = {}
        for field in ('ca_cert', 'certfile'):
            raw_p = broker_cfg.get(field)
            if not isinstance(raw_p, str) or not raw_p:
                _add_finding(findings, 'external_artifacts_review', f'missing_tls_{field}',
                             f'broker.{field} not configured')
                continue
            p = Path(raw_p)
            try:
                info = _file_metadata(p, include_sha256=True)
                if not info['present']:
                    raise RecoveryRefused(f'missing {field}: {p}')
                pem = p.read_text('ascii', errors='strict')
                if not _PEM_CERT_RE.search(pem):
                    _add_finding(findings, 'external_artifacts_review', f'invalid_tls_{field}',
                                 f'broker.{field} is not a valid PEM certificate')
                tls_meta[field] = info
            except Exception as exc:
                _add_finding(findings, 'external_artifacts_review', f'missing_or_invalid_tls_{field}',
                             f'broker.{field} verification failed: {exc}')
        raw_k = broker_cfg.get('keyfile')
        if not isinstance(raw_k, str) or not raw_k:
            _add_finding(findings, 'external_artifacts_review', 'missing_tls_keyfile',
                         'broker.keyfile not configured')
        else:
            kp = Path(raw_k)
            try:
                kinfo = _file_metadata(kp, include_sha256=False, redact_content=True)
                if not kinfo['present'] or kinfo.get('size', 0) <= 0:
                    _add_finding(findings, 'external_artifacts_review', 'missing_or_empty_tls_keyfile',
                                 'broker.keyfile missing or empty')
                tls_meta['keyfile'] = kinfo
            except Exception as exc:
                _add_finding(findings, 'external_artifacts_review', 'missing_or_invalid_tls_keyfile',
                             f'broker.keyfile verification failed: {exc}')
        broker_report['tls'] = tls_meta

    # 3. External device-side simulation store artifacts (DurablePumpReceiver SQLite)
    ext_cfg = binding._external_artifacts
    cmd_nodes = {
        r[0] for r in f03.execute('SELECT DISTINCT node_id FROM f03_command_ledger').fetchall()
    }
    enr_nodes = {
        e['node_id'] for e in (cfg.get('enrollments') or [])
        if type(e) is dict and isinstance(e.get('node_id'), str)
    }
    required_nodes = sorted(cmd_nodes | enr_nodes)
    device_reports: list[dict] = []

    if ext_cfg is None:
        _add_finding(
            findings, 'external_artifacts_review', 'unconfigured_external_artifacts',
            'SupervisedRecoveryBinding lacks trusted external_artifacts declaration for authoritative F04 artifact review',
        )
    else:
        broker_report['broker_persistence'] = ext_cfg['broker_persistence']
        bound_by_node = {d['node_id']: d for d in ext_cfg['device_stores']}
        missing_nodes = [n for n in required_nodes if n not in bound_by_node]
        if missing_nodes:
            _add_finding(
                findings, 'external_artifacts_review', 'missing_required_device_artifact_binding',
                f'node(s) lack bound authoritative device_store artifact: {missing_nodes}',
            )

        cmd_rows_by_id = {
            r['command_id']: r for r in _dict_rows(f03, 'SELECT * FROM f03_command_ledger')
        }
        outbox_by_cmd: dict[str, list[dict]] = {}
        for ob in _dict_rows(f03, 'SELECT * FROM f03_command_outbox'):
            outbox_by_cmd.setdefault(ob['command_id'], []).append(ob)
        inbox_cmds = {
            r[0] for r in f03.execute('SELECT DISTINCT command_id FROM f03_operation_inbox').fetchall()
        }
        owner_ops_by_dev_op = {}
        for p in _dict_rows(f03, 'SELECT command_id, domain_operation_id FROM f03_preparation_intent'):
            c = cmd_rows_by_id.get(p['command_id'])
            if c is not None and p['domain_operation_id'] is not None:
                op = owner.execute(
                    'SELECT status FROM pump_simulation_operations WHERE operation_id=?',
                    (p['domain_operation_id'],),
                ).fetchone()
                if op is not None:
                    owner_ops_by_dev_op[c['operation_id']] = {
                        'domain_operation_id': p['domain_operation_id'],
                        'status': op[0],
                    }

        with ExitStack() as dev_stack:
            for d_entry in ext_cfg['device_stores']:
                nid = d_entry['node_id']
                dpath = Path(d_entry['path'])
                if not dpath.exists() and not dpath.is_symlink():
                    _add_finding(
                        findings, 'external_artifacts_review', 'missing_required_device_artifact',
                        f'bound device store for node {nid!r} is missing: {dpath}',
                    )
                    continue
                try:
                    actual_ident = _identity(dpath)
                except RecoveryRefused as exc:
                    _add_finding(
                        findings, 'external_artifacts_review', 'invalid_device_artifact_file',
                        f'node {nid!r} device store file invalid: {exc}',
                    )
                    continue
                if actual_ident != d_entry['expected_identity']:
                    _add_finding(
                        findings, 'external_artifacts_review', 'device_artifact_replaced',
                        f'node {nid!r} device store identity changed from {d_entry["expected_identity"]} to {actual_ident}',
                    )
                    continue
                # Reuse already-held device writer exclusion when RecoveryExclusion
                # was entered with hold_external=True; otherwise acquire locally.
                held_key = (nid, str(dpath))
                if held_key in exclusion._device_conns:
                    dconn, locked_ident = exclusion._device_conns[held_key]
                else:
                    try:
                        dconn, locked_ident = _open_device_exclusive(
                            dpath, dev_stack, timeout_s=exclusion.timeout_s
                        )
                    except RecoveryRefused as exc:
                        _add_finding(
                            findings, 'external_artifacts_review', 'device_artifact_writer_active',
                            f'node {nid!r} device store writer exclusion failed: {exc}',
                        )
                        continue
                if locked_ident != d_entry['expected_identity']:
                    _add_finding(
                        findings, 'external_artifacts_review', 'device_artifact_replaced_on_lock',
                        f'node {nid!r} device store replaced during lock acquisition',
                    )
                    continue
                if dconn.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                    _add_finding(
                        findings, 'external_artifacts_review', 'device_artifact_integrity_failed',
                        f'node {nid!r} device store PRAGMA integrity_check failed',
                    )
                    continue
                if dconn.execute('PRAGMA foreign_key_check').fetchone() is not None:
                    _add_finding(
                        findings, 'external_artifacts_review', 'device_artifact_fk_failed',
                        f'node {nid!r} device store PRAGMA foreign_key_check failed',
                    )
                    continue
                schema_ok, schema_errs = _validate_device_store_schema(dconn)
                if not schema_ok:
                    _add_finding(
                        findings, 'external_artifacts_review', 'device_artifact_schema_invalid',
                        f'node {nid!r}: {"; ".join(schema_errs)}',
                    )
                    continue

                meta_rows = _dict_rows(dconn, 'SELECT * FROM device_meta')
                pump_rows = _dict_rows(dconn, 'SELECT * FROM device_pump')
                if len(meta_rows) != 1 or len(pump_rows) != 1:
                    _add_finding(
                        findings, 'external_artifacts_review', 'device_artifact_uninitialized',
                        f'node {nid!r}: device_meta/device_pump singleton rows missing',
                    )
                    continue
                dmeta = meta_rows[0]
                dpump = pump_rows[0]

                if (dmeta['node'] != nid or dmeta['environment'] != env or
                        dmeta['resource'] != d_entry['resource_key']):
                    _add_finding(
                        findings, 'external_artifacts_review', 'device_artifact_identity_mismatch',
                        f'node {nid!r}: device_meta ({dmeta["node"]}, {dmeta["environment"]}, {dmeta["resource"]}) '
                        f'disagrees with binding ({nid}, {env}, {d_entry["resource_key"]})',
                    )
                f02_ds = f02.execute(
                    "SELECT boot_id, binding_revision FROM iot_session "
                    "WHERE mode='simulation' AND environment=? AND node_id=? AND session_id=?",
                    (env, nid, dmeta['session']),
                ).fetchone()
                if (f02_ds is None or f02_ds[0] != dmeta['boot'] or
                        f02_ds[1] != dmeta['binding']):
                    _add_finding(
                        findings, 'external_artifacts_review', 'device_artifact_f02_session_mismatch',
                        f'node {nid!r}: device_meta boot/session/binding absent or mismatched in F02',
                    )

                dev_cmds = _dict_rows(dconn, 'SELECT * FROM device_commands ORDER BY command_id')
                dev_cmd_ids: set[str] = set()
                observed_unresolved_execs: list[dict] = []
                for dc_row in dev_cmds:
                    cid = dc_row['command_id']
                    dev_cmd_ids.add(cid)
                    f03_cmd = cmd_rows_by_id.get(cid)
                    if f03_cmd is None:
                        _add_finding(
                            findings, 'external_artifacts_review', 'device_executed_unknown_command',
                            f'node {nid!r}: device_commands has command {cid!r} absent from F03 ledger',
                        )
                        continue
                    exp_intent = f03_wire.INTENT_TO_WIRE.get(f03_cmd['intent'], (None, None))[1]
                    if (f03_cmd['node_id'] != nid or
                            dc_row['digest'] != f03_cmd['wire_sha256'] or
                            dc_row['operation_id'] != f03_cmd['operation_id'] or
                            dc_row['intent'] != exp_intent):
                        _add_finding(
                            findings, 'external_artifacts_review', 'device_command_digest_or_identity_mismatch',
                            f'node {nid!r}: device_commands row for {cid!r} disagrees with F03 issued wire/identity',
                        )
                        continue
                    obs = outbox_by_cmd.get(cid, [])
                    if not any(o['reserved_at_utc'] is not None for o in obs):
                        _add_finding(
                            findings, 'external_artifacts_review', 'device_executed_unreserved_command',
                            f'node {nid!r}: device executed command {cid!r} that F03 never reserved for dispatch',
                        )
                    try:
                        cmd_frame = f03_connected._revalidated_command(f03, {
                            'command_id': cid, 'node_id': nid,
                            'wire_payload': bytes(f03_cmd['wire_payload']),
                            'wire_sha256': f03_cmd['wire_sha256'],
                        })
                        for blob_col in ('ack', 'result'):
                            if dc_row[blob_col] is not None:
                                rframe = F01.validate_message(
                                    bytes(dc_row[blob_col]),
                                    expected_deployment=F01.Deployment('simulation', env),
                                    expected_protocol_version=F01.PROTOCOL_VERSION_V3,
                                )
                                F01.correlate_command_claims(cmd_frame, rframe)
                    except Exception as exc:
                        _add_finding(
                            findings, 'external_artifacts_review', 'device_stored_receipt_invalid',
                            f'node {nid!r} command {cid!r}: stored ack/result failed F01 correlation: {exc}',
                        )
                    if any(o['reserved_at_utc'] is not None and o['sent_at_utc'] is None for o in obs):
                        observed_unresolved_execs.append({
                            'command_id': cid,
                            'operation_id': dc_row['operation_id'],
                            'intent': dc_row['intent'],
                            'executed_at': dc_row['executed_at'],
                            'wire_sha256': dc_row['digest'],
                            'note': 'device_executed_while_f03_publication_unresolved_no_manufactured_server_confirmation',
                        })
                        _add_unresolved(
                            unresolved, 'external_device_artifact', 'device_observed_unresolved_execution',
                            f'node {nid!r}: device_commands observed execution of unresolved F03 command {cid}',
                        )

                for cid in sorted(inbox_cmds):
                    f03_cmd = cmd_rows_by_id.get(cid)
                    if f03_cmd is not None and f03_cmd['node_id'] == nid and cid not in dev_cmd_ids:
                        _add_finding(
                            findings, 'external_artifacts_review', 'server_receipt_absent_from_device_artifact',
                            f'node {nid!r}: F03 admitted receipt for command {cid!r} not present in device_commands',
                        )

                dev_ops = {
                    r['operation_id']: r
                    for r in _dict_rows(dconn, 'SELECT * FROM device_operations ORDER BY operation_id')
                }
                for dop_id, dop in sorted(dev_ops.items()):
                    if dop_id not in owner_ops_by_dev_op:
                        _add_finding(
                            findings, 'external_artifacts_review', 'device_operation_unknown_to_server',
                            f'node {nid!r}: device_operations contains unknown operation {dop_id!r}',
                        )
                    elif dop['state'] == 'running' and owner_ops_by_dev_op[dop_id]['status'] == 'confirmed':
                        _add_finding(
                            findings, 'external_artifacts_review', 'owner_confirmed_while_device_running',
                            f'node {nid!r}: device_operations {dop_id!r} still running while owner is confirmed',
                        )
                if dpump['state'] == 'running':
                    if dpump['operation_id'] not in dev_ops or dev_ops[dpump['operation_id']]['state'] != 'running':
                        _add_finding(
                            findings, 'external_artifacts_review', 'device_pump_state_inconsistent',
                            f'node {nid!r}: device_pump running op {dpump["operation_id"]!r} mismatches device_operations',
                        )
                    _add_unresolved(
                        unresolved, 'external_device_artifact', 'device_pump_currently_running',
                        f'node {nid!r}: device_pump state is running for operation {dpump["operation_id"]}',
                    )

                has_sflow = dconn.execute(
                    "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='synthetic_flow_frames'"
                ).fetchone() is not None
                sframes: list[dict] = []
                if has_sflow:
                    sframes = _dict_rows(dconn, 'SELECT * FROM synthetic_flow_frames ORDER BY operation_id')
                    for sf in sframes:
                        rcid = sf['run_command_id']
                        scid = sf['stop_command_id']
                        if rcid not in cmd_rows_by_id or scid not in cmd_rows_by_id:
                            _add_finding(
                                findings, 'external_artifacts_review', 'device_synthetic_frame_unknown_command',
                                f'node {nid!r}: synthetic_flow_frames op {sf["operation_id"]!r} references missing F03 command',
                            )
                            continue
                        try:
                            smsg = F01.validate_message(
                                bytes(sf['frame']),
                                expected_deployment=F01.Deployment('simulation', env),
                                expected_protocol_version=F01.PROTOCOL_VERSION_V3,
                            )
                            if smsg.kind != 'operation_evidence' or smsg.body.operation_id != sf['operation_id']:
                                raise ValueError('unexpected synthetic flow frame kind/operation_id')
                        except Exception as exc:
                            _add_finding(
                                findings, 'external_artifacts_review', 'device_synthetic_frame_invalid',
                                f'node {nid!r}: synthetic_flow_frames op {sf["operation_id"]!r} invalid F01 frame: {exc}',
                            )
                            continue
                        mprov = owner.execute(
                            'SELECT raw_message FROM pump_measurement_provenance WHERE run_command_id=?',
                            (rcid,),
                        ).fetchone()
                        if mprov is not None and bytes(mprov[0]) != bytes(sf['frame']):
                            _add_finding(
                                findings, 'external_artifacts_review', 'device_owner_measurement_frame_mismatch',
                                f'node {nid!r}: synthetic_flow_frames bytes disagree with owner pump_measurement_provenance for {rcid}',
                            )

                d_wal = _sidecar_meta(Path(str(dpath) + '-wal'))
                d_shm = _sidecar_meta(Path(str(dpath) + '-shm'))
                if d_wal['is_symlink'] or d_shm['is_symlink']:
                    _add_finding(
                        findings, 'external_artifacts_review', 'symlinked_device_sqlite_sidecar',
                        f'node {nid!r}: device SQLite sidecar is a symlink',
                    )
                device_reports.append({
                    'node_id': nid,
                    'path': str(dpath),
                    'identity': locked_ident,
                    'resource_key': d_entry['resource_key'],
                    'writer_exclusion': 'sqlite_begin_immediate_query_only',
                    'wal': d_wal,
                    'shm': d_shm,
                    'device_meta': dmeta,
                    'device_pump': dpump,
                    'device_commands_count': len(dev_cmds),
                    'device_operations_count': len(dev_ops),
                    'synthetic_flow_frames_count': len(sframes),
                    'observed_unresolved_executions': observed_unresolved_execs,
                    'snapshot': _review_database(dconn),
                })

    return {
        'verified': not any(f['boundary'] == 'external_artifacts_review' for f in findings),
        'store_files': store_files,
        'broker': broker_report,
        'device_stores': device_reports,
    }


# --------------------------------------------------------------------------- #
# Coupled review assembly & disposition decision
# --------------------------------------------------------------------------- #

def _review_coupled(self: RecoveryExclusion, binding: SupervisedRecoveryBinding) -> bytes:
    """Execute complete authoritative coupled offline review across all four boundaries."""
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
    if _record_read(self.stores.f02_root / RECORD) != f02_record:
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
    journal_tail = f03_schema._assert_completed_recovery_journal(self.stores.assignment.root)
    if f03_record.get('recovery_journal_tail') != journal_tail:
        raise RecoveryRefused('F03 recovery journal binding is missing or changed')

    findings: list[dict] = []
    unresolved: list[dict] = []

    b1 = _review_factory_store_binding(self, binding, sender_pid, findings)
    b2 = _review_provenance(self, binding, findings, unresolved)
    b3 = _review_exact_accounting(self, b1['bound_pump_adapters'], findings, unresolved)
    b4 = _review_external_artifacts(self, binding, b2, findings, unresolved)

    findings.sort(key=_canonical)
    unresolved.sort(key=_canonical)

    # Verify unresolved publication uncertainty conservation before granting eligibility
    if not findings and unresolved:
        if _REVIEW_ACTION not in _CONSERVING_ACTIONS:
            _add_finding(
                findings, 'eligibility_gate', 'non_conserving_action',
                f'action {_REVIEW_ACTION!r} does not conserve unresolved uncertainty',
            )
        else:
            owner_ops = {
                r['operation_id']: r
                for r in _dict_rows(
                    self.owner,
                    'SELECT operation_id, status, reservation_ml, uncertain_ml '
                    'FROM pump_simulation_operations',
                )
            }
            prep_by_cmd = {
                r['command_id']: r['domain_operation_id']
                for r in _dict_rows(
                    self.f03,
                    'SELECT command_id, domain_operation_id FROM f03_preparation_intent '
                    'WHERE command_id IS NOT NULL',
                )
            }
            stop_by_cmd = {
                r['command_id']: r['authorization_id']
                for r in _dict_rows(
                    self.owner,
                    'SELECT command_id, authorization_id FROM pump_stop_command_bindings',
                )
            }
            stop_auths = {
                r['authorization_id']: r['domain_operation_id']
                for r in _dict_rows(
                    self.owner,
                    'SELECT authorization_id, domain_operation_id FROM pump_stop_authorizations',
                )
            }
            for u in b2['unresolved_possible_publications']:
                cid = u['command_id']
                dom_op_id = prep_by_cmd.get(cid)
                if dom_op_id is None and cid in stop_by_cmd:
                    dom_op_id = stop_auths.get(stop_by_cmd[cid])
                op = owner_ops.get(dom_op_id) if dom_op_id else None
                if op is None or (
                        op['status'] not in PUMP_NON_TERMINAL_STATES and
                        Fraction(float(op['uncertain_ml'])) <= 0):
                    _add_finding(
                        findings, 'eligibility_gate', 'unresolved_publication_uncertainty_not_conserved',
                        f'unresolved command {cid} lacks conserved owner reservation or uncertain_ml',
                    )
        findings.sort(key=_canonical)

    unreviewed: list[str] = []
    if findings:
        disposition = CONTRADICTORY_OR_UNREVIEWABLE
        eligible = False
    elif unresolved:
        disposition = CONSISTENT_UNRESOLVED
        eligible = True
    else:
        disposition = CONSISTENT_CONFIRMED
        eligible = True

    attempts = [list(row) for row in self.f03.execute(
        'SELECT command_id,attempt_no,state,reserved_at_utc,sent_at_utc '
        'FROM f03_command_outbox ORDER BY command_id,attempt_no'
    )]
    unresolved_rows = [row for row in attempts if row[3] is not None and row[4] is None]
    assignment = self.stores.assignment

    packet = {
        'format': _REVIEW_FORMAT,
        'policy': _REVIEW_POLICY,
        'action': _REVIEW_ACTION,
        'disposition': disposition,
        'eligible_for_authorization': eligible,
        'unreviewed': unreviewed,
        'findings': findings,
        'unresolved_reasons': unresolved,
        'assignment': {
            'f03_root': str(assignment.root), 'f03_identity': assignment.identity,
            'environment': assignment.environment, 'schema_version': assignment.schema_version,
            'f02_root': str(self.stores.f02_root), 'f02_identity': self.stores.f02_identity,
            'owner_path': str(self.stores.owner_path), 'owner_identity': self.stores.owner_identity,
            'owner_schema_sha256': self.stores.owner_schema_sha256,
        },
        'gateway_config_sha256': hashlib.sha256(binding._config_bytes).hexdigest(),
        'authority_sha256': hashlib.sha256(binding._public_key).hexdigest(),
        'sender': {'pid': sender_pid, 'supervised_death_confirmed': True},
        'records': {
            'f03': f03_record, 'f03_sha256': f03_hash,
            'f02': f02_record, 'f02_sha256': f02_hash,
        },
        'factory_store_binding': b1,
        'provenance_review': b2,
        'exact_accounting_review': b3,
        'external_artifacts_review': b4,
        'unresolved_possible_publications': unresolved_rows,
        'validated_pump_observations': _observed_pump_semantics(self.f03, self.owner),
        'databases': {
            'f03': _review_database(self.f03),
            'f02': _review_database(self.f02),
            'owner': _review_database(self.owner),
        },
    }
    encoded = _canonical(packet)
    if len(encoded) > 16 * 1024 * 1024:
        raise RecoveryRefused('review packet exceeds supported size; no truncation permitted')
    return encoded


# --------------------------------------------------------------------------- #
# External Ed25519 signature verification over fresh complete revalidation
# --------------------------------------------------------------------------- #

def _verify_coupled_review_signature_internal(
    exclusion: RecoveryExclusion,
    binding: SupervisedRecoveryBinding,
    authorization: dict,
    *,
    now: int,
) -> tuple[dict, bytes, dict, str]:
    """Trusted internal re-review and Ed25519 verification under held exclusion."""
    packet = exclusion.review_coupled(binding)
    review = json.loads(packet.decode('ascii'))
    if (review.get('eligible_for_authorization') is not True or
            review.get('disposition') not in (CONSISTENT_CONFIRMED, CONSISTENT_UNRESOLVED)):
        raise RecoveryRefused(
            f'state disposition {review.get("disposition")!r} is not eligible for authorization'
        )
    if type(authorization) is not dict or set(authorization) != {'payload', 'signature_base64'}:
        raise RecoveryRefused('missing or malformed signed authorization')
    payload = authorization['payload']
    fields = {'domain', 'review_sha256', 'authority_sha256', 'action', 'policy',
              'authorization_id', 'issued', 'expires'}
    if type(payload) is not dict or set(payload) != fields:
        raise RecoveryRefused('malformed authorization payload')
    fresh_sha = hashlib.sha256(packet).hexdigest()
    if (payload['domain'] != _AUTH_DOMAIN or payload['action'] != _REVIEW_ACTION or
            payload['policy'] != _REVIEW_POLICY or
            payload['review_sha256'] != fresh_sha or
            payload['authority_sha256'] != hashlib.sha256(binding._public_key).hexdigest()):
        raise RecoveryRefused('authorization does not match fresh review or authority')
    if (not isinstance(payload['authorization_id'], str) or
            _SHA256_RE.fullmatch(payload['authorization_id']) is None):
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
            fd = os.memfd_create('f04-review-' + name, flags=os.MFD_CLOEXEC)
            fds.append(fd)
            with os.fdopen(os.dup(fd), 'wb') as out:
                out.write(content)
            os.lseek(fd, 0, os.SEEK_SET)
        result = subprocess.run(
            ['openssl', 'pkeyutl', '-verify', '-pubin', '-rawin',
             '-inkey', f'/proc/self/fd/{fds[0]}',
             '-in', f'/proc/self/fd/{fds[1]}',
             '-sigfile', f'/proc/self/fd/{fds[2]}'],
            pass_fds=tuple(fds), capture_output=True, check=False, timeout=10,
        )
    finally:
        for fd in fds:
            os.close(fd)
    if result.returncode != 0:
        raise RecoveryRefused('authorization signature verification failed')
    return (
        {
            'signature_verified': True,
            'fresh_review_sha256': fresh_sha,
            'disposition': review['disposition'],
            'eligible_for_authorization': True,
            'authorization_consumed': False,
            'recovery_permitted': False,
        },
        packet,
        review,
        fresh_sha,
    )


def verify_coupled_review_signature(exclusion: RecoveryExclusion,
                                    binding: SupervisedRecoveryBinding,
                                    authorization: dict) -> dict:
    """Re-review while locked and verify external Ed25519 input, without consuming it.

    Refuses any contradictory or unreviewable state (``eligible_for_authorization
    != True``) even if cryptographically signed. Always reports
    ``authorization_consumed=False`` and ``recovery_permitted=False``.
    """
    verified, _, _, _ = _verify_coupled_review_signature_internal(
        exclusion, binding, authorization, now=int(time.time())
    )
    return verified


# --------------------------------------------------------------------------- #
# D52-B: Actual durable coupled recovery executor
# --------------------------------------------------------------------------- #

def _dev_ino_pair(path: Path) -> list[int]:
    p = _without_symlinks(path)
    st = p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.geteuid():
        raise RecoveryRefused('store must be an owned singly linked regular file')
    return [st.st_dev, st.st_ino]


def _stage_boundary(stage: str, *, fail_at: str | None, stage_hook) -> None:
    if stage_hook is not None:
        stage_hook(stage)
    if fail_at == stage:
        raise RuntimeError(f'injected coupled recovery interruption at {stage}')


def execute_coupled_recovery(
    binding: SupervisedRecoveryBinding,
    authorization: dict,
    *,
    timeout_s: float = 0.5,
    _clock=None,
    _fail_at: str | None = None,
    _stage_hook=None,
) -> dict:
    """Execute one assignment-bound durable coupled recovery transition.

    Never trusts a detached verifier result or caller-supplied review packet:
    acquires complete exclusion across F03, F02, owner, and all bound external
    device stores, performs fresh authoritative review + Ed25519 verification
    under that held exclusion, checks authorization non-consumption and
    freshness immediately before persisting durable intent, establishes coupled
    F02/F03 guards, performs the D48-protected F02 WAL checkpoint + physical
    fingerprint + logical conservation check, publishes explicit reviewed-
    recovery baselines on F02 and F03, verifies both baselines, and atomically
    commits the single authoritative completion decision in the F03 recovery
    journal.

    Preserves all unresolved CLAIMED / possibly-sent operations, original F02
    generation and provisioning provenance, and complete F03/F02 recovery audit
    history without truncation or automatic resend.
    """
    if type(binding) is not SupervisedRecoveryBinding:
        raise RecoveryRefused('trusted SupervisedRecoveryBinding required')
    if type(authorization) is not dict:
        raise RecoveryRefused('missing or malformed signed authorization')
    from iot.f02_database import (
        DB_NAME as F02_DB_NAME,
        RECORD as F02_RECORD,
        RECOVERY_GUARD as F02_RECOVERY_GUARD,
        _fingerprint as f02_fingerprint,
        _now as f02_now,
        _readonly_f02,
        _record_read as f02_record_read,
        _record_write as f02_record_write,
    )

    def _now_int() -> int:
        val = int(_clock()) if _clock is not None else int(time.time())
        if type(val) is not int:
            raise RecoveryRefused('invalid verifier clock')
        return val

    # Confirm actual supervised sender death BEFORE acquiring locks.
    sender_pid = binding._assert_terminated()

    # Step 4: Reacquire COMPLETE exclusion across F03, F02, owner, and ALL
    # bound external device stores, held continuously across review-to-commit.
    with binding.exclusion(timeout_s=timeout_s, hold_external=True) as exclusion:
        # Re-confirm sender termination under exclusion.
        if binding._assert_terminated() != sender_pid:
            raise RecoveryRefused('supervised sender identity changed')

        f03_root = binding._stores.assignment.root
        f02_root = binding._stores.f02_root
        owner_path = binding._stores.owner_path
        f03_path = f03_root / f03_schema.LEDGER_FILENAME
        f02_path = f02_root / F02_DB_NAME
        env = binding._stores.assignment.environment

        # Check existing recovery journal FIRST so an incomplete prior recovery
        # or already-consumed authorization_id fails closed cleanly.
        try:
            prior_journal, prior_tail = f03_schema._read_recovery_journal(f03_root)
        except f03_schema.OwnershipRecordError as exc:
            raise RecoveryRefused(f'prior recovery journal incomplete or invalid: {exc}') from exc
        prior_entries = list(prior_journal['entries']) if prior_journal is not None else []
        consumed_auth_ids = {e['authorization_id'] for e in prior_entries}

        # Ensure no incomplete or inconsistent prior coupled guard exists on either store.
        for g_root, g_name, g_fmt in (
            (f03_root, f03_schema.RECOVERY_GUARD, 'f03-coupled-recovery-guard/1'),
            (f02_root, F02_RECOVERY_GUARD, 'f02-coupled-recovery-guard/1'),
        ):
            gp = g_root / g_name
            if gp.exists() or gp.is_symlink():
                try:
                    gobj = f03_schema._read_private_json_file(g_root, g_name, max_bytes=65536, label=g_name)
                except Exception as exc:
                    raise RecoveryRefused(f'prior coupled guard invalid ({g_name}): {exc}') from exc
                if (type(gobj) is not dict or gobj.get('format') != g_fmt or
                        gobj.get('phase') != 'baseline_published' or
                        prior_tail is None or gobj.get('entry_sha256') != prior_tail):
                    raise RecoveryRefused(f'incomplete or inconsistent prior coupled guard ({g_name})')

        # Early check on payload authorization_id before running full review so
        # replay of a consumed authorization against a recovered or re-interrupted
        # assignment always reports consumption explicitly.
        raw_payload = authorization.get('payload') if isinstance(authorization, dict) else None
        raw_auth_id = raw_payload.get('authorization_id') if isinstance(raw_payload, dict) else None
        if isinstance(raw_auth_id, str) and raw_auth_id in consumed_auth_ids:
            raise RecoveryRefused('authorization already consumed')

        # Step 5: Perform trusted fresh complete review and Ed25519 signature
        # verification under our own held exclusion.
        now_verify = _now_int()
        _, packet, review, fresh_review_sha = _verify_coupled_review_signature_internal(
            exclusion, binding, authorization, now=now_verify
        )
        payload = authorization['payload']
        auth_id = payload['authorization_id']
        authority_sha = payload['authority_sha256']
        if auth_id in consumed_auth_ids:
            raise RecoveryRefused('authorization already consumed')

        # Also check F02 historical recovery audit for prior consumption.
        f02_record = f02_record_read(f02_root / F02_RECORD)
        f02_prior_coupled = f02_record.get('coupled_recovery')
        f02_prior_history = []
        if isinstance(f02_prior_coupled, dict) and isinstance(f02_prior_coupled.get('history'), list):
            f02_prior_history = list(f02_prior_coupled['history'])
            if any(h.get('authorization_id') == auth_id for h in f02_prior_history if isinstance(h, dict)):
                raise RecoveryRefused('authorization already consumed in F02 audit history')

        f03_record, _ = _safe_record(f03_root, f03_schema.OWNERSHIP_RECORD)
        f03_prior_coupled = f03_record.get('coupled_recovery')
        f03_prior_history = []
        if isinstance(f03_prior_coupled, dict) and isinstance(f03_prior_coupled.get('history'), list):
            f03_prior_history = list(f03_prior_coupled['history'])
            if any(h.get('authorization_id') == auth_id for h in f03_prior_history if isinstance(h, dict)):
                raise RecoveryRefused('authorization already consumed in F03 audit history')

        f02_gen = f02_record['managed_runtime']['generation']
        state_sha256 = exclusion.state_token()
        pre_f03_snapshot = _review_database(exclusion.f03)
        pre_owner_snapshot = _review_database(exclusion.owner)
        pre_device_snapshots = {
            k: _review_database(dconn)
            for k, (dconn, _) in sorted(exclusion._device_conns.items())
        }

        f03_id_pair = _dev_ino_pair(f03_path)
        f02_id_pair = _dev_ino_pair(f02_path)
        owner_id_pair = _dev_ino_pair(owner_path)
        prev_tail = prior_tail if prior_tail is not None else ('0' * 64)

        # Step 6: Re-check authorization expiration & external store identities
        # IMMEDIATELY before persisting the irreversible durable intent.
        exclusion._assert_external_unchanged()
        if binding._assert_terminated() != sender_pid:
            raise RecoveryRefused('supervised sender state changed before intent')
        now_commit = _now_int()
        if not (payload['issued'] <= now_commit < payload['expires']):
            raise RecoveryRefused('authorization expired before durable recovery intent')

        # Step 7: Durably persist exact authorized recovery intent (phase='intent').
        recorded_at_utc = f02_now()
        intent_obj = {
            'format': 'f04-coupled-recovery-intent/1',
            'action': _REVIEW_ACTION,
            'authorization_id': auth_id,
            'authority_sha256': authority_sha,
            'review_sha256': fresh_review_sha,
            'state_sha256': state_sha256,
            'disposition': review['disposition'],
            'f03_root': str(f03_root),
            'f03_identity': f03_id_pair,
            'f02_root': str(f02_root),
            'f02_identity': f02_id_pair,
            'owner_path': str(owner_path),
            'owner_identity': owner_id_pair,
            'owner_schema_sha256': binding._stores.owner_schema_sha256,
            'f02_interrupted_generation': f02_gen,
            'f03_interrupted_holder_pid': sender_pid,
            'previous_journal_tail': prev_tail,
            'recorded_at_utc': recorded_at_utc,
        }
        intent_sha256 = hashlib.sha256(_canonical(intent_obj)).hexdigest()
        f03_schema._write_private_json_file(
            f03_root,
            f03_schema.RECOVERY_JOURNAL,
            {
                'format': 'f03-reviewed-recovery-journal/1',
                'phase': 'intent',
                'entries': prior_entries,
                'pending_intent': intent_obj,
                'intent_sha256': intent_sha256,
            },
        )
        _stage_boundary('after_intent', fail_at=_fail_at, stage_hook=_stage_hook)

        # Step 8: Establish fail-closed coupled guards in BOTH F03 and F02.
        guard_common = {
            'phase': 'in_progress',
            'authorization_id': auth_id,
            'authority_sha256': authority_sha,
            'review_sha256': fresh_review_sha,
            'state_sha256': state_sha256,
            'intent_sha256': intent_sha256,
            'f03_root': str(f03_root),
            'f03_identity': f03_id_pair,
            'f02_root': str(f02_root),
            'f02_identity': f02_id_pair,
        }
        f03_schema._write_private_json_file(
            f03_root,
            f03_schema.RECOVERY_GUARD,
            dict(guard_common, format='f03-coupled-recovery-guard/1'),
        )
        _stage_boundary('after_f03_guard', fail_at=_fail_at, stage_hook=_stage_hook)

        f03_schema._write_private_json_file(
            f02_root,
            F02_RECOVERY_GUARD,
            dict(guard_common, format='f02-coupled-recovery-guard/1'),
        )
        _stage_boundary('after_both_guards', fail_at=_fail_at, stage_hook=_stage_hook)

        # Step 9 & 10: Perform actual F02 WAL checkpoint using D48 protected
        # boundary and verify logical business state conservation + physical fingerprint.
        f02_fp = exclusion._checkpoint_and_fingerprint_f02(env)
        exclusion._assert_external_unchanged()
        if _review_database(exclusion.f03) != pre_f03_snapshot:
            raise RecoveryRefused('F03 logical state changed during recovery transition')
        if _review_database(exclusion.owner) != pre_owner_snapshot:
            raise RecoveryRefused('owner logical state changed during recovery transition')
        for k, (dconn, _) in sorted(exclusion._device_conns.items()):
            if _review_database(dconn) != pre_device_snapshots[k]:
                raise RecoveryRefused(f'device logical state changed during recovery for {k[0]!r}')

        f03_fp = f03_schema._ledger_fingerprint(exclusion.f03)
        baseline_obj = {
            'format': 'f04-coupled-recovery-baseline/1',
            'f03_root': str(f03_root),
            'f03_identity': f03_id_pair,
            'f03_fingerprint': f03_fp,
            'f02_root': str(f02_root),
            'f02_identity': f02_id_pair,
            'f02_published_fingerprint': f02_fp,
            'f02_recovered_generation': f02_gen,
            'owner_path': str(owner_path),
            'owner_identity': owner_id_pair,
            'owner_schema_sha256': binding._stores.owner_schema_sha256,
        }
        baseline_sha256 = hashlib.sha256(_canonical(baseline_obj)).hexdigest()

        entry_body = {
            'action': _REVIEW_ACTION,
            'authorization_id': auth_id,
            'authority_sha256': authority_sha,
            'review_sha256': fresh_review_sha,
            'state_sha256': state_sha256,
            'baseline_sha256': baseline_sha256,
            'intent_sha256': intent_sha256,
            'previous_sha256': prev_tail,
        }
        entry_sha256 = hashlib.sha256(_canonical(entry_body)).hexdigest()
        entry = dict(entry_body, entry_sha256=entry_sha256)
        _stage_boundary('after_checkpoint', fail_at=_fail_at, stage_hook=_stage_hook)

        # Step 11: Publish reviewed F02 ownership baseline (preserving original
        # provisioning provenance, lifecycle, and generation — never fabricating
        # a normal clean shutdown by the killed process).
        recovered_at_utc = f02_now()
        hist_item = {
            'authorization_id': auth_id,
            'entry_sha256': entry_sha256,
            'baseline_sha256': baseline_sha256,
            'recovered_generation': f02_gen,
            'recovered_at_utc': recovered_at_utc,
        }
        f02_updated = copy.deepcopy(f02_record)
        f02_updated['published_fingerprint'] = f02_fp
        f02_updated['managed_runtime'] = {
            'state': 'recovered',
            'generation': f02_gen,
            'recovered_at_utc': recovered_at_utc,
            'recovery_entry_sha256': entry_sha256,
            'recovery_authorization_id': auth_id,
        }
        f02_updated['coupled_recovery'] = {
            'format': 'f02-coupled-recovery-binding/1',
            'f03_root': str(f03_root),
            'f03_identity': f03_id_pair,
            'journal_tail_sha256': entry_sha256,
            'latest_authorization_id': auth_id,
            'baseline_sha256': baseline_sha256,
            'history': f02_prior_history + [hist_item],
        }
        f02_record_write(f02_root, F02_RECORD, f02_updated)

        guard_published = dict(
            guard_common,
            phase='baseline_published',
            baseline_sha256=baseline_sha256,
            entry_sha256=entry_sha256,
            baseline=baseline_obj,
        )
        f03_schema._write_private_json_file(
            f02_root,
            F02_RECOVERY_GUARD,
            dict(guard_published, format='f02-coupled-recovery-guard/1'),
        )
        _stage_boundary('after_f02_baseline', fail_at=_fail_at, stage_hook=_stage_hook)

        # Step 12: Publish reviewed F03 ownership baseline with explicit
        # reviewed-recovery provenance (preserving prior history).
        f03_coupled = {
            'format': 'f03-coupled-recovery-binding/1',
            'f02_root': str(f02_root),
            'f02_identity': f02_id_pair,
            'journal_tail_sha256': entry_sha256,
            'latest_authorization_id': auth_id,
            'baseline_sha256': baseline_sha256,
            'history': f03_prior_history + [hist_item],
        }
        f03_schema._write_ownership_record(
            f03_root,
            fingerprint=f03_fp,
            interrupted=True,
            state='recovered',
            recovery_journal_tail=entry_sha256,
            coupled_recovery=f03_coupled,
        )
        f03_schema._write_private_json_file(
            f03_root,
            f03_schema.RECOVERY_GUARD,
            dict(guard_published, format='f03-coupled-recovery-guard/1'),
        )
        _stage_boundary('after_f03_baseline', fail_at=_fail_at, stage_hook=_stage_hook)

        # Step 13: Verify BOTH resulting baselines and their bindings before
        # flipping the single authoritative completion decision.
        f02_re = f02_record_read(f02_root / F02_RECORD)
        if (f02_re != f02_updated or
                f02_fingerprint(f02_path) != f02_fp or
                _readonly_f02(f02_path, env) != f02_fp['sha256']):
            raise RecoveryRefused('F02 baseline re-verification failed before commit')
        f03_re, _ = _safe_record(f03_root, f03_schema.OWNERSHIP_RECORD)
        if (f03_re.get('state') != 'recovered' or
                f03_re.get('fingerprint') != f03_fp or
                f03_re.get('recovery_journal_tail') != entry_sha256 or
                f03_re.get('coupled_recovery') != f03_coupled or
                f03_schema._ledger_fingerprint(exclusion.f03) != f03_fp):
            raise RecoveryRefused('F03 baseline re-verification failed before commit')
        f02_g_re = f03_schema._read_private_json_file(f02_root, F02_RECOVERY_GUARD, max_bytes=65536)
        f03_g_re = f03_schema._read_private_json_file(f03_root, f03_schema.RECOVERY_GUARD, max_bytes=65536)
        if (f02_g_re != dict(guard_published, format='f02-coupled-recovery-guard/1') or
                f03_g_re != dict(guard_published, format='f03-coupled-recovery-guard/1')):
            raise RecoveryRefused('coupled guard re-verification failed before commit')
        if _dev_ino_pair(owner_path) != owner_id_pair or _owner_schema_digest(exclusion.owner) != binding._stores.owner_schema_sha256:
            raise RecoveryRefused('owner store changed before commit')
        exclusion._assert_external_unchanged()
        if binding._assert_terminated() != sender_pid:
            raise RecoveryRefused('supervised sender status changed before commit')
        _stage_boundary('before_final_completion', fail_at=_fail_at, stage_hook=_stage_hook)

        # Step 14: SINGLE AUTHORITATIVE ATOMIC COMPLETION & AUTHORIZATION CONSUMPTION.
        f03_schema._write_private_json_file(
            f03_root,
            f03_schema.RECOVERY_JOURNAL,
            {
                'format': 'f03-reviewed-recovery-journal/1',
                'phase': 'complete',
                'entries': prior_entries + [entry],
            },
        )
        _stage_boundary('after_completion', fail_at=_fail_at, stage_hook=_stage_hook)

        # Step 15: Return structured completion receipt as exclusion cleanly releases.
        return {
            'recovery_completed': True,
            'authorization_consumed': True,
            'authorization_id': auth_id,
            'disposition': review['disposition'],
            'review_sha256': fresh_review_sha,
            'state_sha256': state_sha256,
            'intent_sha256': intent_sha256,
            'baseline_sha256': baseline_sha256,
            'entry_sha256': entry_sha256,
            'f02_published_fingerprint': f02_fp,
            'f02_recovered_generation': f02_gen,
            'f03_fingerprint': f03_fp,
            'device_stores_excluded': sorted(p for _, p in exclusion._device_conns),
        }
