'''CP04 backup/restore/history/audit candidate leaf vocabulary (isolated lane).

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` / NOT a production backup or
restore policy / NOT a production authentication change / NOT a shared API
implementation. Everything here belongs to the P5 G01 lane package
``scripts/parallel/p5_storage_auth``; nothing is imported by ``api/``,
``services/`` or ``iot/``.

This module holds ONLY constants, schema-identity labels, policy strings and
the typed refusal classes used by the CP04 WAL-consistent backup candidate,
manifest contract, safe isolated restore, revocation/restore trust
conservation, and history/audit/pagination controls. It opens no path and
touches no database.
'''
from __future__ import annotations

CLASSIFICATION = 'PROPOSED_BOUNDED_CANDIDATE'
NOT_PRODUCTION_AUTHENTICATION = True
NOT_SHARED_API_IMPLEMENTATION = True
NOT_PRODUCTION_MIGRATION = True
NOT_PRODUCTION_BACKUP_RESTORE_POLICY = True
NOT_LANE_ACCEPTANCE = True
INTERFACE_VERSION = 'p5-cp04-interface/0.1.0'

#: Backup manifest contract identity.
MANIFEST_SCHEMA = 'p5-cp04-backup-manifest/v1'
MANIFEST_FILENAME = 'backup-manifest.json'
ARTIFACT_FILENAME = 'backup.sqlite3'
RESTORE_ARTIFACT_FILENAME = 'restored.sqlite3'
BACKUP_AUTHORITY_RECORD_SCHEMA = 'p5-cp04-authority-reconciliation/v1'

#: Disposable private /tmp subject roots only (never owner databases).
BACKUP_ROOT_PREFIX = 'p5-cp04-backup-'
RESTORE_ROOT_PREFIX = 'p5-cp04-restore-'
ADMISSIBLE_TMP_ROOT_PREFIX = 'p5-'

#: Explicit policy strings (mirrored in the CP04 docs).
WAL_BACKUP_POLICY = 'sqlite_online_backup_from_pinned_read_snapshot_no_checkpoint_forced'
SNAPSHOT_LINEARIZATION_POLICY = 'first_read_of_reader_transaction_committed_rows_before_included'
RESTORE_POLICY = 'newly_allocated_private_target_verify_then_expose_never_overwrite_live'
RESTORE_REFUSAL_POLICY = 'fail_closed_typed_refusal_no_partial_accepted_target'
MANIFEST_TRUST_POLICY = 'checksum_verifies_integrity_against_trusted_expected_value_not_owner_authorization'
AUTHORITY_ACTIVATION_POLICY = 'fail_closed_pending_authoritative_reconciliation_no_silent_resurrection'
HISTORY_POLICY = 'immutable_uid_scoped_provenance_history_paginated_and_revalidated'
PAGINATION_POLICY = 'untrusted_bounded_limit_offset_bound_to_resolved_scope_no_snapshot_export_claim'
FIXTURE_ONLY_AUTHORITY_POLICY = 'bounded_fixture_reconciliation_demonstration_no_production_protocol'

#: Required external authority policy decisions kept pending (A6 / owner).
PENDING_POLICY_DECISIONS = (
    'A6-D09 backup strategy / RPO / RTO (owner + Central policy, not invented here)',
    'A6-D10 production migration maintenance window',
    'A6-D03/D04 production human principal provider (authentication seam)',
)
A6_INT_01_STATUS = 'OPEN_BLOCKING_APPLICABLE_REUSE'
B23_SPECIFIC_NEGATIVE_CAUSE = 'NOT_ESTABLISHED'

#: Fixed synthetic UTC instant used when a caller does not supply one. The
#: candidate never reads the wall clock for manifest identity.
DEFAULT_SNAPSHOT_UTC = '2026-12-14T00:00:00Z'

#: Source families (same identities as the CP03 candidate).
SUPPORTED_FAMILIES = (
    'greenhouse_store',
    'f02_iot',
    'f03_command_ledger',
    'cp02_candidate_fixture',
)

#: Protected historical / audit / provenance tables per family. Their digests
#: are recorded separately in the backup manifest as ``history_digests``.
FAMILY_HISTORY_TABLES = {
    'greenhouse_store': (
        'vent_simulation_events', 'pump_simulation_events', 'irrigation_events',
        'vent_legacy_reconciliation',
    ),
    'f02_iot': (
        'iot_registry_audit', 'f02_registry_audit_payload', 'iot_binding_revision',
        'iot_session', 'iot_event',
    ),
    'f03_command_ledger': (
        'f03_command_ledger', 'f03_dispatch_attempt', 'f03_operation_inbox',
    ),
    'cp02_candidate_fixture': (
        'c02_record_history', 'c02_auth_audit',
    ),
}

#: CP02 candidate authority tables (present only in the cp02 fixture family).
CP02_AUTHORITY_TABLES = ('c02_membership', 'c02_device_grant', 'c02_auth_session')

#: Restore activation states (bounded fixture vocabulary; never production).
ACTIVATION_NOT_APPLICABLE = 'NOT_APPLICABLE_NO_CP02_AUTHORITY_TABLES'
ACTIVATION_PENDING = 'PENDING_AUTHORITATIVE_RECONCILIATION'
ACTIVATION_VERIFIED_EQUALS_CURRENT = 'ACTIVE_RESTORED_AUTHORITY_EQUALS_CURRENT_FIXTURE'
ACTIVATION_VERIFIED_RECONCILED = 'ACTIVE_AFTER_VERIFIED_BOUNDED_RECONCILIATION'
ACTIVATION_REFUSED_MISSING_EVIDENCE = 'REFUSED_MISSING_RECONCILIATION_EVIDENCE'
ACTIVATION_REFUSED_EVIDENCE = 'REFUSED_CONTRADICTORY_OR_INCOMPLETE_EVIDENCE'

#: Authority reconciliation record field vocabulary (strict).
RECONCILIATION_REQUIRED_FIELDS = frozenset({
    'record_schema', 'restored_authority_digest', 'current_authority_digest',
    'evidence_source', 'fixture_only', 'outcome',
})
RECONCILIATION_ALLOWED_OUTCOMES = ('restored_equals_current', 'reconciled_current_authority_applied')

#: Manifest field vocabulary (strict; unknown or missing keys are refused).
MANIFEST_REQUIRED_FIELDS = frozenset({
    'manifest_schema', 'classification', 'not_production_backup_policy',
    'backup_id', 'source_family', 'source_schema_identity', 'candidate_state',
    'snapshot_at_utc', 'snapshot_linearization', 'tables', 'logical_digest',
    'history_digests', 'authority_state', 'artifact', 'runtime', 'integrity',
    'foreign_keys', 'trust_assumptions',
})

_HEX = frozenset('0123456789abcdef')


class Cp04BackupError(RuntimeError):
    '''Base class for bounded CP04 backup/restore/history refusals.'''


class BackupSourceError(Cp04BackupError):
    '''The backup source is not an admissible private disposable subject.'''


class BackupIntegrityError(Cp04BackupError):
    '''Integrity / foreign-key / checksum failure of a backup artifact.'''


class BackupManifestError(Cp04BackupError):
    '''The backup manifest is missing, malformed or inconsistent.'''


class RestoreTargetError(Cp04BackupError):
    '''The restore target is not a newly allocated isolated private target.'''


class RestoreRefusedError(Cp04BackupError):
    '''A restored artifact failed verification and was not exposed.'''


class RestoreInterruptedError(Cp04BackupError):
    '''Restore was interrupted; no accepted partial target remains.'''


class AuthorityActivationError(Cp04BackupError):
    '''Restored authority may not be activated without verified reconciliation.'''


def is_digest(value: object) -> bool:
    '''True for a lowercase hex sha256 string (64 hex characters).'''
    return (isinstance(value, str) and len(value) == 64
            and all(ch in _HEX for ch in value))


__all__ = [
    'CLASSIFICATION', 'NOT_PRODUCTION_AUTHENTICATION', 'NOT_SHARED_API_IMPLEMENTATION',
    'NOT_PRODUCTION_MIGRATION', 'NOT_PRODUCTION_BACKUP_RESTORE_POLICY',
    'NOT_LANE_ACCEPTANCE', 'INTERFACE_VERSION', 'MANIFEST_SCHEMA',
    'MANIFEST_FILENAME', 'ARTIFACT_FILENAME', 'RESTORE_ARTIFACT_FILENAME',
    'BACKUP_AUTHORITY_RECORD_SCHEMA', 'BACKUP_ROOT_PREFIX', 'RESTORE_ROOT_PREFIX',
    'ADMISSIBLE_TMP_ROOT_PREFIX', 'WAL_BACKUP_POLICY',
    'SNAPSHOT_LINEARIZATION_POLICY', 'RESTORE_POLICY', 'RESTORE_REFUSAL_POLICY',
    'MANIFEST_TRUST_POLICY', 'AUTHORITY_ACTIVATION_POLICY', 'HISTORY_POLICY',
    'PAGINATION_POLICY', 'FIXTURE_ONLY_AUTHORITY_POLICY',
    'PENDING_POLICY_DECISIONS', 'A6_INT_01_STATUS',
    'B23_SPECIFIC_NEGATIVE_CAUSE', 'DEFAULT_SNAPSHOT_UTC', 'SUPPORTED_FAMILIES',
    'FAMILY_HISTORY_TABLES', 'CP02_AUTHORITY_TABLES',
    'ACTIVATION_NOT_APPLICABLE', 'ACTIVATION_PENDING',
    'ACTIVATION_VERIFIED_EQUALS_CURRENT', 'ACTIVATION_VERIFIED_RECONCILED',
    'ACTIVATION_REFUSED_MISSING_EVIDENCE', 'ACTIVATION_REFUSED_EVIDENCE',
    'RECONCILIATION_REQUIRED_FIELDS', 'RECONCILIATION_ALLOWED_OUTCOMES',
    'MANIFEST_REQUIRED_FIELDS', 'Cp04BackupError', 'BackupSourceError',
    'BackupIntegrityError', 'BackupManifestError', 'RestoreTargetError',
    'RestoreRefusedError', 'RestoreInterruptedError', 'AuthorityActivationError',
    'is_digest',
]
