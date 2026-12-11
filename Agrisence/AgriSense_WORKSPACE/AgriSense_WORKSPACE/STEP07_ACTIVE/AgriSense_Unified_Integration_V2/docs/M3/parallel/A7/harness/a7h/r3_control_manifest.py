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
    "A7-R2R2-G06": {
        "required_observations": {"denied_count": 6},
        "semantic_rules": [
            {"rule": "puback_is_authorization_denial", "field": "puback_codes"},
            {"rule": "puback_zero_is_not_admission", "field": "permitted_positive.puback_reason_code",
             "admission_field": "permitted_positive.admitted"},
            # ``permitted_positive`` is the positive-comparison arm: its admission is *recorded*
            # rather than required to be True, so the stage check stays conditional on an observed
            # rejection, which the test asserts separately.
            {"rule": "rejection_requires_stage", "field": "permitted_positive.admitted",
             "admission_field": "permitted_positive.admitted", "rejection_required": False,
             "stage_field": "permitted_positive.boundary_stage",
             "allowed_stages": ["trusted_context.stream_capability"]},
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
               # The emitted field is the integer 0 (an occurrence count), not a Boolean: declared so
               # the corrected absence rule judges it by its real type instead of by truthiness.
               "semantic_rules": [{"rule": "absence_requires_positive_control",
                                   "representation": "zero_count",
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
# ---------------------------------------------------------------------------
# Gate 1: semantic contracts for the 43 previously uncontracted mandatory controls.
#
# Each entry states what its PASS *means* in terms of a fact the test actually records; none of them
# restates the test's own assertion. Every observation key named here was read from the emitting test
# source, and every literal was taken from an assertion in that test - so a contract cannot be
# satisfied by a record the test could not have produced, and it cannot silently agree with a
# regressed test either.
#
# Where a test recorded only a summary string, the *test* was extended to record the attributable
# field (test_04_tls.py). Nothing here claims a measurement that has not happened: these contracts
# declare what a future record must contain, and the deterministic verifier path is exercised against
# bounded fixtures only.
# ---------------------------------------------------------------------------
CONTRACTS: dict[str, dict[str, Any]] = {
    "A7-Q01": {
        "causal_purpose": "a QoS 1 publish whose PUBACK is dropped is retransmitted by the MQTT protocol itself (DUP set, same packet id, same payload bytes) after the connection is re-established, which is distinct from an application-level republish",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["mqtt_protocol"],
        "required_positive_observations": [
            "packet_mid", "received_repeat", "dropped_puback",
            "actual_protocol_retransmission", "evidence.wiretap"
        ],
        "semantics": {
            "required_observations": {
                "actual_protocol_retransmission": True,
                "dropped_puback": True,
                "received_repeat": "identical_repeat"
            },
            # The wiretap is required by ``wiretap_retransmission``, which reads it from the
            # record's ``evidence`` block; it is not repeated here, where only ``observed`` is read.
            "required_present": ["packet_mid"],
            "semantic_rules": [
{
                    "rule": "observed_true",
                    "field": "actual_protocol_retransmission"
                },
{
                    "rule": "observed_true",
                    "field": "dropped_puback"
                },
{
                    "rule": "nonempty_string",
                    "field": "received_repeat"
                },
{
                    "rule": "wiretap_retransmission",
                    "field": "evidence.wiretap"
                }
            ]
        }
    },
    "A7-R2R1-G01b": {
        "causal_purpose": "the active observer's exact twelve-case denial population is each refused with PUBACK 135 and no delivery, while a live positive observer is admitted in the same window",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["broker_authorization"],
        "required_negative_observations": ["cases[].delivered"],
        "required_positive_observations": ["denied_count", "observer_live_positive.admitted", "absence_window_s"],
        "semantics": {
            "required_observations": {
                "denied_count": 12,
                "observer_live_positive.admitted": True
            },
            "required_present": ["cases", "observer_live_positive", "absence_window_s"],
            "semantic_rules": [
{
                    "rule": "denial_population",
                    "field": "cases",
                    "keys": [
"capture_request",
"command_pump",
"command_pump_stop",
"command_window_a",
"command_window_b",
"image_receipt",
"image_receipt_0",
"image_receipt_1",
"image_receipt_15728640",
"image_receipt_15728641",
"noncanonical_scope",
"null_scope"
                    ],
                    "code_field": "puback_reason_code",
                    "want_code": 135,
                    "delivered_field": "delivered"
                },
{
                    "rule": "observed_true",
                    "field": "observer_live_positive.admitted"
                },
{
                    "rule": "observed_minimum",
                    "field": "absence_window_s",
                    "minimum": 0.0
                }
            ]
        }
    },
    "A7-R2R2-G03C": {
        "causal_purpose": "the corrected distinct-topic expiry experiment establishes causal broker expiry: the expiring value is present early and absent late, the comparison value is present late, the late reader is a positive control, and nothing intervenes",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["broker_expiry_causality"],
        "required_negative_observations": ["causal_requirements.expiring_value_absent_late"],
        "required_positive_observations": [
"causal_requirements.expiring_value_present_early",
"causal_requirements.comparison_value_present_late",
"causal_requirements.late_reader_positive_control",
"causal_requirements.late_receiver_admitted_sentinel",
"causal_requirements.no_intervening_publish",
"causal_disposition"
        ],
        "semantics": {
            "required_observations": {
                "causal_disposition": "EXPIRY_CAUSAL_VERIFICATION_ESTABLISHED",
                "causal_requirements.expiring_value_present_early": True,
                "causal_requirements.comparison_value_present_late": True,
                "causal_requirements.late_reader_positive_control": True,
                "causal_requirements.late_receiver_admitted_sentinel": True,
                "causal_requirements.no_intervening_publish": True
            },
            "semantic_rules": [
{
                    "rule": "absence_requires_positive_control",
                    "field": "causal_requirements.expiring_value_absent_late",
                    "positive_control_field": "causal_requirements.late_reader_positive_control",
                    "representation": "asserted_absence_true"
                }
            ]
        }
    },
    # ---- A7-R1-G01: controlled receiver process reassignment (both modes of one worker) --------
    "A7-R1-G01-negative": {
        "causal_purpose": ("a live same-namespace, different-executable replacement of the selected "
                           "receiver is refused by the process-identity validator, not by absence "
                           "of a replacement"),
        "required_positive_observations": [
            "worker.replacement.alive", "worker.replacement_same_namespace",
            "worker.replacement_executable_differs", "worker.replacement_alive_at_validator_call",
            "worker.replacement.exe"],
        # Negative-mode declarations as exact paths. The replacement must be a live process (its
        # presence is the precondition of the refusal) and the rejection type must be the specific
        # profile refusal, not any exception.
        # Exact paths only. The replacement must be *live* (its presence is the precondition of the
        # refusal - an absent replacement proves nothing) and the rejection type must be the specific
        # profile refusal; both are enforced by the rules below.
        "required_negative_observations": ["worker.replacement.alive",
                                           "worker.rejection_type"],
        "expected_causal_rejection_stage": "selected_receiver_process_identity",
        "semantics": {
            "required_observations": {
                "expected_negative_child_failure": True,
                "worker.mode": "negative",
                "worker.rejection_type": "UnsupportedProfile",
                "worker.replacement_same_namespace": True,
                "worker.replacement_executable_differs": True,
                "worker.replacement_alive_at_validator_call": True,
            },
            "semantic_rules": [
                {"rule": "observed_present", "field": "worker.replacement"},
                # the replacement must be alive: a refusal of an already-dead process is not the
                # controlled reassignment refusal this control claims
                {"rule": "observed_true", "field": "worker.replacement.alive"},
                # F02-C. This was ``non_admission`` applied to a process exit code with a ``forbid``
                # list no rule read, so nothing was enforced. An exit status is not an admission; it
                # must be an actual nonzero integer. The enclosing wrapper exit is checked too, so a
                # child that failed while its wrapper reported success is refused rather than read as
                # one causal failure.
                {"rule": "exit_is_strictly_nonzero_integer", "field": "child_exit"},
                {"rule": "exit_is_strictly_nonzero_integer", "field": "enclosing_exit"},
            ],
        },
    },
    "A7-R1-G01-positive": {
        "causal_purpose": "the same selected TLS lifecycle without a reassignment delivers the original bytes, admits them and exits zero; this is the positive control that makes the negative mode's refusal attributable",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["selected_receiver_process_identity"],
        "required_negative_observations": ["worker.replacement", "worker.replacement_exit"],
        "required_positive_observations": [
"worker.delivery_exact",
"worker.delivery_principal",
"worker.initial_validation",
"worker.final_validation",
"worker.receiver",
"child_exit"
        ],
        "semantics": {
            "required_observations": {
                "child_exit": 0,
                "enclosing_exit": 0,
                "expected_negative_child_failure": False,
                "worker.delivery_exact": True,
                "worker.mode": "positive"
            },
            "required_present": [
"worker.initial_validation",
"worker.final_validation",
"worker.delivery_principal",
"worker.receiver"
            ],
            "required_absent": ["worker.replacement", "worker.replacement_exit"],
            "semantic_rules": [
{
                    "rule": "observed_true",
                    "field": "worker.delivery_exact"
                },
{
                    "rule": "fields_equal",
                    "left_field": "child_exit",
                    "right_field": "enclosing_exit"
                },
{
                    "rule": "nonempty_string",
                    "field": "worker.delivery_principal"
                },
{
                    "rule": "identity_object_is",
                    "field": "worker.initial_validation",
                    "require_fields": {
                        "receiver_pid": "int",
                        "receiver_netns": "str",
                        "receiver_username": "str"
                    },
                    "tls_require": {
                        "verify_mode": "CERT_REQUIRED",
                        "check_hostname": True
                    }
                },
{
                    "rule": "identity_object_is",
                    "field": "worker.final_validation",
                    "require_fields": {
                        "receiver_pid": "int",
                        "receiver_netns": "str",
                        "receiver_username": "str"
                    },
                    "tls_require": {
                        "verify_mode": "CERT_REQUIRED",
                        "check_hostname": True
                    }
                },
{
                    "rule": "fields_equal",
                    "left_field": "worker.initial_validation.receiver_pid",
                    "right_field": "worker.receiver.pid"
                },
{
                    "rule": "fields_equal",
                    "left_field": "worker.final_validation.receiver_pid",
                    "right_field": "worker.receiver.pid"
                },
{
                    "rule": "fields_equal",
                    "left_field": "worker.initial_validation.receiver_netns",
                    "right_field": "worker.receiver.netns"
                },
{
                    "rule": "fields_equal",
                    "left_field": "worker.final_validation.receiver_netns",
                    "right_field": "worker.receiver.netns"
                }
            ]
        }
    },
    # ---- A7-R2: end-to-end selected-route policy ----------------------------------------------
    "A7-R2-A": {
        "causal_purpose": "down-stream command/capture and image_receipt classes are refused by the broker ACL on an actual attempted write (PUBACK 135, no boundary delivery), and the structurally invalid vectors are recorded separately as raw-parse refusals; no non-applicable class is laundered through an inbound telemetry route",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["nonapplicable_transport"],
        "required_negative_observations": ["cases[].delivered_to_boundary"],
        "required_positive_observations": [
"count",
"cases[].vector_id",
"cases[].expected_authorization",
"cases[].published",
"cases[].puback_reason_code",
"raw_parse_only"
        ],
        "semantics": {
            "required_minimum": {
                "count": 1
            },
            "semantic_rules": [
{
                    "rule": "nonempty_collection",
                    "field": "cases"
                },
{
                    "rule": "nonempty_collection",
                    "field": "raw_parse_only"
                },
{
                    "rule": "every_row_field_is",
                    "field": "cases",
                    "row_field": "refused_before_boundary",
                    "want": True,
                    "where_row_field": "expected_authorization",
                    "where_value": "denied_acl"
                },
{
                    "rule": "every_row_field_is",
                    "field": "cases",
                    "row_field": "published",
                    "want": True,
                    "where_row_field": "expected_authorization",
                    "where_value": "denied_acl"
                },
{
                    "rule": "every_row_field_is",
                    "field": "cases",
                    "row_field": "puback_reason_code",
                    "want": 135,
                    "where_row_field": "expected_authorization",
                    "where_value": "denied_acl"
                }
            ]
        }
    },
    "A7-R2-B:live": {
        "causal_purpose": "the applicable canonical vectors are actually carried over the selected TLS route: the publisher is server-authenticated with hostname checking, every applicable vector's observed decision stage is the stage its canonical authority predicts, and the inadmissible ones are refused by policy rather than dropped",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["selected_route_canonical_vector"],
        "required_negative_observations": ["refused_by_policy"],
        "required_positive_observations": [
"applicable",
"admitted",
"publisher_tls.verify_mode",
"publisher_tls.check_hostname"
        ],
        "semantics": {
            "required_observations": {
                "publisher_tls.check_hostname": True,
                "publisher_tls.verify_mode": "CERT_REQUIRED"
            },
            "required_minimum": {
                "admitted": 1,
                "applicable": 1,
                "refused_by_policy": 1
            },
            "semantic_rules": [
{
                    "rule": "declared_sum_matches_total",
                    "parts": ["admitted", "refused_by_policy"],
                    "total_field": "applicable"
                },
{
                    "rule": "nonempty_collection",
                    "field": "cases"
                },
{
                    "rule": "row_field_equals_field",
                    "field": "cases",
                    "row_field_a": "expected_stage",
                    "row_field_b": "observed.decision_stage"
                },
{
                    "rule": "row_field_is_boolean",
                    "field": "cases",
                    "row_field": "observed.admitted"
                },
{
                    "rule": "row_field_is_string",
                    "field": "cases",
                    "row_field": "observed.f01_outcome"
                }
            ]
        }
    },
    "A7-R2-B:matrix": {
        "causal_purpose": "the applicability matrix covers the whole selected v3 population with no id lost, duplicated or invented, and its F01 discrepancy list is empty; this is a source-derived structural fact, not a rejection boundary",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["source_derived_applicability"],
        "required_negative_observations": ["source_f01_discrepancies"],
        "required_positive_observations": ["coverage.v3_vectors", "rows[].VECTOR_ID"],
        "semantics": {
            "required_observations": {
                "coverage.v3_accept_expected": 32,
                "coverage.v3_reject_expected": 19,
                "coverage.v3_vectors": 51
            },
            "required_minimum": {
                "coverage.v3_vectors": 1
            },
            "semantic_rules": [
{
                    "rule": "row_count_equals_field",
                    "count_field": "coverage.v3_vectors",
                    "rows_field": "rows"
                },
{
                    "rule": "empty_collection",
                    "field": "source_f01_discrepancies"
                }
            ]
        }
    },
    "A7-R2-C": {
        "causal_purpose": "protocol version is server-owned: the selected version and the later liveness sentinel are admitted, while missing, unsupported, downgraded and manipulated versions are each refused at F01 validation on the selected route",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["version_policy"],
        "required_negative_observations": [
"cases.missing_version.admitted",
"cases.unsupported_version.admitted",
"cases.downgrade_attempt.admitted",
"cases.version_manipulation.admitted"
        ],
        "required_positive_observations": [
"server_selected_version",
"cases.valid_selected_version",
"cases.valid_later_message"
        ],
        "semantics": {
            "required_observations": {
                "server_selected_version": "f01-msg/3.0"
            },
            "required_present": [
"cases.missing_version",
"cases.unsupported_version",
"cases.downgrade_attempt",
"cases.version_manipulation",
"cases.valid_selected_version",
"cases.valid_later_message"
            ],
            "semantic_rules": [
{
                    "rule": "admitted_requires_stage",
                    "admission_field": "cases.valid_selected_version.admitted",
                    "stage_field": "cases.valid_selected_version.stage",
                    "required_stage": "trusted_context.accepted"
                },
{
                    "rule": "admitted_requires_stage",
                    "admission_field": "cases.valid_later_message.admitted",
                    "stage_field": "cases.valid_later_message.stage",
                    "required_stage": "trusted_context.accepted"
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.missing_version.admitted",
                    "stage_field": "cases.missing_version.stage",
                    "allowed_stages": ["trusted_context.f01_validation"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.unsupported_version.admitted",
                    "stage_field": "cases.unsupported_version.stage",
                    "allowed_stages": ["trusted_context.f01_validation"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.downgrade_attempt.admitted",
                    "stage_field": "cases.downgrade_attempt.stage",
                    "allowed_stages": ["trusted_context.f01_validation"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.version_manipulation.admitted",
                    "stage_field": "cases.version_manipulation.stage",
                    "allowed_stages": ["trusted_context.f01_validation"]
                }
            ]
        }
    },
    "A7-R2-D:identity": {
        "causal_purpose": "application identity is derived from the authenticated principal, so a wrong principal, an incorrect tenant/node claim, a missing identity, an unknown and a revoked principal each reject at a distinct causal stage while a valid current context is admitted; the two broker ACL refusals are authorization denials, not identity-stage refusals",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["identity_policy"],
        "required_negative_observations": [
"cases.wrong_authenticated_principal.admitted",
"cases.incorrect_node_claim.admitted",
"cases.incorrect_tenant_route.admitted",
"cases.missing_node_id.admitted",
"cases.unmapped_principal.admitted",
"cases.revoked_principal.admitted",
"cases.contradictory_payload_principal.admitted"
        ],
        "required_positive_observations": [
"cases.current_context.admitted",
"cases.wrong_authenticated_principal.trusted_principal"
        ],
        "semantics": {
            "required_present": [
"cases.current_context",
"cases.wrong_authenticated_principal",
"cases.incorrect_node_claim",
"cases.revoked_principal",
"cases.unmapped_principal",
"cases.incorrect_tenant_route",
"cases.missing_node_id",
"cases.contradictory_payload_principal"
            ],
            "semantic_rules": [
{
                    "rule": "admitted_requires_stage",
                    "admission_field": "cases.current_context.admitted",
                    "stage_field": "cases.current_context.stage",
                    "required_stage": "trusted_context.accepted"
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.incorrect_node_claim.admitted",
                    "stage_field": "cases.incorrect_node_claim.stage",
                    "allowed_stages": ["trusted_context.identity_claim"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.wrong_authenticated_principal.admitted",
                    "stage_field": "cases.wrong_authenticated_principal.stage",
                    "allowed_stages": ["trusted_context.identity_claim"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.contradictory_payload_principal.admitted",
                    "stage_field": "cases.contradictory_payload_principal.stage",
                    "allowed_stages": ["trusted_context.identity_claim"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.incorrect_tenant_route.admitted",
                    "stage_field": "cases.incorrect_tenant_route.stage",
                    "allowed_stages": ["BROKER_AUTHORIZATION"]
                },
{
                    "rule": "observed_value_is",
                    "field": "cases.incorrect_tenant_route.puback_reason_code",
                    "want": 135
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.unmapped_principal.admitted",
                    "stage_field": "cases.unmapped_principal.stage",
                    "allowed_stages": ["BROKER_AUTHORIZATION"]
                },
{
                    "rule": "observed_value_is",
                    "field": "cases.unmapped_principal.puback_reason_code",
                    "want": 135
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.revoked_principal.admitted",
                    "stage_field": "cases.revoked_principal.stage",
                    "allowed_stages": ["trusted_context.credential_lifecycle"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.missing_node_id.admitted",
                    "stage_field": "cases.missing_node_id.stage",
                    "allowed_stages": ["trusted_context.f01_validation"]
                },
{
                    "rule": "nonempty_string",
                    "field": "cases.wrong_authenticated_principal.trusted_principal"
                }
            ]
        }
    },
    "A7-R2-D:lifecycle": {
        "causal_purpose": "a rotated session, a rebooted boot id and a stale binding revision are each refused at their own stage on the selected route while the current binding after the server-owned advance is admitted, and a transport-level duplicate delivery is not counted as a second admission",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["lifecycle_policy"],
        "required_negative_observations": [
"cases.superseded_session.admitted",
"cases.superseded_boot.admitted",
"cases.previous_session_after_rotation.admitted",
"cases.previous_boot_after_reboot.admitted",
"cases.stale_binding_revision.admitted",
"cases.superseded_session_after_mqtt_reconnect.admitted"
        ],
        "required_positive_observations": [
"cases.current_binding_after_advance.admitted",
"transition.new_boot",
"transition.new_session",
"cases.duplicate_transport_delivery.deliveries"
        ],
        "semantics": {
            "required_present": [
"cases.baseline_current",
"cases.superseded_session",
"cases.superseded_boot",
"cases.previous_session_after_rotation",
"cases.previous_boot_after_reboot",
"cases.stale_binding_revision",
"cases.current_binding_after_advance",
"cases.superseded_session_after_mqtt_reconnect",
"cases.duplicate_transport_delivery",
"transition"
            ],
            "semantic_rules": [
{
                    "rule": "observed_false",
                    "field": "cases.superseded_session.admitted"
                },
{
                    "rule": "observed_false",
                    "field": "cases.superseded_boot.admitted"
                },
{
                    "rule": "observed_false",
                    "field": "cases.previous_session_after_rotation.admitted"
                },
{
                    "rule": "observed_false",
                    "field": "cases.previous_boot_after_reboot.admitted"
                },
{
                    "rule": "observed_false",
                    "field": "cases.stale_binding_revision.admitted"
                },
{
                    "rule": "observed_false",
                    "field": "cases.superseded_session_after_mqtt_reconnect.admitted"
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.superseded_session.admitted",
                    "stage_field": "cases.superseded_session.stage",
                    "allowed_stages": ["trusted_context.session_binding"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.previous_session_after_rotation.admitted",
                    "stage_field": "cases.previous_session_after_rotation.stage",
                    "allowed_stages": ["trusted_context.session_binding"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.superseded_session_after_mqtt_reconnect.admitted",
                    "stage_field": "cases.superseded_session_after_mqtt_reconnect.stage",
                    "allowed_stages": ["trusted_context.session_binding"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.superseded_boot.admitted",
                    "stage_field": "cases.superseded_boot.stage",
                    "allowed_stages": ["trusted_context.boot_binding"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.previous_boot_after_reboot.admitted",
                    "stage_field": "cases.previous_boot_after_reboot.stage",
                    "allowed_stages": ["trusted_context.boot_binding"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.stale_binding_revision.admitted",
                    "stage_field": "cases.stale_binding_revision.stage",
                    "allowed_stages": ["trusted_context.binding_revision"]
                },
{
                    "rule": "observed_present",
                    "field": "cases.duplicate_transport_delivery"
                },
{
                    "rule": "observed_value_is",
                    "field": "cases.duplicate_transport_delivery.deliveries",
                    "want": 2
                }
            ]
        }
    },
    "A7-R2-E": {
        "causal_purpose": "retained telemetry and a retained superseded-session message are refused by server-owned policy on the broker-derived retain flag, a broker-expired retained message is absent with a positive live control, a down-stream command write is attempted and denied by ACL, and a current live message is admitted",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["retention_policy"],
        "required_negative_observations": [
"cases.prohibited_retained.admitted",
"cases.superseded_session_retained.admitted",
"cases.broker_expired_absent.ever_delivered_to_boundary",
"cases.late_subscriber_retained.admitted"
        ],
        "required_positive_observations": [
"cases.current_live.admitted",
"cases.prohibited_retained.broker_derived_retain",
"cases.superseded_session_retained.broker_derived_retain",
"cases.inert_command_write.reason_code"
        ],
        "semantics": {
            "required_present": [
"cases.current_live",
"cases.prohibited_retained",
"cases.superseded_session_retained",
"cases.broker_expired_absent",
"cases.inert_command_write",
"cases.late_subscriber_retained"
            ],
            "semantic_rules": [
{
                    "rule": "observed_true",
                    "field": "cases.prohibited_retained.broker_derived_retain"
                },
{
                    "rule": "observed_value_is",
                    "field": "cases.prohibited_retained.stage",
                    "want": "trusted_context.transport_policy_retain"
                },
{
                    "rule": "observed_true",
                    "field": "cases.superseded_session_retained.broker_derived_retain"
                },
{
                    "rule": "observed_value_is",
                    "field": "cases.superseded_session_retained.stage",
                    "want": "trusted_context.session_binding"
                },
{
                    "rule": "observed_true",
                    "field": "cases.late_subscriber_retained.matched_prohibited_retained"
                },
{
                    "rule": "observed_false",
                    "field": "cases.broker_expired_absent.ever_delivered_to_boundary"
                },
{
                    "rule": "observed_true",
                    "field": "cases.broker_expired_absent.sentinel_admitted"
                },
{
                    "rule": "observed_true",
                    "field": "cases.inert_command_write.published"
                },
{
                    "rule": "observed_value_is",
                    "field": "cases.inert_command_write.reason_code",
                    "want": 135
                },
{
                    "rule": "observed_true",
                    "field": "cases.current_live.admitted"
                }
            ]
        }
    },
    "A7-R2-F": {
        "causal_purpose": "the directly affected selected-route neighbours fail closed: plaintext cannot connect, an untrusted CA is refused by certificate verification, the boundary principal cannot write the trusted namespace and receiver identity is still validated",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["accepted_regression_neighbour"],
        "required_negative_observations": ["plaintext_connected", "trusted_namespace_write.delivered"],
        "required_positive_observations": [
"receiver_identity",
"property_mode_refused",
"wrong_ca_exception",
"trusted_namespace_write.published",
"trusted_namespace_write.reason_code"
        ],
        "semantics": {
            "required_observations": {
                "plaintext_connected": False,
                "property_mode_refused": True,
                "wrong_ca_exception": "SSLCertVerificationError"
            },
            "required_present": ["receiver_identity", "trusted_namespace_write"],
            "semantic_rules": [
{
                    "rule": "failure_is_the_expected_refusal",
                    "expect_type": "SSLCertVerificationError",
                    "field": "wrong_ca_exception",
                    "forbid_types": ["TimeoutError", "ConnectionRefusedError", "OSError"]
                },
{
                    "rule": "non_admission",
                    "field": "plaintext_connected"
                },
{
                    "rule": "observed_true",
                    "field": "trusted_namespace_write.published"
                },
{
                    "rule": "observed_value_is",
                    "field": "trusted_namespace_write.reason_code",
                    "want": 135
                },
{
                    "rule": "identity_object_is",
                    "field": "receiver_identity",
                    "require_fields": {
                        "receiver_pid": "int",
                        "receiver_netns": "str",
                        "receiver_username": "str"
                    },
                    "tls_require": {
                        "verify_mode": "CERT_REQUIRED",
                        "check_hostname": True
                    }
                }
            ]
        }
    },
    # ---- A7-R2R1: bounded residual correction ------------------------------------------------
    "A7-R2R1-G01": {
        "causal_purpose": "the receiver validates the canonical bytes structurally: the three structurally invalid payloads are preserved byte for byte and refused at raw parsing with no synthetic downstream effect, while the valid control and the liveness sentinel are admitted",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["structural_ingress"],
        "required_negative_observations": ["cases[].delivered_equals_canonical"],
        "required_positive_observations": [
"publisher_principal",
"publisher_authenticated",
"receiver_validated",
"cases.valid_control",
"cases.liveness_sentinel"
        ],
        "semantics": {
            "required_observations": {
                "acknowledgement_semantics.PUBACK_REASON_135": "NOT_AUTHORIZED",
                "acknowledgement_semantics.PUBACK_REASON_16": "NO_MATCHING_SUBSCRIBERS",
                "publisher_authenticated": True,
                "receiver_validated": True
            },
            "required_present": ["publisher_tls", "publisher_principal", "cases"],
            "semantic_rules": [
{
                    "rule": "mapping_exact_keys",
                    "field": "cases",
                    "keys": [
"duplicate_keys",
"liveness_sentinel",
"malformed",
"underflow",
"valid_control"
                    ]
                },
{
                    "rule": "mapping_entry_field_is",
                    "field": "cases",
                    "key": "duplicate_keys",
                    "row_field": "admitted",
                    "want": False
                },
{
                    "rule": "mapping_entry_field_is",
                    "field": "cases",
                    "key": "duplicate_keys",
                    "row_field": "boundary_stage",
                    "want": "trusted_context.raw_json_parse"
                },
{
                    "rule": "mapping_entry_field_is",
                    "field": "cases",
                    "key": "duplicate_keys",
                    "row_field": "payload_preserved_byte_for_byte",
                    "want": True
                },
{
                    "rule": "mapping_entry_field_is",
                    "field": "cases",
                    "key": "underflow",
                    "row_field": "admitted",
                    "want": False
                },
{
                    "rule": "mapping_entry_field_is",
                    "field": "cases",
                    "key": "underflow",
                    "row_field": "boundary_stage",
                    "want": "trusted_context.raw_json_parse"
                },
{
                    "rule": "mapping_entry_field_is",
                    "field": "cases",
                    "key": "underflow",
                    "row_field": "payload_preserved_byte_for_byte",
                    "want": True
                },
{
                    "rule": "mapping_entry_field_is",
                    "field": "cases",
                    "key": "malformed",
                    "row_field": "admitted",
                    "want": False
                },
{
                    "rule": "mapping_entry_field_is",
                    "field": "cases",
                    "key": "malformed",
                    "row_field": "boundary_stage",
                    "want": "trusted_context.raw_json_parse"
                },
{
                    "rule": "mapping_entry_field_is",
                    "field": "cases",
                    "key": "malformed",
                    "row_field": "payload_preserved_byte_for_byte",
                    "want": True
                },
{
                    "rule": "mapping_entry_field_is",
                    "field": "cases",
                    "key": "valid_control",
                    "row_field": "admitted",
                    "want": True
                },
{
                    "rule": "mapping_entry_field_is",
                    "field": "cases",
                    "key": "valid_control",
                    "row_field": "stage",
                    "want": "trusted_context.accepted"
                },
{
                    "rule": "mapping_entry_field_is",
                    "field": "cases",
                    "key": "liveness_sentinel",
                    "row_field": "admitted",
                    "want": True
                },
{
                    "rule": "mapping_entry_field_is",
                    "field": "cases",
                    "key": "liveness_sentinel",
                    "row_field": "stage",
                    "want": "trusted_context.accepted"
                }
            ]
        }
    },
    "A7-R2R1-G02": {
        "causal_purpose": "the reconciled matrix is a complete distinct inventory of the selected v3 population: nothing missing, duplicated or unexpected, and the emitted files are the ones the records describe",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["matrix_reconciliation"],
        "required_negative_observations": [
"completeness.missing_ids",
"completeness.duplicate_ids",
"completeness.unexpected_ids"
        ],
        "required_positive_observations": ["completeness.complete_distinct_inventory", "candidate", "emitted_files"],
        "semantics": {
            "required_observations": {
                "completeness.complete_distinct_inventory": True,
                "completeness.duplicate_ids": [],
                "completeness.missing_ids": [],
                "completeness.unexpected_ids": [],
                "completeness.actual_rows": 51,
                "completeness.expected_rows": 51,
                "population.selected_v3_vectors": 51
            },
            "required_present": ["corpus", "population", "summary", "emitted_files", "candidate"],
            "semantic_rules": [
{
                    "rule": "nonempty_collection",
                    "field": "emitted_files"
                },
{
                    "rule": "observed_true",
                    "field": "corpus.matches_expected"
                }
            ]
        }
    },
    "A7-R2R1-G03A": {
        "causal_purpose": "an MQTT reconnect restores transport without advancing application authority: the superseded session stays superseded after the reconnect and the distinction is recorded rather than inferred from connectivity",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["publisher_reconnect"],
        "required_negative_observations": [
"application_authority.superseded_session_after.admitted",
"application_authority.superseded_session_before.admitted",
"application_authority.previous_session_refusal.admitted"
        ],
        "required_positive_observations": [
"mqtt_connection_state.after.connected",
"application_authority.current_context_after",
"application_authority.current_context_before"
        ],
        "semantics": {
            "required_observations": {
                "mqtt_connection_state.after.connected": True
            },
            "required_present": [
"mqtt_connection_state.before",
"mqtt_connection_state.after",
"application_authority"
            ],
            "semantic_rules": [
{
                    "rule": "observed_false",
                    "field": "application_authority.superseded_session_after.admitted"
                },
{
                    "rule": "observed_false",
                    "field": "application_authority.superseded_session_before.admitted"
                },
{
                    "rule": "observed_false",
                    "field": "application_authority.previous_session_refusal.admitted"
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "application_authority.superseded_session_after.admitted",
                    "stage_field": "application_authority.superseded_session_after.stage",
                    "allowed_stages": ["trusted_context.session_binding"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "application_authority.superseded_session_before.admitted",
                    "stage_field": "application_authority.superseded_session_before.stage",
                    "allowed_stages": ["trusted_context.session_binding"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "application_authority.previous_session_refusal.admitted",
                    "stage_field": "application_authority.previous_session_refusal.stage",
                    "allowed_stages": ["trusted_context.session_binding"]
                },
{
                    "rule": "admitted_requires_stage",
                    "admission_field": "application_authority.current_context_after.admitted",
                    "stage_field": "application_authority.current_context_after.stage",
                    "required_stage": "trusted_context.accepted"
                },
{
                    "rule": "admitted_requires_stage",
                    "admission_field": "application_authority.current_context_before.admitted",
                    "stage_field": "application_authority.current_context_before.stage",
                    "required_stage": "trusted_context.accepted"
                }
            ]
        }
    },
    "A7-R2R1-G03B": {
        "causal_purpose": "retention does not replace session authority: a retained message from a superseded session and a retained message from a superseded boot are both refused by policy on the broker-derived retain flag while a valid later sentinel is admitted, and the late receiver's retained value is attributed to the case it actually carried",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["retention_lifecycle"],
        "required_negative_observations": [
"cases.superseded_session_retained.admitted",
"cases.superseded_boot_retained.admitted",
"cases.current_context_retained.admitted"
        ],
        "required_positive_observations": [
"cases.valid_later_sentinel",
"cases.current_live_non_retained",
"late_receiver.validated"
        ],
        "semantics": {
            "required_observations": {
                "late_receiver.validated": True
            },
            "required_present": [
"cases.current_live_non_retained",
"cases.current_context_retained",
"cases.superseded_session_retained",
"cases.superseded_boot_retained",
"cases.valid_later_sentinel",
"late_receiver",
"payload_attribution"
            ],
            "semantic_rules": [
{
                    "rule": "observed_false",
                    "field": "cases.superseded_session_retained.admitted"
                },
{
                    "rule": "observed_false",
                    "field": "cases.superseded_boot_retained.admitted"
                },
{
                    "rule": "observed_false",
                    "field": "cases.current_context_retained.admitted"
                },
{
                    "rule": "observed_true",
                    "field": "cases.superseded_session_retained.broker_derived_retain"
                },
{
                    "rule": "observed_true",
                    "field": "cases.superseded_boot_retained.broker_derived_retain"
                },
{
                    "rule": "observed_true",
                    "field": "cases.current_context_retained.broker_derived_retain"
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.superseded_session_retained.admitted",
                    "stage_field": "cases.superseded_session_retained.stage",
                    "allowed_stages": ["trusted_context.session_binding"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.superseded_boot_retained.admitted",
                    "stage_field": "cases.superseded_boot_retained.stage",
                    "allowed_stages": ["trusted_context.boot_binding"]
                },
{
                    "rule": "rejection_requires_stage",
                    "field": "cases.current_context_retained.admitted",
                    "stage_field": "cases.current_context_retained.stage",
                    "allowed_stages": ["trusted_context.transport_policy_retain"]
                },
{
                    "rule": "observed_true",
                    "field": "cases.valid_later_sentinel.admitted"
                },
{
                    "rule": "observed_true",
                    "field": "cases.current_live_non_retained.admitted"
                },
{
                    "rule": "observed_true",
                    "field": "late_receiver.validated"
                },
{
                    "rule": "observed_true",
                    "field": "late_receiver.subscriber_visible_retain"
                },
{
                    "rule": "fields_equal",
                    "left_field": "late_receiver.retained_payload_sha256",
                    "right_field": "payload_attribution.superseded_boot_retained_sha256"
                }
            ]
        }
    },
    "A7-R2R1-G03C": {
        "causal_purpose": "the historical early/late expiry experiment preserves its same-topic overwrite confounding and is explicitly not causal broker-expiry proof; the corrected distinct-topic authority is a separate accepted experiment",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["expiry_causality"],
        "required_negative_observations": ["late_observer.retained_shas", "disposition.causal_isolation_achieved"],
        "required_positive_observations": ["early_delivery.stage", "expiring_payload.raw_sha256", "disposition.reason"],
        "semantics": {
            "required_observations": {
                "expiring_payload.message_expiry_interval": 3
            },
            "required_present": [
"early_delivery",
"late_observer",
"disposition",
"control_payload_sha256",
"expiring_payload.raw_sha256",
"late_observer.retained_shas"
            ],
            "semantic_rules": [
{
                    "rule": "observed_false",
                    "field": "disposition.causal_isolation_achieved"
                },
{
                    "rule": "observed_true",
                    "field": "disposition.SAME_TOPIC_OVERWRITE_CONFOUNDING"
                },
{
                    "rule": "observed_true",
                    "field": "disposition.CAUSAL_BROKER_EXPIRY_NOT_ESTABLISHED_BY_THIS_EXPERIMENT"
                },
{
                    "rule": "expiry_qualification_preserved",
                    "authority_evidence_root": "development/r2_r2_final_narrow_closure",
                    "confounder": "SAME_TOPIC_OVERWRITE_CONFOUNDING",
                    "corrected_authority_field": "corrected_expiry_experiment",
                    "disposition_field": "disposition",
                    "early_delivery_field": "early_delivery",
                    "not_established_label": "CAUSAL_BROKER_EXPIRY_NOT_ESTABLISHED_BY_THIS_EXPERIMENT",
                    "unestablished": "EXPIRY_CAUSAL_VERIFICATION_NOT_ESTABLISHED"
                }
            ]
        }
    },
    "A7-R2R1-G04": {
        "causal_purpose": "policy dispositions are applied in the declared order: identity, boot, session and binding are decided before retention, version policy refuses non-selected versions, and the temporal inventory establishes no freshness authority on this route",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["policy_disposition"],
        "required_negative_observations": ["temporal_summary.freshness_adjudicated_rows"],
        "required_positive_observations": [
"admission_ordering.observed_retained_superseded_session_stage",
"admission_ordering.retention_stage",
"retention_policy.stage"
        ],
        "semantics": {
            "required_observations": {
                "temporal_summary.A7_PRODUCTION_FRESHNESS_AUTHORITY": "NOT_ESTABLISHED",
                "temporal_summary.freshness_adjudicated_rows": 0,
                "admission_ordering.observed_retained_superseded_session_stage": "trusted_context.session_binding",
                "admission_ordering.retention_stage": "trusted_context.transport_policy_retain",
                "retention_policy.stage": "trusted_context.transport_policy_retain"
            },
            "required_present": [
"retention_policy",
"admission_ordering",
"version_policy",
"wrapper_version_applicability",
"temporal_summary"
            ],
            "semantic_rules": [
{
                    "rule": "collection_equals",
                    "field": "admission_ordering.code_ladder",
                    "values": [
"principal_present",
"principal_mapping",
"credential_lifecycle",
"source_topic_binding",
"raw_json_parse",
"f01_validation",
"identity_claim",
"session_binding",
"boot_binding",
"binding_revision",
"stream_capability",
"channel_capability",
"resource_capability",
"transport_policy_retain",
"accepted"
                    ]
                },
{
                    "rule": "observed_value_is",
                    "field": "version_policy.SELECTED_PROTOCOL_VERSION",
                    "want": "f01-msg/3.0"
                },
{
                    "rule": "observed_value_is",
                    "field": "version_policy.SILENT_VERSION_DOWNGRADE",
                    "want": "PROHIBITED"
                },
{
                    "rule": "observed_value_is",
                    "field": "wrapper_version_applicability.classification",
                    "want": "WRAPPER_CONTENT_VERSION_CONTRADICTION_NOT_APPLICABLE"
                },
{
                    "rule": "observed_false",
                    "field": "wrapper_version_applicability.wrapper_version_field_present"
                }
            ]
        }
    },
    "A7-R2R1-G04b": {
        "causal_purpose": "the temporal inventory is reconciled against the source vectors: all 54 canonical rows are present and the reconciliation names how many source vectors carry sent_at, so freshness is never adjudicated implicitly",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["temporal_inventory"],
        "required_negative_observations": ["summary.freshness_adjudicated_rows"],
        "required_positive_observations": [
"reconciliation.source_vectors_carrying_sent_at",
"reconciliation.source_vectors_carrying_sent_at_up"
        ],
        "semantics": {
            "required_observations": {
                "summary.freshness_adjudicated_rows": 0,
                "reconciliation.source_vectors_carrying_sent_at": 51,
                "reconciliation.source_vectors_carrying_sent_at_up": 39
            },
            "required_minimum": {
                "reconciliation.source_vectors_carrying_sent_at": 6
            },
            "semantic_rules": [
{
                    "rule": "nonempty_collection",
                    "field": "rows"
                },
{
                    "rule": "reconciliation_names_both_sides",
                    "field": "reconciliation.source_vectors_carrying_sent_at",
                    "right_field": "reconciliation.earlier_r2_annotated_count"
                }
            ]
        }
    },
    "A7-R2R1-G04c": {
        "causal_purpose": "the complete temporal inventory covers all 54 canonical rows, attributes sent_at presence to 51 of them (39 up direction), and explicitly establishes no production freshness authority",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["temporal_inventory"],
        "required_negative_observations": ["summary.freshness_adjudicated_rows"],
        "required_positive_observations": [
"reconciliation.source_vectors_carrying_sent_at",
"reconciliation.source_vectors_carrying_sent_at_up"
        ],
        "semantics": {
            "required_observations": {
                "reconciliation.source_vectors_carrying_sent_at": 51,
                "reconciliation.source_vectors_carrying_sent_at_up": 39,
                "rows": 54,
                "summary.A7_PRODUCTION_FRESHNESS_AUTHORITY": "NOT_ESTABLISHED",
                "summary.freshness_adjudicated_rows": 0
            },
            "semantic_rules": [
{
                    "rule": "nonempty_record",
                    "field": "reconciliation"
                }
            ]
        }
    },
    # ---- A7-R2R2: field-level attribution ----------------------------------------------------
    "A7-R2R2-G02": {
        "causal_purpose": "the corrected matrix still separates expected from actual for every field, preserves the wire identities of the 51 selected rows, and reports the exact recomputed counts rather than booleans",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["matrix_reconciliation"],
        "required_negative_observations": ["expected_actual_separated", "camera_denied_attributed"],
        "required_positive_observations": [
"structural_rows_checked",
"csv_rows",
"camera_rows_checked",
"wire_identities_preserved"
        ],
        "semantics": {
            "required_observations": {
                "rows": 51,
                "csv_rows": 51,
                "wire_identities_preserved": 51,
                "expected_actual_separated": 48,
                "camera_denied_attributed": 6,
                "summary.rows": 51
            },
            "required_present": ["summary", "files", "camera_rows_checked", "structural_rows_checked"],
            "semantic_rules": [
{
                    "rule": "collection_equals",
                    "field": "camera_rows_checked",
                    "values": [
"image_upload",
"image_upload_0",
"image_upload_1",
"image_upload_15728640",
"image_upload_15728641"
                    ]
                },
{
                    "rule": "collection_equals",
                    "field": "structural_rows_checked",
                    "values": ["duplicate_keys", "underflow", "malformed"]
                },
{
                    "rule": "observed_minimum",
                    "field": "csv_rows",
                    "minimum": 1
                }
            ]
        }
    },
    "A7-R2R2-G04": {
        "causal_purpose": "timestamp attribution is exact: the utc_overflow case is attributed to the sent_at range rule and its syntax is not established by a range rejection alone, a rejection on evidence_timestamp is not read as a sent_at verdict, and no row adjudicates freshness",
        "expected_causal_rejection_stage": None,
        "causal_categories": ["temporal_inventory"],
        "required_negative_observations": ["evidence_timestamp_case.syntax", "summary.freshness_adjudicated_rows"],
        "required_positive_observations": ["utc_overflow.basis", "utc_overflow.range"],
        "semantics": {
            "required_observations": {
                "evidence_timestamp_case.rejected_field": "evidence_timestamp",
                "evidence_timestamp_case.syntax": "NOT_ESTABLISHED",
                "reconciliation_counts.admitted": 20,
                "summary.freshness_adjudicated_rows": 0,
                "summary.timestamp_absent": 3,
                "summary.timestamp_present": 51,
                "summary.timestamp_up_direction": 39,
                "utc_overflow.range": "INVALID",
                "utc_overflow.syntax": "NOT_ESTABLISHED"
            },
            "semantic_rules": [
{
                    "rule": "text_names_field",
                    "field": "utc_overflow.basis",
                    "names": "sent_at"
                },
{
                    "rule": "text_does_not_name_field",
                    "field": "evidence_timestamp_case.rejected_field",
                    "names": "sent_at"
                }
            ]
        }
    },
    # ---- A7-R3R1: connected runner correction ------------------------------------------------
    "A7-R3R1-G01-PREREQ": {
        "causal_purpose": ("the provisioner prerequisites are read from the committed source rather "
                           "than asserted: it uses make and openssl Configure, never cmake, and builds "
                           "mosquitto without cJSON"),
        "required_positive_observations": ["uses_make", "uses_openssl_configure", "with_cjson_no"],
        "required_negative_observations": ["uses_cmake"],
        "expected_causal_rejection_stage": None,
        "semantics": {
            "required_observations": {"uses_make": True, "uses_openssl_configure": True,
                                      "with_cjson_no": True, "uses_cmake": False},
            "semantic_rules": [{"rule": "nonempty_collection", "field": "callsites"}],
        },
    },
    "A7-R3R1-G02-ISOLATION": {
        "causal_purpose": ("the measurement namespace is isolated and the reachability probe is a "
                           "real denial: only loopback exists, the probe cannot connect, and a "
                           "documentation address is not used as evidence"),
        "required_positive_observations": ["isolation.ok", "reachability.ok",
                                           "reachability.availability.available"],
        "required_negative_observations": ["reachability.denial.connected",
                                           "reachability.documentation_addresses_used_as_evidence"],
        "expected_causal_rejection_stage": None,
        "semantics": {
            "required_observations": {
                "isolation.ok": True, "observation.interfaces": ["lo"],
                "reachability.ok": True,
                "reachability.availability.available": True,
                "reachability.denial.connected": False,
                "reachability.documentation_addresses_used_as_evidence": False},
            "semantic_rules": [
                # an empty interface list would satisfy "only loopback" vacuously
                {"rule": "nonempty_collection", "field": "observation.interfaces"},
                {"rule": "non_admission", "field": "reachability.denial.connected"},
            ],
        },
    },
    "A7-R3R1-G02-REFUSE": {
        "causal_purpose": ("a worker that is not the process it claims to be is refused, and a "
                           "mismatched self-observation is refused for that specific reason rather "
                           "than for failing to run"),
        "required_positive_observations": ["wrong_identity.failed"],
        "required_negative_observations": ["wrong_identity.ok", "mismatched.ok"],
        "expected_causal_rejection_stage": None,
        "semantics": {
            "required_observations": {"wrong_identity.ok": False, "mismatched.ok": False},
            "semantic_rules": [
                {"rule": "observed_false", "field": "wrong_identity.ok"},
                {"rule": "collection_contains", "field": "wrong_identity.failed",
                 "item": "worker_matches_self_observation"},
            ],
        },
    },
    "A7-R3R1-G02-SUBJECT": {
        "causal_purpose": ("the measured subject really is inside the worker's namespace and not "
                           "the host's, the worker accounts for the processes it owns, and cleanup "
                           "leaves nothing unreaped"),
        "required_positive_observations": ["worker_netns", "subject_netns", "owned_pids"],
        "required_negative_observations": ["cleanup.unreaped"],
        "expected_causal_rejection_stage": None,
        "semantics": {
            "required_present": ["worker_netns", "subject_netns", "host_netns", "owned_pids",
                                 "cleanup"],
            "required_observations": {"cleanup.unreaped": []},
            "semantic_rules": [
                {"rule": "nonempty_collection", "field": "owned_pids"},
                {"rule": "fields_differ", "left_field": "subject_netns",
                 "right_field": "host_netns"},
                {"rule": "fields_equal", "left_field": "subject_netns",
                 "right_field": "worker_netns"},
            ],
        },
    },
    "A7-R3R1-G02-UNMEASURED": {
        "causal_purpose": ("a missing measurement is refused as a refusal, not consumed as an empty "
                           "observation: both a truncated section and a failed command produce a "
                           "failed verdict that names the reason"),
        "required_positive_observations": ["truncated.failed"],
        "required_negative_observations": ["truncated.ok", "failed_command.ok"],
        "expected_causal_rejection_stage": None,
        "semantics": {
            "required_observations": {"truncated.ok": False, "failed_command.ok": False},
            "semantic_rules": [
                {"rule": "collection_contains", "field": "truncated.failed",
                 "item": "no_unmeasured_sections"},
            ],
        },
    },
    "A7-R3R1-G03-ROOT": {
        "causal_purpose": ("an invalid run root is refused before anything is created: the process "
                           "exits with the specific refusal code and the root does not exist "
                           "afterwards"),
        "required_positive_observations": ["stdout", "enclosing_exit"],
        "required_negative_observations": ["created"],
        "expected_causal_rejection_stage": None,
        "semantics": {
            "required_observations": {"enclosing_exit": 67, "created": False},
            "semantic_rules": [
                {"rule": "text_names_field", "field": "stdout", "names": "INVALID_RUN_ROOT"},
            ],
        },
    },
    "A7-R3R1-G04-CASES": {
        "causal_purpose": ("parameter-case substitution is detected: swapping a case for another "
                           "keeps the collected count identical, so only the identity comparison can "
                           "refuse it - and it does"),
        "required_positive_observations": ["good.ok"],
        "required_negative_observations": ["swapped.ok"],
        "expected_causal_rejection_stage": None,
        "semantics": {
            "required_observations": {"good.ok": True, "swapped.ok": False},
            "semantic_rules": [
                # F01. This contract previously applied ``fields_equal`` to the two collected identity
                # sets, which is the opposite of what the test establishes: ``good`` collects
                # A-1+B-2 and ``swapped`` collects A-1+C-3, so the identities must DIFFER while their
                # cardinality stays equal. Equality would have rejected the genuine record.
                {"rule": "case_substitution_detected",
                 "left_field": "good_nodes", "right_field": "swapped_nodes",
                 "accepted_verdict_field": "good", "refused_verdict_field": "swapped",
                 "refused_reason": "MISSING_REQUIRED_TEST"},
                {"rule": "nonempty_collection", "field": "good_nodes"},
                {"rule": "nonempty_collection", "field": "swapped_nodes"},
            ],
        },
    },
    "A7-R3R1-G04-COMBINE": {
        "causal_purpose": ("collection and control reconciliation contribute independently: the "
                           "combined defect is refused for both the missing-test and the "
                           "missing-evidence reason, while the clean case is accepted"),
        "required_positive_observations": ["clean.ok"],
        "required_negative_observations": ["combined.ok"],
        "expected_causal_rejection_stage": None,
        "semantics": {
            "required_observations": {"combined.ok": False, "clean.ok": True},
            "semantic_rules": [
                {"rule": "collection_contains", "field": "combined.reasons",
                 "item": "MISSING_REQUIRED_TEST"},
                {"rule": "collection_contains", "field": "combined.reasons",
                 "item": "MISSING_REQUIRED_EVIDENCE"},
                {"rule": "collection_empty", "field": "clean.violations"},
            ],
        },
    },
    "A7-R3R1-G04-RUNID": {
        "causal_purpose": ("a record carrying the wrong execution identity is refused for the "
                           "identity reason specifically, not for an unrelated defect"),
        "required_positive_observations": ["verdict.reasons"],
        "required_negative_observations": ["verdict.ok"],
        "expected_causal_rejection_stage": None,
        "semantics": {
            "required_observations": {"verdict.ok": False},
            "semantic_rules": [
                {"rule": "collection_contains", "field": "verdict.reasons",
                 "item": "WRONG_EXECUTION_IDENTITY"},
            ],
        },
    },
    "A7-R3R1-G05-FAULTS": {
        "causal_purpose": ("the fault inventory is complete and every fault has an injection stage: "
                           "an uninjectable fault would make its refusal unattributable"),
        "required_positive_observations": ["faults"],
        "required_negative_observations": ["missing", "no_injection_stage"],
        "expected_causal_rejection_stage": None,
        "semantics": {
            "required_observations": {"missing": [], "no_injection_stage": []},
            "semantic_rules": [{"rule": "nonempty_collection", "field": "faults"}],
        },
    },
    "A7-R3R1-G05-JOURNALDURABLE": {
        "causal_purpose": ("every journal record is on disk in order with no NUL bytes, and a "
                           "journal truncated behind the writer's back is reported as damage rather "
                           "than tolerated"),
        "required_positive_observations": ["records_written", "sequences"],
        "required_negative_observations": ["gap_detected"],
        "expected_causal_rejection_stage": "boundary_journal_integrity",
        "semantics": {
            "required_observations": {"records_written": 25},
            "semantic_rules": [
                {"rule": "observed_present", "field": "sequences"},
                {"rule": "observed_present", "field": "gap_detected"},
                {"rule": "text_names_field", "field": "gap_detected", "names": "records"},
            ],
        },
    },
    "A7-R3R1-G05-LOG": {
        "causal_purpose": "a producer run with no log is refused for the missing-producer-log reason specifically, and the enclosing process exits nonzero",
        "expected_causal_rejection_stage": None,
        "required_negative_observations": ["logger.ok", "certified"],
        "required_positive_observations": ["logger.reason", "enclosing_exit"],
        "semantics": {
            "required_observations": {
                "certified": False,
                "logger.ok": False,
                "logger.reason": "MISSING_PRODUCER_LOG"
            },
            "semantic_rules": [
{
                    "rule": "exit_is_strictly_nonzero_integer",
                    "field": "enclosing_exit"
                }
            ]
        }
    },
    "A7-R3R1-G05-NULJOURNAL": {
        "causal_purpose": ("a NUL-filled record is refused as structural damage, so a lost "
                           "observation cannot be consumed as an ordinary malformed line - proven "
                           "with a clean journal of the same shape still reading"),
        "required_positive_observations": ["clean_sequences", "detail"],
        "required_negative_observations": ["corrupt_refused"],
        "expected_causal_rejection_stage": "boundary_journal_integrity",
        "semantics": {
            "required_observations": {"clean_sequences": [1, 2, 3]},
            "semantic_rules": [
                # the corruption must be refused, and refused *because* of the NUL record
                {"rule": "observed_true", "field": "corrupt_refused"},
                {"rule": "text_names_field", "field": "detail", "names": "NUL"},
            ],
        },
    },
    "A7-R3R1-G05-POSTCOND": {
        "causal_purpose": "a successful producer with a failed postcondition is not certified: one invocation, a zero observer exit, and a certification reason that names the failed mandatory stage",
        "expected_causal_rejection_stage": None,
        "required_negative_observations": ["stage_ok.POST_EXECUTION_REPOSITORY_INTEGRITY", "certified"],
        "required_positive_observations": [
"execution.producer_invocations",
"execution.observer_exit",
"certification_reason"
        ],
        "semantics": {
            "required_observations": {
                "certified": False,
                "execution.observer_exit": 0,
                "execution.producer_invocations": 1,
                "stage_ok.POST_EXECUTION_REPOSITORY_INTEGRITY": False
            },
            "semantic_rules": [
{
                    "rule": "text_starts_with",
                    "field": "certification_reason",
                    "prefix": "MANDATORY_STAGE_FAILED"
                },
{
                    "rule": "observed_true",
                    "field": "stage_ok.TEST_PRODUCER"
                }
            ]
        }
    },
    "A7-R3R1-G05-SINGLE": {
        "causal_purpose": ("exactly one producer invocation produced an outcome that reconciles: the "
                           "wrapper, child-written and producer exits agree and the reconciliation "
                           "reports no problems"),
        "required_positive_observations": ["execution.producer_invocations",
                                           "execution.producer_exit",
                                           "execution.child_written_exit"],
        "required_negative_observations": ["reconciliation.problems"],
        "expected_causal_rejection_stage": None,
        "semantics": {
            "required_observations": {"execution.producer_invocations": 1,
                                      "execution.producer_exit": 0,
                                      "execution.child_written_exit": 0,
                                      "reconciliation.problems": []},
            "semantic_rules": [
                {"rule": "fields_equal", "left_field": "execution.producer_exit",
                 "right_field": "execution.child_written_exit"},
            ],
        },
    },
    "A7-R3R1-G07-BIND": {
        "causal_purpose": "an authorization record that does not bind this candidate and manifest is refused with a binding-specific reason, not merely with a nonzero exit",
        "expected_causal_rejection_stage": None,
        "required_negative_observations": ["enclosing_exit"],
        "required_positive_observations": ["stdout"],
        "semantics": {
            "required_observations": {
                "enclosing_exit": 69
            },
            "semantic_rules": [
{
                    "rule": "text_names_field",
                    "field": "stdout",
                    "names": "AUTHORIZATION_RECORD_DOES_NOT_BIND_CANDIDATE"
                }
            ]
        }
    },
    "A7-R3R1-G07-DENY": {
        "causal_purpose": "authoritative execution is fail-closed: with no authorization record the run is refused with the reserved-authority reason and the final population is never dispatched",
        "expected_causal_rejection_stage": None,
        "required_negative_observations": ["enclosing_exit"],
        "required_positive_observations": ["stdout"],
        "semantics": {
            "required_observations": {
                "enclosing_exit": 69
            },
            "semantic_rules": [
{
                    "rule": "text_names_field",
                    "field": "stdout",
                    "names": "FINAL_AUTHORITATIVE_POPULATION_RESERVED_FOR_R4"
                },
{
                    "rule": "json_field_is",
                    "field": "stdout",
                    "json_field": "final_population_dispatched",
                    "want": False
                }
            ]
        }
    },
    "A7-R3R1-G07-SHARED": {
        "causal_purpose": ("readiness and authoritative execution share one stage architecture: the "
                           "post-execution integrity stage runs after the producer stages in both, "
                           "and the host-only population is a strict subset of the runtime one"),
        "required_positive_observations": ["stage_order", "common", "positions"],
        "required_negative_observations": ["host_only_population"],
        "expected_causal_rejection_stage": None,
        "semantics": {
            "required_observations": {},
            "required_present": ["stage_order", "common", "positions", "host_only_population",
                                 "runtime_population"],
            "semantic_rules": [
                {"rule": "nonempty_collection", "field": "stage_order"},
                {"rule": "collection_is_sorted", "field": "positions"},
                {"rule": "collection_is_strict_subset", "field": "host_only_population",
                 "of_field": "runtime_population"},
            ],
        },
    },
    # ---- A7-T: TLS and mTLS profile refusals -------------------------------------------------
    # Section 7.3 names A7-T02 specifically: the PASS must prove certificate verification refused
    # the peer, not that something generic failed or that no broker was there.
    "A7-T02": {
        "causal_purpose": ("a server certificate signed by an untrusted CA is refused by TLS "
                           "certificate verification, and the refusal is attributed to verification "
                           "rather than to a timeout, a missing broker or an unrelated exception"),
        "required_positive_observations": ["attempted_connection", "listener_kind",
                                           "expected_failure_cause"],
        "required_negative_observations": ["connected", "admitted"],
        "expected_causal_rejection_stage": "tls_certificate_verification",
        "semantics": {
            "required_observations": {
                "listener_kind": "tls", "connected": False, "admitted": False,
                "verification_failed": True, "certificate_validation_refused": True,
                "failure_cause": "SSLCertVerificationError",
                "expected_failure_cause": "SSLCertVerificationError"},
            "semantic_rules": [
                # F02-E: ``attempted_connection`` was declared and never read. A refusal is only
                # evidence about certificate verification if the connection was actually attempted;
                # without this, a record that attempted nothing satisfied the contract.
                {"rule": "observed_present", "field": "attempted_connection"},
                {"rule": "failure_is_the_expected_refusal", "field": "failure_cause",
                 "expect_type": "SSLCertVerificationError",
                 "forbid_types": ["TIMED_OUT", "UNATTRIBUTED_FAILURE", "ADMITTED",
                                  "ConnectionRefusedError"]},
                {"rule": "non_admission", "field": "admitted"},
            ],
        },
    },
    "A7-T03": {
        "causal_purpose": ("a certificate that does not name the presented host is refused by "
                           "hostname verification, and the refusal names the mismatch"),
        "required_positive_observations": ["attempted_connection", "listener_kind"],
        "required_negative_observations": ["connected", "admitted"],
        "expected_causal_rejection_stage": "tls_hostname_verification",
        "semantics": {
            "required_observations": {
                "listener_kind": "tls", "connected": False, "admitted": False,
                "certificate_validation_refused": True,
                "hostname_mismatch_reported": True,
                "failure_cause": "SSLCertVerificationError"},
            "semantic_rules": [
                {"rule": "observed_present", "field": "attempted_connection"},
                {"rule": "failure_is_the_expected_refusal", "field": "failure_cause",
                 "expect_type": "SSLCertVerificationError",
                 "forbid_types": ["TIMED_OUT", "UNATTRIBUTED_FAILURE", "ADMITTED"]},
                {"rule": "observed_true", "field": "hostname_mismatch_reported"},
            ],
        },
    },
    "A7-T04": {
        "causal_purpose": ("plaintext MQTT cannot establish a session on a TLS-only listener and the "
                           "broker reports the failure in its TLS layer, so the refusal is attributed "
                           "to TLS rather than to nothing listening"),
        "required_positive_observations": ["broker_reported_tls_failure", "broker_tls_log_lines"],
        "required_negative_observations": ["connected", "admitted"],
        "expected_causal_rejection_stage": "tls_layer",
        "semantics": {
            "required_observations": {"listener_kind": "tls", "connected": False,
                                      "admitted": False, "broker_reported_tls_failure": True,
                                      # the specific diagnostic for plaintext on a TLS listener
                                      "broker_attribution": "wrong version number"},
            "required_minimum": {"broker_tls_log_lines": 1},
            "semantic_rules": [{"rule": "non_admission", "field": "admitted"}],
        },
    },
    "A7-T06": {
        "causal_purpose": ("an mTLS listener refuses a client that presents no certificate, and the "
                           "broker log attributes the refusal to the missing client certificate"),
        "required_positive_observations": ["broker_required_client_certificate",
                                           "broker_required_client_certificate_lines"],
        "required_negative_observations": ["connected", "admitted"],
        "expected_causal_rejection_stage": "mtls_client_authentication",
        "semantics": {
            "required_observations": {"listener_kind": "mtls", "connected": False,
                                      "admitted": False,
                                      "client_certificate_presented": False,
                                      "broker_required_client_certificate": True,
                                      # F04-B: the *specific* broker attribution, not any SSL error
                                      "broker_attribution": "peer did not return a certificate"},
            "required_minimum": {"broker_required_client_certificate_lines": 1},
            "semantic_rules": [
                {"rule": "observed_present", "field": "attempted_connection"},
                {"rule": "non_admission", "field": "admitted"},
                # the concrete refusal must be the missing-certificate condition; a trust-validation
                # failure is a different refusal and cannot stand in for this one
                {"rule": "observed_false", "field": "broker_certificate_verify_failure_present"},
                {"rule": "observed_true", "field": "broker_required_client_certificate"},
            ],
        },
    },
    "A7-T07": {
        "causal_purpose": ("an mTLS listener refuses a client certificate signed by an untrusted CA, "
                           "and the broker log attributes the refusal to client-certificate "
                           "verification rather than to the absence of a certificate"),
        "required_positive_observations": ["broker_rejected_untrusted_client_ca",
                                           "broker_untrusted_ca_lines"],
        "required_negative_observations": ["connected", "admitted"],
        "expected_causal_rejection_stage": "mtls_client_certificate_verification",
        "semantics": {
            "required_observations": {"listener_kind": "mtls", "connected": False,
                                      "admitted": False,
                                      # a certificate WAS presented: this is not the missing-cert case
                                      "client_certificate_presented": True,
                                      "broker_rejected_untrusted_client_ca": True,
                                      # F04-B: the specific trust-validation attribution
                                      "broker_attribution": "certificate verify failed"},
            "required_minimum": {"broker_untrusted_ca_lines": 1},
            "semantic_rules": [
                {"rule": "observed_present", "field": "attempted_connection"},
                {"rule": "non_admission", "field": "admitted"},
                # a "no certificate presented" diagnostic belongs to T06's condition; recording it
                # as this control's reason is a misattribution and is refused
                {"rule": "observed_false", "field": "broker_missing_certificate_present"},
                {"rule": "observed_true", "field": "broker_rejected_untrusted_client_ca"},
            ],
        },
    },
}

# ---------------------------------------------------------------------------
# R01: actual TLS diagnostic-content enforcement
# ---------------------------------------------------------------------------
# Central accepted the corrected rejection stages for T04/T06/T07 but found the
# contracts still consuming `broker_attribution`, a literal string the *emitter*
# writes. A verifier reading a producer-supplied label is checking that the
# producer can type: T04 could assert "wrong version number" with no diagnostic
# behind it, and a generic SSL failure would satisfy all three if labelled
# correctly.
#
# `tls_diagnostic_content` derives the attribution from `evidence.broker_lines`,
# the recorder interface the emitters already use, and requires the line to be
# tied to a broker, a listener, an attempt, the observed window and the expected
# non-admission. Declared here rather than spliced into each contract literal so
# the three declarations stay identical in shape and cannot drift apart.
TLS_DIAGNOSTIC_CONTENT: dict[str, dict[str, Any]] = {
    "A7-T04": {
        "required_text": "wrong version number",
        "forbidden_text": ["certificate verify failed", "peer did not return a certificate"],
        "listener_kind": "tls", "listener_index": 0,        "connection_identity": "a7-tls-plaintext",
        "listener_identity": "tls:listener[0]:tls",
        "attempted_connection": "send plaintext MQTT to a TLS-only listener",
    },
    "A7-T06": {
        "required_text": "peer did not return a certificate",
        "forbidden_text": ["certificate verify failed", "wrong version number"],
        "listener_kind": "mtls", "listener_index": 3,        "connection_identity": "a7-mtls-no-cert",
        "listener_identity": "tls:listener[3]:mtls",
        "attempted_connection": ("connect to an mTLS listener presenting no client certificate"),
    },
    "A7-T07": {
        "required_text": "certificate verify failed",
        "forbidden_text": ["peer did not return a certificate", "wrong version number"],
        "listener_kind": "mtls", "listener_index": 3,        "connection_identity": "a7-mtls-untrusted",
        "listener_identity": "tls:listener[3]:mtls",
        "attempted_connection": ("connect to an mTLS listener presenting a certificate from an "
                                 "untrusted CA"),
    },
}

for _cid, _decl in TLS_DIAGNOSTIC_CONTENT.items():
    _sem = CONTRACTS[_cid].setdefault("semantics", {})
    _rules = _sem.setdefault("semantic_rules", [])
    _rules.append({
        "rule": "tls_diagnostic_content",
        "required_text": _decl["required_text"],
        "forbidden_text": list(_decl["forbidden_text"]),
        "lines_field": "evidence.broker_lines",
        # exact, not a floor: a record carrying more lines than the claim describes is as wrong as
        # one carrying fewer, and a floor lets a duplicated or stale line through.
        "expected_line_count": 1,
        "attribution_fields": {
            # the actual listener identity string is required, not merely derivable from index+kind.
            # Without it, a record could name the right index and kind while describing a different
            # listener, and nothing would notice.
            "listener_identity": _decl["listener_identity"],
            "listener_kind": _decl["listener_kind"],
            "broker_identity": "tls",
            "listener_index": _decl["listener_index"],
            "broker_attribution": _decl["required_text"],
            # the attempt's own client identity, which is unique per attempt and is what the
            # broker's log line records. The human-readable description is published separately as
            # `attempt_description` and is deliberately NOT the identity: a description would be
            # satisfied by any connection.
            "connection_identity": _decl["connection_identity"],
        },
        # the window must be measured, consistent, and actually contain the lines it attributes
        "window_field": "observation_window",
        "line_offsets_field": "evidence.diagnostic_line_offsets",
        "negative_admission": {"connected": False, "admitted": False},
        # each refusal reports the predicate it refused on, so a mutation is provably refused for
        # the predicate it changed rather than merely refused somewhere
        "predicate_codes": {
            "listener_identity": "REFUSED_FOR_LISTENER_IDENTITY",
            "listener_kind": "REFUSED_FOR_LISTENER_IDENTITY",
            "listener_index": "REFUSED_FOR_LISTENER_IDENTITY",
            "broker_identity": "REFUSED_FOR_LISTENER_IDENTITY",
            "connection_identity": "REFUSED_FOR_CONNECTION_IDENTITY",
            "window": "REFUSED_FOR_WINDOW",
            "observation_window": "REFUSED_FOR_WINDOW",
            "diagnostic_line_offsets": "REFUSED_FOR_POSITIONS",
            "positions": "REFUSED_FOR_POSITIONS",
            "count": "REFUSED_FOR_COUNT",
            "expected_line_count": "REFUSED_FOR_COUNT",
            "required_text": "REFUSED_FOR_CAUSE",
            "missing_evidence": "REFUSED_FOR_MISSING_EVIDENCE",
            "forbidden_text": "REFUSED_FOR_CAUSE",
            "admission": "REFUSED_FOR_ADMISSION",
        },
    })



# ---------------------------------------------------------------------------
# F04-C: evidence applicability for the 43 contracts
# ---------------------------------------------------------------------------
#: Controls whose claim is *about what a real receiver actually observed*, and therefore cannot be
#: established by the control record alone. For these a structured record naming an artifact is not
#: evidence: the claim depends on the receiver journal's own content (which principal, which topic,
#: which payload, which admission decision at which stage), so the artifact is required and its
#: content is checked independently by `r3_evidence.run_artifact_checks`.
#:
#: The path shape is the one the receiver actually writes - ``boundaries/<assignment>/journal.jsonl``
#: - with the assignment label taken from the emitting test, not invented here.
#:
#: Everything else in the 43 is a deterministic, source-level or process control (a generator
#: comparison, a verifier mutation, a journal-integrity unit check, a subprocess exit). For those the
#: structured, identity-bound control record *is* sufficient evidence, and requiring a generic
#: external file would be requiring a file that answers nothing.
JOURNAL_BACKED: dict[str, dict[str, Any]] = {
    "A7-R2-C": {
        "assignment": "r1-r2c-version",
        "checks": [
{
                "check": "journal_occurrence",
                "record_type": "message",
                "expect_count": 6
            },
{
                "check": "boundary_decision",
                "record_type": "message",
                "expect_admitted": None
            }
        ]
    },
    "A7-R2-D:identity": {
        "assignment": "r1-r2d-identity",
        "checks": [
{
                "check": "journal_occurrence",
                "record_type": "message",
                "expect_count": 6
            },
{
                "check": "principal_set",
                "record_type": "message",
                "field": "decision.trusted.trusted_principal",
                "expect_counts": {
                    "synth-principal-vec-main": 5,
                    "synth-principal-dev-b": 1
                }
            },
{
                "check": "boundary_decision",
                "record_type": "message",
                "expect_admitted": None
            }
        ]
    },
    "A7-R2-D:lifecycle": {
        "assignment": "r1-r2d-lifecycle",
        "checks": [
{
                "check": "reconnect",
                "record_type": "message"
            },
{
                "check": "boundary_decision",
                "record_type": "message",
                "expect_admitted": None
            }
        ]
    },
    "A7-R2-E": {
        "assignment": "r1-r2e-retained",
        "checks": [
{
                "check": "retention_decision",
                "record_type": "message",
                "require_positive_sentinel": True,
                "require_broker_retain_boolean": True
            },
{
                "check": "boundary_decision",
                "record_type": "message",
                "expect_admitted": None
            }
        ]
    },
    "A7-R2R1-G03B": {
        "assignment": "r1-r2r1-late",
        "checks": [
{
                "check": "retention_decision",
                "record_type": "message",
                "require_positive_sentinel": True,
                "require_broker_retain_boolean": True
            },
{
                "check": "journal_occurrence",
                "record_type": "message",
                "expect_count": 2
            }
        ]
    },
    "A7-R2R1-G03C": {
        "assignment": "r1-r2r1-exp-late",
        "checks": [
{
                "check": "retention_decision",
                "record_type": "message",
                "require_positive_sentinel": False,
                "require_broker_retain_boolean": True
            },
{
                "check": "journal_occurrence",
                "record_type": "message",
                "expect_count": 1
            }
        ]
    },
    "A7-R2R1-G04": {
        "assignment": "r1-r2r1-g04",
        "checks": [
{
                "check": "retention_decision",
                "record_type": "message",
                "require_positive_sentinel": False,
                "require_broker_retain_boolean": True
            },
{
                "check": "boundary_decision",
                "record_type": "message",
                "expect_admitted": None
            }
        ]
    },
}

#: Recorded non-applicability, per control, with the reason. A control is listed here only when its
#: claim is fully expressible in the structured record, so the absence of an artifact is a reviewed
#: decision rather than an omission.
STRUCTURED_RECORD_SUFFICIENT: dict[str, str] = {
    "A7-T02": "the refusal and its attribution are recorded by this process from the client's own TLS exception",
    "A7-T03": "the refusal and its attribution are recorded by this process from the client's own TLS exception",
    "A7-T04": "the broker line IS the evidence; it is recorded as an attributable field, not summarised to a boolean",
    "A7-T06": "as A7-T04: the specific broker diagnostic is carried in the record",
    "A7-T07": "as A7-T04: the specific broker diagnostic is carried in the record",
    "A7-R2-F": "the neighbour refusals are recorded from the client and the broker line attribution",
    "A7-R1-G01-negative": "the worker's own JSON result carries process identity, namespace and executable",
    "A7-R1-G01-positive": "the worker's own JSON result carries delivery identity and exit status",
}

#: The remaining 28 of the 43, reviewed individually. Each states *why* its claim is fully carried by
#: the structured, identity-bound control record, so no control in this batch is left unreviewed.
STRUCTURED_RECORD_SUFFICIENT.update({
    "A7-R2-A": "the per-vector publish outcome and refusal are recorded from the client's own PUBACK",
    "A7-R2-B:live": "the admission counts come from the boundary decisions the test itself reads",
    "A7-R2-B:matrix": "the matrix is a source-derived table; the claim is about its own rows",
    "A7-R2R1-G01": "the delivered bytes and wire digest are compared in-record from the receiver view",
    "A7-R2R1-G02": "the emitted files and inventory completeness are the record's own subject",
    "A7-R2R1-G03A": "the connection state and application authority are read from the boundary decisions",
    "A7-R2R1-G04b": "the temporal inventory is source-derived and the reconciliation is recorded in full",
    "A7-R2R1-G04c": "as A7-R2R1-G04b: the complete inventory and its reconciliation are in the record",
    "A7-R2R2-G02": "the corrected matrix rows, CSV count and wire identities are recorded per row",
    "A7-R2R2-G04": "the 54-row temporal inventory and its per-field attribution are in the record",
    "A7-R3R1-G01-PREREQ": "a source scan of the provisioner; the claim is about committed text",
    "A7-R3R1-G02-ISOLATION": "verdict objects from the real isolation check are recorded whole",
    "A7-R3R1-G02-REFUSE": "the refusal verdicts and their failed predicates are recorded whole",
    "A7-R3R1-G02-SUBJECT": "namespace and process ownership are recorded as measured values",
    "A7-R3R1-G02-UNMEASURED": "the verdicts that refuse an unmeasured section are recorded whole",
    "A7-R3R1-G03-ROOT": "the enclosing exit and stdout are the observable of a real subprocess",
    "A7-R3R1-G04-CASES": "the two reconciliation verdicts are recorded whole (see F03)",
    "A7-R3R1-G04-COMBINE": "both reconciliation verdicts and the clean-case verdict are recorded whole",
    "A7-R3R1-G04-RUNID": "the verifier verdict and its reason codes are recorded whole",
    "A7-R3R1-G05-FAULTS": "a finite source-derived fault inventory; the claim is about its completeness",
    "A7-R3R1-G05-JOURNALDURABLE": "the journal bytes, sequence list and gap report are recorded directly",
    "A7-R3R1-G05-LOG": "the stage verdict and enclosing exit are recorded from a real subprocess",
    "A7-R3R1-G05-NULJOURNAL": "the corruption refusal and the clean-journal control are recorded directly",
    "A7-R3R1-G05-POSTCOND": "the execution counts, stage outcomes and certification reason are recorded",
    "A7-R3R1-G05-SINGLE": "the single-invocation counts and reconciliation problems are recorded whole",
    "A7-R3R1-G07-BIND": "the refusal text and enclosing exit come from a real process invocation",
    "A7-R3R1-G07-DENY": "as A7-R3R1-G07-BIND: the printed refusal record is the observable",
    "A7-R3R1-G07-SHARED": "the stage order, populations and containment are structural facts",
})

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
                contract = contract_fields(cid)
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
                    "required_evidence_artifacts": ([_artifact_for(cid)["artifact"]]
                                                    if _artifact_for(cid) else []),
                    "required_evidence_checks": ({_artifact_for(cid)["artifact"]:
                                                  copy.deepcopy(_artifact_for(cid)["checks"])}
                                                 if _artifact_for(cid) else {}),
                    # F04-C: the applicability decision is stated per control, so "no artifact" is
                    # never indistinguishable from "nobody reviewed whether one was needed".
                    "evidence_applicability": (
                        "EXTERNAL_ARTIFACT_REQUIRED" if cid in JOURNAL_BACKED
                        else "STRUCTURED_RECORD_SUFFICIENT" if cid in STRUCTURED_RECORD_SUFFICIENT
                        else "EXTERNAL_ARTIFACT_REQUIRED" if cid in EVIDENCE_CHECKS
                        else "NOT_REVIEWED_HERE"),
                    "evidence_applicability_basis": (
                        STRUCTURED_RECORD_SUFFICIENT.get(cid)
                        or ("the claim depends on what a real receiver journal recorded, so the "
                            "journal is required and content-checked"
                            if cid in JOURNAL_BACKED else None)),
                    "expected_measured_outcome": "PASS",
                    "expected_causal_rejection_stage": contract.get(
                        "expected_causal_rejection_stage"),
                    # The experimental category a composite or positive control records in
                    # ``causal_stage``. Distinct from a rejection boundary: a control that
                    # establishes a positive or structural fact records the category of the
                    # experiment, and its per-case rejection stages are declared by the
                    # semantic rules below. Absent when none is declared, so a control that
                    # claims a rejection stage is not given a second, empty declaration.
                    **({"expected_causal_categories": list(contract.get("causal_categories") or [])}
                       if contract.get("causal_categories") else {}),
                    "expected_causal_reason_where_required": (
                        # The reason code a refusal must name, where the contract demands one.
                        next((r.get("expect_type") or r.get("item") or r.get("prefix")
                              for r in contract.get("semantic_predicates") or []
                              if r.get("rule") in ("failure_is_the_expected_refusal",
                                                   "collection_contains", "text_starts_with")), None)
                        or contract.get("expected_causal_rejection_stage")),
                    "required_positive_observations": contract.get(
                        "required_positive_observations", []),
                    "required_negative_observations": contract.get(
                        "required_negative_observations", []),
                    # Declared non-applicability, per field. A contracted control that does not claim
                    # a stage says so; it does not leave the field looking unpopulated.
                    "permitted_nonapplicability": (
                        None if (contract.get("expected_causal_rejection_stage")
                              or contract.get("causal_categories")) else
                        {"causal_rejection_stage": (
                            "not applicable: this control establishes a positive or structural "
                            "fact, so no rejection stage is claimed")}
                        if contract else None),
                    "nonapplicability_source_authority": (
                        "a7h.r3_control_manifest.CONTRACTS: the contract states a positive or "
                        "structural purpose, so a rejection stage would be an invented claim"
                        if contract and not contract.get("expected_causal_rejection_stage")
                        and not contract.get("causal_categories")
                        else None),
                    "prerequisite_requirements": (
                        list(contract.get("prerequisite_requirements") or [])
                        if contract else []),
                    "downstream_dependencies": (
                        list(contract.get("downstream_dependencies") or [])
                        if contract else []),
                    # Contract identity: which declaration governs this row, and where it came from.
                    "contract_source_path": (
                        "harness/a7h/r3_control_manifest.py#CONTRACTS" if contract else None),
                    "contract_status": "SOURCE_DERIVED" if contract else "UNCONTRACTED",
                    # Deep-copied: a built manifest that shares dicts with this module lets any
                    # later mutation of either one silently change what the other asserts.
                    # Precedence: an explicit contract governs the control; the older SEMANTICS
                    # table covers the controls it was written for; a derived-observation entry is
                    # the weakest form and is used only where neither declares anything.
                    "semantics": copy.deepcopy(
                        contract.get("semantics")
                        or SEMANTICS.get(cid)
                        or ({"required_observations": DERIVED_OBSERVATIONS[cid]}
                            if cid in DERIVED_OBSERVATIONS else {})),
                    # A contract that declares only observations and no rule is still accepted by
                    # the verifier, which is why the manifest states how strong each one is.
                    "semantic_contract_strength": (
                        "PREDICATE_AND_OBSERVATION"
                        if (contract.get("semantics") or {}).get("semantic_rules")
                        else "OBSERVATION_ONLY" if contract else
                        "LEGACY_TABLE" if SEMANTICS.get(cid) else
                        "DERIVED_OBSERVATION" if cid in DERIVED_OBSERVATIONS else "NONE"),
                })
    return rows


def _contract(cid: str) -> dict[str, Any]:
    """The declared contract for a control, or an empty one.

    The per-field declarations below are *derived* from ``CONTRACTS`` rather than repeated beside it:
    a contract and its ``required_positive_observations`` list disagreeing about the same fact is
    exactly the kind of duplication that lets one of them go stale unnoticed.
    """
    return CONTRACTS.get(cid) or {}


def _artifact_for(cid: str) -> dict[str, Any] | None:
    """The declared artifact for a control, from either evidence source.

    ``EVIDENCE_CHECKS`` holds the artifacts that predate this checkpoint; ``JOURNAL_BACKED`` holds the
    ones F04-C determined are applicable to the receiver-observing controls. One accessor so the two
    declarations cannot disagree about a control.
    """
    if cid in EVIDENCE_CHECKS:
        return EVIDENCE_CHECKS[cid]
    entry = JOURNAL_BACKED.get(cid)
    if not entry:
        return None
    return {"artifact": f"boundaries/{entry['assignment']}/journal.jsonl",
            "checks": entry["checks"]}


def contract_fields(cid: str) -> dict[str, Any]:
    """The manifest fields a contract supplies, for one control id."""
    c = _contract(cid)
    if not c:
        return {}
    sem = copy.deepcopy(c.get("semantics") or {})
    fields = {
        "contract_status": "SOURCE_DERIVED",
        "causal_purpose": c.get("causal_purpose"),
        "required_positive_observations": list(c.get("required_positive_observations") or []),
        "required_negative_observations": list(c.get("required_negative_observations") or []),
        # A rule that reads the record cannot be satisfied by the producer's own PASS string, so a
        # contract that declares only observations without a rule is one the verifier would accept
        # on the strength of the observations alone.
        "semantic_predicates": [copy.deepcopy(r) for r in (sem.get("semantic_rules") or [])],
        "expected_causal_rejection_stage": c.get("expected_causal_rejection_stage"),
        # Carried through explicitly: the row builder reads the contract, not this projection, so a
        # field absent here would silently vanish from the generated manifest.
        "causal_categories": list(c.get("causal_categories") or []),
        "semantics": sem,
    }
    return fields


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
