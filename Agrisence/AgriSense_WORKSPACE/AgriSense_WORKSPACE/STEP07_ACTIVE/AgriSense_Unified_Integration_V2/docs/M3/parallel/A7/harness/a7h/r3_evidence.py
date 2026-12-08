"""Residual B: real, control-specific content checks over evidence artifacts.

Presence and a digest prove only that *some* file exists and that nobody edited it afterwards. They
say nothing about whether the file supports the claim the control makes. Central measured the
accepted run at zero required evidence artifacts and zero control-specific artifact checks, so this
module makes a control's PASS depend on decidable facts inside the artifacts it names.

The evidence these checks read is a boundary journal: newline-delimited JSON records, each with a
``record`` type. Everything here is a pure function of parsed content plus the control's declared
expectations. No check can be satisfied by a status string, and no check infers a fact from a
sibling check having passed.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

# ---------------------------------------------------------------------------
# loading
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
SECRET_PATTERNS: dict[str, re.Pattern[bytes]] = {
    "private_key_block": re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "mosquitto_password_hash": re.compile(rb"(?m)^\s*\S+:\$7\$"),
    "synthetic_password_value": re.compile(rb"a7synth-[A-Za-z0-9_-]+"),
    "github_token": re.compile(rb"gh[pousr]_[A-Za-z0-9]{20,}"),
    "aws_access_key": re.compile(rb"AKIA[0-9A-Z]{16}"),
}
ALLOWED_SUFFIXES = {
    ".json", ".jsonl", ".txt", ".md", ".csv", ".nul", ".sha256", ".log.txt",
}
FORBIDDEN_SUFFIXES = {
    ".so", ".a", ".o", ".pyc", ".key", ".crt", ".csr", ".srl", ".sqlite3", ".db",
    ".tar", ".gz", ".zip", ".whl", ".log",
}


# ---------------------------------------------------------------------------
# restored: the evidence-gate API this module lost in 00f49b78
# ---------------------------------------------------------------------------
# A later commit replaced this module's manifest, screening and committed-verification
# functions with content-check helpers and deleted the originals, while r3_cli kept calling
# parse_manifest/verify_manifest/combine and tests/test_20 kept importing them. The gate
# could not run at all. These blocks are restored verbatim from the immutable predecessor
# object 2f549de4, not rewritten, so the accepted implementation is the one in force.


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


def resolve_artifact(run_dir: Path, rel: str) -> Path | None:
    """The artifact path, or ``None`` when it escapes ``run_dir``.

    An artifact is only ever read from inside the run that claims it. A relative path such as
    ``../../other-run/controls.json`` would otherwise let a control borrow unrelated evidence.
    """
    if not rel:
        return None
    root = run_dir.resolve()
    candidate = (run_dir / rel).resolve()
    if candidate != root and root not in candidate.parents:
        return None
    return candidate



def load_records(path: Path) -> list[dict[str, Any]]:
    """Parse a journal: JSON Lines, or a single JSON array/object for non-journal artifacts."""
    text = path.read_text(encoding="utf-8")
    stripped = text.lstrip()
    if stripped.startswith("[") or stripped.startswith("{"):
        try:
            doc = json.loads(text)
        except json.JSONDecodeError:
            doc = None
        if isinstance(doc, list):
            return [r for r in doc if isinstance(r, dict)]
        if isinstance(doc, dict):
            # A wrapper object such as {"controls": [...]} is not a journal; treat it as one record
            # so field paths still resolve, and as a list when it wraps the records explicitly.
            for key in ("records", "controls", "rows", "entries"):
                if isinstance(doc.get(key), list):
                    return [r for r in doc[key] if isinstance(r, dict)]
            return [doc]
    records: list[dict[str, Any]] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if isinstance(item, dict):
            records.append(item)
    return records



def _walk(obj: Any, path: str) -> Any:
    cur = obj
    for part in path.split(".") if path else []:
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.isdigit():
            idx = int(part)
            cur = cur[idx] if idx < len(cur) else None
        else:
            return None
    return cur



def select(records: Iterable[dict[str, Any]], spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Records of the declared ``record_type``, optionally narrowed by a header equality filter."""
    kind = spec.get("record_type")
    rows = [r for r in records if kind is None or r.get("record") == kind]
    for field, want in (spec.get("where") or {}).items():
        rows = [r for r in rows if _walk(r, field) == want]
    return rows


# ---------------------------------------------------------------------------
# checks: each returns a list of problems; empty means the content supports the claim
# ---------------------------------------------------------------------------

def check_principal(doc: Any, spec: dict[str, Any]) -> list[str]:
    """The authenticated principal must be exactly the synthetic subject, by value."""
    rows = select(doc, spec)
    field = spec.get("field", "decision.trusted.trusted_principal")
    principals = [_walk(r, field) for r in rows]
    if not rows:
        return ["journal holds no record of the declared type"]
    problems = [f"record seq {r.get('seq')} carries no principal at {field}"
                for r in rows if _walk(r, field) in (None, "")]
    want = spec.get("expect")
    if want is not None:
        wrong = sorted({p for p in principals if p not in (None, "") and p != want})
        if wrong or not any(p == want for p in principals):
            problems.append(f"principal(s) {wrong or principals!r} != expected {want!r}")
    for prefix in spec.get("forbid_prefixes") or []:
        bad = sorted({p for p in principals if isinstance(p, str) and p.startswith(prefix)})
        if bad:
            problems.append(f"principal(s) {bad} have forbidden prefix {prefix!r}")
    return problems



def check_topic_identity(doc: Any, spec: dict[str, Any]) -> list[str]:
    """Originating and rewritten receiver topics must both be present and must differ.

    The defect this replaces: one ``topic`` field was read as both the source topic and the trusted
    receiver's topic, so a rewrite was indistinguishable from no rewrite. Both are now required, and
    equality between them is a failure rather than an unexamined coincidence.
    """
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    origin_field = spec.get("origin_field", "decision.trusted.trusted_source_topic")
    receiver_field = spec.get("receiver_field", "observed.topic")
    problems: list[str] = []
    for r in rows:
        origin, receiver = _walk(r, origin_field), _walk(r, receiver_field)
        if not origin:
            problems.append(f"record seq {r.get('seq')} carries no originating topic")
        if not receiver:
            problems.append(f"record seq {r.get('seq')} carries no rewritten receiver topic")
        if origin and receiver and origin == receiver:
            problems.append(
                f"record seq {r.get('seq')} has one topic serving as both origin and receiver")
    want_origin, want_receiver = spec.get("expect_origin"), spec.get("expect_receiver")
    origins = {_walk(r, origin_field) for r in rows}
    receivers = {_walk(r, receiver_field) for r in rows}
    if want_origin is not None and origins != {want_origin}:
        problems.append(f"originating topics {sorted(map(str, origins))} != expected {want_origin!r}")
    if want_receiver is not None and receivers != {want_receiver}:
        problems.append(
            f"rewritten receiver topics {sorted(map(str, receivers))} != expected {want_receiver!r}")
    # The rewrite must actually move the topic into the trusted namespace.
    prefix = spec.get("expect_receiver_prefix")
    if prefix:
        stray = sorted({t for t in receivers if isinstance(t, str) and not t.startswith(prefix)})
        if stray:
            problems.append(f"receiver topic(s) {stray} are not under {prefix!r}")
    return problems



def check_payload_identity(doc: Any, spec: dict[str, Any]) -> list[str]:
    """Recompute the inner payload digest from the transported bytes and check it against the record.

    What is recomputable, and what is not. ``raw_b64`` holds the *inner* application payload - the
    boundary decodes the envelope before it records - so it authenticates ``raw_sha256`` and
    ``raw_len`` exactly. ``observed.payload_sha256`` and ``observed.payload_len`` describe the wire
    bytes as delivered, and those bytes are not retained: the journal records their digest but not
    the bytes themselves. Hashing the inner payload and comparing it with the wire digest therefore
    proves nothing, and this check is arranged so that it never appears to have done so.
    """
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    b64_field = spec.get("b64_field", "raw_b64")
    sha_field = spec.get("sha_field", "raw_sha256")
    len_field = spec.get("len_field", "raw_len")
    wire_sha_field = spec.get("wire_sha_field", "observed.payload_sha256")
    wire_len_field = spec.get("wire_len_field", "observed.payload_len")
    want_sha, want_len = spec.get("expect_sha256"), spec.get("expect_length")
    problems: list[str] = []
    checked = 0
    for r in rows:
        seq = r.get("seq")
        b64 = _walk(r, b64_field)
        if not isinstance(b64, str) or not b64:
            problems.append(f"record seq {seq} carries no transported payload bytes")
            continue
        try:
            data = base64.b64decode(b64, validate=True)
        except Exception as exc:
            problems.append(f"record seq {seq} payload is not valid base64: {exc}")
            continue
        digest = hashlib.sha256(data).hexdigest()
        checked += 1
        declared_sha = _walk(r, sha_field)
        if declared_sha in (None, ""):
            problems.append(f"record seq {seq} declares no digest at {sha_field}")
        elif declared_sha != digest:
            problems.append(f"record seq {seq} {sha_field} {declared_sha!r} != recomputed {digest!r}")
        declared_len = _walk(r, len_field)
        if declared_len is None:
            problems.append(f"record seq {seq} declares no length at {len_field}")
        elif int(declared_len) != len(data):
            problems.append(f"record seq {seq} {len_field} {declared_len!r} != recomputed {len(data)}")
        # The wire digests are required to be present and well-formed, and are explicitly *not*
        # recomputed: the bytes they describe are not in the artifact.
        for field in (wire_sha_field, wire_len_field):
            value = _walk(r, field)
            if value in (None, "", {}):
                problems.append(
                    f"record seq {seq} records no wire observation at {field}; the delivered bytes "
                    f"are unattested")
        if want_sha is not None and digest != want_sha:
            problems.append(f"record seq {seq} payload digest {digest!r} != expected {want_sha!r}")
        if want_len is not None and len(data) != int(want_len):
            problems.append(f"record seq {seq} payload length {len(data)} != expected {want_len}")
    if not checked:
        problems.append("no payload was available to hash; the claim is unverified")
    return problems


#: What each check can and cannot establish, recorded with every verdict so a satisfied check is never
#: read as a stronger claim than it is.
CHECK_SCOPE = {
    "payload_identity":
        "inner payload bytes recomputed from raw_b64 and matched against raw_sha256/raw_len; the wire "
        "bytes and their observed.payload_sha256/len are not retained by the artifact and are NOT "
        "recomputed",
    "topic_identity":
        "originating and rewritten receiver topics read from the record and required to be present "
        "and distinct; the broker's rewrite itself is not re-executed",
    "principal": "principal read from the accepted trusted context in the record",
    "boundary_decision": "admission and stage read from the record's own decision",
    "journal_occurrence": "occurrences counted in the artifact; absence is only meaningful where the "
                          "journal was readable",
    "puback": "reason code read from the record, not captured from the wire by this check",
    "profile": "profile read from the record",
    "retention": "elapsed/limit relation read from the record",
    "reconnect": "session identities compared within the record",
}



def check_boundary_decision(doc: Any, spec: dict[str, Any]) -> list[str]:
    """A refusal must name the stage that produced it; a bare ``False`` explains nothing."""
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    admitted_field = spec.get("admitted_field", "decision.admitted")
    stage_field = spec.get("stage_field", "decision.stage")
    want = spec.get("expect_admitted")
    want_stage = spec.get("expect_stage")
    problems: list[str] = []
    for r in rows:
        admitted = _walk(r, admitted_field)
        stage = _walk(r, stage_field)
        if admitted is None:
            problems.append(f"record seq {r.get('seq')} records no admission outcome")
            continue
        if want is not None and admitted is not want:
            problems.append(
                f"record seq {r.get('seq')} admitted {admitted!r} != expected {want!r}")
        if admitted is False and not stage:
            problems.append(
                f"record seq {r.get('seq')} refuses without an attributable boundary stage")
        if want_stage is not None and stage != want_stage:
            problems.append(f"record seq {r.get('seq')} stage {stage!r} != expected {want_stage!r}")
    return problems



def check_journal_occurrence(doc: Any, spec: dict[str, Any]) -> list[str]:
    """Count the records of the declared type and compare with the declared count.

    Zero is a legitimate expectation - "the receiver never saw it" - but only when the journal was
    readable and the absence was counted, so an unreadable or empty journal cannot silently satisfy
    a claim of absence.
    """
    rows = select(doc, spec)
    if not doc:
        return ["journal is empty; absence cannot be distinguished from a failed journal"]
    want = spec.get("expect_count")
    if want is not None and len(rows) != int(want):
        return [f"journal holds {len(rows)} record(s) of the declared type, expected {want}"]
    if spec.get("expect_nonempty") and not rows:
        return ["journal holds no record of the declared type"]
    return []



def check_puback(doc: Any, spec: dict[str, Any]) -> list[str]:
    """The PUBACK reason code must be the one the claim depends on.

    135 is an authorization refusal, 16 is "no matching subscribers", and 0 is broker acceptance of
    the publish. Treating any of them as interchangeable is exactly the mistake this keeps visible.
    """
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    field = spec.get("field", "puback_reason_code")
    want = spec.get("expect")
    forbidden = set(spec.get("forbid") or [])
    problems: list[str] = []
    codes = []
    for r in rows:
        code = _walk(r, field)
        if code is None:
            problems.append(f"record seq {r.get('seq')} carries no PUBACK reason code")
            continue
        codes.append(code)
        if want is not None and int(code) != int(want):
            problems.append(f"record seq {r.get('seq')} PUBACK {code!r} != expected {want!r}")
        if int(code) in forbidden:
            problems.append(f"record seq {r.get('seq')} PUBACK {code!r} is forbidden here")
    if want is not None and not codes:
        problems.append("no PUBACK reason code was available to check")
    return problems



def check_profile(doc: Any, spec: dict[str, Any]) -> list[str]:
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    field = spec.get("field", "mode")
    want = spec.get("expect")
    values = {_walk(r, field) for r in rows}
    problems = [f"record seq {r.get('seq')} carries no profile at {field}"
                for r in rows if _walk(r, field) in (None, "")]
    if want is not None and values != {want}:
        problems.append(f"profiles {sorted(map(str, values))} != expected {want!r}")
    return problems



def check_retention(doc: Any, spec: dict[str, Any]) -> list[str]:
    """Retention must be an elapsed/limit relation, not a boolean someone asserted."""
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    elapsed_field = spec.get("elapsed_field", "elapsed_s")
    limit_field = spec.get("limit_field", "limit_s")
    want_expired = spec.get("expect_expired")
    problems: list[str] = []
    for r in rows:
        elapsed, limit = _walk(r, elapsed_field), _walk(r, limit_field)
        if not isinstance(elapsed, (int, float)) or not isinstance(limit, (int, float)):
            problems.append(f"record seq {r.get('seq')} carries no comparable elapsed/limit values")
            continue
        if want_expired is not None and (elapsed > limit) is not want_expired:
            problems.append(
                f"record seq {r.get('seq')} elapsed={elapsed} limit={limit} does not express "
                f"expired={want_expired}")
    return problems



def check_reconnect(doc: Any, spec: dict[str, Any]) -> list[str]:
    """Reconnection must be evidenced by distinct session identities, not by a counter alone."""
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    field = spec.get("field", "decision.trusted.trusted_session_id")
    ids = [_walk(r, field) for r in rows]
    problems = [f"record seq {r.get('seq')} carries no session identity"
                for r in rows if _walk(r, field) in (None, "")]
    want = spec.get("expect_distinct")
    if want is not None and len({i for i in ids if i}) != int(want):
        problems.append(
            f"distinct session identities {len({i for i in ids if i})} != expected {want}")
    return problems


def check_principal_set(doc: Any, spec: dict[str, Any]) -> list[str]:
    """The journal's principal population must be exactly the declared one, per case.

    A single ``expect`` principal is wrong for a journal that deliberately carries a second,
    authenticated-but-wrong principal: it refused the very case the control exists to record. But
    "any principal is fine" is equally wrong, so the exact multiset is declared and counted.
    """
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    field = spec.get("field", "decision.trusted.trusted_principal")
    want = spec.get("expect_counts") or {}
    counts: dict[str, int] = {}
    for r in rows:
        value = _walk(r, field)
        if value in (None, ""):
            return [f"record seq {r.get('seq')} carries no principal at {field}"]
        counts[value] = counts.get(value, 0) + 1
    if counts != want:
        return [f"principal population {counts} != expected {want}"]
    return []


def check_retention_decision(doc: Any, spec: dict[str, Any]) -> list[str]:
    """Retention must be decided from the broker-derived retain flag, with an attributable stage.

    The generic ``retention`` check reads ``elapsed_s``/``limit_s``, which a policy-refusal journal
    does not carry: a retained message refused by policy is not an expiry observation. What the
    journal does carry is the decision, the stage and the broker's own retain flag, and those are
    what this reads. A positive sentinel is required where the claim is that retention policy, not
    transport failure, produced the refusal.
    """
    rows = select(doc, spec)
    if not rows:
        return ["journal holds no record of the declared type"]
    admitted_field = spec.get("admitted_field", "decision.admitted")
    stage_field = spec.get("stage_field", "decision.stage")
    retain_field = spec.get("broker_retain_field", "decision.transport.broker_retain")
    problems: list[str] = []
    admitted_seen = False
    for r in rows:
        admitted = _walk(r, admitted_field)
        stage = _walk(r, stage_field)
        retain = _walk(r, retain_field)
        if admitted is None:
            problems.append(f"record seq {r.get('seq')} records no admission outcome")
            continue
        if admitted is True:
            admitted_seen = True
        if spec.get("require_broker_retain_boolean") and not isinstance(retain, bool):
            problems.append(
                f"record seq {r.get('seq')} carries no Boolean broker-derived retain flag "
                f"at {retain_field}")
        if admitted is False and stage == "trusted_context.transport_policy_retain" \
                and retain is not True:
            problems.append(
                f"record seq {r.get('seq')} refuses at the retention-policy stage without a "
                "broker-derived retained message")
    if spec.get("require_positive_sentinel") and not admitted_seen:
        problems.append("journal holds no admitted positive sentinel")
    return problems


CHECKS: dict[str, Callable[[Any, dict[str, Any]], list[str]]] = {
    "principal": check_principal,
    "principal_set": check_principal_set,
    "topic_identity": check_topic_identity,
    "payload_identity": check_payload_identity,
    "boundary_decision": check_boundary_decision,
    "journal_occurrence": check_journal_occurrence,
    "puback": check_puback,
    "profile": check_profile,
    "retention": check_retention,
    "retention_decision": check_retention_decision,
    "reconnect": check_reconnect,
}



def run_artifact_checks(run_dir: Path, rel: str,
                        checks: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Apply ``checks`` to one artifact. Returns ``(problems, unknown_check_names)``.

    An unknown check name is a problem, never a skip: a typo in the manifest must not quietly reduce
    a control's evidence to nothing.
    """
    path = resolve_artifact(run_dir, rel)
    if path is None:
        return ["artifact path escapes the run directory"], []
    if not path.is_file():
        return ["artifact is absent"], []
    try:
        records = load_records(path)
    except Exception as exc:  # a required artifact that cannot be parsed is not evidence
        return [f"artifact is not readable as records: {type(exc).__name__}: {exc}"], []
    problems: list[str] = []
    unknown: list[str] = []
    for spec in checks:
        name = spec.get("check")
        fn = CHECKS.get(name)
        if fn is None:
            unknown.append(str(name))
            continue
        problems.extend(f"{name}: {p}" for p in fn(records, spec))
    return problems, unknown
