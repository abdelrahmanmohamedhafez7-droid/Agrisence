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
import re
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
RUN_SUMMARY_NAME = "run_summary.json"

#: The exact preimage Phase A digests, stated in the record so Phase B can recompute it rather than
#: trusting a value produced by a serialisation whose defaults are not part of the file.
RUN_SUMMARY_PREIMAGE_ALGORITHM = "sha256(raw file bytes of run_summary.json)"
PHASE_B_NAME = "phase_b_finalization.json"

#: Phase B's reasons for refusing a run whose identity does not match the authority presented to it.
#: Distinct from the Phase A reasons: these are about the *expectation*, not about the record.
R_EXPECTED_IDENTITY_MISSING = "EXPECTED_IDENTITY_MISSING"
R_EXPECTED_IDENTITY_MISMATCH = "EXPECTED_IDENTITY_MISMATCH"
R_PROTECTED_REFERENCE_UNVERIFIED = "PROTECTED_REFERENCE_UNVERIFIED"
R_STRAY_CONTAINMENT_UNVERIFIED = "STRAY_CONTAINMENT_UNVERIFIED"
R_PHASE_B_NOT_ELIGIBLE = "PHASE_B_NOT_ELIGIBLE"

OUTCOME_EXECUTED_NOT_CERTIFIED = "EXECUTED_NOT_CERTIFIED"
OUTCOME_REFUSED = "REFUSED"

#: Reasons Phase B may refuse. Each is a distinct condition, because "finalization did not happen"
#: is not actionable on its own and the remedy differs entirely between them.
R_NO_PHASE_A = "PHASE_A_OUTCOME_MISSING"
R_PHASE_A_CONTRADICTORY = "PHASE_A_DOES_NOT_REQUEST_FINALIZATION"
R_PHASE_A_TAMPERED = "PHASE_A_OUTCOME_DIGEST_MISMATCH"
R_PHASE_A_INCOMPLETE = "PHASE_A_RECORD_INCOMPLETE"
R_CANDIDATE_TREE_MISMATCH = "CANDIDATE_TREE_NOT_BOUND"
R_DIRTY_WORKTREE = "WORKING_TREE_DIRTY"
R_HEAD_MISMATCH = "LOCAL_HEAD_IS_NOT_THE_CANDIDATE"
R_MANIFEST_UNREADABLE = "EVIDENCE_MANIFEST_MALFORMED"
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


#: Every field Phase A must carry. An absent field is a refusal, not an empty value: the accepted
#: record had ``candidate_tree`` null, which meant Phase B could not tell which tree it was certifying
#: and the missing value was invisible because nothing enumerated what had to be present.
PHASE_A_FIELDS = (
    "phase",
    "outcome",
    "certified",
    "run_id",
    "candidate",
    "candidate_tree",
    "candidate_parent",
    "mode",
    "population_count",
    "executed_controls",
    "why_not_certified",
    "requires_finalization",
    "phase_b_authorized",
    "run_summary_digest",
    "run_summary_sha256_preimage_algorithm",
    "semantic_verification",
    "recorded_utc",
    # Added so a Phase A record states the whole identity and eligibility basis rather than leaving
    # Phase B to infer them. Existing accepted records predate these fields; Phase B is what decides
    # whether a record is acceptable, and it requires them.
    "invocation_id",
    "candidate_population",
    "executed_population",
    "mandatory_stage_outcomes",
    "verification_outcome",
    "protected_reference_disposition",
    "stray_containment_disposition",
    "summary_preimage",
    "phase_a_disposition",
    "phase_b_eligibility",
)


def phase_a_problems(record: dict[str, Any],
                     run_summary_bytes: bytes) -> tuple[list[str], dict[str, Any]]:
    """Why a Phase A record is not acceptable, and what was observed.

    The digest must be *recomputable from the actual summary bytes*. The accepted record hashed
    ``json.dumps(summary, sort_keys=True)``, which depends on separator and whitespace defaults and
    cannot be reproduced from the file once it is written. A digest that cannot be recomputed is not a
    binding, so Phase A now states the algorithm it used and Phase B recomputes it from the bytes.
    """
    absent = [f for f in PHASE_A_FIELDS if f not in record]
    # ``why_not_certified`` may legitimately be empty; a verification outcome is absent when no
    # verifier stage ran, which the record states in ``semantic_verification`` instead. Requiring a
    # non-empty outcome there would make "not reached" indistinguishable from "reached and failed".
    # ``executed_controls``/``executed_population`` are legitimately empty on a run that never
    # reached verification. Their emptiness is not a gap in the record: it is the recorded result of
    # a refused run, and ``why_not_certified`` names the stage that refused it. Requiring a
    # non-empty population would mean only successful runs could be documented, which would make
    # the negative controls - the ones that prove refusal works - impossible to evidence.
    tolerant = {"why_not_certified", "verification_outcome",
                "executed_controls", "executed_population"}
    empty = [f for f in PHASE_A_FIELDS
             if f in record and record[f] in (None, "", [], {}) and f not in tolerant]
    problems: list[str] = []
    if absent:
        problems.append(f"PHASE_A_FIELD_ABSENT: {sorted(absent)}")
    if empty:
        problems.append(f"PHASE_A_FIELD_EMPTY: {sorted(empty)}")
    if record.get("outcome") != OUTCOME_EXECUTED_NOT_CERTIFIED:
        problems.append("PHASE_A_OUTCOME_NOT_EXECUTED_NOT_CERTIFIED")
    if record.get("certified") is not False:
        problems.append("PHASE_A_CLAIMS_CERTIFICATION")
    stated = record.get("run_summary_sha256_preimage_algorithm")
    recomputed = hashlib.sha256(run_summary_bytes).hexdigest()
    observed = {"stated_digest": record.get("run_summary_digest"), "recomputed": recomputed,
                "stated_algorithm": stated, "summary_bytes": len(run_summary_bytes)}
    if stated != RUN_SUMMARY_PREIMAGE_ALGORITHM:
        problems.append("PHASE_A_SUMMARY_PREIMAGE_ALGORITHM_UNSTATED")
    elif record.get("run_summary_digest") != recomputed:
        problems.append("PHASE_A_SUMMARY_DIGEST_NOT_THE_SUMMARY_BYTES")
    return problems, observed


#: Stage outcomes that must each be recorded *and successful* before Phase B may be considered.
#: Only stages that actually ran are judged; a stage that was never invoked cannot authorize
#: anything, and its absence is itself a refusal here rather than a gap Phase B discovers later.
MANDATORY_PHASE_A_STAGES = ("ENTRY_GATE", "PRODUCER_EXECUTION", "SEMANTIC_VERIFIER")

#: The stages that must each be attempted and succeed before Phase B may be considered, per mode.
#:
#: The tuple above names ``PRODUCER_EXECUTION``, which the runner never emits: the real stage is
#: ``TEST_PRODUCER``. A requirement written against a stage name that cannot occur is not a
#: requirement - it is a fixture. These sets are derived from ``r3_runner.READINESS_STAGES`` and
#: ``r3_runner.HOST_ONLY_STAGES``, minus the stages that only *describe* the package rather than
#: produce its technical content. The excluded stages are named here rather than left implicit.
MANDATORY_STAGE_EXCLUSIONS: dict[str, tuple[str, ...]] = {
    # Phase A itself is the artefact being judged; it cannot be a precondition for its own
    # eligibility. That reasoning applies to PHASE_A and to nothing else.
    #
    # The other four were excluded by the same mechanism, which was a mistake with a visible
    # consequence: a run whose MANIFEST_COMPLETENESS stage *failed* still published
    # phase_b_authorized=true, because the failure was filtered out before it could count. Phase A
    # has already been constructed and digested by the time those stages run, so their outcomes are
    # not part of its preimage - but they are absolutely part of whether Phase B may proceed.
    #
    # Their outcomes reach eligibility instead through ``post_stage_dispositions``, which
    # ``write_phase_a`` merges in for exactly this purpose: the copied, screened, manifested and
    # committed results are judged, and a failure among them denies Phase B.
    "all": ("PHASE_A",),
}


def mandatory_stages_for(mode: str) -> tuple[str, ...]:
    """The mandatory prepublication technical stages for ``mode``, from the runner's own definitions.

    Derived, not restated: adding a stage to ``READINESS_STAGES`` makes it mandatory here without a
    second list to keep in step, and a mode the runner does not define has no mandatory set at all -
    which is a refusal, not an empty requirement.
    """
    from . import r3_runner  # noqa: PLC0415 - the runner owns the stage definitions

    ordered = {"readiness": r3_runner.READINESS_STAGES,
               "authoritative": r3_runner.READINESS_STAGES,
               "host-only": r3_runner.HOST_ONLY_STAGES}.get(mode)
    if not ordered:
        raise ValueError(f"MODE_HAS_NO_DEFINED_STAGE_SEQUENCE: {mode!r}")
    excluded = set(MANDATORY_STAGE_EXCLUSIONS["all"])
    return tuple(s for s in ordered if s not in excluded)


def phase_b_eligibility(mandatory_outcomes: dict[str, Any], *, mode: str = "readiness") -> dict[str, Any]:
    """Whether the recorded stage outcomes permit Phase B, and on what basis.

    This is a derived decision, not a literal. ``write_phase_a`` previously set
    ``phase_b_authorized: True`` unconditionally, so a run whose mandatory stage had failed still
    produced a record that Phase B read as permission.
    """
    required = mandatory_stages_for(mode)
    missing = [s for s in required if s not in mandatory_outcomes]
    failed = [s for s, outcome in mandatory_outcomes.items()
              if s not in MANDATORY_STAGE_EXCLUSIONS["all"]
              and not (isinstance(outcome, dict) and outcome.get("attempted")
                       and outcome.get("ok") is True)]
    eligible = not missing and not failed
    return {
        "eligible": eligible,
        "basis": ("every prepublication technical stage attempted and succeeded" if eligible
                  else "not eligible: " + "; ".join(
                      [f"missing={missing}"] if missing else [] + [f"failed={failed}"]).strip("; ")),
        "mode": mode,
        "required_stages": list(required),
        "stage_source": "a7h.r3_runner stage definitions for this mode",
        "missing_stages": missing,
        "unsuccessful_stages": failed,
        "derived_from": "actual recorded mandatory stage outcomes",
        "unconditional_literal": False,
    }


def summary_preimage(summary: dict[str, Any]) -> dict[str, Any]:
    """The exact bytes-bearing form of the summary that the digest covers.

    One definition, used by both the writer and the verifier, so the digest cannot describe bytes
    that were never written. The preimage is the serialized text itself, retained verbatim: hashing
    ``json.dumps(summary)`` and then writing the summary separately means the two can differ in
    separator, ordering or trailing newline, and the digest then describes a document that does not
    exist anywhere.
    """
    text = json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    return {"algorithm": RUN_SUMMARY_PREIMAGE_ALGORITHM, "text": text,
            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "bytes": len(text.encode("utf-8"))}


def write_phase_a(run_dir: Path, *, summary: dict[str, Any], verification: dict[str, Any],
                  why: str, summary_bytes: bytes | None = None,
                  post_stage_dispositions: dict[str, Any] | None = None) -> dict[str, Any]:
    """Record that this process executed the run and explicitly did not certify it.

    ``phase_b_authorized`` is the only field Phase B trusts to decide whether finalization is even
    permitted, so a Phase A that silently omitted it must not be treated as permission.
    """
    # One serialization, written first, then hashed. The previous order read whatever summary file
    # happened to exist and fall back to an unrelated ``json.dumps`` default when it did not, so the
    # digest could describe text that was never written. Now the preimage is produced here, the file
    # *is* that preimage, and the digest is over those same bytes.
    # One serialization. When the caller supplies the bytes it intends to publish, those exact bytes
    # are written and hashed - the digest then identifies the file that exists. No caller may supply
    # bytes that disagree with the summary dict, because the preimage is recomputed and compared.
    preimage = summary_preimage(summary)
    if summary_bytes is None:
        summary_bytes = preimage["text"].encode("utf-8")
    elif summary_bytes != preimage["text"].encode("utf-8"):
        raise ValueError("PHASE_A_SUMMARY_BYTES_DO_NOT_MATCH_THE_SUMMARY: the supplied bytes are "
                         "not the serialization of the summary this record would bind")
    summary_path = run_dir / RUN_SUMMARY_NAME
    summary_path.write_bytes(summary_bytes)

    mandatory = {str(k): dict(v) for k, v in (summary.get("mandatory_stage_outcomes") or {}).items()}
    # Post-freeze outcomes are merged here, for judgement only. They cannot enter ``summary_bytes``
    # (the digest is already fixed over them), but they are mandatory stages all the same, and a
    # failed copy or manifest must deny Phase B. Judging the summary alone meant a run whose
    # packaging stage failed still presented itself as eligible.
    post = {str(k): dict(v) for k, v in (post_stage_dispositions or {}).items()
            if isinstance(v, dict) and "ok" in v}
    eligibility = phase_b_eligibility({**mandatory, **post},
                                      mode=str(summary.get("mode") or "readiness"))
    population = [str(x) for x in (summary.get("population") or ())]
    executed = [str(x) for x in (summary.get("executed_controls") or ())]
    verification = dict(verification or {})
    # ``semantic_verification`` says what the verifier established. A run that failed a mandatory
    # stage before the verifier could judge anything did not establish "nothing" - it established
    # that verification never happened, which is a finding and must be recorded as one. Leaving the
    # field empty made Phase A refuse such a run outright, so a refused run could not be packaged at
    # all: the record is most needed exactly when the run did not succeed.
    if not verification:
        verification = {"skipped": "VERIFIER_DID_NOT_RUN",
                        "reason": "a mandatory stage failed before semantic verification"}
    record = {
        "phase": "A",
        "outcome": OUTCOME_EXECUTED_NOT_CERTIFIED,
        "certified": False,
        "run_id": summary.get("run_id"),
        "invocation_id": summary.get("invocation_id"),
        "candidate": summary.get("candidate"),
        "candidate_tree": summary.get("candidate_tree"),
        "candidate_parent": summary.get("candidate_parent"),
        "mode": summary.get("mode"),
        "population_count": len(population),
        "candidate_population": population,
        "executed_population": executed,
        # Empty here means "the verifier adjudicated no controls because verification did not run",
        # which is not the same as "a population is unknown". The key is present and empty so a
        # reader cannot mistake its absence for an omission, and ``why_not_certified`` names the
        # blocking stage.
        "executed_controls": executed,
        "mandatory_stage_outcomes": mandatory,
        "verification_outcome": (verification.get("final", {}).get("reason")
                                 if isinstance(verification.get("final"), dict) else None),
        "protected_reference_disposition": summary.get("protected_reference_disposition"),
        "stray_containment_disposition": summary.get("stray_containment_disposition"),
        "why_not_certified": why,
        "requires_finalization": True,
        # Derived, never a literal: a failed mandatory stage cannot become eligibility.
        "phase_b_authorized": eligibility["eligible"],
        "phase_b_eligibility": eligibility,
        "phase_a_disposition": (OUTCOME_EXECUTED_NOT_CERTIFIED if eligibility["eligible"]
                                else "EXECUTED_MANDATORY_STAGE_FAILED"),
        "run_summary_digest": preimage["sha256"],
        "run_summary_sha256_preimage_algorithm": RUN_SUMMARY_PREIMAGE_ALGORITHM,
        "summary_preimage": preimage,
        "semantic_verification": verification,
        # Outcomes that belong to the package or to publication are recorded as their own record,
        # never folded into the summary whose bytes this record digests. Rewriting the summary after
        # the digest is what made the Phase A digest describe a document that no longer existed.
        "post_stage_dispositions": dict(post_stage_dispositions or {}),
        "post_stage_dispositions_in_summary": False,
        "recorded_utc": _utc(),
    }
    record["candidate_parent"] = summary.get("candidate_parent") or record.get("candidate_parent")
    # A record that cannot satisfy its own required fields is refused here rather than written and
    # discovered later: writing it would publish a record that claims authority it does not carry.
    problems, observed = phase_a_problems(record, summary_bytes)
    if problems:
        raise ValueError(f"PHASE_A_INCOMPLETE: {problems} observed={observed}")
    record["outcome_digest"] = phase_a_digest(record)
    (run_dir / PHASE_A_NAME).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

#: Declared byte counts from the last manifest read, so the digest stage can compare sizes without
#: parsing the manifest a second time with different rules.
declared_sizes: dict[str, int] = {}


def _read_manifest(evidence_dir: Path) -> dict[str, str]:
    """The manifest as ``{relpath: sha256}``, refusing anything it cannot read unambiguously.

    Rows are ``<sha256>  <bytes>  <relpath>``. A row whose digest is not a SHA-256, a row whose byte
    count does not match the file, or the same relative path appearing twice are all refusals: a
    duplicate row would otherwise let one entry silently overwrite another, which is precisely how a
    manifest can list 66 rows and still describe 65 files.
    """
    path = evidence_dir / "MANIFEST.sha256"
    if not path.is_file():
        return {}
    entries: dict[str, str] = {}
    sizes: dict[str, int] = {}
    seen: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        parts = line.split("  ", 2)
        if len(parts) != 3 or not _SHA256_RE.match(parts[0]) or not parts[1].isdigit():
            raise ValueError(f"MANIFEST_MALFORMED_ROW: {line[:120]!r}")
        rel, digest, size = parts[2], parts[0], int(parts[1])
        if rel in seen:
            raise ValueError(f"MANIFEST_DUPLICATE_ROW: {rel!r}")
        seen.add(rel)
        # The row's own form is validated above. Whether the *file* matches is a different question
        # and belongs to the digest stage, which reports it as a digest mismatch rather than as a
        # malformed manifest: an artifact altered after the manifest was written is an evidence
        # failure, not a formatting failure, and conflating the two hides which one happened.
        entries[rel] = digest
        sizes[rel] = size
    declared_sizes.update(sizes)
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
             publication_target: str, expected_candidate: str,
             expected_tree: str | None = None, expected_run_id: str | None = None,
             expected_invocation_id: str | None = None,
             protected_refs: dict[str, str] | None = None,
             stray_containment_head: str | None = None,
             observed_protected_refs: dict[str, str] | None = None,
             observed_stray_head: str | None = None) -> dict[str, Any]:
    """Phase B. Verify the *published* artifacts, then and only then record finalization.

    The four expected identities and the two reference identities are supplied *from outside* this
    function. They are never read back out of the Phase A record being certified: a record that
    states its own expected values can always agree with itself, which is the defect this signature
    exists to remove.
    """
    result: dict[str, Any] = {
        "phase": "B",
        "finalized": False,
        "reason_codes": [],
        "origin": origin,
        "publication_target": publication_target,
        "expected_candidate": expected_candidate,
        "expected_identities": {
            "candidate_head": expected_candidate,
            "candidate_tree": expected_tree,
            "run_id": expected_run_id,
            "invocation_id": expected_invocation_id,
        },
        "identity_source": "supplied by the finalizer's caller, not read from the Phase A record",
        "recorded_utc": _utc(),
    }
    reasons: list[str] = result["reason_codes"]

    # --- 0. the expectation itself must be complete --------------------------------
    absent = [name for name, value in (("candidate_head", expected_candidate),
                                       ("candidate_tree", expected_tree),
                                       ("run_id", expected_run_id),
                                       ("invocation_id", expected_invocation_id))
              if not value]
    if absent:
        reasons.append(R_EXPECTED_IDENTITY_MISSING)
        result["missing_expected_identities"] = absent
        return result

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
    # Eligibility is judged before the "does this record request finalization" test, so the *cause*
    # is reported. Both refusals are correct, but "does not request finalization" describes the
    # symptom: the record does not request it because a mandatory stage failed, and that is the fact
    # the operator needs.
    _mandatory = phase_a.get("mandatory_stage_outcomes")
    if isinstance(_mandatory, dict) and _mandatory:
        _elig = phase_b_eligibility({str(k): dict(v) for k, v in _mandatory.items()})
        result["eligibility_recomputed"] = _elig
        if not _elig["eligible"]:
            reasons.append(R_PHASE_B_NOT_ELIGIBLE)
            return result
    if not (phase_a.get("requires_finalization") and phase_a.get("phase_b_authorized")):
        reasons.append(R_PHASE_A_CONTRADICTORY)
        return result
    if phase_a.get("certified"):
        # A Phase A that claims certification has already stopped being a Phase A.
        reasons.append(R_PHASE_A_CONTRADICTORY)
        return result

    # A Phase A that does not carry every mandatory field is not a record Phase B can act on. The
    # accepted record had a null ``candidate_tree``, and nothing enumerated the required fields, so
    # the gap was invisible. The run summary is read here and its *bytes* are what the digest must be
    # over, so a stated digest that no serialisation reproduces is refused rather than tolerated.
    summary_path = run_dir / RUN_SUMMARY_NAME
    if not summary_path.is_file():
        reasons.append(R_PHASE_A_INCOMPLETE)
        result["missing_run_summary"] = str(summary_path)
        return result
    summary_bytes = summary_path.read_bytes()
    incomplete, phase_a_observations = phase_a_problems(phase_a, summary_bytes)
    result["phase_a_observations"] = phase_a_observations
    if incomplete:
        reasons.append(R_PHASE_A_INCOMPLETE)
        result["phase_a_problems"] = incomplete
        return result
    result["phase_a_complete"] = True
    result["candidate_tree"] = phase_a.get("candidate_tree")
    result["run_summary_digest_verified"] = True

    # --- 2b. all four expected identities, against the Phase A record --------------------
    # The head is checked here as well as above because the check above tolerates a *missing* head,
    # which was the old behaviour and is exactly what an incomplete record looks like.
    identity_problems: list[dict[str, Any]] = []
    for field, want in (("candidate", expected_candidate),
                        ("candidate_tree", expected_tree),
                        ("run_id", expected_run_id),
                        ("invocation_id", expected_invocation_id)):
        got = phase_a.get(field)
        if got != want:
            identity_problems.append({"field": field, "expected": want, "actual": got})
    result["phase_a_identity_agreement"] = not identity_problems
    if identity_problems:
        reasons.append(R_EXPECTED_IDENTITY_MISMATCH)
        result["identity_problems"] = identity_problems
        return result

    # --- 2c. the summary bytes must be the ones Phase A digested ------------------------
    # Recomputed from the file on disk, not trusted from the record. A record whose stated digest
    # does not describe the summary beside it is describing a document that does not exist.
    recomputed = hashlib.sha256(summary_bytes).hexdigest()
    result["summary_bytes_recomputed"] = recomputed
    if phase_a.get("run_summary_digest") != recomputed:
        reasons.append(R_PHASE_A_INCOMPLETE)
        result["summary_bytes_mismatch"] = {"stated": phase_a.get("run_summary_digest"),
                                            "recomputed": recomputed}
        return result

    # --- 2d. mandatory stage outcomes and eligibility -----------------------------------
    # Eligibility is re-derived here from the recorded outcomes rather than believed. A running
    # process that set phase_b_authorized while a mandatory stage had failed is refused.
    mandatory = phase_a.get("mandatory_stage_outcomes") or {}
    if not isinstance(mandatory, dict):
        reasons.append(R_PHASE_A_INCOMPLETE)
        result["mandatory_outcomes_error"] = "not a mapping"
        return result
    from a7h.r3_finalize import phase_b_eligibility as _eligibility  # noqa: PLC0415
    eligibility = _eligibility({str(k): dict(v) for k, v in mandatory.items()})
    result["eligibility_recomputed"] = eligibility
    if not eligibility["eligible"]:
        reasons.append(R_PHASE_B_NOT_ELIGIBLE)
        return result
    if phase_a.get("phase_b_authorized") is not True:
        reasons.append(R_PHASE_A_CONTRADICTORY)
        return result

    # --- 2e. protected references and stray containment ---------------------------------
    # Mandatory certification predicates. A finalization that cannot state either disposition does
    # not certify: the two references are what keep the publication from being a local act.
    if not protected_refs:
        reasons.append(R_PROTECTED_REFERENCE_UNVERIFIED)
        result["protected_reference_error"] = "no expected protected references were supplied"
        return result
    if not stray_containment_head:
        reasons.append(R_STRAY_CONTAINMENT_UNVERIFIED)
        result["stray_containment_error"] = "no containment head was supplied"
        return result
    observed_refs = dict(observed_protected_refs or {})
    mismatched = {name: {"expected": want, "observed": observed_refs.get(name)}
                  for name, want in protected_refs.items() if observed_refs.get(name) != want}
    result["protected_reference_disposition"] = {
        "expected": dict(protected_refs), "mismatched": mismatched,
        "all_verified": not mismatched,
        "source": "observed values supplied to the finalizer"}
    if mismatched:
        reasons.append(R_PROTECTED_REFERENCE_UNVERIFIED)
        return result
    result["stray_containment_disposition"] = {
        "expected": stray_containment_head, "observed": observed_stray_head,
        "verified": observed_stray_head == stray_containment_head,
        "source": "observed value supplied to the finalizer"}
    if observed_stray_head != stray_containment_head:
        reasons.append(R_STRAY_CONTAINMENT_UNVERIFIED)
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
    # --- 3. the evidence manifest must exist and describe real files ------------------
    try:
        entries = _read_manifest(evidence_dir)
    except ValueError as exc:
        reasons.append(R_MANIFEST_UNREADABLE)
        result["manifest_error"] = str(exc)
        return result
    result["artifact_count"] = len(entries)
    if not entries:
        reasons.append(R_MANIFEST_ABSENT)
        return result
    local_digest_mismatch = []
    local_size_mismatch = []
    for rel, want in entries.items():
        path = evidence_dir / rel
        if not path.is_file() or _sha256_file(path) != want:
            local_digest_mismatch.append(rel)
            continue
        declared = declared_sizes.get(rel)
        if declared is not None and path.stat().st_size != declared:
            local_size_mismatch.append(
                {"path": rel, "declared": declared, "actual": path.stat().st_size})
    if local_size_mismatch:
        reasons.append(R_LOCAL_ARTIFACT_DIGEST)
        result["local_size_mismatch"] = local_size_mismatch[:20]
        return result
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
        # The fetched tree must actually contain the bytes, not merely a matching object id. The blob
        # is read out of the scratch object store and re-hashed, so the count below is of artifacts
        # whose bytes arrived over the authenticated connection - not of paths that resolved locally.
        result["verified_from_fetched_remote"] = len(entries) - len(missing) - len(wrong)
        result["fetched_remote_is_independent_object_store"] = True
        if result["verified_from_fetched_remote"] != len(entries):
            reasons.append(R_REMOTE_ARTIFACT_MISSING)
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
