'''CP04 safe isolated restore + authority activation candidate (synthetic lane).

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` /
``NOT_PRODUCTION_BACKUP_RESTORE_POLICY`` / ``NOT_SHARED_API_IMPLEMENTATION``.

A restore allocates a BRAND-NEW private disposable target (``p5-cp04-restore-*``
under the OS temp dir) - it never overwrites a live or existing owner database
and refuses symlink/hardlink/path substitutions and unexpected existing targets.

Restore sequence (fail-closed, expose only after ALL checks pass):

  1. validate the backup root + manifest + artifact identity;
  2. verify artifact byte count and SHA256 BEFORE use;
  3. copy bytes into a newly allocated private target (exclusive create);
  4. verify integrity and foreign keys;
  5. verify exact source schema/version identity against the manifest;
  6. verify immutable history/audit protections;
  7. verify the complete candidate/source schema through the accepted CP03
     validators (``validate_candidate_destination`` / ``validate_source``);
  8. compare canonical logical state (tables, row counts, digests, history
     digests, authority state) to the backup manifest;
  9. classify restored authority activation (fail-closed pending authoritative
     reconciliation; never silently resurrect access).

A failed or interrupted restore removes the allocated target so no apparently
accepted partial target remains; the original backup artifact is only read and
is verified unchanged.
'''
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import stat
import tempfile
from pathlib import Path

from scripts.parallel.p5_storage_auth import cp03_digest as dg
from scripts.parallel.p5_storage_auth import cp03_interface as cp03_iface
from scripts.parallel.p5_storage_auth import cp03_migration as mig
from scripts.parallel.p5_storage_auth import cp04_backup as backup
from scripts.parallel.p5_storage_auth import cp04_interface as iface
from scripts.parallel.p5_storage_auth import cp04_restore_gate as restore_gate

_UTC_RE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}'
                     r'(?:\.[0-9]{1,6})?Z')

#: Fault-injection stages (``fail_at``) in the restore sequence.
RESTORE_STAGES = (
    'after_copy', 'after_integrity', 'after_identity', 'after_state',
    'after_protections', 'after_schema', 'after_activation',
)

#: Pinned immutable history/audit trigger names per family (each trigger must
#: exist and enforce RAISE(ABORT)). GreenhouseStore event tables carry no
#: triggers in the pinned source; their exact structure is validated against
#: the producer reference by the CP03 validators instead.
HISTORY_PROTECTION_TRIGGERS = {
    'greenhouse_store': {},
    'f02_iot': {
        'iot_registry_audit': ('iot_registry_audit_immutable',
                               'iot_registry_audit_no_delete',
                               'iot_registry_audit_no_replace'),
        'f02_registry_audit_payload': ('f02_registry_audit_payload_no_delete',
                                       'f02_registry_audit_payload_no_replace',
                                       'f02_registry_audit_payload_no_update'),
        'iot_binding_revision': ('iot_binding_revision_immutable',
                                 'iot_binding_revision_no_delete',
                                 'iot_binding_revision_no_replace'),
        'iot_session': ('iot_session_immutable', 'iot_session_no_delete',
                        'iot_session_no_replace'),
        'iot_event': ('iot_event_immutable', 'iot_event_no_delete',
                      'iot_event_no_replace'),
    },
    'f03_command_ledger': {
        'f03_command_ledger': ('f03_command_ledger_identity_immutable',
                               'f03_command_ledger_no_delete'),
        'f03_dispatch_attempt': ('f03_dispatch_attempt_immutable',
                                 'f03_dispatch_attempt_no_delete'),
        'f03_operation_inbox': ('f03_operation_inbox_immutable',
                                'f03_operation_inbox_no_delete'),
    },
    'cp02_candidate_fixture': {
        'c02_record_history': ('c02_record_history_no_update',
                               'c02_record_history_no_delete'),
        'c02_auth_audit': ('c02_auth_audit_no_update',
                           'c02_auth_audit_no_delete'),
    },
}


# --------------------------------------------------------------------------- #
# Restore target allocation / assertions
# --------------------------------------------------------------------------- #

def create_restore_root(root: str | Path | None = None) -> Path:
    '''Allocate a brand-new private 0700 ``p5-cp04-restore-*`` root.'''
    if root is not None:
        path = Path(root)
        if path.exists() or path.is_symlink():
            raise iface.RestoreTargetError(
                'restore target root must be newly allocated, not an existing path')
        path.mkdir(mode=0o700)
        os.chmod(path, 0o700)
        return _assert_restore_root(path)
    created = Path(tempfile.mkdtemp(prefix=iface.RESTORE_ROOT_PREFIX))
    os.chmod(created, 0o700)
    return created


def _assert_restore_root(root: str | Path) -> Path:
    candidate = Path(root)
    try:
        st = candidate.lstat()
    except OSError as exc:
        raise iface.RestoreTargetError('restore root is not accessible') from exc
    if stat.S_ISLNK(st.st_mode):
        raise iface.RestoreTargetError('restore root must not be a symlink')
    if not stat.S_ISDIR(st.st_mode):
        raise iface.RestoreTargetError('restore root must be a directory')
    resolved = candidate.resolve()
    tmp = Path(tempfile.gettempdir()).resolve()
    if resolved.parent != tmp:
        raise iface.RestoreTargetError(
            'restore target must live directly under the OS temp directory')
    if not resolved.name.startswith(iface.ADMISSIBLE_TMP_ROOT_PREFIX):
        raise iface.RestoreTargetError(
            f'restore root name must start with {iface.ADMISSIBLE_TMP_ROOT_PREFIX!r}')
    if st.st_uid != os.geteuid() or (st.st_mode & 0o077):
        raise iface.RestoreTargetError('restore root must be owned and private (0700)')
    return resolved


def assert_restore_target(target: str | Path) -> Path:
    '''Refuse symlink/hardlink/path substitutions and unexpected targets.'''
    path = Path(target)
    try:
        st = path.lstat()
    except OSError as exc:
        raise iface.RestoreTargetError('restore target is not accessible') from exc
    if stat.S_ISLNK(st.st_mode):
        raise iface.RestoreTargetError('restore target must not be a symlink')
    if not stat.S_ISREG(st.st_mode):
        raise iface.RestoreTargetError('restore target must be a regular file')
    if st.st_nlink != 1:
        raise iface.RestoreTargetError('restore target must be singly linked')
    if st.st_uid != os.geteuid():
        raise iface.RestoreTargetError('restore target must be owned')
    resolved = path.resolve()
    if resolved != path:
        raise iface.RestoreTargetError('restore target must not traverse symlinks')
    return resolved


# --------------------------------------------------------------------------- #
# Manifest loading / validation
# --------------------------------------------------------------------------- #

def validate_manifest_shape(manifest: dict) -> dict:
    '''Strict structural validation of a ``p5-cp04-backup-manifest/v1``.'''
    if not isinstance(manifest, dict):
        raise iface.BackupManifestError('manifest must be a JSON object')
    keys = set(manifest)
    missing = sorted(iface.MANIFEST_REQUIRED_FIELDS - keys)
    extra = sorted(keys - iface.MANIFEST_REQUIRED_FIELDS)
    if missing or extra:
        raise iface.BackupManifestError(
            f'manifest fields invalid: missing={missing} extra={extra}')
    if manifest['manifest_schema'] != iface.MANIFEST_SCHEMA:
        raise iface.BackupManifestError(
            f"unsupported manifest schema {manifest['manifest_schema']!r}")
    if manifest['classification'] != iface.CLASSIFICATION:
        raise iface.BackupManifestError('manifest classification mismatch')
    if manifest['not_production_backup_policy'] is not True:
        raise iface.BackupManifestError('manifest must declare not_production_backup_policy')
    if not iface.is_digest(manifest['backup_id']):
        raise iface.BackupManifestError('backup_id is not a sha256 digest')
    if manifest['source_family'] not in iface.SUPPORTED_FAMILIES:
        raise iface.BackupManifestError(
            f"unsupported source family {manifest['source_family']!r}")
    identity = manifest['source_schema_identity']
    if not isinstance(identity, dict) or set(identity) != {
            'family', 'plan', 'version_label', 'user_version', 'schema_identity'}:
        raise iface.BackupManifestError('source_schema_identity is malformed')
    if identity['family'] != manifest['source_family']:
        raise iface.BackupManifestError('source_schema_identity family mismatch')
    if not isinstance(identity['version_label'], str) or not identity['version_label']:
        raise iface.BackupManifestError('source version_label is malformed')
    if type(identity['user_version']) is not int or identity['user_version'] < 0:
        raise iface.BackupManifestError('source user_version is malformed')
    schema_identity = identity['schema_identity']
    if (not isinstance(schema_identity, dict)
            or not iface.is_digest(schema_identity.get('sha256'))
            or type(schema_identity.get('object_count')) is not int):
        raise iface.BackupManifestError('schema_identity digest is malformed')
    candidate_state = manifest['candidate_state']
    if (not isinstance(candidate_state, dict)
            or set(candidate_state) != {'state', 'migration_needed'}
            or candidate_state['state'] not in ('complete', 'absent')
            or candidate_state['migration_needed'] is not (candidate_state['state'] == 'absent')):
        raise iface.BackupManifestError('candidate_state is malformed')
    if not isinstance(manifest['snapshot_at_utc'], str) or not _UTC_RE.fullmatch(
            manifest['snapshot_at_utc']):
        raise iface.BackupManifestError('snapshot_at_utc is not an explicit UTC instant')
    lin = manifest['snapshot_linearization']
    if (not isinstance(lin, dict)
            or set(lin) != {'policy', 'pinned_before_backup'}
            or lin['policy'] != iface.SNAPSHOT_LINEARIZATION_POLICY
            or lin['pinned_before_backup'] is not True):
        raise iface.BackupManifestError('snapshot_linearization is malformed')
    tables = manifest['tables']
    if not isinstance(tables, list) or not tables:
        raise iface.BackupManifestError('manifest tables inventory is missing')
    seen = set()
    for entry in tables:
        if (not isinstance(entry, dict) or set(entry) != {'name', 'rows'}
                or not isinstance(entry['name'], str) or not entry['name']
                or type(entry['rows']) is not int or entry['rows'] < 0):
            raise iface.BackupManifestError('manifest table entry is malformed')
        if entry['name'] in seen:
            raise iface.BackupManifestError(
                f"duplicate table entry {entry['name']!r}")
        seen.add(entry['name'])
    if [e['name'] for e in tables] != sorted(seen):
        raise iface.BackupManifestError('manifest tables are not in deterministic order')
    logical = manifest['logical_digest']
    if (not isinstance(logical, dict) or set(logical) != {'digest', 'tables'}
            or not iface.is_digest(logical['digest'])
            or not isinstance(logical['tables'], dict)
            or set(logical['tables']) != seen):
        raise iface.BackupManifestError('logical_digest is malformed')
    for name, item in logical['tables'].items():
        if (not isinstance(item, dict)
                or set(item) != {'table', 'row_count', 'sha256'}
                or item['table'] != name or not iface.is_digest(item['sha256'])
                or type(item['row_count']) is not int):
            raise iface.BackupManifestError(f'logical digest entry {name!r} malformed')
    history = manifest['history_digests']
    if not isinstance(history, dict):
        raise iface.BackupManifestError('history_digests is malformed')
    for name, item in history.items():
        if (not isinstance(item, dict)
                or set(item) != {'table', 'row_count', 'sha256'}
                or item['table'] != name or not iface.is_digest(item['sha256'])
                or type(item['row_count']) is not int):
            raise iface.BackupManifestError(f'history digest entry {name!r} malformed')
        if name not in seen:
            raise iface.BackupManifestError(
                f'history digest references unknown table {name!r}')
    authority = manifest['authority_state']
    if (not isinstance(authority, dict)
            or set(authority) != {'family', 'tables', 'authority_digest'}
            or authority['family'] != manifest['source_family']
            or not isinstance(authority['tables'], dict)):
        raise iface.BackupManifestError('authority_state is malformed')
    for name, item in authority['tables'].items():
        if (not isinstance(item, dict)
                or set(item) != {'status_column', 'status_counts', 'row_count', 'sha256'}
                or not iface.is_digest(item.get('sha256'))
                or type(item.get('row_count')) is not int
                or not isinstance(item.get('status_counts'), dict)):
            raise iface.BackupManifestError(f'authority entry {name!r} malformed')
    if authority['tables']:
        if not iface.is_digest(authority['authority_digest']):
            raise iface.BackupManifestError('authority_digest is malformed')
    elif authority['authority_digest'] is not None:
        raise iface.BackupManifestError('authority_digest must be null without tables')
    artifact = manifest['artifact']
    if (not isinstance(artifact, dict)
            or set(artifact) != {'filename', 'bytes', 'sha256', 'header',
                                 'sqlite_journal_mode'}
            or artifact['filename'] != iface.ARTIFACT_FILENAME
            or type(artifact['bytes']) is not int or artifact['bytes'] <= 0
            or not iface.is_digest(artifact['sha256'])
            or artifact['header'] != 'sqlite_format_3'):
        raise iface.BackupManifestError('artifact metadata is malformed')
    if not isinstance(manifest['runtime'], dict) or not manifest['runtime']:
        raise iface.BackupManifestError('runtime metadata is missing')
    if (not isinstance(manifest['trust_assumptions'], list)
            or not manifest['trust_assumptions']
            or not all(isinstance(t, str) for t in manifest['trust_assumptions'])):
        raise iface.BackupManifestError('trust_assumptions is malformed')
    if manifest['integrity'] != {'ok': True}:
        raise iface.BackupManifestError('manifest integrity outcome is not ok')
    if manifest['foreign_keys'] != {'clean': True, 'violations': []}:
        raise iface.BackupManifestError('manifest foreign-key outcome is not clean')
    # The manifest id must bind the manifest core (self-consistency).
    core = backup._manifest_core(manifest)
    expected_id = __import__('hashlib').sha256(
        backup._canonical_json(core).encode('utf-8')).hexdigest()
    if manifest['backup_id'] != expected_id:
        raise iface.BackupManifestError(
            'backup_id does not match the manifest core (manifest tampered)')
    return {'fields_ok': True, 'backup_id': manifest['backup_id']}


def load_manifest(manifest_path: str | Path) -> bytes:
    '''Read manifest bytes from a regular private file (no symlinks).'''
    path = Path(manifest_path)
    try:
        st = path.lstat()
    except OSError as exc:
        raise iface.BackupManifestError('manifest file is not accessible') from exc
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        raise iface.BackupManifestError('manifest must be a regular non-symlink file')
    if st.st_nlink != 1:
        raise iface.BackupManifestError('manifest must be singly linked')
    return path.read_bytes()


def parse_manifest(raw: bytes) -> dict:
    if len(raw) > 2 * 1024 * 1024:
        raise iface.BackupManifestError('manifest exceeds the size bound')
    try:
        manifest = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise iface.BackupManifestError('manifest is not valid JSON') from exc
    validate_manifest_shape(manifest)
    return manifest


# --------------------------------------------------------------------------- #
# Restored-state verification helpers
# --------------------------------------------------------------------------- #

def verify_restored_integrity(conn) -> dict:
    '''Integrity + foreign-key verification of a restored copy (typed).'''
    try:
        integrity = dg.integrity_report(conn)
    except sqlite3.DatabaseError as exc:
        raise iface.BackupIntegrityError(
            f'restored database integrity check raised: {exc}') from exc
    if not integrity['ok']:
        raise iface.BackupIntegrityError(
            f'restored database integrity check failed: {integrity["rows"]}')
    try:
        fk = dg.foreign_key_report(conn)
    except sqlite3.DatabaseError as exc:
        raise iface.BackupIntegrityError(
            f'restored database foreign-key check raised: {exc}') from exc
    if not fk['clean']:
        raise iface.BackupIntegrityError(
            f'restored database has foreign key violations: {fk["violations"]}')
    return {'integrity_ok': True, 'foreign_keys_clean': True}


def verify_history_protections(conn, family: str) -> dict:
    '''Refuse missing/weakened immutable history/audit protections.'''
    spec = HISTORY_PROTECTION_TRIGGERS.get(family)
    if spec is None:
        raise iface.RestoreRefusedError(f'no history protection spec for {family!r}')
    tables = set(dg.table_names(conn))
    checked = 0
    for table, triggers in sorted(spec.items()):
        if table not in tables:
            raise iface.RestoreRefusedError(
                f'protected history table {table!r} is missing from the restored subject')
        for trigger in triggers:
            row = conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?",
                (trigger,)).fetchone()
            if row is None or not row[0]:
                raise iface.RestoreRefusedError(
                    f'immutable history trigger {trigger!r} is missing')
            normalized = ' '.join(str(row[0]).upper().split())
            if 'RAISE(ABORT' not in normalized and 'RAISE (ABORT' not in normalized:
                raise iface.RestoreRefusedError(
                    f'immutable history trigger {trigger!r} is weakened (no RAISE(ABORT))')
            checked += 1
    return {'protected_tables': sorted(spec), 'triggers_verified': checked}


def verify_restored_state(conn, manifest: dict) -> dict:
    '''Compare the restored copy's logical state to the backup manifest.'''
    try:
        view = backup.snapshot_view(conn)
    except (cp03_iface.UnknownSchemaError, cp03_iface.IncompatibleSchemaVersion,
            cp03_iface.Cp03StorageError) as exc:
        raise iface.RestoreRefusedError(
            f'restored copy is not a valid supported subject: '
            f'{type(exc).__name__}: {exc}') from exc
    family = manifest['source_family']
    # 1) exact source schema identity.
    identity = manifest['source_schema_identity']
    source = view['source']
    for key in ('family', 'plan', 'version_label'):
        if source.get(key) != identity.get(key):
            raise iface.RestoreRefusedError(
                f'restored source identity mismatch on {key!r}: '
                f'{source.get(key)!r} != {identity.get(key)!r}')
    if view['user_version'] != identity['user_version']:
        raise iface.RestoreRefusedError('restored user_version differs from manifest')
    if view['schema_identity'] != identity['schema_identity']:
        raise iface.RestoreRefusedError(
            'restored schema identity digest differs from manifest')
    if source.get('family') != family:
        raise iface.RestoreRefusedError(
            f'restored family {source.get("family")!r} != manifest {family!r}')
    # 2) candidate state must agree EXACTLY (no partial/ambiguous acceptance).
    if view['candidate_state'] != manifest['candidate_state']:
        raise iface.RestoreRefusedError(
            f'restored candidate state {view["candidate_state"]!r} != manifest '
            f'{manifest["candidate_state"]!r}')
    # 3) table inventory + row counts.
    if view['tables'] != manifest['tables']:
        raise iface.RestoreRefusedError('restored table inventory/row counts differ from manifest')
    # 4) conservative digest comparisons (never counts alone).
    if view['logical_digest'] != manifest['logical_digest']:
        raise iface.RestoreRefusedError('restored logical digest differs from manifest')
    if view['history_digests'] != manifest['history_digests']:
        raise iface.RestoreRefusedError(
            'restored immutable history/audit digests differ from manifest')
    if view['authority_state'] != manifest['authority_state']:
        raise iface.RestoreRefusedError(
            'restored authority records differ from manifest')
    return {
        'source_identity_ok': True,
        'candidate_state': view['candidate_state'],
        'tables_ok': True,
        'logical_digest_ok': True,
        'history_digests_ok': True,
        'authority_state_ok': True,
        'schema_identity': view['schema_identity'],
        'authority_state': view['authority_state'],
    }


def verify_restored_schema(conn, family: str, candidate_state: dict) -> dict:
    '''Validate exact schema through the accepted CP03 validators (typed).'''
    try:
        description = mig.describe(conn)
        source = description['source']
        if candidate_state.get('state') == 'complete':
            report = mig.validate_candidate_destination(conn, source)
        else:
            report = mig.validate_source(conn, source)
    except (cp03_iface.UnknownSchemaError, cp03_iface.IncompatibleSchemaVersion) as exc:
        raise iface.RestoreRefusedError(
            f'restored schema is not a supported schema: {type(exc).__name__}: {exc}') from exc
    except cp03_iface.Cp03StorageError as exc:
        raise iface.RestoreRefusedError(
            f'restored schema failed exact validation: {type(exc).__name__}: {exc}') from exc
    return {'schema_validation': 'passed', 'report': report}


# --------------------------------------------------------------------------- #
# Authority activation classification (revocation / restore trust)
# --------------------------------------------------------------------------- #

def _validate_reconciliation_record(record: object, restored: dict,
                                    current: dict) -> dict:
    '''Strict bounded-fixture reconciliation evidence validation.

    Refuses missing, extra, contradictory or incomplete evidence. The record is
    a bounded FIXTURE demonstration only; it is not an approved production
    revocation-recovery protocol.
    '''
    if not isinstance(record, dict):
        raise iface.AuthorityActivationError('reconciliation evidence must be an object')
    keys = set(record)
    missing = sorted(iface.RECONCILIATION_REQUIRED_FIELDS - keys)
    extra = sorted(keys - iface.RECONCILIATION_REQUIRED_FIELDS)
    if missing or extra:
        raise iface.AuthorityActivationError(
            f'reconciliation evidence incomplete/contradictory: '
            f'missing={missing} extra={extra}')
    if record['record_schema'] != iface.BACKUP_AUTHORITY_RECORD_SCHEMA:
        raise iface.AuthorityActivationError('reconciliation record schema unsupported')
    if record['fixture_only'] is not True:
        raise iface.AuthorityActivationError(
            'only bounded fixture reconciliation evidence is accepted; '
            'no production reconciliation protocol is approved')
    if not isinstance(record['evidence_source'], str) or not record['evidence_source'].strip():
        raise iface.AuthorityActivationError('reconciliation evidence_source is missing')
    if record['outcome'] not in iface.RECONCILIATION_ALLOWED_OUTCOMES:
        raise iface.AuthorityActivationError(
            f'reconciliation outcome {record["outcome"]!r} is not recognized')
    if record['restored_authority_digest'] != restored.get('authority_digest'):
        raise iface.AuthorityActivationError(
            'reconciliation restored_authority_digest does not match the restored authority state')
    if current is not None and record['current_authority_digest'] != current.get('authority_digest'):
        raise iface.AuthorityActivationError(
            'reconciliation current_authority_digest does not match current authority state')
    if record['outcome'] == 'restored_equals_current':
        if restored.get('authority_digest') != (current or {}).get('authority_digest'):
            raise iface.AuthorityActivationError(
                'reconciliation claims restored_equals_current but the digests differ')
    return record


def classify_activation(restored: dict, *, current: dict | None = None,
                        reconciliation: object = None) -> dict:
    '''Decide (never mutate) whether restored authority may be accepted.

    Cases (bounded synthetic lane; no approved production protocol):
      A  revocation inside the backed-up snapshot -> restored authority state
         already carries the revoked rows (digest conserved);
      B  revocation AFTER the older backup -> the older backup alone cannot
         establish current authority: state PENDING (fail-closed), never
         silently accepted as current authority;
      C  missing authoritative reconciliation evidence -> activation refused;
      D  contradictory/incomplete evidence -> activation refused;
      E  verified reconciliation inside the bounded fixture -> isolated
         behaviour demonstrated without claiming production recovery protocol.
    '''
    family = restored.get('family')
    if family != 'cp02_candidate_fixture' or not restored.get('tables'):
        # Directive 05 F02/F03 applicability review: NOT_APPLICABLE describes
        # the absence of CP02 candidate authority tables. It is NEVER
        # authorization to use restored F02 device credentials/sessions/grants
        # or F03 command authority as current. The structural restore is
        # preserved (backed-up revocation and operation history intact) but
        # restored non-CP02 authority use stays unsupported until an approved
        # reconciliation / shared-ownership integration exists.
        return {
            'activation_state': iface.ACTIVATION_NOT_APPLICABLE,
            'activation_required': False,
            'authority_activated': False,
            'authority_use': 'UNSUPPORTED_STRUCTURAL_RESTORE_ONLY',
            'not_authorization_for_current_use': True,
            'evidence': {
                'reason': 'no CP02 candidate authority tables in this family: '
                          'structural restore only, NOT authorization to use '
                          'restored F02 device credentials/sessions/grants or '
                          'F03 command authority as current authority',
                'integration_prerequisite': iface.NON_CP02_RESTORE_PREREQUISITE,
            },
        }
    restored_digest = restored.get('authority_digest')
    base = {
        'family': family,
        'restored_authority_digest': restored_digest,
        'current_authority_digest': (current or {}).get('authority_digest'),
        'restored_status_counts': {
            table: item.get('status_counts')
            for table, item in sorted(restored.get('tables', {}).items())
        },
    }
    if current is None:
        if reconciliation is None:
            return {**base,
                    'activation_state': iface.ACTIVATION_PENDING,
                    'activation_required': True,
                    'authority_activated': False,
                    'evidence': {
                        'reason': 'current authoritative state not supplied; '
                                  'restored authority cannot be accepted as current'}}
        try:
            _validate_reconciliation_record(reconciliation, restored, None)
        except iface.AuthorityActivationError as exc:
            return {**base,
                    'activation_state': iface.ACTIVATION_REFUSED_EVIDENCE,
                    'activation_required': True,
                    'authority_activated': False,
                    'evidence': {'reason': str(exc)}}
        return {**base,
                'activation_state': iface.ACTIVATION_REFUSED_EVIDENCE,
                'activation_required': True,
                'authority_activated': False,
                'evidence': {
                    'reason': 'reconciliation evidence references a current authority '
                              'digest that was not supplied (incomplete evidence)'}}
    current_digest = current.get('authority_digest')
    if current_digest == restored_digest:
        if reconciliation is not None:
            try:
                _validate_reconciliation_record(reconciliation, restored, current)
            except iface.AuthorityActivationError as exc:
                return {**base,
                        'activation_state': iface.ACTIVATION_REFUSED_EVIDENCE,
                        'activation_required': True,
                        'authority_activated': False,
                        'evidence': {'reason': str(exc)}}
        return {**base,
                'activation_state': iface.ACTIVATION_VERIFIED_EQUALS_CURRENT,
                'activation_required': True,
                'authority_activated': True,
                'evidence': {
                    'reason': 'restored authority state equals the current authority state'}}
    # Current authority differs from the restored older snapshot.
    if reconciliation is None:
        return {**base,
                'activation_state': iface.ACTIVATION_PENDING,
                'activation_required': True,
                'authority_activated': False,
                'evidence': {
                    'reason': 'current authority differs from the backed-up snapshot; '
                              'older backup alone cannot establish current authority '
                              '(authoritative reconciliation required; access not resurrected)'}}
    try:
        record = _validate_reconciliation_record(reconciliation, restored, current)
    except iface.AuthorityActivationError as exc:
        return {**base,
                'activation_state': iface.ACTIVATION_REFUSED_EVIDENCE,
                'activation_required': True,
                'authority_activated': False,
                'evidence': {'reason': str(exc)}}
    if record['outcome'] != 'reconciled_current_authority_applied':
        return {**base,
                'activation_state': iface.ACTIVATION_REFUSED_EVIDENCE,
                'activation_required': True,
                'authority_activated': False,
                'evidence': {
                    'reason': 'reconciliation outcome does not authorize divergent '
                              'current authority application'}}
    # Directive 05 C04-R2 (Option A): classification is NOT application. A
    # self-declared reconciliation record whose wording and digests match is
    # insufficient to activate a DIVERGENT restored snapshot: the restored
    # database still retains older authority state (e.g. a revoked membership
    # still active) and MUST stay quarantined (PENDING) until an actual
    # approved current-state reconciliation is performed and verified. No
    # production reconciliation policy is approved, so there is no path here
    # that activates divergent restored authority.
    return {**base,
            'activation_state': iface.ACTIVATION_PENDING,
            'activation_required': True,
            'authority_activated': False,
            'evidence': {
                'reason': 'self-declared reconciliation record cannot activate '
                          'divergent restored authority: the restored snapshot '
                          'retains older authority state and remains quarantined '
                          '(PENDING) pending actual verified current-state '
                          'reconciliation (no production policy approved)',
                'record_validated': True,
                'record_outcome': record['outcome'],
                'evidence_source': record['evidence_source'],
                'fixture_only': True,
                'authority_applied': False}}


def activate_restored_authority(restored_conn, *, manifest: dict | None = None,
                                current_authority_path: str | Path | None = None,
                                reconciliation_record: object = None) -> dict:
    '''Attempt to accept restored authority as current; refuses unless proven.

    Raises :class:`AuthorityActivationError` when the restored authority is
    PENDING authoritative reconciliation or when the supplied evidence is
    missing/contradictory/incomplete. There is no second production authority
    ledger and no self-declared fixture attestation is treated as production
    approval.
    '''
    # Revoke any previous activation before verification, including when a
    # later read or validation raises unexpectedly. This is fail closed.
    restore_gate.quarantine_marker(restored_conn)
    restored = backup.authority_digest_from_connection(restored_conn)
    if current_authority_path is not None:
        main_path = restore_gate._main_database_path(restored_conn)
        if main_path and Path(main_path).resolve() == Path(current_authority_path).resolve():
            raise iface.AuthorityActivationError('restored subject cannot be its own current authority')
    if manifest is not None and manifest.get('authority_state') != restored:
        restore_gate.quarantine_marker(restored_conn)
        raise iface.AuthorityActivationError(
            'restored authority state differs from the backup manifest authority state')
    current = None
    if current_authority_path is not None:
        try:
            current = _current_authority(current_authority_path,
                                         expected_family=restored['family'])
        except iface.AuthorityActivationError:
            restore_gate.quarantine_marker(restored_conn)
            raise
    classification = classify_activation(
        restored, current=current, reconciliation=reconciliation_record)
    # Directive 05: the durable lane-local activation marker is bound to the
    # ACTUAL restored subject (SQLite header application_id). It mirrors this
    # classification: only verified restored-equals-current authority yields
    # ACTIVE; a quarantined/refused classification leaves PENDING; a non-CP02
    # structural restore is STRUCTURAL_ONLY and never authorizes CP02 use.
    restore_gate.persist_activation_marker(restored_conn, classification)
    if classification['activation_state'] == iface.ACTIVATION_VERIFIED_EQUALS_CURRENT:
        restore_gate.bind_restored_fixture(
            restore_gate._main_database_path(restored_conn), current_authority_path)
    if classification['activation_state'] in (
            iface.ACTIVATION_NOT_APPLICABLE,
            iface.ACTIVATION_VERIFIED_EQUALS_CURRENT,
            iface.ACTIVATION_VERIFIED_RECONCILED):
        return classification
    raise iface.AuthorityActivationError(
        f"authority activation refused: {classification['activation_state']} "
        f"({classification['evidence'].get('reason')})")


def _current_authority(path: str | Path, *, expected_family: str) -> dict:
    '''Read the current authority state of an admissible disposable subject.'''
    source = backup.assert_admissible_backup_source(path)
    conn = sqlite3.connect(str(source), isolation_level=None, timeout=10.0)
    try:
        conn.execute('PRAGMA busy_timeout=10000')
        # Directive 05 C04-R2: current-authority comparisons must use a COHERENT
        # snapshot. One deferred read transaction pins every read (identity,
        # status counts, table digests) to a single committed state, so a
        # concurrent revocation cannot produce a torn comparison.
        conn.execute('BEGIN')
        try:
            state = backup.authority_digest_from_connection(conn)
            conn.execute('COMMIT')
        except cp03_iface.Cp03StorageError as exc:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise iface.AuthorityActivationError(
                f'current authority subject is not admissible: {exc}') from exc
        except BaseException:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise
    finally:
        conn.close()
    if state.get('family') != expected_family:
        raise iface.AuthorityActivationError(
            f'current authority subject family {state.get("family")!r} != {expected_family!r}')
    return state


# --------------------------------------------------------------------------- #
# Restore
# --------------------------------------------------------------------------- #

def _fault(fail_at: str | None, stage: str) -> None:
    if fail_at == stage:
        raise iface.RestoreInterruptedError(f'restore interrupted at {stage}')


def restore_backup(backup_root: str | Path, *, target_root: str | Path | None = None,
                   expected_manifest_sha256: str | None = None,
                   current_authority_path: str | Path | None = None,
                   reconciliation_record: object = None,
                   fail_at: str | None = None) -> dict:
    '''Restore a CP04 backup into a newly allocated isolated private target.'''
    if fail_at is not None and fail_at not in RESTORE_STAGES:
        raise iface.RestoreTargetError(f'unknown restore stage {fail_at!r}')
    backup_root = Path(backup_root)
    if not backup_root.is_dir() or backup_root.is_symlink():
        raise iface.RestoreTargetError('backup root is not a readable directory')
    artifact_path = backup_root / iface.ARTIFACT_FILENAME
    manifest_path = backup_root / iface.MANIFEST_FILENAME
    if not artifact_path.exists() or artifact_path.is_symlink():
        raise iface.BackupManifestError('backup artifact missing or is a symlink')

    # ---- 1: manifest identity + strict shape. ------------------------------- #
    raw_manifest = load_manifest(manifest_path)
    manifest_sha = __import__('hashlib').sha256(raw_manifest).hexdigest()
    if expected_manifest_sha256 is not None:
        if (not iface.is_digest(expected_manifest_sha256)
                or manifest_sha != expected_manifest_sha256):
            raise iface.BackupManifestError(
                'manifest sha256 does not match the trusted expected value')
    manifest = parse_manifest(raw_manifest)

    # ---- 2: verify artifact bytes/sha256 BEFORE any use. -------------------- #
    artifact_bytes_before = artifact_path.stat().st_size
    raw_artifact = artifact_path.read_bytes()
    if len(raw_artifact) != artifact_bytes_before:
        raise iface.BackupIntegrityError('artifact changed while being read')
    artifact_sha = __import__('hashlib').sha256(raw_artifact).hexdigest()
    if len(raw_artifact) != manifest['artifact']['bytes']:
        raise iface.BackupIntegrityError(
            f"artifact byte count {len(raw_artifact)} != manifest {manifest['artifact']['bytes']}")
    if artifact_sha != manifest['artifact']['sha256']:
        raise iface.BackupIntegrityError(
            'artifact SHA256 does not match the backup manifest')
    if len(raw_artifact) < 100 or raw_artifact[:16] != backup.SQLITE_HEADER:
        raise iface.BackupIntegrityError('artifact lacks a valid SQLite header')
    expected_artifact_sha = artifact_sha

    # ---- 3: allocate the brand-new private target. -------------------------- #
    created_target = target_root is None
    target = create_restore_root(target_root)
    restored_path = target / iface.RESTORE_ARTIFACT_FILENAME
    if restored_path.exists() or restored_path.is_symlink():
        if created_target:
            shutil.rmtree(target, ignore_errors=True)
        raise iface.RestoreTargetError(
            'restore target file already exists (unexpected target refused)')
    try:
        fd = os.open(restored_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'wb') as handle:
            handle.write(raw_artifact)
        assert_restore_target(restored_path)
        _fault(fail_at, 'after_copy')

        # ---- 4: integrity + foreign keys on the isolated restored copy. ----- #
        conn = sqlite3.connect(str(restored_path), isolation_level=None, timeout=10.0)
        try:
            conn.execute('PRAGMA foreign_keys=ON')
            conn.execute('PRAGMA query_only=ON')
            integrity = verify_restored_integrity(conn)
            _fault(fail_at, 'after_integrity')

            # ---- 5-8: state comparison to the manifest, protections, schema. #
            state_report = verify_restored_state(conn, manifest)
            _fault(fail_at, 'after_identity')
            _fault(fail_at, 'after_state')
            protections = verify_history_protections(conn, manifest['source_family'])
            _fault(fail_at, 'after_protections')
            schema_report = verify_restored_schema(
                conn, manifest['source_family'], manifest['candidate_state'])
            _fault(fail_at, 'after_schema')

            restored_authority = state_report['authority_state']
            current = None
            if current_authority_path is not None:
                current = _current_authority(
                    current_authority_path,
                    expected_family=manifest['source_family'])
            activation = classify_activation(
                restored_authority, current=current,
                reconciliation=reconciliation_record)
            _fault(fail_at, 'after_activation')
            # Directive 05 correction: the activation decision is bound
            # DURABLY to the restored subject via the versioned lane-local
            # marker in the SQLite database header (PRAGMA application_id).
            # A pending/refused restore stays quarantined; only verified
            # restored-equals-current authority is marked ACTIVE (and the
            # marker itself never grants anything - the ordinary CP02
            # membership/grant/hierarchy pipeline still decides).
            conn.execute('PRAGMA query_only=OFF')
            marker_state = restore_gate.marker_state_for_activation(activation)
            marker_value = restore_gate.write_marker(conn, marker_state)
        finally:
            conn.close()
    except BaseException:
        # Fail-closed: a failed/interrupted restore leaves NO accepted partial
        # target. The whole newly allocated root is removed.
        shutil.rmtree(target, ignore_errors=True)
        raise

    # ---- 9: the original backup artifact must be unchanged. ----------------- #
    artifact_unchanged = (
        artifact_path.stat().st_size == artifact_bytes_before
        and __import__('hashlib').sha256(artifact_path.read_bytes()).hexdigest()
        == expected_artifact_sha)
    if not artifact_unchanged:
        shutil.rmtree(target, ignore_errors=True)
        raise iface.RestoreRefusedError(
            'backup artifact changed during restore (refused)')

    trusted_binding = False
    if activation['activation_state'] == iface.ACTIVATION_VERIFIED_EQUALS_CURRENT:
        trusted_binding = restore_gate.bind_restored_fixture(restored_path, current_authority_path)
    return {
        'trusted_fixture_binding_established': trusted_binding,
        'restored_root': target,
        'restored_db_path': restored_path,
        'exposed': True,
        'manifest': manifest,
        'manifest_sha256': manifest_sha,
        'backup_id': manifest['backup_id'],
        'source_family': manifest['source_family'],
        'source_schema_identity': manifest['source_schema_identity'],
        'candidate_state': manifest['candidate_state'],
        'integrity': integrity,
        'state_reconciliation': {k: v for k, v in state_report.items()
                                 if k != 'authority_state'},
        'history_protections': protections,
        'schema_validation': schema_report,
        'activation': activation,
        'authority_activated': bool(activation.get('authority_activated')),
        'activation_marker': {
            'schema': iface.RESTORE_MARKER_SCHEMA,
            'value': marker_value,
            'state': marker_state,
            'stored_in': 'sqlite_header_application_id',
            'bound_to_restored_subject': True,
            'durable_across_close_reopen': True,
            'gate_policy': iface.RESTORE_AUTHORITY_GATE_POLICY,
        },
        'artifact_unchanged_by_restore': True,
        'classification': iface.CLASSIFICATION,
        'not_production_backup_policy': True,
    }


__all__ = [
    'RESTORE_STAGES', 'HISTORY_PROTECTION_TRIGGERS', 'create_restore_root',
    'assert_restore_target', 'validate_manifest_shape', 'load_manifest',
    'parse_manifest', 'verify_restored_integrity', 'verify_history_protections',
    'verify_restored_state', 'verify_restored_schema', 'classify_activation',
    'activate_restored_authority', 'restore_backup', 'restore_gate',
]
