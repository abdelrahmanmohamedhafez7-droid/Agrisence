'''CP03 storage/migration candidate leaf vocabulary (isolated synthetic lane).

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` / NOT production migration /
NOT a shared API implementation. Everything here belongs to the P5 G01 lane
package ``scripts/parallel/p5_storage_auth``; nothing is imported by
``api/``, ``services/`` or ``iot/``.

This module holds ONLY constants, source-schema identities and the typed
refusal classes used by the CP03 storage-constraint and versioned-migration
candidate. It opens no path and touches no database.

Source schema identities (verified by Directive 03 §11 against the pinned
source blobs; see ``CP03_SOURCE_SCHEMA_INVENTORY.md``):

  * ``greenhouse_store``: ``services/persistence.py`` GreenhouseStore SQLite
    store, versioned by ``PRAGMA user_version``
    (``VENT_SCHEMA_VERSION = 2``; 0/1 = pre-dual-window legacy, 2 = current).
  * ``f02_iot``: ``iot/f02_schema.py`` exact v1 IoT schema
    (``iot_schema_meta`` component ``f02_iot`` version 1; requires
    ``PRAGMA user_version = 2``), with optional additive extensions
    ``registry_extension/1`` (``f02_registry_ext_meta``),
    ``b23_boundary/1`` (``f02_b23_meta``) and ``f02c_projection/4``
    (``f02c_projection_meta``).
  * ``f03_command_ledger``: ``iot/f03_schema.py`` exact command ledger,
    ``iot.f03_contracts.SCHEMA_VERSION`` = 9.
  * ``cp02_candidate_fixture``: the corrected CP02 lane fixture
    (``cp02_fixture_db.SCHEMA_STATEMENTS``, interface
    ``p5-cp02-interface/0.1.1``). This is a lane-candidate source, NOT an
    accepted production schema.

The candidate never overwrites those schema-version identifiers. It writes
its own namespace (``c03_schema_meta`` plus ``c03_*`` candidate views and
indexes) and records the source identity it observed in its own marker row.
'''
from __future__ import annotations

CLASSIFICATION = 'PROPOSED_BOUNDED_CANDIDATE'
NOT_PRODUCTION_AUTHENTICATION = True
NOT_SHARED_API_IMPLEMENTATION = True
NOT_PRODUCTION_MIGRATION = True
NOT_LANE_ACCEPTANCE = True
INTERFACE_VERSION = 'p5-cp03-interface/0.1.1'

#: Candidate namespace / marker identities.
CANDIDATE_COMPONENT = 'p5_cp03_storage_candidate'
CANDIDATE_VERSION = 1
META_TABLE = 'c03_schema_meta'

#: Explicit candidate policies (also mirrored in CP03 docs).
MIGRATION_POLICY = 'versioned_forward_additive_single_transaction_marker'
TRANSACTION_POLICY = 'begin_immediate_single_transaction_rollback_on_failure'
FAILURE_POLICY = 'fail_closed_no_destructive_repair_no_silent_fixup'
SUBJECT_POLICY = 'disposable_private_tmp_subjects_only_no_owner_database'
CONSTRAINT_POLICY = 'database_enforced_constraints_never_python_prevalidation_only'
LEGACY_POLICY = 'legacy_rows_preserved_blocked_pending_explicit_reconciliation'
IDENTITY_POLICY = 'source_row_identities_and_relationships_preserved_exactly'

#: Directive 04 correction policies (C03-R1 / C03-R2 / C03-R3).
#: Conservation is a MANDATORY pre-commit gate: the AFTER snapshot, semantic
#: conservation, and the commit happen under the same owned write
#: transaction; no caller flag can bypass it.
CONSERVATION_GATE_POLICY = 'mandatory_precommit_gate_rollback_on_failure_no_bypass'
#: Destination validation is exact structural validation against
#: producer-derived references (never object-name-only).
DESTINATION_VALIDATION_POLICY = 'producer_reference_structural_exact_never_name_only'
#: Reopen validation re-verifies the complete expected destination schema,
#: immutable history/audit protections, integrity and foreign keys.
REOPEN_VALIDATION_POLICY = 'complete_destination_schema_history_protections_integrity_fk'

#: Source schema identities (family, supported version(s), marker label).
SCHEMA_GREENHOUSE_STORE = 'greenhouse_store'
SCHEMA_F02_IOT = 'f02_iot'
SCHEMA_F03_LEDGER = 'f03_command_ledger'
SCHEMA_CP02_FIXTURE = 'cp02_candidate_fixture'

#: GreenhouseStore vent schema (``PRAGMA user_version``), source: services.persistence.
GREENHOUSE_VENT_SCHEMA_VERSION = 2
GREENHOUSE_LEGACY_VERSIONS = (0, 1)

#: F02 IoT v1 + optional additive extensions, source: iot.f02_schema / registry ext / b23 / f02c.
F02_IOT_SCHEMA_VERSION = 1
F02_REQUIRED_USER_VERSION = 2
F02_EXT_REGISTRY = ('registry_extension', 1)
F02_EXT_B23 = ('b23_boundary', 1)
F02_EXT_F02C = ('f02c_projection', 4)

#: F03 command ledger version, source: iot.f03_contracts.SCHEMA_VERSION.
F03_LEDGER_SCHEMA_VERSION = 9

#: Candidate CP02 fixture schema label (lane candidate, not accepted production).
CP02_FIXTURE_SCHEMA_VERSION = 1

#: Plan identifiers (one per supported source family).
PLAN_GREENHOUSE = 'greenhouse_vent_v2'
PLAN_F02_IOT = 'f02_iot_v1_candidate'
PLAN_F03_LEDGER = 'f03_command_ledger_v9_candidate'
PLAN_CP02_FIXTURE = 'cp02_fixture_candidate'

ALL_PLANS = (PLAN_GREENHOUSE, PLAN_F02_IOT, PLAN_F03_LEDGER, PLAN_CP02_FIXTURE)

#: Fixed synthetic UTC instant used when a caller does not supply one. The
#: candidate never reads the wall clock: deterministic output requires an
#: explicit instant, and this constant is the documented default.
DEFAULT_APPLIED_AT_UTC = '2026-12-14T00:00:00Z'

#: Candidate-only object name prefixes (never collide with source prefixes).
CANDIDATE_PREFIX = 'c03_'


class Cp03StorageError(RuntimeError):
    '''Base class for bounded CP03 storage/migration refusals.'''


class UnknownSchemaError(Cp03StorageError):
    '''The subject is not any supported source schema (no migration invented).'''


class IncompatibleSchemaVersion(Cp03StorageError):
    '''The subject declares a schema version this candidate cannot migrate.'''


class SchemaShapeError(Cp03StorageError):
    '''Exact structural validation of the source or destination failed.'''


class PartialCandidateStateError(Cp03StorageError):
    '''Candidate objects exist but are partial, malformed or for another plan.'''


class FaultInjectedError(Cp03StorageError):
    '''A synthetic fault injected at a named migration point (tests only).'''


class SubjectError(Cp03StorageError):
    '''The disposable subject path/identity is not acceptable.'''


class ConservationError(Cp03StorageError):
    '''Before/after logical conservation verification failed.'''


class ApplicationRefused(Cp03StorageError):
    '''An application-level authorization refusal, wrapped for controls.'''


__all__ = [
    'CLASSIFICATION', 'NOT_PRODUCTION_AUTHENTICATION', 'NOT_SHARED_API_IMPLEMENTATION',
    'NOT_PRODUCTION_MIGRATION', 'NOT_LANE_ACCEPTANCE', 'INTERFACE_VERSION',
    'CANDIDATE_COMPONENT', 'CANDIDATE_VERSION', 'META_TABLE', 'CANDIDATE_PREFIX',
    'MIGRATION_POLICY', 'TRANSACTION_POLICY', 'FAILURE_POLICY', 'SUBJECT_POLICY',
    'CONSTRAINT_POLICY', 'LEGACY_POLICY', 'IDENTITY_POLICY',
    'CONSERVATION_GATE_POLICY', 'DESTINATION_VALIDATION_POLICY',
    'REOPEN_VALIDATION_POLICY',
    'SCHEMA_GREENHOUSE_STORE', 'SCHEMA_F02_IOT', 'SCHEMA_F03_LEDGER',
    'SCHEMA_CP02_FIXTURE', 'GREENHOUSE_VENT_SCHEMA_VERSION',
    'GREENHOUSE_LEGACY_VERSIONS', 'F02_IOT_SCHEMA_VERSION',
    'F02_REQUIRED_USER_VERSION', 'F02_EXT_REGISTRY', 'F02_EXT_B23', 'F02_EXT_F02C',
    'F03_LEDGER_SCHEMA_VERSION', 'CP02_FIXTURE_SCHEMA_VERSION',
    'PLAN_GREENHOUSE', 'PLAN_F02_IOT', 'PLAN_F03_LEDGER', 'PLAN_CP02_FIXTURE',
    'ALL_PLANS', 'DEFAULT_APPLIED_AT_UTC',
    'Cp03StorageError', 'UnknownSchemaError', 'IncompatibleSchemaVersion',
    'SchemaShapeError', 'PartialCandidateStateError', 'FaultInjectedError',
    'SubjectError', 'ConservationError', 'ApplicationRefused',
]
