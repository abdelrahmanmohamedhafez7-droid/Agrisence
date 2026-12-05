"""F02-C projection extension: exact, versioned, additive schema objects.

Named ``f02c_*`` so that every accepted validator — which is prefix-namespaced on
``iot_``, ``f02_registry_*`` and ``f02_b23_*`` — sees exactly the objects it already
expects. This is the property that lets the extension live inside the managed
simulation database without weakening any accepted admission predicate.

This module never opens a path. It installs and validates on a caller-supplied
connection that the caller already owns through ``ManagedSimulation``.
"""
from __future__ import annotations

import sqlite3

SCHEMA_VERSION = 4
PREFIX = 'f02c_'

MEASUREMENT_KINDS = "'supported','raw_only','unsupported','unknown'"


class ExtensionError(ValueError):
    """The F02-C extension is absent, partial, malformed or unexpected."""


def _objects(conn: sqlite3.Connection, schema: str = 'main') -> tuple:
    if schema not in ('main', 'temp'):
        raise ValueError('invalid schema')
    rows = conn.execute(
        f"SELECT type,name,tbl_name,sql FROM {schema}.sqlite_schema "
        "WHERE sql IS NOT NULL AND (lower(name) GLOB 'f02c_*' "
        "OR lower(tbl_name) GLOB 'f02c_*')").fetchall()
    return tuple(sorted(tuple(row) for row in rows))


DDL: list[str] = [
    """CREATE TABLE f02c_projection_meta (
  component TEXT NOT NULL CHECK(component='f02c_projection'),
  version INTEGER NOT NULL CHECK(typeof(version)='integer' AND version=4),
  installed_at_utc TEXT NOT NULL,
  clock_high_water_utc TEXT,
  PRIMARY KEY (component)
)""",

    # One row per node: server-measured liveness. No physical/actuation column
    # exists, so no downstream can misread status as machine state.
    """CREATE TABLE f02c_node_liveness (
  mode TEXT NOT NULL CHECK(mode='simulation'),
  environment TEXT NOT NULL,
  node_id TEXT NOT NULL,
  tenant_id TEXT NOT NULL,
  liveness TEXT NOT NULL CHECK(liveness IN ('ONLINE','DEGRADED','OFFLINE','UNKNOWN')),
  reason_code TEXT NOT NULL,
  last_accepted_receipt_at_utc TEXT,
  last_accepted_event_id TEXT,
  session_id TEXT,
  boot_id TEXT,
  binding_revision INTEGER,
  policy_id TEXT NOT NULL,
  policy_version INTEGER NOT NULL,
  evaluated_at_utc TEXT NOT NULL,
  PRIMARY KEY (mode,environment,node_id)
)""",

    # One row per (node, plot, channel). A node may legitimately own channels in
    # several plots, so plot is part of the identity rather than a node attribute.
    """CREATE TABLE f02c_channel_freshness (
  mode TEXT NOT NULL CHECK(mode='simulation'),
  environment TEXT NOT NULL,
  node_id TEXT NOT NULL,
  channel_id TEXT NOT NULL,
  tenant_id TEXT NOT NULL,
  farm_key TEXT NOT NULL,
  plot_key TEXT NOT NULL,
  measurement_type TEXT,
  freshness TEXT NOT NULL CHECK(freshness IN ('FRESH','STALE','UNAVAILABLE','UNKNOWN')),
  reason_code TEXT NOT NULL,
  selected_boot_id TEXT,
  selected_sequence INTEGER,
  selected_event_id TEXT,
  selected_received_at_utc TEXT,
  selected_observed_at_utc TEXT,
  selected_normalized_value REAL,
  selected_normalized_unit TEXT,
  selected_binding_revision INTEGER,
  selected_event_identity TEXT,
  selected_quality TEXT,
  selected_verification_status TEXT,
  selected_profile_id TEXT,
  selected_profile_version TEXT,
  current_available INTEGER NOT NULL DEFAULT 0,
  last_known_observed_at_utc TEXT,
  last_known_normalized_value REAL,
  last_known_normalized_unit TEXT,
    -- R4/A02: the exact originating observation of the retained value, recorded by
    -- the same cycle that wrote last_known_*. Without it the retained value could only
    -- be attributed by matching observed instants, which is not unique in general.
    -- Mirrors the accepted f02c_device_claim.source_* convention.
    last_known_boot_id TEXT,
    last_known_sequence INTEGER,
  last_attempt_normalization TEXT CHECK(last_attempt_normalization IS NULL
      OR last_attempt_normalization IN ('supported','raw_only','unsupported','unknown')),
  last_attempt_received_at_utc TEXT,
  policy_id TEXT NOT NULL,
  policy_version INTEGER NOT NULL,
  evaluated_at_utc TEXT NOT NULL,
  PRIMARY KEY (mode,environment,node_id,channel_id)
)""",

    # Optional device claim, deliberately in its own table so it can never be
    # mistaken for the server verdict and can be dropped without touching it.
    """CREATE TABLE f02c_device_claim (
  mode TEXT NOT NULL CHECK(mode='simulation'),
  environment TEXT NOT NULL,
  node_id TEXT NOT NULL,
  claim_kind TEXT NOT NULL CHECK(claim_kind IN ('liveness','quality')),
  channel_id TEXT NOT NULL DEFAULT '',
  claimed_value TEXT NOT NULL,
  authority TEXT NOT NULL CHECK(authority='device_claim'),
  source_boot_id TEXT,
  source_sequence INTEGER,
  source_timestamp TEXT,
  receipt_timestamp TEXT NOT NULL,
  session_id TEXT,
  credential_version INTEGER,
  PRIMARY KEY (mode,environment,node_id,claim_kind,channel_id)
)""",

    # Cycle health. Deliberately NOT a domain-state transition.
    """CREATE TABLE f02c_evaluation_cycle (
  cycle_id TEXT NOT NULL,
  mode TEXT NOT NULL CHECK(mode='simulation'),
  environment TEXT NOT NULL,
  started_at_utc TEXT NOT NULL,
  finished_at_utc TEXT,
  outcome TEXT NOT NULL CHECK(outcome IN ('completed','failed','refused','skipped')),
  reason_code TEXT,
  nodes_evaluated INTEGER NOT NULL DEFAULT 0,
  channels_evaluated INTEGER NOT NULL DEFAULT 0,
  clock_regressed INTEGER NOT NULL DEFAULT 0,
  policy_id TEXT,
  policy_version INTEGER,
  PRIMARY KEY (mode,environment,cycle_id)
)""",

    # F02-C R4/A04: the durable effective-policy identity.
    #
    # Before this table the only record binding a (policy_id, version) to its effective
    # configuration was a mutable module-level dict in ``f02c_contracts``. That is a
    # process-local fact: a second process -- or the same process restarted -- could run
    # from a different source file and silently enforce different thresholds under the
    # same identity. Nothing in the database disagreed, because the database had never
    # been told what that identity meant.
    #
    # The binding is durable now. ``configuration_digest`` is the RFC 8785 digest of the
    # effective configuration, written once and never updated: a conflicting
    # registration is refused by the primary key rather than overwriting it. The primary
    # key is what makes "one identity, one configuration" a database constraint instead
    # of a process-local convention.
    """CREATE TABLE f02c_policy_registry (
  policy_id TEXT NOT NULL CHECK(typeof(policy_id)='text' AND length(policy_id) BETWEEN 1 AND 128 AND instr(policy_id,char(0))=0),
  version INTEGER NOT NULL CHECK(typeof(version)='integer' AND version BETWEEN 1 AND 1000000),
  configuration_digest TEXT NOT NULL CHECK(typeof(configuration_digest)='text' AND length(configuration_digest)=64 AND configuration_digest NOT GLOB '*[^0-9a-f]*'),
  qualification TEXT NOT NULL CHECK(qualification IN ('synthetic_simulation')),
  approved INTEGER NOT NULL CHECK(approved IN (0,1)),
  registered_at_utc TEXT NOT NULL,
  PRIMARY KEY (policy_id, version)
)""",

    # F02-C CP02-R5/A02: the primary key stops a duplicate INSERT, and nothing else.
    # It does not stop ``UPDATE ... SET configuration_digest=...``, and it does not stop
    # ``DELETE`` followed by a fresh ``INSERT`` under the same identity. Either leaves
    # the registry asserting that identity X means digest Y while Y is now whatever the
    # last writer chose -- which is precisely the property the durable registry exists to
    # provide, and precisely what a "pin, not an authority" check would then be unable to
    # detect. Both mutations are therefore refused at the storage layer.
    """
CREATE TRIGGER f02c_policy_registry_no_update
BEFORE UPDATE ON f02c_policy_registry
BEGIN
  SELECT RAISE(ABORT, 'f02c policy identity is immutable');
END
""",
    """
CREATE TRIGGER f02c_policy_registry_no_delete
BEFORE DELETE ON f02c_policy_registry
BEGIN
  SELECT RAISE(ABORT, 'f02c policy identity is immutable');
END
""",
]


def _reference():
    ref = sqlite3.connect(':memory:')
    try:
        for statement in DDL:
            ref.execute(statement)
        return _objects(ref, 'main')
    finally:
        ref.close()


REFERENCE = _reference()


def extension_present(conn: sqlite3.Connection) -> bool:
    """True when *any* ``f02c_*`` object exists.

    Used by the lease to decide whether the extension is in play at all. A database
    that never adopted the extension is unaffected; a database that adopted it and
    lost part of it is *present but invalid* and is refused, not ignored.
    """
    return bool(_objects(conn, 'main'))


def _seed_policy_registry(conn, installed_at_utc: str) -> None:
    """Write the reviewed synthetic policy identities into the durable registry.

    Runs inside ``install_extension``'s transaction, so the DDL, the version marker and
    the policy registration are one atomic act: a database either has the extension with
    its policy identities adopted, or has none of it.
    """
    import iot.f02c_contracts as contracts
    for (policy_id, version), digest in contracts.REGISTERED_POLICY_DIGESTS.items():
        conn.execute(
            "INSERT INTO f02c_policy_registry "
            "(policy_id, version, configuration_digest, qualification, approved, "
            " registered_at_utc) VALUES (?,?,?,?,?,?)",
            (policy_id, int(version), digest, 'synthetic_simulation', 1,
             installed_at_utc))


def validate_extension(conn: sqlite3.Connection, *, required: bool = False) -> bool:
    """Exact shape check: all five objects, exact stored DDL, exact version.

    ``CREATE TABLE IF NOT EXISTS`` alone is not validation; SQLite's stored DDL is
    compared verbatim so a partially-created or semantically different extension is
    refused rather than tolerated.
    """
    if _objects(conn, 'temp'):
        raise ExtensionError('conflicting temporary F02-C objects')
    if _objects(conn, 'main') != REFERENCE:
        raise ExtensionError('F02-C extension is absent, partial or malformed')
    meta = conn.execute(
        'SELECT component,version FROM main.f02c_projection_meta').fetchall()
    if meta != [('f02c_projection', SCHEMA_VERSION)]:
        raise ExtensionError('unsupported F02-C projection version')
    return True


def install_extension(conn: sqlite3.Connection, *, installed_at_utc: str,
                      commit, rollback, _fail_at: str | None = None) -> None:
    """Install atomically on a managed connection. Caller owns the lease.

    DDL and the version marker commit or roll back together. A synthetic fault hook
    exists so partial installation can be proven to leave nothing behind.
    """
    if not isinstance(installed_at_utc, str) or not installed_at_utc:
        raise ExtensionError('installed_at_utc must be nonempty text')
    if conn.in_transaction:
        raise ExtensionError('extension requires transaction ownership')
    if (conn.execute('PRAGMA foreign_keys').fetchone() != (1,)
            or conn.execute('PRAGMA ignore_check_constraints').fetchone() != (0,)):
        raise ExtensionError('strict SQLite connection required')
    try:
        conn.execute('BEGIN IMMEDIATE')
        if _objects(conn, 'main'):
            raise ExtensionError('extension already exists or is partial')
        for index, statement in enumerate(DDL):
            conn.execute(statement)
            if _fail_at == f'ddl:{index}':
                raise RuntimeError('synthetic extension fault')
        conn.execute(
            "INSERT INTO main.f02c_projection_meta "
              "(component,version,installed_at_utc) VALUES ('f02c_projection',?,?)",
              (SCHEMA_VERSION, installed_at_utc))
        if _fail_at == 'marker':
            raise RuntimeError('synthetic extension fault')
        # F02-C R4/A04: adopt the reviewed synthetic identity durably, in the same
        # transaction as the DDL. The registry is the authoritative record; the
        # in-process mapping in ``f02c_contracts`` is only the reviewed seed.
        _seed_policy_registry(conn, installed_at_utc)
        validate_extension(conn, required=True)
        commit()
    except BaseException:
        try:
            rollback()
        except BaseException:
            pass
        raise
