"""Directive 10 individually named negative and causal enforcement controls.

All fixtures are disposable synthetic data. These tests do not access external
systems, production databases, services, native runtimes, or physical devices.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[3]
REPO_ROOT = PROJECT.parents[4]
DOCS = PROJECT / "docs/M3/parallel/P8-release-preparation"
SCRIPTS = PROJECT / "scripts/parallel/p8_release_preparation"
sys.path.insert(0, str(SCRIPTS))
from validate_inventory import InventoryError, check_relative_path, validate_inventory
from release_artifact_verifier import ArtifactVerificationError, verify_release_candidate

REPO_NAME = "abdelrahmanmohamedhafez7-droid/Agrisence"
REPO_ID = 1465939392


def load_inventory():
    return json.loads((DOCS / "SOURCE_INVENTORY.json").read_text(encoding="utf-8"))


def reject_inventory(change):
    data = copy.deepcopy(load_inventory())
    change(data)
    with unittest.TestCase().assertRaises(InventoryError):
        validate_inventory(data, REPO_ROOT, expected_repository_name=REPO_NAME,
                           expected_repository_id=REPO_ID, verify_git=False)


def record(path: str, body: bytes, *, evidence=False, evidence_id="q-1"):
    row = {"path": path, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
           "mode": "0644", "type": "regular-file"}
    if evidence:
        row.update({"evidence_id": evidence_id, "classification": "SYNTHETIC_FIXTURE_RESULT"})
    return row


def release_fixture(root: Path):
    payloads = {"contracts/c.json": b"contract", "registry/r.json": b"registry", "evidence/q.json": b"synthetic"}
    rows = []
    for name, body in payloads.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        rows.append(record(name, body, evidence=name.startswith("evidence/")))
    artifacts, evidence = rows[:2], rows[2:]
    identity = {"schema_version": 2, "release_id": "synthetic-d10", "release_version": "0.1.0-synthetic",
        "repository": {"name": "fixture/repository", "id": 1},
        "executable": {"commit": "a" * 40, "tree": "b" * 40},
        "contract_sha256": artifacts[0]["sha256"], "registry_sha256": artifacts[1]["sha256"],
        "required_artifacts": artifacts, "required_qualification_evidence": evidence}
    manifest = {"schema_version": 2, "release_id": identity["release_id"],
        "release_version": identity["release_version"], "repository": identity["repository"],
        "executable": identity["executable"], "contract_sha256": identity["contract_sha256"],
        "registry_sha256": identity["registry_sha256"], "artifacts": artifacts,
        "qualification_evidence": evidence}
    (root / "release-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return identity


class Directive10NegativeControls(unittest.TestCase):
    """Fifteen independent malformed/unsafe cases, with stable test identities."""
    def test_NC01_absolute_path_rejected(self):
        with self.assertRaises(ValueError): check_relative_path("/etc/passwd")
    def test_NC02_parent_traversal_rejected(self):
        with self.assertRaises(ValueError): check_relative_path("docs/../secrets")
    def test_NC03_backslash_path_rejected(self):
        with self.assertRaises(ValueError): check_relative_path("docs\\secret")
    def test_NC04_protected_service_path_rejected(self):
        with self.assertRaises(ValueError): check_relative_path("services/auth.py")
    def test_NC05_wrong_trusted_repository_name_rejected(self):
        reject_inventory(lambda d: d["repository"].update(name="attacker/repo"))
    def test_NC06_wrong_trusted_repository_id_rejected(self):
        reject_inventory(lambda d: d["repository"].update(repository_id=1))
    def test_NC07_noncanonical_namespace_allowlist_rejected(self):
        reject_inventory(lambda d: d["allowed_paths"].append("services/"))
    def test_NC08_duplicate_test_record_id_rejected(self):
        reject_inventory(lambda d: d["test_inventory"].append(copy.deepcopy(d["test_inventory"][0])))
    def test_NC09_malformed_test_node_identifier_rejected(self):
        reject_inventory(lambda d: d["test_inventory"][0].update(node_id="../escape"))
    def test_NC10_unknown_test_state_rejected(self):
        reject_inventory(lambda d: d["test_inventory"][0].update(status="PASS"))
    def test_NC11_exclusion_cannot_be_marked_passed(self):
        reject_inventory(lambda d: d["test_exclusions"][0].update(status="EXECUTED"))
    def test_NC12_missing_test_exclusion_population_rejected(self):
        reject_inventory(lambda d: d.update(test_exclusions=[]))
    def test_NC13_missing_M5_requirement_record_rejected(self):
        reject_inventory(lambda d: d.update(requirement_records=d["requirement_records"][:-1]))
    def test_NC14_invalid_proposed_write_path_rejected(self):
        reject_inventory(lambda d: d["proposed_write_paths"].append("api/unauthorized.py"))
    def test_NC15_empty_test_scope_rejected(self):
        reject_inventory(lambda d: d["test_inventory"][0].update(scope=""))


class Directive10CausalControls(unittest.TestCase):
    """Three positive/counterfactual pairs prove enforcement causes rejection."""
    def test_CC01_source_identity_mutation_is_causally_rejected(self):
        original = load_inventory()
        validate_inventory(original, REPO_ROOT, expected_repository_name=REPO_NAME,
                           expected_repository_id=REPO_ID, verify_git=True)
        altered = copy.deepcopy(original)
        altered["source_records"][0]["blob"] = "0" * 40
        with self.assertRaises(InventoryError):
            validate_inventory(altered, REPO_ROOT, expected_repository_name=REPO_NAME,
                               expected_repository_id=REPO_ID, verify_git=True)

    def test_CC02_duplicate_collected_node_is_causally_rejected(self):
        original = load_inventory()
        validate_inventory(original, REPO_ROOT, expected_repository_name=REPO_NAME,
                           expected_repository_id=REPO_ID, verify_git=False)
        altered = copy.deepcopy(original)
        altered["test_inventory"].append(copy.deepcopy(altered["test_inventory"][0]))
        with self.assertRaises(InventoryError):
            validate_inventory(altered, REPO_ROOT, expected_repository_name=REPO_NAME,
                               expected_repository_id=REPO_ID, verify_git=False)

    def test_CC03_artifact_byte_mutation_is_causally_rejected(self):
        with tempfile.TemporaryDirectory(prefix="p8-d10-causal-") as tmp:
            root = Path(tmp)
            identity = release_fixture(root)
            accepted = verify_release_candidate(root, trusted_expected_identity=identity)
            self.assertEqual(accepted["state"], "PASS")
            target = root / "contracts/c.json"
            target.write_bytes(target.read_bytes() + b"-mutated")
            with self.assertRaises(ArtifactVerificationError):
                verify_release_candidate(root, trusted_expected_identity=identity)

if __name__ == "__main__":
    unittest.main()
