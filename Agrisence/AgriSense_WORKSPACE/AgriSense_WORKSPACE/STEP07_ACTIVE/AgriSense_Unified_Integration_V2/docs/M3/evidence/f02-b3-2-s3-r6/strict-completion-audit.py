#!/usr/bin/env python3
"""Fail-closed strict audit with conditional G01/G02 closure prerequisites.

Bounded pytest outcomes and descriptive ledgers are not global closure. The
G01/G02 markers leave UNESTABLISHED only when pinned independent source and
condition inventories, exact mandatory proofs, isolation, generator checks,
and committed-executable identity all pass. R5 audit stays untouched.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[4]
EXPECTED_ARENA_BRANCH = 'arena/39adb68d-agrisence'
EXPECTED_RUNTIME_ROOT = Path('/home/user/.cache/agrisense-b32')
EXPECTED_RUNTIME_EXECUTABLE = EXPECTED_RUNTIME_ROOT / 'python312/bin/python3.12'
EXPECTED_RUNTIME_EXECUTABLE_SHA256 = '22e49f7b3820887d0a008e9264776c184338fc66beb863a4a8c595466a452aed'
AUDIT_TMPDIR_PREFIX = 'agrisense-b32-audit-tmp-'
AUDIT_ARTIFACT_DIR_ENV = 'F02_B3_2_AUDIT_ARTIFACT_DIR'
ISOLATION_HELPER_DIR = ROOT / 'scripts/f02_b3_2_runtime'
sys.path.insert(0, str(ISOLATION_HELPER_DIR))
from database_isolation import executable_sha256, prepare_isolated_environment, validate_report

MATRIX = ROOT / 'config/f02_b3_2_feature_contracts.json'
# These are bounded independent probes, not the complete nine-consumer proof.
PROOF_TESTS = (
    'tests/test_f02_b3_2_s3_r6.py',
    'tests/test_f02_b3_2_s3_r7.py',
)
# R8 extends, rather than replaces, the retained R6/R7 bounded probes.
EXTRA_PROOF_TESTS = ('tests/test_f02_b3_2_s3_r1.py', 'tests/test_f02_b3_2_s3_r5.py', 'tests/test_f02_b3_2_s3_r8.py', 'tests/test_f02_b3_2_s3_r9.py', 'tests/test_f02_b3_2_s3_r3.py', 'tests/test_f02_b3_2_s3_r4.py', 'tests/test_m3_d_water_source.py', 'tests/test_m3_d_pump_simulation.py', 'tests/test_f02_b3_2_s3_r10_policy.py', 'tests/test_f02_b3_2_s3_r10_water.py', 'tests/test_f02_b3_2_s3_r10_simulation.py', 'tests/test_f02_b3_2_s3_r10_audit.py', 'tests/test_f02_b3_2_s3_r11_scope.py', 'tests/test_f02_b3_2_s3_r11_simulation.py', 'tests/test_f02_b3_2_s3_r12_callers.py', 'tests/test_f02_b3_2_s3_r12_simulation.py', 'tests/test_f02_b3_2_s3_r13_policy.py', 'tests/test_f02_b3_2_s3_r13_flags.py', 'tests/test_f02_b3_2_s3_r13_simulation.py', 'tests/test_f02_b3_2_s3_r14_representation.py', 'tests/test_f02_b3_2_s3_r14_shared_carrier.py', 'tests/test_f02_b3_2_s3_r14_downstream.py', 'tests/test_f02_b3_2_s3_r14_audit.py', 'tests/test_f02_b3_2_s3_r14_rounding_discovery.py', 'tests/test_f02_b3_2_s3_r15_numerical.py', 'tests/test_f02_b3_2_s3_r15_confirmation_discovery.py', 'tests/test_f02_b3_2_s3_r15_audit.py', 'tests/test_f02_b3_2_s3_r16_numerical.py', 'tests/test_f02_b3_2_s3_r16_audit.py')
# R17 bounded evidence, including the documented unresolved flow observation;
# none of these probes asserts closure of the numerical or global obligations.
EXTRA_PROOF_TESTS += ('tests/test_f02_b3_2_s3_r17_accounting.py', 'tests/test_f02_b3_2_s3_r17_flow_discovery.py', 'tests/test_f02_b3_2_s3_r17_simulation.py')
# R18 A04 representation and A05 persisted-ledger proofs are bounded inputs;
# A06 and Package A/global closure remain independently gated.
EXTRA_PROOF_TESTS += ('tests/test_f02_b3_2_s3_r18_flow.py', 'tests/test_f02_b3_2_s3_r18_accounting.py', 'tests/test_f02_b3_2_s3_r18_a06.py', 'tests/test_f02_b3_2_s3_r18_numeric_domain.py', 'tests/test_f02_b3_2_s3_r18_numeric_audit.py', 'tests/test_f02_b3_2_s3_r18_package_b.py', 'tests/test_f02_b3_2_database_isolation.py')
# R19 C01 is a bounded exact-path proof for _independent_rule4, not closure of
# the entire irrigation consumer or either global semantic/mapping obligation.
EXTRA_PROOF_TESTS += ('tests/test_f02_b3_2_s3_r19_c01.py',)
# R20 D01 is a bounded greenhouse water/state proof; global nine-consumer and
# all-supported-path obligations remain independent and unresolved.
EXTRA_PROOF_TESTS += ('tests/test_f02_b3_2_s3_r20_d01.py',)
# R21 D02 proves only the bounded create-operation max_run_s input semantics.
EXTRA_PROOF_TESTS += ('tests/test_f02_b3_2_s3_r21_d02.py',)
# R22 D03 proves only bounded confirm evidence.delivered_ml semantics.
EXTRA_PROOF_TESTS += ('tests/test_f02_b3_2_s3_r22_d03.py',)
# R23 D04 proves only the bounded ventilation hysteresis-band policy field.
EXTRA_PROOF_TESTS += ('tests/test_f02_b3_2_s3_r23_d04.py',)
# R24 D05 proves only the bounded vent-lifecycle duration_s override field.
EXTRA_PROOF_TESTS += ('tests/test_f02_b3_2_s3_r24_d05.py',)
# R25 adds finite G01 carrier cross-products and G02 path/intersection/profile
# probes, including over-approximated dynamic-root suffix checks; all remain
# bounded subproofs and leave both global obligations open.
EXTRA_PROOF_TESTS += ('tests/test_f02_b3_2_s1_r4.py', 'tests/test_f02_b3_2_s3_r25_global_inventory.py')
# Exact collected testcase identity and count; changes require explicit review.
PROOF_MANIFEST = {
    'test_f02_b3_2_s3_r18_flow': (36, '8183a7238b1bbb41d90d52f749159be7923bf48e031bcd53d29fddcfc9f3a8ca'),
    'test_f02_b3_2_s3_r18_accounting': (69, '9b521b7764fa3cdae644070f2ed635a22d3d5244693cf9777c199745f9e62546'),
    'test_f02_b3_2_s3_r18_a06': (12, 'e8f62fcca832970958bb3d25a86f3ab6b4f122b6aebfe79c6dc2944f04dd4766'),
    'test_f02_b3_2_s3_r18_numeric_domain': (3, '265571a142b8f90460f95506cac18bdd1dad6348959b96093b5723b0ee3edcdc'),
    'test_f02_b3_2_s3_r18_numeric_audit': (8, '256c1f6b83c6e79a5acdcb9aa54418098e4dc97089e3735b706102afb13a4097'),
    'test_f02_b3_2_s3_r18_package_b': (33, '031b3674f208d77485a47c4cd372b611d35cc951217c9992b112068f44f54061'),
    'test_f02_b3_2_s3_r19_c01': (29, '1a790a4058d0ee5585944ea2de55143033621fd54dd2b342fd1656644e9183b9'),
    'test_f02_b3_2_s3_r20_d01': (28, '0c1afb707bc3171bd8646beaa400f5e9e6ff96af32d1b1dead40ddaa7410a3dd'),
    'test_f02_b3_2_s3_r21_d02': (39, '80eedb7957c026f42965fece43b0da0eec6784314a454818906fdb6eb564099b'),
    'test_f02_b3_2_s3_r22_d03': (43, '3ac345d69875a67c91cd2c1dcc7c354c18e7fc9e952a86a59fb3108e6d07f390'),
    'test_f02_b3_2_s3_r23_d04': (55, '9c4b81dd906944ff14f923492af6b1511a88ebfd1c1b063d091cc461c12cf572'),
    'test_f02_b3_2_s3_r24_d05': (56, '11420294fe525e8674fa78ce67cb2cb45c81281b6ecf2f3d5fef54c6c80100e9'),
    'test_f02_b3_2_s1_r4': (70, '8f27b759ca5aa95c1ada8a6156cf26503f7bad60a7dcd984934207917a438f6b'),
    'test_f02_b3_2_s3_r25_global_inventory': (18, 'b5abc04b8c3d25e0d21dea9d3b4988313655201328cae0bd6a63456ecb75146a'),
    'test_f02_b3_2_database_isolation': (8, 'd41422013f8150ebbc76cd53df6b6fe6396fc60a32f655e8cd8d2eeddb997e4d'),
    'test_f02_b3_2_s3_r17_accounting': (7, '50fac5498f88e5d4828bd7e03f5e9e90b2b2204aece7971264629a9a0eb317a7'),
    'test_f02_b3_2_s3_r17_flow_discovery': (1, 'e4e4eba79fc1c920434e6a1550a82ce53d196138cf038ff7854cded4b2ffb6af'),
    'test_f02_b3_2_s3_r17_simulation': (99, 'feeab099ff180e234b16263488f9fde49060234e66f8132924e7a7310964b40b'),
    'test_f02_b3_2_s3_r16_numerical': (15, '4c2b4e0bde08917cbf9d5de63b40c8b4f7c5748f0156ae4d93aa5993b04efe88'),
    'test_f02_b3_2_s3_r16_audit': (5, '7a96094a4f991637e5d5670957576e9f102c4991699f26ce2da644661b90d9cd'),
    'test_f02_b3_2_s3_r15_audit': (5, '425eb12a379728e492f65e4ae069a3fe0e1011c9acfb0a81083390c83d5015c4'),
    'test_f02_b3_2_s3_r15_numerical': (57, 'ab8253ce70bac41cc342cbc8d50b274c8b411e73b906dd886d912bb50f46a87e'),
    'test_f02_b3_2_s3_r15_confirmation_discovery': (1, 'c9843c077adef80a22e8d89d0369c09f3853ec5d01af94294ae14d126d5d241b'),
    'test_f02_b3_2_s3_r14_rounding_discovery': (2, '35bd9647722b92ae95c70d6818cc9b40a03c1d524a1f3e4d9227e36af89d6f32'),
    # R14 adds complete, now-un-xfailed R13 simulation collection and bounded
    # representation/carrier/downstream/mutation proofs; prior hashes remain.
    'test_f02_b3_2_s3_r13_simulation': (191, '2f0c8dd90e9cd2a250ebcde8e6d1738c152d83834a6896dd5c079a86e3256f08'),
    'test_f02_b3_2_s3_r14_representation': (20, '746ab17c2c1b204f69e79c84a0de7ef4662c901f7059bd1b182e32938aa246f3'),
    'test_f02_b3_2_s3_r14_shared_carrier': (33, '305513b8eb63e463005ea17c2d2a10fdd90df000149c02aa766153a188a31849'),
    'test_f02_b3_2_s3_r14_downstream': (8, '418408934e85a626e337035e4652166ebdd3e4965574191e69d1ea969bc954b3'),
    'test_f02_b3_2_s3_r14_audit': (7, '0fcc5679b28935e8d579efdbe4066bacacb1c788aa63dcf25cb00165dcd803c5'),
    'test_f02_b3_2_s3_r1': (82, 'f00829c51a175bd850a863eab7ce68f2c22f9bdb30324fc251b6a06b1f1d4bd4'),
    'test_f02_b3_2_s3_r5': (68, 'd29d5e33ed52ec7814e35dda5e72198d6f35b517f716337bc73adafded6493d8'),
    'test_f02_b3_2_s3_r6': (1091, '1740116af19a0b726a92030a85a8d7d278c69456c139c5ea20d60a1ba155823f'),
    'test_f02_b3_2_s3_r7': (144, '5e64057040f7eff19ad5f64acd4ed77537595b49b477cef1c11f45178f6eec1b'),
    'test_f02_b3_2_s3_r8': (146, '0555a42c96f462d73c8a15426213acb1bca142d4c2069b3393d578d634d1e7d1'),
    'test_f02_b3_2_s3_r9': (380, '953840dcec2664c37634d771d0541d8dd3339b1f401e84c95e37774913cee4a7'),
    'test_f02_b3_2_s3_r3': (145, '67aba270e98bb7543d062e2eaa850f9905e1172e6bd60154bbbd256c92f47eb9'),
    'test_f02_b3_2_s3_r4': (30, 'dcf3769dcfe4d163933274a54debeda0bbbeff4366473a6eb811cabdaf094887'),
    'test_m3_d_water_source': (39, '5eda58da957a329da41204bfd17bacee82512ddb18794392a95db156d04b24a1'),
    'test_m3_d_pump_simulation': (76, '9cd7c202883b1c7b64670a7c667225d488d630ac1bbea7ae30865bbd0e6d086a'),
    'test_f02_b3_2_s3_r10_policy': (173, 'e2e07355ef9c227a4dbfd94d8814dc02c4ae5f5b14a896bc6566643cbcc68606'),
    'test_f02_b3_2_s3_r10_water': (191, '6f57c740be6991961888cd674f96e02f705a90f0aa2d049e26cc367934169a6a'),
    'test_f02_b3_2_s3_r10_simulation': (20, '0e903a763980e262887bc771d01370b6e3c486de9a7f27dd712ac09cd20b2797'),
    'test_f02_b3_2_s3_r13_flags': (53, '51ef0b5698ceaf963b409085f44d40a21dbf6680b6bef468b2881ae00a3a35d3'),
    'test_f02_b3_2_s3_r13_policy': (25, '549161d5bbdfa6ca485dd91fbb858059dfa4dd3da9a706024259de2abf8af071'),
    'test_f02_b3_2_s3_r12_simulation': (28, 'b105a8feeb457686d74c0f9075636a07616552eb5d693345b0febfac1192b327'),
    'test_f02_b3_2_s3_r12_callers': (67, '06884b77c8d79618674912e7e989f6abe6131a6d93732e97a9101dbb2fcb9358'),
    'test_f02_b3_2_s3_r11_simulation': (16, '2cf332d76909fcd129fe56d109442f296fe42c2de09b29daeb93ae20dfc48769'),
    'test_f02_b3_2_s3_r11_scope': (54, 'fa3ebf9ba3e5e476c6215dfe9eb7da3aa3e65d13c9da4057ea0c24c84e16fc55'),
    'test_f02_b3_2_s3_r10_audit': (9, 'bb9af71c5cfb5bf19a8d7391d317c0a22851a97749e6fa83dd894eb9b29168a7'),
}
CONSUMER_PROOF_NODES = {
    'rule4_simulation': ('test_f02_b3_2_s3_r5::test_simulation_contract_oracle', 'test_f02_b3_2_s3_r8::test_simulation_grammar_bidirectional_independent_of_generated_vocabulary'),
    'greenhouse_request': ('test_f02_b3_2_s3_r5::test_greenhouse_contract_oracle',
   'test_f02_b3_2_s3_r20_d01::test_d01_independent_greenhouse_water_and_state_contract_oracle',
   'test_f02_b3_2_s3_r20_d01::test_d01_actual_water_level_defaults_domain_and_rule4_intersection',
   'test_f02_b3_2_s3_r20_d01::test_d01_actual_last_dose_state_wait_response_and_invalid_intersections',
   'test_f02_b3_2_s3_r20_d01::test_d01_all_typed_evidence_rejected_at_water_and_state_paths'),
    'irrigation': ('test_f02_b3_2_s3_r6::test_workflow_family_oracle',),
    'water_source': ('test_f02_b3_2_s3_r5::test_water_source_contract_oracle',),
    'pump_create': ('test_f02_b3_2_s3_r6::test_pump_create_family_oracle',
        'test_f02_b3_2_s3_r21_d02::test_d02_independent_actual_create_limit_oracle',
        'test_f02_b3_2_s3_r21_d02::test_d02_actual_first_operation_limit_bounds_reservation',
        'test_f02_b3_2_s3_r21_d02::test_d02_existing_policy_overrides_absent_or_conflicting_caller_limit',
        'test_f02_b3_2_s3_r21_d02::test_d02_missing_or_invalid_first_operation_limit_fails_closed_without_writes',
        'test_f02_b3_2_s3_r21_d02::test_d02_all_typed_evidence_rejected_at_actual_create_limit'),
    'pump_transition': ('test_f02_b3_2_s3_r6::test_pump_transition_family_oracle',
        'test_f02_b3_2_s3_r22_d03::test_d03_independent_actual_confirm_volume_contract_oracle',
        'test_f02_b3_2_s3_r22_d03::test_d03_actual_valid_delivery_confirms_and_persists_original_evidence',
        'test_f02_b3_2_s3_r22_d03::test_d03_missing_or_invalid_delivery_rejects_without_mutation',
        'test_f02_b3_2_s3_r22_d03::test_d03_delivery_scope_version_metadata_and_replay_intersections',
        'test_f02_b3_2_s3_r22_d03::test_d03_all_typed_evidence_rejected_at_delivery_path_before_database',
        'test_f02_b3_2_s3_r22_d03::test_d03_nonfinite_delivery_http_is_controlled_422'),
    'pump_policy': ('test_f02_b3_2_s3_r5::test_pump_policy_contract_oracle',),
    'ventilation': ('test_f02_b3_2_s3_r6::test_vent_historical_bidirectional_oracle',
        'test_f02_b3_2_s3_r8::test_vent_profile_aggregate_grammar_has_no_extra_or_conflicting_entries',
        'test_f02_b3_2_s3_r23_d04::test_d04_independent_actual_hysteresis_contract_oracle',
        'test_f02_b3_2_s3_r23_d04::test_d04_default_and_profile_gap_bound_control_hysteresis_policy',
        'test_f02_b3_2_s3_r23_d04::test_d04_release_boundary_is_inclusive_and_band_specific',
        'test_f02_b3_2_s3_r23_d04::test_d04_actual_forecast_remains_diagnostic_across_hysteresis_intersections',
        'test_f02_b3_2_s3_r23_d04::test_d04_all_typed_evidence_classes_rejected_at_policy_band_before_evaluation'),
    'vent_lifecycle': ('test_f02_b3_2_s3_r6::test_vent_lifecycle_historical_bidirectional_oracle',
        'test_f02_b3_2_s3_r24_d05::test_d05_independent_actual_duration_contract_oracle',
        'test_f02_b3_2_s3_r24_d05::test_d05_method_scope_and_duration_path_intersections_are_exact',
        'test_f02_b3_2_s3_r24_d05::test_d05_actual_duration_domain_is_bounded_and_checked_before_database',
        'test_f02_b3_2_s3_r24_d05::test_d05_unrepresentable_integer_duration_is_a_controlled_rejection',
        'test_f02_b3_2_s3_r24_d05::test_d05_expiry_boundary_is_exact_and_preserves_activation_history',
        'test_f02_b3_2_s3_r24_d05::test_d05_a_b_group_identity_and_legacy_noncoverage_remain_separate',
        'test_f02_b3_2_s3_r24_d05::test_d05_all_typed_evidence_rejected_at_duration_before_database'),
}
# R9 groups are bounded checkpoints, not replacements for outstanding proofs.
R9_PROOF_GROUPS = {
    'simulation_alias_disposition': ('test_simulation_legacy_positional_aliases_are_direct_guard_only',),
    'greenhouse_alias_accounting': ('test_greenhouse_extra_aliases_independent_s1_s2_bidirectional', 'test_greenhouse_shared_alias_accounting_rejects_mutation',),
    'five_evidence_classes_and_carriers': ('test_shared_guard_evidence_types_and_recursive_carriers', 'test_shared_guard_reading_metadata_and_value', 'test_ventilation_result_traversal_metadata', 'test_result_traversal_is_consumer_specific_not_universal', 'test_shared_carrier_probes_detect_real_guard_mutations'),
    'nine_actual_entry_representatives': ('test_nine_actual_boundaries_forward_original_evidence_before_persistence',),
}

# R25 adds finite G01/G02 subproofs. These support, but do not clear, the
# global obligations until the complete independent inventory and review.
G01_PROOF_GROUPS = {
    'independent_nine_consumer_path_oracle': ('test_f02_b3_2_s3_r1', (
        'test_independent_paths_and_real_signatures',
        'test_oracle_detects_mutations')),
    'simulation_and_greenhouse_semantics': ('test_f02_b3_2_s3_r5', (
        'test_simulation_contract_oracle', 'test_simulation_oracle_detects_mutations',
        'test_greenhouse_contract_oracle', 'test_greenhouse_oracle_detects_mutations',
        'test_greenhouse_source_metadata_semantics_at_actual_boundary')),
    'pump_policy_and_water_source_semantics': ('test_f02_b3_2_s3_r5', (
        'test_pump_policy_contract_oracle', 'test_policy_oracle_detects_contract_mutations',
        'test_water_source_contract_oracle', 'test_water_source_oracle_detects_mutations')),
    'irrigation_and_pump_operation_semantics': ('test_f02_b3_2_s3_r6', (
        'test_workflow_family_oracle', 'test_workflow_family_oracle_rejects_mutation',
        'test_pump_create_family_oracle', 'test_pump_create_family_oracle_rejects_mutation',
        'test_pump_transition_family_oracle', 'test_pump_transition_family_oracle_rejects_mutation',
        'test_workflow_irrigation_object_root_is_non_measurement_at_actual_boundary')),
    'ventilation_and_lifecycle_semantics': ('test_f02_b3_2_s3_r6', (
        'test_vent_climate_family_oracle', 'test_vent_climate_family_oracle_rejects_mutation',
        'test_vent_policy_family_oracle', 'test_vent_policy_family_oracle_rejects_mutation',
        'test_vent_weather_family_oracle', 'test_vent_weather_family_oracle_rejects_mutation',
        'test_vent_projection_family_oracle', 'test_vent_projection_family_oracle_rejects_mutation',
        'test_vent_rule3_family_oracle', 'test_vent_rule3_family_oracle_rejects_mutation',
        'test_vent_context_family_oracle', 'test_vent_context_family_oracle_rejects_mutation',
        'test_vent_optional_light_family_oracle', 'test_vent_optional_light_family_oracle_rejects_mutation',
        'test_vent_lifecycle_climate_oracle', 'test_vent_lifecycle_climate_oracle_rejects_mutation',
        'test_vent_initialization_family_oracle', 'test_vent_initialization_family_oracle_rejects_mutation',
        'test_vent_lifecycle_identity_oracle', 'test_vent_lifecycle_identity_oracle_rejects_mutation',
        'test_vent_lifecycle_create_context_oracle', 'test_vent_lifecycle_create_context_oracle_rejects_mutation',
        'test_vent_lifecycle_confirmation_oracle', 'test_vent_lifecycle_confirmation_oracle_rejects_mutation',
        'test_vent_lifecycle_action_oracle', 'test_vent_lifecycle_action_oracle_rejects_mutation',
        'test_simulation_profile_metadata_oracle', 'test_simulation_profile_metadata_oracle_rejects_mutation',
        'test_vent_profile_settings_oracle', 'test_vent_profile_settings_oracle_rejects_mutation',
        'test_vent_target_grammar_oracle', 'test_vent_target_grammar_oracle_rejects_mutation',
        'test_vent_historical_bidirectional_oracle',
        'test_vent_profile_containers_oracle')),
    'all_nine_actual_entry_carriers': ('test_f02_b3_2_s3_r9', (
        'test_nine_actual_boundaries_forward_original_evidence_before_persistence',
        'test_shared_guard_evidence_types_and_recursive_carriers',
        'test_shared_guard_reading_metadata_and_value',
        'test_ventilation_result_traversal_metadata',
        'test_result_traversal_is_consumer_specific_not_universal',
        'test_shared_carrier_probes_detect_real_guard_mutations')),
    'greenhouse_request_actual_intersections': ('test_f02_b3_2_s3_r20_d01', (
        'test_d01_independent_greenhouse_water_and_state_contract_oracle',
        'test_d01_actual_water_level_defaults_domain_and_rule4_intersection',
        'test_d01_actual_last_dose_state_wait_response_and_invalid_intersections',
        'test_d01_all_typed_evidence_rejected_at_water_and_state_paths')),
    'pump_create_actual_intersections': ('test_f02_b3_2_s3_r21_d02', (
        'test_d02_independent_actual_create_limit_oracle',
        'test_d02_actual_first_operation_limit_bounds_reservation',
        'test_d02_existing_policy_overrides_absent_or_conflicting_caller_limit',
        'test_d02_missing_or_invalid_first_operation_limit_fails_closed_without_writes',
        'test_d02_all_typed_evidence_rejected_at_actual_create_limit')),
    'pump_transition_actual_intersections': ('test_f02_b3_2_s3_r22_d03', (
        'test_d03_independent_actual_confirm_volume_contract_oracle',
        'test_d03_actual_valid_delivery_confirms_and_persists_original_evidence',
        'test_d03_missing_or_invalid_delivery_rejects_without_mutation',
        'test_d03_delivery_scope_version_metadata_and_replay_intersections',
        'test_d03_all_typed_evidence_rejected_at_delivery_path_before_database')),
    'vent_controller_actual_intersections': ('test_f02_b3_2_s3_r23_d04', (
        'test_d04_independent_actual_hysteresis_contract_oracle',
        'test_d04_default_and_profile_gap_bound_control_hysteresis_policy',
        'test_d04_release_boundary_is_inclusive_and_band_specific',
        'test_d04_actual_forecast_remains_diagnostic_across_hysteresis_intersections',
        'test_d04_all_typed_evidence_classes_rejected_at_policy_band_before_evaluation')),
    'vent_lifecycle_actual_intersections': ('test_f02_b3_2_s3_r24_d05', (
        'test_d05_independent_actual_duration_contract_oracle',
        'test_d05_method_scope_and_duration_path_intersections_are_exact',
        'test_d05_actual_duration_domain_is_bounded_and_checked_before_database',
        'test_d05_expiry_boundary_is_exact_and_preserves_activation_history',
        'test_d05_a_b_group_identity_and_legacy_noncoverage_remain_separate',
        'test_d05_all_typed_evidence_rejected_at_duration_before_database')),
}
G02_PROOF_GROUPS = {
    'static_alias_catalog_and_intersections': ('test_f02_b3_2_s3_r25_global_inventory', (
        'test_static_alias_catalog_and_s3_rows_are_exactly_pinned',
        'test_all_static_alias_languages_are_unambiguous_and_s3_witnesses_resolve',
        'test_static_alias_intersection_engine_detects_overlaps_and_dollar_newline')),
    'independent_s3_expected_paths': ('test_f02_b3_2_s3_r1', (
        'test_independent_paths_and_real_signatures',)),
    'all_s3_rows_have_independent_expected_paths': (
        'test_f02_b3_2_s3_r25_global_inventory', (
            'test_independent_r1_paths_cover_every_s3_contract_row_bidirectionally',)),
    'historical_alias_bijections': ('test_f02_b3_2_s3_r8', (
        'test_seven_consumer_historical_alias_bidirectional_bindings',
        'test_vent_profile_aggregate_grammar_has_no_extra_or_conflicting_entries')),
    'legacy_alias_dispositions': ('test_f02_b3_2_s3_r9', (
        'test_simulation_legacy_positional_aliases_are_direct_guard_only',
        'test_simulation_legacy_alias_accounting_mutation_detection',
        'test_greenhouse_extra_aliases_independent_s1_s2_bidirectional',
        'test_greenhouse_shared_alias_accounting_rejects_mutation',
        'test_greenhouse_source_metadata_actual_boundary',
        'test_greenhouse_unknown_descendants_and_scalar_request_preserved')),
    'rule2_dynamic_grammar_and_live_corpus': ('test_f02_b3_2_s1_r4', (
        'test_dynamic_grammar_equals_finite_independent_rule2_schema',
        'test_checked_in_leaf_corpus_agrees_with_structured_resolution',
        'test_static_and_dynamic_mapping_collision_is_rejected',
        'test_dynamic_reference_id_with_delimiter_is_a_single_structured_key',
        'test_rule2_actual_terminal_structural_container_diagnostic',
        'test_rule2_structural_container_fail_closed_controls',
        'test_rule2_internal_anchor_note_remains_unmapped_and_rejected')),
    'rule2_structured_static_intersections': ('test_f02_b3_2_s3_r25_global_inventory', (
        'test_rule2_dynamic_profile_leaves_have_no_structured_static_alias_conflict',
        'test_rule2_crop_alias_whole_language_agrees_with_structured_templates',
        'test_rule2_crop_alias_whole_language_controls_reject_wrong_feature_and_grammar',
        'test_rule2_reference_static_languages_and_supported_identity_partitions',)),
    'ventilation_dynamic_grammar': ('test_f02_b3_2_s3_r6', (
        'test_vent_profile_settings_oracle', 'test_vent_target_grammar_oracle',
        'test_vent_profile_containers_oracle', 'test_vent_historical_bidirectional_oracle',
        'test_vent_profile_settings_actual_validation_and_ambiguity',
        'test_vent_profile_target_layout_boundary',
        'test_vent_profile_validator_modern_legacy_precedence_and_fallbacks',
        'test_vent_target_grammar_real_boundary',
        'test_vent_target_grammar_invalid_context_and_competing_mapping',
        'test_vent_profile_container_actual_boundary',
        'test_vent_profile_context_carrier_applicability_selected_and_unselected')),
    'simulation_dynamic_grammar': ('test_f02_b3_2_s3_r8', (
        'test_simulation_grammar_bidirectional_independent_of_generated_vocabulary',
        'test_simulation_dynamic_profile_supported_evidence_types',
        'test_simulation_nested_carrier_remains_unmapped_and_identity_retained',
        'test_simulation_direct_invalid_root_container',
        'test_simulation_direct_malformed_entry_is_programming_error_not_valid_profile',
        'test_simulation_direct_threshold_invalid_types_and_ranges',
        'test_simulation_selector_missing_match_fields',
        'test_simulation_approval_first_matching_profile_is_diagnostic_not_selection',
        'test_simulation_loader_invalid_contract_classes',
        'test_simulation_loader_media_alias_disabled_entry_and_normalization')),
    'dynamic_static_root_separation': ('test_f02_b3_2_s3_r25_global_inventory', (
        'test_s3_dynamic_profile_roots_are_disjoint_from_static_child_aliases',
        'test_dynamic_static_prefix_intersection_engine_has_positive_and_negative_controls',
        'test_ventilation_dynamic_grammar_supported_keys_and_static_intersections',
        'test_simulation_dynamic_grammar_supported_keys_static_intersections_and_tuple_diagnostics')),
    'source_inventory_and_audit_negative_control': ('test_f02_b3_2_s3_r25_global_inventory', (
        'test_guard_callsite_inventory_matches_independent_source_transcription',
        'test_condition_source_callsite_and_proof_references_resolve',
        'test_g02_audit_groups_fail_closed_on_missing_or_nonpassing_nodes',
        'test_g01_g02_global_gate_is_conditional_and_accepts_complete_inputs',
        'test_g01_g02_global_gate_rejects_identity_and_source_inventory_mutations',
        'test_g01_g02_global_gate_requires_child_and_generator_prerequisites')),
}

# A global marker is removable only through this conditional, exact-identity
# gate. The pinned artifacts are intentionally incomplete in this checkpoint;
# their current digests are identities, not claims of independent closure.
G01_G02_GLOBAL_IDS = (
    'independent_all_nine_consumers_bidirectional_semantics_and_carriers',
    'independent_all_supported_paths_and_ambiguities',
)
G01_CONDITION_GROUPS = (
    ('G01-01', 'independent_nine_consumer_path_oracle'),
    ('G01-02', 'simulation_and_greenhouse_semantics'),
    ('G01-03', 'pump_policy_and_water_source_semantics'),
    ('G01-04', 'irrigation_and_pump_operation_semantics'),
    ('G01-05', 'ventilation_and_lifecycle_semantics'),
    ('G01-06', 'all_nine_actual_entry_carriers'),
    ('G01-07', 'greenhouse_request_actual_intersections'),
    ('G01-08', 'pump_create_actual_intersections'),
    ('G01-09', 'pump_transition_actual_intersections'),
    ('G01-10', 'vent_controller_actual_intersections'),
    ('G01-11', 'vent_lifecycle_actual_intersections'),
)
G02_CONDITION_GROUPS = (
    ('G02-01', 'static_alias_catalog_and_intersections'),
    ('G02-02', 'independent_s3_expected_paths'),
    ('G02-03', 'all_s3_rows_have_independent_expected_paths'),
    ('G02-04', 'historical_alias_bijections'),
    ('G02-05', 'legacy_alias_dispositions'),
    ('G02-06', 'rule2_dynamic_grammar_and_live_corpus'),
    ('G02-07', 'rule2_structured_static_intersections'),
    ('G02-08', 'ventilation_dynamic_grammar'),
    ('G02-09', 'simulation_dynamic_grammar'),
    ('G02-10', 'dynamic_static_root_separation'),
    ('G02-11', 'source_inventory_and_audit_negative_control'),
)
G01_G02_CONDITION_MANIFEST = (
    ROOT / 'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-global-condition-manifest.json')
G01_G02_SOURCE_INVENTORY = (
    ROOT / 'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-independent-source-inventory.json')
G01_G02_CONDITION_MANIFEST_SHA256 = '98f1aaf23c0ec19235210733b061117995833f9476a45ab4dafffa8bc1787bff'
G01_G02_SOURCE_INVENTORY_SHA256 = '812dfdac13a77f4276011ea1eb69d1c6a9df41742a64b811ce139ddb39c593e2'
# Exact Python callsite/consumer/API/validator/config sources plus every
# registered strict proof module used by the retained R1-R25 and A01-D05 maps.
G01_G02_SOURCE_FILES = (
    'agrisense/rules_bridge.py',
    'api/app.py',
    'api/unified_workflow.py',
    'components/team_rule2/rule2_comprehensive_v3/rule2_comprehensive_v3.py',
    'config/core_component_registry.json',
    'config/f02_b3_2_feature_contracts.json',
    'config/irrigation_simulation_thresholds.json',
    'config/profiles_dynamic_draft.json',
    'preprocessing/feature_compatibility.py',
    'rules/backend_adapter.py',
    'rules/common.py',
    'rules/profile_validator.py',
    'rules/rule2_comprehensive.py',
    'services/core_component_registry.py',
    'rules/greenhouse_observations.py',
    'services/greenhouse_structural_context.py',
    'services/preplanting_service.py',
    'services/pump_simulation.py',
    'services/rule4_simulation.py',
    'services/vent_controller.py',
    'services/vent_simulation.py',
    'services/water_source.py',
    'scripts/generate_f02_b3_2_partial_matrix.py',
    'tests/test_f02_b3_2_database_isolation.py',
    'tests/test_f02_b3_2_s1_r4.py',
    'tests/test_f02_b3_2_s3_r1.py',
    'tests/test_f02_b3_2_s3_r10_audit.py',
    'tests/test_f02_b3_2_s3_r10_policy.py',
    'tests/test_f02_b3_2_s3_r10_simulation.py',
    'tests/test_f02_b3_2_s3_r10_water.py',
    'tests/test_f02_b3_2_s3_r11_scope.py',
    'tests/test_f02_b3_2_s3_r11_simulation.py',
    'tests/test_f02_b3_2_s3_r12_callers.py',
    'tests/test_f02_b3_2_s3_r12_simulation.py',
    'tests/test_f02_b3_2_s3_r13_flags.py',
    'tests/test_f02_b3_2_s3_r13_policy.py',
    'tests/test_f02_b3_2_s3_r13_simulation.py',
    'tests/test_f02_b3_2_s3_r14_audit.py',
    'tests/test_f02_b3_2_s3_r14_downstream.py',
    'tests/test_f02_b3_2_s3_r14_representation.py',
    'tests/test_f02_b3_2_s3_r14_rounding_discovery.py',
    'tests/test_f02_b3_2_s3_r14_shared_carrier.py',
    'tests/test_f02_b3_2_s3_r15_audit.py',
    'tests/test_f02_b3_2_s3_r15_confirmation_discovery.py',
    'tests/test_f02_b3_2_s3_r15_numerical.py',
    'tests/test_f02_b3_2_s3_r16_audit.py',
    'tests/test_f02_b3_2_s3_r16_numerical.py',
    'tests/test_f02_b3_2_s3_r17_accounting.py',
    'tests/test_f02_b3_2_s3_r17_flow_discovery.py',
    'tests/test_f02_b3_2_s3_r17_simulation.py',
    'tests/test_f02_b3_2_s3_r18_a06.py',
    'tests/test_f02_b3_2_s3_r18_accounting.py',
    'tests/test_f02_b3_2_s3_r18_flow.py',
    'tests/test_f02_b3_2_s3_r18_numeric_audit.py',
    'tests/test_f02_b3_2_s3_r18_numeric_domain.py',
    'tests/test_f02_b3_2_s3_r18_package_b.py',
    'tests/test_f02_b3_2_s3_r19_c01.py',
    'tests/test_f02_b3_2_s3_r2.py',
    'tests/test_f02_b3_2_s3_r20_d01.py',
    'tests/test_f02_b3_2_s3_r21_d02.py',
    'tests/test_f02_b3_2_s3_r22_d03.py',
    'tests/test_f02_b3_2_s3_r23_d04.py',
    'tests/test_f02_b3_2_s3_r24_d05.py',
    'tests/test_f02_b3_2_s3_r25_global_inventory.py',
    'tests/test_f02_b3_2_s3_r3.py',
    'tests/test_f02_b3_2_s3_r4.py',
    'tests/test_f02_b3_2_s3_r5.py',
    'tests/test_f02_b3_2_s3_r6.py',
    'tests/test_f02_b3_2_s3_r7.py',
    'tests/test_f02_b3_2_s3_r8.py',
    'tests/test_f02_b3_2_s3_r9.py',
    'tests/test_m3_d_pump_simulation.py',
    'tests/test_m3_d_water_source.py',
)
G01_G02_CONSUMERS = (
    'rule4_simulation', 'greenhouse_request', 'irrigation', 'water_source',
    'pump_create', 'pump_transition', 'pump_policy', 'ventilation',
    'vent_lifecycle',
)
G01_G02_COVERAGE_DIMENSIONS = (
    'all_guard_call_sites', 'all_callable_signatures_and_parameters',
    'all_supported_path_families_bidirectionally',
    'all_representations_and_applicability',
    'validation_missing_error_and_conditional_semantics',
    'evidence_identity_and_authority_restrictions',
    'consumer_specific_carrier_intersections',
    'dynamic_key_domains_structurally_bounded',
    'static_and_dynamic_ambiguities_complete',
    'unsupported_grammar_fails_closed',
)

# Consumer closure is a finite software contract, pending independent review.
# These groups must not imply closure for the other seven consumers.
R10_CONSUMER_GROUPS = {
 'pump_policy': ('test_f02_b3_2_s3_r10_policy', (
   'test_policy_full_static_domain_intersections_and_contract_metadata',
   'test_policy_complete_mapping_and_semantics_mutations',
   'test_policy_valid_update_preserves_scope_safety_and_audited_identity',
   'test_policy_invalid_scalar_and_absent_reason_no_mutation',
   'test_policy_invalid_persisted_limits_cannot_be_replaced_by_change',
   'test_policy_five_evidence_types_each_actual_parameter_is_rejected',
   'test_policy_actual_nested_carrier_equivalence',
   'test_policy_actual_result_fields_are_traversed_before_scope_normalization',
   'test_policy_result_status_omission_mutation_is_detected')),
 'water_source': ('test_f02_b3_2_s3_r10_water', (
   'test_water_static_finite_domain_and_pairwise_intersections',
   'test_water_finite_domain_mutations', 'test_water_complete_metadata_independent_oracle',
   'test_water_containers_missing_and_invalid', 'test_water_all_source_branches_time_and_quality',
   'test_water_invalid_age_limit_never_marks_stale_evidence_available',
   'test_water_every_actual_source_path_rejects_original_typed_evidence',
   'test_water_actual_source_carrier_equivalence',
   'test_water_result_source_fields_cannot_leak_typed_evidence_as_available',
   'test_water_stale_limit_validation_omission_mutation_detected')),
}
R11_CONSUMER_GROUPS = {
 'r18_a04': ('test_f02_b3_2_s3_r18_flow', (
  'test_actual_direct_rejects_invalid_flow_without_durable_mutation',
  'test_actual_valid_representation_continues_existing_consistency_checks',
  'test_actual_http_invalid_flow_is_controlled_422_and_does_not_write',
  'test_invalid_flow_does_not_bypass_scope_or_version',
  'test_actual_flow_representation_guard_omission_recreates_historical_confirmation',
  'test_existing_consistency_inclusive_limit_and_adjacent_outside',
  'test_actual_http_valid_flow_and_framework_malformed_json_are_distinct',
  'test_invalid_representable_flow_after_deadline_preserves_legitimate_timeout_reconciliation')),
 'r18_a05': ('test_f02_b3_2_s3_r18_accounting', (
  'test_actual_fault_event_day_not_creation_day_with_cross_midnight',
  'test_missing_fault_event_created_day_fallback_defensive_malformed_fixture',
  'test_selected_malformed_persisted_accounting_value_is_controlled_and_not_written',
  'test_malformed_confirmed_delivery_direct_http_workflow_fails_closed_and_mutation_recreates',
  'test_selected_exact_integer_storage_preserves_exact_existing_quantity',
  'test_valid_closed_cycle_uncertainty_still_blocks_new_cycle',
  'test_malformed_closed_cycle_carried_uncertainty_blocks_new_cycle_without_write',
  'test_closed_cycle_uncertainty_default_omission_mutation_reopens_unauthorized_cycle',
  'test_malformed_active_reservation_cannot_timeout_reconcile_to_zero',
  'test_malformed_persisted_current_cycle_budget_fails_closed_without_write',
  'test_exact_integer_current_cycle_budget_is_preserved',
  'test_operation_cycle_payload_relational_binding_mismatch_fails_closed_and_omission_recreates',
  'test_legacy_payload_missing_cycle_number_uses_migration_backfill',
  'test_malformed_operation_cycle_identity_fails_closed_without_write',
  'test_stale_advisory_does_not_authorize_later_creation_after_policy_change',
  'test_malformed_confirmed_accounting_blocks_actual_create_without_writes',
  'test_active_negative_zero_reservation_cannot_timeout_reconcile_to_zero',
  'test_zero_confirmed_delivery_fails_closed_in_workflow_and_http')),
 'r18_a06': ('test_f02_b3_2_s3_r18_a06', (
  'test_concurrent_policy_commit_between_advisory_and_create_is_recomputed_and_durable',
  'test_workflow_policy_cycle_and_usage_share_one_snapshot_during_concurrent_commit',
  'test_persisted_runtime_authority_mismatch_is_rejected_without_writes',
  'test_persisted_runtime_authority_mismatch_has_http_422_without_writes',
  'test_authorized_runtime_snapshot_guard_omission_recreates_widening',
  'test_unrepresentable_reported_duration_is_controlled_direct_error_without_writes',
  'test_unrepresentable_reported_duration_has_http_422_envelope_without_writes',
  'test_unrepresentable_immutable_authority_is_controlled_direct_error_without_writes',
  'test_unrepresentable_immutable_authority_has_http_422_envelope_without_writes',
  'test_valid_immutable_runtime_and_duration_control_still_confirms')),
 'r18_numeric_domain': ('test_f02_b3_2_s3_r18_numeric_domain', (
  'test_actual_lifecycle_exact_daily_and_cycle_sum_is_order_independent',
  'test_finite_selected_rows_with_unrepresentable_aggregate_fail_closed_without_writes')),
 'r17_accounting': ('test_f02_b3_2_s3_r17_accounting', (
  'test_real_persisted_confirmations_exact_sum_independent_of_operation_order',
  'test_malformed_persisted_active_reservation_fails_closed_without_mutation',
  'test_confirmation_replaces_only_own_reservation_preserving_prior_exact_usage',
  'test_successful_confirmation_replaces_own_reservation_once',
  'test_actual_configured_trusted_timezone_reservation_and_confirmation_day')),
 'r17_flow_discovery': ('test_f02_b3_2_s3_r17_flow_discovery', (
  'test_reproduce_original_integer_flow_crossing_existing_consistency_boundary',)),
 'r18_numeric_audit': ('test_f02_b3_2_s3_r18_numeric_audit', (
  'test_package_a_gate_accepts_complete_required_groups',
  'test_package_a_gate_rejects_missing_failed_skipped_xfailed_or_substituted_proof',
  'test_package_a_gate_requires_successful_child_and_database_isolation',
  'test_package_a_gate_rejects_missing_subcondition_mapping')),
 'database_isolation': ('test_f02_b3_2_database_isolation', (
  'test_missing_correct_database_configuration_fails_before_import',
  'test_misspelled_only_configuration_fails_without_opening_owner_sentinel',
  'test_correct_but_ineffective_assignment_mismatch_fails_before_import',
  'test_real_store_with_ineffective_path_is_rejected_without_identity_patching',
  'test_child_attestation_rejects_parent_or_runtime_identity_mismatch',
  'test_hash_pinned_immutable_fixture_uri_is_read_only_and_unchanged',
  'test_hash_pinned_fixture_raw_writable_connection_is_blocked',
  'test_sqlite_open_outside_private_root_is_blocked_before_file_mutation')),

 # R14 node identities retained, now R15 mandatory safety invariants.
 'r14_known_rounding_defect': ('test_f02_b3_2_s3_r14_rounding_discovery', (
  'test_reproduce_simulation_binary_scale_overshoots_existing_volume_limit',
  'test_reproduce_pump_binary_scale_overshoots_existing_reservation_limit')),
 'r16_numerical': ('test_f02_b3_2_s3_r16_numerical', (
  'test_actual_sqlite_history_direct_and_http_workflow_authority',
  'test_actual_workflow_projection_guard_omission_recreates_reproduced_defect',
  'test_sqlite_policy_and_usage_are_read_in_same_snapshot',
  'test_original_integer_confirmation_is_not_rounded_below_hard_cap',
  'test_confirmation_exact_lower_and_adjacent_with_raw_event_and_replay',
  'test_confirmation_hardcap_guard_omission_accepts_adjacent_overshoot',
  'test_decision_ceiling_is_exact_or_smallest_higher_float',
  'test_persisted_exact_accounting_across_lifecycle_midnight_and_uncertainty',
  'test_actual_persisted_cycle_budget_and_sqlite_history_bind_workflow',
  'test_actual_http_adjacent_confirmation_is_fault_not_delivery_and_replay_safe',
  'test_confirmation_wrong_scope_does_not_change_either_resource',
  'test_inexact_integer_under_cap_does_not_become_fabricated_confirmed_delivery')),
 'r16_audit_negative': ('test_f02_b3_2_s3_r16_audit', (
  'test_r16_exact_manifest_never_accepts_missing_or_nonpassing',
  'test_r16_keeps_global_obligations_and_requires_causal_actual_nodes')),
 'r15_numerical': ('test_f02_b3_2_s3_r15_numerical', (
  'test_simulation_neighboring_binary_boundaries_use_exact_original_limits',
  'test_simulation_exact_original_remainder_with_nonzero_usage',
  'test_simulation_runtime_cap_and_nominal_rate_do_not_widen_limits',
  'test_simulation_underflow_overflow_nonfinite_fail_closed',
  'test_simulation_exact_guard_omission_recreates_r14_overshoot',
  'test_pump_independent_guard_rejects_unsafe_advisory_and_rolls_back',
  'test_pump_guard_omission_reproduces_overshoot_even_when_advisory_bypassed',
  'test_exact_snapshot_addition_includes_existing_real_usage',
  'test_actual_http_limits_reject_binary_overshoot_without_writes',
  'test_pump_reservation_neighbors_independent_of_advisory',
  'test_exact_accounting_snapshot_avoids_rounded_sum_loss',
  'test_first_operation_rejects_integer_policy_conversion_that_widens_or_changes_flow',
  'test_first_operation_retains_non_widening_integer_limit_conversion',
  'test_policy_update_does_not_erase_adjacent_narrowing_or_widen_integer')),
 'r15_audit_negative': ('test_f02_b3_2_s3_r15_audit', (
  'test_numerical_manifest_rejects_missing_or_nonpassing_proofs',
  'test_r15_requires_actual_advisory_and_independent_downstream_omissions_and_preserves_globals')),
 'r15_confirmation': ('test_f02_b3_2_s3_r15_confirmation_discovery', (
  'test_reproduce_confirmation_accepts_synthetic_delivery_above_immutable_authorization',)),
 'r14_simulation_zero_regressions': ('test_f02_b3_2_s3_r13_simulation', (
  'test_calculated_recommendation_never_overflows_or_rounds_to_zero[dose-rounded-to-zero]',
  'test_calculated_recommendation_never_overflows_or_rounds_to_zero[runtime-rounded-to-zero]',
  'test_simulation_static_and_dynamic_language_partition', 'test_simulation_static_language_mutations_fail',
  'test_simulation_actual_dose_nested_carriers_preserve_typed_diagnostic')),
 'r14_representation': ('test_f02_b3_2_s3_r14_representation', (
  'test_zero_or_unrepresentable_never_yields_authority',
  'test_existing_representation_boundary_is_not_a_physical_threshold',
  'test_zero_representation_guard_omission_reproduces_both',
  'test_separate_conservative_rounding_is_not_a_delivery_measurement')),
 'r14_shared_carrier': ('test_f02_b3_2_s3_r14_shared_carrier', (
  'test_shared_result_cannot_hide_evidence_from_profile_provenance',
  'test_shared_result_profile_metadata_checks_each_evidence_class',
  'test_shared_profile_carrier_fix_omission_is_detected',
  'test_cyclic_irrelevant_container_is_handled_without_recursion')),
 'r14_downstream': ('test_f02_b3_2_s3_r14_downstream', (
  'test_actual_pump_transaction_rejects_blocked_recommendation_without_records',
  'test_actual_workflow_http_reports_block_without_recommendation_or_write',
  'test_actual_pump_http_rejects_block_without_reservation',
  'test_same_scope_confirmed_usage_is_not_reset_by_blocked_dose',
  'test_independently_rounded_advice_is_reinterpreted_by_lifecycle_not_as_delivery')),
 'r14_audit_negative': ('test_f02_b3_2_s3_r14_audit', (
  'test_r14_mandatory_proof_cannot_be_missing_skipped_or_expected_failure',
  'test_r14_does_not_clear_global_obligations')),
 'r13_upstream_flags': ('test_f02_b3_2_s3_r13_flags', (
  'test_pump_create_rejects_unsupported_raw_feedback_before_database', 'test_workflow_rejects_unsupported_raw_feedback_before_decision',
  'test_workflow_http_classifies_invalid_raw_feedback', 'test_valid_feedback_flags_forward_without_coercion',
  'test_pump_rest_schema_rejects_invalid_flags_without_mutation', 'test_pump_rest_valid_nullable_flag_forwarding',
  'test_typed_feedback_evidence_keeps_original_identity_path', 'test_raw_feedback_validation_precedes_database_access',
  'test_removing_early_feedback_validation_reaches_database_mutation_sentinel')),
 'r13_policy_conformance': ('test_f02_b3_2_s3_r13_policy', (
  'test_fixture_revision_and_existing_diagnostic_matrix_version', 'test_policy_versioned_identity_fixtures',
  'test_policy_invalid_scope_fixture_rejects_before_any_write', 'test_workflow_conflicting_scope_never_selects_policy')),
 'r12_simulation_bounded': ('test_f02_b3_2_s3_r12_simulation', (
  'test_network_freshness_uses_valid_source_and_limit_causally', 'test_none_freshness_changes_only_limit',
  'test_unrepresentable_numeric_values_fail_closed_without_overflow', 'test_unrepresentable_decision_and_feedback_values_fail_closed',
  'test_non_boolean_control_carriers_are_not_interpreted_as_flags',
  'test_literal_cycle_active_changes_hysteresis_advisory_only', 'test_literal_feedback_requirement_preserves_advisory_gating',
  'test_flag_validation_omission_mutation_is_detected')),
 'r12_policy_callers': ('test_f02_b3_2_s3_r12_callers', (
  'test_workflow_explicit_absent_component_cannot_override_top_scope',
  'test_accounting_invalid_scope_uses_existing_422_error_envelope',
  'test_actual_workflow_rejects_malformed_scope_before_policy_lookup',
  'test_scope_resolution_preserves_valid_identity', 'test_absent_scope_remains_absent',
  'test_pump_rest_rejects_malformed_scope_before_mutation')),
 'simulation_time_freshness': ('test_f02_b3_2_s3_r11_simulation', (
  'test_supplied_falsy_time_is_invalid_not_server_clock',
  'test_none_age_cannot_disable_legacy_freshness',
  'test_default_clock_and_age_still_support_fresh_advisory',
  'test_freshness_inclusive_boundary', 'test_structured_source_none_freshness_is_blocked',
  'test_time_and_freshness_omission_mutations_are_detected')),
 'scope_validation': ('test_f02_b3_2_s3_r11_scope', (
  'test_policy_malformed_scope_cannot_update_absent_resource',
  'test_create_malformed_scope_cannot_create_absent_resource',
  'test_transition_malformed_scope_cannot_mutate_unscoped_operation',
  'test_scope_rejected_before_db_access_all_pump_boundaries',
  'test_policy_none_scope_and_string_normalization_are_preserved',
  'test_scope_typed_evidence_keeps_original_guard_diagnostic',
  'test_scope_validation_omission_mutation_is_detected')),
 'b01_actual_dose_state_paths': ('test_f02_b3_2_s3_r17_simulation', (
  'test_actual_simulation_each_dose_state_field_preserves_typed_identity',
  'test_actual_simulation_dose_and_state_nested_container_equivalence',
  'test_actual_simulation_both_reading_roots_metadata_identity')),
 'b01_actual_reading_root_carriers': ('test_f02_b3_2_s3_r13_simulation', (
  'test_each_direct_simulation_root_rejects_original_typed_evidence',
  'test_reading_fields_at_actual_simulation_guard_preserve_evidence')),
 'b01_direct_dose_recursive_carriers': ('test_f02_b3_2_s3_r13_simulation', (
  'test_simulation_actual_dose_nested_carriers_preserve_typed_diagnostic',)),
 'b01_state_recursive_carriers': ('test_f02_b3_2_s3_r18_package_b', (
  'test_b01_state_recursive_carrier_preserves_exact_path_and_evidence',)),
 'b01_profile_result_carriers': ('test_f02_b3_2_s3_r14_shared_carrier', (
  'test_shared_result_cannot_hide_evidence_from_profile_provenance',
  'test_shared_result_profile_metadata_checks_each_evidence_class')),
 'b02_profile_selection_and_competing_binding': ('test_f02_b3_2_s3_r18_package_b', (
  'test_b02_unique_matching_profile_beats_first_unselected_conflict_and_keeps_provenance',
  'test_b02_selected_profile_rejects_competing_wrong_static_binding')),
 'b02_profile_mapping_oracle': ('test_f02_b3_2_s3_r8', (
  'test_simulation_grammar_bidirectional_independent_of_generated_vocabulary',)),
 'b02_profile_identity_and_typed_evidence': ('test_f02_b3_2_s3_r1', (
  'test_dynamic_simulation_profile_resolves_real_structured_identity',)),
 'b02_profile_typed_selection_and_ambiguity': ('test_f02_b3_2_s3_r8', (
  'test_simulation_dynamic_profile_supported_evidence_types',
  'test_simulation_approval_first_matching_profile_is_diagnostic_not_selection')),
 'b03_previous_dose_branch_intersections': ('test_f02_b3_2_s3_r18_package_b', (
  'test_b03_previous_dose_branch_intersections_fail_closed_with_valid_control',)),
 'b04_direct_simulation_numeric_dependencies': ('test_f02_b3_2_s3_r18_package_b', (
  'test_b04_direct_numeric_advisory_uses_only_caller_state_and_preserves_bounds',)),
 'c01_workflow_dose_feedback_semantics': ('test_f02_b3_2_s3_r19_c01', (
  'test_c01_exact_family_metadata_and_bidirectional_actual_bindings',
  'test_c01_exact_contract_oracle_rejects_metadata_mutations',
  'test_c01_wrong_static_binding_is_detected_by_oracle',
  'test_c01_competing_static_binding_is_rejected_by_actual_resolver',
  'test_c01_all_typed_carriers_reject_at_exact_actual_workflow_path',
  'test_c01_valid_dose_ml_controls_actual_evaluate_only_output',
  'test_c01_missing_or_invalid_dose_ml_cannot_yield_valid_decision',
  'test_c01_invalid_raw_feedback_flag_is_rejected_before_storage',
  'test_c01_feedback_default_and_actual_previous_dose_dependencies')),
 'd01_greenhouse_water_level_and_prior_dose_state': ('test_f02_b3_2_s3_r20_d01', (
  'test_d01_independent_greenhouse_water_and_state_contract_oracle',
  'test_d01_audit_gate_requires_manifest_and_specific_group_nodes',
  'test_d01_contract_oracle_detects_row_alias_and_semantic_mutations',
  'test_d01_actual_water_level_defaults_domain_and_rule4_intersection',
  'test_d01_actual_last_dose_state_wait_response_and_invalid_intersections',
  'test_d01_all_typed_evidence_rejected_at_water_and_state_paths')),
 'd02_pump_create_run_limit': ('test_f02_b3_2_s3_r21_d02', (
  'test_d02_independent_actual_create_limit_oracle',
  'test_d02_audit_gate_requires_exact_nodes_and_non_skipped_cases',
  'test_d02_contract_oracle_rejects_row_alias_and_semantic_mutations',
  'test_d02_actual_first_operation_limit_bounds_reservation',
  'test_d02_existing_policy_overrides_absent_or_conflicting_caller_limit',
  'test_d02_missing_or_invalid_first_operation_limit_fails_closed_without_writes',
  'test_d02_all_typed_evidence_rejected_at_actual_create_limit')),
 'd03_pump_transition_delivered_volume': ('test_f02_b3_2_s3_r22_d03', (
  'test_d03_independent_actual_confirm_volume_contract_oracle',
  'test_d03_audit_gate_requires_exact_nodes_and_non_skipped_cases',
  'test_d03_contract_oracle_rejects_mapping_semantics_and_manifest_mutations',
  'test_d03_actual_valid_delivery_confirms_and_persists_original_evidence',
  'test_d03_missing_or_invalid_delivery_rejects_without_mutation',
  'test_d03_delivery_scope_version_metadata_and_replay_intersections',
  'test_d03_all_typed_evidence_rejected_at_delivery_path_before_database',
  'test_d03_delivery_on_cancel_is_not_a_confirmed_delivery',
  'test_d03_nonfinite_delivery_http_is_controlled_422',
  'test_d03_delivery_error_normalization_omission_recreates_http_500')),
 'd04_vent_controller_hysteresis': ('test_f02_b3_2_s3_r23_d04', (
  'test_d04_independent_actual_hysteresis_contract_oracle',
  'test_d04_audit_gate_requires_exact_nodes_and_non_skipped_cases',
  'test_d04_contract_oracle_rejects_mapping_metadata_and_domain_mutations',
  'test_d04_invalid_hysteresis_overrides_block_actual_decisions_without_actuation',
  'test_d04_default_and_profile_gap_bound_control_hysteresis_policy',
  'test_d04_open_position_holds_inside_actual_profile_hysteresis_band',
  'test_d04_release_boundary_is_inclusive_and_band_specific',
  'test_d04_actual_forecast_remains_diagnostic_across_hysteresis_intersections',
  'test_d04_actual_humidity_demand_is_not_cleared_by_temperature_band',
  'test_d04_all_typed_evidence_classes_rejected_at_policy_band_before_evaluation',
  'test_d04_nested_typed_carriers_are_rejected_at_actual_policy_input')),
 'd05_vent_lifecycle_override_duration': ('test_f02_b3_2_s3_r24_d05', (
  'test_d05_independent_actual_duration_contract_oracle',
  'test_d05_audit_gate_requires_exact_nodes_and_non_skipped_cases',
  'test_d05_contract_oracle_rejects_method_mapping_and_metadata_mutations',
  'test_d05_method_scope_and_duration_path_intersections_are_exact',
  'test_d05_missing_duration_is_a_required_method_argument',
  'test_d05_actual_duration_domain_is_bounded_and_checked_before_database',
  'test_d05_unrepresentable_integer_duration_is_a_controlled_rejection',
  'test_d05_expiry_boundary_is_exact_and_preserves_activation_history',
  'test_d05_a_b_group_identity_and_legacy_noncoverage_remain_separate',
  'test_d05_all_typed_evidence_rejected_at_duration_before_database',
  'test_d05_nested_typed_evidence_rejected_without_scalar_alias_promotion'))
}

R11_REQUIRED_PROOF_GROUPS = (
 'scope_validation', 'simulation_time_freshness',
 'r12_policy_callers', 'r12_simulation_bounded',
 'r13_policy_conformance', 'r13_upstream_flags',
 'r14_simulation_zero_regressions', 'r14_representation',
 'r14_shared_carrier', 'r14_downstream', 'r14_audit_negative',
 'r14_known_rounding_defect', 'r15_numerical', 'r15_confirmation',
 'r15_audit_negative', 'r16_numerical', 'r16_audit_negative',
 'r18_a04', 'r18_a05', 'r18_a06', 'r18_numeric_domain',
 'r17_accounting', 'r17_flow_discovery', 'r18_numeric_audit',
 'b01_actual_dose_state_paths', 'b01_actual_reading_root_carriers',
 'b01_direct_dose_recursive_carriers', 'b01_state_recursive_carriers',
 'b01_profile_result_carriers', 'b02_profile_selection_and_competing_binding',
 'b02_profile_mapping_oracle', 'b02_profile_identity_and_typed_evidence',
 'b02_profile_typed_selection_and_ambiguity',
 'b03_previous_dose_branch_intersections',
 'b04_direct_simulation_numeric_dependencies',
 'c01_workflow_dose_feedback_semantics',
 'd01_greenhouse_water_level_and_prior_dose_state',
 'd02_pump_create_run_limit',
 'd03_pump_transition_delivered_volume',
 'd04_vent_controller_hysteresis',
 'd05_vent_lifecycle_override_duration',
)

# Package-A is deliberately finite: the six existing A01-A06 parent rows and
# the applicable N1-N7 subconditions defined in the existing acceptance
# crosswalk. Each entry names existing actual proof groups; documentation status
# is not an input to the executable gate.
PACKAGE_A_PARENT_GROUPS = {
 'A01': ('r14_simulation_zero_regressions', 'r14_representation', 'r15_numerical', 'r15_audit_negative'),
 'A02': ('r16_numerical', 'r16_audit_negative', 'r18_a06'),
 'A03': ('r15_confirmation', 'r16_numerical', 'r17_accounting', 'r18_a04', 'r18_a05', 'r18_a06'),
 'A04': ('r17_flow_discovery', 'r18_a04'),
 'A05': ('r16_numerical', 'r17_accounting', 'r18_a05', 'r18_numeric_domain'),
 'A06': ('r16_numerical', 'r18_a06'),
}
PACKAGE_A_SUBCONDITION_GROUPS = {
 'N1.1': ('r14_representation', 'r15_numerical', 'r15_audit_negative'),
 'N1.2': ('r15_confirmation', 'r16_numerical', 'r17_accounting'),
 'N1.3': ('r17_flow_discovery', 'r18_a04'),
 'N2.1': ('r14_known_rounding_defect', 'r15_numerical', 'r15_audit_negative'),
 'N2.2': ('r15_numerical', 'r16_numerical', 'r18_a05', 'r18_a06'),
 'N2.3': ('r16_numerical', 'r18_numeric_domain', 'r18_a05'),
 'N3.1': ('r17_accounting', 'r18_a05'),
 'N3.2': ('r17_accounting', 'r18_a05'),
 'N3.3': ('r18_a05',),
 'N4.1': ('r16_numerical', 'r18_numeric_domain'),
 'N4.2': ('r18_numeric_domain',),
 'N5.1': ('r16_numerical', 'r18_a05', 'r18_a06'),
 'N6.1': ('r15_confirmation', 'r16_numerical', 'r17_accounting', 'r18_a04', 'r18_a05', 'r18_a06'),
 'N7.1': ('r16_numerical', 'r18_a04', 'r18_a05', 'r18_a06'),
}
PACKAGE_A_AUXILIARY_GROUPS = {
 'A2-ENV-001': ('database_isolation',),
 'audit-negative-controls': ('r18_numeric_audit',),
}
PACKAGE_A_REQUIRED_GROUPS = {
    **PACKAGE_A_PARENT_GROUPS,
    **PACKAGE_A_SUBCONDITION_GROUPS,
    **PACKAGE_A_AUXILIARY_GROUPS,
}
PACKAGE_A_EXPECTED_PARENT_IDS = ('A01', 'A02', 'A03', 'A04', 'A05', 'A06')
PACKAGE_A_EXPECTED_SUBCONDITION_IDS = (
    'N1.1', 'N1.2', 'N1.3', 'N2.1', 'N2.2', 'N2.3',
    'N3.1', 'N3.2', 'N3.3', 'N4.1', 'N4.2', 'N5.1', 'N6.1', 'N7.1',
)
PACKAGE_A_EXPECTED_AUXILIARY_IDS = ('A2-ENV-001', 'audit-negative-controls')
PACKAGE_A_MAPPING_SHA256 = '278124884fd4d76ab58d0b585917ab0600253960970bac736bb11f6c3f4f9eb5'

UNESTABLISHED = (
    'ventilation_modern_and_legacy_dynamic_profile_grammar',
    'rule4_simulation_non_string_profile_key_disposition',
    'independent_all_nine_consumers_bidirectional_semantics_and_carriers',
    'independent_all_supported_paths_and_ambiguities',
)


# Separate from the frozen R6–R13 obligation tuple: known defect is a
# hard blocker and a passing reproduction never establishes it.
R14_UNRESOLVED = ('rule4_simulation_binary_rounding_can_exceed_existing_limits',)
# Historical marker retained as a conditionally resolved blocker. Main appends
# it unless the finite A01-A06/N1-N7 groups, exact manifests, child isolation,
# and successful bounded child all pass the executable Package-A gate.
R16_UNRESOLVED = ('end_to_end_numerical_domain_and_accounting_equivalence',)


def ledger_issues(matrix):
    rows = matrix.get('s3_contract_coverage')
    if not isinstance(rows, list) or not rows:
        return ['missing S3 ledger']
    issues = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            issues.append(f'row {index}: not an object')
            continue
        if not row.get('contract_family'):
            issues.append(f'row {index}: missing explicit family')
        if str(row.get('validation', '')).startswith('legacy input follows '):
            issues.append(f'row {index}: generic validation')
        if str(row.get('missing_behavior', '')).startswith('existing '):
            issues.append(f'row {index}: generic missing behavior')
        for key in ('consumer', 'path_pattern', 'feature', 'category', 'representation',
                    'applicability', 'validation', 'missing_behavior',
                    'source_method_profile_time_quality_scope', 'authority_restriction', 'test'):
            if not row.get(key):
                issues.append(f'row {index}: missing {key}')
    return issues


def completion_status(issues, pytest_exit, unresolved):
    return not issues and pytest_exit == 0 and not unresolved


def proof_report(xml_path, manifest):
    """Fail closed on missing/changed collected tests, failures, errors or skips."""
    issues, seen = [], {}
    try:
        root = ET.parse(xml_path).getroot()
        for case in root.iter('testcase'):
            name = case.get('name', '')
            classname = case.get('classname', '')
            suite = classname.rsplit('.', 1)[-1]
            seen.setdefault(suite, []).append(name)
            for tag in ('failure', 'error', 'skipped'):
                if case.find(tag) is not None:
                    issues.append(f'{suite}::{name}: {tag}')
        for suite, (expected_count, expected_sha) in manifest.items():
            names = sorted(seen.get(suite, []))
            digest = hashlib.sha256(('\n'.join(names) + '\n').encode()).hexdigest()
            if len(names) != expected_count or digest != expected_sha:
                issues.append(f'{suite}: unexpected or missing collection count={len(names)} sha256={digest}')
        for suite in set(seen) - set(manifest):
            issues.append(f'{suite}: unexpected proof suite')
        if not manifest:
            issues.append('required proof manifest missing')
    except (OSError, ET.ParseError, TypeError, ValueError) as exc:
        issues.append(f'proof result unavailable: {type(exc).__name__}')
    return issues


def proof_group_issues(xml_path, groups, required_groups=()):
    """Require every named bounded group and node, with no failed or skipped instance."""
    issues = []
    if not groups:
        return ['proof groups missing']
    for group in required_groups:
        if group not in groups:
            issues.append(f'{group}: required group missing')
    try:
        cases = list(ET.parse(xml_path).getroot().iter('testcase'))
        for group, nodes in groups.items():
            if not nodes:
                issues.append(f'{group}: proof nodes missing')
            for node in nodes:
                found = [c for c in cases if c.get('classname', '').rsplit('.', 1)[-1] == 'test_f02_b3_2_s3_r9' and (c.get('name', '') == node or c.get('name', '').startswith(node + '['))]
                if not found:
                    issues.append(f'{group}: missing {node}')
                for case in found:
                    for tag in ('failure', 'error', 'skipped'):
                        if case.find(tag) is not None:
                            issues.append(f'{group}: {node} {tag}')
    except (OSError, ET.ParseError, TypeError, ValueError) as exc:
        issues.append(f'proof groups unavailable: {type(exc).__name__}')
    return issues


def r10_consumer_group_issues(xml_path, groups, required=('pump_policy', 'water_source')):
    """Require declared consumer nodes and every observed parameter instance to pass."""
    issues = []
    for consumer in required:
        if consumer not in groups:
            issues.append(f'{consumer}: consumer proof missing')
    try:
        cases = list(ET.parse(xml_path).getroot().iter('testcase'))
        for consumer, spec in groups.items():
            if not isinstance(spec, (tuple, list)) or len(spec) != 2:
                issues.append(f'{consumer}: invalid proof group specification')
                continue
            suite, nodes = spec
            if not isinstance(suite, str) or not suite:
                issues.append(f'{consumer}: proof suite missing')
                continue
            if (not isinstance(nodes, (tuple, list)) or not nodes or
                    any(not isinstance(node, str) or not node for node in nodes)):
                issues.append(f'{consumer}: proof nodes missing or invalid')
                continue
            for node in nodes:
                found = [c for c in cases if c.get('classname', '').rsplit('.', 1)[-1] == suite and
                         (c.get('name', '') == node or c.get('name', '').startswith(node + '['))]
                if not found:
                    issues.append(f'{consumer}: missing {node}')
                for case in found:
                    for tag in ('failure', 'error', 'skipped'):
                        if case.find(tag) is not None:
                            issues.append(f'{consumer}: {node} {tag}')
    except (OSError, ET.ParseError, TypeError, ValueError) as exc:
        issues.append(f'consumer proof unavailable: {type(exc).__name__}')
    return issues


def _nonempty_string_list(value):
    return (isinstance(value, list) and bool(value) and
            all(isinstance(item, str) and item.strip() for item in value) and
            len(value) == len(set(value)))


def g01_g02_condition_manifest_issues(document):
    """Require the exact 22-condition identity map and reviewed closure status."""
    issues = []
    if not isinstance(document, dict):
        return ['condition manifest is not an object']
    if document.get('schema_version') != 1:
        issues.append('condition manifest schema version mismatch')
    if document.get('kind') != 'finite-g01-g02-condition-manifest':
        issues.append('condition manifest kind mismatch')
    if document.get('scope') != 'REVIEWED_COMPLETE_GLOBAL_CONDITION_MAP':
        issues.append('condition manifest is not a reviewed complete global map')
    if document.get('review_status') != 'INDEPENDENTLY_REVIEWED':
        issues.append('condition manifest lacks independent review')
    if document.get('global_closure_authorized') is not True:
        issues.append('condition manifest does not authorize conditional global closure')

    expected = []
    expected_obligations = []
    for obligation, groups, group_map in (
            (G01_G02_GLOBAL_IDS[0], G01_CONDITION_GROUPS, G01_PROOF_GROUPS),
            (G01_G02_GLOBAL_IDS[1], G02_CONDITION_GROUPS, G02_PROOF_GROUPS)):
        condition_ids = []
        for condition_id, group in groups:
            condition_ids.append(condition_id)
            expected.append((condition_id, obligation, group, group_map.get(group)))
        expected_obligations.append((obligation, condition_ids))

    actual_conditions = document.get('conditions')
    if not isinstance(actual_conditions, list):
        issues.append('condition manifest conditions are missing')
        actual_conditions = []
    actual_ids = [item.get('condition_id') for item in actual_conditions
                  if isinstance(item, dict)]
    expected_ids = [item[0] for item in expected]
    if len(actual_conditions) != len(expected) or actual_ids != expected_ids:
        issues.append('condition IDs are missing, duplicated, reordered, extra, or substituted')

    by_id = {item.get('condition_id'): item for item in actual_conditions
             if isinstance(item, dict) and isinstance(item.get('condition_id'), str)}
    for condition_id, obligation, group, spec in expected:
        condition = by_id.get(condition_id)
        if condition is None:
            continue
        if condition.get('global_obligation_id') != obligation:
            issues.append(f'{condition_id}: global obligation binding mismatch')
        if condition.get('proof_group') != group or spec is None:
            issues.append(f'{condition_id}: proof group identity mismatch')
            continue
        suite, nodes = spec
        required_nodes = [f'{suite}::{node}' for node in nodes]
        if condition.get('required_proof_nodes') != required_nodes:
            issues.append(f'{condition_id}: exact required proof-node identity mismatch')
        for field in ('source_symbols', 'path_families', 'invariants'):
            if not _nonempty_string_list(condition.get(field)):
                issues.append(f'{condition_id}: {field} missing, duplicated, or invalid')
        if condition.get('coverage_class') != 'INDEPENDENTLY_COMPLETE':
            issues.append(f'{condition_id}: condition remains bounded or incomplete')

    obligations = document.get('global_obligations')
    if not isinstance(obligations, list):
        issues.append('global obligation bindings are missing')
    else:
        actual_obligations = [item.get('id') for item in obligations
                              if isinstance(item, dict)]
        if len(obligations) != len(expected_obligations):
            issues.append('global obligation entries contain missing or non-object values')
        if actual_obligations != [item[0] for item in expected_obligations]:
            issues.append('global obligation IDs are missing, extra, duplicated, or reordered')
        by_obligation = {item.get('id'): item for item in obligations
                         if isinstance(item, dict) and isinstance(item.get('id'), str)}
        for obligation, condition_ids in expected_obligations:
            item = by_obligation.get(obligation)
            if item is None:
                continue
            if item.get('condition_ids') != condition_ids:
                issues.append(f'{obligation}: exact condition binding mismatch')
            if item.get('status') != 'PROVEN':
                issues.append(f'{obligation}: global proof status is not PROVEN')
    return issues


def g01_g02_source_inventory_issues(document, source_root=ROOT):
    """Require a complete independent source/callsite/path inventory, not a corpus count."""
    issues = []
    if not isinstance(document, dict):
        return ['independent source inventory is not an object']
    if document.get('schema_version') != 1:
        issues.append('source inventory schema version mismatch')
    if document.get('kind') != 'g01-g02-independent-source-inventory':
        issues.append('source inventory kind mismatch')
    if document.get('inventory_status') != 'COMPLETE_INDEPENDENT_SOURCE_INVENTORY':
        issues.append('independent source inventory is incomplete')
    if document.get('independent_derivation_complete') is not True:
        issues.append('source inventory is not independently derived')
    if document.get('independent_review_status') != 'APPROVED':
        issues.append('source inventory lacks independent review')
    if document.get('global_closure_authorized') is not True:
        issues.append('source inventory does not authorize global closure')

    source_files = document.get('source_files')
    if not isinstance(source_files, dict) or set(source_files) != set(G01_G02_SOURCE_FILES):
        issues.append('source file identity manifest is missing, extra, or substituted')
        source_files = source_files if isinstance(source_files, dict) else {}
    source_root = Path(source_root).resolve()
    for relative in G01_G02_SOURCE_FILES:
        expected_sha = source_files.get(relative)
        if not isinstance(expected_sha, str) or len(expected_sha) != 64:
            issues.append(f'{relative}: source SHA-256 missing or malformed')
            continue
        path = source_root / relative
        try:
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(source_root):
                issues.append(f'{relative}: source identity path is missing or unsafe')
                continue
            actual_sha = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as exc:
            issues.append(f'{relative}: source identity unavailable ({type(exc).__name__})')
            continue
        if actual_sha != expected_sha:
            issues.append(f'{relative}: source identity digest mismatch')

    consumers = document.get('consumers')
    if not isinstance(consumers, list):
        issues.append('consumer source inventory is missing')
        consumers = []
    actual_consumers = [item.get('consumer') for item in consumers
                        if isinstance(item, dict)]
    if len(consumers) != len(G01_G02_CONSUMERS) or actual_consumers != list(G01_G02_CONSUMERS):
        issues.append('nine-consumer source inventory is missing, extra, duplicated, or reordered')
    for item in consumers:
        if not isinstance(item, dict):
            issues.append('consumer source inventory contains a non-object')
            continue
        name = item.get('consumer', '<unknown>')
        if item.get('complete') is not True:
            issues.append(f'{name}: source/path coverage is not complete')
        for field in ('source_symbols', 'source_call_sites', 'signature_parameter_bindings',
                      'supported_path_families', 'semantic_branches', 'carrier_intersections',
                      'authority_restrictions', 'independent_oracle_nodes', 'source_files'):
            if not _nonempty_string_list(item.get(field)):
                issues.append(f'{name}: {field} is missing or incomplete')
        for field in ('source_callsite_inventory_status', 'signature_parameter_bindings_status',
                      'semantic_branch_coverage_status', 'carrier_applicability_status',
                      'independent_oracle_status'):
            if item.get(field) != 'COMPLETE':
                issues.append(f'{name}: {field} is not COMPLETE')

    dimensions = document.get('coverage_dimensions')
    if not isinstance(dimensions, dict) or set(dimensions) != set(G01_G02_COVERAGE_DIMENSIONS):
        issues.append('global coverage dimensions are missing, extra, or substituted')
    else:
        for dimension in G01_G02_COVERAGE_DIMENSIONS:
            if dimensions.get(dimension) != 'COMPLETE':
                issues.append(f'{dimension}: global coverage is not COMPLETE')

    dynamic = document.get('dynamic_grammars')
    expected_dynamic = ('rule2', 'ventilation', 'simulation')
    if (not isinstance(dynamic, list) or len(dynamic) != len(expected_dynamic) or
            any(not isinstance(item, dict) for item in dynamic) or
            [item.get('boundary') for item in dynamic] != list(expected_dynamic)):
        issues.append('structural dynamic-grammar inventory is missing, extra, reordered, or non-object')
    else:
        for item in dynamic:
            boundary = item.get('boundary', '<unknown>')
            if (item.get('structural_status') != 'COMPLETE' or
                    item.get('static_intersection_status') != 'COMPLETE' or
                    item.get('unsupported_syntax_status') != 'FAIL_CLOSED' or
                    not _nonempty_string_list(item.get('validator_symbols')) or
                    not _nonempty_string_list(item.get('key_domains'))):
                issues.append(f'{boundary}: structural grammar proof or key-domain binding incomplete')

    ambiguity = document.get('ambiguity_analysis')
    if not isinstance(ambiguity, dict):
        issues.append('independent ambiguity analysis is missing')
    else:
        for field in ('static_languages_complete', 'dynamic_static_intersections_complete',
                      'consumer_path_ambiguities_complete', 'unresolved_ambiguities'):
            if field == 'unresolved_ambiguities':
                if ambiguity.get(field) != []:
                    issues.append('unresolved supported-path or alias ambiguity remains')
            elif ambiguity.get(field) is not True:
                issues.append(f'{field}: independent ambiguity proof incomplete')
    unresolved = document.get('known_unresolved_dimensions')
    if unresolved != []:
        issues.append('source inventory retains unresolved global dimensions')
    return issues


def g01_g02_condition_source_binding_issues(condition_manifest, source_inventory):
    """Bind every condition to independently inventoried sources, paths, nodes and oracles."""
    issues = []
    if not isinstance(condition_manifest, dict) or not isinstance(source_inventory, dict):
        return ['condition/source binding inputs are unavailable']
    expected = condition_manifest.get('conditions')
    coverage = source_inventory.get('condition_coverage')
    if source_inventory.get('condition_coverage_status') != 'COMPLETE':
        issues.append('independent per-condition source/path coverage is not COMPLETE')
    if not isinstance(expected, list) or not isinstance(coverage, list):
        return issues + ['independent per-condition source/path bindings are missing']
    expected_ids = [item.get('condition_id') for item in expected if isinstance(item, dict)]
    actual_ids = [item.get('condition_id') for item in coverage if isinstance(item, dict)]
    if (len(coverage) != len(expected) or actual_ids != expected_ids):
        issues.append('per-condition source bindings are missing, extra, duplicated, or reordered')
    coverage_by_id = {item.get('condition_id'): item for item in coverage
                      if isinstance(item, dict) and isinstance(item.get('condition_id'), str)}
    exact_fields = (
        ('source_symbols', 'source_symbols'),
        ('path_families', 'path_families'),
        ('invariants', 'invariants'),
        ('mandatory_proof_nodes', 'required_proof_nodes'),
    )
    for condition in expected:
        if not isinstance(condition, dict):
            issues.append('condition manifest contains a non-object entry')
            continue
        condition_id = condition.get('condition_id', '<unknown>')
        item = coverage_by_id.get(condition_id)
        if item is None:
            issues.append(f'{condition_id}: independent source binding missing')
            continue
        for inventory_field, condition_field in exact_fields:
            if item.get(inventory_field) != condition.get(condition_field):
                issues.append(f'{condition_id}: {inventory_field} identity differs from the condition manifest')
        if item.get('independent_oracle_ids') != condition.get('required_proof_nodes'):
            issues.append(f'{condition_id}: independent oracle node identities differ from mandatory proof nodes')
        for field in ('source_callsite_ids', 'independent_oracle_ids'):
            if not _nonempty_string_list(item.get(field)):
                issues.append(f'{condition_id}: {field} missing or incomplete')
        for field in ('bidirectional_path_coverage', 'semantic_branch_coverage',
                      'carrier_applicability_complete', 'missing_error_conditional_complete',
                      'evidence_identity_authority_complete'):
            if item.get(field) is not True:
                issues.append(f'{condition_id}: {field} is not proven')
        if item.get('ambiguity_status') != 'COMPLETE':
            issues.append(f'{condition_id}: ambiguity disposition is incomplete')
        if item.get('condition_status') != 'COMPLETE':
            issues.append(f'{condition_id}: independent condition proof is incomplete')
    return issues


def g01_g02_global_gate_issues(
        condition_manifest, condition_sha256, source_inventory, source_inventory_sha256,
        test_exit, proof_issues, g01_group_issues, g02_group_issues,
        isolation_issues, generator_issues, execution_issues=(),
        expected_condition_sha256=None, expected_source_inventory_sha256=None):
    """Conditional global gate: exact reviewed source proof + all executable prerequisites."""
    expected_condition_sha256 = (G01_G02_CONDITION_MANIFEST_SHA256
                                 if expected_condition_sha256 is None
                                 else expected_condition_sha256)
    expected_source_inventory_sha256 = (G01_G02_SOURCE_INVENTORY_SHA256
                                        if expected_source_inventory_sha256 is None
                                        else expected_source_inventory_sha256)
    issues = []
    if condition_sha256 != expected_condition_sha256:
        issues.append('condition manifest digest differs from the reviewed identity')
    if source_inventory_sha256 != expected_source_inventory_sha256:
        issues.append('source inventory digest differs from the reviewed identity')
    issues.extend(g01_g02_condition_manifest_issues(condition_manifest))
    issues.extend(g01_g02_source_inventory_issues(source_inventory))
    issues.extend(g01_g02_condition_source_binding_issues(condition_manifest, source_inventory))
    if test_exit != 0:
        issues.append(f'mandatory isolated proof process exit={test_exit}')
    for label, values in (
            ('mandatory proof', proof_issues),
            ('G01 condition nodes', g01_group_issues),
            ('G02 condition nodes', g02_group_issues),
            ('process-specific database isolation', isolation_issues),
            ('canonical generator --check', generator_issues),
            ('committed executable identity', execution_issues)):
        issues.extend(f'{label}: {item}' for item in values)
    return issues


def package_a_group_issues(xml_path):
    """Require the exact finite A01-A06/N1-N7 mapping and every proof node."""
    issues = []
    expected_ids = (set(PACKAGE_A_EXPECTED_PARENT_IDS) |
                    set(PACKAGE_A_EXPECTED_SUBCONDITION_IDS) |
                    set(PACKAGE_A_EXPECTED_AUXILIARY_IDS))
    if set(PACKAGE_A_REQUIRED_GROUPS) != expected_ids:
        issues.append('Package-A required subcondition/group mapping missing or substituted')
    mapping_bytes = json.dumps(PACKAGE_A_REQUIRED_GROUPS, sort_keys=True,
                               separators=(',', ':')).encode('utf-8')
    if hashlib.sha256(mapping_bytes).hexdigest() != PACKAGE_A_MAPPING_SHA256:
        issues.append('Package-A required subcondition/group mapping digest mismatch')
    try:
        cases = list(ET.parse(xml_path).getroot().iter('testcase'))
    except (OSError, ET.ParseError, TypeError, ValueError) as exc:
        return [f'Package-A proof unavailable: {type(exc).__name__}']
    for category, group_names in PACKAGE_A_REQUIRED_GROUPS.items():
        if not group_names:
            issues.append(f'{category}: required proof groups missing')
            continue
        for group in group_names:
            spec = R11_CONSUMER_GROUPS.get(group)
            if spec is None:
                issues.append(f'{category}: unknown mandatory proof group {group}')
                continue
            suite, nodes = spec
            if not nodes:
                issues.append(f'{category}/{group}: mandatory proof nodes missing')
                continue
            for node in nodes:
                found = [case for case in cases
                         if case.get('classname', '').rsplit('.', 1)[-1] == suite
                         and (case.get('name', '') == node or case.get('name', '').startswith(node + '['))]
                if not found:
                    issues.append(f'{category}/{group}: missing {node}')
                    continue
                for case in found:
                    for tag in ('failure', 'error', 'skipped'):
                        if case.find(tag) is not None:
                            issues.append(f'{category}/{group}: {node} {tag}')
    return issues


def package_a_numerical_issues(xml_path, test_exit, isolation_errors, manifest_errors):
    """Fail closed unless execution, isolation, exact manifests and A proof groups pass."""
    issues = []
    if test_exit != 0:
        issues.append(f'bounded pytest child exit={test_exit}')
    issues.extend(f'child database isolation: {item}' for item in isolation_errors)
    issues.extend(f'mandatory proof manifest: {item}' for item in manifest_errors)
    issues.extend(package_a_group_issues(xml_path))
    return issues


def unresolved_obligations(proven, numerical_proven, package_a_proven):
    """Remove only obligations explicitly returned by their bounded or conditional gates."""
    return (tuple(item for item in UNESTABLISHED if item not in proven) +
            (() if numerical_proven else R14_UNRESOLVED) +
            (() if package_a_proven else R16_UNRESOLVED))


def proven_obligations(ledger_errors, test_exit, proof_errors):
    """Both finite dynamic profile proofs require the full pinned R1/R5/R6/R7/R8 suite.

    A passing bounded suite does not establish all-nine consumer semantics
    or complete static and dynamic ambiguity analysis.
    """
    if ledger_errors or test_exit != 0 or proof_errors:
        return ()
    return ('rule4_simulation_non_string_profile_key_disposition',
            'ventilation_modern_and_legacy_dynamic_profile_grammar')


def committed_execution_identity():
    """Capture exact committed checkout and runtime executable; reject dirty/wrong branch."""
    issues = []
    identity = {}
    commands = {
        'repository_root': ('rev-parse', '--show-toplevel'),
        'branch': ('branch', '--show-current'),
        'commit': ('rev-parse', 'HEAD'),
        'tree': ('rev-parse', 'HEAD^{tree}'),
        'tracked_status': ('status', '--porcelain', '--untracked-files=no'),
    }
    for key, args in commands.items():
        try:
            result = subprocess.run(['git', '-C', str(ROOT), *args], check=False,
                                    capture_output=True, text=True)
        except OSError as exc:
            issues.append(f'git identity {key} unavailable: {type(exc).__name__}')
            continue
        if result.returncode != 0:
            issues.append(f'git identity {key} exit={result.returncode}')
            continue
        identity[key] = result.stdout.strip()
    expected_git_root = ROOT.parents[4].resolve()
    if identity.get('repository_root') and Path(identity['repository_root']).resolve() != expected_git_root:
        issues.append('checkout is not the authorized repository root')
    if identity.get('branch') != EXPECTED_ARENA_BRANCH:
        issues.append('checkout is not on the authorized Arena branch')
    if not identity.get('commit') or not identity.get('tree'):
        issues.append('committed executable identity is incomplete')
    if identity.get('tracked_status'):
        issues.append('tracked worktree is not clean at strict execution')
    try:
        executable = Path(sys.executable).resolve(strict=True)
        identity['executable'] = str(executable)
        identity['executable_sha256'] = executable_sha256(executable)
        expected_executable = EXPECTED_RUNTIME_EXECUTABLE.resolve(strict=True)
        identity['expected_executable'] = str(expected_executable)
        identity['expected_executable_sha256'] = EXPECTED_RUNTIME_EXECUTABLE_SHA256
        identity['python_version'] = list(sys.version_info[:3])
        identity['prefix'] = str(Path(sys.prefix).resolve())
        identity['base_prefix'] = str(Path(sys.base_prefix).resolve())
        if executable != expected_executable:
            issues.append('audit process is not running the authorized A1 CPython executable')
        if identity['executable_sha256'] != EXPECTED_RUNTIME_EXECUTABLE_SHA256:
            issues.append('audit process CPython executable digest differs from the authorized A1 runtime')
        if tuple(sys.version_info[:3]) != (3, 12, 12):
            issues.append('audit process Python version is not the authorized CPython 3.12.12')
        if Path(sys.prefix).resolve() != (EXPECTED_RUNTIME_ROOT / 'venv').resolve(strict=True):
            issues.append('audit process virtualenv prefix differs from the authorized A1 venv')
        if Path(sys.base_prefix).resolve() != (EXPECTED_RUNTIME_ROOT / 'python312').resolve(strict=True):
            issues.append('audit process base prefix differs from the authorized A1 CPython install')
    except (OSError, RuntimeError) as exc:
        issues.append(f'Python executable identity unavailable: {type(exc).__name__}')
    print('STRICT_EXECUTION_IDENTITY=' + json.dumps(identity, sort_keys=True), flush=True)
    return identity, issues


def strict_safety_preflight(*, allow_active_audit_temp=False):
    """Check A1 roots, dedicated scratch containment and owner/default DB state."""
    issues = []
    raw_root = os.environ.get('AGRISENCE_RUNTIME_ROOT')
    if not raw_root:
        issues.append('AGRISENCE_RUNTIME_ROOT is required')
        raw_root = str(EXPECTED_RUNTIME_ROOT)
    root = Path(raw_root)
    if not root.is_absolute() or root.is_symlink():
        issues.append('runtime root must be an absolute non-symlink path')
    try:
        resolved_root = root.resolve(strict=True)
        if resolved_root != EXPECTED_RUNTIME_ROOT:
            issues.append('runtime root differs from the authorized A1 root')
        root_info = resolved_root.stat()
        if (not stat.S_ISDIR(root_info.st_mode) or root_info.st_uid != os.getuid() or
                stat.S_IMODE(root_info.st_mode) & 0o077):
            issues.append('A1 runtime root is not a private owned directory')
    except OSError as exc:
        resolved_root = EXPECTED_RUNTIME_ROOT
        issues.append(f'A1 runtime root unavailable: {type(exc).__name__}')

    for variable in ('AGRISENSE_DB_PATH', 'AGRISENCE_DB_PATH'):
        if variable in os.environ:
            issues.append(f'parent process must not set {variable}')

    private_paths = {
        'TMPDIR': os.environ.get('TMPDIR'),
        'HOME': os.environ.get('HOME'),
        'XDG_CACHE_HOME': os.environ.get('XDG_CACHE_HOME'),
        'TORCHINDUCTOR_CACHE_DIR': os.environ.get('TORCHINDUCTOR_CACHE_DIR'),
        'TRITON_CACHE_DIR': os.environ.get('TRITON_CACHE_DIR'),
    }
    build_tools = os.environ.get('AGRISENCE_BUILD_TOOLS')
    if not build_tools:
        issues.append('AGRISENCE_BUILD_TOOLS is required')
    else:
        private_paths['AGRISENCE_BUILD_TOOLS'] = build_tools
    for label, raw_path in private_paths.items():
        if not raw_path:
            issues.append(f'{label} is required')
            continue
        path = Path(raw_path)
        if not path.is_absolute() or path.is_symlink():
            issues.append(f'{label} must be absolute and not a symlink')
            continue
        try:
            resolved = path.resolve(strict=True)
            dedicated_tmp = False
            if label == 'TMPDIR':
                tmp_parent = Path('/tmp')
                if tmp_parent.is_symlink():
                    issues.append('/tmp must not be a symlink')
                try:
                    tmp_parent = tmp_parent.resolve(strict=True)
                    tmp_info = tmp_parent.stat()
                    if (not stat.S_ISDIR(tmp_info.st_mode) or
                            not tmp_info.st_mode & stat.S_ISVTX):
                        issues.append('/tmp is not a sticky directory')
                    dedicated_tmp = (
                        resolved.parent == tmp_parent and
                        resolved.name.startswith(AUDIT_TMPDIR_PREFIX))
                except OSError as exc:
                    issues.append(f'/tmp scratch parent unavailable: {type(exc).__name__}')
                if not resolved.is_relative_to(resolved_root) and not dedicated_tmp:
                    issues.append('TMPDIR must be under A1 or a dedicated direct child of /tmp')
                if dedicated_tmp:
                    entries = list(resolved.iterdir())
                    if not allow_active_audit_temp and entries:
                        issues.append('dedicated /tmp audit root is not empty before execution')
                    if allow_active_audit_temp:
                        if (len(entries) != 1 or entries[0].is_symlink() or
                                not entries[0].name.startswith('agrisence-r6-audit-')):
                            issues.append('dedicated /tmp audit root contains unexpected entries')
                        else:
                            child_info = entries[0].stat()
                            if (not stat.S_ISDIR(child_info.st_mode) or
                                    child_info.st_uid != os.getuid() or
                                    stat.S_IMODE(child_info.st_mode) & 0o077):
                                issues.append('active audit temp root is not a private owned directory')
            elif not resolved.is_relative_to(resolved_root):
                issues.append(f'{label} is outside the A1 runtime root')
            info = resolved.stat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
                issues.append(f'{label} is not an owned directory')
            if label != 'AGRISENCE_BUILD_TOOLS' and stat.S_IMODE(info.st_mode) & 0o077:
                issues.append(f'{label} is not private')
        except OSError as exc:
            issues.append(f'{label} unavailable: {type(exc).__name__}')

    data_directory = ROOT / 'data'
    if data_directory.is_symlink() or not data_directory.is_dir():
        issues.append('backend data directory is missing or a symlink; default DB containment is not established')
    else:
        try:
            if not data_directory.resolve(strict=True).is_relative_to(ROOT.resolve(strict=True)):
                issues.append('backend data directory resolves outside the authorized checkout')
        except OSError as exc:
            issues.append(f'backend data directory containment unavailable: {type(exc).__name__}')
    default_database = data_directory / 'agrisense_state.sqlite3'
    for path in (default_database, Path(str(default_database) + '-wal'),
                 Path(str(default_database) + '-shm'), Path(str(default_database) + '-journal')):
        if path.exists() or path.is_symlink():
            issues.append(f'owner/default database or sidecar exists; stop without opening it: {path}')
    for issue in issues:
        print('STRICT_SAFETY_PREFLIGHT_ISSUE=' + issue, flush=True)
    print('STRICT_SAFETY_PREFLIGHT=' + ('PASS' if not issues else 'FAIL'), flush=True)
    return issues


def _run_readonly_check(label, command, cwd=ROOT):
    """Run a read-only preflight and retain its literal command and output."""
    print(f'{label}_COMMAND=' + ' '.join(str(item) for item in command), flush=True)
    try:
        result = subprocess.run(command, cwd=cwd, env=os.environ.copy(), check=False,
                                capture_output=True, text=True)
    except OSError as exc:
        print(f'{label}_ERROR={type(exc).__name__}', flush=True)
        return 127, [f'command unavailable: {type(exc).__name__}']
    for line in (result.stdout + result.stderr).splitlines():
        print(f'{label}_OUTPUT={line}', flush=True)
    print(f'{label}_EXIT={result.returncode}', flush=True)
    return result.returncode, ([] if result.returncode == 0 else
                               [f'command exit={result.returncode}'])


def audit_artifact_destinations(identity):
    """Require pre-created private A1 destinations; never overwrite prior evidence."""
    issues = []
    raw = os.environ.get(AUDIT_ARTIFACT_DIR_ENV)
    if not raw:
        return None, {}, [f'{AUDIT_ARTIFACT_DIR_ENV} is required to retain JUnit and DB attestation']
    directory = Path(raw)
    if not directory.is_absolute() or directory.is_symlink():
        return None, {}, [f'{AUDIT_ARTIFACT_DIR_ENV} must be absolute and not a symlink']
    try:
        directory = directory.resolve(strict=True)
        if not directory.is_relative_to(EXPECTED_RUNTIME_ROOT):
            issues.append('audit evidence directory is outside the A1 runtime root')
        info = directory.stat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or
                stat.S_IMODE(info.st_mode) & 0o077):
            issues.append('audit evidence directory is not private and owned')
    except OSError as exc:
        return None, {}, [f'audit evidence directory unavailable: {type(exc).__name__}']
    suffix = str(identity.get('commit', 'unknown'))[:12]
    destinations = {
        'junit': directory / f'strict-audit-{suffix}-proof.xml',
        'database_attestation': directory / f'strict-audit-{suffix}-database-attestation.json',
    }
    for path in destinations.values():
        if path.exists() or path.is_symlink():
            issues.append(f'audit artifact destination already exists; preserve it: {path}')
    return directory, destinations, issues


def persist_audit_artifacts(sources, destinations):
    """Copy only the required text report/JUnit out of the temporary isolation root."""
    issues = []
    for key, source in sources.items():
        destination = destinations.get(key)
        if destination is None:
            issues.append(f'{key}: evidence destination missing')
            continue
        try:
            if not source.is_file() or source.is_symlink():
                issues.append(f'{key}: source artifact missing or unsafe')
                continue
            fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                with source.open('rb') as input_stream, os.fdopen(fd, 'wb') as output_stream:
                    shutil.copyfileobj(input_stream, output_stream)
                    output_stream.flush()
                    os.fsync(output_stream.fileno())
            except BaseException:
                try:
                    os.close(fd)
                except OSError:
                    pass
                raise
            digest = hashlib.sha256(destination.read_bytes()).hexdigest()
            print(f'AUDIT_ARTIFACT_{key.upper()}={destination} SHA256={digest}', flush=True)
        except OSError as exc:
            issues.append(f'{key}: artifact persistence failed ({type(exc).__name__})')
    return issues


def main():
    identity, execution_issues = committed_execution_identity()
    safety_issues = strict_safety_preflight()
    if execution_issues or safety_issues:
        for issue in execution_issues:
            print('EXECUTION_IDENTITY_ISSUE=' + issue, flush=True)
        return 2

    artifact_directory, artifact_destinations, artifact_issues = audit_artifact_destinations(identity)
    if artifact_issues:
        for issue in artifact_issues:
            print('AUDIT_ARTIFACT_PREFLIGHT_ISSUE=' + issue, flush=True)
        return 2

    runtime_code, runtime_issues = _run_readonly_check(
        'RUNTIME_PREFLIGHT', ['bash', str(ROOT / 'scripts/f02_b3_2_runtime/runtime.sh'), '--preflight'])
    if runtime_code != 0:
        for issue in runtime_issues:
            print('RUNTIME_PREFLIGHT_ISSUE=' + issue, flush=True)
        return 2
    generator_code, generator_issues = _run_readonly_check(
        'CANONICAL_GENERATOR_CHECK',
        [sys.executable, str(ROOT / 'scripts/generate_f02_b3_2_partial_matrix.py'), '--check'])
    print('CANONICAL_GENERATOR_STATUS=' + ('PASS' if generator_code == 0 else 'FAIL'), flush=True)
    print('STRICT_PRETEST_GATES=PASS', flush=True)

    try:
        condition_bytes = G01_G02_CONDITION_MANIFEST.read_bytes()
        condition_manifest = json.loads(condition_bytes.decode('utf-8'))
        condition_sha256 = hashlib.sha256(condition_bytes).hexdigest()
    except (OSError, UnicodeError, ValueError, TypeError) as exc:
        condition_manifest, condition_sha256 = None, ''
        print('G01_G02_CONDITION_MANIFEST_READ_ISSUE=' + type(exc).__name__, flush=True)
    try:
        source_inventory_bytes = G01_G02_SOURCE_INVENTORY.read_bytes()
        source_inventory = json.loads(source_inventory_bytes.decode('utf-8'))
        source_inventory_sha256 = hashlib.sha256(source_inventory_bytes).hexdigest()
    except (OSError, UnicodeError, ValueError, TypeError) as exc:
        source_inventory, source_inventory_sha256 = None, ''
        print('G01_G02_SOURCE_INVENTORY_READ_ISSUE=' + type(exc).__name__, flush=True)

    try:
        matrix = json.loads(MATRIX.read_text(encoding='utf-8'))
        issues = ledger_issues(matrix)
    except (OSError, ValueError, TypeError) as exc:
        print(f'MATRIX=FAIL ({type(exc).__name__})')
        return 1
    print('HISTORICAL_S3_ROWS=', len(matrix.get('s3_contract_coverage', [])), flush=True)
    rows = matrix.get('s3_contract_coverage', [])
    generic = sum(str(row.get('validation', '')).startswith('legacy input follows ') or
                  str(row.get('missing_behavior', '')).startswith('existing ')
                  for row in rows if isinstance(row, dict))
    no_family = sum(not row.get('contract_family') for row in rows if isinstance(row, dict))
    print('S3_GENERIC_SUPPORTED_CONTRACT_ROWS=', generic, flush=True)
    print('ROWS_WITHOUT_EXPLICIT_FAMILY=', no_family, flush=True)
    print('S3_UNMAPPED_SUPPORTED_FAMILIES=UNESTABLISHED', flush=True)
    print('S3_AMBIGUOUS_SUPPORTED_MAPPINGS=UNESTABLISHED', flush=True)
    print('DESCRIPTIVE_LEDGER_ISSUES=', len(issues), flush=True)
    for issue in issues:
        print('LEDGER_ISSUE=', issue, flush=True)
    isolation_issues = []
    with tempfile.TemporaryDirectory(prefix='agrisence-r6-audit-') as directory:
        isolation_root = Path(directory).resolve()
        os.chmod(isolation_root, 0o700)
        env, assigned_database, isolation_report, pytest_tmpdir = prepare_isolated_environment(isolation_root)
        xml = isolation_root / 'proof.xml'
        cmd = [
            sys.executable, '-m', 'pytest', '-q', '-p', 'pytest_db_isolation',
            '-o', 'xfail_strict=true',
            '--basetemp', str(pytest_tmpdir / 'basetemp'),
            *PROOF_TESTS, *EXTRA_PROOF_TESTS, '--tb=short', '--junitxml=' + str(xml),
        ]
        print('INDEPENDENT_BOUNDED_TEST_DB=', env['AGRISENSE_DB_PATH'], flush=True)
        print('INDEPENDENT_BOUNDED_TEST_MISSPELLED_ENV_PRESENT=', 'AGRISENCE_DB_PATH' in env, flush=True)
        print('INDEPENDENT_BOUNDED_TEST_COMMAND=', ' '.join(cmd), flush=True)
        try:
            code = subprocess.run(cmd, cwd=ROOT, env=env, check=False).returncode
        except OSError as exc:
            print('INDEPENDENT_BOUNDED_TEST_ERROR=', type(exc).__name__, flush=True)
            code = 1
        try:
            child_isolation = json.loads(isolation_report.read_text(encoding='utf-8'))
        except (OSError, ValueError, TypeError) as exc:
            child_isolation = None
            isolation_issues.append(f'child database isolation report missing or invalid: {type(exc).__name__}')
        if child_isolation is not None:
            isolation_issues.extend(
                validate_report(
                    child_isolation,
                    assigned_database,
                    isolation_root,
                    expected_parent_pid=os.getpid(),
                    expected_executable=sys.executable,
                    expected_executable_sha256=executable_sha256(sys.executable),
                    expected_uid=os.getuid(),
                )
            )
            print('ACTUAL_CHILD_PROCESS_DATABASE_ISOLATION_REPORT=', json.dumps(child_isolation, sort_keys=True), flush=True)
        for issue in isolation_issues:
            print('DATABASE_ISOLATION_ISSUE=', issue, flush=True)
        print('ACTUAL_CHILD_PROCESS_DATABASE_ISOLATION=' + ('PASS' if not isolation_issues else 'FAIL'), flush=True)
        manifest_issues = proof_report(xml, PROOF_MANIFEST)
        g01_proof_issues = r10_consumer_group_issues(
            xml, G01_PROOF_GROUPS, required=tuple(G01_PROOF_GROUPS))
        g02_proof_issues = r10_consumer_group_issues(
            xml, G02_PROOF_GROUPS, required=tuple(G02_PROOF_GROUPS))
        proof_issues = (
            isolation_issues + manifest_issues + g01_proof_issues +
            proof_group_issues(xml, R9_PROOF_GROUPS, (
                'simulation_alias_disposition', 'greenhouse_alias_accounting',
                'five_evidence_classes_and_carriers', 'nine_actual_entry_representatives')) +
            g02_proof_issues +
            r10_consumer_group_issues(xml, R10_CONSUMER_GROUPS) +
            r10_consumer_group_issues(
                xml, {'database_isolation': R11_CONSUMER_GROUPS['database_isolation']},
                required=('database_isolation',)) +
            r10_consumer_group_issues(xml, R11_CONSUMER_GROUPS,
                                      required=R11_REQUIRED_PROOF_GROUPS))
        g01_subproof_passed = not (issues or isolation_issues or manifest_issues or
                                   g01_proof_issues or code != 0)
        g02_subproof_passed = not (issues or isolation_issues or manifest_issues or
                                   g02_proof_issues or code != 0)
        package_a_issues = package_a_numerical_issues(xml, code, isolation_issues, manifest_issues)
        proof_issues.extend(f'Package-A conditional closure: {issue}' for issue in package_a_issues)
        artifact_issues = persist_audit_artifacts(
            {'junit': xml, 'database_attestation': isolation_report}, artifact_destinations)
        proof_issues.extend(f'audit evidence persistence: {issue}' for issue in artifact_issues)
        for issue in artifact_issues:
            print('AUDIT_ARTIFACT_ISSUE=' + issue, flush=True)
        for issue in proof_issues:
            print('PROOF_ISSUE=', issue, flush=True)
        post_safety_issues = strict_safety_preflight(allow_active_audit_temp=True)
        for issue in post_safety_issues:
            print('POST_TEST_SAFETY_ISSUE=' + issue, flush=True)
    package_a_proven = not package_a_issues
    global_gate_issues = g01_g02_global_gate_issues(
        condition_manifest, condition_sha256, source_inventory, source_inventory_sha256,
        code, proof_issues, g01_proof_issues, g02_proof_issues,
        isolation_issues, generator_issues,
        execution_issues + post_safety_issues + artifact_issues)
    print('G01_G02_GLOBAL_GATE=' + ('PASS' if not global_gate_issues else 'FAIL'), flush=True)
    for issue in global_gate_issues:
        print('G01_G02_GLOBAL_GATE_ISSUE=' + issue, flush=True)
    print('INDEPENDENT_BOUNDED_TEST_EXIT=', code, flush=True)
    print('PROOF_COLLECTION_AND_STATUS=' + ('FAIL' if proof_issues else 'PASS'), flush=True)
    print('PACKAGE_A_NUMERICAL_CLOSURE=' + ('PASS_FINITE_BOUND' if package_a_proven else 'OPEN'), flush=True)
    for parent in PACKAGE_A_EXPECTED_PARENT_IDS:
        print(f'PACKAGE_A_PARENT={parent} ' + ('PASS' if package_a_proven else 'FAIL_OR_UNAVAILABLE'), flush=True)
    for subcondition in PACKAGE_A_EXPECTED_SUBCONDITION_IDS:
        print(f'PACKAGE_A_NUMERICAL_SUBCONDITION={subcondition} ' + ('PASS' if package_a_proven else 'FAIL_OR_UNAVAILABLE'), flush=True)
    for group in PACKAGE_A_EXPECTED_AUXILIARY_IDS:
        print(f'PACKAGE_A_AUXILIARY={group} ' + ('PASS' if package_a_proven else 'FAIL_OR_UNAVAILABLE'), flush=True)
    print('R18_SUMMATION_POSITIVE_CONTROL=' + ('PASS' if package_a_proven else 'FAIL_OR_UNAVAILABLE'), flush=True)
    print('R18_AGGREGATE_OVERFLOW_DEFENSE=' + ('PASS' if package_a_proven else 'FAIL_OR_UNAVAILABLE'), flush=True)
    print('PACKAGE_A_AUDIT_NEGATIVE_CONTROLS=' + ('PASS' if package_a_proven else 'FAIL_OR_UNAVAILABLE'), flush=True)
    for group in R9_PROOF_GROUPS:
        print(f'R9_BOUNDED_PROOF_GROUP={group} ' + ('PASS_BOUNDED_ONLY' if not proof_issues and code == 0 else 'FAIL_OR_UNAVAILABLE'), flush=True)
    print('G01_SEMANTICS_AND_CARRIER_SUBPROOFS=' +
          ('PASS_BOUNDED_ONLY' if g01_subproof_passed else 'FAIL_OR_UNAVAILABLE'), flush=True)
    for group in G01_PROOF_GROUPS:
        print(f'G01_SEMANTICS_PROOF_GROUP={group} ' +
              ('PASS_BOUNDED_ONLY' if g01_subproof_passed else 'FAIL_OR_UNAVAILABLE'), flush=True)
    print('G02_STATIC_DYNAMIC_MAPPING_SUBPROOFS=' +
          ('PASS_BOUNDED_ONLY' if g02_subproof_passed else 'FAIL_OR_UNAVAILABLE'), flush=True)
    for group in G02_PROOF_GROUPS:
        print(f'G02_MAPPING_PROOF_GROUP={group} ' +
              ('PASS_BOUNDED_ONLY' if g02_subproof_passed else 'FAIL_OR_UNAVAILABLE'), flush=True)
    for consumer in ('pump_policy', 'water_source'):
        status = 'ESTABLISHED_PENDING_INDEPENDENT_REVIEW' if not issues and not proof_issues and code == 0 else 'FAIL_OR_UNAVAILABLE'
        print(f'R10_CONSUMER_ACCEPTANCE={consumer} {status}', flush=True)
    print('R11_SCOPE_PROOF=' + ('PASS_BOUNDED_ONLY' if not proof_issues and code == 0 else 'FAIL_OR_UNAVAILABLE'), flush=True)
    print('C01_WORKFLOW_DOSE_FEEDBACK=' + ('PASS_BOUNDED_ONLY' if not proof_issues and code == 0 else 'FAIL_OR_UNAVAILABLE'), flush=True)
    print('D01_GREENHOUSE_WATER_AND_STATE=' + ('PASS_BOUNDED_ONLY' if not proof_issues and code == 0 else 'FAIL_OR_UNAVAILABLE'), flush=True)
    print('D02_PUMP_CREATE_RUN_LIMIT=' + ('PASS_BOUNDED_ONLY' if not proof_issues and code == 0 else 'FAIL_OR_UNAVAILABLE'), flush=True)
    print('D03_PUMP_TRANSITION_DELIVERED_VOLUME=' + ('PASS_BOUNDED_ONLY' if not proof_issues and code == 0 else 'FAIL_OR_UNAVAILABLE'), flush=True)
    print('D04_VENT_CONTROLLER_HYSTERESIS=' + ('PASS_BOUNDED_ONLY' if not proof_issues and code == 0 else 'FAIL_OR_UNAVAILABLE'), flush=True)
    print('D05_VENT_LIFECYCLE_OVERRIDE_DURATION=' + ('PASS_BOUNDED_ONLY' if not proof_issues and code == 0 else 'FAIL_OR_UNAVAILABLE'), flush=True)
    for consumer, nodes in CONSUMER_PROOF_NODES.items():
        status = 'PASS_BOUNDED_ONLY' if not proof_issues and code == 0 else 'FAIL_OR_UNAVAILABLE'
        print(f'CONSUMER_BOUNDED_PROOF={consumer} {status} nodes={",".join(nodes)}', flush=True)
    bounded_proven = proven_obligations(issues, code, proof_issues)
    conditional_global_proven = G01_G02_GLOBAL_IDS if not global_gate_issues else ()
    proven = bounded_proven + conditional_global_proven
    numerical_proven = not issues and not proof_issues and code == 0
    print('R14_BINARY_BOUNDARY_PROOF=' + ('PASS_BOUNDED_PENDING_REVIEW' if numerical_proven else 'FAIL_OR_UNAVAILABLE'), flush=True)
    unresolved = unresolved_obligations(proven, numerical_proven, package_a_proven)
    for item in bounded_proven:
        print('ESTABLISHED_BOUNDED=', item, flush=True)
    for item in conditional_global_proven:
        print('ESTABLISHED_GLOBAL_CONDITIONAL=', item, flush=True)
    for item in unresolved:
        print('UNESTABLISHED=', item, flush=True)
    complete = completion_status(issues + proof_issues + global_gate_issues, code, unresolved)
    print('STRICT_COMPLETION=' + ('PASS' if complete else 'FAIL'), flush=True)
    return 0 if complete else 1


if __name__ == '__main__':
    raise SystemExit(main())
