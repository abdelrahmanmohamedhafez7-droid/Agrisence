"""CP02 disposable SQLite fixture — synthetic resource graph only.

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` fixture. NOT production data,
NOT a production identity store. Every identifier is synthetic and prefixed for
this lane (``p5-...`` except deliberately short local ids ``f1``/``p1``/``c1``/
``d1`` that exist under MORE THAN ONE tenant to exercise overlapping local ids).

Resource graph (tenant -> farm -> plot -> crop session / device):

  tenant ``p5-ta`` (active)
    farm ``f1`` (active)
      plot ``p1`` (active)
        crop sessions ``c1`` (active), ``c2`` (active)
        devices ``d1`` (active), ``d2`` (active)
      plot ``p2`` (active, under farm ``f1``)   <- used for device/plot mismatch
        crop session ``c3`` (active)
    farm ``f2`` (active)
      plot ``p3`` (active)
        crop session ``c4`` (active)
        device ``d3`` (active)
    farm ``f3`` (disabled)                        <- inactive farm control
      plot ``p4`` (active)
        crop session ``c5`` (active)
        device ``d4`` (active)
    farm ``f4`` (active), plot ``p5`` (disabled)  <- inactive plot control
      crop session ``c6`` (active)
  tenant ``p5-tb`` (active) — overlapping local ids ``f1``, ``p1``, ``c1``, ``d1``
    farm ``f1`` (active)
      plot ``p1`` (active)
        crop session ``c1`` (active)
        device ``d1`` (active)

Users (all synthetic): alice(owner ta/f1/p1), bob(operator ta/f1/p1),
carol(viewer ta/f1/p1), dave(owner tb/f1/p1), erin(owner ta/f1/p1 REVOKED),
frank(disabled account), grace(owner ta/f1/p1, device grant d1 REVOKED),
heidi(owner ta/f1/p2), ivan(no membership), judy(two overlapping active
memberships -> ambiguous), yuki(membership INACTIVE), zoe(owner ta/f1/p1,
role stored as an unknown role value), nina(owner ta/f1/p1, device grant d1
active), mona(owner ta/f2/p3, device grant d3 active), olga(owner ta/f1/p1
but CROP-LIMITED to crop session c2 only — exercises effective record ancestry
and crop-limited membership).

Auth sessions are fixture rows with ``issued_tick``/``expires_tick`` in a
POSITIVE INTEGER FIXTURE TICK space — NOT wall-clock token lifetime. No token
is ever issued; a session ref is an opaque reference resolved against stored
fixture state. The row ``p5-dsess-d1`` is a DEVICE-domain fixture session whose
``user_id`` column deliberately equals the human user id ``carol`` to exercise
the principal-domain boundary (a device credential that names a human id must be
refused by the principal-domain check, never accepted as carol).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

FIXTURE_DB_NAME = 'cp02-fixture.sqlite3'

#: Fixture tick reference for all scenario reads (no wall clock is used).
DEFAULT_NOW_TICK = 50

#: Fixture auth-session refs used by controls.
CTX_ALICE = 'p5-fsess-alice'
CTX_BOB = 'p5-fsess-bob'
CTX_CAROL = 'p5-fsess-carol'
CTX_DAVE = 'p5-fsess-dave'
CTX_ERIN = 'p5-fsess-erin'
CTX_FRANK = 'p5-fsess-frank'
CTX_GRACE = 'p5-fsess-grace'
CTX_HEIDI = 'p5-fsess-heidi'
CTX_IVAN = 'p5-fsess-ivan'
CTX_JUDY = 'p5-fsess-judy'
CTX_YUKI = 'p5-fsess-yuki'
CTX_ZOE = 'p5-fsess-zoe'
CTX_NINA = 'p5-fsess-nina'
CTX_MONA = 'p5-fsess-mona'
CTX_OLGA = 'p5-fsess-olga'
CTX_EXPIRED = 'p5-fsess-expired'
CTX_REVOKED_SESSION = 'p5-fsess-revoked'
CTX_INACTIVE_SESSION = 'p5-fsess-inactive'
CTX_DEVICE_SESSION = 'p5-dsess-d1'

#: Protected domain tables (state a refused request must NOT mutate).
DOMAIN_TABLES = (
    'c02_tenant', 'c02_farm', 'c02_plot', 'c02_crop_session', 'c02_device',
    'c02_user', 'c02_auth_session', 'c02_membership', 'c02_device_grant',
    'c02_record', 'c02_record_history',
)
#: Append-only authorization audit table (internal diagnostic channel).
AUDIT_TABLES = ('c02_auth_audit',)

SCHEMA_STATEMENTS = (
    "CREATE TABLE c02_tenant (tenant_id TEXT PRIMARY KEY, status TEXT NOT NULL CHECK(status IN ('active','disabled')))",
    "CREATE TABLE c02_farm (tenant_id TEXT NOT NULL, farm_id TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('active','disabled')), PRIMARY KEY(tenant_id, farm_id), FOREIGN KEY(tenant_id) REFERENCES c02_tenant(tenant_id))",
    "CREATE TABLE c02_plot (tenant_id TEXT NOT NULL, farm_id TEXT NOT NULL, plot_id TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('active','disabled')), PRIMARY KEY(tenant_id, farm_id, plot_id), FOREIGN KEY(tenant_id, farm_id) REFERENCES c02_farm(tenant_id, farm_id))",
    "CREATE TABLE c02_crop_session (tenant_id TEXT NOT NULL, farm_id TEXT NOT NULL, plot_id TEXT NOT NULL, crop_session_id TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('active','closed')), PRIMARY KEY(tenant_id, farm_id, plot_id, crop_session_id), FOREIGN KEY(tenant_id, farm_id, plot_id) REFERENCES c02_plot(tenant_id, farm_id, plot_id))",
    "CREATE TABLE c02_device (tenant_id TEXT NOT NULL, farm_id TEXT NOT NULL, plot_id TEXT NOT NULL, device_id TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('active','disabled')), PRIMARY KEY(tenant_id, farm_id, plot_id, device_id), FOREIGN KEY(tenant_id, farm_id, plot_id) REFERENCES c02_plot(tenant_id, farm_id, plot_id))",
    "CREATE TABLE c02_user (user_id TEXT PRIMARY KEY, display_name TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('active','disabled')))",
    "CREATE TABLE c02_auth_session (auth_session_ref TEXT PRIMARY KEY, user_id TEXT NOT NULL, principal_domain TEXT NOT NULL CHECK(principal_domain IN ('human_fixture','device_fixture')), issued_tick INTEGER NOT NULL, expires_tick INTEGER NOT NULL, status TEXT NOT NULL CHECK(status IN ('active','revoked','inactive')), CHECK(expires_tick > issued_tick), FOREIGN KEY(user_id) REFERENCES c02_user(user_id))",
    "CREATE TABLE c02_membership (membership_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, tenant_id TEXT NOT NULL, farm_id TEXT NOT NULL, plot_id TEXT NOT NULL, crop_session_id TEXT, role TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('active','revoked','inactive')), updated_tick INTEGER NOT NULL, FOREIGN KEY(user_id) REFERENCES c02_user(user_id), FOREIGN KEY(tenant_id, farm_id, plot_id) REFERENCES c02_plot(tenant_id, farm_id, plot_id))",
    "CREATE TABLE c02_device_grant (grant_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, tenant_id TEXT NOT NULL, farm_id TEXT NOT NULL, plot_id TEXT NOT NULL, device_id TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('active','revoked')), updated_tick INTEGER NOT NULL, FOREIGN KEY(user_id) REFERENCES c02_user(user_id), FOREIGN KEY(tenant_id, farm_id, plot_id, device_id) REFERENCES c02_device(tenant_id, farm_id, plot_id, device_id))",
    "CREATE TABLE c02_record (record_uid TEXT NOT NULL UNIQUE, record_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, farm_id TEXT NOT NULL, plot_id TEXT NOT NULL, crop_session_id TEXT NOT NULL, kind TEXT NOT NULL, value TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('active','archived')), created_tick INTEGER NOT NULL, updated_tick INTEGER NOT NULL, FOREIGN KEY(tenant_id, farm_id, plot_id, crop_session_id) REFERENCES c02_crop_session(tenant_id, farm_id, plot_id, crop_session_id))",
    "CREATE TABLE c02_record_history (history_id INTEGER PRIMARY KEY AUTOINCREMENT, record_uid TEXT NOT NULL, record_id TEXT NOT NULL, tenant_id TEXT NOT NULL, farm_id TEXT NOT NULL, plot_id TEXT NOT NULL, crop_session_id TEXT NOT NULL, event TEXT NOT NULL, value TEXT, tick INTEGER NOT NULL, actor TEXT NOT NULL, actor_domain TEXT NOT NULL, correlation_id TEXT NOT NULL)",
    "CREATE INDEX c02_record_history_uid_idx ON c02_record_history(record_uid, history_id)",
    "CREATE TRIGGER c02_record_history_no_update BEFORE UPDATE ON c02_record_history BEGIN SELECT RAISE(ABORT,'immutable history'); END",
    "CREATE TRIGGER c02_record_history_no_delete BEFORE DELETE ON c02_record_history BEGIN SELECT RAISE(ABORT,'immutable history'); END",
    "CREATE TRIGGER c02_record_no_reparent BEFORE UPDATE OF tenant_id, farm_id, plot_id, crop_session_id ON c02_record BEGIN SELECT RAISE(ABORT,'record re-parenting forbidden'); END",
    "CREATE TRIGGER c02_record_uid_immutable BEFORE UPDATE OF record_uid ON c02_record BEGIN SELECT RAISE(ABORT,'record_uid immutable'); END",
    "CREATE TABLE c02_auth_audit (audit_seq INTEGER PRIMARY KEY AUTOINCREMENT, audit_id TEXT NOT NULL UNIQUE, clock_source TEXT NOT NULL, clock_value TEXT NOT NULL, correlation_id TEXT NOT NULL, actor TEXT NOT NULL, actor_domain TEXT NOT NULL, requested_scope TEXT NOT NULL, resolved_scope TEXT NOT NULL, action TEXT NOT NULL, outcome TEXT NOT NULL, reason_class TEXT NOT NULL, public_reason TEXT NOT NULL, membership_state TEXT NOT NULL, grant_state TEXT NOT NULL, auth_session_ref TEXT NOT NULL, principal_provenance TEXT NOT NULL, extra_json TEXT NOT NULL)",
    "CREATE TRIGGER c02_auth_audit_no_update BEFORE UPDATE ON c02_auth_audit BEGIN SELECT RAISE(ABORT,'immutable audit'); END",
    "CREATE TRIGGER c02_auth_audit_no_delete BEFORE DELETE ON c02_auth_audit BEGIN SELECT RAISE(ABORT,'immutable audit'); END",
)


def make_fixture_root() -> Path:
    """Create a private 0700 disposable root under /tmp for a CP02 fixture."""
    root = Path(tempfile.mkdtemp(prefix='p5-cp02-'))
    os.chmod(root, 0o700)
    return root


def dispose_fixture_root(root: Path) -> None:
    shutil.rmtree(root, ignore_errors=True)


def open_connection(db_path: Path, *, busy_timeout_ms: int = 2000) -> sqlite3.Connection:
    """Open a CP02 fixture connection with explicit settings (WAL, FK on)."""
    conn = sqlite3.connect(str(db_path), isolation_level=None, timeout=busy_timeout_ms / 1000.0)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute(f'PRAGMA busy_timeout={int(busy_timeout_ms)}')
    conn.execute('PRAGMA journal_mode=WAL')
    return conn


def _seed(conn: sqlite3.Connection) -> None:
    conn.execute('BEGIN IMMEDIATE')
    try:
        tenants = [('p5-ta', 'active'), ('p5-tb', 'active')]
        conn.executemany('INSERT INTO c02_tenant VALUES (?,?)', tenants)
        farms = [
            ('p5-ta', 'f1', 'active'), ('p5-ta', 'f2', 'active'),
            ('p5-ta', 'f3', 'disabled'), ('p5-ta', 'f4', 'active'),
            ('p5-tb', 'f1', 'active'),
        ]
        conn.executemany('INSERT INTO c02_farm VALUES (?,?,?)', farms)
        plots = [
            ('p5-ta', 'f1', 'p1', 'active'), ('p5-ta', 'f1', 'p2', 'active'),
            ('p5-ta', 'f2', 'p3', 'active'), ('p5-ta', 'f3', 'p4', 'active'),
            ('p5-ta', 'f4', 'p5', 'disabled'),
            ('p5-tb', 'f1', 'p1', 'active'),
        ]
        conn.executemany('INSERT INTO c02_plot VALUES (?,?,?,?)', plots)
        crops = [
            ('p5-ta', 'f1', 'p1', 'c1', 'active'),
            ('p5-ta', 'f1', 'p1', 'c2', 'active'),
            ('p5-ta', 'f1', 'p2', 'c3', 'active'),
            ('p5-ta', 'f2', 'p3', 'c4', 'active'),
            ('p5-ta', 'f3', 'p4', 'c5', 'active'),
            ('p5-ta', 'f4', 'p5', 'c6', 'active'),
            ('p5-tb', 'f1', 'p1', 'c1', 'active'),
        ]
        conn.executemany('INSERT INTO c02_crop_session VALUES (?,?,?,?,?)', crops)
        devices = [
            ('p5-ta', 'f1', 'p1', 'd1', 'active'),
            ('p5-ta', 'f1', 'p1', 'd2', 'active'),
            ('p5-ta', 'f2', 'p3', 'd3', 'active'),
            ('p5-ta', 'f3', 'p4', 'd4', 'active'),
            ('p5-tb', 'f1', 'p1', 'd1', 'active'),
        ]
        conn.executemany('INSERT INTO c02_device VALUES (?,?,?,?,?)', devices)
        users = [
            ('alice', 'Alice Synthetic', 'active'), ('bob', 'Bob Synthetic', 'active'),
            ('carol', 'Carol Synthetic', 'active'), ('dave', 'Dave Synthetic', 'active'),
            ('erin', 'Erin Synthetic', 'active'), ('frank', 'Frank Synthetic', 'disabled'),
            ('grace', 'Grace Synthetic', 'active'), ('heidi', 'Heidi Synthetic', 'active'),
            ('ivan', 'Ivan Synthetic', 'active'), ('judy', 'Judy Synthetic', 'active'),
            ('yuki', 'Yuki Synthetic', 'active'), ('zoe', 'Zoe Synthetic', 'active'),
            ('nina', 'Nina Synthetic', 'active'), ('mona', 'Mona Synthetic', 'active'),
            ('olga', 'Olga Synthetic', 'active'),
        ]
        conn.executemany('INSERT INTO c02_user VALUES (?,?,?)', users)
        sessions = [
            # auth_session_ref, user_id, principal_domain, issued, expires, status
            ('p5-fsess-alice', 'alice', 'human_fixture', 10, 100, 'active'),
            ('p5-fsess-bob', 'bob', 'human_fixture', 10, 100, 'active'),
            ('p5-fsess-carol', 'carol', 'human_fixture', 10, 100, 'active'),
            ('p5-fsess-dave', 'dave', 'human_fixture', 10, 100, 'active'),
            ('p5-fsess-erin', 'erin', 'human_fixture', 10, 100, 'active'),
            ('p5-fsess-frank', 'frank', 'human_fixture', 10, 100, 'active'),
            ('p5-fsess-grace', 'grace', 'human_fixture', 10, 100, 'active'),
            ('p5-fsess-heidi', 'heidi', 'human_fixture', 10, 100, 'active'),
            ('p5-fsess-ivan', 'ivan', 'human_fixture', 10, 100, 'active'),
            ('p5-fsess-judy', 'judy', 'human_fixture', 10, 100, 'active'),
            ('p5-fsess-yuki', 'yuki', 'human_fixture', 10, 100, 'active'),
            ('p5-fsess-zoe', 'zoe', 'human_fixture', 10, 100, 'active'),
            ('p5-fsess-nina', 'nina', 'human_fixture', 10, 100, 'active'),
            ('p5-fsess-mona', 'mona', 'human_fixture', 10, 100, 'active'),
            ('p5-fsess-olga', 'olga', 'human_fixture', 10, 100, 'active'),
            ('p5-fsess-expired', 'alice', 'human_fixture', 10, 40, 'active'),
            ('p5-fsess-revoked', 'alice', 'human_fixture', 10, 100, 'revoked'),
            ('p5-fsess-inactive', 'alice', 'human_fixture', 10, 100, 'inactive'),
            # DEVICE-domain fixture session whose user_id column equals the human
            # id 'carol'. A device credential must never act as a human user.
            ('p5-dsess-d1', 'carol', 'device_fixture', 10, 100, 'active'),
        ]
        conn.executemany('INSERT INTO c02_auth_session VALUES (?,?,?,?,?,?)', sessions)
        memberships = [
            # membership_id, user_id, tenant, farm, plot, crop, role, status, tick
            ('m-alice', 'alice', 'p5-ta', 'f1', 'p1', None, 'owner', 'active', 10),
            ('m-bob', 'bob', 'p5-ta', 'f1', 'p1', None, 'operator', 'active', 10),
            ('m-carol', 'carol', 'p5-ta', 'f1', 'p1', None, 'viewer', 'active', 10),
            ('m-dave', 'dave', 'p5-tb', 'f1', 'p1', None, 'owner', 'active', 10),
            ('m-erin', 'erin', 'p5-ta', 'f1', 'p1', None, 'owner', 'revoked', 30),
            ('m-frank', 'frank', 'p5-ta', 'f1', 'p1', None, 'viewer', 'active', 10),
            ('m-grace', 'grace', 'p5-ta', 'f1', 'p1', None, 'owner', 'active', 10),
            ('m-heidi', 'heidi', 'p5-ta', 'f1', 'p2', None, 'owner', 'active', 10),
            # judy: two ACTIVE memberships covering the same requested crop scope
            ('m-judy-plot', 'judy', 'p5-ta', 'f1', 'p1', None, 'viewer', 'active', 10),
            ('m-judy-crop', 'judy', 'p5-ta', 'f1', 'p1', 'c1', 'owner', 'active', 10),
            ('m-yuki', 'yuki', 'p5-ta', 'f1', 'p1', None, 'viewer', 'inactive', 30),
            ('m-zoe', 'zoe', 'p5-ta', 'f1', 'p1', None, 'supervisor_unknown', 'active', 10),
            ('m-nina', 'nina', 'p5-ta', 'f1', 'p1', None, 'owner', 'active', 10),
            ('m-mona', 'mona', 'p5-ta', 'f2', 'p3', None, 'owner', 'active', 10),
            # olga: crop-limited membership covering ONLY crop session c2 of p1
            ('m-olga-c2', 'olga', 'p5-ta', 'f1', 'p1', 'c2', 'owner', 'active', 10),
            # bob also has a crop-specific membership for a different plot, to
            # prove a plot-level claim never picks up a non-covering row
            ('m-bob-other', 'bob', 'p5-ta', 'f1', 'p2', None, 'viewer', 'active', 10),
        ]
        conn.executemany('INSERT INTO c02_membership VALUES (?,?,?,?,?,?,?,?,?)', memberships)
        grants = [
            # grant_id, user_id, tenant, farm, plot, device, status, tick
            ('g-alice-d1', 'alice', 'p5-ta', 'f1', 'p1', 'd1', 'active', 10),
            ('g-grace-d1', 'grace', 'p5-ta', 'f1', 'p1', 'd1', 'revoked', 30),
            ('g-nina-d1', 'nina', 'p5-ta', 'f1', 'p1', 'd1', 'active', 10),
            ('g-carol-d1', 'carol', 'p5-ta', 'f1', 'p1', 'd1', 'active', 10),
            ('g-mona-d3', 'mona', 'p5-ta', 'f2', 'p3', 'd3', 'active', 10),
            ('g-dave-d1', 'dave', 'p5-tb', 'f1', 'p1', 'd1', 'active', 10),
        ]
        conn.executemany('INSERT INTO c02_device_grant VALUES (?,?,?,?,?,?,?,?)', grants)
        records = [
            # record_uid (immutable instance identity), record_id, tenant, farm, plot, crop,
            # kind, value, status, created, updated
            ('ruid-rec-1', 'rec-1', 'p5-ta', 'f1', 'p1', 'c1', 'soil', 'moisture=0.31', 'active', 15, 15),
            ('ruid-rec-2', 'rec-2', 'p5-ta', 'f1', 'p1', 'c1', 'soil', 'moisture=0.34', 'active', 16, 16),
            ('ruid-rec-3', 'rec-3', 'p5-ta', 'f1', 'p1', 'c1', 'soil', 'moisture=0.29', 'active', 17, 17),
            ('ruid-rec-4', 'rec-4', 'p5-ta', 'f1', 'p1', 'c2', 'soil', 'moisture=0.40', 'active', 18, 18),
            ('ruid-rec-5', 'rec-5', 'p5-ta', 'f1', 'p2', 'c3', 'soil', 'moisture=0.22', 'active', 19, 19),
            ('ruid-rec-6', 'rec-6', 'p5-tb', 'f1', 'p1', 'c1', 'soil', 'moisture=0.55', 'active', 20, 20),
            ('ruid-rec-7', 'rec-7', 'p5-ta', 'f1', 'p1', 'c1', 'soil', 'moisture=0.10', 'archived', 21, 21),
            ('ruid-rec-8', 'rec-8', 'p5-ta', 'f2', 'p3', 'c4', 'soil', 'moisture=0.44', 'active', 22, 22),
        ]
        conn.executemany('INSERT INTO c02_record VALUES (?,?,?,?,?,?,?,?,?,?,?)', records)
        history = [
            # record_uid, record_id, tenant, farm, plot, crop, event, value, tick, actor,
            # actor_domain, correlation_id  (scope is stamped on every history event)
            ('ruid-rec-1', 'rec-1', 'p5-ta', 'f1', 'p1', 'c1', 'created', 'moisture=0.31', 15,
             'fixture-seed', 'fixture_seed', 'seed'),
            ('ruid-rec-2', 'rec-2', 'p5-ta', 'f1', 'p1', 'c1', 'created', 'moisture=0.34', 16,
             'fixture-seed', 'fixture_seed', 'seed'),
            ('ruid-rec-3', 'rec-3', 'p5-ta', 'f1', 'p1', 'c1', 'created', 'moisture=0.29', 17,
             'fixture-seed', 'fixture_seed', 'seed'),
            ('ruid-rec-4', 'rec-4', 'p5-ta', 'f1', 'p1', 'c2', 'created', 'moisture=0.40', 18,
             'fixture-seed', 'fixture_seed', 'seed'),
            ('ruid-rec-5', 'rec-5', 'p5-ta', 'f1', 'p2', 'c3', 'created', 'moisture=0.22', 19,
             'fixture-seed', 'fixture_seed', 'seed'),
            ('ruid-rec-6', 'rec-6', 'p5-tb', 'f1', 'p1', 'c1', 'created', 'moisture=0.55', 20,
             'fixture-seed', 'fixture_seed', 'seed'),
            ('ruid-rec-7', 'rec-7', 'p5-ta', 'f1', 'p1', 'c1', 'created', 'moisture=0.10', 21,
             'fixture-seed', 'fixture_seed', 'seed'),
            ('ruid-rec-8', 'rec-8', 'p5-ta', 'f2', 'p3', 'c4', 'created', 'moisture=0.44', 22,
             'fixture-seed', 'fixture_seed', 'seed'),
        ]
        conn.executemany(
            'INSERT INTO c02_record_history (record_uid, record_id, tenant_id, farm_id, plot_id, '
            'crop_session_id, event, value, tick, actor, actor_domain, correlation_id) '
            'VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
            history)
        conn.execute('COMMIT')
    except BaseException:
        conn.execute('ROLLBACK')
        raise


def create_fixture(root: Path | None = None) -> dict:
    """Create a new disposable CP02 SQLite fixture and seed it.

    Returns ``{'root': Path, 'db_path': Path, 'now_tick': int}``.
    """
    root = Path(root) if root is not None else make_fixture_root()
    db_path = root / FIXTURE_DB_NAME
    conn = open_connection(db_path)
    try:
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)
        _seed(conn)
    finally:
        conn.close()
    from scripts.parallel.p5_storage_auth import cp04_restore_gate
    cp04_restore_gate.register_created_fixture(db_path)
    return {'root': root, 'db_path': db_path, 'now_tick': DEFAULT_NOW_TICK}


def _table_rows(conn: sqlite3.Connection, table: str) -> list:
    rows = conn.execute(f'SELECT * FROM "{table}"').fetchall()
    return sorted(
        json.dumps(list(row), default=str, ensure_ascii=True, separators=(',', ':'))
        for row in rows
    )


def digest_tables(conn: sqlite3.Connection, tables: tuple) -> dict:
    """Content-exact digest of the named tables (schema + sorted rows)."""
    per_table = {}
    for table in tables:
        schema_row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        rows = _table_rows(conn, table)
        per_table[table] = {
            'row_count': len(rows),
            'sha256': hashlib.sha256(
                json.dumps({'schema': schema_row[0] if schema_row else None, 'rows': rows},
                           sort_keys=True, separators=(',', ':')).encode('utf-8')
            ).hexdigest(),
        }
    return {
        'digest': hashlib.sha256(
            json.dumps(per_table, sort_keys=True, separators=(',', ':')).encode('utf-8')
        ).hexdigest(),
        'tables': per_table,
    }


def domain_digest(conn: sqlite3.Connection) -> dict:
    """Digest of protected domain state only (audit table excluded)."""
    return digest_tables(conn, DOMAIN_TABLES)


def audit_digest(conn: sqlite3.Connection) -> dict:
    """Digest of the append-only authorization audit table."""
    return digest_tables(conn, AUDIT_TABLES)


def audit_count(conn: sqlite3.Connection) -> int:
    return conn.execute('SELECT COUNT(*) FROM c02_auth_audit').fetchone()[0]


__all__ = [
    'FIXTURE_DB_NAME', 'DEFAULT_NOW_TICK', 'DOMAIN_TABLES', 'AUDIT_TABLES',
    'SCHEMA_STATEMENTS', 'make_fixture_root', 'dispose_fixture_root',
    'open_connection', 'create_fixture', 'digest_tables', 'domain_digest',
    'audit_digest', 'audit_count', 'CTX_ALICE', 'CTX_BOB', 'CTX_CAROL',
    'CTX_DAVE', 'CTX_ERIN', 'CTX_FRANK', 'CTX_GRACE', 'CTX_HEIDI', 'CTX_IVAN',
    'CTX_JUDY', 'CTX_YUKI', 'CTX_ZOE', 'CTX_NINA', 'CTX_MONA', 'CTX_OLGA', 'CTX_EXPIRED',
    'CTX_REVOKED_SESSION', 'CTX_INACTIVE_SESSION', 'CTX_DEVICE_SESSION',
]
