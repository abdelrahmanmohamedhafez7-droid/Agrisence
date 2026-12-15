# Source-derived data dictionary

Baseline commit: `629ea02f6af32b5ebeeaf288c84c258a7fed4a95`. Exact source blob/SHA-256 and extraction method are in `DATA_MODEL_SOURCE.json`.

**Scope:** source DDL inspection only, with all DDL applied only to disposable in-memory SQLite connections. No application was initialized and no owner database opened. The F02/F02-C/F03 tables below are full DDL sets from their source modules. Backend GreenhouseStore entries include only SQL string-literal CREATE TABLE definitions statically extractable from `services/persistence.py`; dynamic/altered/runtime columns may be omitted, so it is a bounded subset and not the complete application schema. F02/F02-C/F03 are separate databases/contracts: no shared physical schema or cross-database foreign keys are implied. Names/types/PK/nullability/FK are source-derived; column business semantics are intentionally not guessed.

## F02 simulation admission

Source: `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f02_schema.py` · blob `6cc8bef382b91b583f295f1449488cb0dea3a45c` · SHA-256 `527def199f1aa4b752b7955be7fe8842f213b80b3e322f847a70320047ef97c3`.

### `iot_binding_revision`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `binding_revision` INTEGER NOT NULL PK4, `tenant_id` TEXT NOT NULL, `status` TEXT NOT NULL, `created_at_utc` TEXT NOT NULL, `superseded_at_utc` TEXT.
Foreign keys: mode → iot_node.mode, environment → iot_node.environment, node_id → iot_node.node_id, tenant_id → iot_node.tenant_id.

### `iot_boot`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `boot_id` TEXT NOT NULL PK4, `state` TEXT NOT NULL, `created_at_utc` TEXT NOT NULL, `superseded_at_utc` TEXT, `cursor_manifest_version` INTEGER NOT NULL.
Foreign keys: mode → iot_node.mode, environment → iot_node.environment, node_id → iot_node.node_id.

### `iot_channel`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `channel_id` TEXT NOT NULL PK4, `created_at_utc` TEXT NOT NULL.
Foreign keys: mode → iot_node.mode, environment → iot_node.environment, node_id → iot_node.node_id.

### `iot_channel_grant`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `binding_revision` INTEGER NOT NULL PK4, `channel_id` TEXT NOT NULL PK5, `grant_kind` TEXT NOT NULL PK6, `status` TEXT NOT NULL.
Foreign keys: mode → iot_channel_revision.mode, environment → iot_channel_revision.environment, node_id → iot_channel_revision.node_id, binding_revision → iot_channel_revision.binding_revision, channel_id → iot_channel_revision.channel_id.

### `iot_channel_revision`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `binding_revision` INTEGER NOT NULL PK4, `channel_id` TEXT NOT NULL PK5, `tenant_id` TEXT NOT NULL, `farm_key` TEXT NOT NULL, `plot_key` TEXT NOT NULL, `measurement_type` TEXT, `declared_unit` TEXT, `method` TEXT, `calibration_ref` TEXT, `verification_status` TEXT NOT NULL, `status` TEXT NOT NULL.
Foreign keys: mode → iot_plot.mode, environment → iot_plot.environment, tenant_id → iot_plot.tenant_id, farm_key → iot_plot.farm_key, plot_key → iot_plot.plot_key, mode → iot_channel.mode, environment → iot_channel.environment, node_id → iot_channel.node_id, channel_id → iot_channel.channel_id, mode → iot_binding_revision.mode, environment → iot_binding_revision.environment, node_id → iot_binding_revision.node_id, binding_revision → iot_binding_revision.binding_revision, tenant_id → iot_binding_revision.tenant_id.

### `iot_credential_ref`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `credential_version` INTEGER NOT NULL PK4, `principal_ref` TEXT NOT NULL, `status` TEXT NOT NULL, `created_at_utc` TEXT NOT NULL, `revoked_at_utc` TEXT.
Foreign keys: mode → iot_node.mode, environment → iot_node.environment, node_id → iot_node.node_id.

### `iot_deployment`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `status` TEXT NOT NULL, `created_at_utc` TEXT NOT NULL.
Foreign keys: none declared.

### `iot_event`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `boot_id` TEXT NOT NULL PK4, `stream` TEXT NOT NULL PK5, `sequence` INTEGER NOT NULL PK6, `event_id` TEXT NOT NULL, `protocol_version` TEXT NOT NULL, `content_sha256` TEXT NOT NULL, `session_id` TEXT NOT NULL, `credential_version` INTEGER NOT NULL, `binding_revision` INTEGER NOT NULL, `tenant_id` TEXT NOT NULL, `farm_key` TEXT, `plot_key` TEXT, `kind` TEXT NOT NULL, `raw_utf8` BLOB NOT NULL, `received_at_utc` TEXT NOT NULL, `disposition` TEXT NOT NULL.
Foreign keys: mode → iot_plot.mode, environment → iot_plot.environment, tenant_id → iot_plot.tenant_id, farm_key → iot_plot.farm_key, plot_key → iot_plot.plot_key, mode → iot_binding_revision.mode, environment → iot_binding_revision.environment, node_id → iot_binding_revision.node_id, binding_revision → iot_binding_revision.binding_revision, tenant_id → iot_binding_revision.tenant_id, mode → iot_session.mode, environment → iot_session.environment, node_id → iot_session.node_id, session_id → iot_session.session_id, boot_id → iot_session.boot_id, credential_version → iot_session.credential_version, binding_revision → iot_session.binding_revision, mode → iot_stream_cursor.mode, environment → iot_stream_cursor.environment, node_id → iot_stream_cursor.node_id, boot_id → iot_stream_cursor.boot_id, stream → iot_stream_cursor.stream.

### `iot_heartbeat`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `boot_id` TEXT NOT NULL PK4, `stream` TEXT NOT NULL PK5, `sequence` INTEGER NOT NULL PK6, `binding_revision` INTEGER NOT NULL, `status` TEXT NOT NULL, `firmware_version` TEXT, `sent_at_wire` TEXT NOT NULL, `sent_at_utc` TEXT NOT NULL, `received_at_utc` TEXT NOT NULL.
Foreign keys: mode → iot_event.mode, environment → iot_event.environment, node_id → iot_event.node_id, boot_id → iot_event.boot_id, stream → iot_event.stream, sequence → iot_event.sequence, binding_revision → iot_event.binding_revision.

### `iot_ingest_attempt`

`attempt_id` TEXT NOT NULL PK1, `mode` TEXT NOT NULL, `environment` TEXT NOT NULL, `node_id` TEXT, `session_id` TEXT, `boot_id` TEXT, `stream` TEXT, `sequence` INTEGER, `event_id` TEXT, `content_sha256` TEXT, `received_at_utc` TEXT NOT NULL, `disposition` TEXT NOT NULL, `reason_code` TEXT NOT NULL, `accepted_event_key` TEXT, `accepted_node_id` TEXT, `accepted_boot_id` TEXT, `accepted_stream` TEXT, `accepted_sequence` INTEGER.
Foreign keys: mode → iot_event.mode, environment → iot_event.environment, accepted_node_id → iot_event.node_id, accepted_boot_id → iot_event.boot_id, accepted_stream → iot_event.stream, accepted_sequence → iot_event.sequence, mode → iot_deployment.mode, environment → iot_deployment.environment.

### `iot_node`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `tenant_id` TEXT NOT NULL, `node_role` TEXT NOT NULL, `lifecycle` TEXT NOT NULL, `inventory_ref` TEXT, `created_at_utc` TEXT NOT NULL.
Foreign keys: mode → iot_tenant.mode, environment → iot_tenant.environment, tenant_id → iot_tenant.tenant_id.

### `iot_node_grant`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `binding_revision` INTEGER NOT NULL PK4, `grant_kind` TEXT NOT NULL PK5, `status` TEXT NOT NULL.
Foreign keys: mode → iot_binding_revision.mode, environment → iot_binding_revision.environment, node_id → iot_binding_revision.node_id, binding_revision → iot_binding_revision.binding_revision.

### `iot_observation`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `boot_id` TEXT NOT NULL PK4, `stream` TEXT NOT NULL PK5, `sequence` INTEGER NOT NULL PK6, `channel_id` TEXT NOT NULL PK7, `binding_revision` INTEGER NOT NULL, `tenant_id` TEXT NOT NULL, `farm_key` TEXT NOT NULL, `plot_key` TEXT NOT NULL, `measurement_type` TEXT, `wire_value` REAL NOT NULL, `wire_unit` TEXT NOT NULL, `method` TEXT, `quality` TEXT NOT NULL, `provenance` TEXT NOT NULL, `calibration_ref` TEXT, `verification_status` TEXT NOT NULL, `observed_at_wire` TEXT NOT NULL, `observed_at_utc` TEXT NOT NULL, `received_at_utc` TEXT NOT NULL, `normalization_status` TEXT NOT NULL, `normalized_value` REAL, `normalized_unit` TEXT, `calibration_profile_id` TEXT, `calibration_profile_version` TEXT.
Foreign keys: mode → iot_plot.mode, environment → iot_plot.environment, tenant_id → iot_plot.tenant_id, farm_key → iot_plot.farm_key, plot_key → iot_plot.plot_key, mode → iot_channel_revision.mode, environment → iot_channel_revision.environment, node_id → iot_channel_revision.node_id, binding_revision → iot_channel_revision.binding_revision, channel_id → iot_channel_revision.channel_id, tenant_id → iot_channel_revision.tenant_id, farm_key → iot_channel_revision.farm_key, plot_key → iot_channel_revision.plot_key, mode → iot_event.mode, environment → iot_event.environment, node_id → iot_event.node_id, boot_id → iot_event.boot_id, stream → iot_event.stream, sequence → iot_event.sequence, binding_revision → iot_event.binding_revision, tenant_id → iot_event.tenant_id, farm_key → iot_event.farm_key, plot_key → iot_event.plot_key.

### `iot_plot`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `tenant_id` TEXT NOT NULL PK3, `farm_key` TEXT NOT NULL PK4, `plot_key` TEXT NOT NULL PK5, `status` TEXT NOT NULL.
Foreign keys: mode → iot_tenant.mode, environment → iot_tenant.environment, tenant_id → iot_tenant.tenant_id.

### `iot_registry_audit`

`audit_id` TEXT NOT NULL PK1, `mode` TEXT NOT NULL, `environment` TEXT NOT NULL, `node_id` TEXT, `action` TEXT NOT NULL, `actor_ref` TEXT NOT NULL, `occurred_at_utc` TEXT NOT NULL, `details_json` TEXT NOT NULL.
Foreign keys: mode → iot_node.mode, environment → iot_node.environment, node_id → iot_node.node_id, mode → iot_deployment.mode, environment → iot_deployment.environment.

### `iot_resource_binding`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `binding_revision` INTEGER NOT NULL PK4, `tenant_id` TEXT NOT NULL, `farm_key` TEXT NOT NULL, `plot_key` TEXT NOT NULL, `resource_type` TEXT NOT NULL PK5, `resource_key` TEXT NOT NULL PK6, `window_id` TEXT NOT NULL, `status` TEXT NOT NULL.
Foreign keys: mode → iot_plot.mode, environment → iot_plot.environment, tenant_id → iot_plot.tenant_id, farm_key → iot_plot.farm_key, plot_key → iot_plot.plot_key, mode → iot_binding_revision.mode, environment → iot_binding_revision.environment, node_id → iot_binding_revision.node_id, binding_revision → iot_binding_revision.binding_revision, tenant_id → iot_binding_revision.tenant_id.

### `iot_resource_grant`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `binding_revision` INTEGER NOT NULL PK4, `resource_type` TEXT NOT NULL PK5, `resource_key` TEXT NOT NULL PK6, `grant_kind` TEXT NOT NULL PK7, `status` TEXT NOT NULL.
Foreign keys: mode → iot_resource_binding.mode, environment → iot_resource_binding.environment, node_id → iot_resource_binding.node_id, binding_revision → iot_resource_binding.binding_revision, resource_type → iot_resource_binding.resource_type, resource_key → iot_resource_binding.resource_key.

### `iot_schema_meta`

`component` TEXT NOT NULL PK1, `version` INTEGER NOT NULL, `migrated_at_utc` TEXT NOT NULL.
Foreign keys: none declared.

### `iot_sequence_gap`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `boot_id` TEXT NOT NULL PK4, `stream` TEXT NOT NULL PK5, `first_missing` INTEGER NOT NULL PK6, `last_missing` INTEGER NOT NULL PK7, `detected_by_sequence` INTEGER NOT NULL, `detected_at_utc` TEXT NOT NULL.
Foreign keys: mode → iot_stream_cursor.mode, environment → iot_stream_cursor.environment, node_id → iot_stream_cursor.node_id, boot_id → iot_stream_cursor.boot_id, stream → iot_stream_cursor.stream.

### `iot_session`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `session_id` TEXT NOT NULL PK4, `boot_id` TEXT NOT NULL, `credential_version` INTEGER NOT NULL, `binding_revision` INTEGER NOT NULL, `state` TEXT NOT NULL, `created_at_utc` TEXT NOT NULL, `superseded_at_utc` TEXT.
Foreign keys: mode → iot_binding_revision.mode, environment → iot_binding_revision.environment, node_id → iot_binding_revision.node_id, binding_revision → iot_binding_revision.binding_revision, mode → iot_credential_ref.mode, environment → iot_credential_ref.environment, node_id → iot_credential_ref.node_id, credential_version → iot_credential_ref.credential_version, mode → iot_boot.mode, environment → iot_boot.environment, node_id → iot_boot.node_id, boot_id → iot_boot.boot_id.

### `iot_stream_cursor`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `boot_id` TEXT NOT NULL PK4, `stream` TEXT NOT NULL PK5, `last_sequence` INTEGER, `initialized_at_utc` TEXT NOT NULL.
Foreign keys: mode → iot_boot.mode, environment → iot_boot.environment, node_id → iot_boot.node_id, boot_id → iot_boot.boot_id.

### `iot_tenant`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `tenant_id` TEXT NOT NULL PK3, `status` TEXT NOT NULL.
Foreign keys: mode → iot_deployment.mode, environment → iot_deployment.environment.

## F02-C status projection

Source: `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f02c_schema.py` · blob `aa5e130f055ec3cd702a89a9c9f4a67f3249c2ba` · SHA-256 `dadc2dbc3ba3ff8387694ce6a2d9bd958629a120ad33791b8692eceaf68b78dc`.

### `f02c_channel_freshness`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `channel_id` TEXT NOT NULL PK4, `tenant_id` TEXT NOT NULL, `farm_key` TEXT NOT NULL, `plot_key` TEXT NOT NULL, `measurement_type` TEXT, `freshness` TEXT NOT NULL, `reason_code` TEXT NOT NULL, `selected_boot_id` TEXT, `selected_sequence` INTEGER, `selected_event_id` TEXT, `selected_received_at_utc` TEXT, `selected_observed_at_utc` TEXT, `selected_normalized_value` REAL, `selected_normalized_unit` TEXT, `selected_binding_revision` INTEGER, `selected_event_identity` TEXT, `selected_quality` TEXT, `selected_verification_status` TEXT, `selected_profile_id` TEXT, `selected_profile_version` TEXT, `current_available` INTEGER NOT NULL, `last_known_observed_at_utc` TEXT, `last_known_normalized_value` REAL, `last_known_normalized_unit` TEXT, `last_known_boot_id` TEXT, `last_known_sequence` INTEGER, `last_attempt_normalization` TEXT, `last_attempt_received_at_utc` TEXT, `policy_id` TEXT NOT NULL, `policy_version` INTEGER NOT NULL, `evaluated_at_utc` TEXT NOT NULL.
Foreign keys: none declared.

### `f02c_device_claim`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `claim_kind` TEXT NOT NULL PK4, `channel_id` TEXT NOT NULL PK5, `claimed_value` TEXT NOT NULL, `authority` TEXT NOT NULL, `source_boot_id` TEXT, `source_sequence` INTEGER, `source_timestamp` TEXT, `receipt_timestamp` TEXT NOT NULL, `session_id` TEXT, `credential_version` INTEGER.
Foreign keys: none declared.

### `f02c_evaluation_cycle`

`cycle_id` TEXT NOT NULL PK3, `mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `started_at_utc` TEXT NOT NULL, `finished_at_utc` TEXT, `outcome` TEXT NOT NULL, `reason_code` TEXT, `nodes_evaluated` INTEGER NOT NULL, `channels_evaluated` INTEGER NOT NULL, `clock_regressed` INTEGER NOT NULL, `policy_id` TEXT, `policy_version` INTEGER.
Foreign keys: none declared.

### `f02c_node_liveness`

`mode` TEXT NOT NULL PK1, `environment` TEXT NOT NULL PK2, `node_id` TEXT NOT NULL PK3, `tenant_id` TEXT NOT NULL, `liveness` TEXT NOT NULL, `reason_code` TEXT NOT NULL, `last_accepted_receipt_at_utc` TEXT, `last_accepted_event_id` TEXT, `session_id` TEXT, `boot_id` TEXT, `binding_revision` INTEGER, `policy_id` TEXT NOT NULL, `policy_version` INTEGER NOT NULL, `evaluated_at_utc` TEXT NOT NULL.
Foreign keys: none declared.

### `f02c_policy_registry`

`policy_id` TEXT NOT NULL PK1, `version` INTEGER NOT NULL PK2, `configuration_digest` TEXT NOT NULL, `qualification` TEXT NOT NULL, `approved` INTEGER NOT NULL, `registered_at_utc` TEXT NOT NULL.
Foreign keys: none declared.

### `f02c_projection_meta`

`component` TEXT NOT NULL PK1, `version` INTEGER NOT NULL, `installed_at_utc` TEXT NOT NULL, `clock_high_water_utc` TEXT.
Foreign keys: none declared.

## F03 isolated command ledger

Source: `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/f03_schema.py` · blob `076f9773d4ff9afdd050f250f118ee499b5c8883` · SHA-256 `6e49a1edcc5bc84d392b6417f819ae7f4ee0f011f3ba24d7f1b3c170113e8eae`.

### `f03_command_ledger`

`command_id` TEXT NOT NULL PK1, `request_id` TEXT NOT NULL, `request_digest` TEXT NOT NULL, `mode` TEXT NOT NULL, `environment` TEXT NOT NULL, `tenant_id` TEXT NOT NULL, `farm` TEXT NOT NULL, `plot` TEXT NOT NULL, `node_id` TEXT NOT NULL, `device_id` TEXT NOT NULL, `resource_type` TEXT NOT NULL, `resource_key` TEXT NOT NULL, `window_id` TEXT, `intent` TEXT NOT NULL, `parameters_json` TEXT NOT NULL, `operation_id` TEXT NOT NULL, `operation_version` INTEGER NOT NULL, `command_sha256` TEXT NOT NULL, `wire_sha256` TEXT, `wire_payload` BLOB, `wire_payload_sha256` TEXT, `wire_bound_at_utc` TEXT, `wire_authority_revision` INTEGER, `wire_session_id` TEXT, `wire_credential_id` TEXT, `wire_device_id` TEXT, `wire_issuer_node` TEXT, `wire_scope` TEXT, `expires_at_utc` TEXT NOT NULL, `authorized_at_utc` TEXT, `authorization_provenance` TEXT NOT NULL, `authorization_reference` TEXT NOT NULL, `disposition` TEXT NOT NULL, `created_at_utc` TEXT NOT NULL.
Foreign keys: none declared.

### `f03_command_outbox`

`command_id` TEXT NOT NULL PK1, `attempt_no` INTEGER NOT NULL PK2, `state` TEXT NOT NULL, `claimed_at_utc` TEXT, `sent_at_utc` TEXT, `failure_reason` TEXT, `owner_token` TEXT, `reserved_at_utc` TEXT, `reserved_by` TEXT.
Foreign keys: command_id → f03_command_ledger.command_id.

### `f03_current_authority`

`node_id` TEXT NOT NULL PK1, `device_id` TEXT NOT NULL, `boot_id` TEXT NOT NULL, `session_id` TEXT NOT NULL, `credential_id` TEXT NOT NULL, `binding_revision` INTEGER NOT NULL, `authority_revision` INTEGER NOT NULL PK2, `effective_at_utc` TEXT NOT NULL, `superseded_at_utc` TEXT.
Foreign keys: none declared.

### `f03_dispatch_attempt`

`command_id` TEXT NOT NULL PK1, `attempt_no` INTEGER NOT NULL PK2, `decided_at_utc` TEXT NOT NULL, `decision` TEXT NOT NULL, `reason_code` TEXT NOT NULL, `history` TEXT, `seq` INTEGER NOT NULL PK3.
Foreign keys: command_id → f03_command_outbox.command_id, attempt_no → f03_command_outbox.attempt_no.

### `f03_domain_link`

`command_id` TEXT NOT NULL PK1, `operation_id` TEXT, `resource_key` TEXT NOT NULL, `event_id` TEXT NOT NULL, `resolved` INTEGER NOT NULL, `duplicate` INTEGER NOT NULL, `linked_at_utc` TEXT NOT NULL.
Foreign keys: command_id → f03_command_ledger.command_id.

### `f03_ledger_meta`

`component` TEXT NOT NULL PK1, `schema_version` INTEGER NOT NULL, `installed_at_utc` TEXT NOT NULL, `environment` TEXT NOT NULL, `trusted_high_water_utc` TEXT.
Foreign keys: none declared.

### `f03_operation_inbox`

`receipt_id` TEXT NOT NULL PK1, `kind` TEXT NOT NULL, `command_id` TEXT NOT NULL, `command_sha256` TEXT NOT NULL, `payload_json` TEXT NOT NULL, `payload_sha256` TEXT NOT NULL, `received_at_utc` TEXT NOT NULL, `applied` INTEGER NOT NULL.
Foreign keys: command_id → f03_command_ledger.command_id.

### `f03_preparation_intent`

`request_id` TEXT NOT NULL PK1, `environment` TEXT NOT NULL, `resource_key` TEXT NOT NULL, `event_id` TEXT NOT NULL, `domain_operation_id` TEXT, `domain_operation_version` INTEGER, `authorized_runtime_s` REAL, `authorization_json` TEXT, `command_id` TEXT, `expires_at_utc` TEXT, `abandoned_at_utc` TEXT, `state` TEXT NOT NULL, `created_at_utc` TEXT NOT NULL, `updated_at_utc` TEXT NOT NULL.
Foreign keys: none declared.

## Backend GreenhouseStore literal DDL

Source: `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/services/persistence.py` · blob `18cba2a37597fe061242392793b1277768287f76` · SHA-256 `6e13f02d92180180ffd7352f9ec71cff7c9cfdff6bebf9e05723c328e25827e9`.

### `irrigation_events`

`event_id` TEXT PK1, `state_key` TEXT NOT NULL, `timestamp_utc` TEXT NOT NULL, `payload` TEXT NOT NULL.
Foreign keys: state_key → irrigation_states.state_key.

### `irrigation_states`

`state_key` TEXT PK1, `crop` TEXT NOT NULL, `medium` TEXT NOT NULL, `method` TEXT NOT NULL, `payload` TEXT NOT NULL, `updated_at` TEXT NOT NULL.
Foreign keys: none declared.

### `light_samples`

`kind` TEXT NOT NULL PK1, `timestamp_utc` TEXT NOT NULL PK2, `farm` TEXT NOT NULL PK3, `plot` TEXT NOT NULL PK4, `payload` TEXT NOT NULL, `created_at` TEXT NOT NULL.
Foreign keys: none declared.

### `light_samples_mig`

`kind` TEXT NOT NULL PK1, `timestamp_utc` TEXT NOT NULL PK2, `farm` TEXT NOT NULL PK3, `plot` TEXT NOT NULL PK4, `payload` TEXT NOT NULL, `created_at` TEXT NOT NULL.
Foreign keys: none declared.

### `pump_measurement_provenance`

`receipt_id` TEXT NOT NULL PK1, `run_command_id` TEXT NOT NULL, `stop_command_id` TEXT NOT NULL, `authorization_id` TEXT NOT NULL, `version` INTEGER NOT NULL, `raw_message` BLOB NOT NULL, `evidence_json` TEXT NOT NULL, `evidence_sha256` TEXT NOT NULL.
Foreign keys: authorization_id → pump_stop_publication_consumptions.authorization_id.

### `pump_simulation_cycles`

`resource_key` TEXT NOT NULL PK1, `cycle_number` INTEGER NOT NULL PK2, `status` TEXT NOT NULL, `budget_ml` REAL NOT NULL, `wait_s` REAL NOT NULL, `opened_at` TEXT NOT NULL, `closed_at` TEXT, `completion_reason` TEXT, `unresolved_uncertainty_ml` REAL NOT NULL, `notes` TEXT.
Foreign keys: none declared.

### `pump_simulation_events`

`event_id` TEXT PK1, `operation_id` TEXT NOT NULL, `resource_key` TEXT NOT NULL, `event_type` TEXT NOT NULL, `expected_version` INTEGER NOT NULL, `timestamp_utc` TEXT NOT NULL, `outcome` TEXT NOT NULL, `cycle_number` INTEGER NOT NULL, `payload` TEXT NOT NULL.
Foreign keys: operation_id → pump_simulation_operations.operation_id.

### `pump_simulation_operations`

`operation_id` TEXT PK1, `resource_key` TEXT NOT NULL, `farm` TEXT, `plot` TEXT, `crop` TEXT NOT NULL, `medium` TEXT NOT NULL, `method` TEXT NOT NULL, `environment` TEXT NOT NULL, `status` TEXT NOT NULL, `version` INTEGER NOT NULL, `proposed_dose_ml` REAL NOT NULL, `estimated_run_s` REAL NOT NULL, `nominal_flow_ml_per_min` REAL NOT NULL, `reservation_ml` REAL NOT NULL, `delivered_ml` REAL NOT NULL, `uncertain_ml` REAL NOT NULL, `created_by_event_id` TEXT NOT NULL, `created_at` TEXT NOT NULL, `updated_at` TEXT NOT NULL, `cycle_number` INTEGER NOT NULL, `payload` TEXT NOT NULL.
Foreign keys: none declared.

### `pump_simulation_policies`

`resource_key` TEXT PK1, `max_daily_ml` REAL NOT NULL, `max_cycle_ml` REAL NOT NULL, `max_run_s` REAL NOT NULL, `nominal_flow_ml_per_min` REAL NOT NULL, `tolerance_pct` REAL NOT NULL, `configured_by_event_id` TEXT NOT NULL, `configured_at` TEXT NOT NULL, `changes_audit` TEXT NOT NULL.
Foreign keys: none declared.

### `pump_stop_admissions`

`authorization_id` TEXT NOT NULL PK1, `admission_digest` TEXT NOT NULL.
Foreign keys: authorization_id → pump_stop_authorizations.authorization_id.

### `pump_stop_authorizations`

`authorization_id` TEXT NOT NULL PK1, `request_key` TEXT NOT NULL, `run_command_id` TEXT NOT NULL, `device_operation_id` TEXT NOT NULL, `domain_operation_id` TEXT NOT NULL, `owner_version` INTEGER NOT NULL, `creation_event_id` TEXT NOT NULL, `resource_key` TEXT NOT NULL, `deployment_mode` TEXT NOT NULL, `deployment_environment` TEXT NOT NULL, `tenant_id` TEXT NOT NULL, `node_id` TEXT NOT NULL, `issuance_session_id` TEXT NOT NULL, `expires_at_utc` TEXT NOT NULL, `request_digest` TEXT NOT NULL, `state` TEXT NOT NULL, `created_at_utc` TEXT NOT NULL.
Foreign keys: domain_operation_id → pump_simulation_operations.operation_id.

### `pump_stop_command_bindings`

`authorization_id` TEXT NOT NULL PK1, `command_id` TEXT NOT NULL, `wire_sha256` TEXT NOT NULL, `authority_revision` INTEGER NOT NULL, `session_id` TEXT NOT NULL, `bound_at_utc` TEXT NOT NULL.
Foreign keys: authorization_id → pump_stop_authorizations.authorization_id.

### `pump_stop_publication_admissions`

`authorization_id` TEXT NOT NULL PK1, `command_id` TEXT NOT NULL, `wire_sha256` TEXT NOT NULL, `wrapper_sha256` TEXT NOT NULL, `attempt_no` INTEGER NOT NULL, `owner_token_sha256` TEXT NOT NULL, `reserved_at_utc` TEXT NOT NULL, `admitted_at_utc` TEXT NOT NULL.
Foreign keys: authorization_id → pump_stop_publication_intents.authorization_id.

### `pump_stop_publication_consumptions`

`authorization_id` TEXT NOT NULL PK1, `command_id` TEXT NOT NULL, `consumed_at_utc` TEXT NOT NULL.
Foreign keys: authorization_id → pump_stop_publication_admissions.authorization_id.

### `pump_stop_publication_intents`

`authorization_id` TEXT NOT NULL PK1, `attempt_no` INTEGER NOT NULL, `owner_token_sha256` TEXT NOT NULL, `entered_at_utc` TEXT NOT NULL.
Foreign keys: authorization_id → pump_stop_command_bindings.authorization_id.

### `pump_stop_receipt_provenance`

`receipt_id` TEXT NOT NULL PK1, `command_id` TEXT NOT NULL, `version` INTEGER NOT NULL, `raw_message` BLOB NOT NULL, `evidence_json` TEXT NOT NULL, `evidence_sha256` TEXT NOT NULL, `authorization_id` TEXT NOT NULL.
Foreign keys: authorization_id → pump_stop_publication_consumptions.authorization_id.

### `vent_legacy_reconciliation`

`operation_id` TEXT PK1, `blocked_at` TEXT NOT NULL, `reason` TEXT NOT NULL.
Foreign keys: none declared.

### `vent_override_events`

`event_id` TEXT PK1, `override_id` TEXT NOT NULL, `event_type` TEXT NOT NULL, `version` INTEGER NOT NULL, `at` TEXT NOT NULL, `payload` TEXT NOT NULL.
Foreign keys: none declared.

### `vent_overrides`

`override_id` TEXT PK1, `farm` TEXT NOT NULL, `plot` TEXT NOT NULL, `scope` TEXT NOT NULL, `requested_position` TEXT NOT NULL, `operator` TEXT NOT NULL, `reason` TEXT NOT NULL, `status` TEXT NOT NULL, `version` INTEGER NOT NULL, `duration_s` REAL NOT NULL, `activated_at` TEXT NOT NULL, `expires_at` TEXT NOT NULL, `released_at` TEXT, `created_by_event_id` TEXT NOT NULL, `payload` TEXT NOT NULL.
Foreign keys: none declared.

### `vent_simulation_events`

`event_id` TEXT PK1, `operation_id` TEXT, `resource_key` TEXT NOT NULL, `event_type` TEXT NOT NULL, `expected_version` INTEGER NOT NULL, `timestamp_utc` TEXT NOT NULL, `outcome` TEXT NOT NULL, `payload` TEXT NOT NULL.
Foreign keys: none declared.

### `vent_simulation_operations`

`operation_id` TEXT PK1, `resource_key` TEXT NOT NULL, `farm` TEXT, `plot` TEXT, `status` TEXT NOT NULL, `version` INTEGER NOT NULL, `desired_state` TEXT NOT NULL, `previous_reported_state` TEXT NOT NULL, `created_by_event_id` TEXT NOT NULL, `created_at` TEXT NOT NULL, `ack_at` TEXT, `movement_started_at` TEXT, `result_pending_at` TEXT, `confirmed_at` TEXT, `expired_at` TEXT, `failed_at` TEXT, `cancelled_at` TEXT, `payload` TEXT NOT NULL.
Foreign keys: none declared.

### `vent_simulation_states`

`resource_key` TEXT PK1, `farm` TEXT, `plot` TEXT, `reported_state` TEXT NOT NULL, `reported_quality` TEXT NOT NULL, `initialization_timestamp` TEXT NOT NULL, `last_confirmed_transition_at` TEXT, `desired_state` TEXT, `active_command_identity` TEXT, `active_ventilation_reasons` TEXT, `state_version` INTEGER NOT NULL, `policy_identity` TEXT, `updated_at` TEXT NOT NULL, `payload` TEXT NOT NULL.
Foreign keys: none declared.
