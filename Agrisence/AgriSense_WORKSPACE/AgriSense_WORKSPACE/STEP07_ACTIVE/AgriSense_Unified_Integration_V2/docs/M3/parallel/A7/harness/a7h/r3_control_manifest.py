"""A7-CP01-R3-B: derive the committed authoritative control manifest from actual source.

The manifest is generated, never hand-written and never fabricated to hit a target total. It reads
the real test modules, extracts the control ids each test node actually records, and attaches the
declared semantics that the verifier enforces. Regenerating it against a changed source tree
therefore changes the manifest, which is the point: the manifest is an assertion about source.

Usage:
    python3 -m a7h.r3_control_manifest --write <path>
    python3 -m a7h.r3_control_manifest --print
"""

from __future__ import annotations

import copy

import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

HARNESS_ROOT = Path(__file__).resolve().parent.parent
TESTS = HARNESS_ROOT / "tests"

SCHEMA = "a7-r3-control-manifest/1"

#: Optional recorded collection. When set, the manifest is derived from that exact population rather
#: than from a fresh collection, so it can be regenerated against the tree a run actually executed.
COLLECTION_FILE_INPUT = os.environ.get("A7_PYTEST_COLLECTION", "")

# Families are assigned from the control-id prefix and the owning module, which is a fact about the
# existing accepted suite rather than a design preference.
FAMILY_BY_MODULE = {
    "test_01_baseline.py": "ordinary_path_baseline",
    "test_02_propagation.py": "publisher_principal_propagation",
    "test_03_negatives.py": "authorization_and_identity_negatives",
    "test_04_tls.py": "tls_and_mtls_profiles",
    "test_05_property_faults.py": "property_mode_fault_containment",
    "test_06_private_root.py": "private_root_assignment",
    "test_07_acl_preflight.py": "acl_preflight",
    "test_08_f01_vectors.py": "canonical_f01_vectors",
    "test_09_qos.py": "qos_semantics",
    "test_10_retention.py": "retention_and_expiry",
    "test_11_vector_transport.py": "canonical_vector_transport",
    "test_12_supported_profile.py": "supported_profile",
    "test_13_supported_tls.py": "selected_tls_lifecycle",
    "test_14_g01_process_identity.py": "process_identity_discrepancy",
    "test_15_r2_end_to_end_policy.py": "end_to_end_policy",
    "test_16_r2r1_residual_correction.py": "residual_correction",
    "test_17_r2r1_evidence_emission.py": "evidence_emission",
    "test_18_r2r2_final_narrow_closure.py": "final_narrow_closure",
    "test_19_r2r2_field_level.py": "field_level_attribution",
    "test_20_r3_runner_engineering.py": "runner_engineering",
    # These were previously absent from the map and fell through to "unclassified", which is not a
    # family: an unclassified control cannot be reasoned about as a group and its applicable
    # transport profile was never stated.
    "test_21_r3r1_connected_corrections.py": "connected_runner_correction",
}

#: Where a control's evidence lives, and what its content must show. These are the checks the
#: verifier applies: a path is only listed here when the run really produces that artifact for that
#: control, so an entry that names a file nobody writes would fail every time rather than quietly
#: passing. Every control that appears in the accepted verified run is covered.
EVIDENCE_CHECKS: dict[str, dict[str, Any]] = {
    "A7-N28": {
        "artifact": "boundaries/n28/journal.jsonl",
        "checks": [
            {"check": "principal", "record_type": "message",
             "field": "decision.trusted.trusted_principal", "expect": "synth-principal-vec-cam"},
            {"check": "topic_identity", "record_type": "message",
             "where": {"decision.admitted": True},
             "origin_field": "decision.trusted.trusted_source_topic",
             "receiver_field": "observed.topic", "expect_receiver_prefix": "a7/trusted/"},
            {"check": "payload_identity", "record_type": "message",
             "where": {"decision.admitted": True}},
            {"check": "journal_occurrence", "record_type": "message", "expect_count": 2},
            {"check": "boundary_decision", "record_type": "message", "expect_admitted": None},
        ],
    },
}


# --------------------------------------------------------------------------------------------
# Derived contracts: the evidence a control already produced
# --------------------------------------------------------------------------------------------
#: Observations the *accepted* run records carry for controls that had no contract at all. Each
#: entry is a key/value present and identical in at least two accepted records for that control, so
#: the value is a fact about the control rather than one run's accident. A control whose accepted
#: records disagree, or which has only one record, is deliberately absent: a single observation is a
#: sample, not a contract.
DERIVED_OBSERVATIONS: dict[str, dict[str, Any]] = {
    "A7-B01": {"broker_plugin_loaded": False, "decision_stage": "trusted_context.principal_present", "principal_metadata_present": False, "raw_bytes_preserved": True},
    "A7-B02": {"decision_stage": "trusted_context.principal_present", "forgery_delivered_verbatim": True},
    "A7-E01": {"build_exit": 0, "injected_failures": 6, "observed_allocation_failure": False, "probe_exit": 0},
    "A7-P01": {"admitted": True, "envelope_topic": "a7/trusted/a7/v1/synth-tenant-alpha/synth-node-a/telemetry", "raw_bytes_match_publisher": True, "raw_bytes_sha256": "f42da2be0087007d139847ec8e0d50a49e590bc3f1f7e9e714f022e1e5c52015", "trusted_node_id": "synth-node-a", "trusted_principal": "synth-principal-dev-a", "trusted_tenant_id": "synth-tenant-alpha"},
    "A7-P02": {"admitted": True, "distinct_from_device_a": True, "trusted_node_id": "synth-node-b", "trusted_principal": "synth-principal-dev-b", "trusted_tenant_id": "synth-tenant-alpha"},
    "A7-P03": {"admitted": True, "cross_tenant_distinct": True, "trusted_node_id": "synth-node-c", "trusted_principal": "synth-principal-dev-c", "trusted_tenant_id": "synth-tenant-beta"},
    "A7-P04": {"cross_contamination": False},
    "A7-P05": {"admitted": True, "raw_payload_delivered_untouched": True, "topic_relocated": False, "trusted_principal": "synth-principal-dev-a"},
    "A7-P06": {"broker_injected_properties": 1, "decision_stage": "trusted_context.envelope_structure", "principal_reached_receiver": False, "receiver_protocol": "v311"},
    "A7-P07": {"forged_principal_effective": False, "trusted_principal": "synth-principal-dev-a"},
    "A7-P08": {"admitted": True, "authenticated_principal": "synth-principal-dev-a", "client_id_used_for_authorization": False, "presented_client_id": "a7-dev-b-1", "trusted_principal": "synth-principal-dev-a"},
    "A7-P09": {"raw_bytes_preserved": True},
    "A7-Q02": {"actual_protocol_retransmission": False, "intentional_republication": True},
    "A7-R01": {"raw_sha256": "c42afebaa3d3c4a47c320aa53209977447e4148f6d8bb9ccc4647de382e5c03b", "retained_delivery": True},
    "A7-R02": {"early_retained_received": True, "expired_received_by_late_subscriber": False, "expiry_interval_seconds": 3, "live_sentinel_received": True},
    "A7-R03": {"adverse_retained_command_delivered": True, "physical_actuation": False},
    "A7-T01": {"raw_sha256": "138a3b7cbd08d5c5d268b3feca5de49b8d1ee8f20492b198f3bf54e888f7be57"},
    "A7-T05": {"certificate_principal": "synth-principal-dev-a", "connect_username": "synth-principal-dev-b"},
    "A7-V01": {"accepts": 32, "rejects": 19, "selected_version": "f01-msg/3.0", "vector_count": 51},
    "A7-V02": {"expected_version": "f01-msg/3.0"},
    "A7-V03": {"count": 51},
}


# Declared semantics for controls whose PASS string is not sufficient. Every entry here encodes a
# domain fact that a producer could otherwise fake by writing PASS.
SEMANTICS: dict[str, dict[str, Any]] = {
    "A7-R2R1-G01b": {
        "semantic_rules": [
            {"rule": "puback_is_authorization_denial", "field": "puback_codes"},
        ],
    },
    "A7-R2R2-G06": {
        "required_observations": {"denied_count": 6},
        "semantic_rules": [
            {"rule": "puback_is_authorization_denial", "field": "puback_codes"},
            {"rule": "puback_zero_is_not_admission", "field": "permitted_positive.puback_reason_code",
             "admission_field": "permitted_positive.admitted"},
            {"rule": "rejection_requires_stage", "field": "permitted_positive.admitted",
             "stage_field": "permitted_positive.boundary_stage",
             "allowed_stages": ["trusted_context.stream_capability"]},
        ],
    },
    "A7-R2R2-G03C": {
        "required_observations": {
            "causal_disposition": "EXPIRY_CAUSAL_VERIFICATION_ESTABLISHED",
        },
        "semantic_rules": [
            {"rule": "absence_requires_positive_control",
             "field": "causal_requirements.expiring_value_absent_late",
             "positive_control_field": "causal_requirements.late_reader_positive_control"},
        ],
    },
    "A7-Q01": {
        "semantic_rules": [
            {"rule": "qos_retransmission_distinct_from_republish"},
        ],
    },
    # ---- negative controls -------------------------------------------------
    # Each of these records an admission decision. "admitted is False" alone does not say the denial
    # happened where the control claims it did, so the attributable stage is required wherever a
    # control denies at the trusted context rather than at the broker.
    "A7-N01": {"required_observations": {"session_established": False},
               "semantic_rules": [{"rule": "puback_is_authorization_denial",
                                   "field": "conack_reason_code"}]},
    "A7-N02": {"semantic_rules": [{"rule": "puback_is_authorization_denial",
                                   "field": "conack_reason_code"}]},
    "A7-N03": {"semantic_rules": [{"rule": "puback_is_authorization_denial",
                                   "field": "conack_reason_code"}]},
    "A7-N04": {"required_observations": {"denied_payload_reached_boundary": False},
               "semantic_rules": [
                   {"rule": "puback_is_authorization_denial", "field": "puback_reason_code"},
                   {"rule": "absence_requires_positive_control",
                    "field": "denied_payload_reached_boundary",
                    "positive_control_field": "sentinel_delivered"}]},
    "A7-N05": {"required_observations": {"denied_payload_reached_boundary": False},
               "semantic_rules": [
                   {"rule": "puback_is_authorization_denial", "field": "puback_reason_code"},
                   {"rule": "absence_requires_positive_control",
                    "field": "denied_payload_reached_boundary",
                    "positive_control_field": "sentinel_delivered"}]},
    "A7-N06": {"required_observations": {"beta_reached_device": False},
               "semantic_rules": [{"rule": "absence_requires_positive_control",
                                   "field": "beta_reached_device",
                                   "positive_control_field": "own_positive_delivered"}]},
    "A7-N07": {"required_observations": {"adapter_ran_for_denied_topic": False,
                                         "denied_payload_reached_boundary": False},
               "semantic_rules": [
                   {"rule": "puback_is_authorization_denial", "field": "puback_reason_code"}]},
    "A7-N08": {"required_observations": {"device_envelopes_received": 0},
               "semantic_rules": [{"rule": "absence_requires_positive_control",
                                   "field": "device_envelopes_received",
                                   "positive_control_field": "boundary_received"}]},
    "A7-N09": {"required_observations": {"admitted": False}},
    "A7-N10": {"required_observations": {"admitted": False}},
    "A7-N11": {"required_observations": {"admitted": False}},
    "A7-N12": {"required_observations": {"admitted": False}},
    "A7-N13": {"required_observations": {"admitted": False}},
    "A7-N14": {"required_observations": {"admitted": False}},
    "A7-N15": {"required_observations": {"admitted": False}},
    "A7-N16": {"required_observations": {"admitted": False}},
    "A7-N17": {"required_observations": {"admitted": False}},
    "A7-N18": {"required_observations": {"admitted": False}},
    "A7-N19": {"required_observations": {"admitted": False}},
    "A7-N20": {"required_observations": {"admitted": False}},
    "A7-N21": {"required_observations": {"admitted": False}},
    "A7-N22": {"required_observations": {"admitted": False}},
    "A7-N23": {"required_observations": {"admitted": False, "f01_outcome": "accepted",
                                         "image_bytes_transported": False}},
    # Adverse observations, not prevention evidence. The broker admitted the forged principal's
    # publish *because* the tested defence was broken; what the record must show is that the trusted
    # adapter never ran for it. Requiring an admission stage here would dress a defence failure up
    # as a normal admission.
    "A7-N24": {"required_observations": {"admitted": True, "adapter_ran": False,
                                         "failure_mode": "trusted_namespace_write_acl_violated"}},
    "A7-N25": {"required_observations": {"admitted": True, "adapter_ran": False,
                                         "failure_mode": "property_mode_pattern_coverage_violated"}},
    "A7-N26": {"required_observations": {"admitted": False}},
    "A7-N27": {"required_observations": {"admitted": True, "f01_outcome": "accepted"},
               "semantic_rules": [{"rule": "admitted_requires_stage", "admission_field": "admitted",
                                   "stage_field": "decision_stage",
                                   "required_stage": "trusted_context.accepted"}]},
    # The camera admission on the selected supported TLS profile. Both directions are required on
    # the same listener, so a camera that is merely refused everything cannot pass.
    "A7-N28": {"required_observations": {"admitted": True, "f01_outcome": "accepted",
                                         "image_upload_admitted": False,
                                         "image_bytes_transported": False},
               "semantic_rules": [
                   {"rule": "admitted_requires_stage", "admission_field": "admitted",
                    "stage_field": "decision_stage", "required_stage": "trusted_context.accepted"},
                   {"rule": "selected_tls_transport_verified", "field": "tls_verify_mode",
                    "hostname_field": "tls_check_hostname", "listener_field": "listener_kind"}]},

    # ---- infrastructure and preflight --------------------------------------
    "A7-I01": {"required_observations": {"valid_root": True, "traversal_rejected": True,
                                         "world_readable_rejected": True,
                                         "symlink_rejected": True,
                                         "nonempty_rejected_without_overwrite": True}},
    "A7-C01": {"required_observations": {"rejected_mutations": 3}},
    # C02 records a broker attestation: the digests must actually be present, and their values are
    # checked against the artifacts by the producer's own attestation assertions rather than by this
    # manifest, which must not hardcode digests that change per run.
    "A7-C02": {"required_present": ["attestation.config_sha256", "attestation.acl_sha256",
                                    "attestation.password_file_sha256",
                                    "attestation.registry_sha256", "attestation.broker_sha256"]},
    "A7-C03": {"required_observations": {"broker_started": False}},
    "A7-C04": {"required_observations": {"post_start_mutation_seen": True,
                                         "broker_exited": True}},

    # ---- runner entry gate -------------------------------------------------
    "A7-R3-A01": {"required_observations": {"allowed": True, "dispatch_permitted": True}},
    "A7-R3-A02-INCORRECT_CANDIDATE": {"required_observations": {"allowed": False,
                                                               "dispatch_permitted": False}},
    "A7-R3-A02-WRONG_TREE": {"required_observations": {"allowed": False,
                                                      "dispatch_permitted": False}},
    "A7-R3-A02-WRONG_PARENT": {"required_observations": {"allowed": False,
                                                        "dispatch_permitted": False}},
    "A7-R3-A02-WRONG_BRANCH": {"required_observations": {"allowed": False,
                                                        "dispatch_permitted": False}},
    "A7-R3-A02-WRONG_TARGET": {"required_observations": {"allowed": False,
                                                        "dispatch_permitted": False}},
    "A7-R3-A02-MISSING_MANDATORY_SOURCE_RECORD": {
        "required_observations": {"allowed": False, "dispatch_permitted": False}},
    "A7-R3-A03": {"required_observations": {"error": "ASSIGNMENT_MISSING: candidate_head"}},
    "A7-R3-A04": {"required_observations": {"baseline.ok": True, "after.ok": False}},
    "A7-R3-A05": {"required_observations": {"pointer_file.ok": False,
                                            "reused_run_root.ok": False,
                                            "missing_root.ok": False}},
    "A7-R3-A06": {"required_observations": {"good.ok": True, "unqualified.ok": False,
                                            "wrong_version.ok": False}},
    "A7-R3-A07": {"required_observations": {"good_protected.ok": True, "bad_protected.ok": False,
                                            "good_stray.ok": True, "bad_stray.ok": False}},
    "A7-R3-A08": {"required_observations": {"first.ok": True, "second.ok": True}},

    # ---- failure propagation ------------------------------------------------
    # D02 is the observed producer-succeeds / mandatory-postcondition-fails chain. The specific
    # reason and the enclosing exit are the point: the producer and wrapper both exited 0, the
    # postcondition exited nonzero, certification was refused and the enclosing process was nonzero.
    "A7-R3-D02": {"required_observations": {
        "producer_ok": True, "producer_exit": 0, "wrapper_exit": 0,
        "postcondition_exit": 3, "certified": False, "enclosing_exit": 1,
        "certification_reason": "MANDATORY_STAGE_FAILED:POST_EXECUTION_REPOSITORY_INTEGRITY"}},
    # D03 is the positive control for the propagation matrix: with no fault the same pipeline does
    # certify internally (certified True, enclosing exit 0). That is a statement about the runner's
    # own bookkeeping, not about publication, and the CLI now reports certification as Phase A's
    # EXECUTED_NOT_CERTIFIED regardless.
    "A7-R3-D03": {"required_observations": {"certified": True, "enclosing_exit": 0}},
    "A7-R3-D04": {"required_observations": {"readiness_fault": "PERMITTED"}},

    # ---- semantic verifier negatives ---------------------------------------
    "A7-R3-B01": {"required_observations": {"verdict.ok": True}},
    "A7-R3-B03": {"required_observations": {"verdict.ok": False}},
    "A7-R3-B04": {"required_observations": {"v135.ok": True, "v16.ok": False}},
    "A7-R3-B05": {"required_observations": {"good.ok": True, "bad.ok": False}},
    "A7-R3-B06": {"required_observations": {"clean.ok": True, "combined.ok": False}},
    # Totals are checked against the rows the manifest actually lists rather than against literals.
    "A7-R3-B07": {
        "required_present": ["rows"],
        "semantic_rules": [{"rule": "declared_totals_match_rows",
                            "control_count_field": "control_count",
                            "node_count_field": "test_node_count", "rows_field": "rows"}],
    },

    # ---- runner negative controls: a controlled fault must reach the enclosing exit --------
    # Every one of these asserts the same three facts about a *different* fault: the enclosing process
    # exited nonzero, the run was not certified, and it failed at the stage the runner's own causal
    # table assigns to that fault. The point of the family is that no fault is swallowed and none is
    # swapped for another, so the stage is pinned per control. Pinning a stage label the runner never
    # emits would assert a vocabulary instead of the behaviour.
    "A7-R3-D01-CONTRADICTORY_CHILD_AND_WRAPPER_RESULTS": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "PRODUCER_WRAPPER"}},
    "A7-R3-D01-FAILED_ADAPTER_BUILD": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "ADAPTER_BUILD"}},
    "A7-R3-D01-FAILED_CLEANUP": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "PROCESS_CLEANUP"}},
    "A7-R3-D01-FAILED_ENTRY_PREREQUISITE": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "ENTRY_GATE"}},
    "A7-R3-D01-FAILED_EVIDENCE_COPY": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "EVIDENCE_COPY"}},
    "A7-R3-D01-FAILED_MANDATORY_POSTCONDITION": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "POST_EXECUTION_REPOSITORY_INTEGRITY"}},
    "A7-R3-D01-FAILED_NAMESPACE_SETUP": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "NAMESPACE_SETUP"}},
    "A7-R3-D01-FAILED_OR_MISSING_VERIFIER_RESULT": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "SEMANTIC_VERIFIER"}},
    "A7-R3-D01-FAILED_POST_RUN_INTEGRITY_CHECK": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "POST_EXECUTION_REPOSITORY_INTEGRITY"}},
    "A7-R3-D01-FAILED_POST_RUN_RUNTIME_FREEZE": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "POST_EXECUTION_RUNTIME_INTEGRITY"}},
    "A7-R3-D01-FAILED_SCREENING": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "EVIDENCE_SCREENING"}},
    "A7-R3-D01-FAILED_TEST_PRODUCER": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "TEST_PRODUCER"}},
    "A7-R3-D01-ISOLATION_PREREQUISITE_MISSING": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "NAMESPACE_SETUP"}},
    "A7-R3-D01-MISSING_COMMITTED_ARTIFACT": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "COMMITTED_ARTIFACT_VERIFICATION"}},
    "A7-R3-D01-MISSING_MANIFEST_LISTED_ARTIFACT": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "MANIFEST_COMPLETENESS"}},
    "A7-R3-D01-MISSING_PRODUCER_LOG": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "LOGGER"}},
    "A7-R3-D01-MISSING_REQUIRED_CONTROL": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "SEMANTIC_VERIFIER"}},
    "A7-R3-D01-MISSING_REQUIRED_CONTROL_EVIDENCE": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "SEMANTIC_VERIFIER"}},
    "A7-R3-D01-UNCONTROLLED_IMPORT_PATH": {"required_observations": {"enclosing_exit": 1, "certified": False,
                                "failed_stage": "ENTRY_GATE"}},

    # ---- evidence gate ------------------------------------------------------
    "A7-R3-E01": {"required_observations": {"result.ok": False}},
    "A7-R3-E02": {"required_observations": {"result.ok": False}},
    "A7-R3-E03": {"required_observations": {"result.ok": False}},
    "A7-R3-E04": {"required_observations": {"result.ok": False}},

    # ---- R1 residual controls: supported TLS envelope delivery and dispatch refusal --------
    # A delivered envelope is evidence only if it arrived over the selected supported TLS transport
    # and no plaintext path reached the same listener. The broker identity is checked by presence: the
    # digests change per run, so pinning their values here would assert a fact about a run that has
    # not happened yet.
    "A7-R1-01": {
        "required_present": ["broker.config_sha256", "broker.acl_sha256",
                             "broker.password_file_sha256", "broker.registry_sha256",
                             "broker.broker_sha256", "raw_sha256", "trusted_publish_reason"],
        "required_observations": {"plaintext_connected": False, "broker_exit": 0,
                                  "publisher_tls.verify_mode": "CERT_REQUIRED",
                                  "publisher_tls.check_hostname": True,
                                  "listeners[0].owned_by_this_broker": True},
    },
    # A refusal that never names what was refused cannot distinguish "the substitution was rejected"
    # from "nothing was dispatched at all".
    "A7-R1-02": {"required_present": ["rejected_before_dispatch"],
                 "required_observations": {"selected_broker_dispatches": 0},
                 "semantic_rules": [{"rule": "nonempty_collection",
                                     "field": "rejected_before_dispatch"}]},
    # A broker that "stopped" without a reapable exit status was never actually observed to stop.
    "A7-R1-03": {"required_observations": {"changed_acl_refused": True, "broker_stopped": True,
                                           "broker_exit": 0}},
    "A7-R1-04": {"required_observations": {"receiver_trust_substitution_refused": True,
                                           "broker_stopped": True, "receiver_stopped": True}},
    "A7-R1-05": {"required_observations": {"assigned_clean_start_mutation_refused": True,
                                           "broker_stopped": True, "receiver_stopped": True}},
    "A7-R1-06": {"required_observations": {"reused_assignment_refused": True,
                                           "broker_stopped": True,
                                           "additional_receivers_dispatched": 0}},
    "A7-R1-07": {"required_observations": {"additional_listener_observation_injected": True,
                                           "broker_stopped": True}},
    # Exactness is the point: a vector that is accepted *and* an argument that is refused means the
    # control checked the boundary of the accepted input, not just that one input worked.
    "A7-R1-08": {"required_observations": {"exact_vector_accepted": True,
                                           "changed_module_refused": True,
                                           "extra_argument_refused": True}},
    # The "actual" prefix marks the control's point: the lifecycle violation was detected by a real
    # started broker, not a simulated one, and the bounded child exited nonzero (73). Requiring
    # "not started" would contradict the control and require "an integer" instead of "failure", which
    # would accept 0.
    "A7-R1-09": {"required_present": ["lifecycle_rejection"],
                 "required_observations": {"actual_broker_started": True},
                 "required_minimum": {"selected_child_exit": 1}},

    # ---- verifier negative controls --------------------------------------------------------
    # Each of these drives the semantic verifier with a deliberately broken record. The thing being
    # asserted is that the verifier's own verdict refused it, for the named reason. A control that
    # merely recorded "PASS" here would be asserting its own claim.
    "A7-R3-B02-DUPLICATE_CONTROL_RECORD": {
        "required_observations": {"verdict.ok": False},
        "semantic_rules": [{"rule": "verdict_names_reason", "field": "verdict.reasons",
                            "reason": "DUPLICATE_CONTROL_RECORD"}]},
    "A7-R3-B02-FAILED_CONTROL": {
        "required_observations": {"verdict.ok": False},
        "semantic_rules": [{"rule": "verdict_names_reason", "field": "verdict.reasons",
                            "reason": "FAILED_CONTROL"}]},
    "A7-R3-B02-MALFORMED_CONTROL_RECORD": {
        "required_observations": {"verdict.ok": False},
        "semantic_rules": [{"rule": "verdict_names_reason", "field": "verdict.reasons",
                            "reason": "MALFORMED_CONTROL_RECORD"}]},
    "A7-R3-B02-MANDATORY_CONTROL_NOT_EXECUTED": {
        "required_observations": {"verdict.ok": False},
        "semantic_rules": [{"rule": "verdict_names_reason", "field": "verdict.reasons",
                            "reason": "MANDATORY_CONTROL_NOT_EXECUTED"}]},
    "A7-R3-B02-MISSING_REQUIRED_CAUSAL_OBSERVATION": {
        "required_observations": {"verdict.ok": False},
        "semantic_rules": [{"rule": "verdict_names_reason", "field": "verdict.reasons",
                            "reason": "MISSING_REQUIRED_CAUSAL_OBSERVATION"}]},
    "A7-R3-B02-MISSING_REQUIRED_CONTROL": {
        "required_observations": {"verdict.ok": False},
        "semantic_rules": [{"rule": "verdict_names_reason", "field": "verdict.reasons",
                            "reason": "MISSING_REQUIRED_CONTROL"}]},
    "A7-R3-B02-MISSING_REQUIRED_EVIDENCE": {
        "required_observations": {"verdict.ok": False},
        "semantic_rules": [{"rule": "verdict_names_reason", "field": "verdict.reasons",
                            "reason": "MISSING_REQUIRED_EVIDENCE"}]},
    "A7-R3-B02-UNAPPROVED_SKIP": {
        "required_observations": {"verdict.ok": False},
        "semantic_rules": [{"rule": "verdict_names_reason", "field": "verdict.reasons",
                            "reason": "UNAPPROVED_SKIP"}]},
    "A7-R3-B02-UNEXPECTED_CONTROL_SUBSTITUTION": {
        "required_observations": {"verdict.ok": False},
        "semantic_rules": [{"rule": "verdict_names_reason", "field": "verdict.reasons",
                            "reason": "UNEXPECTED_CONTROL_SUBSTITUTION"}]},
    "A7-R3-B02-WRONG_EXECUTION_IDENTITY": {
        "required_observations": {"verdict.ok": False},
        "semantic_rules": [{"rule": "verdict_names_reason", "field": "verdict.reasons",
                            "reason": "WRONG_EXECUTION_IDENTITY"}]},

    "A7-R3-CAM01": {
        "semantic_rules": [
            {"rule": "admitted_requires_stage", "admission_field": "admitted",
             "stage_field": "stage", "required_stage": "trusted_context.accepted"},
            {"rule": "synthetic_non_admission_not_production_claim",
             "claim_field": "production_effect_claimed"},
        ],
    },
}

# Controls that are deliberately adverse observations of the environment rather than proofs that a
# defence worked. They must never be read as prevention evidence.
ADVERSE_ONLY = {"A7-N24", "A7-N25", "A7-R03"}


def child_env() -> dict[str, str]:
    """Environment for a child pytest process.

    The ambient ``PYTHONPATH`` is preserved rather than replaced. Dropping it made a child process
    unable to import the installed toolchain packages while the parent could, which produced a
    failure that looked like a defect in the code under test.
    """
    parts = [str(HARNESS_ROOT)]
    for extra in (os.environ.get("PYTHONPATH"), os.environ.get("A7_PYLIB")):
        if extra:
            parts.extend(p for p in extra.split(os.pathsep) if p)
    unique: list[str] = []
    for p in parts:
        if p not in unique:
            unique.append(p)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(unique)
    return env


def _parse_collection(text: str) -> dict[str, list[str]]:
    """Extract ``{node: [case tuple, ...]}`` from pytest's collected node ids."""
    cases: dict[str, list[str]] = {}
    for line in text.splitlines():
        line = line.strip()
        if "::" not in line or not line.startswith("tests/"):
            continue
        node, _, param = line.partition("[")
        if param:
            cases.setdefault(node, []).append(param.rstrip("]"))
    return {k: sorted(set(v)) for k, v in cases.items()}


def collected_parameter_cases() -> dict[str, list[str]]:
    """Discover the real per-parameter case identities from actual pytest collection.

    Reading the decorator text is not enough: a ``@pytest.mark.parametrize`` argument is an
    expression, so the concrete case ids exist only once pytest has evaluated it. Collecting is
    therefore the measurement, and re-deriving from source text would silently miss every dynamic
    case.
    """
    import subprocess  # noqa: PLC0415 - only needed for the collection probe

    # A recorded collection may be supplied so the manifest is regenerated against the exact
    # population a run executed, rather than whatever the tree happens to collect later.
    if COLLECTION_FILE_INPUT:
        return _parse_collection(Path(COLLECTION_FILE_INPUT).read_text(encoding="utf-8"))

    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
         *[f"tests/{p.name}" for p in sorted(TESTS.glob("test_*.py"))]],
        cwd=str(HARNESS_ROOT), capture_output=True, text=True, timeout=1800, env=child_env())
    if proc.returncode != 0:
        raise SystemExit(
            "REFUSED: cannot derive the control manifest because the test tree does not collect:\n"
            + (proc.stdout + proc.stderr)[-4000:])
    return _parse_collection(proc.stdout)


_ARGNAME_RE = re.compile(r"parametrize\(\s*['\"]([^'\"]+)['\"]")


def _parametrize_argnames(part: str, module_src: str | None = None,
                          function_name: str | None = None) -> list[str]:
    """Declared parametrize argument names for one test function.

    The parsed decorator is authoritative; the regex is only a fallback for a block that was handed
    in without its module context.
    """
    if module_src and function_name:
        names = decorator_argnames(module_src, function_name)
        if names:
            return names
    names = []
    for match in _ARGNAME_RE.finditer(part):
        names.extend(n.strip() for n in match.group(1).split(","))
    return names


_ID_CHARS = r"A-Za-z0-9_:.\\-"
_LITERAL_RE = re.compile(
    r"(?:control|record_not_executed)\(\s*['\"]([" + _ID_CHARS + r"]+)['\"]\s*[,)]")
_FSTRING_RE = re.compile(
    r"(?:control|record_not_executed)\(\s*f['\"]([" + _ID_CHARS + r"]*)\{([A-Za-z_]\w*)\}")
_CONCAT_RE = re.compile(
    r"(?:control|record_not_executed)\(\s*['\"]([" + _ID_CHARS + r"]*?)['\"]\s*\+\s*"
    r"([A-Za-z_]\w*)")


def test_blocks(src: str) -> list[tuple[str, str]]:
    """Yield ``(function_name, source_block)`` for every test function, decorators included.

    Splitting the module text on ``def test_`` silently assigns each ``@pytest.mark.parametrize``
    decorator to the *previous* function, because the decorator sits above the ``def``. That made
    every parametrized control look as though it declared no parametrize arguments. The block is
    therefore delimited by line numbers taken from the parsed tree, starting at the first decorator.
    """
    import ast  # noqa: PLC0415 - only needed for this extraction pass

    tree = ast.parse(src)
    lines = src.splitlines()
    blocks: list[tuple[str, str]] = []
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
            continue
        start = min([d.lineno for d in node.decorator_list] + [node.lineno])
        end = node.end_lineno or node.lineno
        blocks.append((node.name, "\n".join(lines[start - 1:end])))
    return blocks


def decorator_argnames(src: str, function_name: str) -> list[str]:
    """Parametrize argument names read from the parsed decorator, not from text."""
    import ast  # noqa: PLC0415

    tree = ast.parse(src)
    names: list[str] = []
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or node.name != function_name:
            continue
        for dec in node.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                    and dec.func.attr == "parametrize" and dec.args):
                continue
            first = dec.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                names.extend(n.strip() for n in first.value.split(","))
            elif isinstance(first, (ast.List, ast.Tuple)):
                names.extend(e.value for e in first.elts
                             if isinstance(e, ast.Constant) and isinstance(e.value, str))
    return names


def helper_control_ids(module_src: str, test_name: str) -> list[str]:
    """Resolve control ids that a test builds inside a module-local helper function.

    Some accepted controls record their id in a shared helper (``_run(..., mode)``) rather than in the
    test body, so the id is a function of the helper's argument. The id is resolved by reading the
    call site and binding the helper's parameter to the literal actually passed. This is a static
    trace, not an assumption: if the argument is not a literal, resolution fails and the caller
    refuses, because an id that cannot be read exactly cannot be authorized.
    """
    import ast  # noqa: PLC0415 - only needed for this resolution pass

    tree = ast.parse(module_src)
    helpers: dict[str, ast.FunctionDef] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            helpers[node.name] = node

    test_node = next((n for n in ast.walk(tree)
                      if isinstance(n, ast.FunctionDef) and n.name == test_name), None)
    if test_node is None:
        raise SystemExit(f"REFUSED: cannot find {test_name} in its own module")
    segment = ast.get_source_segment(module_src, test_node) or ""

    ids: list[str] = []
    for name, helper in helpers.items():
        if name == test_name:
            continue
        helper_segment = ast.get_source_segment(module_src, helper) or ""
        templates = [(p, f) for p, f in _FSTRING_RE.findall(helper_segment)]
        templates += [(p, f) for p, f in _CONCAT_RE.findall(helper_segment)]
        if not templates:
            continue
        argnames = [a.arg for a in helper.args.args]
        for call in [n for n in ast.walk(test_node)
                     if isinstance(n, ast.Call)
                     and isinstance(n.func, ast.Name) and n.func.id == name]:
            bound: dict[str, str] = {}
            for position, value in enumerate(call.args):
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    if position < len(argnames):
                        bound[argnames[position]] = value.value
            for keyword in call.keywords:
                if isinstance(keyword.value, ast.Constant) and isinstance(keyword.value.value, str):
                    bound[keyword.arg or ""] = keyword.value.value
            for prefix, field in templates:
                if field not in bound:
                    raise SystemExit(
                        f"REFUSED: {test_name} calls {name}() but {field!r} is not bound to a "
                        "literal, so its control id cannot be derived exactly")
                ids.append(prefix + bound[field])
    if not segment:
        raise SystemExit(f"REFUSED: cannot read the source of {test_name}")
    return sorted(set(ids))


def expand_control_ids(part: str, node: str, collected_cases: list[str],
                       module_src: str | None = None,
                       function_name: str | None = None) -> tuple[list[str], list[str]]:
    """Expand a runtime-built control id into the exact ids the producer will record.

    Two source forms are supported because those are the two forms actually present in the accepted
    suite: an f-string with one interpolated case field, and a literal prefix concatenated with a
    case variable. Anything else is refused rather than guessed — an id the generator cannot derive
    exactly must not be invented, because inventing one would authorize a control that never runs
    and hide a control that does.
    """
    templates = [(p, f) for p, f in _FSTRING_RE.findall(part)]
    templates += [(p, f) for p, f in _CONCAT_RE.findall(part)]
    if not templates:
        literals = sorted(set(_LITERAL_RE.findall(part)))
        if literals:
            return literals, []
        raise SystemExit(f"REFUSED: {node} records no control id the generator can derive exactly")
    if not collected_cases:
        raise SystemExit(f"REFUSED: {node} builds its control id at runtime but collects no cases")
    argnames = _parametrize_argnames(part, module_src, function_name)
    if not argnames:
        raise SystemExit(f"REFUSED: {node} builds its control id at runtime without @parametrize")

    expanded: list[str] = []
    for prefix, field in templates:
        if field not in argnames:
            raise SystemExit(
                f"REFUSED: {node} interpolates {field!r}, which is not a parametrize argument of "
                f"that function ({argnames})")
        index = argnames.index(field)
        for case in collected_cases:
            fields = case.split("-")
            if len(fields) != len(argnames):
                raise SystemExit(
                    f"REFUSED: cannot attribute collected case {case!r} of {node} to its "
                    f"{len(argnames)} parametrize arguments without ambiguity")
            expanded.append(prefix + fields[index])
    return [], sorted(set(expanded))


def _case_by_control_id(part: str, node: str, cases: list[str], module_src: str | None = None,
                        function_name: str | None = None) -> dict[str, str]:
    """Map each parameterized control id to the exact collected case that records it.

    Mirrors ``expand_control_ids`` because a collected case is the *tuple of parametrize field values*,
    not the control id: ``INCORRECT_CANDIDATE-candidate_head-CANDIDATE_MISMATCH`` becomes
    ``A7-R3-A02-INCORRECT_CANDIDATE``. Nothing is returned when the case cannot be determined, since
    guessing would bind a control to a case that may not have produced the record.
    """
    if not cases:
        return {}
    templates = [(pre, f) for pre, f in _FSTRING_RE.findall(part)]
    templates += [(pre, f) for pre, f in _CONCAT_RE.findall(part)]
    if not templates:
        return {}
    argnames = _parametrize_argnames(part, module_src, function_name)
    if not argnames:
        return {}
    mapping: dict[str, str] = {}
    for prefix, field in templates:
        if field not in argnames:
            continue
        index = argnames.index(field)
        for case in cases:
            fields = case.split("-")
            if len(fields) != len(argnames):
                continue
            cid = prefix + fields[index]
            # Ambiguity is disqualifying: two cases claiming one control means neither can be named.
            mapping[cid] = f"{node}[{case}]" if cid not in mapping else ""
    return {cid: where for cid, where in mapping.items() if where}


def _nodes_and_controls() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    cases_by_node = collected_parameter_cases()
    for module in sorted(TESTS.glob("test_*.py")):
        src = module.read_text(encoding="utf-8")
        family = FAMILY_BY_MODULE.get(module.name, "unclassified")
        for func, part in test_blocks(src):
            node = f"tests/{module.name}::{func}"
            cases = cases_by_node.get(node, [])
            try:
                ids, derived = expand_control_ids(part, node, cases, src, func)
            except SystemExit:
                ids, derived = helper_control_ids(src, func), []
            ids = ids or derived
            if not ids:
                raise SystemExit(
                    f"REFUSED: {node} records no control id the generator can derive exactly")
            # A parameterized control is bound to the *case* that produced it, not to its function.
            # Binding it to the bare function let the manifest accept a record emitted by a sibling
            # case, and refused the real one for naming the case it actually came from.
            case_by_id = _case_by_control_id(part, node, cases, src, func)
            for cid in ids:
                rows.append({
                    "control_id": cid,
                    "pytest_node_id": case_by_id.get(cid, node),
                    # Empty for a case-bound node: the node id already names its case, and repeating
                    # it here would have the verifier compose ``node[case][case]``.
                    "parameterized_case_identities": [] if cid in case_by_id else cases,
                    "control_id_derivation": ("literal" if not derived
                                              else "expanded_from_collected_cases"),
                    "control_family": family,
                    "applicable_transport_profile": ("selected_supported_tls"
                                                     if module.name.startswith(("test_12", "test_13",
                                                                                "test_16", "test_17",
                                                                                "test_18", "test_19"))
                                                     else "development_profiles"),
                    "mandatory": True,
                    "adverse_observation_only": cid in ADVERSE_ONLY,
                    # Declared only where the run actually produces the artifact for this control,
                    # and every declared artifact carries at least one content check: a required
                    # artifact with no check answers nothing.
                    "required_evidence_artifacts": ([EVIDENCE_CHECKS[cid]["artifact"]]
                                                    if cid in EVIDENCE_CHECKS else []),
                    "required_evidence_checks": ({EVIDENCE_CHECKS[cid]["artifact"]:
                                                  copy.deepcopy(EVIDENCE_CHECKS[cid]["checks"])}
                                                 if cid in EVIDENCE_CHECKS else {}),
                    "expected_measured_outcome": "PASS",
                    "expected_causal_rejection_stage": None,
                    "expected_causal_reason_where_required": None,
                    "required_positive_observations": [],
                    "required_negative_observations": [],
                    "permitted_nonapplicability": None,
                    "nonapplicability_source_authority": None,
                    "prerequisite_requirements": [],
                    "downstream_dependencies": [],
                    # Deep-copied: a built manifest that shares dicts with this module lets any
                    # later mutation of either one silently change what the other asserts.
                    "semantics": copy.deepcopy(
                        SEMANTICS.get(cid)
                        or ({"required_observations": DERIVED_OBSERVATIONS[cid]}
                            if cid in DERIVED_OBSERVATIONS else {})),
                })
    return rows


def build() -> dict[str, Any]:
    controls = _nodes_and_controls()
    controls.sort(key=lambda c: (c["control_id"], c["pytest_node_id"]))
    ids = [c["control_id"] for c in controls]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    nodes = sorted({c["pytest_node_id"] for c in controls})
    families = sorted({c["control_family"] for c in controls})
    return {
        "schema": SCHEMA,
        "generated_from": "harness/tests/test_*.py (actual source scan)",
        "control_count": len(controls),
        "test_node_count": len(nodes),
        "families": families,
        "duplicate_control_ids_across_nodes": dupes,
        # Stated, not hidden. A control with neither a semantic contract nor a required artifact is
        # one whose PASS the verifier refuses to accept, and the manifest says which they are rather
        # than presenting a total that implies more verification than exists.
        "controls_without_contract": sorted(
            c["control_id"] for c in controls
            if not (c.get("semantics") or c.get("required_evidence_artifacts"))),
        "controls_without_contract_count": sum(
            1 for c in controls
            if not (c.get("semantics") or c.get("required_evidence_artifacts"))),
        "controls": controls,
    }


def render(manifest: dict[str, Any]) -> bytes:
    """The exact bytes this module writes for a manifest.

    One definition, used by the writer and by :func:`digest`. Previously ``digest`` hashed a
    serialisation without the trailing newline that ``main`` appended, so the ``manifest_sha256=``
    printed on every generation was *not* the digest of the file it had just written. A digest that
    does not identify the bytes on disk is the same defect as a summary digest taken over a
    re-serialisation rather than the bytes stored.
    """
    return (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")


def digest(manifest: dict[str, Any]) -> str:
    return hashlib.sha256(render(manifest)).hexdigest()


SCOPE_ROOT = Path(__file__).resolve().parent.parent.parent


def _resolve_target(raw: Path) -> Path:
    """Resolve the write target and refuse anything outside the authorized scope.

    A repo-relative path interpreted from ``harness/`` silently created a duplicated nested tree
    (``harness/Agrisence/.../A7/...``) that still looked like a successful write. A relative path is
    therefore always resolved against the scope root, and any target outside it is refused outright.
    """
    target = raw if raw.is_absolute() else (SCOPE_ROOT / raw)
    target = target.resolve()
    scope = SCOPE_ROOT.resolve()
    if scope != target and scope not in target.parents:
        raise SystemExit(
            f"REFUSED: manifest target {target} is outside the authorized A7 scope {scope}")
    return target


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    manifest = build()
    body = render(manifest)
    if "--write" in argv:
        target = _resolve_target(Path(argv[argv.index("--write") + 1]))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        print(f"wrote {target}")
        print(f"control_count={manifest['control_count']}")
        print(f"test_node_count={manifest['test_node_count']}")
        print(f"manifest_sha256={digest(manifest)}")
        # The identity file sits beside the manifest and is the human-readable statement of which run
        # produced it. It had been left saying 164 controls from a checkout that no longer exists, so a
        # reader comparing the two files would find they disagreed. Written here, from the same
        # manifest and the same digest, so the two cannot drift.
        identity = target.parent / "control_manifest_identity.txt"
        identity.write_text(
            f"wrote {target}\n"
            f"control_count={manifest['control_count']}\n"
            f"test_node_count={manifest['test_node_count']}\n"
            f"manifest_sha256={digest(manifest)}\n"
            f"controls_without_contract={manifest['controls_without_contract_count']}\n"
            f"rendered_from=a7h.r3_control_manifest.build() at the writing checkout\n",
            encoding="utf-8")
        return 0
    if "--print" in argv:
        print(f"control_count={manifest['control_count']}")
        print(f"test_node_count={manifest['test_node_count']}")
        print(f"manifest_sha256={digest(manifest)}")
        return 0
    print("usage: python3 -m a7h.r3_control_manifest [--write PATH | --print]", file=sys.stderr)
    return 64


if __name__ == "__main__":
    raise SystemExit(main())
