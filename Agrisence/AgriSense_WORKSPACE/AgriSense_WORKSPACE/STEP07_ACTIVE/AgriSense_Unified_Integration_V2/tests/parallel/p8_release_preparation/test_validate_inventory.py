from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.parallel.p8_release_preparation.validate_inventory import (
    ALLOWED_PATH_PREFIXES,
    STATUSES,
    InventoryError,
    check_relative_path,
    validate_inventory,
)


def make_fixture() -> tuple[Path, dict]:
    temp = tempfile.TemporaryDirectory()
    repo = Path(temp.name)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "p8-test@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "P8 disposable test"], check=True)
    source = repo / "fixture.txt"
    source.write_text("immutable synthetic fixture\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "fixture.txt"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "synthetic fixture"], check=True)
    commit = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    tree = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD^{tree}"], text=True).strip()
    row = subprocess.check_output(["git", "-C", str(repo), "ls-tree", "HEAD", "--", "fixture.txt"], text=True).strip()
    mode, kind, blob, _ = row.replace("\t", " ").split()
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    inventory = {
        "schema_version": 1,
        "repository": {"name": "synthetic/P8", "repository_id": 1},
        "inventory_scope": "disposable negative-control fixture only",
        "allowed_paths": list(ALLOWED_PATH_PREFIXES),
        "protected_paths": ["iot/**", "services/**", "shared configuration/**"],
        "proposed_write_paths": ["docs/M3/parallel/P8-release-preparation/SYNTHETIC.md"],
        "status_vocabulary": sorted(STATUSES),
        "reference_bindings": [{"ref": "synthetic:fixture", "commit": commit, "status": "SOURCE_VERIFIED", "binding_basis": "disposable local Git fixture"}],
        "source_records": [{
            "id": "fixture-source", "source_ref": "synthetic:fixture", "commit": commit,
            "tree": tree, "path": "fixture.txt", "blob": blob, "mode": mode,
            "sha256": digest, "status": "SOURCE_VERIFIED", "claim": "fixture identity only",
        }],
        "execution_subjects": [{"id": "fixture-subject", "source_ref": "synthetic:fixture", "commit": commit, "tree": tree, "parents": [], "status": "SOURCE_VERIFIED", "subject_type": "synthetic", "claim": "fixture commit identity only"}],
        "assertions": [{"id": "fixture-assertion", "claim": "fixture source can be resolved", "status": "SOURCE_VERIFIED", "source_refs": ["fixture-source"]}],
        "requirement_records": [{
            "id": "FIXTURE-01", "name": "synthetic", "source_refs": ["fixture-source"],
            "current_scope": "test only", "existing_evidence": "synthetic Git object",
            "existing_evidence_status": "SOURCE_VERIFIED", "pending_evidence": "none",
            "intended_checkpoint": "test only", "integration_prerequisite": "none",
            "status": "SOURCE_VERIFIED",
        }],
        "test_inventory": [{"id": "fixture-test", "node_id": "test_fixture", "status": "COLLECTED", "scope": "synthetic"}],
        "test_exclusions": [{"scope": "production runtime", "reason": "synthetic fixture only", "status": "EXCLUDED"}],
    }
    inventory["_temporary_directory"] = temp
    return repo, inventory


class InventoryValidationTests(unittest.TestCase):
    def setUp(self):
        self.repo, self.inventory = make_fixture()
        self.addCleanup(self.inventory["_temporary_directory"].cleanup)
        self.inventory.pop("_temporary_directory")

    def validate(self, inventory=None, *, expected_repository_name="synthetic/P8", expected_repository_id=1):
        return validate_inventory(
            self.inventory if inventory is None else inventory,
            self.repo,
            expected_repository_name=expected_repository_name,
            expected_repository_id=expected_repository_id,
        )

    def test_valid_inventory_resolves_exact_immutable_source(self):
        counts = self.validate()
        self.assertEqual(counts, {"reference_bindings": 1, "source_records": 1, "execution_subjects": 1, "assertions": 1, "requirements": 1, "test_inventory": 1, "test_exclusions": 1})

    def test_missing_required_top_level_field_is_rejected(self):
        del self.inventory["requirement_records"]
        with self.assertRaisesRegex(InventoryError, "missing required fields"):
            self.validate()

    def test_wrong_execution_subject_tree_is_rejected(self):
        self.inventory["execution_subjects"][0]["tree"] = "0" * 40
        with self.assertRaisesRegex(InventoryError, "execution subject tree mismatch"):
            self.validate()

    def test_wrong_execution_subject_parent_is_rejected(self):
        self.inventory["execution_subjects"][0]["parents"] = ["0" * 40]
        with self.assertRaisesRegex(InventoryError, "execution subject parent mismatch"):
            self.validate()

    def test_missing_source_identity_field_is_rejected(self):
        del self.inventory["source_records"][0]["tree"]
        with self.assertRaisesRegex(InventoryError, "missing required fields"):
            self.validate()

    def test_wrong_source_ref_binding_is_rejected(self):
        self.inventory["source_records"][0]["source_ref"] = "synthetic:unbound"
        with self.assertRaisesRegex(InventoryError, "source ref is missing or bound to a different commit"):
            self.validate()

    def test_malformed_commit_or_hash_is_rejected(self):
        self.inventory["source_records"][0]["commit"] = "not-a-commit"
        with self.assertRaisesRegex(InventoryError, "malformed immutable commit"):
            self.validate()

    def test_wrong_blob_identity_is_rejected(self):
        self.inventory["source_records"][0]["blob"] = "0" * 40
        with self.assertRaisesRegex(InventoryError, "Git mode/blob identity mismatch"):
            self.validate()

    def test_wrong_sha256_is_rejected(self):
        self.inventory["source_records"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(InventoryError, "source SHA256 mismatch"):
            self.validate()

    def test_wrong_tree_is_rejected(self):
        self.inventory["source_records"][0]["tree"] = "0" * 40
        with self.assertRaisesRegex(InventoryError, "tree mismatch"):
            self.validate()

    def test_missing_source_path_is_rejected(self):
        self.inventory["source_records"][0]["path"] = "not-present.txt"
        with self.assertRaisesRegex(InventoryError, "missing or ambiguous"):
            self.validate()

    def test_unknown_status_is_rejected(self):
        self.inventory["assertions"][0]["status"] = "PASS"
        with self.assertRaisesRegex(InventoryError, "invalid assertion status"):
            self.validate()

    def test_unknown_assertion_reference_is_rejected(self):
        self.inventory["assertions"][0]["source_refs"] = ["unlisted"]
        with self.assertRaisesRegex(InventoryError, "missing or unknown source reference"):
            self.validate()

    def test_duplicate_source_id_is_rejected(self):
        self.inventory["source_records"].append(dict(self.inventory["source_records"][0]))
        with self.assertRaisesRegex(InventoryError, "duplicated"):
            self.validate()

    def test_protected_path_is_rejected(self):
        with self.assertRaisesRegex(InventoryError, "protected path rejected"):
            check_relative_path("services/persistence.py")

    def test_path_traversal_is_rejected(self):
        with self.assertRaisesRegex(InventoryError, "traversal"):
            check_relative_path("docs/M3/parallel/P8-release-preparation/../../services/x.py")

    def test_out_of_allowlist_path_is_rejected(self):
        with self.assertRaisesRegex(InventoryError, "outside exact P8 write allowlist"):
            check_relative_path("README.md")

    def test_write_manifest_cannot_be_silently_narrowed(self):
        self.inventory["allowed_paths"] = ["docs/M3/parallel/P8-release-preparation/"]
        with self.assertRaisesRegex(InventoryError, "exact P8 namespace allowlist"):
            self.validate()

    def test_unknown_test_state_is_rejected(self):
        self.inventory["test_inventory"][0]["status"] = "PASS"
        with self.assertRaisesRegex(InventoryError, "invalid test inventory state"):
            self.validate()

    def test_duplicate_test_record_id_is_rejected(self):
        self.inventory["test_inventory"].append(dict(self.inventory["test_inventory"][0]))
        with self.assertRaisesRegex(InventoryError, "duplicate test record id"):
            self.validate()

    def test_duplicate_test_node_id_is_rejected(self):
        # R1-C01 reproduction: a different record id cannot mask a duplicate node.
        self.inventory["test_inventory"].append(
            dict(self.inventory["test_inventory"][0], id="different-id")
        )
        with self.assertRaisesRegex(InventoryError, "duplicate test node_id"):
            self.validate()

    def test_empty_test_node_id_is_rejected(self):
        self.inventory["test_inventory"][0]["node_id"] = ""
        with self.assertRaisesRegex(InventoryError, "malformed or empty test node_id"):
            self.validate()

    def test_malformed_test_node_id_is_rejected(self):
        self.inventory["test_inventory"][0]["node_id"] = "bad node id with spaces"
        with self.assertRaisesRegex(InventoryError, "malformed or empty test node_id"):
            self.validate()

    def test_wrong_trusted_repository_name_is_rejected(self):
        self.inventory["repository"]["name"] = "unrelated/repo"
        with self.assertRaisesRegex(InventoryError, "does not match trusted expected repository name"):
            self.validate()

    def test_wrong_trusted_repository_id_is_rejected(self):
        self.inventory["repository"]["repository_id"] = 2
        with self.assertRaisesRegex(InventoryError, "does not match trusted expected repository ID"):
            self.validate()

    def test_missing_trusted_repository_identity_is_rejected(self):
        with self.assertRaisesRegex(InventoryError, "trusted expected repository name is required"):
            validate_inventory(self.inventory, self.repo)
        with self.assertRaisesRegex(InventoryError, "trusted expected repository ID is required"):
            validate_inventory(self.inventory, self.repo, expected_repository_name="synthetic/P8")

    def test_test_exclusions_require_explicit_scope_and_reason(self):
        self.inventory["test_exclusions"] = [{"scope": "full regression", "reason": "", "status": "EXCLUDED"}]
        with self.assertRaisesRegex(InventoryError, "explicit EXCLUDED scope and reason required"):
            self.validate()

    def test_malformed_json_is_rejected_by_loader_boundary(self):
        import tempfile
        from scripts.parallel.p8_release_preparation.validate_inventory import load_inventory
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text('{"schema_version": 1,', encoding="utf-8")
            with self.assertRaisesRegex(InventoryError, "cannot parse inventory"):
                load_inventory(path)


if __name__ == "__main__":
    unittest.main()
