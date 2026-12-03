"""A7-CP01-R3-E: connected evidence collection, screening and publication gates.

The distinction this module exists to enforce:

    ARTIFACT_PRESENT_LOCALLY  !=  ARTIFACT_STAGED  !=  ARTIFACT_COMMITTED  !=  ARTIFACT_REMOTE_VERIFIED

R2 was closed with a defect where locally present logs were never committed because a repository
ignore rule excluded them. Every gate below therefore reads *Git's* view of the package, not the
filesystem's. A local existence check is never sufficient, and a manifest that lists an artifact Git
will not carry is a failure rather than a warning.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

# ---------------------------------------------------------------------------
# gate reason codes
# ---------------------------------------------------------------------------
G_OK = "OK"
G_MISSING_ARTIFACT = "MISSING_MANIFEST_LISTED_ARTIFACT"
G_DIGEST_MISMATCH = "MANIFEST_DIGEST_MISMATCH"
G_SIZE_MISMATCH = "MANIFEST_SIZE_MISMATCH"
G_UNLISTED_ARTIFACT = "UNLISTED_ARTIFACT_PRESENT"
G_DUPLICATE_ENTRY = "DUPLICATE_MANIFEST_ENTRY"
G_NOT_STAGED = "ARTIFACT_PRESENT_BUT_NOT_STAGED"
G_NOT_COMMITTED = "ARTIFACT_STAGED_BUT_NOT_COMMITTED"
G_IGNORED = "ARTIFACT_EXCLUDED_BY_IGNORE_RULE"
G_SECRET_PATTERN = "SECRET_PATTERN_FOUND"
G_UNSAFE_PATH = "UNSAFE_EVIDENCE_PATH"
G_UNSUPPORTED_TYPE = "UNSUPPORTED_ARTIFACT_TYPE"
G_MALFORMED_MANIFEST = "MALFORMED_MANIFEST"
G_RUN_IDENTITY = "EVIDENCE_RUN_IDENTITY_MISMATCH"
G_NOT_REMOTE = "ARTIFACT_NOT_REMOTE_VERIFIED"

#: Harmless synthetic patterns. These are *not* real credentials and are never used to test against
#: real secrets; the screen exists to stop accidental capture of the synthetic ones this harness
#: generates, plus structural patterns for material that must never be published.
SECRET_PATTERNS: dict[str, re.Pattern[bytes]] = {
    "private_key_block": re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "mosquitto_password_hash": re.compile(rb"(?m)^\s*\S+:\$7\$"),
    "synthetic_password_value": re.compile(rb"a7synth-[A-Za-z0-9_-]+"),
    "github_token": re.compile(rb"gh[pousr]_[A-Za-z0-9]{20,}"),
    "aws_access_key": re.compile(rb"AKIA[0-9A-Z]{16}"),
}

#: Artifact types the evidence gate will carry. Anything else is refused rather than silently copied.
ALLOWED_SUFFIXES = {
    ".json", ".jsonl", ".txt", ".md", ".csv", ".nul", ".sha256", ".log.txt",
}

#: Binary or sensitive types that must never be published as evidence.
FORBIDDEN_SUFFIXES = {
    ".so", ".a", ".o", ".pyc", ".key", ".crt", ".csr", ".srl", ".sqlite3", ".db",
    ".tar", ".gz", ".zip", ".whl", ".log",
}


@dataclass
class GateFinding:
    code: str
    subject: str
    detail: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "subject": self.subject, "detail": self.detail,
                "evidence": self.evidence}


@dataclass
class GateResult:
    gate: str
    checks: int = 0
    findings: list[GateFinding] = field(default_factory=list)
    observed: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.findings

    @property
    def exit_code(self) -> int:
        return 0 if self.ok else 1

    def fail(self, code: str, subject: str, detail: str = "", **evidence: Any) -> None:
        self.findings.append(GateFinding(code, subject, detail, dict(evidence)))

    def as_dict(self) -> dict[str, Any]:
        return {
            "gate": self.gate,
            "ok": self.ok,
            "exit_code": self.exit_code,
            "checks": self.checks,
            "reason_codes": sorted({f.code for f in self.findings}),
            "findings": [f.as_dict() for f in self.findings],
            "observed": self.observed,
        }


def _git(repo: Path, *args: str) -> tuple[int, str]:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          timeout=300)
    return proc.returncode, proc.stdout


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# manifest parsing (explicit self-reference rule, no silent row drops)
# ---------------------------------------------------------------------------
MANIFEST_SELF_NAME = "MANIFEST.sha256"


def parse_manifest(text: str, *, manifest_relpath: str = MANIFEST_SELF_NAME
                   ) -> tuple[list[dict[str, Any]], GateResult]:
    """Parse ``sha256  bytes  path`` rows.

    Deliberate properties:

    * paths may contain spaces -- the path is everything after the second whitespace run;
    * rows that cannot be parsed are recorded as failures instead of being skipped;
    * the manifest's own row is permitted to be absent under one documented self-reference rule.
    """
    result = GateResult(gate="manifest_parse")
    entries: list[dict[str, Any]] = []
    seen: dict[str, int] = {}
    for lineno, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        m = re.match(r"^([0-9a-fA-F]{64})\s+(\d+)\s+(.+)$", raw)
        if not m:
            result.fail(G_MALFORMED_MANIFEST, f"line {lineno}",
                        "row is not 'sha256  bytes  path'", row=raw[:200])
            continue
        digest, size, path = m.group(1).lower(), int(m.group(2)), m.group(3)
        if path in seen:
            result.fail(G_DUPLICATE_ENTRY, path, "path listed more than once",
                        first_line=seen[path], second_line=lineno)
            continue
        seen[path] = lineno
        entries.append({"path": path, "sha256": digest, "bytes": size})
    self_rows = [e for e in entries if e["path"] == manifest_relpath]
    result.observed = {
        "entry_count": len(entries),
        "self_reference_rule": (
            f"{manifest_relpath} may omit or include itself; it is verified separately because a "
            "file cannot contain its own digest"),
        "self_rows_present": len(self_rows),
    }
    result.checks = len(entries)
    return entries, result


# ---------------------------------------------------------------------------
# screening
# ---------------------------------------------------------------------------
def screen_tree(root: Path, *, allowlist: Iterable[str] | None = None) -> GateResult:
    """Screen a staged evidence tree: types, path safety and secret-shaped content."""
    result = GateResult(gate="evidence_screening")
    allowed = set(allowlist or ())
    root_resolved = root.resolve()
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if allowed and not any(rel.startswith(a) for a in allowed):
            result.fail(G_UNSAFE_PATH, rel, "path is outside the explicit evidence allowlist")
            continue
        if path.is_symlink():
            result.fail(G_UNSAFE_PATH, rel, "symlinks are not accepted as evidence")
            continue
        if not str(path.resolve()).startswith(str(root_resolved)):
            result.fail(G_UNSAFE_PATH, rel, "path escapes the evidence root")
            continue
        if path.suffix.lower() in FORBIDDEN_SUFFIXES:
            result.fail(G_UNSUPPORTED_TYPE, rel,
                        f"artifact type {path.suffix!r} must not be published as evidence")
            continue
        if path.suffix and path.suffix.lower() not in ALLOWED_SUFFIXES:
            result.fail(G_UNSUPPORTED_TYPE, rel, f"unexpected artifact type {path.suffix!r}")
            continue
        result.checks += 1
        try:
            data = path.read_bytes()
        except OSError as exc:
            result.fail(G_MISSING_ARTIFACT, rel, f"unreadable: {exc}")
            continue
        for name, pattern in SECRET_PATTERNS.items():
            if pattern.search(data):
                result.fail(G_SECRET_PATTERN, rel, f"secret-shaped content: {name}")
    result.observed = {"root": str(root), "files_screened": result.checks,
                       "patterns_checked": sorted(SECRET_PATTERNS)}
    return result


# ---------------------------------------------------------------------------
# manifest completeness across four distinct conditions
# ---------------------------------------------------------------------------
def verify_manifest(*, repo: Path, evidence_root: Path, entries: list[dict[str, Any]],
                    require_staged: bool = True, require_committed: bool = False,
                    require_remote: bool = False, remote_ref: str | None = None
                    ) -> GateResult:
    """Verify every listed artifact exists, matches, and (optionally) is staged/committed/remote."""
    result = GateResult(gate="manifest_completeness")
    listed = {e["path"] for e in entries}

    for entry in entries:
        rel, want, want_size = entry["path"], entry["sha256"], entry["bytes"]
        path = evidence_root / rel
        if not path.is_file():
            result.fail(G_MISSING_ARTIFACT, rel, "listed artifact does not exist locally")
            continue
        result.checks += 1
        actual = _sha256(path)
        if actual != want:
            result.fail(G_DIGEST_MISMATCH, rel, "digest differs from the manifest",
                        expected=want, actual=actual)
        if path.stat().st_size != want_size:
            result.fail(G_SIZE_MISMATCH, rel, "byte count differs from the manifest",
                        expected=want_size, actual=path.stat().st_size)

    # Nothing in the evidence root may be missing from the manifest: a silently excluded artifact is
    # the exact R2 defect class.
    repo_rel_root = evidence_root.resolve()
    for path in sorted(evidence_root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(evidence_root).as_posix()
        if rel == MANIFEST_SELF_NAME:
            continue
        if rel not in listed:
            result.fail(G_UNLISTED_ARTIFACT, rel, "artifact exists but is not listed in the manifest")

    if require_staged:
        _check_index_presence(result, repo, evidence_root, listed, G_NOT_STAGED,
                              "artifact is not staged")
    if require_committed:
        _check_committed_presence(result, repo, evidence_root, listed, G_NOT_COMMITTED,
                                  "artifact is not committed")
    if require_remote:
        if not remote_ref:
            result.fail(G_NOT_REMOTE, "<ref>", "remote verification requested without a ref")
        else:
            _check_remote(result, repo, evidence_root, listed, remote_ref)

    result.observed = {
        "listed": len(listed),
        "require_staged": require_staged,
        "require_committed": require_committed,
        "require_remote": require_remote,
        "remote_ref": remote_ref,
    }
    return result


def _repo_relative(repo: Path, evidence_root: Path, rel: str) -> str:
    return (evidence_root / rel).resolve().relative_to(repo.resolve()).as_posix()


def _check_git_presence(result: GateResult, repo: Path, evidence_root: Path, listed: set[str],
                        query: tuple[str, ...], code: str, detail: str) -> None:
    rc, out = _git(repo, *query, "-z")
    present = {p for p in out.split("\0") if p}
    for rel in sorted(listed):
        try:
            repo_rel = _repo_relative(repo, evidence_root, rel)
        except ValueError:
            result.fail(G_UNSAFE_PATH, rel, "artifact is outside the repository")
            continue
        if repo_rel not in present:
            # distinguish "present but ignored" from "simply absent", because the remedy differs
            irc, _ = _git(repo, "check-ignore", "-q", repo_rel)
            if irc == 0:
                result.fail(G_IGNORED, rel,
                            "artifact is excluded by a repository ignore rule and cannot be "
                            "published; publish a screened derivative instead")
            else:
                result.fail(code, rel, detail)


def _check_index_presence(result: GateResult, repo: Path, evidence_root: Path, listed: set[str],
                          code: str, detail: str) -> None:
    """Verify each artifact is recorded in the Git *index*.

    Stagedness is a fact about the index, not a fact about the difference from ``HEAD``. Using
    ``git diff --cached --name-only`` conflates the two: it lists paths that differ from ``HEAD``, so
    an artifact that has been committed is reported as *not staged*, which is the opposite of the
    truth and would make a successfully published package fail its own gate.
    """
    rc, out = _git(repo, "ls-files", "--cached", "-z")
    if rc != 0:
        result.fail(code, "<index>", "cannot read the Git index")
        return
    present = {p for p in out.split("\0") if p}
    for rel in sorted(listed):
        try:
            repo_rel = _repo_relative(repo, evidence_root, rel)
        except ValueError:
            result.fail(G_UNSAFE_PATH, rel, "artifact is outside the repository")
            continue
        if repo_rel not in present:
            _fail_absent_or_ignored(result, repo, repo_rel, code, detail)


def _fail_absent_or_ignored(result: GateResult, repo: Path, repo_rel: str, code: str,
                            detail: str) -> None:
    """Report exclusion by an ignore rule separately from simple absence.

    These are different failures with different remedies: an ignored artifact can never be published
    as it stands and needs a screened derivative, while an unstaged one only needs adding. Reporting
    both as "not staged" is what allowed R2 to describe artifacts as present while they were in fact
    excluded.
    """
    irc, _ = _git(repo, "check-ignore", "-q", repo_rel)
    if irc == 0:
        result.fail(G_IGNORED, repo_rel,
                    "artifact is excluded by a repository ignore rule and cannot be published; "
                    "publish a screened derivative instead")
    else:
        result.fail(code, repo_rel, detail)


def _check_committed_presence(result: GateResult, repo: Path, evidence_root: Path,
                              listed: set[str], code: str, detail: str) -> None:
    """Verify each artifact exists as a path in the candidate commit, not merely tracked."""
    rc, out = _git(repo, "ls-tree", "-r", "--name-only", "-z", "HEAD")
    if rc != 0:
        result.fail(code, "<HEAD>", "cannot read the committed tree")
        return
    present = {p for p in out.split("\0") if p}
    for rel in sorted(listed):
        try:
            repo_rel = _repo_relative(repo, evidence_root, rel)
        except ValueError:
            result.fail(G_UNSAFE_PATH, rel, "artifact is outside the repository")
            continue
        if repo_rel not in present:
            _fail_absent_or_ignored(result, repo, repo_rel, code, detail)


def _check_remote(result: GateResult, repo: Path, evidence_root: Path, listed: set[str],
                  ref: str) -> None:
    rc, out = _git(repo, "ls-tree", "-r", "--name-only", ref)
    if rc != 0:
        result.fail(G_NOT_REMOTE, ref, "remote ref is not available locally")
        return
    present = {p for p in out.splitlines() if p}
    for rel in sorted(listed):
        repo_rel = _repo_relative(repo, evidence_root, rel)
        if repo_rel not in present:
            result.fail(G_NOT_REMOTE, rel, f"artifact is absent from {ref}")


# ---------------------------------------------------------------------------
# committed content verification against the Git object store
# ---------------------------------------------------------------------------
def verify_committed_bytes(*, repo: Path, evidence_root: Path, entries: list[dict[str, Any]],
                           ref: str = "HEAD") -> GateResult:
    """Hash the *committed blob* for each listed artifact, not the worktree copy."""
    result = GateResult(gate="committed_artifact_verification")
    for entry in entries:
        rel = entry["path"]
        try:
            repo_rel = _repo_relative(repo, evidence_root, rel)
        except ValueError:
            result.fail(G_UNSAFE_PATH, rel, "artifact is outside the repository")
            continue
        rc, blob = _git_bytes(repo, "show", f"{ref}:{repo_rel}")
        if rc != 0:
            result.fail(G_NOT_COMMITTED, rel, f"artifact has no blob at {ref}")
            continue
        result.checks += 1
        actual = hashlib.sha256(blob).hexdigest()
        if actual != entry["sha256"]:
            result.fail(G_DIGEST_MISMATCH, rel, "committed blob differs from the manifest",
                        expected=entry["sha256"], actual=actual)
    result.observed = {"ref": ref, "verified": result.checks}
    return result


def _git_bytes(repo: Path, *args: str) -> tuple[int, bytes]:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=300)
    return proc.returncode, proc.stdout


def combine(gates: Iterable[GateResult], name: str) -> GateResult:
    combined = GateResult(gate=name)
    for g in gates:
        combined.checks += g.checks
        combined.findings.extend(g.findings)
    combined.observed = {g.gate: {"ok": g.ok, "checks": g.checks} for g in gates}
    return combined


def main(argv: list[str] | None = None) -> int:
    import sys

    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print("usage: python3 -m a7h.r3_evidence <spec.json>", file=sys.stderr)
        return 64
    spec = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    repo = Path(spec["repo"])
    evidence_root = Path(spec["evidence_root"])
    manifest_path = evidence_root / MANIFEST_SELF_NAME
    entries, parse_result = parse_manifest(manifest_path.read_text(encoding="utf-8"))
    gates = [parse_result, screen_tree(evidence_root)]
    if not parse_result.findings:
        gates.append(verify_manifest(
            repo=repo, evidence_root=evidence_root, entries=entries,
            require_staged=spec.get("require_staged", True),
            require_committed=spec.get("require_committed", False),
            require_remote=spec.get("require_remote", False),
            remote_ref=spec.get("remote_ref"),
        ))
        if spec.get("require_committed"):
            gates.append(verify_committed_bytes(repo=repo, evidence_root=evidence_root,
                                                entries=entries, ref=spec.get("ref", "HEAD")))
    combined = combine(gates, "evidence_gate")
    print(json.dumps(combined.as_dict(), indent=2))
    return combined.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
