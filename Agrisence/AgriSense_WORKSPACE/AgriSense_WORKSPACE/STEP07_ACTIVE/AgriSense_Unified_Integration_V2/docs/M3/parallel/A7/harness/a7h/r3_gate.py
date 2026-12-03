"""A7-CP01-R3-A: the mandatory fail-closed entry gate.

This module is the single connected precondition gate for runtime-dependent dispatch. It is
deliberately *not* a collection of helpers: ``EntryGate.evaluate()`` runs every mandatory check in
order, stops at the first failure, and returns a result whose ``allowed`` field is the only thing the
runner consults before it is permitted to start a broker, a receiver or a test producer.

Design constraints taken from the R3 assignment:

* The expected candidate identity is supplied by an explicit assignment record. It is never derived
  from whatever happens to be checked out (R3-A/A1). A syntactically valid digest proves nothing.
* A caller-supplied string is never trusted as execution authority. ``/tmp/a7cp01_root_path`` is
  explicitly rejected as authority; a supplied path must pass every validation itself (R3-A/A3).
* Every failure carries a distinct machine-readable reason code so a causal negative control can
  assert the *specific* cause rather than merely a nonzero exit (R3-A/A5).
* Checks are re-runnable at mandatory boundaries and after execution (R3-A/A2).

The finite supported threat boundary is stated in ``THREAT_BOUNDARY`` below. This gate does not and
cannot defend against a hostile same-UID process racing the executor between a check and its use.
"""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

# ---------------------------------------------------------------------------
# reason codes
# ---------------------------------------------------------------------------
R_OK = "OK"

R_REPO_ROOT_UNEXPECTED = "REPO_ROOT_UNEXPECTED"
R_ORIGIN_UNEXPECTED = "ORIGIN_UNEXPECTED"
R_BRANCH_UNEXPECTED = "BRANCH_UNEXPECTED"
R_PUBLICATION_TARGET_UNEXPECTED = "PUBLICATION_TARGET_UNEXPECTED"
R_ASSIGNMENT_MISSING = "ASSIGNMENT_MISSING"
R_CANDIDATE_MISMATCH = "CANDIDATE_MISMATCH"
R_CANDIDATE_TREE_MISMATCH = "CANDIDATE_TREE_MISMATCH"
R_CANDIDATE_PARENT_MISMATCH = "CANDIDATE_PARENT_MISMATCH"
R_CANDIDATE_ANCESTRY_FAILED = "CANDIDATE_ANCESTRY_FAILED"
R_WRITE_SCOPE_UNEXPECTED = "WRITE_SCOPE_UNEXPECTED"
R_PROTECTED_REFERENCE_MISMATCH = "PROTECTED_REFERENCE_MISMATCH"
R_STRAY_REFERENCE_MISMATCH = "STRAY_REFERENCE_MISMATCH"

R_DIRTY_TRACKED_SOURCE = "DIRTY_TRACKED_SOURCE"
R_DIRTY_STAGED_SOURCE = "DIRTY_STAGED_SOURCE"
R_UNTRACKED_SOURCE_PRESENT = "UNTRACKED_SOURCE_PRESENT"
R_UNCONTROLLED_IGNORED_OUTPUT = "UNCONTROLLED_IGNORED_OUTPUT"
R_SOURCE_INVENTORY_MISMATCH = "SOURCE_INVENTORY_MISMATCH"
R_MISSING_MANDATORY_SOURCE_RECORD = "MISSING_MANDATORY_SOURCE_RECORD"

R_INVALID_PRIVATE_ROOT = "INVALID_PRIVATE_ROOT"
R_RUN_ROOT_REUSE = "RUN_ROOT_REUSE"

R_RUNTIME_UNAVAILABLE = "RUNTIME_UNAVAILABLE"
R_RUNTIME_VERSION_MISMATCH = "RUNTIME_VERSION_MISMATCH"
R_RUNTIME_ARTIFACT_MISMATCH = "RUNTIME_ARTIFACT_MISMATCH"
R_RUNTIME_IMPORT_MISSING = "RUNTIME_IMPORT_MISSING"
R_ADAPTER_IDENTITY_MISMATCH = "ADAPTER_IDENTITY_MISMATCH"
R_RUNTIME_QUALIFICATION_FAILED = "RUNTIME_QUALIFICATION_FAILED"

THREAT_BOUNDARY = (
    "Finite supported boundary: this gate detects accidental, stale, substituted or misconfigured "
    "execution environments whose state is stable across the check and the use. It does not defend "
    "against a hostile process running as the same unlocked uid that mutates paths between a check "
    "and its use, nor against a compromised kernel, nor against an executor that deliberately "
    "misreports observations. No universal hostile same-UID race prevention is claimed."
)


def _run(args: list[str], cwd: Path | None = None) -> tuple[int, str]:
    proc = subprocess.run(
        args, cwd=str(cwd) if cwd else None, capture_output=True, text=True, timeout=120
    )
    return proc.returncode, (proc.stdout if proc.stdout else "") + (
        proc.stderr if proc.stderr else ""
    )


# ---------------------------------------------------------------------------
# assignment
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Assignment:
    """The explicit, externally supplied expectations for one execution.

    Every field here must come from the authorization record, not from discovery. ``from_dict``
    refuses to fill in a missing mandatory field: an absent expectation is a failure, never a
    default.
    """

    repository: str
    origin: str
    branch: str
    publication_target: str
    candidate_head: str
    candidate_tree: str
    candidate_parent: str
    write_scope: str
    mode: str
    protected_refs: dict[str, str] = field(default_factory=dict)
    stray_ref: str = ""
    stray_ref_head: str = ""
    source_inventory_sha256: str = ""
    expected_runtime: dict[str, str] = field(default_factory=dict)

    MANDATORY = (
        "repository",
        "origin",
        "branch",
        "publication_target",
        "candidate_head",
        "candidate_tree",
        "candidate_parent",
        "write_scope",
        "mode",
    )

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Assignment":
        missing = [k for k in cls.MANDATORY if not raw.get(k)]
        if missing:
            raise ValueError(f"{R_ASSIGNMENT_MISSING}: {','.join(sorted(missing))}")
        return cls(
            repository=raw["repository"],
            origin=raw["origin"],
            branch=raw["branch"],
            publication_target=raw["publication_target"],
            candidate_head=raw["candidate_head"],
            candidate_tree=raw["candidate_tree"],
            candidate_parent=raw["candidate_parent"],
            write_scope=raw["write_scope"],
            mode=raw["mode"],
            protected_refs=dict(raw.get("protected_refs") or {}),
            stray_ref=raw.get("stray_ref", ""),
            stray_ref_head=raw.get("stray_ref_head", ""),
            source_inventory_sha256=raw.get("source_inventory_sha256", ""),
            expected_runtime=dict(raw.get("expected_runtime") or {}),
        )


# ---------------------------------------------------------------------------
# results
# ---------------------------------------------------------------------------
@dataclass
class CheckResult:
    check_id: str
    reason_code: str
    ok: bool
    observed: dict[str, Any] = field(default_factory=dict)
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "check_id": self.check_id,
            "ok": self.ok,
            "reason_code": self.reason_code,
            "detail": self.detail,
            "observed": self.observed,
        }


@dataclass
class GateResult:
    checks: list[CheckResult] = field(default_factory=list)
    allowed: bool = False
    failed_check: str | None = None
    reason_code: str = R_OK
    dispatch_attempted: bool = False
    dispatch_permitted: bool = False

    @property
    def exit_code(self) -> int:
        return 0 if self.allowed else 1

    def as_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "exit_code": self.exit_code,
            "failed_check": self.failed_check,
            "reason_code": self.reason_code,
            "dispatch_attempted": self.dispatch_attempted,
            "dispatch_permitted": self.dispatch_permitted,
            "checks": [c.as_dict() for c in self.checks],
        }


# ---------------------------------------------------------------------------
# source inventory
# ---------------------------------------------------------------------------
def source_inventory(repo_root: Path, scope: str) -> tuple[int, list[dict[str, str]]]:
    """Complete SHA-256 inventory of the committed executable source in ``scope``.

    Uses ``git ls-files -z`` so no path is silently dropped by whitespace or newline handling, and
    reads bytes from the *committed* object rather than the worktree, so the inventory describes the
    candidate and not local edits.
    """
    rc, out = _run(["git", "-C", str(repo_root), "ls-files", "-z", "--", scope])
    if rc != 0:
        raise RuntimeError(f"git ls-files failed: {out[:300]}")
    paths = [p for p in out.split("\0") if p]
    entries: list[dict[str, str]] = []
    for rel in sorted(paths):
        rrc, blob = _run_bytes(["git", "-C", str(repo_root), "show", f"HEAD:{rel}"])
        if rrc != 0:
            raise RuntimeError(f"cannot read committed blob for {rel}")
        import hashlib

        entries.append(
            {"path": rel, "bytes": str(len(blob)), "sha256": hashlib.sha256(blob).hexdigest()}
        )
    return len(entries), entries


def inventory_digest(entries: Iterable[dict[str, str]]) -> str:
    import hashlib

    h = hashlib.sha256()
    for e in entries:
        h.update(f"{e['sha256']}  {e['bytes']}  {e['path']}\n".encode())
    return h.hexdigest()


def _run_bytes(args: list[str]) -> tuple[int, bytes]:
    proc = subprocess.run(args, capture_output=True, timeout=120)
    return proc.returncode, proc.stdout


# ---------------------------------------------------------------------------
# gate
# ---------------------------------------------------------------------------
class EntryGate:
    """The connected mandatory entry gate.

    ``evaluate()`` runs checks in order, short-circuits on the first mandatory failure, and sets
    ``allowed`` only when every mandatory check passed. ``require()`` is the call site the runner
    uses: it raises ``GateRefused`` so there is no code path that can ignore a refusal.
    """

    def __init__(
        self,
        assignment: Assignment,
        *,
        repo_root: Path,
        toolchain_root: str | None,
        run_root: str | None,
        runtime_probe: Callable[[], dict[str, Any]] | None = None,
        remote_probe: Callable[[str], str | None] | None = None,
    ):
        self.assignment = assignment
        self.repo_root = repo_root
        self.toolchain_root = toolchain_root
        self.run_root = run_root
        self.runtime_probe = runtime_probe
        self.remote_probe = remote_probe or self._ls_remote

    # -- helpers ---------------------------------------------------------
    def _git(self, *args: str) -> tuple[int, str]:
        return _run(["git", "-C", str(self.repo_root), *args])

    def _ls_remote(self, ref: str) -> str | None:
        rc, out = self._git("ls-remote", "origin", ref)
        if rc != 0 or not out.strip():
            return None
        return out.split()[0]

    # -- individual mandatory checks -------------------------------------
    def check_repository(self) -> CheckResult:
        want = Path(self.assignment.repository)
        rc, top = self._git("rev-parse", "--show-toplevel")
        actual = Path(top.strip()) if rc == 0 and top.strip() else None
        obs = {"expected_root": str(want), "actual_root": str(actual) if actual else None}
        if actual is None or actual.name != want.name:
            return CheckResult("repository", R_REPO_ROOT_UNEXPECTED, False, obs,
                               "checked-out root is not the assigned repository")
        return CheckResult("repository", R_OK, True, obs)

    def check_origin(self) -> CheckResult:
        rc, out = self._git("config", "--get", "remote.origin.url")
        url = out.strip()
        expected = self.assignment.origin
        obs = {"expected": expected, "actual": _sanitize_url(url)}
        if rc != 0 or url.rstrip("/") != expected.rstrip("/"):
            return CheckResult("origin", R_ORIGIN_UNEXPECTED, False, obs,
                               "authenticated origin is not the assigned origin")
        return CheckResult("origin", R_OK, True, obs)

    def check_branch(self) -> CheckResult:
        rc, out = self._git("symbolic-ref", "--short", "HEAD")
        actual = out.strip() if rc == 0 else "DETACHED"
        obs = {"expected": self.assignment.branch, "actual": actual}
        if actual != self.assignment.branch:
            return CheckResult("branch", R_BRANCH_UNEXPECTED, False, obs,
                               "symbolic branch is not the assigned branch")
        return CheckResult("branch", R_OK, True, obs)

    def check_publication_target(self) -> CheckResult:
        tgt = self.assignment.publication_target
        allowed = {f"refs/heads/{self.assignment.branch}"}
        obs = {"target": tgt, "allowed": sorted(allowed)}
        if tgt not in allowed:
            return CheckResult("publication_target", R_PUBLICATION_TARGET_UNEXPECTED, False, obs,
                               "publication target is not the literal approved ref")
        return CheckResult("publication_target", R_OK, True, obs)

    def check_candidate(self) -> CheckResult:
        a = self.assignment
        rc_h, head = self._git("rev-parse", "HEAD")
        rc_t, tree = self._git("rev-parse", "HEAD^{tree}")
        rc_p, parent = self._git("rev-parse", "HEAD^")
        head, tree, parent = head.strip(), tree.strip(), parent.strip()
        obs = {
            "expected_head": a.candidate_head, "actual_head": head,
            "expected_tree": a.candidate_tree, "actual_tree": tree,
            "expected_parent": a.candidate_parent, "actual_parent": parent,
        }
        if rc_h != 0 or head != a.candidate_head:
            return CheckResult("candidate_head", R_CANDIDATE_MISMATCH, False, obs,
                               "checked-out HEAD is not the explicit expected candidate")
        if rc_t != 0 or tree != a.candidate_tree:
            return CheckResult("candidate_tree", R_CANDIDATE_TREE_MISMATCH, False, obs,
                               "candidate tree does not match the expected tree")
        if rc_p != 0 or parent != a.candidate_parent:
            return CheckResult("candidate_parent", R_CANDIDATE_PARENT_MISMATCH, False, obs,
                               "candidate parent does not match the expected parent")
        return CheckResult("candidate", R_OK, True, obs)

    def check_ancestry(self) -> CheckResult:
        rc, _ = self._git("merge-base", "--is-ancestor", self.assignment.candidate_parent, "HEAD")
        obs = {"ancestor": self.assignment.candidate_parent, "exit": rc}
        if rc != 0:
            return CheckResult("ancestry", R_CANDIDATE_ANCESTRY_FAILED, False, obs,
                               "expected candidate ancestry is not satisfied")
        return CheckResult("ancestry", R_OK, True, obs)

    def check_write_scope(self) -> CheckResult:
        scope = self.assignment.write_scope
        abs_scope = (self.repo_root / scope).resolve()
        in_tree = str(abs_scope).startswith(str(self.repo_root.resolve()))
        obs = {"scope": scope, "absolute": str(abs_scope), "inside_repository": in_tree}
        if ".." in Path(scope).parts or not in_tree:
            return CheckResult("write_scope", R_WRITE_SCOPE_UNEXPECTED, False, obs,
                               "authorized write scope escapes the repository")
        return CheckResult("write_scope", R_OK, True, obs)

    def check_protected_refs(self) -> CheckResult:
        mismatches = {}
        observed = {}
        for ref, expected in sorted(self.assignment.protected_refs.items()):
            actual = self.remote_probe(f"refs/heads/{ref}")
            observed[ref] = actual
            if actual != expected:
                mismatches[ref] = {"expected": expected, "actual": actual}
        obs = {"observed": observed, "mismatches": mismatches}
        if mismatches:
            return CheckResult("protected_refs", R_PROTECTED_REFERENCE_MISMATCH, False, obs,
                               "a protected reference does not match its frozen identity")
        return CheckResult("protected_refs", R_OK, True, obs)

    def check_stray_ref(self) -> CheckResult:
        if not self.assignment.stray_ref:
            return CheckResult("stray_ref", R_OK, True, {"skipped": "no stray ref assigned"})
        actual = self.remote_probe(self.assignment.stray_ref)
        obs = {"ref": self.assignment.stray_ref,
               "expected": self.assignment.stray_ref_head, "actual": actual}
        if actual != self.assignment.stray_ref_head:
            return CheckResult("stray_ref", R_STRAY_REFERENCE_MISMATCH, False, obs,
                               "stray reference moved; stopping rather than continuing")
        return CheckResult("stray_ref", R_OK, True, obs)

    def check_source_integrity(self) -> CheckResult:
        rc_t, tracked = self._git("diff", "--name-only", "-z", "HEAD")
        rc_s, staged = self._git("diff", "--cached", "--name-only", "-z")
        rc_u, untracked = self._git("ls-files", "-z", "--others", "--exclude-standard")
        rc_i, ignored = self._git("ls-files", "-z", "--others", "--ignored", "--exclude-standard")
        tracked_dirty = [p for p in tracked.split("\0") if p]
        staged = [p for p in staged.split("\0") if p]
        untracked = [p for p in untracked.split("\0") if p]
        ignored = [p for p in ignored.split("\0") if p]
        obs = {
            "dirty_tracked": tracked_dirty, "dirty_staged": staged,
            "untracked": untracked, "ignored": ignored,
        }
        if tracked_dirty:
            return CheckResult("source_integrity", R_DIRTY_TRACKED_SOURCE, False, obs,
                               "tracked source differs from the committed candidate")
        if staged:
            return CheckResult("source_integrity", R_DIRTY_STAGED_SOURCE, False, obs,
                               "staged changes are present; the candidate is not what would execute")
        if untracked:
            return CheckResult("source_integrity", R_UNTRACKED_SOURCE_PRESENT, False, obs,
                               "untracked source is present and is not part of the candidate")
        # Ignored outputs are permitted only when they are declared, never silently.
        undeclared = [p for p in ignored if not _ignored_allowed(p)]
        if undeclared:
            return CheckResult("source_integrity", "UNCONTROLLED_IGNORED_OUTPUT", False,
                               {**obs, "undeclared": undeclared},
                               "ignored files could substitute executable content")
        return CheckResult("source_integrity", R_OK, True, obs)

    def check_source_inventory(self) -> CheckResult:
        try:
            count, entries = source_inventory(self.repo_root, self.assignment.write_scope)
        except Exception as exc:  # recorded, never hidden
            return CheckResult("source_inventory", R_SOURCE_INVENTORY_MISMATCH, False,
                               {"error": f"{type(exc).__name__}: {exc}"},
                               "committed source inventory could not be produced")
        digest = inventory_digest(entries)
        obs = {"file_count": count, "inventory_sha256": digest,
               "expected": self.assignment.source_inventory_sha256 or None}
        if count == 0:
            return CheckResult("source_inventory", R_MISSING_MANDATORY_SOURCE_RECORD, False, obs,
                               "committed executable source inventory is empty")
        if self.assignment.source_inventory_sha256 and digest != self.assignment.source_inventory_sha256:
            return CheckResult("source_inventory", R_SOURCE_INVENTORY_MISMATCH, False, obs,
                               "committed source inventory digest does not match the assignment")
        return CheckResult("source_inventory", R_OK, True, obs)

    def check_private_assignment(self) -> CheckResult:
        sys.path.insert(0, str(self.repo_root / self.assignment.write_scope / "harness"))
        from a7h import private_root  # noqa: PLC0415 - path set above is the accepted module

        obs: dict[str, Any] = {}
        for kind, raw in self._required_roots():
            if not raw:
                return CheckResult("private_assignment", R_INVALID_PRIVATE_ROOT, False,
                                   {**obs, "kind": kind, "raw": None},
                                   f"{kind} root was not explicitly supplied")
            if "/tmp/a7cp01_root_path" in str(raw):
                return CheckResult("private_assignment", R_INVALID_PRIVATE_ROOT, False,
                                   {**obs, "kind": kind, "raw": str(raw)},
                                   "a pointer file is not execution authority")
            try:
                private_root.validate_root(str(raw), kind)
            except Exception as exc:
                return CheckResult("private_assignment", R_INVALID_PRIVATE_ROOT, False,
                                   {**obs, "kind": kind, "raw": str(raw),
                                    "error": f"{type(exc).__name__}: {exc}"},
                                   f"{kind} root failed private-root validation")
            obs[kind] = str(raw)
        return CheckResult("private_assignment", R_OK, True, obs)

    def _required_roots(self) -> tuple[tuple[str, str | None], ...]:
        """Which private roots this mode genuinely requires.

        A host-only run dispatches no broker, no receiver and no runtime-dependent work, so a
        toolchain root is not merely unnecessary but must *not* be fabricated to satisfy a check.
        Recording the actual requirement per mode keeps the gate honest in both directions: it
        refuses a missing root where one is needed, and it does not demand a root where none is.
        """
        if self.assignment.mode == "host-only":
            return (("run", self.run_root),)
        return (("toolchain", self.toolchain_root), ("run", self.run_root))

    def check_runtime_identity(self) -> CheckResult:
        if self.runtime_probe is None:
            return CheckResult("runtime_identity", R_RUNTIME_UNAVAILABLE, False, {},
                               "no runtime probe was supplied to the gate")
        try:
            obs = self.runtime_probe()
        except Exception as exc:
            return CheckResult("runtime_identity", R_RUNTIME_QUALIFICATION_FAILED, False,
                               {"error": f"{type(exc).__name__}: {exc}"},
                               "runtime qualification probe raised")
        expected = self.assignment.expected_runtime
        if not obs.get("qualified"):
            return CheckResult("runtime_identity", R_RUNTIME_QUALIFICATION_FAILED, False, obs,
                               "runtime did not qualify")
        for key, want in sorted(expected.items()):
            if str(obs.get(key)) != str(want):
                return CheckResult("runtime_identity", R_RUNTIME_VERSION_MISMATCH, False,
                                   {**obs, "mismatched_key": key, "expected": want},
                                   "runtime version or identity differs from the assignment")
        return CheckResult("runtime_identity", R_OK, True, obs)

    # -- orchestration ---------------------------------------------------
    MANDATORY_CHECKS = (
        "repository",
        "origin",
        "branch",
        "publication_target",
        "candidate",
        "ancestry",
        "write_scope",
        "protected_refs",
        "stray_ref",
        "source_integrity",
        "source_inventory",
        "private_assignment",
        "runtime_identity",
    )

    def evaluate(self, *, include_runtime: bool = True) -> GateResult:
        result = GateResult()
        order = self.MANDATORY_CHECKS if include_runtime else tuple(
            c for c in self.MANDATORY_CHECKS if c != "runtime_identity"
        )
        for name in order:
            check = getattr(self, f"check_{name}")()
            result.checks.append(check)
            if not check.ok:
                result.allowed = False
                result.failed_check = check.check_id
                result.reason_code = check.reason_code
                return result
        result.allowed = True
        result.reason_code = R_OK
        return result

    def require(self, *, include_runtime: bool = True) -> GateResult:
        """Evaluate and raise on refusal. This is the only entry point the runner may use."""
        result = self.evaluate(include_runtime=include_runtime)
        result.dispatch_attempted = True
        if not result.allowed:
            result.dispatch_permitted = False
            raise GateRefused(result)
        result.dispatch_permitted = True
        return result


class GateRefused(RuntimeError):
    """Raised when the entry gate refuses dispatch. Carries the precise causal reason."""

    def __init__(self, result: GateResult):
        super().__init__(f"{result.reason_code} at check {result.failed_check}")
        self.result = result


#: Evidence extensions a run may legitimately produce in flight. Nothing executable appears here
#: on purpose: the ignore rule must not become a way to hide runnable content from the gate.
_EVIDENCE_EXTENSIONS = frozenset({
    ".json", ".jsonl", ".txt", ".md", ".sha256", ".log", ".out",
})
_EVIDENCE_NAMES = frozenset({"MANIFEST.sha256"})


def _in_flight_evidence(rel: str) -> bool:
    """True for a path that is an in-flight run evidence artifact and nothing else.

    The check is deliberately narrow and content-shaped rather than prefix-only. A predicate of the
    form "starts with the evidence directory" would let an attacker place an executable script there
    and have it ignored; requiring both the run-directory shape and a non-executable extension keeps
    the exception from becoming a substitution channel.
    """
    path = Path(rel)
    parts = path.parts
    marker = ("development", "r3_authoritative_runner_engineering", "bounded_readiness")
    if marker not in [tuple(parts[i:i + len(marker)]) for i in range(len(parts))]:
        return False
    try:
        idx = next(i for i in range(len(parts))
                   if tuple(parts[i:i + len(marker)]) == marker)
    except StopIteration:
        return False
    rest = parts[idx + len(marker):]
    if not rest:
        return False
    run_segment = rest[0]
    if not run_segment.startswith("a7cp01-run."):
        return False
    name = path.name
    if name in _EVIDENCE_NAMES:
        return True
    return path.suffix in _EVIDENCE_EXTENSIONS


def _ignored_allowed(rel: str) -> bool:
    """Ignored paths that may legitimately exist without substituting executable source.

    Python bytecode caches and pytest caches qualify. In-flight run evidence qualifies only under
    the narrow :func:`_in_flight_evidence` predicate. Anything else ignored is treated as an
    uncontrolled substitution channel and fails the gate.
    """
    parts = Path(rel).parts
    if any(p in {"__pycache__", ".pytest_cache"} for p in parts):
        return True
    if rel.endswith(".pyc"):
        return True
    return _in_flight_evidence(rel)


def _sanitize_url(url: str) -> str:
    return re.sub(r"(https://)[^@]*@", r"\1<redacted>@", url)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1:
        print("usage: python3 -m a7h.r3_gate <assignment.json>", file=sys.stderr)
        return 64
    raw = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    assignment = Assignment.from_dict(raw)
    repo_root = Path(raw["repo_root"])
    gate = EntryGate(
        assignment,
        repo_root=repo_root,
        toolchain_root=os.environ.get("A7_TOOLCHAIN_ROOT"),
        run_root=os.environ.get("A7_RUN_ROOT"),
    )
    result = gate.evaluate(include_runtime=False)
    print(json.dumps(result.as_dict(), indent=2))
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
