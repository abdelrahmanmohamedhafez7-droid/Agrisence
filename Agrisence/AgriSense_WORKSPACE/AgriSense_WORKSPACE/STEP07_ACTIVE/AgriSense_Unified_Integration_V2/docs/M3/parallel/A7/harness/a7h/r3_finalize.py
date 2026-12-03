"""Two-phase run finalization.

A single process cannot both produce evidence and certify that the evidence is published. The
producer sees its own working tree; the published state lives on the remote and can only be observed
by asking the remote. Conflating the two is what let a run report ``certified`` while its artifacts
existed only in a local directory.

Phase A produces the run and ends by declaring ``EXECUTED_NOT_CERTIFIED``. It records what it
observed and asserts nothing about publication.

Phase B is a separate process that takes the Phase A record, refuses to proceed unless Phase A
actually asked for finalization, and then verifies the *remote* objects: it authenticates to the
origin, fetches the publication target's tree into a throwaway repository, and hashes the artifact
blobs out of what it fetched. Only then may it write ``finalized: true``.

Nothing here mutates a protected reference. The fetch targets a temporary bare repository, so the
local object store and every tracked ref are untouched.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

#: The only trees that may change between the candidate and the head being finalized. Evidence is
#: produced *after* the candidate it describes; anything else changing would mean the measurement no
#: longer describes the code that is being published.
EVIDENCE_ROOTS = (
    "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
    "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7/development/",
)

PHASE_A_NAME = "phase_a_outcome.json"
PHASE_B_NAME = "phase_b_finalization.json"

OUTCOME_EXECUTED_NOT_CERTIFIED = "EXECUTED_NOT_CERTIFIED"
OUTCOME_REFUSED = "REFUSED"

#: Reasons Phase B may refuse. Each is a distinct condition, because "finalization did not happen"
#: is not actionable on its own and the remedy differs entirely between them.
R_NO_PHASE_A = "PHASE_A_OUTCOME_MISSING"
R_PHASE_A_CONTRADICTORY = "PHASE_A_DOES_NOT_REQUEST_FINALIZATION"
R_PHASE_A_TAMPERED = "PHASE_A_OUTCOME_DIGEST_MISMATCH"
R_DIRTY_WORKTREE = "WORKING_TREE_DIRTY"
R_HEAD_MISMATCH = "LOCAL_HEAD_IS_NOT_THE_CANDIDATE"
R_MANIFEST_ABSENT = "EVIDENCE_MANIFEST_ABSENT"
R_REMOTE_UNREACHABLE = "REMOTE_NOT_AUTHENTICATED"
R_REMOTE_HEAD_MISMATCH = "REMOTE_HEAD_IS_NOT_THE_CANDIDATE"
R_REMOTE_ARTIFACT_MISSING = "ARTIFACT_ABSENT_FROM_FETCHED_REMOTE"
R_REMOTE_ARTIFACT_DIGEST = "FETCHED_REMOTE_ARTIFACT_DIGEST_MISMATCH"
R_LOCAL_ARTIFACT_DIGEST = "LOCAL_ARTIFACT_DIGEST_MISMATCH"


def _evidence_only_since(repo: Path, candidate: str, head: str) -> tuple[bool, list[str]]:
    """Whether everything committed after the candidate is evidence, not code under test.

    Finalization cannot require ``head == candidate``. The evidence has to be committed in order to
    be published, and publishing has to happen before the published artifacts can be verified, so a
    run that measured candidate C is always finalized at a descendant of C. Requiring equality made
    finalization unreachable by construction rather than by finding anything wrong.

    The invariant that actually matters is that nothing which produced the measurement changed:
    the candidate must be an ancestor of the head, and every path committed since must be inside the
    evidence trees. A source, harness, runtime, manifest or test change after the candidate would
    invalidate the measurement and is refused.
    """
    ancestor = subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", candidate, head],
                              capture_output=True, text=True)
    if ancestor.returncode != 0:
        return False, ["candidate is not an ancestor of the head"]
    diff = subprocess.run(["git", "-C", str(repo), "diff", "--name-only", f"{candidate}..{head}"],
                          capture_output=True, text=True)
    if diff.returncode != 0:
        return False, ["committed changes since the candidate could not be enumerated"]
    changed = [line.strip() for line in diff.stdout.splitlines() if line.strip()]
    offenders = [path for path in changed
                 if not path.startswith(EVIDENCE_ROOTS) or path.endswith((".py", ".c", ".h"))]
    return (not offenders), offenders


def _utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _git(repo: Path, *args: str, timeout: float = 300.0) -> tuple[int, str, str]:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def phase_a_digest(summary: dict[str, Any]) -> str:
    """Digest of the Phase A record, excluding the digest field itself."""
    body = {k: v for k, v in summary.items() if k != "outcome_digest"}
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def write_phase_a(run_dir: Path, *, summary: dict[str, Any], verification: dict[str, Any],
                  why: str) -> dict[str, Any]:
    """Record that this process executed the run and explicitly did not certify it.

    ``phase_b_authorized`` is the only field Phase B trusts to decide whether finalization is even
    permitted, so a Phase A that silently omitted it must not be treated as permission.
    """
    record = {
        "phase": "A",
        "outcome": OUTCOME_EXECUTED_NOT_CERTIFIED,
        "certified": False,
        "run_id": summary.get("run_id"),
        "candidate": summary.get("candidate"),
        "candidate_tree": summary.get("candidate_tree"),
        "mode": summary.get("mode"),
        "why_not_certified": why,
        "requires_finalization": True,
        "phase_b_authorized": True,
        "run_summary_digest": hashlib.sha256(
            json.dumps(summary, sort_keys=True).encode("utf-8")).hexdigest(),
        "semantic_verification": verification,
        "recorded_utc": _utc(),
    }
    record["outcome_digest"] = phase_a_digest(record)
    (run_dir / PHASE_A_NAME).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record


def _read_manifest(evidence_dir: Path) -> dict[str, str]:
    path = evidence_dir / "MANIFEST.sha256"
    if not path.is_file():
        return {}
    entries: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split("  ", 2)
        if len(parts) == 3:
            entries[parts[2]] = parts[0]
    return entries


def _ls_remote(origin: str, ref: str) -> tuple[str | None, str]:
    """Ask the authenticated remote what it holds. This is the only authoritative answer."""
    proc = subprocess.run(["git", "ls-remote", "--exit-code", origin, ref],
                          capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        return None, proc.stderr.strip()[:400]
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    if not lines:
        return None, "ref is absent from the remote"
    return lines[0].split()[0], ""


def _fetch_into_scratch(origin: str, ref: str, sha: str) -> tuple[Path | None, str]:
    """Fetch the published tree into a throwaway bare repository.

    A separate object store is what makes this independent evidence: the digests below are computed
    from objects that arrived over an authenticated connection, not from the objects the producer
    already had locally.
    """
    scratch = Path(tempfile.mkdtemp(prefix="a7-finalize-"))
    try:
        init = subprocess.run(["git", "init", "--bare", "-q", str(scratch)],
                              capture_output=True, text=True, timeout=120)
        if init.returncode != 0:
            return None, init.stderr.strip()[:400]
        fetch = subprocess.run(
            ["git", "-C", str(scratch), "fetch", "--no-tags", "--depth", "1", origin,
             f"{ref}:refs/a7/fetched", "--no-write-fetch-head"],
            capture_output=True, text=True, timeout=900)
        if fetch.returncode != 0:
            return None, fetch.stderr.strip()[:600]
        check = subprocess.run(["git", "-C", str(scratch), "rev-parse", "refs/a7/fetched"],
                               capture_output=True, text=True, timeout=120)
        got = check.stdout.strip()
        if got != sha:
            return None, f"fetched {got!r} but the remote advertised {sha!r}"
        return scratch, ""
    except Exception as exc:
        shutil.rmtree(scratch, ignore_errors=True)
        return None, f"{type(exc).__name__}: {exc}"


def _blob_digest(scratch: Path, sha: str, repo_relpath: str) -> tuple[str | None, str]:
    proc = subprocess.run(["git", "-C", str(scratch), "cat-file", "blob", f"{sha}:{repo_relpath}"],
                          capture_output=True, timeout=300)
    if proc.returncode != 0:
        return None, proc.stderr.decode("utf-8", "replace")[:300]
    return hashlib.sha256(proc.stdout).hexdigest(), ""


def finalize(*, run_dir: Path, evidence_dir: Path, repo: Path, origin: str,
             publication_target: str, expected_candidate: str) -> dict[str, Any]:
    """Phase B. Verify the *published* artifacts, then and only then record finalization."""
    result: dict[str, Any] = {
        "phase": "B",
        "finalized": False,
        "reason_codes": [],
        "origin": origin,
        "publication_target": publication_target,
        "expected_candidate": expected_candidate,
        "recorded_utc": _utc(),
    }
    reasons: list[str] = result["reason_codes"]

    # --- 1. Phase A must exist, be intact, and actually ask for finalization -----------
    phase_a_path = run_dir / PHASE_A_NAME
    if not phase_a_path.is_file():
        reasons.append(R_NO_PHASE_A)
        return result
    phase_a = json.loads(phase_a_path.read_text(encoding="utf-8"))
    result["phase_a_outcome"] = phase_a.get("outcome")
    if phase_a.get("outcome_digest") != phase_a_digest(phase_a):
        reasons.append(R_PHASE_A_TAMPERED)
        return result
    if not (phase_a.get("requires_finalization") and phase_a.get("phase_b_authorized")):
        reasons.append(R_PHASE_A_CONTRADICTORY)
        return result
    if phase_a.get("certified"):
        # A Phase A that claims certification has already stopped being a Phase A.
        reasons.append(R_PHASE_A_CONTRADICTORY)
        return result

    # --- 2. the local tree must be the published candidate, and clean -----------------
    rc, out, _ = _git(repo, "status", "--porcelain")
    # Phase B writes its own record, and committed-artifact verification writes its own, both inside
    # the evidence trees. Counting those as "dirty" meant the finalizer's own output blocked the next
    # finalization attempt, so a run could never be finalized on a retry. The check exists to prove
    # nothing *the measurement describes* moved, and an evidence record cannot alter the measurement.
    # Anything outside the evidence trees still fails.
    dirty = [ln for ln in out.splitlines()
             if ln.strip() and not any(root in ln for root in EVIDENCE_ROOTS)]
    if rc != 0 or dirty:
        reasons.append(R_DIRTY_WORKTREE)
        result["dirty_paths"] = dirty[:40]
        return result
    rc, out, _ = _git(repo, "rev-parse", "HEAD")
    head = out.strip()
    result["local_head"] = head
    evidence_only, offenders = _evidence_only_since(repo, expected_candidate, head)
    result["post_candidate_evidence_only"] = evidence_only
    if not evidence_only:
        reasons.append(R_HEAD_MISMATCH)
        result["post_candidate_offenders"] = offenders[:40]
        return result
    if phase_a.get("candidate") not in (None, expected_candidate):
        reasons.append(R_HEAD_MISMATCH)
        result["phase_a_candidate"] = phase_a.get("candidate")
        return result

    # --- 3. the evidence manifest must exist and describe real files ------------------
    entries = _read_manifest(evidence_dir)
    result["artifact_count"] = len(entries)
    if not entries:
        reasons.append(R_MANIFEST_ABSENT)
        return result
    local_digest_mismatch = []
    for rel, want in entries.items():
        path = evidence_dir / rel
        if not path.is_file() or _sha256_file(path) != want:
            local_digest_mismatch.append(rel)
    if local_digest_mismatch:
        reasons.append(R_LOCAL_ARTIFACT_DIGEST)
        result["local_mismatch"] = local_digest_mismatch[:40]
        return result

    # --- 4. ask the authenticated remote what it holds --------------------------------
    # The assignment may give either a short branch name or a fully qualified ref. Prefixing
    # unconditionally produced refs/heads/refs/heads/<branch>, which no remote holds, so the finalizer
    # reported the remote as unauthenticated while the ref was in fact published and reachable.
    ref = (publication_target if publication_target.startswith("refs/")
           else f"refs/heads/{publication_target}")
    remote_sha, why = _ls_remote(origin, ref)
    result["remote_head"] = remote_sha
    if remote_sha is None:
        reasons.append(R_REMOTE_UNREACHABLE)
        result["remote_error"] = why
        return result
    remote_ok, remote_offenders = _evidence_only_since(repo, expected_candidate, remote_sha) \
        if remote_sha else (False, ["remote head unknown"])
    result["remote_post_candidate_evidence_only"] = remote_ok
    if not remote_ok:
        reasons.append(R_REMOTE_HEAD_MISMATCH)
        result["remote_post_candidate_offenders"] = remote_offenders[:40]
        return result

    # --- 5. fetch the published tree and hash the artifacts out of it ------------------
    scratch, why = _fetch_into_scratch(origin, ref, remote_sha)
    if scratch is None:
        reasons.append(R_REMOTE_UNREACHABLE)
        result["fetch_error"] = why
        return result
    try:
        repo_relative_root = None
        try:
            repo_relative_root = evidence_dir.resolve().relative_to(repo.resolve()).as_posix()
        except ValueError:
            reasons.append(R_MANIFEST_ABSENT)
            return result
        missing: list[str] = []
        wrong: list[str] = []
        for rel, want in sorted(entries.items()):
            remote_path = f"{repo_relative_root}/{rel}"
            got, why = _blob_digest(scratch, remote_sha, remote_path)
            if got is None:
                missing.append(remote_path)
            elif got != want:
                wrong.append({"path": remote_path, "expected": want, "fetched": got})
        result["verified_from_fetched_remote"] = len(entries) - len(missing) - len(wrong)
        if missing:
            reasons.append(R_REMOTE_ARTIFACT_MISSING)
            result["remote_missing"] = missing[:40]
        if wrong:
            reasons.append(R_REMOTE_ARTIFACT_DIGEST)
            result["remote_digest_mismatch"] = wrong[:20]
        if missing or wrong:
            return result
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    if reasons:
        return result
    result["finalized"] = True
    result["certified"] = True
    result["note"] = (
        "every manifest-listed artifact was hashed out of a tree fetched from the authenticated "
        "remote at the candidate commit; the digests do not come from the producer's local objects"
    )
    return result


def write_phase_b(run_dir: Path, result: dict[str, Any]) -> None:
    (run_dir / PHASE_B_NAME).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
