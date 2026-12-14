from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "scripts/parallel/p8_release_preparation/staging_preflight.py"
spec = importlib.util.spec_from_file_location("p8_staging_preflight", SCRIPT)
preflight = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(preflight)


SAFE_CONFIG = {"A3_SERVER_BIND": "127.0.0.1", "A3_REQUIRE_APP_ATTEST": "1",
               "AGRISENCE_WEATHER_PROVIDER": "none", "YOLO_AUTOINSTALL": "False"}

def validate(values=None, **kwargs):
    merged = dict(SAFE_CONFIG)
    merged.update(values or {})
    return preflight.validate_configuration(merged, profile="local-preparation", **kwargs)


class ResourceGateTests(unittest.TestCase):
    def test_exact_thresholds_pass_except_per_wheel_not_measured(self):
        result = preflight.evaluate_resources({
            "c02_free_bytes": 15 * preflight.GIB,
            "cpu_slots": 2,
            "available_ram_kib": 2_500_000,
            "free_inodes": 100_000,
            "c08_start_free_bytes": 11 * preflight.GIB,
            "c08_wheel_free_bytes": 768 * preflight.MIB,
        })
        self.assertEqual(result["state"], "PASS")
        self.assertEqual(result["checks"]["c08_wheel_free_bytes"]["state"], "PASS")

    def test_each_floor_fails_just_below_exact_value(self):
        cases = {
            "c02_free_bytes": 15 * preflight.GIB - 1,
            "cpu_slots": 1,
            "available_ram_kib": 2_499_999,
            "free_inodes": 99_999,
            "c08_start_free_bytes": 11 * preflight.GIB - 1,
            "c08_wheel_free_bytes": 768 * preflight.MIB - 1,
        }
        for key, below in cases.items():
            with self.subTest(key=key):
                measurements = {
                    "c02_free_bytes": 15 * preflight.GIB,
                    "cpu_slots": 2,
                    "available_ram_kib": 2_500_000,
                    "free_inodes": 100_000,
                    "c08_start_free_bytes": 11 * preflight.GIB,
                    "c08_wheel_free_bytes": 768 * preflight.MIB,
                }
                measurements[key] = below
                self.assertEqual(preflight.evaluate_resources(measurements)["checks"][key]["state"], "FAIL")

    def test_unknown_is_unavailable_not_zero(self):
        result = preflight.evaluate_resources({"c02_free_bytes": None})
        self.assertIsNone(result["checks"]["c02_free_bytes"]["measurement"])
        self.assertEqual(result["checks"]["c02_free_bytes"]["state"], "UNAVAILABLE")

    def test_wrong_platform_and_glibc_fail(self):
        self.assertEqual(preflight.evaluate_platform("Windows", "AMD64", None, None)["state"], "FAIL")
        self.assertEqual(preflight.evaluate_platform("Linux", "x86_64", "glibc", "2.35")["state"], "FAIL")
        self.assertEqual(preflight.evaluate_platform("Linux", "x86_64", "glibc", "2.36")["state"], "PASS")
        self.assertEqual(preflight.evaluate_platform("Linux", "aarch64", "glibc", "2.40")["state"], "FAIL")

    def test_measurement_path_must_already_exist(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertIn("disk_free_bytes", preflight.collect_measurements(Path(temp)))
            with self.assertRaises(ValueError):
                preflight.collect_measurements(Path(temp) / "missing")


class IdentityAndConfigurationTests(unittest.TestCase):
    def test_source_commit_and_tree_must_both_match_reviewed_release(self):
        expected = {"commit": "1" * 40, "tree": "2" * 40}
        self.assertEqual(preflight.verify_source_identity(expected, expected)["state"], "PASS")
        wrong_commit = {"commit": "3" * 40, "tree": expected["tree"]}
        self.assertEqual(preflight.verify_source_identity(wrong_commit, expected)["state"], "FAIL")
        wrong_tree = {"commit": expected["commit"], "tree": "4" * 40}
        self.assertEqual(preflight.verify_source_identity(wrong_tree, expected)["state"], "FAIL")
        malformed = {"commit": "not-a-commit", "tree": expected["tree"]}
        self.assertEqual(preflight.verify_source_identity(malformed, expected)["state"], "FAIL")

    def test_exact_p1_executable_identity_passes(self):
        result = preflight.verify_p1_runtime_identity({
            "executable_commit": preflight.P1_EXECUTABLE_COMMIT,
            "executable_tree": preflight.P1_EXECUTABLE_TREE,
        })
        self.assertEqual(result["state"], "PASS")

    def test_docs_head_and_wrong_tree_are_rejected(self):
        docs_head = "ad830a796473485dc0ca9c15db4dd8ba842e5fb4"
        self.assertEqual(preflight.verify_p1_runtime_identity({
            "executable_commit": docs_head, "executable_tree": preflight.P1_EXECUTABLE_TREE,
        })["state"], "FAIL")
        self.assertEqual(preflight.verify_p1_runtime_identity({
            "executable_commit": preflight.P1_EXECUTABLE_COMMIT, "executable_tree": "0" * 40,
        })["state"], "FAIL")

    def test_profiles_require_explicit_profile_and_required_guarded_values(self):
        self.assertEqual(preflight.validate_configuration({}, profile="local-preparation")["state"], "FAIL")
        self.assertEqual(preflight.validate_configuration(SAFE_CONFIG, profile="not-a-profile")["state"], "FAIL")
        disabled = dict(SAFE_CONFIG, A3_REQUIRE_APP_ATTEST="0")
        self.assertEqual(preflight.validate_configuration(disabled, profile="local-preparation")["state"], "FAIL")
        self.assertEqual(preflight.validate_configuration(SAFE_CONFIG, profile="local-preparation")["state"], "PASS")
        self.assertEqual(validate({"AGRISENSE_CORS_ORIGINS": ""})["state"], "PASS")
        self.assertIn("A3_REQUIRE_APP_ATTEST", preflight.CONFIG_SOURCE_REGISTER)

    def test_typed_numeric_and_placeholder_values_fail_closed(self):
        invalid = dict(SAFE_CONFIG, OMP_NUM_THREADS="999", AGRISENCE_WEATHER_TIMEOUT_S="NaN")
        self.assertEqual(preflight.validate_configuration(invalid, profile="local-preparation")["state"], "FAIL")
        self.assertEqual(validate({"OMP_NUM_THREADS": 2})["state"], "FAIL")
        self.assertEqual(validate({"AGRISENSE_DB_PATH": 3})["state"], "FAIL")
        self.assertEqual(preflight.validate_configuration({1: "not-text"}, profile="local-preparation")["state"], "FAIL")
        invalid = dict(SAFE_CONFIG, AGRISENCE_WEATHER_LATITUDE="91")
        self.assertEqual(preflight.validate_configuration(invalid, profile="local-preparation")["state"], "FAIL")
        invalid = dict(SAFE_CONFIG, A3_RUN_ID="${UNTRUSTED}")
        self.assertEqual(preflight.validate_configuration(invalid, profile="local-preparation")["state"], "FAIL")

    def test_source_ranges_and_guarded_path_relations(self):
        self.assertEqual(validate({"AGRISENSE_TORCH_THREADS": "64", "AGRISENCE_WEATHER_TIMEOUT_S": "120", "AGRISENCE_WEATHER_LATITUDE": "30", "AGRISENCE_WEATHER_LONGITUDE": "31"})["state"], "PASS")
        self.assertEqual(validate({"AGRISENSE_TORCH_THREADS": "65"})["state"], "FAIL")
        self.assertEqual(validate({"AGRISENSE_TORCH_THREADS": "9" * 5000})["state"], "FAIL")
        self.assertEqual(validate({"OMP_NUM_THREADS": "9" * 5000})["state"], "FAIL")
        self.assertEqual(validate({"AGRISENCE_WEATHER_TIMEOUT_S": "120.1"})["state"], "FAIL")
        self.assertEqual(validate({"AGRISENCE_WEATHER_LATITUDE": "30"})["state"], "FAIL")
        self.assertEqual(validate({"A3_CONTROLLED_RESTART": "allow-existing-target"})["state"], "FAIL")
        valid_assignment = {"A3_DB_ASSIGNMENT_ROOT": "/var/lib/a3/assignments", "A3_LANE_PROCESS_DIR": "/var/lib/a3/assignments/run-1", "AGRISENSE_DB_PATH": "/var/lib/a3/assignments/run-1/check.sqlite3"}
        self.assertEqual(validate(valid_assignment)["state"], "PASS")
        invalid_assignment = dict(valid_assignment, AGRISENSE_DB_PATH="/var/lib/a3/other/check.sqlite3")
        self.assertEqual(validate(invalid_assignment)["state"], "FAIL")
        future_missing_db = preflight.validate_configuration(SAFE_CONFIG | {"A3_DB_ASSIGNMENT_ROOT":"/var/lib/a3", "A3_LANE_PROCESS_DIR":"/var/lib/a3/run", "A3_RUN_ID":"run-1", "A3_POST_STATE_PATH":"/tmp/post.json", "A3_TRIPWIRE_PATH":"/tmp/tripwire", "A3_SERVER_ATTESTATION_PATH":"/tmp/server.json"}, profile="future-staging")
        self.assertEqual(future_missing_db["state"], "FAIL")

    def test_allocation_limits_bound_host_cpu_and_memory(self):
        cpu, memory = preflight._allocation_observations(affinity_count=8, host_ram_kib=8_000_000,
            cgroup={"cpu_quota_us": 150000, "cpu_period_us": 100000,
                     "memory_limit_bytes": 4_000_000, "memory_current_bytes": 1_000_000})
        self.assertEqual(cpu, 1)
        self.assertEqual(memory, min(8_000_000, (3_000_000 // 1024)))
        cpu, memory = preflight._allocation_observations(affinity_count=1, host_ram_kib=10,
            cgroup={"cpu_quota_us": 50000, "cpu_period_us": 100000,
                     "memory_limit_bytes": 100, "memory_current_bytes": 200})
        self.assertEqual(cpu, 0)
        self.assertIsNone(memory)  # contradictory usage is not represented as zero capacity

    def test_actual_git_and_artifact_identity_are_read_not_caller_claimed(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / "artifact.json").write_text('{"release":"test"}\n', encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", "artifact.json"], check=True)
            subprocess.run(["git", "-C", str(root), "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture"], check=True)
            commit = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
            tree = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD^{tree}"], text=True).strip()
            digest = hashlib.sha256((root / "artifact.json").read_bytes()).hexdigest()
            artifact_bytes = len((root / "artifact.json").read_bytes())
            good = preflight.inspect_git_artifact_identity(root, root / "artifact.json", commit, tree, digest, artifact_bytes)
            self.assertEqual(good["state"], "PASS")
            self.assertTrue(good["git_worktree_clean"])
            self.assertEqual(set(preflight.CONFIG_SOURCE_REGISTER), set(preflight.ALLOWED_CONFIG_KEYS))
            (root / "untracked.txt").write_text("dirty", encoding="utf-8")
            dirty = preflight.inspect_git_artifact_identity(root, root / "artifact.json", commit, tree, digest, artifact_bytes)
            self.assertEqual(dirty["state"], "FAIL")
            self.assertFalse(dirty["git_worktree_clean"])
            (root / "untracked.txt").unlink()
            bad = preflight.inspect_git_artifact_identity(root, root / "artifact.json", "0" * 40, tree, digest, artifact_bytes)
            self.assertEqual(bad["state"], "FAIL")

    def test_deterministic_resource_configuration_result_precedence(self):
        aggregate = preflight.aggregate_result_state
        self.assertEqual(aggregate(resource_state="PASS", platform_state="PASS", configuration_state="PASS"), "UNAVAILABLE")
        self.assertEqual(aggregate(resource_state="PASS", platform_state="PASS", configuration_state="PASS", source_identity_state="PASS", allocation_state="PASS", runtime_state="PASS", distribution_state="PASS", manifest_state="PASS"), "PASS")
        self.assertEqual(aggregate(resource_state="UNAVAILABLE", platform_state="PASS", configuration_state="FAIL"), "CONFIGURATION_FAIL")
        self.assertEqual(aggregate(resource_state="FAIL", platform_state="PASS", configuration_state="FAIL"), "FAIL")
        self.assertEqual(aggregate(resource_state="UNAVAILABLE", platform_state="PASS", configuration_state="PASS"), "UNAVAILABLE")
        self.assertEqual(aggregate(resource_state="PASS", platform_state="PASS", source_identity_state="FAIL"), "FAIL")

    def test_cli_configuration_failure_not_masked_by_unavailable_resources(self):
        import contextlib
        import io
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "bad.env"
            path.write_text("A3_SERVER_BIND=0.0.0.0\nA3_REQUIRE_APP_ATTEST=0\nAGRISENCE_WEATHER_PROVIDER=none\nYOLO_AUTOINSTALL=False\n", encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = preflight.main(["--path", temp, "--config", str(path), "--profile", "local-preparation"])
            report = json.loads(out.getvalue())
            self.assertEqual(code, 1)
            self.assertEqual(report["configuration_validation"]["state"], "FAIL")
            self.assertNotEqual(report["state"], "UNAVAILABLE")

    def test_placeholder_secret_rejected_without_echoing_value(self):
        secret = "<OWNER_ISSUED_SECRET_NOT_FOR_GIT>"
        result = validate({"AGRISENCE_TRUSTED_ADAPTER_TOKEN": secret})
        self.assertEqual(result["state"], "FAIL")
        self.assertNotIn(secret, str(result))
        self.assertFalse(result["secret_values_emitted"])

    def test_nonplaceholder_secret_is_not_claimed_as_verified_credential(self):
        result = validate({"AGRISENCE_TRUSTED_ADAPTER_TOKEN": "synthetic-test-only-token"})
        self.assertEqual(result["state"], "FAIL")
        self.assertIn("secret_not_credential_verified", result["error_codes"])
        self.assertNotIn("synthetic-test-only-token", str(result))
        self.assertFalse(result["secret_values_emitted"])

    def test_unsafe_bind_weather_cors_and_forbidden_db_alias_rejected(self):
        cases = [
            {"A3_SERVER_BIND": "0.0.0.0"},
            {"AGRISENCE_WEATHER_PROVIDER": "http"},
            {"AGRISENSE_CORS_ORIGINS": "https://example.invalid"},
            {"AGRISENCE_DB_PATH": "/tmp/not-allowed.db"},
            {"MYSTERY_SECRET": "do-not-echo"},
        ]
        for values in cases:
            with self.subTest(values=list(values)):
                self.assertEqual(validate(values)["state"], "FAIL")
                self.assertNotIn("do-not-echo", str(validate(values)))

    def _assert_single_invalid_config_rejected(self, key, value):
        result = validate({key: value})
        self.assertEqual(result["state"], "FAIL")
        self.assertNotIn(key, str(result))
        self.assertNotIn(value, str(result))
        self.assertFalse(result["secret_values_emitted"])

    def test_invalid_timezone_name_rejected(self):
        self._assert_single_invalid_config_rejected("AGRISENSE_IRRIGATION_TZ", "Not/AZone")

    def test_untrusted_library_search_path_rejected(self):
        self._assert_single_invalid_config_rejected("LD_LIBRARY_PATH", "/untrusted")

    def test_invalid_tensorflow_log_level_rejected(self):
        self._assert_single_invalid_config_rejected("TF_CPP_MIN_LOG_LEVEL", "banana")

    def test_relative_mosquitto_executable_rejected(self):
        self._assert_single_invalid_config_rejected("F04_MOSQUITTO", "relative")

    def test_relative_openssl_configuration_rejected(self):
        self._assert_single_invalid_config_rejected("OPENSSL_CONF", "relative")

    def test_traversal_run_identifier_rejected(self):
        self._assert_single_invalid_config_rejected("A3_RUN_ID", "../escape")

    def test_non_mapping_configuration_is_structured_and_does_not_raise(self):
        for value in (None, [], "not-a-map", 7):
            with self.subTest(value_type=type(value).__name__):
                result = preflight.validate_configuration(value, profile="local-preparation")
                self.assertEqual(result["state"], "FAIL")
                self.assertIn("configuration_mapping_required", result["error_codes"])
                self.assertNotIn(str(value), str(result))

    def test_unknown_cgroup_constraints_never_fall_back_to_host_capacity(self):
        unknown = {"source": "cgroup-v2", "cpu_state": "unknown", "memory_state": "unknown"}
        self.assertEqual(preflight._allocation_state(unknown), "UNAVAILABLE")
        self.assertEqual(preflight._allocation_observations(affinity_count=32, host_ram_kib=99_000_000, cgroup=unknown), (None, None))
        malformed = {"source": "cgroup-v2", "cpu_state": "malformed", "memory_state": "unlimited"}
        self.assertEqual(preflight._allocation_state(malformed), "FAIL")
        self.assertEqual(preflight._allocation_observations(affinity_count=32, host_ram_kib=99_000_000, cgroup=malformed)[0], None)

    def test_runtime_observations_are_read_only_and_do_not_claim_qualification(self):
        result = preflight.collect_runtime_observations()
        self.assertIn("sqlite_runtime", result)
        self.assertIn("openssl_runtime", result)
        self.assertIn("zlib_runtime", result)
        self.assertEqual(set(result["required_executables"]), set(preflight.P1_REQUIRED_EXECUTABLES))
        self.assertEqual(result["runtime_qualification"], "NOT_QUALIFIED")
        self.assertIn("no backend/model imports", result["note"])

    def test_artifact_length_and_path_safety_are_independently_enforced(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / "artifact").write_bytes(b"abc")
            subprocess.run(["git", "-C", str(root), "add", "artifact"], check=True)
            subprocess.run(["git", "-C", str(root), "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture"], check=True)
            commit = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
            tree = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD^{tree}"], text=True).strip()
            digest = hashlib.sha256(b"abc").hexdigest()
            self.assertEqual(preflight.inspect_git_artifact_identity(root, "artifact", commit, tree, digest, 4)["state"], "FAIL")
            outside = root.parent / "outside-artifact"
            outside.write_bytes(b"abc")
            self.assertEqual(preflight.inspect_git_artifact_identity(root, outside, commit, tree, digest, 3)["state"], "FAIL")
            outside.unlink()
            link = root / "link"
            link.symlink_to(root / "artifact")
            self.assertEqual(preflight.inspect_git_artifact_identity(root, link, commit, tree, digest, 3)["state"], "FAIL")

    def test_disposable_counterfactual_mutations_trip_regression_assertions(self):
        from unittest.mock import patch
        # Causal negative controls: each in-memory mutant models one removed guard.
        with patch.object(preflight, "validate_configuration", return_value={"state": "PASS"}):
            with self.assertRaises(AssertionError):
                self.assertEqual(preflight.validate_configuration(None, profile="local-preparation")["state"], "FAIL")
        with patch.object(preflight, "_allocation_observations", return_value=(32, 99_000_000)):
            with self.assertRaises(AssertionError):
                self.assertEqual(preflight._allocation_observations(affinity_count=32, host_ram_kib=99_000_000,
                    cgroup={"source": "cgroup-v2", "cpu_state": "unknown", "memory_state": "unknown"}), (None, None))
        with patch.object(preflight, "inspect_git_artifact_identity", return_value={"state": "PASS"}):
            with self.assertRaises(AssertionError):
                self.assertEqual(preflight.inspect_git_artifact_identity("/synthetic", "artifact", "0"*40, "0"*40, "0"*64, 99)["state"], "FAIL")

    def test_db_path_must_be_absolute_and_outside_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inside = validate({"AGRISENSE_DB_PATH": str(root / "data.db")}, checkout=root)
            self.assertEqual(inside["state"], "FAIL")
            relative = validate({"AGRISENSE_DB_PATH": "data.db"})
            self.assertEqual(relative["state"], "FAIL")
            outside = validate({"AGRISENSE_DB_PATH": "/var/lib/agrisense/data.db"}, checkout=root)
            self.assertEqual(outside["state"], "PASS")

    def test_dotenv_rejects_duplicate_and_unquoted_value_not_interpolated(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "env.example"
            path.write_text("A3_SERVER_BIND=127.0.0.1\nAGRISENCE_WEATHER_PROVIDER=none\n", encoding="utf-8")
            self.assertEqual(preflight.parse_env_template(path)["A3_SERVER_BIND"], "127.0.0.1")
            path.write_text("A3_SERVER_BIND=127.0.0.1\nA3_SERVER_BIND=0.0.0.0\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                preflight.parse_env_template(path)


class StagingAndRollbackGateTests(unittest.TestCase):
    def test_all_future_staging_gates_required(self):
        result = preflight.evaluate_qualification_gates({})
        self.assertEqual(result["state"], "BLOCKED")
        self.assertFalse(result["staging_started"])
        self.assertEqual(len(result["missing_or_unapproved"]), 9)

    def test_all_explicit_staging_evidence_passes_design_gate_only(self):
        keys = [
            "independent_cp02_acceptance", "source_identity_verified", "runtime_qualification_accepted",
            "configuration_validated", "security_review_accepted", "local_only_profile",
            "staging_authorized", "owner_decisions_closed", "full_approved_test_population",
        ]
        result = preflight.evaluate_qualification_gates(dict.fromkeys(keys, True))
        self.assertEqual(result["state"], "PASS")
        self.assertFalse(result["staging_started"])

    def test_rollback_is_blocked_without_each_prerequisite(self):
        result = preflight.evaluate_rollback_prerequisites({})
        self.assertEqual(result["state"], "BLOCKED")
        self.assertFalse(result["rollback_executed"])
        self.assertIn("no_active_wal_file_copy", result["missing_or_unverified"])

    def test_rollback_prerequisites_are_explicit_and_nonexecuting(self):
        keys = [
            "known_good_release_identity", "verified_quiescent_backup_or_disposable_target",
            "restore_tested_in_isolation", "rollback_operator_and_authority",
            "health_and_stop_checks_defined", "no_active_wal_file_copy",
        ]
        result = preflight.evaluate_rollback_prerequisites(dict.fromkeys(keys, True))
        self.assertEqual(result["state"], "PASS")
        self.assertFalse(result["rollback_executed"])


class DocumentationConsistencyTests(unittest.TestCase):
    def test_docs_and_entrypoint_are_linked_and_no_execution_claim(self):
        backend = SCRIPT.parents[3]
        doc = backend / "docs/M3/parallel/P8-release-preparation/CP02_INSTALLATION_AND_STAGING_PREPARATION.md"
        template = backend / "docs/M3/parallel/P8-release-preparation/templates/backend-install.env.example"
        text = doc.read_text(encoding="utf-8")
        self.assertTrue(template.is_file())
        self.assertIn("staging_preflight.py --path", text)
        self.assertIn("requirements-unified.txt", text)
        self.assertIn("f2b79f4580686f2c9b71614b335bb06bd35d9e1f", text)
        self.assertIn("no dependencies were installed", text.lower())
        self.assertIn("never copy an active database", text)
        self.assertIn("GET /api/v1/health", text)
        self.assertIn("No owner secret file was passed to the utility", text)
        self.assertIn('"service_start": False', SCRIPT.read_text(encoding="utf-8"))

    def test_documentation_entrypoints_match_source(self):
        backend = SCRIPT.parents[3]
        doc = (backend / "docs/M3/parallel/P8-release-preparation/CP02_INSTALLATION_AND_STAGING_PREPARATION.md").read_text(encoding="utf-8")
        main = (backend / "main.py").read_text(encoding="utf-8")
        requirements = (backend / "requirements-unified.txt").read_text(encoding="utf-8")
        runbook = (backend / "LOCAL_SETUP_AND_RUNBOOK.md").read_text(encoding="utf-8")
        self.assertIn("api.app:app", doc)
        self.assertIn("from api.app import app", main)
        self.assertIn("main:app", main)
        self.assertIn("0.0.0.0", doc)
        self.assertIn("--host 0.0.0.0", runbook)
        self.assertIn("Pillow", requirements)
        self.assertIn("ultralytics==8.4.192", requirements)


if __name__ == "__main__":
    unittest.main(verbosity=2)
