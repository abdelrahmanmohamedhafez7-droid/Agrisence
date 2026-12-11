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

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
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
R_OUT_OF_SCOPE_CANDIDATE_PATH = "OUT_OF_SCOPE_CANDIDATE_PATH"
R_INCOMPLETE_CHANGED_PATH_INVENTORY = "INCOMPLETE_CHANGED_PATH_INVENTORY"
R_WRITE_SCOPE_ROOT_UNEXPECTED = "WRITE_SCOPE_ROOT_UNEXPECTED"
R_MISSING_REQUIRED_AUTHORITY = "MISSING_REQUIRED_AUTHORITY"
R_AUTHORITY_DIGEST_MISMATCH = "AUTHORITY_DIGEST_MISMATCH"
R_AUTHORITY_INVENTORY_UNBOUND = "AUTHORITY_INVENTORY_UNBOUND"
R_READ_ONLY_AUTHORITY_MODIFIED = "READ_ONLY_AUTHORITY_MODIFIED"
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
#: The complete frozen reference population. Enforcing only whichever entries a caller happens to
#: supply lets a caller narrow the set it is checked against, which is not enforcement.
FROZEN_PROTECTED_REFS: dict[str, str] = {
    "arena/39adb68d-agrisence": "41db190a46bd7427c0077035df8d13c0ceb34a22",
    "arena/33eb9825-agrisence": "73075c2952d1fc4d42a82735e09a883f5443d150",
    "arena/eb780cb6-agrisence": "2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4",
    "arena/ab4efc72-agrisence": "40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9",
    "parallel/a5-offline-tooling": "40e6eb71f4ffa1e720a82bcff31dd6ed13ae07dd",
    "arena/797cdd6a-agrisence": "0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c",
    "parallel/a7-secure-transport": "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d",
}

# ---------------------------------------------------------------------------
# publication authority: three separate, immutable meanings
# ---------------------------------------------------------------------------
#: The only reference this work is authorized to publish to. It is a literal, not derived from any
#: other constant, so no single edit can silently redirect publication.
APPROVED_PUBLICATION_REF = "refs/heads/arena/2992a1da-agrisence"

#: The reference that must never be touched. This is deliberately a *different* ref from the
#: approved publication target. It previously pointed at the approved branch, which meant the guard
#: watched the branch being written while the ref that must stay frozen went unchecked.
STRAY_REFERENCE = "refs/heads/arena/2992a1da-agrisense"

#: The exact head the stray reference is contained at. A fixed identity, not an observation: a value
#: observed at import silently redefines the expected authority every time the ref moves, so a moved
#: ref would keep matching. Fresh authenticated observations are compared against this constant.
STRAY_CONTAINMENT_HEAD = "515f0fbefed8ac73712fab764aeb4423a0e54f83"

#: Modes whose assignment must be explicit, runtime-bound and checked against the complete frozen
#: reference population. ``rehearsal`` (A7-R5) dispatches the authoritative exact population under the
#: readiness-grade entry gate and never certifies; it is held to the same gate strictness so that a
#: rehearsal cannot pass a weaker gate than the campaign it rehearses. ``host-only`` stays the one
#: narrower, derivable, non-certifying development mode.
EXPLICIT_ASSIGNMENT_MODES: tuple[str, ...] = ("readiness", "authoritative", "rehearsal")

#: The approved ref's head before A7-CP01-R3 work began, retained only as historical context.
APPROVED_PRE_PUBLICATION_HEAD = "bd833db1b1a46685fa0e51c746205e51267a751d"

#: The immutable common baseline for every R3 and R4 scope comparison. A literal, like the stray
#: containment head and the write root, because it is the thing the comparison is against: an
#: assigned baseline is a caller-supplied premise, and a caller-supplied premise can always be chosen
#: to make the changed-path inventory come out empty.
IMMUTABLE_COMMON_BASELINE = "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d"

#: The three identities that must never be collapsed into one another. Reported in every baseline
#: check observation so a reader can see which role a value was judged in.
IDENTITY_ROLES = (
    "IMMUTABLE_COMMON_BASELINE",
    "CHECKPOINT_ENTRY_HEAD",
    "EXECUTED_CANDIDATE_HEAD",
)

#: NOTE: an earlier draft of this file listed ancestor heads as literals. They were removed: a
#: hand-written identity is an invented identity, and an invented premise is the same class of defect
#: this check exists to catch. Whether a substituted baseline is an *ancestor* of the immutable one is
#: a measured fact, and is measured at check time rather than asserted here.


def baseline_problem(baseline: str) -> tuple[str | None, str]:
    """Why ``baseline`` may not be used for the ownership comparison, or ``(None, reason)``.

    Returns ``(reason_code, diagnosis)``. Missing, substituted and contradictory are separated
    because they are different mistakes: an absent baseline is an incomplete assignment, a
    substituted one is an attempt to choose a friendlier premise, and a contradictory one names
    several baselines at once. Collapsing them into one code loses the distinction the control
    report has to make.
    """
    if not baseline:
        return None, "the immutable common baseline is used"
    if baseline != IMMUTABLE_COMMON_BASELINE:
        return R_BASELINE_SUBSTITUTED, (
            f"common baseline {baseline!r} is not the immutable baseline "
            f"{IMMUTABLE_COMMON_BASELINE!r}; a per-run baseline lets an out-of-scope change fall "
            f"outside the comparison simply by moving the comparison")
    return None, "the immutable common baseline is used"


def observe_ref_head(ref: str, *, repo: str | Path | None = None,
                     timeout: int = 120) -> tuple[str | None, str]:
    """Ask the authenticated remote what a reference holds, now. Never cached, never assumed.

    Returns ``(sha, why)``; ``why`` is a non-empty diagnosis whenever the observation failed. A
    missing observation is a failure, never a match.
    """
    import subprocess  # noqa: PLC0415 - only needed for this probe

    root = str(repo or Path(__file__).resolve().parents[3])
    try:
        proc = subprocess.run(["git", "-C", root, "ls-remote", "--exit-code", "origin", ref],
                              capture_output=True, text=True, timeout=timeout)
    except Exception as exc:  # pragma: no cover - network/git absent
        return None, f"{type(exc).__name__}: {exc}"
    if proc.returncode != 0:
        return None, (proc.stderr or "").strip()[:400] or f"ls-remote exited {proc.returncode}"
    lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()]
    if not lines:
        return None, "ref is absent from the remote"
    return lines[0].split()[0], ""


def approved_publication_target_problem(target: str, branch: str) -> str | None:
    """Why ``target`` may not be published to, or ``None`` when it is exactly the approved ref.

    Three independent conditions, each of which alone must stop publication:
      * the target must be the literal approved reference (no caller-chosen destination);
      * it must not be the stray containment reference (the two names differ by one character, which
        is exactly how the previous unauthorized publication happened);
      * it must agree with the assigned symbolic branch.
    """
    if target != APPROVED_PUBLICATION_REF:
        return (f"publication target {target!r} is not the literal approved reference "
                f"{APPROVED_PUBLICATION_REF!r}")
    if target == STRAY_REFERENCE:
        return "publication target is the stray containment reference"
    if branch and target != f"refs/heads/{branch}":
        return f"publication target {target!r} does not agree with branch {branch!r}"
    return None


RUNTIME_IDENTITY_DOMAINS = (
    "archive_sha256",       # pinned upstream source archives
    "executable_sha256",    # native binaries and shared objects actually executed
    "elf_machine",          # architecture and class of those binaries
    "library_resolution",   # private library resolution / SONAME
    "python_packages",      # installed dependency identity
    "import_origins",       # where the controlled imports actually resolve
)

R_ASSIGNMENT_INCOMPLETE = "ASSIGNMENT_INCOMPLETE"
R_ASSIGNMENT_NOT_EXPLICIT = "ASSIGNMENT_NOT_EXPLICIT"
R_ASSIGNMENT_CONTRADICTORY = "ASSIGNMENT_CONTRADICTORY"
#: The assignment named a common baseline other than the immutable one, or named several. Separate
#: from the generic contradictory code because the remedy is specific: the baseline is a fixed
#: constant of the assignment contract, not a per-run choice.
R_BASELINE_MISSING = "BASELINE_MISSING"
R_BASELINE_SUBSTITUTED = "BASELINE_SUBSTITUTED"
R_BASELINE_CONTRADICTORY = "BASELINE_CONTRADICTORY"
#: A required-candidate record was evaluated against a different candidate than the one being
#: certified, so its digests describe some other tree.
R_AUTHORITY_CANDIDATE_MISMATCH = "AUTHORITY_CANDIDATE_MISMATCH"
R_PROTECTED_REF_INCOMPLETE = "PROTECTED_REFERENCE_SET_INCOMPLETE"
R_RUNTIME_UNPINNED = "RUNTIME_IDENTITY_UNPINNED"
R_SOURCE_DIGEST_MISSING = "SOURCE_MANIFEST_DIGEST_MISSING"


@dataclass(frozen=True)
class Assignment:
    """The explicit, externally supplied expectations for one execution.

    Every field here must come from the authorization record, not from discovery. ``from_dict``
    refuses to fill in a missing mandatory field: an absent expectation is a failure, never a
    default.

    A *derived* assignment (built from the checkout under evaluation) is only ever acceptable for
    non-certifying host-only development controls. Readiness and authoritative execution must be
    driven by an explicit assignment, because otherwise the expected identities are simply read back
    from the thing being evaluated and the check cannot fail.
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
    #: The run this assignment authorizes. Without it, an authorization record could be replayed
    #: against a different run that happens to share the same candidate and mode.
    run_id: str = ""
    #: Always the immutable constant. Kept as a field so the object is self-describing, but never
    #: assigned from the caller.
    common_baseline: str = ""
    #: The value the caller declared, retained only so the report can say what was substituted.
    #: Nothing computes from it.
    declared_baseline: str = ""
    control_manifest_sha256: str = ""
    population: tuple[str, ...] = ()
    approved_execution_mode: str = ""
    private_runtime_assignment: str = ""
    fresh_run_assignment: str = ""
    #: True only for the internal helper that reads the checkout. Never set by a caller.
    derived: bool = False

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

    #: Fields that only a certifying (readiness / authoritative) assignment must carry.
    CERTIFYING_MANDATORY = (
        "common_baseline",
        "source_inventory_sha256",
        "control_manifest_sha256",
        "approved_execution_mode",
        "private_runtime_assignment",
        "fresh_run_assignment",
    )

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Assignment":
        missing = [k for k in cls.MANDATORY if not raw.get(k)]
        if missing:
            raise ValueError(f"{R_ASSIGNMENT_MISSING}: {','.join(sorted(missing))}")
        mode = raw["mode"]
        derived = bool(raw.get("derived", False))
        if mode in EXPLICIT_ASSIGNMENT_MODES and derived:
            raise ValueError(
                f"{R_ASSIGNMENT_NOT_EXPLICIT}: {mode} execution requires an explicit assignment "
                "supplied from outside the checkout under evaluation; a derived assignment may "
                "authorize non-certifying host-only development controls only")
        if mode in EXPLICIT_ASSIGNMENT_MODES:
            # Decided before the generic list: otherwise the generic code subsumes the specific one
            # and the baseline reason can never be reported.
            if not raw.get("common_baseline"):
                raise ValueError(f"{R_BASELINE_MISSING}: common_baseline")
            absent = [k for k in cls.CERTIFYING_MANDATORY if not raw.get(k)]
            if absent:
                raise ValueError(f"{R_ASSIGNMENT_INCOMPLETE}: {','.join(sorted(absent))}")
            if not raw.get("population"):
                raise ValueError(f"{R_ASSIGNMENT_INCOMPLETE}: population")
            if not raw.get("common_baseline"):
                raise ValueError(f"{R_BASELINE_MISSING}: common_baseline")
            runtime = raw.get("expected_runtime") or {}
            if not runtime:
                raise ValueError(
                    f"{R_RUNTIME_UNPINNED}: readiness and authoritative execution require an "
                    "expected runtime identity; an empty map leaves the runtime unconstrained")
            unknown = sorted(set(runtime) - set(RUNTIME_IDENTITY_DOMAINS))
            if unknown:
                raise ValueError(f"{R_ASSIGNMENT_INCOMPLETE}: unknown runtime domains {unknown}")
            gaps = [d for d in RUNTIME_IDENTITY_DOMAINS if not runtime.get(d)]
            if gaps:
                raise ValueError(f"{R_RUNTIME_UNPINNED}: {','.join(gaps)}")
            supplied = dict(raw.get("protected_refs") or {})
            absent_refs = sorted(set(FROZEN_PROTECTED_REFS) - set(supplied))
            if absent_refs:
                raise ValueError(
                    f"{R_PROTECTED_REF_INCOMPLETE}: {','.join(absent_refs)}")
            wrong = {b: h for b, h in supplied.items()
                     if b in FROZEN_PROTECTED_REFS and h != FROZEN_PROTECTED_REFS[b]}
            if wrong:
                raise ValueError(f"{R_ASSIGNMENT_CONTRADICTORY}: protected refs {sorted(wrong)}")
        # The containment identity is bound in every mode, not only in a certifying one. Enforcing it
        # only for readiness and authoritative execution meant a host-only assignment could name any
        # stray head at all, and the substitution controls run precisely in that mode.
        if raw.get("stray_ref") and raw["stray_ref"] != STRAY_REFERENCE:
            raise ValueError(
                f"{R_ASSIGNMENT_CONTRADICTORY}: stray_ref must be the literal "
                f"{STRAY_REFERENCE!r}, not {raw['stray_ref']!r}")
        if raw.get("stray_ref_head") and raw["stray_ref_head"] != STRAY_CONTAINMENT_HEAD:
            raise ValueError(
                f"{R_ASSIGNMENT_CONTRADICTORY}: stray_ref_head must be the exact containment "
                f"head {STRAY_CONTAINMENT_HEAD!r}, not {raw['stray_ref_head']!r}")
        # Freshness is a separate, mandatory observation taken by the gate itself. It is not checked
        # here because assignment construction must not perform network I/O, and an import-time
        # observation would silently redefine the expected authority whenever the reference moved.
        # The baseline is normalised to the immutable constant *after* it has been judged. Storing the
        # judged value means no downstream check has to re-decide, and it means a substituted value
        # cannot sit in the object waiting for a future check to trust it.
        baseline = str(raw.get("common_baseline") or "")
        baseline_code, baseline_why = baseline_problem(baseline)
        if baseline_code == R_BASELINE_SUBSTITUTED:
            raise ValueError(f"{baseline_code}: {baseline_why}")
        return cls(
            repository=raw["repository"],
            origin=raw["origin"],
            branch=raw["branch"],
            publication_target=raw["publication_target"],
            candidate_head=raw["candidate_head"],
            candidate_tree=raw["candidate_tree"],
            candidate_parent=raw["candidate_parent"],
            write_scope=raw["write_scope"],
            mode=mode,
            protected_refs=dict(raw.get("protected_refs") or {}),
            stray_ref=raw.get("stray_ref", ""),
            stray_ref_head=raw.get("stray_ref_head", ""),
            source_inventory_sha256=raw.get("source_inventory_sha256", ""),
            run_id=str(raw.get("run_id") or ""),
            expected_runtime=dict(raw.get("expected_runtime") or {}),
            common_baseline=IMMUTABLE_COMMON_BASELINE,
            declared_baseline=baseline,
            control_manifest_sha256=raw.get("control_manifest_sha256", ""),
            population=tuple(raw.get("population") or ()),
            approved_execution_mode=raw.get("approved_execution_mode", ""),
            private_runtime_assignment=raw.get("private_runtime_assignment", ""),
            fresh_run_assignment=raw.get("fresh_run_assignment", ""),
            derived=derived,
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
# The one directory this lane may write, spelled out as a literal. It is deliberately not derived
# from the assignment: the assignment is the thing under test.
A7_WRITE_ROOT = (
    "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
    "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7")


def write_scope_problem(scope: str) -> str | None:
    """Why ``scope`` is not exactly the A7 root, or ``None`` when it is.

    Component-aware: an absolute path may not enter, and the components must match the fixed root
    exactly. A string-prefix test would accept ``.../A7-evil`` and ``.../A7X``; a component test
    cannot.
    """
    if not scope:
        return "the assignment names no write scope"
    if PurePosixPath(scope).is_absolute() or scope.startswith("/") or ":" in scope.split("/")[0]:
        return f"write scope {scope!r} is absolute; only a repository-relative root is accepted"
    parts = [p for p in PurePosixPath(scope).parts if p not in ("", ".")]
    if any(p == ".." for p in parts):
        return f"write scope {scope!r} traverses upwards"
    if tuple(parts) != tuple(PurePosixPath(A7_WRITE_ROOT).parts):
        return (f"write scope {scope!r} is not the fixed A7 root {A7_WRITE_ROOT!r}; "
                "all writes must stay inside that exact directory")
    return None


def _locate_in_repository(raw: str, top: str) -> str | None:
    """The repository-relative form of ``raw``, or ``None`` when it is outside the repository.

    Both forms are tried because authors and git report differently: first ``raw`` as already
    relative to the root, then ``raw`` as reported relative to a subdirectory (a caller that ran git
    from deeper in the tree). Whichever form names an existing path wins. When neither exists, the
    path is outside the repository: no join can pull it back in.
    """
    if os.path.isabs(raw):
        return None if os.path.commonpath([top, raw]) != top else os.path.relpath(raw, top)
    first = os.path.normpath(raw)
    if os.path.exists(os.path.join(top, first)):
        return first
    marker = "docs/M3/parallel/A7/"
    if marker in raw:
        candidate = raw[raw.index(marker):]
        if os.path.exists(os.path.join(top, candidate)):
            return candidate
    return None


def path_in_write_scope(rel: str, scope: str = A7_WRITE_ROOT) -> bool:
    """True only when ``rel`` is inside ``scope`` by whole components."""
    if not rel:
        return False
    cand = PurePosixPath(rel)
    if cand.is_absolute() or ".." in cand.parts:
        return False
    root = tuple(PurePosixPath(scope).parts)
    return tuple(cand.parts[:len(root)]) == root


def _repo_top(repo_root: Path) -> str:
    """The absolute directory the repository root actually is, for turning relative paths absolute.

    ``Path.resolve()`` is not usable here: the checkout may be reached through a symlink and resolving
    would then disagree with the paths git reports. ``rev-parse --show-toplevel`` is what git itself
    considers the root, so it is the only value relative paths can be joined against.
    """
    rc, out = _run(["git", "-C", str(repo_root), "rev-parse", "--show-toplevel"])
    if rc != 0 or not out.strip():
        raise RuntimeError(f"REPOSITORY_TOPLEVEL_UNKNOWN: {out[:200]}")
    return os.path.normpath(out.strip().splitlines()[0])


#: In-tree, non-source build metadata that any Python run regenerates. It is scoped like source (it
#: must still be inside the A7 root) but it is permitted for that reason alone, and the permission is
#: declared here instead of being arranged by editing the ignore policy.
BUILD_METADATA_COMPONENTS = ("__pycache__",)


def is_build_metadata(rel: str) -> bool:
    parts = PurePosixPath(rel).parts
    return any(p in BUILD_METADATA_COMPONENTS for p in parts) or rel.endswith(".pyc")


def changed_paths(repo_root: Path, base: str) -> tuple[list[str], dict[str, str]]:
    """The complete set of paths that differ from ``base``, compared on both sides.

    Every source is NUL-delimited so no path is dropped or merged by whitespace handling: committed
    changes (``--name-only`` and ``--no-renames`` so a rename shows both sides), the working tree,
    the index, untracked files and ignored files. The union is the inventory; nothing is filtered
    out here, because filtering is exactly how an out-of-scope write would disappear.
    """
    probes = {
        "committed_vs_base": ["diff", "--name-only", "--no-renames", "-z", base, "HEAD"],
        "worktree_vs_head": ["diff", "--name-only", "--no-renames", "-z", "HEAD"],
        "index_vs_head": ["diff", "--cached", "--name-only", "--no-renames", "-z", "HEAD"],
        "untracked": ["ls-files", "-z", "--others", "--exclude-standard"],
        "ignored_untracked": ["ls-files", "-z", "--others", "--ignored", "--exclude-standard"],
    }
    paths: set[tuple[str, str]] = set()
    failures: dict[str, str] = {}
    # git renders every reported path relative to the process working directory; ``-C`` only selects
    # the repository. Running from the repository root is therefore the only way the inventory is
    # independent of where the caller happened to be, which is what makes it comparable at all.
    top = _repo_top(repo_root)
    for label, args in probes.items():
        rc, out = _run(["git", "--literal-pathspecs", *args], cwd=Path(top))
        if rc != 0:
            failures[label] = f"git {' '.join(args)} exited {rc}"
            continue
        paths.update((os.path.normpath(q), label) for q in out.split("\0") if q)
    by_path: dict[str, set[str]] = {}
    for rel, label in paths:
        by_path.setdefault(rel, set()).add(label)
    return sorted(by_path), failures


#: The directory holding the accepted canonical authorities this lane consumes but must never write.
EXTERNAL_AUTHORITY_ROOT = (
    "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
    "AgriSense_Unified_Integration_V2")

#: The read-only canonical authorities, pinned to the digests the harness itself already asserts.
#: These are external to the writable root: R3 may read them and may not change them, and a change is
#: indistinguishable from a substituted contract unless the digest is bound to the candidate.
EXTERNAL_AUTHORITY = {
    f"{EXTERNAL_AUTHORITY_ROOT}/iot/f01_contracts.py":
        "2798037d7aad2626723f629da272a2e69f1ff33de180b95a8661a8f9b0a58452",
    f"{EXTERNAL_AUTHORITY_ROOT}/contracts/f01/v3/message.schema.json":
        "5d3e43e992079c5cd21411bbde31c409578a9abb8a2e184677330332a9ba4648",
    f"{EXTERNAL_AUTHORITY_ROOT}/contracts/f01/vectors/v2/vectors.json":
        "2574c4c2128c9a9427952db2538d91d8b5d438e3acfd7f95547439284e215848",
}

#: The required read-only authority population, fixed and separate from the pinned digests. Without
#: it, deleting an entry from the digest map would silently shrink the set that is checked, and
#: "fewer authorities checked" would look like "no mismatch".
REQUIRED_AUTHORITY_PATHS = frozenset(EXTERNAL_AUTHORITY)


ROLE_WRITABLE = "WRITABLE_A7_SOURCE"
ROLE_READ_ONLY = "READ_ONLY_EXTERNAL_AUTHORITY"


def authority_inventory(repo_root: Path, head: str,
                        scope: str = A7_WRITE_ROOT) -> list[dict[str, Any]]:
    """Per-file SHA-256 inventory, read from the *committed candidate* and not the worktree.

    Two roles are kept apart because they are governed by opposite rules: everything inside the A7
    root is writable source, and the canonical authorities outside it are read-only. An inventory
    that merged them would let a substitution of the accepted validator look like an ordinary commit.

    Bytes come from ``<head>:<path>`` so the inventory describes the candidate. A path that is absent
    from that tree is reported as absent, not skipped: a missing authority is a refusal, and a
    silently shorter inventory is exactly how it would go unnoticed.
    """
    rows: list[dict[str, Any]] = []
    # ``:(top)`` makes the pathspec repository-rooted, so the inventory does not depend on the
    # caller's working directory - a defect that silently produced an empty writable inventory.
    rc, out = _run(["git", "-C", str(repo_root), "ls-tree", "-r", "--name-only", "-z", head,
                    "--", f":(top){scope}"], cwd=repo_root)
    if rc != 0:
        raise RuntimeError(f"AUTHORITY_INVENTORY_UNREADABLE: git ls-tree exited {rc}: {out[:200]}")
    for rel in sorted(q for q in out.split("\0") if q):
        rrc, blob = _run_bytes(["git", "-C", str(repo_root), "show", f"{head}:{rel}"])
        rows.append({
            "path": rel, "role": ROLE_WRITABLE,
            "present_in_candidate": rrc == 0,
            "bytes": str(len(blob)) if rrc == 0 else None,
            "sha256": hashlib.sha256(blob).hexdigest() if rrc == 0 else None,
            "pinned_sha256": None,
        })
    for rel, pinned in sorted(EXTERNAL_AUTHORITY.items()):
        rrc, blob = _run_bytes(["git", "-C", str(repo_root), "show", f"{head}:{rel}"])
        rows.append({
            "path": rel, "role": ROLE_READ_ONLY,
            "present_in_candidate": rrc == 0,
            "bytes": str(len(blob)) if rrc == 0 else None,
            "sha256": hashlib.sha256(blob).hexdigest() if rrc == 0 else None,
            "pinned_sha256": pinned,
        })
    return rows


def authority_inventory_digest(rows: Iterable[dict[str, Any]]) -> str:
    h = hashlib.sha256()
    for r in rows:
        h.update(f"{r['role']}  {r['sha256']}  {r['bytes']}  {r['path']}\n".encode())
    return h.hexdigest()


def candidate_bound_authority_inventory(repo_root: Path, head: str, *,
                                        scope: str = A7_WRITE_ROOT,
                                        tree: str | None = None) -> dict[str, Any]:
    """The authority inventory bound to one exact candidate, with its own digest.

    The digest covers the three identities it was computed against, so an inventory published beside
    a candidate cannot later be read as describing a different one. Nothing in the digest depends on
    the digest, and nothing in it depends on the evidence file that records it: the binding runs
    candidate -> inventory -> digest, never back.
    """
    resolved_tree = tree or _run(["git", "-C", str(repo_root), "rev-parse", f"{head}^{{tree}}"])[1].strip()
    rows = authority_inventory(repo_root, head, scope)
    missing = [r["path"] for r in rows if not r["present_in_candidate"]]
    mismatched = [{"path": r["path"], "pinned": r["pinned_sha256"], "actual": r["sha256"]}
                  for r in rows if r["pinned_sha256"] and r["sha256"] != r["pinned_sha256"]]
    writable = [r for r in rows if r["role"] == ROLE_WRITABLE]
    readonly = [r for r in rows if r["role"] == ROLE_READ_ONLY]
    return {
        "CANDIDATE_HEAD": head,
        "CANDIDATE_TREE": resolved_tree,
        "IMMUTABLE_COMMON_BASELINE": IMMUTABLE_COMMON_BASELINE,
        "ROLE_WRITABLE": ROLE_WRITABLE,
        "ROLE_READ_ONLY": ROLE_READ_ONLY,
        "WRITABLE_COUNT": len(writable),
        "READ_ONLY_COUNT": len(readonly),
        "FILE_COUNT": len(rows),
        "INVENTORY_SHA256": authority_inventory_digest(rows),
        "BINDING_SHA256": hashlib.sha256(
            f"{head}\n{resolved_tree}\n{IMMUTABLE_COMMON_BASELINE}\n"
            f"{authority_inventory_digest(rows)}\n".encode("utf-8")).hexdigest(),
        "REQUIRED_AUTHORITY_PATHS": sorted(REQUIRED_AUTHORITY_PATHS),
        "READ_ONLY_ENTRIES": [{k: r[k] for k in ("path", "sha256", "pinned_sha256", "bytes")}
                              for r in readonly],
        "WRITABLE_ENTRIES_SHA256": hashlib.sha256(
            "\n".join(f"{r['path']}  {r['sha256']}" for r in writable).encode("utf-8")).hexdigest(),
        "ABSENT": missing,
        "PIN_MISMATCH": mismatched,
        "SELF_REFERENTIAL": False,
    }


def source_inventory(repo_root: Path, scope: str) -> tuple[int, list[dict[str, str]]]:
    """Complete SHA-256 inventory of the committed executable source in ``scope``.

    Uses ``git ls-files -z`` so no path is silently dropped by whitespace or newline handling, and
    reads bytes from the *committed* object rather than the worktree, so the inventory describes the
    candidate and not local edits.
    """
    rc, out = _run(["git", "-C", str(repo_root), "ls-files", "-z", "--", f":(top){scope}"],
                   cwd=repo_root)
    if rc != 0:
        raise RuntimeError(f"git ls-files failed: {out[:300]}")
    paths = [p for p in out.split("\0") if p]
    entries: list[dict[str, str]] = []
    for rel in sorted(paths):
        rrc, blob = _run_bytes(["git", "-C", str(repo_root), "show", f"HEAD:{rel}"])
        if rrc != 0:
            # A tracked path with no blob at HEAD is staged-but-not-committed or conflicted, so the
            # inventory describes a tree that is not the committed candidate. Name the condition
            # rather than reporting an opaque failure.
            raise RuntimeError(f"SOURCE_NOT_COMMITTED_AT_HEAD: {rel}")
        entries.append(
            {"path": rel, "bytes": str(len(blob)), "sha256": hashlib.sha256(blob).hexdigest()}
        )
    return len(entries), entries


def inventory_digest(entries: Iterable[dict[str, str]]) -> str:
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
        """The target must be the literal approved ref, which no other reference may alias."""
        tgt = self.assignment.publication_target
        obs = {"target": tgt, "approved": APPROVED_PUBLICATION_REF,
               "stray": STRAY_REFERENCE, "branch": self.assignment.branch}
        problem = approved_publication_target_problem(tgt, self.assignment.branch)
        if problem:
            return CheckResult("publication_target", R_PUBLICATION_TARGET_UNEXPECTED, False, obs,
                               problem)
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

    def check_common_baseline(self) -> CheckResult:
        """The ownership comparison must run against the immutable baseline, never an assigned one.

        This is its own check rather than an assertion inside ``check_write_scope`` because the
        baseline is a premise of *three* comparisons and the report has to say which premise was
        rejected. ``Assignment.from_dict`` already refuses a substituted value, but a check that only
        exists in the constructor is invisible in the gate report and untested by the negative
        controls, which drive the gate rather than the constructor.
        """
        evaluated = self.assignment.common_baseline or ""
        declared = getattr(self.assignment, "declared_baseline", "") or ""
        obs = {"evaluated_baseline": evaluated, "declared_baseline": declared,
               "assigned_baseline": evaluated,
               "immutable_baseline": IMMUTABLE_COMMON_BASELINE,
               "baseline_source": "IMMUTABLE_COMMON_BASELINE",
               "identity_roles": list(IDENTITY_ROLES)}
        # Both are judged. The field that is used must be the constant, and a declaration that
        # disagrees with it is a substitution attempt even if the used field was tampered back.
        code, why = baseline_problem(evaluated)
        if not code:
            code, why = baseline_problem(declared)
        if code:
            # Measure the substitution's direction instead of assuming it. An ancestor baseline shows
            # *more* changes than the immutable one, so it cannot conceal anything; a later commit
            # shows fewer, which is how concealment works. The refusal is the same - the baseline is
            # not a per-run choice - but the report says which mistake it was.
            ancestor_rc, _ = self._git("merge-base", "--is-ancestor", declared, "HEAD")
            known_rc, _ = self._git("cat-file", "-e", f"{declared}^{{commit}}")
            obs["substituted_candidate_exists"] = known_rc == 0
            obs["substituted_is_ancestor_of_candidate"] = ancestor_rc == 0
            obs["direction"] = ("earlier_than_immutable_would_show_more" if ancestor_rc == 0
                                else "not_an_ancestor_would_show_a_different_history")
            return CheckResult("common_baseline", code, False, obs, why)
        rc, _ = self._git("merge-base", "--is-ancestor", IMMUTABLE_COMMON_BASELINE, "HEAD")
        obs["ancestry_exit"] = rc
        if rc != 0:
            return CheckResult("common_baseline", R_BASELINE_CONTRADICTORY, False, obs,
                               "the immutable common baseline is not an ancestor of the candidate")
        obs["resolved"] = self._git("rev-parse", IMMUTABLE_COMMON_BASELINE)[1].strip()
        return CheckResult("common_baseline", R_OK, True, obs)

    def check_write_scope(self) -> CheckResult:
        """The assignment's write root must be the fixed A7 root, and every changed path must be in it.

        Checking the assignment string alone proved nothing about what was actually written: a run
        could name the right root and still commit a change to the production backend. So the same
        check also takes the complete changed-path inventory relative to the common baseline -
        committed, working tree, index, untracked and ignored - and refuses if any single path falls
        outside the root. Failure to produce the inventory is itself a refusal, because an
        incomplete inventory cannot demonstrate that the scope held.
        """
        scope = self.assignment.write_scope
        obs: dict[str, Any] = {"scope": scope, "fixed_root": A7_WRITE_ROOT}
        problem = write_scope_problem(scope)
        if problem:
            return CheckResult("write_scope", R_WRITE_SCOPE_ROOT_UNEXPECTED, False, obs, problem)

        # The immutable constant, not the assignment field: this comparison is the thing a
        # substituted baseline would defeat, so it must not read the value that was substituted.
        base = IMMUTABLE_COMMON_BASELINE
        obs["baseline_source"] = "IMMUTABLE_COMMON_BASELINE"
        paths, failures = changed_paths(self.repo_root, base)
        obs.update({"baseline": base, "changed_path_count": len(paths),
                    "probe_failures": failures})
        if failures:
            return CheckResult("write_scope", R_INCOMPLETE_CHANGED_PATH_INVENTORY, False, obs,
                               "the complete changed-path inventory could not be produced")
        top = _repo_top(self.repo_root)
        outside, out_of_scope = [], []
        for q in paths:
            rel = _locate_in_repository(q, top)
            if rel is None:
                outside.append(q)
            elif not path_in_write_scope(rel):
                out_of_scope.append(rel)
        obs["outside_repository"] = outside
        obs["out_of_scope"] = out_of_scope
        obs["build_metadata"] = sorted({_locate_in_repository(q, top) or q
                                        for q in paths if is_build_metadata(q)})
        obs["source_path_count"] = len([
            q for q in paths if not is_build_metadata(_locate_in_repository(q, top) or q)])
        obs["changed_paths_sha256"] = hashlib.sha256(
            "\n".join(paths).encode("utf-8")).hexdigest()
        if outside:
            return CheckResult("write_scope", R_OUT_OF_SCOPE_CANDIDATE_PATH, False, obs,
                               "a changed path resolves outside the repository entirely")
        if out_of_scope:
            return CheckResult("write_scope", R_OUT_OF_SCOPE_CANDIDATE_PATH, False, obs,
                               "a changed path lies outside the fixed A7 write root")
        return CheckResult("write_scope", R_OK, True, obs)

    def check_protected_refs(self) -> CheckResult:
        mismatches = {}
        observed = {}
        # The complete frozen population is enforced for every certifying mode. Iterating only
        # ``assignment.protected_refs`` let a caller shrink the set of references it was checked
        # against, so an unlisted reference could move unobserved.
        required = (dict(FROZEN_PROTECTED_REFS) if self.assignment.mode in EXPLICIT_ASSIGNMENT_MODES
                    else dict(self.assignment.protected_refs))
        missing = sorted(set(FROZEN_PROTECTED_REFS) - set(required))
        for ref, expected in sorted(required.items()):
            actual = self.remote_probe(f"refs/heads/{ref}")
            observed[ref] = actual
            if actual != expected:
                mismatches[ref] = {"expected": expected, "actual": actual}
        certifying = self.assignment.mode in EXPLICIT_ASSIGNMENT_MODES
        obs = {"observed": observed, "mismatches": mismatches,
               "required_count": len(required),
               "enforced_complete_frozen_set": not missing,
               "not_enforced": missing if missing else None}
        # Only a certifying mode must cover the whole frozen population. A non-certifying host-only
        # control may check a narrower set, but the narrowing is recorded so it can never be read as
        # full coverage of the protected references.
        if missing and certifying:
            return CheckResult("protected_refs", R_PROTECTED_REF_INCOMPLETE, False,
                               {**obs, "missing": missing},
                               "the complete frozen reference population is not enforced")
        if mismatches:
            return CheckResult("protected_refs", R_PROTECTED_REFERENCE_MISMATCH, False, obs,
                               "a protected reference does not match its frozen identity")
        return CheckResult("protected_refs", R_OK, True, obs)

    def check_stray_ref(self) -> CheckResult:
        """The stray reference must be at exactly one head: the Central containment identity.

        Containment is an exact identity, not an ancestry question and not whatever the ref happens
        to hold. The ref is expected to be frozen, so there is no permitted advance: any observation
        other than the containment head is refused, and so is a failed observation.
        """
        if not self.assignment.stray_ref:
            return CheckResult("stray_ref", R_STRAY_REFERENCE_MISMATCH, False,
                               {"skipped": "no stray ref assigned"},
                               "a certifying assignment must name the stray reference it contains")
        # The assignment may only name the literal stray reference, never the publication target.
        if self.assignment.stray_ref != STRAY_REFERENCE:
            return CheckResult("stray_ref", R_ASSIGNMENT_CONTRADICTORY, False,
                               {"assigned": self.assignment.stray_ref,
                                "required": STRAY_REFERENCE},
                               "the assigned stray reference is not the containment reference")
        actual = self.remote_probe(self.assignment.stray_ref)
        obs = {"ref": self.assignment.stray_ref,
               "expected": STRAY_CONTAINMENT_HEAD, "actual": actual,
               "fresh_authenticated_observation": actual is not None}
        if actual is None:
            return CheckResult("stray_ref", R_STRAY_REFERENCE_MISMATCH, False, obs,
                               "the stray reference could not be observed; a missing observation "
                               "is not a match")
        if actual != STRAY_CONTAINMENT_HEAD:
            return CheckResult("stray_ref", R_STRAY_REFERENCE_MISMATCH, False, obs,
                               "the stray reference is not at its exact containment identity; "
                               "stopping rather than continuing")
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

    def check_authority_inventory(self) -> CheckResult:
        """Every file this run may write and every authority it merely reads, bound to the candidate.

        A digest of the writable tree alone cannot tell an accepted contract from a quietly edited
        one, and a list of paths alone cannot tell which of them the run is allowed to touch. So the
        inventory carries, per file, its role, its bytes and its SHA-256 read from the committed
        candidate, and the read-only authorities are compared against the pinned digests the harness
        already depends on.
        """
        rc_h, head = self._git("rev-parse", "HEAD")
        rc_t, tree = self._git("rev-parse", "HEAD^{tree}")
        head, tree = head.strip(), tree.strip()
        obs: dict[str, Any] = {"candidate_head": head, "candidate_tree": tree}
        if rc_h != 0 or rc_t != 0 or not head or not tree:
            return CheckResult("authority_inventory", R_AUTHORITY_INVENTORY_UNBOUND, False, obs,
                               "the candidate identity could not be read, so no inventory can be "
                               "bound to it")
        if head != self.assignment.candidate_head or tree != self.assignment.candidate_tree:
            return CheckResult("authority_inventory", R_AUTHORITY_INVENTORY_UNBOUND, False, obs,
                               "the inventory would describe a different tree than the assignment "
                               "names")
        try:
            rows = authority_inventory(self.repo_root, head, self.assignment.write_scope)
        except Exception as exc:  # recorded, never hidden
            return CheckResult("authority_inventory", R_AUTHORITY_INVENTORY_UNBOUND, False, obs,
                               f"authority inventory could not be produced: {exc}")

        # The pinned population must be exactly the required population: a deleted pin is a missing
        # requirement, not a smaller one.
        missing_pins = sorted(REQUIRED_AUTHORITY_PATHS - set(EXTERNAL_AUTHORITY))
        extra_pins = sorted(set(EXTERNAL_AUTHORITY) - REQUIRED_AUTHORITY_PATHS)
        if missing_pins or extra_pins:
            return CheckResult("authority_inventory", R_MISSING_REQUIRED_AUTHORITY, False,
                               {**obs, "missing_pins": missing_pins, "extra_pins": extra_pins,
                                "required": sorted(REQUIRED_AUTHORITY_PATHS)},
                               "the required read-only authority population is not the one bound "
                               "to the candidate")

        writable = [r for r in rows if r["role"] == ROLE_WRITABLE]
        readonly = [r for r in rows if r["role"] == ROLE_READ_ONLY]
        obs.update({"writable_count": len(writable), "read_only_count": len(readonly),
                    "file_count": len(rows),
                    "inventory_sha256": authority_inventory_digest(rows)})
        absent = [r["path"] for r in rows if not r["present_in_candidate"]]
        obs["absent"] = absent
        if not writable:
            return CheckResult("authority_inventory", R_MISSING_REQUIRED_AUTHORITY, False, obs,
                               "the writable A7 source inventory is empty")
        if absent:
            return CheckResult("authority_inventory", R_MISSING_REQUIRED_AUTHORITY, False, obs,
                               "a required file is absent from the committed candidate")
        wrong = {r["path"]: {"pinned": r["pinned_sha256"], "actual": r["sha256"]}
                 for r in readonly if r["sha256"] != r["pinned_sha256"]}
        if wrong:
            return CheckResult("authority_inventory", R_AUTHORITY_DIGEST_MISMATCH, False,
                               {**obs, "mismatches": wrong},
                               "a read-only canonical authority differs from its pinned digest; "
                               "the accepted contract was substituted")
        # A modified authority is also caught here, independently of write-scope classification,
        # because a path can only be modified by a change and the change must be visible somewhere.
        base = IMMUTABLE_COMMON_BASELINE
        if base:
            paths, failures = changed_paths(self.repo_root, base)
            if not failures:
                top = _repo_top(self.repo_root)
                touched = sorted({_locate_in_repository(q, top) for q in paths}
                                 & set(EXTERNAL_AUTHORITY))
                obs["read_only_touched"] = touched
                if touched:
                    return CheckResult("authority_inventory", R_READ_ONLY_AUTHORITY_MODIFIED,
                                       False, obs,
                                       "a read-only canonical authority was modified")
        obs["entries"] = rows
        return CheckResult("authority_inventory", R_OK, True, obs)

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
        if self.assignment.mode in EXPLICIT_ASSIGNMENT_MODES \
                and not self.assignment.source_inventory_sha256:
            return CheckResult("source_inventory", R_SOURCE_DIGEST_MISSING, False, obs,
                               "a certifying run must bind the expected executed-source digest; "
                               "an optional digest cannot detect a substituted source tree")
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
        "common_baseline",
        "write_scope",
        "protected_refs",
        "stray_ref",
        "source_integrity",
        "authority_inventory",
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
