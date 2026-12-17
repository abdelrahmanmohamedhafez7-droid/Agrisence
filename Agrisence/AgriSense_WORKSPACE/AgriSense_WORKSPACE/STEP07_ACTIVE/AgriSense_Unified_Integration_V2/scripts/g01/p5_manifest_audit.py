"""G01 finite manifest audit — corrected replacement for the S01 evidence-side probe.

Directive GC-S02 / S02-CP01 requires a reusable audit tool whose `ok`,
`defects_found`, `verdict` and process exit status are mutually consistent, and
which never silently tolerates an anomaly.

Corrections applied relative to the S01 probe
(`docs/M3/central_integration/evidence/g01/s01-cp02-p5-adoption/`):

 1. Exactly the declared manifest self-exclusion is recognised; nothing else.
 2. Any other unlisted path under the audited namespaces is a defect.
 3. Every Git subprocess exit status is required to be 0, otherwise defect.
 4. Exact path identity plus allowed-prefix membership is required.
 5. Canonical relative paths, object type ``blob`` and mode in {100644,100755}.
 6. Actual byte count *and* SHA-256 are verified per file.
 7. Manifest count consistency (``counts.files``) is required.
 8. Every declared executable subtree OID is verified.
 9. Exact tested-executable tree identity is verified.
10. Publication-head evidence files are distinguished from tested executable
    source (a path that is evidence is not source, and vice versa).
11. No claim is made about a manifest field that is not actually present: the
    manifest declares only ``path``/``bytes``/``sha256``, so mode and object
    type are validated against Git and explicitly attributed to Git.
12. Every material failure is recorded and propagated to ``ok``/verdict/exit.
13. The attribute probe is executed for real; it is reported as *tested* only
    when the probe actually ran successfully.
14. ``defects_found``, ``ok``, ``verdict`` and the CLI exit status are derived
    from one another and cannot disagree.

This module performs read-only Git inspection. It never mutates the subject.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

EXIT_PASS = 0
EXIT_FAIL = 1
EXIT_USAGE = 2

PERMITTED_MODES = frozenset({"100644", "100755"})
REGULAR_MODES = PERMITTED_MODES


class GitCommandError(RuntimeError):
    """A Git subprocess failed. Never silently ignored."""

    def __init__(self, argv: Sequence[str], returncode: int, stderr: str):
        self.argv = tuple(argv)
        self.returncode = returncode
        self.stderr = stderr
        super().__init__(f"git {' '.join(self.argv)} failed with exit {returncode}: {stderr.strip()}")


class GitSubject:
    """Read-only view of one commit in one repository."""

    def __init__(self, repo: str, commit: str, git: str = "git"):
        self.repo = repo
        self.commit = commit
        self.git = git

    def __call__(self, *args: str) -> bytes:
        argv = [self.git, "-C", self.repo, *args]
        proc = subprocess.run(argv, capture_output=True)
        if proc.returncode != 0:
            raise GitCommandError(argv, proc.returncode, proc.stderr.decode("utf-8", "replace"))
        return proc.stdout

    def rev_parse(self, spec: str) -> str:
        return self(*("rev-parse", spec)).decode().strip()

    def tree_entries(self, path: str = "") -> list[tuple[str, str, str, str]]:
        """(mode, otype, oid, path) for one path or recursively for a prefix."""
        args = ("ls-tree", "-r", self.commit, "--") if path else ("ls-tree", "-r", self.commit)
        if path:
            args = ("ls-tree", "-r", self.commit, "--", path)
        out = self(*args).decode()
        rows = []
        for line in out.splitlines():
            if not line.strip():
                continue
            meta, _, name = line.partition("\t")
            mode, otype, oid = meta.split()
            rows.append((mode, otype, oid, name))
        return rows

    def entry(self, path: str) -> tuple[str, str, str] | None:
        out = self(*("ls-tree", self.commit, "--", path)).decode()
        for line in out.splitlines():
            if not line.strip():
                continue
            meta, _, name = line.partition("\t")
            if name == path:
                mode, otype, oid = meta.split()
                return mode, otype, oid
        return None

    def blob(self, oid: str) -> bytes:
        return self(*("cat-file", "blob", oid))


def canonical_relative(path: str) -> bool:
    if not path or path != path.strip():
        return False
    if path.startswith("/") or path.startswith("\\") or "\\" in path:
        return False
    if path.startswith("./") or "/./" in path or path.endswith("/."):
        return False
    parts = path.split("/")
    return all(part not in ("", ".", "..") for part in parts)


@dataclass
class AuditReport:
    subject_commit: str
    declared_count: int | None = None
    audited_count: int = 0
    verified_count: int = 0
    defects: list[dict] = field(default_factory=list)
    checks: dict[str, object] = field(default_factory=dict)
    facts: dict[str, object] = field(default_factory=dict)

    def defect(self, kind: str, **detail) -> None:
        self.defects.append({"kind": kind, **detail})

    @property
    def defects_found(self) -> int:
        return len(self.defects)

    @property
    def ok(self) -> bool:
        return self.defects_found == 0

    @property
    def verdict(self) -> str:
        return "PASS" if self.ok else "FAIL"

    @property
    def exit_code(self) -> int:
        return EXIT_PASS if self.ok else EXIT_FAIL

    def as_json(self) -> dict:
        return {
            "schema": "g01/finite-manifest-audit/v2",
            "subject_commit": self.subject_commit,
            "declared_count": self.declared_count,
            "audited_count": self.audited_count,
            "verified_count": self.verified_count,
            "defects_found": self.defects_found,
            "ok": self.ok,
            "verdict": self.verdict,
            "exit_code": self.exit_code,
            "checks": self.checks,
            "facts": self.facts,
            "defects": self.defects,
        }


def audit(
    *,
    subject: GitSubject,
    manifest: Mapping,
    allowed_prefixes: Sequence[str],
    self_excluded_path: str,
    manifest_declared_fields: Iterable[str] = ("path", "bytes", "sha256"),
    attribute_probe: bool = True,
) -> AuditReport:
    """Audit ``manifest`` against ``subject`` under explicit policy.

    ``self_excluded_path`` is the single path permitted to be absent from the
    manifest while present in the namespaces (a manifest cannot hash itself).
    """
    rep = AuditReport(subject_commit=subject.commit)
    declared_fields = tuple(manifest_declared_fields)

    # (7) count consistency
    counts = manifest.get("counts") or {}
    if "files" not in counts:
        rep.defect("manifest_counts_missing")
    else:
        rep.declared_count = counts["files"]
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        rep.defect("manifest_files_missing_or_empty")
        files = []
    rep.audited_count = len(files)
    if rep.declared_count is not None and rep.declared_count != len(files):
        rep.defect("manifest_count_inconsistent", declared=rep.declared_count, actual=len(files))

    # (11) only claim what the manifest declares
    for entry in files:
        extra = set(entry) - set(declared_fields)
        if extra:
            rep.defect("undocumented_manifest_fields", path=entry.get("path"), fields=sorted(extra))

    seen: dict[str, int] = {}
    declared: dict[str, Mapping] = {}
    for entry in files:
        path = entry.get("path", "")
        seen[path] = seen.get(path, 0) + 1
        declared[path] = entry
    for path, n in seen.items():
        if n > 1:
            rep.defect("duplicate_manifest_path", path=path, occurrences=n)

    for path in declared:
        # (5) canonical relative path
        if not canonical_relative(path):
            rep.defect("non_canonical_path", path=path)
        # (4) allowed prefix membership
        if not any(path == p or path.startswith(p.rstrip("/") + "/") for p in allowed_prefixes):
            rep.defect("path_outside_allowed_prefixes", path=path)
        # missing byte/sha declarations are defects, not silent skips
        if declared[path].get("bytes") is None:
            rep.defect("declared_bytes_missing", path=path)
        if declared[path].get("sha256") is None:
            rep.defect("declared_sha256_missing", path=path)

    # (3) Git failures propagate; per-file verification
    try:
        for path in sorted(declared):
            entry = subject.entry(path)
            if entry is None:
                rep.defect("missing_in_tree", path=path)
                continue
            mode, otype, oid = entry
            # (5) object type and mode
            if otype != "blob":
                rep.defect("wrong_object_type", path=path, otype=otype)
                continue
            if mode == "120000":
                rep.defect("symlink_entry", path=path, mode=mode)
                continue
            if mode not in REGULAR_MODES:
                rep.defect("mode_not_permitted", path=path, mode=mode)
                continue
            blob = subject.blob(oid)
            # (6) actual bytes and sha256
            want_bytes = declared[path].get("bytes")
            if want_bytes is not None and len(blob) != want_bytes:
                rep.defect("byte_count_mismatch", path=path, declared=want_bytes, actual=len(blob))
            digest = hashlib.sha256(blob).hexdigest()
            want_sha = declared[path].get("sha256")
            if want_sha is not None and digest != want_sha:
                rep.defect("sha256_mismatch", path=path, declared=want_sha, actual=digest)
            rep.verified_count += 1
    except GitCommandError as exc:
        rep.defect("git_failure", argv=list(exc.argv), returncode=exc.returncode, stderr=exc.stderr)

    # (1)(2) reverse direction: unlisted paths
    try:
        present = set()
        for prefix in allowed_prefixes:
            for _mode, _otype, _oid, name in subject.tree_entries(prefix):
                present.add(name)
        for name in sorted(present - set(declared)):
            if name == self_excluded_path:
                rep.facts["self_exclusion_applied"] = [name]
                continue
            rep.defect("unlisted_path", path=name)
    except GitCommandError as exc:
        rep.defect("git_failure", argv=list(exc.argv), returncode=exc.returncode, stderr=exc.stderr)

    # (8) executable subtree OIDs
    subtree_results = {}
    for path, expected in (manifest.get("executable_subtree_oids") or {}).items():
        try:
            actual = subject.rev_parse(f"{subject.commit}:{path}")
        except GitCommandError as exc:
            rep.defect("git_failure", argv=list(exc.argv), returncode=exc.returncode, stderr=exc.stderr)
            subtree_results[path] = {"expected": expected, "actual": None}
            continue
        subtree_results[path] = {"expected": expected, "actual": actual, "match": actual == expected}
        if actual != expected:
            rep.defect("subtree_oid_mismatch", path=path, expected=expected, actual=actual)
    rep.checks["executable_subtree_oids"] = subtree_results

    # (9) exact tested executable tree identity
    tested_commit = manifest.get("tested_executable_commit")
    declared_tree = manifest.get("tested_executable_tree")
    tree_check = {"tested_executable_commit": tested_commit, "declared_tree": declared_tree}
    if not tested_commit or not declared_tree:
        rep.defect("tested_executable_identity_declared_missing")
    else:
        try:
            actual_tree = subject.rev_parse(f"{tested_commit}^{{tree}}")
            tree_check.update(actual_tree=actual_tree, match=actual_tree == declared_tree)
            if actual_tree != declared_tree:
                rep.defect("tested_executable_tree_mismatch", declared=declared_tree, actual=actual_tree)
        except GitCommandError as exc:
            rep.defect("git_failure", argv=list(exc.argv), returncode=exc.returncode, stderr=exc.stderr)
    rep.checks["tested_executable_tree"] = tree_check

    # (10)(13) attribute probe, only claimed when actually executed
    if attribute_probe:
        try:
            probe = subject("check-attr", "text", "eol", "--", sorted(declared)[0]).decode()
            rep.checks["attribute_probe"] = {
                "executed": True,
                "sample_output": probe.strip(),
                "claim": "attributes resolved for sample path only; NOT a whole-scope collision proof",
            }
        except GitCommandError as exc:
            rep.checks["attribute_probe"] = {"executed": False, "reason": str(exc)}
            rep.defect("attribute_probe_failed")
    else:
        rep.checks["attribute_probe"] = {"executed": False, "reason": "disabled by caller"}

    # (10) publication-head evidence vs tested executable source
    evidence, source = [], []
    for path in sorted(declared):
        (evidence if "/evidence/" in path or "/docs/" in path else source).append(path)
    rep.facts["publication_head_evidence_files"] = len(evidence)
    rep.facts["tested_executable_source_files"] = len(source)
    if source:
        rep.checks["tested_executable_source_note"] = (
            "files under executable namespaces are attributed to the tested executable tree, "
            "not to the publication head; both are reported separately"
        )

    return rep


def main(argv: Sequence[str] | None = None) -> int:
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="Finite manifest byte audit (G01).")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--subject-commit", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--allowed-prefix", action="append", required=True)
    parser.add_argument("--self-excluded-path", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    try:
        manifest = json.load(open(args.manifest, encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"BLOCKED: cannot read manifest: {exc}", file=sys.stderr)
        return EXIT_USAGE

    subject = GitSubject(args.repo, args.subject_commit)
    report = audit(
        subject=subject,
        manifest=manifest,
        allowed_prefixes=args.allowed_prefix,
        self_excluded_path=args.self_excluded_path,
    )
    payload = report.as_json()
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2)
    print(json.dumps({k: payload[k] for k in
                      ("subject_commit", "declared_count", "audited_count", "verified_count",
                       "defects_found", "ok", "verdict", "exit_code")}, indent=2))
    if report.defects:
        print(json.dumps(report.defects[:10], indent=2))
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
