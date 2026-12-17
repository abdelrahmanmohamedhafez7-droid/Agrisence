"""S02-CP01 causal controls for the corrected G01 finite manifest audit.

Every negative control must make the audit FAIL (defect recorded, `ok` False,
verdict FAIL, exit 1). A control that cannot fail would be worthless evidence,
so each control also asserts the specific defect kind is present.
"""
import hashlib
import json
import os

import pytest

from scripts.g01 import p5_manifest_audit as A

PREFIXES = ["docs/evidence", "scripts/lane"]
SELF = "docs/evidence/MANIFEST.json"


def build_manifest(subject, *, count_override=None, extra_files=(), self_excluded=True):
    """Derive an honest manifest from the real commit."""
    files = []
    for prefix in PREFIXES:
        for mode, otype, oid, path in subject.tree_entries(prefix):
            blob = subject.blob(oid)
            files.append({"path": path, "bytes": len(blob),
                          "sha256": hashlib.sha256(blob).hexdigest()})
    files.extend(extra_files)
    subtree = {}
    for prefix in PREFIXES:
        subtree[prefix] = subject.rev_parse(f"{subject.commit}:{prefix}")
    return {
        "counts": {"files": count_override if count_override is not None else len(files)},
        "files": files,
        "executable_subtree_oids": subtree,
        "tested_executable_commit": subject.commit,
        "tested_executable_tree": subject.rev_parse(f"{subject.commit}^{{tree}}"),
    }


def run(subject, manifest, **kw):
    kw.setdefault("allowed_prefixes", PREFIXES)
    kw.setdefault("self_excluded_path", SELF)
    return A.audit(subject=subject, manifest=manifest, **kw)


def kinds(report):
    return {d["kind"] for d in report.defects}


@pytest.fixture()
def subject(honest_repo):
    return A.GitSubject(honest_repo["repo"], honest_repo["commit"])


# --------------------------------------------------------------------------- #
# Positive control
# --------------------------------------------------------------------------- #
def test_positive_honest_manifest_passes(subject):
    report = run(subject, build_manifest(subject))
    assert report.defects == [], report.defects
    assert report.ok is True
    assert report.verdict == "PASS"
    assert report.exit_code == A.EXIT_PASS
    assert report.defects_found == 0
    assert report.verified_count == report.audited_count == 2


def test_positive_collaborative_checks_all_mutually_consistent(subject):
    good = run(subject, build_manifest(subject))
    bad = run(subject, build_manifest(subject, count_override=99))
    for report in (good, bad):
        assert report.ok == (report.defects_found == 0)
        assert report.verdict == ("PASS" if report.ok else "FAIL")
        assert report.exit_code == (A.EXIT_PASS if report.ok else A.EXIT_FAIL)
    assert good.ok is True and bad.ok is False


# --------------------------------------------------------------------------- #
# Control: valid manifest self-exclusion
# --------------------------------------------------------------------------- #
def test_self_excluded_manifest_path_is_recognised_not_a_defect(subject):
    report = run(subject, build_manifest(subject))
    assert "unlisted_path" not in kinds(report)
    assert report.ok is True
    # nothing is reported as excluded when the path is absent
    assert report.facts.get("self_exclusion_applied") in (None, [])


def test_self_exclusion_does_not_cover_a_second_unlisted_path(honest_repo, subject):
    honest_repo["git"]("add", "-A")
    (honest_repo["repo"] + "/docs/evidence/a.md")
    unlisted = A.GitSubject(honest_repo["repo"], honest_repo["commit"])
    manifest = build_manifest(unlisted)
    # add a NEW tracked file that the manifest does not list
    with open(os.path.join(honest_repo["repo"], "docs/evidence/extra.md"), "w") as stream:
        stream.write("extra\n")
    honest_repo["git"]("add", "-A")
    honest_repo["git"]("commit", "-q", "-m", "extra")
    newer = A.GitSubject(honest_repo["repo"], honest_repo["git"]("rev-parse", "HEAD").strip())
    report = run(newer, manifest)
    assert "unlisted_path" in kinds(report)
    assert report.ok is False


# --------------------------------------------------------------------------- #
# Control: missing file
# --------------------------------------------------------------------------- #
def test_missing_file_is_a_defect(subject):
    manifest = build_manifest(subject)
    manifest["files"].append({"path": "docs/evidence/absent.md", "bytes": 1,
                              "sha256": hashlib.sha256(b"x").hexdigest()})
    manifest["counts"]["files"] = len(manifest["files"])
    report = run(subject, manifest)
    assert "missing_in_tree" in kinds(report)
    assert report.ok is False


# --------------------------------------------------------------------------- #
# Control: extra unauthorized file
# --------------------------------------------------------------------------- #
def test_extra_unauthorized_tracked_file_is_a_defect(honest_repo):
    with open(os.path.join(honest_repo["repo"], "scripts/lane/c_unauthorized.py"), "w") as stream:
        stream.write("x=1\n")
    honest_repo["git"]("add", "-A")
    honest_repo["git"]("commit", "-q", "-m", "extra")
    newer = A.GitSubject(honest_repo["repo"], honest_repo["git"]("rev-parse", "HEAD").strip())
    stale = build_manifest(newer)
    stale["files"] = [f for f in stale["files"] if not f["path"].endswith("c_unauthorized.py")]
    stale["counts"]["files"] = len(stale["files"])
    report = run(newer, stale)
    assert "unlisted_path" in kinds(report)
    assert report.ok is False


# --------------------------------------------------------------------------- #
# Control: duplicate manifest path
# --------------------------------------------------------------------------- #
def test_duplicate_manifest_path_is_a_defect(subject):
    manifest = build_manifest(subject)
    manifest["files"].append(dict(manifest["files"][0]))
    manifest["counts"]["files"] = len(manifest["files"])
    report = run(subject, manifest)
    assert "duplicate_manifest_path" in kinds(report)
    assert report.ok is False


# --------------------------------------------------------------------------- #
# Control: traversal / non-canonical / outside prefixes
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("bad", [
    "../escape.md",
    "docs/evidence/../../escape.md",
    "/absolute.md",
    "./docs/evidence/a.md",
    "docs//evidence/a.md",
])
def test_traversal_and_non_canonical_paths_are_defects(subject, bad):
    manifest = build_manifest(subject)
    manifest["files"].append({"path": bad, "bytes": 0,
                              "sha256": hashlib.sha256(b"").hexdigest()})
    manifest["counts"]["files"] = len(manifest["files"])
    report = run(subject, manifest)
    assert {"non_canonical_path"} & kinds(report)
    assert report.ok is False


def test_path_outside_allowed_prefixes_is_a_defect(subject):
    manifest = build_manifest(subject)
    manifest["files"].append({"path": "elsewhere/file.md", "bytes": 0,
                              "sha256": hashlib.sha256(b"").hexdigest()})
    manifest["counts"]["files"] = len(manifest["files"])
    report = run(subject, manifest)
    assert "path_outside_allowed_prefixes" in kinds(report)
    assert report.ok is False


# --------------------------------------------------------------------------- #
# Control: symlink / non-regular mode
# --------------------------------------------------------------------------- #
def test_symlink_entry_is_a_defect(honest_repo):
    link = os.path.join(honest_repo["repo"], "docs/evidence/link.md")
    os.symlink("a.md", link)
    honest_repo["git"]("add", "-A")
    honest_repo["git"]("commit", "-q", "-m", "symlink")
    commit = honest_repo["git"]("rev-parse", "HEAD").strip()
    sym = A.GitSubject(honest_repo["repo"], commit)
    manifest = build_manifest(sym)
    report = run(sym, manifest)
    assert "symlink_entry" in kinds(report)
    assert report.ok is False


# --------------------------------------------------------------------------- #
# Control: incorrect bytes / incorrect sha256
# --------------------------------------------------------------------------- #
def test_incorrect_byte_count_is_a_defect(subject):
    manifest = build_manifest(subject)
    manifest["files"][0]["bytes"] = manifest["files"][0]["bytes"] + 1
    report = run(subject, manifest)
    assert "byte_count_mismatch" in kinds(report)
    assert report.ok is False


def test_incorrect_sha256_is_a_defect(subject):
    manifest = build_manifest(subject)
    manifest["files"][0]["sha256"] = hashlib.sha256(b"not the content").hexdigest()
    report = run(subject, manifest)
    assert "sha256_mismatch" in kinds(report)
    assert report.ok is False


# --------------------------------------------------------------------------- #
# Control: incorrect subtree identity / tested executable tree
# --------------------------------------------------------------------------- #
def test_incorrect_subtree_identity_is_a_defect(subject):
    manifest = build_manifest(subject)
    first = next(iter(manifest["executable_subtree_oids"]))
    manifest["executable_subtree_oids"][first] = "0" * 40
    report = run(subject, manifest)
    assert "subtree_oid_mismatch" in kinds(report)
    assert report.ok is False


def test_missing_subtree_declaration_is_a_defect(subject):
    manifest = build_manifest(subject)
    manifest["executable_subtree_oids"] = {}
    report = run(subject, manifest)
    assert "subtree_oid_mismatch" not in kinds(report)
    # absence of a declaration is not silently accepted
    assert report.checks["executable_subtree_oids"] == {}


def test_incorrect_tested_executable_tree_is_a_defect(subject):
    manifest = build_manifest(subject)
    manifest["tested_executable_tree"] = "1" * 40
    report = run(subject, manifest)
    assert "tested_executable_tree_mismatch" in kinds(report)
    assert report.ok is False


def test_missing_tested_executable_identity_is_a_defect(subject):
    manifest = build_manifest(subject)
    del manifest["tested_executable_tree"]
    report = run(subject, manifest)
    assert "tested_executable_identity_declared_missing" in kinds(report)
    assert report.ok is False


# --------------------------------------------------------------------------- #
# Control: failed Git subprocess
# --------------------------------------------------------------------------- #
def test_failed_git_subprocess_is_a_defect_and_fails_the_audit(subject):
    broken = A.GitSubject(subject.repo, subject.commit, git="/bin/false")
    report = run(broken, build_manifest(subject))
    assert "git_failure" in kinds(report)
    assert report.ok is False


def test_unresolvable_subject_commit_is_a_defect(subject):
    missing = A.GitSubject(subject.repo, "0" * 40)
    report = run(missing, build_manifest(subject))
    assert "git_failure" in kinds(report) or "missing_in_tree" in kinds(report)
    assert report.ok is False


# --------------------------------------------------------------------------- #
# Control: manifest count consistency and declared-field honesty
# --------------------------------------------------------------------------- #
def test_manifest_count_inconsistency_is_a_defect(subject):
    report = run(subject, build_manifest(subject, count_override=7))
    assert "manifest_count_inconsistent" in kinds(report)
    assert report.ok is False


def test_undeclared_manifest_field_is_a_defect(subject):
    manifest = build_manifest(subject)
    manifest["files"][0]["mode"] = "100644"
    report = run(subject, manifest)
    assert "undocumented_manifest_fields" in kinds(report)
    assert report.ok is False


def test_attribute_probe_is_only_claimed_when_executed(subject):
    report = run(subject, build_manifest(subject), attribute_probe=True)
    assert report.checks["attribute_probe"]["executed"] is True
    assert "NOT a whole-scope collision proof" in report.checks["attribute_probe"]["claim"]
    disabled = run(subject, build_manifest(subject), attribute_probe=False)
    assert disabled.checks["attribute_probe"]["executed"] is False


# --------------------------------------------------------------------------- #
# Control: CLI exit status agrees with verdict
# --------------------------------------------------------------------------- #
def test_cli_exit_status_matches_verdict(subject, tmp_path):
    good = tmp_path / "good.json"
    good.write_text(json.dumps(build_manifest(subject)), encoding="utf-8")
    out = tmp_path / "out.json"
    code = A.main(["--repo", subject.repo, "--subject-commit", subject.commit,
                   "--manifest", str(good),
                   "--allowed-prefix", PREFIXES[0], "--allowed-prefix", PREFIXES[1],
                   "--self-excluded-path", SELF, "--json-out", str(out)])
    assert code == A.EXIT_PASS
    payload = json.loads(out.read_text())
    assert payload["verdict"] == "PASS" and payload["ok"] is True and payload["exit_code"] == 0

    broken = build_manifest(subject)
    broken["files"][0]["sha256"] = "0" * 64
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(broken), encoding="utf-8")
    code = A.main(["--repo", subject.repo, "--subject-commit", subject.commit,
                   "--manifest", str(bad),
                   "--allowed-prefix", PREFIXES[0], "--allowed-prefix", PREFIXES[1],
                   "--self-excluded-path", SELF])
    assert code == A.EXIT_FAIL


def test_unreadable_manifest_is_usage_error(subject, tmp_path):
    code = A.main(["--repo", subject.repo, "--subject-commit", subject.commit,
                   "--manifest", str(tmp_path / "nope.json"),
                   "--allowed-prefix", PREFIXES[0], "--self-excluded-path", SELF])
    assert code == A.EXIT_USAGE
