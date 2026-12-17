# CP04 Backup Manifest Contract (`p5-cp04-backup-manifest/v1`)

**Checkpoint:** `P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT`
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_BACKUP_RESTORE_POLICY`
**Interface version:** `p5-cp04-interface/0.1.0`
**Schema id:** `p5-cp04-backup-manifest/v1` (`cp04_interface.MANIFEST_SCHEMA`)
**Filenames:** manifest `backup-manifest.json`, artifact `backup.sqlite3`, restored `restored.sqlite3`

## 1. Trust boundary (contract premise)

The manifest is a **self-declared, checksum-verified integrity record**. Its
`backup_id` binds the manifest core so casual edits are detected, but it is
**NOT owner authorization, NOT production authenticity evidence, and NOT a
signed attestation**. `MANIFEST_TRUST_POLICY =
checksum_verifies_integrity_against_trusted_expected_value_not_owner_authorization`.
A verifier must supply its own trusted expected value
(`expected_manifest_sha256` / trusted artifact SHA256) out of band.

## 2. Required fields (strict; unknown or missing keys refused)

`MANIFEST_REQUIRED_FIELDS` = the exact key set of a valid manifest. `validate_manifest_shape`
refuses any missing **or** extra key (`BackupManifestError`).

| Field | Type | Meaning / validation |
|---|---|---|
| `manifest_schema` | str | must equal `p5-cp04-backup-manifest/v1` |
| `classification` | str | must equal `PROPOSED_BOUNDED_CANDIDATE` |
| `not_production_backup_policy` | bool | must be `true` |
| `backup_id` | sha256 | binds `_manifest_core` (canonical JSON → SHA256); recomputed and compared |
| `source_family` | str | one of `SUPPORTED_FAMILIES` (`greenhouse_store`, `f02_iot`, `f03_command_ledger`, `cp02_candidate_fixture`) |
| `source_schema_identity` | object | `{family, plan, version_label, user_version, schema_identity{object_count, table_count, index_count, trigger_count, sha256}}`; family must equal `source_family`; `schema_identity.sha256` a digest |
| `candidate_state` | object | `{state ∈ {complete, absent}, migration_needed}` with `migration_needed is (state == 'absent')` |
| `snapshot_at_utc` | str | explicit UTC instant matching `YYYY-MM-DDThh:mm:ss(.ffffff)?Z` |
| `snapshot_linearization` | object | `{policy, pinned_before_backup}`; policy equals `SNAPSHOT_LINEARIZATION_POLICY`, `pinned_before_backup is true` |
| `tables` | list | `[{name, rows}]`, names unique and sorted (deterministic order), non-empty |
| `logical_digest` | object | `{digest, tables{name: {table, row_count, sha256}}}`; table set equals `tables` |
| `history_digests` | object | `{table: {table, row_count, sha256}}` for each protected history/audit table present (`FAMILY_HISTORY_TABLES`) |
| `authority_state` | object | `{family, tables{name: {status_column, status_counts, row_count, sha256}}, authority_digest}`; family equals `source_family`; `authority_digest` is a digest iff tables non-empty, else null |
| `artifact` | object | `{filename (backup.sqlite3), bytes (>0), sha256 (digest), header (sqlite_format_3), sqlite_journal_mode}` |
| `runtime` | object | non-empty runtime identity (`runtime_identity()`) |
| `integrity` | object | must equal `{ok: true}` |
| `foreign_keys` | object | must equal `{clean: true, violations: []}` |
| `trust_assumptions` | list[str] | non-empty; declares the trust boundary (see §1) |

## 3. `backup_id` binding

`backup_id = sha256(canonical_json(_manifest_core(manifest)))` where
`_manifest_core` selects the 9 semantic fields: `manifest_schema`,
`source_family`, `source_schema_identity`, `candidate_state`, `snapshot_at_utc`,
`tables`, `logical_digest`, `history_digests`, `authority_state`.
`validate_manifest_shape` recomputes it and raises `BackupManifestError` on
mismatch ("manifest tampered"). Editing the manifest without re-signing is
detected; an authorized re-signer is out of scope of this bounded contract.

## 4. Artifact binding

`artifact.bytes` and `artifact.sha256` bind the `backup.sqlite3` file. Restore
verifies **before use** that the on-disk artifact byte count and SHA256 equal
the manifest values (`BackupIntegrityError` on mismatch) and that the file has a
valid SQLite header. Integrity and foreign-key outcomes are recorded (`integrity.ok`,
`foreign_keys.clean`) and re-verified during restore.

## 5. Immutable history/audit digests

`history_digests` records a canonical `table_digest` (column list + stored DDL +
storage-class-tagged sorted rows) per protected table present in the family
(`FAMILY_HISTORY_TABLES`): greenhouse `vent_simulation_events`,
`pump_simulation_events`, `irrigation_events`, `vent_legacy_reconciliation`;
f02 `iot_registry_audit`, `f02_registry_audit_payload`, `iot_binding_revision`,
`iot_session`, `iot_event`; f03 `f03_command_ledger`, `f03_dispatch_attempt`,
`f03_operation_inbox`; cp02 `c02_record_history`, `c02_auth_audit`. Restore
recomputes and compares (conservative digest comparison, never counts alone).

## 6. Authority state and reconciliation state

`authority_state` summarises the authority-relevant tables per family (status
counts + digest): f02 (`iot_credential_ref`, `iot_node_grant`, `iot_session`,
`iot_resource_binding`, `iot_node`), f03 (`f03_current_authority`), cp02
(`c02_membership`, `c02_device_grant`, `c02_auth_session`); greenhouse has no
authority tables (`authority_digest = null`). Required external authority
reconciliation state is **not** asserted by the manifest; it is classified at
restore time (`classify_activation`), fail-closed to `PENDING` — see
`CP04_RESTORE_AND_REVOCATION_POLICY.md`.

## 7. Runtime compatibility

`runtime` records `python`, `python_implementation`, `sqlite`, `platform`,
`machine` of the producing environment. No cross-runtime compatibility guarantee
is claimed; the runtime is informational.

## 8. Refusals (typed)

- Missing/malformed/extra manifest field, wrong schema id, bad `backup_id`
  (tampered), unsupported family, `integrity`/`foreign_keys` not ok, malformed
  sections → `BackupManifestError`.
- Wrong artifact byte count / SHA256, invalid header, failed integrity/FK →
  `BackupIntegrityError`.
- Schema/family/history/authority/candidate-state mismatch on the restored copy
  → `RestoreRefusedError`.
- Activation without verified evidence → `AuthorityActivationError`.

## 9. Non-committed data

Actual SQLite backup artifact bytes are **never** committed to Git; only
sanitized synthetic metadata and the manifest-derived evidence are published.
No owner database, no credentials, no personal data.
