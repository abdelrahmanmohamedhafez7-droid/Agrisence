"""P6 CP01-CORRECTIVE — manifest tool tests (P6-R01).

Verifies the Git-tree-derived manifest tool rejects: missing files, unexpected
paths, duplicate paths, byte/sha mismatches, forbidden cache paths, and that a
generated manifest round-trips through verification.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[3]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from scripts.parallel.p6_camera_inference import p6_manifest_tool as MT  # noqa: E402

ROOT_REL = (
    "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
    "AgriSense_Unified_Integration_V2"
)
NAMESPACES = (
    f"{ROOT_REL}/docs/M3/parallel/P6-camera-inference",
    f"{ROOT_REL}/scripts/parallel/p6_camera_inference",
    f"{ROOT_REL}/tests/parallel/p6_camera_inference",
)


def _git(repo, *args):
    p = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return p.stdout


@pytest.fixture()
def tiny_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@e.com")
    _git(repo, "config", "user.name", "t")
    base = repo / ROOT_REL
    for ns in NAMESPACES:
        (repo / ns).mkdir(parents=True, exist_ok=True)
    (repo / NAMESPACES[0] / "STATUS.md").write_text("status\n", encoding="utf-8")
    (repo / NAMESPACES[0] / "HANDOFF_MANIFEST.json").write_text("{}\n", encoding="utf-8")
    (repo / NAMESPACES[1] / "mod.py").write_text("x = 1\n", encoding="utf-8")
    (repo / NAMESPACES[2] / "test_x.py").write_text("def test_ok(): pass\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "base")
    return repo


def test_manifest_generated_from_tree_excludes_manifest_and_caches(tiny_repo, tmp_path):
    out = tmp_path / "manifest.json"
    result = MT.generate(str(tiny_repo), "HEAD", ROOT_REL, str(out), "TEST")
    assert result["entry_count"] == 3  # STATUS, mod.py, test_x.py; manifest excluded
    doc = json.loads(out.read_text())
    paths = [e["path"] for e in doc["entries"]]
    assert not any("HANDOFF_MANIFEST" in p for p in paths)
    assert not any("__pycache__" in p for p in paths)
    report = MT.verify(str(tiny_repo), "HEAD", ROOT_REL, str(out))
    assert report["valid"] is True
    assert report["hash_match_count"] == 3


def test_manifest_ignores_untracked_pycache_on_disk(tiny_repo, tmp_path):
    """R01 defect: a filesystem walk would capture __pycache__; tree-derived does not."""
    cache = tiny_repo / NAMESPACES[1] / "__pycache__"
    cache.mkdir()
    (cache / "mod.cpython-311.pyc").write_bytes(b"pyc-bytes")
    out = tmp_path / "manifest.json"
    result = MT.generate(str(tiny_repo), "HEAD", ROOT_REL, str(out), "TEST")
    assert result["entry_count"] == 3
    doc = json.loads(out.read_text())
    assert not any("__pycache__" in e["path"] for e in doc["entries"])


def test_commit_ref_with_forbidden_tracked_cache_is_rejected(tiny_repo, tmp_path):
    cache = tiny_repo / NAMESPACES[1] / "__pycache__"
    cache.mkdir()
    (cache / "mod.cpython-311.pyc").write_bytes(b"pyc-bytes")
    _git(tiny_repo, "add", "-f", str(cache / "mod.cpython-311.pyc"))
    _git(tiny_repo, "commit", "-qm", "bad cache")
    out = tmp_path / "manifest.json"
    with pytest.raises(MT.ManifestError, match="forbidden durable path"):
        MT.generate(str(tiny_repo), "HEAD", ROOT_REL, str(out), "TEST")


def test_verify_rejects_missing_and_unexpected_paths(tiny_repo, tmp_path):
    out = tmp_path / "manifest.json"
    MT.generate(str(tiny_repo), "HEAD", ROOT_REL, str(out), "TEST")
    doc = json.loads(out.read_text())
    # drop one entry -> missing
    doc["entries"] = doc["entries"][1:]
    out.write_text(json.dumps(doc))
    with pytest.raises(MT.ManifestError) as exc:
        MT.verify(str(tiny_repo), "HEAD", ROOT_REL, str(out))
    assert "missing_paths" in str(exc.value)
    # add an unexpected path
    doc = json.loads(tmp_path.joinpath("manifest.json").read_text()) if False else None
    MT.generate(str(tiny_repo), "HEAD", ROOT_REL, str(out), "TEST")
    doc = json.loads(out.read_text())
    doc["entries"].append(
        {"path": f"{ROOT_REL}/scripts/parallel/p6_camera_inference/ghost.py",
         "bytes": 1, "sha256": "0" * 64}
    )
    out.write_text(json.dumps(doc))
    with pytest.raises(MT.ManifestError) as exc:
        MT.verify(str(tiny_repo), "HEAD", ROOT_REL, str(out))
    assert "unexpected_paths" in str(exc.value)


def test_verify_rejects_duplicate_paths_and_hash_and_byte_mismatch(tiny_repo, tmp_path):
    out = tmp_path / "manifest.json"
    MT.generate(str(tiny_repo), "HEAD", ROOT_REL, str(out), "TEST")
    doc = json.loads(out.read_text())
    doc["entries"].append(dict(doc["entries"][0]))
    out.write_text(json.dumps(doc))
    with pytest.raises(MT.ManifestError, match="duplicate manifest paths"):
        MT.verify(str(tiny_repo), "HEAD", ROOT_REL, str(out))
    # hash mismatch
    MT.generate(str(tiny_repo), "HEAD", ROOT_REL, str(out), "TEST")
    doc = json.loads(out.read_text())
    doc["entries"][0]["sha256"] = "0" * 64
    out.write_text(json.dumps(doc))
    with pytest.raises(MT.ManifestError) as exc:
        MT.verify(str(tiny_repo), "HEAD", ROOT_REL, str(out))
    assert "mismatches" in str(exc.value)
    # byte mismatch
    MT.generate(str(tiny_repo), "HEAD", ROOT_REL, str(out), "TEST")
    doc = json.loads(out.read_text())
    doc["entries"][0]["bytes"] = doc["entries"][0]["bytes"] + 1
    out.write_text(json.dumps(doc))
    with pytest.raises(MT.ManifestError):
        MT.verify(str(tiny_repo), "HEAD", ROOT_REL, str(out))


def test_is_forbidden_path_rules():
    assert MT.is_forbidden_path("x/__pycache__/a.pyc")
    assert MT.is_forbidden_path("a/b.sqlite3")
    assert MT.is_forbidden_path("a/x.pyo")
    assert not MT.is_forbidden_path("scripts/parallel/p6_camera_inference/p6_contract_seam.py")


def test_generate_accepts_absolute_root_and_normalizes_to_repo_relative(tiny_repo, tmp_path):
    """An absolute --root inside the repo is normalized; the manifest is still self-excluded."""
    out = tmp_path / "manifest_abs.json"
    absolute_root = str(tiny_repo / ROOT_REL)
    result = MT.generate(str(tiny_repo), "HEAD", absolute_root, str(out), "TEST")
    assert result["entry_count"] == 3
    doc = json.loads(out.read_text())
    assert all(e["path"].startswith(ROOT_REL + "/") for e in doc["entries"])
    report = MT.verify(str(tiny_repo), "HEAD", absolute_root, str(out))
    assert report["valid"] is True and report["hash_match_count"] == 3


def test_root_outside_repo_is_rejected(tiny_repo, tmp_path):
    with pytest.raises(MT.ManifestError, match="not inside repo"):
        MT.generate(str(tiny_repo), "HEAD", "/etc", str(tmp_path / "m.json"), "TEST")
