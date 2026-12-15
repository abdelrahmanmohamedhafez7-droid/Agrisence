'''CP03 versioned migration candidate (isolated synthetic lane only).

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` / NOT A PRODUCTION MIGRATION /
NOT A SHARED API IMPLEMENTATION.

Four supported source families, each with an EXPLICIT source identity, an
exact structural source validation, one single-transaction, idempotent
forward migration to a documented destination identity:

  greenhouse_store (services.persistence.GreenhouseStore)
      source : PRAGMA user_version 0/1 (pre-dual-window; 2-col light_samples
               allowed) or 2 (current).
      delta  : the SOURCE'S OWN additive dual-window delta, reproduced with
               identical semantics (scoped light_samples rebuild preserving
               every value with empty-string legacy scope; deterministic
               vent_legacy_reconciliation seeding for non-terminal LEGACY
               operations using the structural windowed-identity rule;
               ``PRAGMA user_version=2`` stamped last).
      dest   : greenhouse_store user_version=2. The source's OWN version
               marker is the migration marker; the candidate writes NO
               candidate objects into a GreenhouseStore database.

  f02_iot (iot.f02_schema exact v1 + registry_extension/1 + b23_boundary/1)
      source : iot_schema_meta ('f02_iot', 1), PRAGMA user_version=2,
               exact v1 object set verified by the UNCHANGED accepted
               validators (validate_schema / validate_extension /
               validate_boundary / validate_replay).
      delta  : candidate namespace only: c03_schema_meta marker + two
               candidate scope indexes. No IoT row, marker or version is
               overwritten.
      dest   : f02_iot/1 + candidate marker p5_cp03_storage_candidate/1.

  f03_command_ledger (iot.f03_schema, SCHEMA_VERSION=9)
      source : f03_ledger_meta ('f03_command_ledger', 9); exact object set
               verified by the UNCHANGED iot.f03_schema.validate.
      delta  : candidate namespace only: c03_schema_meta marker + candidate
               operation/outbox indexes. No f03_* object or version changes.
      dest   : f03_command_ledger/9 + candidate marker.

  cp02_candidate_fixture (corrected CP02 lane fixture)
      source : exact CP02 lane fixture object set (candidate lane schema, not
               an accepted production schema), PRAGMA user_version=0.
      delta  : c02_membership is REBUILT to add the missing composite crop
               foreign key (tenant,farm,plot,crop_session) ->
               c02_crop_session; two PARTIAL UNIQUE indexes enforce at most
               one ACTIVE membership per (user, scope level) and one ACTIVE
               device grant per (user, device); three query-scope indexes;
               c03_schema_meta marker. Every row is preserved exactly.
      dest   : cp02_candidate_fixture/1 + candidate constraints + marker.

Guarantees (all verified by tests, not merely asserted):
  * unknown schemas are refused before any write (UnknownSchemaError);
  * future/incompatible versions are refused before any write
    (IncompatibleSchemaVersion) and the subject stays byte-identical;
  * the migration runs in ONE ``BEGIN IMMEDIATE`` transaction on a strict
    connection (foreign_keys ON, ignore_check_constraints OFF, query_only
    OFF); ANY failure -- including a fault injected at a named material
    point after real intermediate modification -- rolls the WHOLE transaction
    back, leaving no partial marker, no residual object and no advanced
    version;
  * a repeated invocation validates the complete destination and returns
    ``already_applied`` without writing;
  * a partial/foreign candidate state is refused, never repaired;
  * migration never opens or derives a default/production path (the caller
    passes an explicit disposable-subject connection) and performs no
    network/external side effect.

Injected faults are ordinary Python exceptions proving SQLite transaction
rollback; they are NOT a claim about power-loss durability.
'''
from __future__ import annotations

import json
import re
import sqlite3

from scripts.parallel.p5_storage_auth import cp03_digest as dg
from scripts.parallel.p5_storage_auth import cp03_interface as iface
from scripts.parallel.p5_storage_auth import cp03_schema_validation as sv
from scripts.parallel.p5_storage_auth.cp03_interface import (
    ConservationError, FaultInjectedError, IncompatibleSchemaVersion,
    PartialCandidateStateError, SchemaShapeError, UnknownSchemaError,
)

_UTC_RE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}'
                     r'(?:\.[0-9]{1,6})?Z\Z')

# --------------------------------------------------------------------------- #
# Candidate marker (shared DDL for the three candidate-marker families)
# --------------------------------------------------------------------------- #

META_TABLE_SQL = (
    "CREATE TABLE c03_schema_meta (\n"
    "  component TEXT NOT NULL CHECK(component='p5_cp03_storage_candidate'),\n"
    "  version INTEGER NOT NULL CHECK(typeof(version)='integer' AND version=1),\n"
    "  plan TEXT NOT NULL CHECK(length(plan) BETWEEN 1 AND 64),\n"
    "  source_family TEXT NOT NULL CHECK(length(source_family) BETWEEN 1 AND 64),\n"
    "  source_version TEXT NOT NULL CHECK(length(source_version) BETWEEN 1 AND 64),\n"
    "  applied_at_utc TEXT NOT NULL CHECK(length(applied_at_utc)>0),\n"
    "  PRIMARY KEY (component)\n"
    ")")
META_TRIGGER_NAMES = ('c03_meta_no_update', 'c03_meta_no_delete')
META_TRIGGERS = (
    "CREATE TRIGGER c03_meta_no_update BEFORE UPDATE ON c03_schema_meta "
    "BEGIN SELECT RAISE(ABORT,'candidate marker immutable'); END",
    "CREATE TRIGGER c03_meta_no_delete BEFORE DELETE ON c03_schema_meta "
    "BEGIN SELECT RAISE(ABORT,'candidate marker immutable'); END",
)

# --------------------------------------------------------------------------- #
# GreenhouseStore family definitions
# --------------------------------------------------------------------------- #

GREENHOUSE_EXPECTED_TABLES = frozenset({
    'irrigation_states', 'irrigation_events', 'light_samples',
    'pump_simulation_operations', 'pump_simulation_events',
    'pump_simulation_policies', 'pump_simulation_cycles',
    'pump_stop_authorizations', 'pump_stop_admissions',
    'pump_stop_command_bindings', 'pump_stop_publication_intents',
    'pump_stop_publication_admissions', 'pump_stop_publication_consumptions',
    'pump_stop_receipt_provenance', 'pump_measurement_provenance',
    'vent_simulation_states', 'vent_simulation_operations',
    'vent_simulation_events', 'vent_overrides', 'vent_override_events',
    'vent_legacy_reconciliation',
})
GREENHOUSE_EXPECTED_INDEXES = frozenset({
    'idx_light_timestamp', 'idx_pump_ops_resource', 'idx_pump_ops_created',
    'idx_vent_ops_resource', 'idx_vent_ops_created', 'idx_vent_events_op',
    'idx_vent_override_events_by_override',
})
GREENHOUSE_LEGACY_TABLES = frozenset({
    'irrigation_states', 'irrigation_events', 'light_samples',
    'pump_simulation_operations', 'pump_simulation_events',
    'pump_simulation_policies', 'pump_simulation_cycles',
    'vent_simulation_states', 'vent_simulation_operations',
    'vent_simulation_events',
})
GREENHOUSE_NON_TERMINAL_STATES = ('awaiting_ack', 'acknowledged', 'moving',
                                  'result_pending')
GREENHOUSE_VENT_PREFIX = 'vent_v1:'
GREENHOUSE_RECONCILIATION_REASON = (
    'active operation present at dual-window migration; '
    'advancing it requires explicit legacy reconciliation')
SCOPED_LIGHT_COLUMNS = ('kind', 'timestamp_utc', 'farm', 'plot', 'payload',
                        'created_at')
LEGACY_LIGHT_COLUMNS = ('kind', 'timestamp_utc', 'payload', 'created_at')
SCOPED_LIGHT_DDL = (
    "CREATE TABLE light_samples_mig (\n"
    "            kind TEXT NOT NULL CHECK(kind IN ('ppfd','lux')),\n"
    "            timestamp_utc TEXT NOT NULL,\n"
    "            farm TEXT NOT NULL DEFAULT '',\n"
    "            plot TEXT NOT NULL DEFAULT '',\n"
    "            payload TEXT NOT NULL,\n"
    "            created_at TEXT NOT NULL,\n"
    "            PRIMARY KEY(kind, timestamp_utc, farm, plot)\n"
    "        )")
VENT_RECONCILIATION_DDL = (
    "CREATE TABLE vent_legacy_reconciliation (\n"
    "                operation_id TEXT PRIMARY KEY,\n"
    "                blocked_at TEXT NOT NULL,\n"
    "                reason TEXT NOT NULL\n"
    "            )")

# --------------------------------------------------------------------------- #
# Candidate delta definitions for the three marker families
# --------------------------------------------------------------------------- #

# NOTE (discovered in CP03): the accepted F02 validator
# ``iot.f02_schema._iot_objects`` selects EVERY stored object whose name OR
# tbl_name starts with ``iot_``. A candidate index or trigger placed ON an
# ``iot_*`` table would therefore enter the accepted exact-shape reference and
# break ``validate_schema``. The F02 candidate delta is consequently limited to
# the candidate marker table and read-only candidate VIEWS named ``c03_*``
# (tbl_name == own name), which every accepted prefix-filtered validator is
# blind to by construction. Accepted F02 objects, rows and version markers are
# never altered.
F02_CANDIDATE_VIEWS = (
    "CREATE VIEW c03_iot_plot_scope AS "
    "SELECT mode, environment, tenant_id, farm_key, plot_key, status FROM iot_plot",
    "CREATE VIEW c03_iot_node_scope AS "
    "SELECT mode, environment, tenant_id, node_id, node_role, lifecycle FROM iot_node",
)
F02_CANDIDATE_VIEW_NAMES = ('c03_iot_plot_scope', 'c03_iot_node_scope')
# The accepted F03 validator ``iot.f03_schema._objects`` selects every stored
# object whose name starts with ``f03_``. Candidate objects are therefore
# named ``c03_*`` and never touch ``f03_*`` tables: the F03 candidate delta is
# the candidate marker table plus one read-only candidate view.
F03_CANDIDATE_VIEWS = (
    "CREATE VIEW c03_f03_ledger_scope AS "
    "SELECT mode, environment, tenant_id, farm, plot, command_id, "
    "operation_id, disposition FROM f03_command_ledger",
)
F03_CANDIDATE_VIEW_NAMES = ('c03_f03_ledger_scope',)
CP02_MEMBERSHIP_REBUILD_DDL = (
    "CREATE TABLE c02_membership (\n"
    "  membership_id TEXT PRIMARY KEY,\n"
    "  user_id TEXT NOT NULL,\n"
    "  tenant_id TEXT NOT NULL,\n"
    "  farm_id TEXT NOT NULL,\n"
    "  plot_id TEXT NOT NULL,\n"
    "  crop_session_id TEXT,\n"
    "  role TEXT NOT NULL,\n"
    "  status TEXT NOT NULL CHECK(status IN ('active','revoked','inactive')),\n"
    "  updated_tick INTEGER NOT NULL,\n"
    "  FOREIGN KEY(user_id) REFERENCES c02_user(user_id),\n"
    "  FOREIGN KEY(tenant_id, farm_id, plot_id) REFERENCES c02_plot(tenant_id, farm_id, plot_id),\n"
    "  FOREIGN KEY(tenant_id, farm_id, plot_id, crop_session_id) "
    "REFERENCES c02_crop_session(tenant_id, farm_id, plot_id, crop_session_id) "
    "ON UPDATE RESTRICT ON DELETE RESTRICT\n"
    ")")
CP02_MEMBERSHIP_COLUMNS = ('membership_id', 'user_id', 'tenant_id', 'farm_id',
                           'plot_id', 'crop_session_id', 'role', 'status',
                           'updated_tick')
CP02_CANDIDATE_INDEXES = (
    "CREATE UNIQUE INDEX c03_c02_membership_active_level ON c02_membership "
    "(user_id, tenant_id, farm_id, plot_id, COALESCE(crop_session_id,'')) "
    "WHERE status='active'",
    "CREATE UNIQUE INDEX c03_c02_device_grant_active ON c02_device_grant "
    "(user_id, tenant_id, farm_id, plot_id, device_id) WHERE status='active'",
    "CREATE INDEX c03_c02_record_scope_idx ON c02_record "
    "(tenant_id, farm_id, plot_id, crop_session_id)",
    "CREATE INDEX c03_c02_membership_scope_idx ON c02_membership "
    "(user_id, tenant_id, farm_id, plot_id)",
    "CREATE INDEX c03_c02_device_grant_scope_idx ON c02_device_grant "
    "(user_id, tenant_id, farm_id, plot_id, device_id)",
)
CP02_CANDIDATE_INDEX_NAMES = (
    'c03_c02_membership_active_level', 'c03_c02_device_grant_active',
    'c03_c02_record_scope_idx', 'c03_c02_membership_scope_idx',
    'c03_c02_device_grant_scope_idx',
)
CP02_UNIQUE_INDEX_NAMES = ('c03_c02_membership_active_level',
                           'c03_c02_device_grant_active')

PLAN_VIEW_NAMES = {
    iface.PLAN_F02_IOT: F02_CANDIDATE_VIEW_NAMES,
    iface.PLAN_F03_LEDGER: F03_CANDIDATE_VIEW_NAMES,
    iface.PLAN_CP02_FIXTURE: (),
}
PLAN_INDEX_NAMES = {
    iface.PLAN_F02_IOT: (),
    iface.PLAN_F03_LEDGER: (),
    iface.PLAN_CP02_FIXTURE: CP02_CANDIDATE_INDEX_NAMES,
}
#: Expected GreenhouseStore current-shape triggers (18, all from the pinned source).
GREENHOUSE_EXPECTED_TRIGGERS = frozenset({
    'pump_measurement_provenance_no_delete',
    'pump_measurement_provenance_no_replace',
    'pump_measurement_provenance_no_update',
    'pump_stop_command_bindings_no_delete',
    'pump_stop_command_bindings_no_replace',
    'pump_stop_command_bindings_no_update',
    'pump_stop_publication_admissions_no_delete',
    'pump_stop_publication_admissions_no_replace',
    'pump_stop_publication_admissions_no_update',
    'pump_stop_publication_consumptions_no_delete',
    'pump_stop_publication_consumptions_no_replace',
    'pump_stop_publication_consumptions_no_update',
    'pump_stop_publication_intents_no_delete',
    'pump_stop_publication_intents_no_replace',
    'pump_stop_publication_intents_no_update',
    'pump_stop_receipt_provenance_no_delete',
    'pump_stop_receipt_provenance_no_replace',
    'pump_stop_receipt_provenance_no_update',
})
GREENHOUSE_MIGRATED_TABLES = GREENHOUSE_LEGACY_TABLES | frozenset({
    'vent_legacy_reconciliation'})
#: Indexes a migrated legacy GreenhouseStore destination must carry. The
#: seventh legacy index (``idx_light_timestamp``) is dropped by SQLite when
#: the legacy unscoped ``light_samples`` is rebuilt and is optionally
#: recreated by the accepted GreenhouseStore reopen; it is therefore allowed
#: to be absent on a legacy-migrated destination but is structurally checked
#: whenever present.
GREENHOUSE_LEGACY_MANDATORY_INDEXES = frozenset({
    'idx_pump_ops_created', 'idx_pump_ops_resource', 'idx_vent_events_op',
    'idx_vent_ops_created', 'idx_vent_ops_resource',
})
GREENHOUSE_LEGACY_OPTIONAL_INDEXES = frozenset({'idx_light_timestamp'})


# --------------------------------------------------------------------------- #
# Source identification (stored state only; zero writes)
# --------------------------------------------------------------------------- #


def identify_source(conn) -> dict:
    '''Identify the source schema family/version from stored state only.'''
    tables = set(dg.table_names(conn))
    uv = dg.user_version(conn)
    # F02 IoT family (explicit marker table).
    if 'iot_schema_meta' in tables:
        rows = [tuple(r) for r in conn.execute(
            'SELECT component, version FROM iot_schema_meta').fetchall()]
        if rows != [('f02_iot', 1)]:
            raise UnknownSchemaError(
                'iot_schema_meta does not declare the supported f02_iot/1 schema')
        return {
            'family': iface.SCHEMA_F02_IOT,
            'plan': iface.PLAN_F02_IOT,
            'version_label': f'f02_iot/1',
            'user_version': uv,
            'declared': {'component': 'f02_iot', 'version': 1},
        }
    # F03 command ledger family (explicit marker table).
    if 'f03_ledger_meta' in tables:
        rows = [tuple(r) for r in conn.execute(
            'SELECT component, schema_version FROM f03_ledger_meta').fetchall()]
        if len(rows) != 1 or rows[0][0] != 'f03_command_ledger':
            raise UnknownSchemaError(
                'f03_ledger_meta does not declare the command ledger')
        version = rows[0][1]
        if version != iface.F03_LEDGER_SCHEMA_VERSION:
            raise IncompatibleSchemaVersion(
                f'f03 ledger schema version {version!r} is not the supported '
                f'{iface.F03_LEDGER_SCHEMA_VERSION}')
        return {
            'family': iface.SCHEMA_F03_LEDGER,
            'plan': iface.PLAN_F03_LEDGER,
            'version_label': f'f03_command_ledger/{version}',
            'user_version': uv,
            'declared': {'component': 'f03_command_ledger',
                         'schema_version': version},
        }
    # CP02 candidate lane fixture (lane-candidate schema, not production).
    if {'c02_tenant', 'c02_record_history', 'c02_auth_audit'} <= tables:
        if uv != 0:
            raise IncompatibleSchemaVersion(
                f'cp02 fixture declares unexpected user_version {uv}')
        return {
            'family': iface.SCHEMA_CP02_FIXTURE,
            'plan': iface.PLAN_CP02_FIXTURE,
            'version_label': f'{iface.SCHEMA_CP02_FIXTURE}/1',
            'user_version': uv,
            'declared': {'family': iface.SCHEMA_CP02_FIXTURE,
                         'version': iface.CP02_FIXTURE_SCHEMA_VERSION},
        }
    # GreenhouseStore family (PRAGMA user_version owns the version).
    if {'vent_simulation_operations', 'vent_simulation_states',
            'light_samples'} <= tables:
        if uv > iface.GREENHOUSE_VENT_SCHEMA_VERSION:
            raise IncompatibleSchemaVersion(
                f'greenhouse vent schema version {uv} is newer than the supported '
                f'{iface.GREENHOUSE_VENT_SCHEMA_VERSION}; refusing to open or modify it')
        if uv not in (0, 1, 2):
            raise UnknownSchemaError(f'unknown greenhouse user_version {uv}')
        return {
            'family': iface.SCHEMA_GREENHOUSE_STORE,
            'plan': iface.PLAN_GREENHOUSE,
            'version_label': f'greenhouse_store/user_version={uv}',
            'user_version': uv,
            'declared': {'source': 'services.persistence.VENT_SCHEMA_VERSION',
                         'user_version': uv},
        }
    raise UnknownSchemaError('database is not any supported source schema')


# --------------------------------------------------------------------------- #
# Exact structural validation
# --------------------------------------------------------------------------- #


def require_strict_connection(conn) -> None:
    if not isinstance(conn, sqlite3.Connection):
        raise SchemaShapeError('SQLite connection required')
    if conn.row_factory is not None:
        # The accepted source validators compare tuple rows; a Row factory
        # would make them fail or, worse, compare unequal silently.
        raise SchemaShapeError('migration connection must use the default tuple row factory')
    if conn.execute('PRAGMA foreign_keys').fetchone()[0] != 1:
        raise SchemaShapeError('foreign keys must be enabled on the connection')
    if conn.execute('PRAGMA ignore_check_constraints').fetchone()[0] != 0:
        raise SchemaShapeError('CHECK constraints must be enabled on the connection')
    if conn.execute('PRAGMA query_only').fetchone()[0] != 0:
        raise SchemaShapeError('a read-write connection is required for migration')


def _light_shape(conn) -> str:
    cols = [r[1] for r in conn.execute('PRAGMA table_info(light_samples)').fetchall()]
    if tuple(cols) == LEGACY_LIGHT_COLUMNS:
        return 'legacy_unscoped'
    if tuple(cols) == SCOPED_LIGHT_COLUMNS:
        return 'scoped'
    raise SchemaShapeError(f'light_samples has an unexpected column set: {cols}')


def _stored_objects(conn) -> list[tuple]:
    return [tuple(r) for r in conn.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master "
        "WHERE sql IS NOT NULL ORDER BY type, name").fetchall()]


def _greenhouse_reference_for_shape(shape: str, *, light_variant: str,
                                    present_indexes: set) -> dict:
    '''Build the exact producer reference for one GreenhouseStore shape.

    The reference is derived from the pinned producer (fresh GreenhouseStore
    DDL for the current shape; the legacy subset for the pre-dual-window
    shape; the pinned candidate reconciliation DDL for the additive ledger).
    Every object present in the subject must match an entry here STRUCTURALLY
    (normalized stored DDL + PRAGMA introspection), never by name alone.
    '''
    fresh = sv.fresh_greenhouse_reference()
    mandatory = set(GREENHOUSE_LEGACY_MANDATORY_INDEXES)
    optional = set(GREENHOUSE_LEGACY_OPTIONAL_INDEXES)
    if shape == 'legacy':
        keys = {('table', t) for t in GREENHOUSE_LEGACY_TABLES}
        keys |= {('index', n) for n in mandatory}
        keys |= {('index', n) for n in (present_indexes & optional)}
        reference = {k: fresh[k] for k in keys if k in fresh}
        if light_variant == 'legacy_unscoped':
            reference[('table', 'light_samples')] = (
                sv.legacy_light_reference()[('table', 'light_samples')])
        return reference
    if shape == 'legacy_migrated':
        tables = GREENHOUSE_LEGACY_TABLES | {'vent_legacy_reconciliation'}
        keys = {('table', t) for t in tables}
        keys |= {('index', n) for n in mandatory}
        keys |= {('index', n) for n in (present_indexes & optional)}
        reference = {k: fresh[k] for k in keys if k in fresh}
        reference[('table', 'vent_legacy_reconciliation')] = (
            sv.reconciliation_reference()[('table', 'vent_legacy_reconciliation')])
        return reference
    if shape == 'current':
        return dict(fresh)
    raise SchemaShapeError(f'unknown greenhouse validation shape {shape!r}')


def _compare_greenhouse_objects(conn, objects: list[tuple], reference: dict,
                                *, label: str) -> None:
    '''Require the actual object key set to equal the reference key set and
    every object to match its producer reference structurally.'''
    actual_keys = {(o[0], o[1]) for o in objects}
    ref_keys = set(reference)
    if actual_keys != ref_keys:
        raise SchemaShapeError(
            f'{label} object inventory mismatch: '
            f'missing={sorted(ref_keys - actual_keys)} '
            f'extra={sorted(actual_keys - ref_keys)}')
    sv.compare_objects(conn, objects, reference, label=label)


def validate_greenhouse_source(conn, *, user_version: int) -> dict:
    objects = _stored_objects(conn)
    tables = {o[1] for o in objects if o[0] == 'table'}
    indexes = {o[1] for o in objects if o[0] == 'index'}
    triggers = {o[1] for o in objects if o[0] == 'trigger'}
    candidate_tables = {t for t in tables if t.startswith(iface.CANDIDATE_PREFIX)}
    if candidate_tables:
        raise PartialCandidateStateError(
            f'greenhouse source carries candidate tables: {sorted(candidate_tables)}')
    if user_version in iface.GREENHOUSE_LEGACY_VERSIONS:
        # Pre-migration legacy shape (frozen 10-table fixture lineage).
        if tables != GREENHOUSE_LEGACY_TABLES:
            raise SchemaShapeError(
                'legacy greenhouse source table set mismatch: '
                f'missing={sorted(GREENHOUSE_LEGACY_TABLES - tables)} '
                f'extra={sorted(tables - GREENHOUSE_LEGACY_TABLES)}')
        allowed_indexes = (GREENHOUSE_LEGACY_MANDATORY_INDEXES
                           | GREENHOUSE_LEGACY_OPTIONAL_INDEXES)
        if not indexes <= allowed_indexes:
            raise SchemaShapeError(
                f'legacy greenhouse source has unexpected indexes: '
                f'{sorted(indexes - allowed_indexes)}')
        if triggers:
            raise SchemaShapeError(
                f'legacy greenhouse source has unexpected triggers: {sorted(triggers)}')
        light_variant = _light_shape(conn)
        reference = _greenhouse_reference_for_shape(
            'legacy', light_variant=light_variant, present_indexes=indexes)
        _compare_greenhouse_objects(
            conn, objects, reference, label='legacy greenhouse source')
        return {'shape': 'legacy', 'user_version': user_version,
                'light_samples_shape': light_variant,
                'objects': len(objects),
                'structural_validation': 'producer_reference_exact'}
    # user_version == 2: either the candidate's legacy-lineage destination or
    # a full current store (initialised by the pinned source itself).
    if tables == GREENHOUSE_MIGRATED_TABLES and 'vent_legacy_reconciliation' in tables:
        allowed_indexes = (GREENHOUSE_LEGACY_MANDATORY_INDEXES
                           | GREENHOUSE_LEGACY_OPTIONAL_INDEXES)
        if not indexes <= allowed_indexes:
            raise SchemaShapeError(
                f'migrated greenhouse source has unexpected indexes: '
                f'{sorted(indexes - allowed_indexes)}')
        missing_indexes = GREENHOUSE_LEGACY_MANDATORY_INDEXES - indexes
        if missing_indexes:
            raise SchemaShapeError(
                f'migrated greenhouse destination is missing indexes: '
                f'{sorted(missing_indexes)}')
        if triggers:
            raise SchemaShapeError(
                f'migrated greenhouse source has unexpected triggers: {sorted(triggers)}')
        if _light_shape(conn) != 'scoped':
            raise SchemaShapeError('migrated greenhouse destination has unscoped light_samples')
        reference = _greenhouse_reference_for_shape(
            'legacy_migrated', light_variant='scoped', present_indexes=indexes)
        _compare_greenhouse_objects(
            conn, objects, reference,
            label='migrated greenhouse destination')
        return {'shape': 'legacy_migrated', 'user_version': 2,
                'light_samples_shape': 'scoped', 'objects': len(objects),
                'structural_validation': 'producer_reference_exact'}
    if tables != GREENHOUSE_EXPECTED_TABLES:
        raise SchemaShapeError(
            'current greenhouse source table set mismatch: '
            f'missing={sorted(GREENHOUSE_EXPECTED_TABLES - tables)} '
            f'extra={sorted(tables - GREENHOUSE_EXPECTED_TABLES)}')
    if indexes != GREENHOUSE_EXPECTED_INDEXES:
        raise SchemaShapeError(
            'current greenhouse source index set mismatch: '
            f'missing={sorted(GREENHOUSE_EXPECTED_INDEXES - indexes)} '
            f'extra={sorted(indexes - GREENHOUSE_EXPECTED_INDEXES)}')
    if triggers != GREENHOUSE_EXPECTED_TRIGGERS:
        raise SchemaShapeError(
            'current greenhouse source trigger set mismatch: '
            f'missing={sorted(GREENHOUSE_EXPECTED_TRIGGERS - triggers)} '
            f'extra={sorted(triggers - GREENHOUSE_EXPECTED_TRIGGERS)}')
    if _light_shape(conn) != 'scoped':
        raise SchemaShapeError('current greenhouse source has unscoped light_samples')
    reference = _greenhouse_reference_for_shape(
        'current', light_variant='scoped', present_indexes=indexes)
    _compare_greenhouse_objects(
        conn, objects, reference, label='current greenhouse store')
    return {'shape': 'current', 'user_version': 2,
            'light_samples_shape': 'scoped', 'objects': len(objects),
            'structural_validation': 'producer_reference_exact'}


def validate_f02_source(conn) -> dict:
    '''Exact F02 source validation through the UNCHANGED accepted validators.

    The accepted F02 validators declare precise schema-error classes
    (``SchemaError``, ``ProvisioningError``, ``ExtensionError``). Those declared
    refusals are translated into the typed CP03 :class:`SchemaShapeError` with
    the original cause preserved (``raise ... from exc``). No other exception is
    reclassified as a schema refusal; anything else propagates unchanged.
    '''
    from iot.f02_b23_validation import validate_boundary
    from iot.f02_database import ProvisioningError
    from iot.f02_registry_extension import validate_extension
    from iot.f02_schema import SchemaError, validate_schema
    from iot.f02_sessions import validate_replay
    from iot.f02c_schema import ExtensionError
    # F02's supported source version is the pinned F02 contract (user_version=2);
    # it is a SOURCE schema version, distinct from the CP03 candidate marker.
    if dg.user_version(conn) != iface.F02_REQUIRED_USER_VERSION:
        raise IncompatibleSchemaVersion(
            f'F02 requires PRAGMA user_version={iface.F02_REQUIRED_USER_VERSION}, '
            f'found {dg.user_version(conn)}')
    deployment = conn.execute('SELECT environment FROM iot_deployment').fetchall()
    if len(deployment) != 1:
        raise SchemaShapeError('deployment profile missing or duplicated')
    environment = deployment[0][0]
    try:
        validate_schema(conn, expected_environment=environment)
        extension = validate_extension(conn)
        boundary = validate_boundary(conn)
        if boundary:
            validate_replay(conn, environment=environment)
        import iot.f02c_schema as f02c_schema
        f02c = f02c_schema.extension_present(conn)
        if f02c:
            f02c_schema.validate_extension(conn)
    except (SchemaError, ProvisioningError, ExtensionError) as exc:
        raise SchemaShapeError(
            f'F02 source exact validation refused: {type(exc).__name__}: {exc}'
        ) from exc
    return {'environment': environment, 'registry_extension': bool(extension),
            'b23_boundary': bool(boundary), 'f02c_extension': bool(f02c)}


def validate_f03_source(conn) -> dict:
    '''Exact F03 ledger validation through the unchanged accepted validator.

    The declared ``F03SchemaError`` is translated into the typed CP03
    :class:`SchemaShapeError` with the original cause preserved. Any other
    exception propagates unchanged (never blanket-classified as schema drift).
    '''
    import iot.f03_schema as f03_schema
    from iot.f03_contracts import F03SchemaError
    try:
        f03_schema.validate(
            conn, expected_schema_version=iface.F03_LEDGER_SCHEMA_VERSION)
    except F03SchemaError as exc:
        raise SchemaShapeError(
            f'F03 source exact validation refused: {type(exc).__name__}: {exc}'
        ) from exc
    return {'schema_version': iface.F03_LEDGER_SCHEMA_VERSION,
            'environment_recorded': True}


def _cp02_reference_objects() -> list[tuple]:
    from scripts.parallel.p5_storage_auth import cp02_fixture_db as fx
    ref = sqlite3.connect(':memory:')
    try:
        for statement in fx.SCHEMA_STATEMENTS:
            ref.execute(statement)
        return _stored_objects(ref)
    finally:
        ref.close()


def validate_cp02_source(conn) -> dict:
    expected = _cp02_reference_objects()
    # Candidate-namespace objects are classified separately by candidate_state;
    # the SOURCE object set must match the lane reference exactly otherwise.
    actual = [o for o in _stored_objects(conn)
              if not str(o[1]).lower().startswith(iface.CANDIDATE_PREFIX)]
    if actual != expected:
        exp_names = {o[1] for o in expected}
        act_names = {o[1] for o in actual}
        if exp_names != act_names:
            raise SchemaShapeError(
                'cp02 fixture object-set mismatch: '
                f'missing={sorted(exp_names - act_names)} '
                f'extra={sorted(act_names - exp_names)}')
        raise SchemaShapeError('cp02 fixture stored DDL differs from the lane reference')
    return {'objects': len(actual)}


def validate_source(conn, source: dict) -> dict:
    family = source['family']
    if family == iface.SCHEMA_GREENHOUSE_STORE:
        return validate_greenhouse_source(conn, user_version=source['user_version'])
    if family == iface.SCHEMA_F02_IOT:
        return validate_f02_source(conn)
    if family == iface.SCHEMA_F03_LEDGER:
        return validate_f03_source(conn)
    if family == iface.SCHEMA_CP02_FIXTURE:
        return validate_cp02_source(conn)
    raise UnknownSchemaError(f'unsupported family {family!r}')


# --------------------------------------------------------------------------- #
# Candidate state inspection (never repairs)
# --------------------------------------------------------------------------- #


def candidate_objects(conn) -> dict:
    rows = conn.execute(
        "SELECT type, name FROM sqlite_master WHERE (name LIKE ? OR tbl_name LIKE ?) "
        "AND name NOT LIKE 'sqlite_autoindex%' ORDER BY type, name",
        (iface.CANDIDATE_PREFIX + '%', iface.CANDIDATE_PREFIX + '%')).fetchall()
    grouped = {'table': [], 'index': [], 'trigger': [], 'view': []}
    for typ, name in rows:
        grouped.setdefault(typ, []).append(name)
    return {k: sorted(v) for k, v in grouped.items()}


def candidate_state(conn, source: dict) -> dict:
    '''Return {'state': absent|complete} or raise; never modifies anything.'''
    family = source['family']
    if family == iface.SCHEMA_GREENHOUSE_STORE:
        if source['user_version'] >= iface.GREENHOUSE_VENT_SCHEMA_VERSION:
            if any(candidate_objects(conn).values()) or 'c03_schema_meta' in dg.table_names(conn):
                raise PartialCandidateStateError(
                    'candidate objects found inside a GreenhouseStore database')
            tables = set(dg.table_names(conn))
            if not {'vent_legacy_reconciliation'} <= tables:
                raise SchemaShapeError(
                    'greenhouse version 2 database lacks the reconciliation ledger')
            return {'state': 'complete', 'marker': 'PRAGMA user_version=2'}
        if any(candidate_objects(conn).values()) or 'c03_schema_meta' in dg.table_names(conn):
            raise PartialCandidateStateError(
                'candidate objects found inside a legacy GreenhouseStore database')
        return {'state': 'absent'}
    tables = set(dg.table_names(conn))
    objects = candidate_objects(conn)
    present = any(objects.values()) or 'c03_schema_meta' in tables
    if not present:
        return {'state': 'absent'}
    if 'c03_schema_meta' not in tables:
        raise PartialCandidateStateError(
            'candidate objects exist but the candidate marker table is missing')
    if 'c03_schema_meta' in tables:
        rows = [tuple(r) for r in conn.execute(
            'SELECT component, version, plan, source_family FROM c03_schema_meta').fetchall()]
        if len(rows) != 1:
            raise PartialCandidateStateError(
                'candidate marker row absent or duplicated')
        component, version, plan, marker_family = rows[0]
        if component != iface.CANDIDATE_COMPONENT:
            raise PartialCandidateStateError(
                'candidate marker declares a foreign component')
        if version != iface.CANDIDATE_VERSION:
            raise IncompatibleSchemaVersion(
                f'candidate marker version {version!r} is not supported '
                f'(supported: {iface.CANDIDATE_VERSION})')
        if plan not in iface.ALL_PLANS or plan == iface.PLAN_GREENHOUSE:
            raise PartialCandidateStateError(
                f'candidate marker declares unknown plan {plan!r}')
        if plan != source['plan'] or marker_family != family:
            raise PartialCandidateStateError(
                f'candidate marker plan {plan!r}/{marker_family!r} does not match '
                f'the identified source {source["plan"]!r}/{family!r}')
        expected_indexes = PLAN_INDEX_NAMES[plan]
        expected_views = PLAN_VIEW_NAMES[plan]
        expected_tables = []
        expected_triggers = list(META_TRIGGER_NAMES)
        # c03_membership_new / c03_membership_legacy must never persist.
        actual_tables = [t for t in objects['table'] if t != 'c03_schema_meta']
        if actual_tables != expected_tables:
            raise PartialCandidateStateError(
                f'candidate state has residual tables {actual_tables!r}')
        if sorted(objects['index']) != sorted(expected_indexes):
            raise PartialCandidateStateError(
                f'candidate index set mismatch: {objects["index"]!r} != '
                f'{sorted(expected_indexes)!r}')
        if sorted(objects['trigger']) != sorted(expected_triggers):
            raise PartialCandidateStateError(
                f'candidate trigger set mismatch: {objects["trigger"]!r}')
        if sorted(objects['view']) != sorted(expected_views):
            raise PartialCandidateStateError(
                f'candidate view set mismatch: {objects["view"]!r} != '
                f'{sorted(expected_views)!r}')
        return {'state': 'complete', 'version': version, 'plan': plan,
                'source_family': marker_family}
    raise PartialCandidateStateError('unreachable candidate state')


def _validate_greenhouse_embedded_objects(conn) -> dict:
    '''Structurally validate the GreenhouseStore objects embedded in an F02 DB.

    The accepted F02 validator (``iot.f02_schema._iot_objects``) selects only
    objects whose name or table starts with ``iot_``; the additive
    ``f02_registry_*`` / ``f02_b23_*`` / ``f02c_*`` validators cover their own
    prefixes. The 46 GreenhouseStore objects embedded in an F02 database are
    therefore NOT covered by any accepted validator. They are structurally
    validated here against the fresh GreenhouseStore producer reference, so a
    dropped or weakened embedded stop-evidence trigger/table is refused.
    '''
    fresh = sv.fresh_greenhouse_reference()
    actual = { (o[0], o[1]): o for o in _stored_objects(conn) }
    embedded = {k: actual[k] for k in fresh if k in actual}
    missing = sorted(k for k in fresh if k not in actual)
    if missing:
        raise SchemaShapeError(
            f'F02 embedded greenhouse objects missing: {missing}')
    sv.compare_objects(
        conn, list(embedded.values()), fresh,
        label='F02 embedded GreenhouseStore objects')
    return {'embedded_greenhouse_objects': len(embedded)}


def _validate_candidate_marker_row(conn, source: dict) -> dict:
    '''Validate the candidate marker row semantics (malformed metadata refused).'''
    rows = conn.execute(
        'SELECT component, version, plan, source_family, source_version, '
        'applied_at_utc FROM c03_schema_meta').fetchall()
    if len(rows) != 1:
        raise PartialCandidateStateError('candidate marker row absent or duplicated')
    component, version, plan, family, source_version, applied_at = tuple(rows[0])
    expected = (iface.CANDIDATE_COMPONENT, iface.CANDIDATE_VERSION,
                source['plan'], source['family'], source['version_label'])
    if (component, version, plan, family, source_version) != expected:
        raise PartialCandidateStateError(
            'candidate marker metadata does not match the identified source: '
            f'{(component, version, plan, family, source_version)!r} != {expected!r}')
    if not isinstance(applied_at, str) or not _UTC_RE.fullmatch(applied_at):
        raise PartialCandidateStateError(
            'candidate marker applied_at_utc is not a valid UTC instant')
    return {'component': component, 'version': version, 'plan': plan,
            'source_family': family, 'source_version': source_version,
            'applied_at_utc': applied_at}


def _validate_candidate_objects_structurally(conn, source: dict) -> dict:
    '''C03-R2: exact structural validation of every candidate object.

    Never name-only. The marker table + immutability triggers are compared to
    the pinned candidate DDL (normalized stored SQL + PRAGMA introspection);
    candidate views are compared verbatim against the pinned candidate SELECT.
    Candidate indexes (CP02) are validated by ``_validate_cp02_destination``
    against the producer-derived CP02 destination reference.
    '''
    family = source['family']
    reference = sv.candidate_marker_reference()
    actual = {(o[0], o[1]): o for o in _stored_objects(conn)}
    marker_keys = set(reference)
    if not marker_keys <= set(actual):
        raise SchemaShapeError(
            f'candidate marker objects missing: {sorted(marker_keys - set(actual))}')
    sv.compare_objects(
        conn, [actual[k] for k in sorted(marker_keys)], reference,
        label='candidate marker and immutability triggers')
    views = []
    if family == iface.SCHEMA_F02_IOT:
        expected_views = list(zip(F02_CANDIDATE_VIEW_NAMES, F02_CANDIDATE_VIEWS))
    elif family == iface.SCHEMA_F03_LEDGER:
        expected_views = list(zip(F03_CANDIDATE_VIEW_NAMES, F03_CANDIDATE_VIEWS))
    else:
        expected_views = []
    for name, sql in expected_views:
        views.append(sv.assert_view_exact(
            conn, name, sql, label='candidate view'))
    return {'marker_table_and_triggers': len(marker_keys), 'views': views}


def _validate_candidate_destination_integrity(conn, *, family: str) -> dict:
    '''Integrity + foreign-key validation on the complete destination.'''
    fk_report = dg.foreign_key_report(conn)
    if not fk_report['clean']:
        raise SchemaShapeError(
            f'destination has foreign key violations: {fk_report["violations"]}')
    integrity = dg.integrity_report(conn)
    if not integrity['ok']:
        raise SchemaShapeError(
            f'destination integrity check failed: {integrity["rows"]}')
    return {'family': family, 'foreign_keys_clean': True,
            'integrity_ok': True}


def validate_candidate_destination(conn, source: dict) -> dict:
    '''Verify a COMPLETE candidate destination; used for idempotent re-invocation.

    C03-R2/C03-R3: the destination is validated in full - accepted source
    validators, exact structural source/history objects, exact structural
    candidate objects, candidate marker metadata, integrity and foreign keys.
    Never object-name-only; never repairs.
    '''
    family = source['family']
    if family == iface.SCHEMA_GREENHOUSE_STORE:
        report = validate_greenhouse_destination(conn)
        _validate_candidate_destination_integrity(conn, family=family)
        return report
    state = candidate_state(conn, source)
    if state['state'] != 'complete':
        raise PartialCandidateStateError('candidate destination is not complete')
    # Exact structural candidate validation (C03-R2) - in addition to source.
    candidate_report = _validate_candidate_objects_structurally(conn, source)
    # Re-verify the source objects through the accepted validators AND the
    # complete expected source/destination schema (C03-R3).
    if family == iface.SCHEMA_F02_IOT:
        report = validate_f02_source(conn)
        report['embedded_greenhouse'] = _validate_greenhouse_embedded_objects(conn)
    elif family == iface.SCHEMA_F03_LEDGER:
        report = validate_f03_source(conn)
    elif family == iface.SCHEMA_CP02_FIXTURE:
        report = _validate_cp02_destination(conn)
    else:
        raise UnknownSchemaError(f'unsupported family {family!r}')
    report['candidate_marker'] = _validate_candidate_marker_row(conn, source)
    report['candidate_object_structure'] = candidate_report
    report['destination_integrity'] = _validate_candidate_destination_integrity(
        conn, family=family)
    report['candidate_state'] = state
    return report


def _validate_cp02_destination(conn) -> dict:
    '''C03-R3: exact complete destination schema for the CP02 fixture.

    The complete expected destination object set is the pinned corrected CP02
    lane fixture source, with ONLY the documented transformation
    (``c02_membership`` rebuilt with the composite crop foreign key and the
    documented constraints), PLUS the five candidate indexes, marker table and
    immutability triggers. Every stored object is compared structurally
    (normalized stored DDL + PRAGMA introspection: columns, NOT NULL, CHECK,
    PK, FK columns/actions, index uniqueness/columns/expressions/predicate) so
    a missing history/audit trigger, a weakened unique index, or a dropped
    anti-reparenting trigger is refused on reopen.
    '''
    source_ref = sv.cp02_source_reference()
    dest_ref = sv.cp02_destination_reference()
    expected = dict(source_ref)
    expected[('table', 'c02_membership')] = dest_ref[('table', 'c02_membership')]
    for key in dest_ref:
        if str(key[1]).startswith(iface.CANDIDATE_PREFIX):
            expected[key] = dest_ref[key]
    actual = _stored_objects(conn)
    sv.compare_objects(conn, actual, expected,
                       label='corrected CP02 destination')
    info = [tuple(r) for r in conn.execute(
        'PRAGMA table_info(c02_membership)').fetchall()]
    names = tuple(r[1] for r in info)
    fks = [tuple(r) for r in conn.execute(
        'PRAGMA foreign_key_list(c02_membership)').fetchall()]
    return {'membership_columns': list(names), 'membership_fk_count': len(fks),
            'destination_objects_compared': len(actual)}


# --------------------------------------------------------------------------- #
# GreenhouseStore migration step (source semantics)
# --------------------------------------------------------------------------- #


def is_windowed_vent_identity(resource_key) -> bool:
    '''Structural copy of the pinned source rule (services/persistence.py).'''
    if not isinstance(resource_key, str) or not resource_key.startswith(
            GREENHOUSE_VENT_PREFIX):
        return False
    try:
        parts = json.loads(resource_key[len(GREENHOUSE_VENT_PREFIX):])
    except Exception:
        return False
    if not isinstance(parts, list) or len(parts) != 3:
        return False
    farm, plot, window = parts
    return (isinstance(farm, str) and bool(farm)
            and isinstance(plot, str) and bool(plot)
            and window in ('a', 'b'))


def plan_greenhouse_reconciliation(conn) -> list[tuple]:
    placeholders = ','.join('?' for _ in GREENHOUSE_NON_TERMINAL_STATES)
    rows = conn.execute(
        f'SELECT operation_id, resource_key FROM vent_simulation_operations '
        f'WHERE status IN ({placeholders}) ORDER BY operation_id',
        GREENHOUSE_NON_TERMINAL_STATES).fetchall()
    return [row[0] for row in rows if not is_windowed_vent_identity(row[1])]


def _apply_greenhouse(conn, source: dict, applied_at_utc: str,
                      fail_at: str | None) -> dict:
    result = {'light_migrated': False, 'reconciliation_seeded': 0}
    shape = _light_shape(conn)
    if shape == 'legacy_unscoped':
        conn.execute(SCOPED_LIGHT_DDL)
        conn.execute(
            "INSERT INTO light_samples_mig (kind,timestamp_utc,farm,plot,payload,created_at) "
            "SELECT kind,timestamp_utc,'','',payload,created_at FROM light_samples")
        if fail_at == 'after_light_copy':
            raise FaultInjectedError('injected failure after light_samples copy')
        conn.execute('DROP TABLE light_samples')
        conn.execute('ALTER TABLE light_samples_mig RENAME TO light_samples')
        if _light_shape(conn) != 'scoped':
            raise SchemaShapeError('scoped light_samples rebuild did not produce the expected shape')
        result['light_migrated'] = True
    if fail_at == 'after_light_migration':
        raise FaultInjectedError('injected failure after light migration')
    if 'vent_legacy_reconciliation' in dg.table_names(conn):
        raise SchemaShapeError('legacy source unexpectedly already has a reconciliation ledger')
    conn.execute(VENT_RECONCILIATION_DDL)
    candidates = plan_greenhouse_reconciliation(conn)
    if fail_at == 'after_reconciliation_copy':
        raise FaultInjectedError('injected failure before reconciliation seeding')
    for operation_id in candidates:
        conn.execute(
            'INSERT INTO vent_legacy_reconciliation (operation_id, blocked_at, reason) '
            'VALUES (?,?,?)',
            (operation_id, applied_at_utc, GREENHOUSE_RECONCILIATION_REASON))
    result['reconciliation_seeded'] = len(candidates)
    if fail_at == 'after_reconciliation':
        raise FaultInjectedError('injected failure after reconciliation seeding')
    if fail_at == 'before_version_stamp':
        raise FaultInjectedError('injected failure before version stamp')
    # The SOURCE'S OWN version marker, stamped strictly last, inside the txn.
    conn.execute(f'PRAGMA user_version={iface.GREENHOUSE_VENT_SCHEMA_VERSION}')
    if fail_at == 'after_version_stamp':
        raise FaultInjectedError('injected failure after version stamp')
    result['version'] = iface.GREENHOUSE_VENT_SCHEMA_VERSION
    return result


# --------------------------------------------------------------------------- #
# Marker-family migration steps
# --------------------------------------------------------------------------- #


def _create_marker(conn, source: dict, applied_at_utc: str) -> None:
    conn.execute(META_TABLE_SQL)
    for trigger in META_TRIGGERS:
        conn.execute(trigger)
    conn.execute(
        'INSERT INTO c03_schema_meta (component, version, plan, source_family, '
        'source_version, applied_at_utc) VALUES (?,?,?,?,?,?)',
        (iface.CANDIDATE_COMPONENT, iface.CANDIDATE_VERSION, source['plan'],
         source['family'], source['version_label'], applied_at_utc))


def _apply_f02(conn, source: dict, applied_at_utc: str,
               fail_at: str | None) -> dict:
    for view in F02_CANDIDATE_VIEWS:
        conn.execute(view)
        if fail_at == 'after_first_view' and view == F02_CANDIDATE_VIEWS[0]:
            raise FaultInjectedError('injected failure after first candidate view')
    if fail_at == 'after_views':
        raise FaultInjectedError('injected failure after candidate views')
    _create_marker(conn, source, applied_at_utc)
    if fail_at == 'after_marker':
        raise FaultInjectedError('injected failure after candidate marker')
    return {'family': 'f02_iot', 'views_created': len(F02_CANDIDATE_VIEWS)}


def _apply_f03(conn, source: dict, applied_at_utc: str,
               fail_at: str | None) -> dict:
    for view in F03_CANDIDATE_VIEWS:
        conn.execute(view)
        if fail_at == 'after_first_view' and view == F03_CANDIDATE_VIEWS[0]:
            raise FaultInjectedError('injected failure after first candidate view')
    if fail_at == 'after_views':
        raise FaultInjectedError('injected failure after candidate views')
    _create_marker(conn, source, applied_at_utc)
    if fail_at == 'after_marker':
        raise FaultInjectedError('injected failure after candidate marker')
    return {'family': 'f03_command_ledger', 'views_created': len(F03_CANDIDATE_VIEWS)}


def _apply_cp02(conn, source: dict, applied_at_utc: str,
                fail_at: str | None) -> dict:
    # 1) Rebuild c02_membership to add the composite crop foreign key.
    #    Rows are copied verbatim; identity is preserved by membership_id.
    conn.execute('ALTER TABLE c02_membership RENAME TO c03_membership_legacy')
    conn.execute(CP02_MEMBERSHIP_REBUILD_DDL)
    conn.execute(
        'INSERT INTO c02_membership (membership_id, user_id, tenant_id, farm_id, '
        'plot_id, crop_session_id, role, status, updated_tick) '
        'SELECT membership_id, user_id, tenant_id, farm_id, plot_id, '
        'crop_session_id, role, status, updated_tick FROM c03_membership_legacy')
    if fail_at == 'after_membership_copy':
        raise FaultInjectedError('injected failure after membership row copy')
    conn.execute('DROP TABLE c03_membership_legacy')
    if fail_at == 'after_membership_rebuild':
        raise FaultInjectedError('injected failure after membership rebuild')
    # 2) Partial unique indexes (active identity uniqueness at scope level).
    conn.execute(CP02_CANDIDATE_INDEXES[0])
    conn.execute(CP02_CANDIDATE_INDEXES[1])
    if fail_at == 'after_unique_indexes':
        raise FaultInjectedError('injected failure after partial unique indexes')
    # 3) Query-scope indexes.
    conn.execute(CP02_CANDIDATE_INDEXES[2])
    conn.execute(CP02_CANDIDATE_INDEXES[3])
    conn.execute(CP02_CANDIDATE_INDEXES[4])
    if fail_at == 'after_scope_indexes':
        raise FaultInjectedError('injected failure after scope indexes')
    # 4) Candidate marker last.
    _create_marker(conn, source, applied_at_utc)
    if fail_at == 'after_marker':
        raise FaultInjectedError('injected failure after candidate marker')
    return {'family': 'cp02_candidate_fixture',
            'membership_rebuilt': True,
            'indexes_created': len(CP02_CANDIDATE_INDEXES)}


_APPLIERS = {
    iface.PLAN_GREENHOUSE: _apply_greenhouse,
    iface.PLAN_F02_IOT: _apply_f02,
    iface.PLAN_F03_LEDGER: _apply_f03,
    iface.PLAN_CP02_FIXTURE: _apply_cp02,
}

#: Named fault injection points per plan (documented, used by rollback tests).
FAULT_POINTS = {
    iface.PLAN_GREENHOUSE: ('after_light_copy', 'after_light_migration',
                            'after_reconciliation_copy', 'after_reconciliation',
                            'before_version_stamp', 'after_version_stamp'),
    iface.PLAN_F02_IOT: ('after_first_view', 'after_views', 'after_marker'),
    iface.PLAN_F03_LEDGER: ('after_first_view', 'after_views', 'after_marker'),
    iface.PLAN_CP02_FIXTURE: ('after_membership_copy', 'after_membership_rebuild',
                              'after_unique_indexes', 'after_scope_indexes',
                              'after_marker'),
}


# --------------------------------------------------------------------------- #
# The single-transaction engine
# --------------------------------------------------------------------------- #


def describe(conn) -> dict:
    '''Read-only identification + state description; opens nothing, writes nothing.

    C03-R3: classification and destination validation run inside ONE coherent
    read snapshot (a deferred transaction when the connection is idle), so a
    concurrent writer cannot change the state between the classification and
    the validation.
    '''
    owns_snapshot = not conn.in_transaction
    if owns_snapshot:
        conn.execute('BEGIN')
    try:
        source = identify_source(conn)
        state = candidate_state(conn, source)
        validation = (validate_candidate_destination(conn, source)
                      if state['state'] == 'complete'
                      else validate_source(conn, source))
        if owns_snapshot:
            conn.execute('COMMIT')
        return {
            'source': source,
            'source_validation': validation,
            'candidate_state': state,
            'migration_needed': state['state'] == 'absent',
            'fault_points': list(FAULT_POINTS[source['plan']]),
        }
    except BaseException:
        if owns_snapshot and conn.in_transaction:
            conn.execute('ROLLBACK')
        raise


def _reopen_complete_destination(conn, source: dict, state: dict, *,
                                 concurrent: bool = False) -> dict:
    '''Classify AND fully validate a complete destination in ONE snapshot.

    C03-R3: the transaction is not committed or released before the required
    destination checks complete. When the caller already owns a write
    transaction the checks run under that lock and the caller commits; when
    the connection is idle a coherent deferred read snapshot is used.
    '''
    destination = validate_candidate_destination(conn, source)
    record = {
        'outcome': 'already_applied',
        'source': source,
        'candidate_state': state,
        'destination_validation': destination,
        'wrote': False,
        'version_after': (iface.GREENHOUSE_VENT_SCHEMA_VERSION
                          if source['family'] == iface.SCHEMA_GREENHOUSE_STORE
                          else source['user_version']),
        'conservation_gate': 'not_applicable_no_write',
    }
    if concurrent:
        record['concurrent_migration_observed'] = True
    return record


def migrate(conn, *, applied_at_utc: str = iface.DEFAULT_APPLIED_AT_UTC,
            fail_at: str | None = None,
            verify_conservation: bool = True) -> dict:
    '''Apply the candidate plan in ONE BEGIN IMMEDIATE transaction.

    C03-R1: conservation is a MANDATORY pre-commit gate. Inside the single
    owned write transaction the engine takes the BEFORE snapshot, applies the
    migration, validates the destination structurally, takes the authoritative
    AFTER snapshot, and runs semantic conservation - ALL BEFORE COMMIT. Any
    conservation problem raises the typed :class:`ConservationError` and rolls
    the complete transaction back; an unexpected exception from the verifier
    also rolls back and propagates. No caller flag can disable the gate.

    Returns a structured record. Raises a typed Cp03StorageError for unknown/
    incompatible/partial states, and re-raises any other failure after rolling
    the whole transaction back. Never commits partially, never repairs.
    '''
    if not isinstance(conn, sqlite3.Connection):
        raise SchemaShapeError('SQLite connection required')
    if conn.in_transaction:
        raise SchemaShapeError('migration requires transaction ownership of a clean connection')
    if not isinstance(applied_at_utc, str) or not _UTC_RE.fullmatch(applied_at_utc):
        raise SchemaShapeError('applied_at_utc must be an explicit UTC instant')
    if verify_conservation is not True:
        raise SchemaShapeError(
            'conservation is a mandatory pre-commit gate; '
            'verify_conservation cannot be disabled')
    require_strict_connection(conn)

    # ---- Pre-flight: zero writes, coherent read snapshot. ---------------- #
    source = identify_source(conn)
    if fail_at is not None and fail_at not in FAULT_POINTS[source['plan']]:
        raise SchemaShapeError(
            f'unknown fault point {fail_at!r} for plan {source["plan"]!r}')
    # Candidate state classification FIRST: a complete destination is an
    # idempotent no-op; any partial/foreign/future state is refused here.
    state = candidate_state(conn, source)
    if state['state'] == 'complete':
        conn.execute('BEGIN')
        try:
            locked_source = identify_source(conn)
            locked_state = candidate_state(conn, locked_source)
            if locked_source != source or locked_state != state:
                raise SchemaShapeError(
                    'source/destination state changed while classifying reopen')
            record = _reopen_complete_destination(conn, locked_source, locked_state)
            conn.execute('COMMIT')
            return record
        except BaseException:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise
    validation = validate_source(conn, source)

    conn.execute('BEGIN IMMEDIATE')
    try:
        # ---- Re-verify under the write lock (competing writer/migrator). -- #
        # A competing migrator may have completed THIS plan while we waited for
        # the write lock. For a marker family the source identity is unchanged
        # by its own migration; for greenhouse the migration advances the
        # source's own version marker, so re-identification observes a
        # different version of the SAME plan. A completed destination of the
        # same plan is therefore validated IN FULL under this lock and then
        # reported as already_applied rather than mistaken for substitution.
        locked_source = identify_source(conn)
        if locked_source['plan'] == source['plan']:
            locked_state = candidate_state(conn, locked_source)
            if locked_state['state'] == 'complete':
                record = _reopen_complete_destination(
                    conn, locked_source, locked_state, concurrent=True)
                conn.execute('COMMIT')
                return record
        if locked_source != source:
            raise SchemaShapeError('source identity changed while acquiring the write lock')
        locked_state = candidate_state(conn, locked_source)
        # ---- Exact re-validation of the source under the lock. ----------- #
        validate_source(conn, locked_source)
        # ---- The BEFORE snapshot is taken UNDER the write lock so any
        # committed competing write is part of the conserved baseline.
        before = _snapshot(conn)
        applier = _APPLIERS[locked_source['plan']]
        plan_result = applier(conn, locked_source, applied_at_utc, fail_at)
        # ---- Destination structural validation inside the transaction. --- #
        version_after = source['user_version']
        if locked_source['family'] == iface.SCHEMA_GREENHOUSE_STORE:
            version_after = dg.user_version(conn)
            if version_after != iface.GREENHOUSE_VENT_SCHEMA_VERSION:
                raise SchemaShapeError('version marker was not advanced to the source version')
            destination = validate_greenhouse_destination(conn)
        else:
            destination = validate_candidate_destination(conn, locked_source)
        fk_report = dg.foreign_key_report(conn)
        if not fk_report['clean']:
            raise SchemaShapeError(
                f'destination has foreign key violations: {fk_report["violations"]}')
        integrity = dg.integrity_report(conn)
        if not integrity['ok']:
            raise SchemaShapeError(f'destination integrity check failed: {integrity["rows"]}')
        # ---- C03-R1: authoritative AFTER snapshot + semantic conservation
        # BEFORE COMMIT, under the same owned write lock (no competing writer
        # can alter the snapshot between validation and COMMIT). ----------- #
        after = _snapshot(conn)
        from scripts.parallel.p5_storage_auth import cp03_conservation as conservation_mod
        conservation = conservation_mod.verify_migration(
            before, after, source=locked_source, plan_result=plan_result,
            applied_at_utc=applied_at_utc)
        conservation['passed'] = conservation.get('problems') == []
        if not conservation['passed']:
            raise ConservationError(
                'pre-commit conservation gate failed: '
                f'{conservation.get("problems")}')
        conn.execute('COMMIT')
    except BaseException:
        if conn.in_transaction:
            conn.execute('ROLLBACK')
        raise
    return {
        'outcome': 'migrated',
        'source': source,
        'source_validation': validation,
        'destination_validation': destination,
        'plan_result': plan_result,
        'candidate_state_after': candidate_state(conn, identify_source(conn)),
        'version_after': version_after,
        'conservation': conservation,
        'conservation_gate': 'pre_commit_enforced',
        'wrote': True,
    }


def validate_greenhouse_destination(conn) -> dict:
    '''Validate a completed GreenhouseStore migration destination (exact).'''
    if dg.user_version(conn) != iface.GREENHOUSE_VENT_SCHEMA_VERSION:
        raise SchemaShapeError('greenhouse destination is not at the source version 2')
    report = validate_greenhouse_source(conn, user_version=dg.user_version(conn))
    if report['shape'] not in ('legacy_migrated', 'current'):
        raise SchemaShapeError(
            f'greenhouse destination shape {report["shape"]!r} is not a completed state')
    rows = conn.execute(
        'SELECT operation_id, blocked_at, reason FROM vent_legacy_reconciliation '
        'ORDER BY operation_id').fetchall()
    for operation_id, blocked_at, reason in rows:
        if not isinstance(operation_id, str) or not operation_id:
            raise SchemaShapeError('invalid reconciliation operation identity')
        if not isinstance(blocked_at, str) or not _UTC_RE.fullmatch(blocked_at):
            raise SchemaShapeError('invalid reconciliation blocked_at instant')
        if reason != GREENHOUSE_RECONCILIATION_REASON:
            raise SchemaShapeError('unexpected reconciliation reason text')
    expected = set(plan_greenhouse_reconciliation(conn))
    if set(r[0] for r in rows) != expected:
        raise SchemaShapeError(
            'reconciliation ledger does not match the blocked legacy operation set')
    fk_report = dg.foreign_key_report(conn)
    if not fk_report['clean']:
        raise SchemaShapeError(
            f'greenhouse destination has foreign key violations: {fk_report["violations"]}')
    integrity = dg.integrity_report(conn)
    if not integrity['ok']:
        raise SchemaShapeError(
            f'greenhouse destination integrity check failed: {integrity["rows"]}')
    return {'shape': report['shape'], 'reconciliation_rows': len(rows),
            'structural_validation': report.get('structural_validation'),
            'foreign_keys_clean': True, 'integrity_ok': True}


def _json_value(value):
    if isinstance(value, (bytes, bytearray)):
        return {'__bytes_hex__': bytes(value).hex()}
    if isinstance(value, float):
        return {'__float_repr__': repr(value)}
    return value


def _snapshot(conn) -> dict:
    '''Logical state snapshot used for before/after conservation.

    Carries canonical logical digests, object identity, per-table columns and
    JSON-encoded raw rows so conservation can compare identity, relationships
    and transformed fields - not counts alone.
    '''
    tables = dg.table_names(conn)
    columns = {t: dg.columns_of(conn, t) for t in tables}
    raw_rows = {}
    for table in tables:
        cols = columns[table]
        collist = ', '.join(f'"{c}"' for c in cols)
        rows = conn.execute(f'SELECT {collist} FROM "{table}"').fetchall()
        raw_rows[table] = sorted(
            ([_json_value(v) for v in row] for row in rows),
            key=lambda r: json.dumps(r, sort_keys=True, ensure_ascii=True,
                                     separators=(',', ':')))
    return {
        'user_version': dg.user_version(conn),
        'schema_identity': dg.schema_identity(conn),
        'schema_objects': dg.schema_objects(conn),
        'tables': tables,
        'columns': columns,
        'rows': raw_rows,
        'row_counts': dg.row_counts(conn, tables=tables),
        'logical': dg.logical_state(conn, tables=tables),
        'integrity': dg.integrity_report(conn),
        'foreign_keys': dg.foreign_key_report(conn),
    }


def snapshot_state(conn) -> dict:
    '''Public read-only snapshot entry point (used by direct before/after checks).'''
    return _snapshot(conn)


__all__ = [
    'META_TABLE_SQL', 'META_TRIGGERS', 'META_TRIGGER_NAMES',
    'GREENHOUSE_EXPECTED_TABLES', 'GREENHOUSE_EXPECTED_INDEXES',
    'GREENHOUSE_LEGACY_TABLES', 'GREENHOUSE_NON_TERMINAL_STATES',
    'GREENHOUSE_RECONCILIATION_REASON', 'SCOPED_LIGHT_COLUMNS',
    'F02_CANDIDATE_VIEWS', 'F02_CANDIDATE_VIEW_NAMES', 'F03_CANDIDATE_VIEWS',
    'F03_CANDIDATE_VIEW_NAMES', 'GREENHOUSE_EXPECTED_TRIGGERS',
    'GREENHOUSE_MIGRATED_TABLES', 'LEGACY_LIGHT_COLUMNS',
    'CP02_MEMBERSHIP_REBUILD_DDL',
    'CP02_MEMBERSHIP_COLUMNS', 'CP02_CANDIDATE_INDEXES', 'CP02_CANDIDATE_INDEX_NAMES',
    'CP02_UNIQUE_INDEX_NAMES', 'PLAN_INDEX_NAMES', 'PLAN_VIEW_NAMES', 'FAULT_POINTS',
    'identify_source', 'require_strict_connection', 'validate_greenhouse_source',
    'validate_f02_source', 'validate_f03_source', 'validate_cp02_source',
    'validate_source', 'candidate_objects', 'candidate_state',
    'validate_candidate_destination', 'validate_greenhouse_destination',
    'is_windowed_vent_identity', 'plan_greenhouse_reconciliation',
    'describe', 'migrate', 'snapshot_state',
]
