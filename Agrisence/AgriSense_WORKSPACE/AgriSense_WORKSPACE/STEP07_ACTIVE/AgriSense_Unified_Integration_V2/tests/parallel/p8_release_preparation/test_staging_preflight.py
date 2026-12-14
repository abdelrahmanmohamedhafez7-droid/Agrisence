from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "scripts/parallel/p8_release_preparation/staging_preflight.py"
spec = importlib.util.spec_from_file_location("p8_staging_preflight", SCRIPT)
preflight = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(preflight)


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

    def test_placeholder_secret_rejected_without_echoing_value(self):
        secret = "<OWNER_ISSUED_SECRET_NOT_FOR_GIT>"
        result = preflight.validate_configuration({"AGRISENCE_TRUSTED_ADAPTER_TOKEN": secret})
        self.assertEqual(result["state"], "FAIL")
        self.assertNotIn(secret, str(result))
        self.assertFalse(result["secret_values_emitted"])

    def test_nonplaceholder_secret_is_not_claimed_as_verified_credential(self):
        result = preflight.validate_configuration({"AGRISENCE_TRUSTED_ADAPTER_TOKEN": "synthetic-test-only-token"})
        self.assertEqual(result["state"], "PASS")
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
                self.assertEqual(preflight.validate_configuration(values)["state"], "FAIL")
                self.assertNotIn("do-not-echo", str(preflight.validate_configuration(values)))

    def test_db_path_must_be_absolute_and_outside_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inside = preflight.validate_configuration({"AGRISENSE_DB_PATH": str(root / "data.db")}, checkout=root)
            self.assertEqual(inside["state"], "FAIL")
            relative = preflight.validate_configuration({"AGRISENSE_DB_PATH": "data.db"})
            self.assertEqual(relative["state"], "FAIL")
            outside = preflight.validate_configuration({"AGRISENSE_DB_PATH": "/var/lib/agrisense/data.db"}, checkout=root)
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
        self.assertIn("CP02 did not pass any owner secret file", text)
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
