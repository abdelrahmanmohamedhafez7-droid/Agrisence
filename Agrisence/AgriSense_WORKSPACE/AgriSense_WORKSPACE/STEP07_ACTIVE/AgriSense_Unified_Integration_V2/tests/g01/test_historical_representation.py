"""GC-S13 §4(A) — representation declarations in the allocation manifest.

The allocation manifest schema stayed ``v1`` while the logical digest representation
changed underneath it, so a manifest cannot be trusted to mean the current algorithm.
New manifests declare their representation; a manifest that declares nothing is
resolved against the known historical representations; an unknown or lying declaration
fails closed. The genuine historical artifacts themselves are exercised end to end in
``docs/M3/central_integration/evidence/g01/s13-cp01/historical-artifacts/VERIFICATION.json``
because they contain real databases that must not be committed to the repository.
"""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

import pytest

import services.g01.storage_adoption as G
from services.g01 import allocation_backup
from services.g01 import backup_adapter

import tests.f04_test_support as S


@pytest.fixture()
def produced(tmp_path, monkeypatch):
    token = "s13-representation-token-0001"
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", token)
    root = Path(tempfile.mkdtemp(prefix="s13-representation-", dir=str(tmp_path)))
    root.chmod(0o700)
    shutil.copy2(G.build_representative_subject("moving")["db_path"],
                 root / "app_state.sqlite3")
    G.adopt_existing_allocation(root)
    from services.g01.identity import G01Authority
    authority = G01Authority(str(root / "authority.sqlite3"))
    authority.bootstrap_owner(username="owner", password="owner-strong-password",
                              authority_token="s13-representation-token-0001")
    S.provision_f02(root)
    backup = allocation_backup.backup_allocation(root)
    return {"root": root, "backup": backup,
            "manifest": Path(backup["backup_root"]) / "allocation-manifest.json"}


def _rewrite(manifest_path: Path, mutate) -> str:
    manifest = json.loads(manifest_path.read_text())
    mutate(manifest)
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True))
    import hashlib
    return hashlib.sha256(manifest_path.read_bytes()).hexdigest()


def test_a_new_manifest_declares_its_real_representation(produced):
    manifest = json.loads(produced["manifest"].read_text())
    assert manifest["digest_representation"] == backup_adapter.CANONICAL_REPRESENTATION
    restored = allocation_backup.restore_allocation_isolated(
        produced["backup"]["backup_root"],
        expected_manifest_sha256=produced["backup"]["manifest_sha256"])
    assert restored["digest_representation"] == backup_adapter.CANONICAL_REPRESENTATION
    assert restored["representation_provenance"] == "declared"


def test_an_absent_declaration_is_resolved_from_the_artifacts(produced):
    """A historical manifest (no declaration) is resolved, never assumed."""
    sha = _rewrite(produced["manifest"], lambda m: m.pop("digest_representation"))
    restored = allocation_backup.restore_allocation_isolated(
        produced["backup"]["backup_root"], expected_manifest_sha256=sha)
    assert restored["digest_representation"] == backup_adapter.CANONICAL_REPRESENTATION
    assert restored["representation_provenance"].startswith("resolved-from-artifacts")


def test_a_wrong_declaration_is_refused(produced):
    """Labelling a current digest as historical is exactly the mislabelling to refuse."""
    sha = _rewrite(produced["manifest"],
                   lambda m: m.__setitem__("digest_representation", "g01-canonical-v0"))
    with pytest.raises(allocation_backup.AllocationBackupRefused) as refused:
        allocation_backup.restore_allocation_isolated(
            produced["backup"]["backup_root"], expected_manifest_sha256=sha)
    assert "does not match its declared representation" in str(refused.value)


def test_an_unknown_declaration_fails_closed(produced):
    sha = _rewrite(produced["manifest"],
                   lambda m: m.__setitem__("digest_representation", "g01-canonical-v9"))
    with pytest.raises(allocation_backup.AllocationBackupRefused) as refused:
        allocation_backup.restore_allocation_isolated(
            produced["backup"]["backup_root"], expected_manifest_sha256=sha)
    assert "unknown digest representation" in str(refused.value)


def test_a_manifest_matching_no_known_representation_fails_closed(produced):
    def corrupt(manifest):
        manifest.pop("digest_representation")
        first = sorted(manifest["domains"])[0]
        manifest["domains"][first]["logical_digest"] = "0" * 64

    sha = _rewrite(produced["manifest"], corrupt)
    with pytest.raises(allocation_backup.AllocationBackupRefused) as refused:
        allocation_backup.restore_allocation_isolated(
            produced["backup"]["backup_root"], expected_manifest_sha256=sha)
    assert "unverifiable backup" in str(refused.value)


def test_historical_representations_are_distinct_for_the_same_state(produced):
    """v0 and v1 must not collide, otherwise resolution could never be unambiguous."""
    domain = Path(produced["backup"]["backup_root"]) / "app_state.sqlite3"
    digests = {name: backup_adapter.digest_for_path(domain, name)
               for name in ("g01-canonical-v0", "g01-canonical-v1",
                            backup_adapter.CANONICAL_REPRESENTATION)}
    assert len(set(digests.values())) == 3, digests
    with pytest.raises(backup_adapter.UnknownRepresentation):
        backup_adapter.digest_for_path(domain, "g01-canonical-v9")
