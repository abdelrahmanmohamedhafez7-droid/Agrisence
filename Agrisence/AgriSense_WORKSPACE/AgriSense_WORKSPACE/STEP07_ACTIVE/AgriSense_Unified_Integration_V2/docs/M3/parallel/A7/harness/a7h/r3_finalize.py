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
#: Written by the supervising parent, beside the run and never inside its hashed summary.
EXTERNAL_OBSERVATION_NAME = "external_termination_observation.json"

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
R_REMOTE_ARTIFACT_SIZE = "FETCHED_REMOTE_ARTIFACT_SIZE_MISMATCH"
R_BOUNDARY_MISMATCH = "EVIDENCE_BOUNDARY_IS_NOT_THE_DECLARED_IMMUTABLE_BOUNDARY"
R_LOCAL_ARTIFACT_DIGEST = "LOCAL_ARTIFACT_DIGEST_MISMATCH"


#: New reason codes for the authorities this revision makes non-optional.
R_ORIGIN_NOT_FIXED = "PUBLICATION_ORIGIN_IS_NOT_THE_ASSIGNED_ORIGIN"
R_TARGET_NOT_FIXED = "PUBLICATION_TARGET_IS_NOT_THE_ASSIGNED_REF"
R_CANDIDATE_NOT_REACHED = "CANDIDATE_COMMIT_NOT_REACHED"
R_CANDIDATE_TREE_NOT_THE_COMMIT = "CANDIDATE_TREE_IS_NOT_THE_COMMIT_TREE"
R_REMOTE_TREE_MISMATCH = "FETCHED_REMOTE_TREE_IS_NOT_THE_CANDIDATE_TREE"
R_MODE_UNDEFINED = "MODE_HAS_NO_MANDATORY_POPULATION"
R_REQUIRED_ARTIFACT_ABSENT = "MANDATORY_ARTIFACT_ABSENT_FROM_PACKAGE"
R_TERMINAL_RECORD_MISSING = "TERMINAL_RECORD_MISSING_OR_UNBOUND"
R_EXIT_UNBOUND = "ENCLOSING_EXIT_NOT_BOUND_TO_PHASE_A"
R_MODE_BOUND_POPULATION = "POPULATION_NOT_BOUND_TO_THE_MODE"


#: Artifacts every package must carry regardless of mode, because Phase B acts on them directly.
#: The post-package terminal record the runner writes after the evidence package is assembled.
TERMINAL_RECORD_NAME = "post_package_dispositions.json"

#: The second, append-only terminal record carrying the stages measured after the manifest was
#: generated. It is bound to the first by the first record's digest, and both are listed in the
#: published manifest, so neither is an unlisted post-manifest artifact.
TERMINAL_COMPLETION_NAME = "terminal_completion.json"

#: Stages decided after the Phase A record is written. They are carried by the terminal records
#: rather than by Phase A, and Phase B judges them from there. They remain mandatory: a stage
#: absent from every record is missing, and a stage that failed in any record is a failure.
TERMINAL_STAGE_KEYS: tuple[str, ...] = (
    "EVIDENCE_COPY",
    "EVIDENCE_SCREENING",
    "MANIFEST_COMPLETENESS",
    "COMMITTED_ARTIFACT_VERIFICATION",
    "ENCLOSING_PROCESS",
)

#: The only refusal reasons that make a first-run committed-artifact failure a prepublication
#: qualification rather than a failure. A substring test would accept ``..._NOT_COMMITTED_AND_MORE``;
#: the reason must be exactly one of these.
PERMITTED_PREPUBLICATION_REASONS: frozenset[str] = frozenset({
    "ARTIFACT_EXCLUDED_BY_IGNORE_RULE",
    "ARTIFACT_STAGED_BUT_NOT_COMMITTED",
})


ALWAYS_REQUIRED_ARTIFACTS: tuple[str, ...] = (
    "MANIFEST.sha256", PHASE_A_NAME, RUN_SUMMARY_NAME,
    TERMINAL_RECORD_NAME, TERMINAL_COMPLETION_NAME)


#: The modes whose *selected controls* can declare evidence artifacts. Only these can be asked for a
#: selected-control contribution, and only when the assignment names a population.
def selected_control_artifacts(*, manifest_path, assigned_control_ids) -> dict[str, Any]:
    """The evidence artifacts the *assigned* selected controls oblige the package to carry.

    Required membership has to come from the assignment's population, not from the package that is
    being judged. Reading it from the manifest rows in the evidence directory would let a package
    define its own completeness; reading it from the assignment is reading it from the document that
    authorised the run.

    The control manifest declares ``required_evidence_artifacts`` per control. Eight of the 165
    controls declare at least one. Those are the artifact-bearing contracts, and a mode that selects
    one of them must carry that artifact - a stage-only success is not proof of transport coverage.
    """
    from . import r3_verify  # noqa: PLC0415 - the manifest loader lives with the verifier

    if not manifest_path or not Path(manifest_path).is_file():
        raise ValueError("CONTROL_MANIFEST_ABSENT")
    manifest = r3_verify.load_manifest(Path(manifest_path))
    wanted = set(assigned_control_ids or [])
    declared: dict[str, list[str]] = {}
    for control in manifest["controls"]:
        artifacts = list(control.get("required_evidence_artifacts") or [])
        if artifacts and control["control_id"] in wanted:
            declared[control["control_id"]] = artifacts
    union: list[str] = []
    for artifacts in declared.values():
        for rel in artifacts:
            if rel not in union:
                union.append(rel)
    in_manifest = sum(1 for c in manifest["controls"]
                      if list(c.get("required_evidence_artifacts") or []))
    return {
        "assigned_control_count": len(wanted),
        "artifact_bearing_controls_in_manifest": in_manifest,
        "artifact_bearing_controls_selected": dict(sorted(declared.items())),
        "selected_control_artifact_population": sorted(union),
        "source": ("the assignment's exact selected control ids joined against the consumed control "
                   "manifest's required_evidence_artifacts"),
    }


def mode_required_artifacts(mode: str) -> tuple[str, ...]:
    """The artifacts a package must contain for ``mode``, derived from the runner's stage list.

    Not a hand-written list per mode: the mandatory stages for the mode each have a recorded
    outcome file, and a package that does not contain them is describing stages it cannot show
    ran. Deriving the set keeps it from drifting away from the stages themselves.

    The exclusion is the same one ``mandatory_stages_for`` applies, for the same reason: Phase A is
    the artifact being judged and cannot be required as its own precondition. It is required here by
    name instead, through ``ALWAYS_REQUIRED_ARTIFACTS``.
    """
    from . import r3_finalize_stage_outputs as outputs  # noqa: PLC0415

    if outputs.UNMAPPED_STAGES:
        raise ValueError(f"STAGE_HAS_NO_DECLARED_OUTPUT: {outputs.UNMAPPED_STAGES}")
    stages = mandatory_stages_for(mode)
    required = [outputs.STAGE_OUTPUT_FILES[s] for s in stages]
    for name in ALWAYS_REQUIRED_ARTIFACTS:
        if name not in required:
            required.append(name)
    return tuple(required)


#: The supervising parent's post-reap packaging record (A7-R5 B2). It is required of every subject
#: that was produced by the corrected supervisor, i.e. every subject other than the fixed historical
#: one, whose package predates the record and is pinned by its own frozen inventory.
POST_REAP_PACKAGING_NAME = "post_reap_packaging.json"

#: The records the strict (real-authority or pinned) path requires in addition to the mode's stage
#: outputs. ``controls.json`` is the producer's control-record journal and is consumed by name by the
#: finalizer's consumed-record authentication; a required set that omitted it let an inventory omit it
#: too (A7-R4 Phase B finding), which is why the derivation is now one function used by both the
#: inventory generator and the finalizer rather than two lists that have to agree by hand.
STRICT_REQUIRED_RECORDS: tuple[str, ...] = (
    "assignment.json", EXTERNAL_OBSERVATION_NAME, "controls.json")


def required_artifact_names(mode: str, *, strict: bool, supervised_packaging: bool,
                            manifest_path: Path | None = None,
                            assigned_control_ids: list[str] | None = None) -> tuple[str, ...]:
    """The complete ordered required-artifact population for a package, derived once.

    * the mode's mandatory stage outputs plus the always-required artifacts
      (``mode_required_artifacts``);
    * the strict-path records (``STRICT_REQUIRED_RECORDS``) when ``strict``;
    * the post-reap packaging record when the subject was produced by the corrected supervisor;
    * the evidence artifacts the *assigned* selected controls oblige the package to carry, when a
      manifest and the assignment's control ids are supplied.

    Both the independent inventory generator (``a7h.r5_inventory``) and the finalizer call this with
    the same arguments, so the two cannot disagree about what is required: the discriminator for an
    inventory that omits a required name is the finalizer comparing against this same derivation.
    """
    required = list(mode_required_artifacts(mode))
    if strict:
        for name in STRICT_REQUIRED_RECORDS:
            if name not in required:
                required.append(name)
    if supervised_packaging and POST_REAP_PACKAGING_NAME not in required:
        required.append(POST_REAP_PACKAGING_NAME)
    if manifest_path is not None and assigned_control_ids is not None:
        selected = selected_control_artifacts(manifest_path=manifest_path,
                                              assigned_control_ids=assigned_control_ids)
        for rel in selected["selected_control_artifact_population"]:
            if rel not in required:
                required.append(rel)
    return tuple(required)


def _evidence_roots_for(repo: Path, evidence_dir: Path) -> tuple[str, ...]:
    """The evidence roots of *this* repository, as repo-relative prefixes.

    The published tree's location is a fact about the repository being finalized, not a constant
    about the A7 checkout. Hard-coding the A7 path meant that finalizing any other repository - and
    an isolated fixture is exactly that - classified its evidence commit as a source change and
    refused it, so the negative controls could only be exercised against the live repository.
    """
    roots = list(EVIDENCE_ROOTS)
    try:
        rel = evidence_dir.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        rel = ""
    if rel:
        # Both the directory itself and its parent are accepted: finalization writes its own record
        # beside the package, and a commit that carries the package may carry a sibling record too.
        roots.append(rel.rstrip("/") + "/")
        roots.append(rel.rstrip("/").rsplit("/", 1)[0] + "/")
    return tuple(dict.fromkeys(roots))


def _evidence_only_since(repo: Path, candidate: str, head: str,
                         roots: tuple[str, ...] | None = None) -> tuple[bool, list[str]]:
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
    prefixes = tuple(roots) if roots else tuple(EVIDENCE_ROOTS)
    offenders = [path for path in changed
                 if not path.startswith(prefixes) or path.endswith((".py", ".c", ".h"))]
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
    "enclosing_exit",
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
#: Stages that are decided *by or after* Phase A closes, and which therefore cannot be part of the
#: prepublication technical requirement Phase A declares. ``ENCLOSING_PROCESS`` reports the outcome of
#: the process that contains the run -- it is produced by the supervisor, after the run, from the run's
#: own results. Requiring it of Phase A was circular: the enclosing outcome could only be zero if every
#: mandatory stage had succeeded, and one of those mandatory stages was the enclosing outcome. No
#: successful run could ever satisfy it, so the field was never a gate, only an impossibility.
#:
#: These are *not* dropped from judgement: ``ENCLOSING_PROCESS`` is still authoritative, and Phase B
#: judges it directly (see ``enclosure_disposition``). They are dropped only from the set Phase A must
#: claim to have completed before Phase B may look at it.
POST_PHASE_A_STAGES: tuple[str, ...] = (
    # The supervisor's outcome, produced after the run from the run's own results.
    "ENCLOSING_PROCESS",
    # Requires the evidence to be published, which cannot have happened when Phase A is written.
    # Requiring it of Phase A made the very first run of any new evidence permanently ineligible, and
    # the only way to pass was to re-run after committing -- which produces a *different* run, so the
    # record being certified was never the one that satisfied the condition.
    #
    # This is not a weakening: Phase B performs the committed-object verification itself, against a
    # tree it fetches from the authenticated remote (ARTIFACT_ABSENT_FROM_FETCHED_REMOTE,
    # FETCHED_REMOTE_ARTIFACT_DIGEST_MISMATCH). Local commitment is not evidence of publication and
    # never was; the check belongs where the remote can actually be asked.
    "COMMITTED_ARTIFACT_VERIFICATION",
)


def prepublication_stages_for(mode: str) -> tuple[str, ...]:
    """The mandatory stages defined *in* Phase A, whose outcomes Phase A is responsible for.

    Distinct from ``mandatory_stages_for``, which lists every stage the mode requires before a run may
    be presented as complete. Phase A can only attest the part that happens before it is written.
    """
    return tuple(s for s in mandatory_stages_for(mode) if s not in POST_PHASE_A_STAGES)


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
               # A7-R5: the rehearsal runs the authoritative population through the same stages.
               "rehearsal": r3_runner.READINESS_STAGES,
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
    required = prepublication_stages_for(mode)
    missing = [s for s in required if s not in mandatory_outcomes]
    # Judged over the stages this decision is *about*. A post-Phase-A outcome (the supervisor's exit,
    # the committed-object result) is not a failure of the prepublication requirement: it is decided
    # later, by or against a different party, and Phase B judges it directly. Counting it here is what
    # made every first run ineligible. It is reported separately rather than discarded.
    failed = [s for s, outcome in mandatory_outcomes.items()
              if s in set(required)
              and s not in MANDATORY_STAGE_EXCLUSIONS["all"]
              and not (isinstance(outcome, dict) and outcome.get("attempted")
                       and outcome.get("ok") is True)]
    post_phase_a = {s: dict(v) for s, v in mandatory_outcomes.items()
                    if s in POST_PHASE_A_STAGES and isinstance(v, dict)}
    eligible = not missing and not failed
    return {
        "eligible": eligible,
        "basis": ("every prepublication technical stage attempted and succeeded" if eligible
                  else "not eligible: " + "; ".join(
                      [f"missing={missing}"] if missing else [] + [f"failed={failed}"]).strip("; ")),
        "mode": mode,
        "required_stages": list(required),
        "post_phase_a_stages": [s for s in mandatory_stages_for(mode)
                                if s in POST_PHASE_A_STAGES],
        "stage_source": "a7h.r3_runner stage definitions for this mode",
        "missing_stages": missing,
        "unsuccessful_stages": failed,
        "post_phase_a_outcomes": post_phase_a,
        "post_phase_a_judged_here": False,
        "derived_from": "actual recorded mandatory stage outcomes",
        "unconditional_literal": False,
    }


def _validate_terminal_row(name: str, row: Any) -> dict[str, Any]:
    """One terminal stage row, or a refusal naming why it is not a stage record at all."""
    if not isinstance(row, dict):
        raise ValueError(f"TERMINAL_STAGE_NOT_A_RECORD: {name}")
    if row.get("pending") is True:
        # Explicitly not yet measured. It is not a success and not a failure: it is a gap, and the
        # completion record must supply the measurement.
        return dict(row)
    if type(row.get("attempted")) is not bool or type(row.get("ok")) is not bool:
        raise ValueError(f"TERMINAL_STAGE_FIELDS_INVALID: {name}")
    return dict(row)


def read_terminal_record(run_dir: Path, *, phase_a: dict[str, Any],
                         summary_bytes: bytes) -> dict[str, Any]:
    """Read the terminal record and verify it is bound to *this* Phase A record and summary.

    The binding is the point: a terminal record that describes a different run, candidate, tree,
    invocation, summary or manifest is not evidence about this one, and a record that carries no
    binding at all is not a terminal record. Both are refused rather than read.
    """
    path = run_dir / TERMINAL_RECORD_NAME
    if not path.is_file():
        raise ValueError(f"TERMINAL_RECORD_MISSING: {path}")
    record = json.loads(path.read_text(encoding="utf-8"))
    binding = record.get("binding")
    if not isinstance(binding, dict):
        raise ValueError("TERMINAL_RECORD_NOT_DIGEST_BOUND")
    expected = {
        "phase_a_outcome_digest": phase_a.get("outcome_digest"),
        "run_summary_digest": phase_a.get("run_summary_digest"),
        "summary_sha256": hashlib.sha256(summary_bytes).hexdigest(),
        "candidate": phase_a.get("candidate"),
        "candidate_tree": phase_a.get("candidate_tree"),
        "run_id": phase_a.get("run_id"),
        "invocation_id": phase_a.get("invocation_id"),
        "mode": phase_a.get("mode"),
    }
    mismatched = {key: {"recorded": binding.get(key), "expected": value}
                  for key, value in expected.items() if binding.get(key) != value}
    if mismatched:
        raise ValueError(f"TERMINAL_RECORD_BINDING_MISMATCH: {sorted(mismatched)}")
    for key in TERMINAL_STAGE_KEYS:
        if key in record:
            _validate_terminal_row(key, record[key])
    return record


def read_terminal_completion(run_dir: Path, *, terminal_record: dict[str, Any],
                             terminal_bytes: bytes) -> dict[str, Any]:
    """Read the append-only completion record and verify it continues *this* terminal record."""
    path = run_dir / TERMINAL_COMPLETION_NAME
    if not path.is_file():
        raise ValueError(f"TERMINAL_COMPLETION_MISSING: {path}")
    record = json.loads(path.read_text(encoding="utf-8"))
    recorded = record.get("terminal_record_sha256")
    actual = hashlib.sha256(terminal_bytes).hexdigest()
    if recorded != actual:
        raise ValueError("TERMINAL_COMPLETION_DOES_NOT_CONTINUE_THE_TERMINAL_RECORD")
    for key in TERMINAL_STAGE_KEYS:
        if key in record:
            _validate_terminal_row(key, record[key])
    return record


def terminal_stage_outcomes(*records: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The stage outcomes carried by the terminal records, and nothing else.

    Records also carry booleans and binding objects; reading every key as a stage would let a
    non-stage key be judged as one, so the stage names are named here.

    A later record may add a measurement, but it may not override a failure that an earlier record
    already measured: a stage that failed once is a failure, and a second record cannot quietly
    replace it with a success.
    """
    outcomes: dict[str, dict[str, Any]] = {}
    for record in records:
        for key, value in record.items():
            if str(key) not in TERMINAL_STAGE_KEYS or not isinstance(value, dict):
                continue
            row = _validate_terminal_row(str(key), value)
            if row.get("pending") is True:
                outcomes.setdefault(str(key), row)
                continue
            previous = outcomes.get(str(key))
            if previous is None or previous.get("pending") is True:
                outcomes[str(key)] = row
            elif previous.get("ok") is False and row.get("ok") is True:
                # A measured failure stands. The later success is recorded beside it as a
                # disagreement rather than allowed to erase it.
                merged = dict(previous)
                merged["later_record_claims_success"] = True
                merged["later_record"] = row
                merged["disagreement"] = "A TERMINAL RECORD CANNOT OVERRIDE A MEASURED FAILURE"
                outcomes[str(key)] = merged
            else:
                outcomes[str(key)] = row
    return outcomes


def terminal_eligibility(phase_a: dict[str, Any], terminal: dict[str, Any], *,
                         mode: str, completion: dict[str, Any] | None = None) -> dict[str, Any]:
    """Terminal eligibility: Phase A's own stages plus the measured post-package outcomes.

    ``phase_b_eligibility`` alone cannot decide this. Phase A is written before the evidence
    package exists, so the packaging stages are necessarily absent from it; judging Phase A alone
    made the first run of any new evidence permanently ineligible, which is the defect this
    replaces. The terminal records supply exactly those outcomes, digest-bound to the Phase A
    record, to the frozen summary bytes and to each other.
    """
    required = tuple(dict.fromkeys(
        (*prepublication_stages_for(mode), "COMMITTED_ARTIFACT_VERIFICATION")))
    outcomes = {str(k): dict(v) for k, v in (phase_a.get("mandatory_stage_outcomes") or {}).items()}
    outcomes.update(terminal_stage_outcomes(terminal, completion or {}))
    missing = [s for s in required if s not in outcomes]
    pending = [s for s in required if s in outcomes and outcomes[s].get("pending") is True]
    unsuccessful = [s for s in required if s in outcomes
                    and outcomes[s].get("pending") is not True
                    and not (outcomes[s].get("attempted") and outcomes[s].get("ok") is True)]
    # The one permitted qualification: a first run whose evidence is not yet published fails
    # COMMITTED_ARTIFACT_VERIFICATION for exactly a permitted prepublication reason. This is not a
    # waiver - Phase B still verifies the published objects itself against the authenticated remote.
    permitted: list[str] = []
    remaining = list(unsuccessful)
    if remaining == ["COMMITTED_ARTIFACT_VERIFICATION"]:
        row = outcomes["COMMITTED_ARTIFACT_VERIFICATION"]
        tokens = [t for t in str(row.get("reason") or "").split(",") if t]
        codes = [str(c) for c in (row.get("observed", {}).get("reason_codes") or [])]
        if tokens and all(t in PERMITTED_PREPUBLICATION_REASONS for t in tokens) and (
                not codes or all(c in PERMITTED_PREPUBLICATION_REASONS for c in codes)):
            permitted, remaining = remaining, []
    eligible = not missing and not pending and not remaining
    return {
        "eligible": eligible,
        "basis": ("every mandatory stage attempted and succeeded" if eligible
                  else "not eligible: " + "; ".join(
                      [f"missing={missing}"] if missing else []
                      + [f"pending={pending}"] if pending else []
                      + [f"failed={remaining}"] if remaining else []).strip("; ")),
        "mode": mode,
        "required_stages": list(required),
        "stage_source": "Phase A record plus the digest-bound terminal records",
        "missing_stages": missing,
        "pending_stages": pending,
        "unsuccessful_stages": unsuccessful,
        "permitted_prepublication_stages": permitted,
        "derived_from": "actual recorded stage outcomes, pre- and post-package",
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
        # The runner's own judgement of this process's exit. It is known before anything is hashed
        # (it is derived from the ledger, not from packaging), so recording it here is not a future
        # publication result folded into a digest. Phase B binds it against the stage outcomes:
        # an exit that disagrees with what the run actually did describes a different execution.
        "enclosing_exit": summary.get("enclosing_exit"),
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
    lines = proc.stdout.splitlines()
    if len(lines) != 1:
        return None, "expected exactly one remote ref row"
    parts = lines[0].split("\t")
    if len(parts) != 2 or parts[1] != ref or not re.fullmatch(r"[0-9a-f]{40}", parts[0]):
        return None, "noncanonical or unrelated remote ref row"
    return parts[0], ""



#: Reason code for a reference set that disagrees with a *fresh* observation of the remote.
R_REFERENCE_OBSERVATION_FORGED = "REFERENCE_OBSERVATION_CONTRADICTS_THE_REMOTE"

#: A protected ref the remote does not hold. Distinct from R_REMOTE_UNREACHABLE: conflating them
#: reported a missing ref as an authentication failure, so the operator was told to fix their
#: credentials when the ref had in fact been deleted or renamed.
R_PROTECTED_REFERENCE_MISSING = "MISSING_PROTECTED_REFERENCE"

#: The enclosing exit was not observed by a process external to the runner. Distinct from
#: R_EXIT_UNBOUND, which covers an exit that is present but inconsistent: this one covers an exit whose
#: *provenance* is not external, which is the defect this distinction exists to make visible.
R_BOUNDARY_REQUIRED = "MANDATORY_INDEPENDENT_EVIDENCE_BOUNDARY_ABSENT"
R_ASSIGNMENT_MISSING = "MISSING_INDEPENDENT_PREEXECUTION_ASSIGNMENT"
R_ASSIGNMENT_MISMATCH = "INDEPENDENT_ASSIGNMENT_DISAGREES_WITH_THE_RUN"
R_ASSIGNMENT_DIGEST_REQUIRED = "MISSING_PINNED_ASSIGNMENT_DIGEST"
R_INVENTORY_UNPINNED = "INVENTORY_IS_NOT_AUTHENTICATED_AT_A_PINNED_COMMIT"
R_INVENTORY_DIGEST = "PINNED_INVENTORY_DIGEST_DOES_NOT_MATCH_THE_FETCHED_BYTES"
R_INVENTORY_UNREQUIRED_FIELD = "PINNED_INVENTORY_IS_MISSING_A_REQUIRED_FIELD"
R_INVENTORY_PATH_NOT_CANONICAL = "INVENTORY_ROW_PATH_IS_NOT_CANONICAL"
R_INVENTORY_ROW_UNMEASURED = "INVENTORY_ROW_LACKS_A_FINALIZED_SIZE_OR_DIGEST"
R_SELECTOR_POPULATION = "SELECTOR_POPULATION_IS_NOT_THE_INDEPENDENTLY_ASSIGNED_ONE"
R_POPULATION_NOT_ASSIGNED = "POPULATION_IS_NOT_THE_INDEPENDENTLY_ASSIGNED_ONE"
R_EXTERNAL_OBSERVATION_MISSING = "MISSING_EXTERNAL_TERMINATION_OBSERVATION"
R_EXTERNAL_OBSERVATION_INVALID = "EXTERNAL_TERMINATION_OBSERVATION_INVALID"

# ---------------------------------------------------------------------------
# fixed publication authority
# ---------------------------------------------------------------------------
#: The approved repository and destination, as literals. These are the authority. A caller may not
#: state them, and their absence from the environment may not remove them: the previous code compared
#: against ``assigned_origin`` only when it was not None, and the normal CLI supplied it from an
#: optional environment variable, so an unset variable silently deleted the controlling authority and
#: any origin at all became acceptable. An authority that a caller can switch off by saying nothing is
#: not an authority.
FIXED_ORIGIN = "https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git"
FIXED_PUBLICATION_TARGET = "refs/heads/arena/2992a1da-agrisence"

#: Where a disposable fixture is *explicitly* declared. Fixture authority is confined to this mode and
#: cannot reach real publication or authoritative execution: the flag is checked against the literal
#: it was granted for, and a fixture run never reports itself as published authority.
FIXTURE_AUTHORITY_ENV = "A7_FIXTURE_AUTHORITY"
#: The disposable root a fixture grant is confined to. Declared explicitly by whoever created the
#: fixture; never inferred from the repository under test.
FIXTURE_ROOT_ENV = "A7_FIXTURE_ROOT"
R_FIXTURE_AUTHORITY_MISUSE = "FIXTURE_AUTHORITY_CANNOT_ACTIVATE_REAL_PUBLICATION"


#: Transport prefixes that reach a network repository. A disposable fixture is a local object store;
#: a grant that points at anything in this set is a grant to publish over the network under a
#: different name, which is the one thing fixture authority may never become.
_NONLOCAL_TRANSPORT_PREFIXES = ("http://", "https://", "ssh://", "git://", "ftp://", "rsync://")


def fixture_isolation(*, origin: str | None, fixture_grant: str, fixture_root: str | None) -> dict:
    """Establish that a fixture grant names a disposable local repository and nothing else.

    The previous fixture path compared the requested origin against the granted string and stopped
    there, so ``fixture_root`` was recorded but never enforced: a grant naming any local directory
    matched, and a grant naming a *different* local directory matched as long as the caller passed the
    same one back. This decides the isolation question instead of restating the grant:

    * the origin must be local, with no network transport of any kind;
    * the canonical path must lie inside the explicitly assigned fixture root;
    * resolving symlinks must not move it outside that root;
    * it must not be the real repository, by canonical path or by its own configured remote.

    Only four observations - no probe writes anything. The caller runs this *before* any Git operation
    that could have an effect, which is what makes it isolation rather than a post-hoc description.
    """
    problems: list[str] = []
    evidence: dict = {"granted": fixture_grant, "requested_origin": origin,
                      "assigned_fixture_root": fixture_root}

    if not origin:
        return {"isolated": False, "problems": ["FIXTURE_ORIGIN_ABSENT"], "evidence": evidence}

    lowered = origin.lower()
    for prefix in _NONLOCAL_TRANSPORT_PREFIXES:
        if lowered.startswith(prefix):
            problems.append("FIXTURE_ORIGIN_USES_A_NONLOCAL_TRANSPORT")
            break
    # A scp-style remote (``host:path``) has no scheme, so it has to be excluded separately.
    if "://" not in origin and ":" in origin.split("/")[0]:
        problems.append("FIXTURE_ORIGIN_USES_A_NONLOCAL_TRANSPORT")
    # An alias of the real repository is still the real repository.
    stripped = origin.rstrip("/")
    real_forms = {FIXED_ORIGIN.rstrip("/"),
                  FIXED_ORIGIN.rstrip("/")[:-4] if FIXED_ORIGIN.rstrip("/").endswith(".git") else "",
                  "github.com/abdelrahmanmohamedhafez7-droid/Agrisence"}
    if stripped in real_forms or stripped.endswith("abdelrahmanmohamedhafez7-droid/Agrisence"):
        problems.append("FIXTURE_ORIGIN_IS_AN_ALIAS_OF_THE_REAL_REPOSITORY")

    raw_path = origin
    if raw_path.startswith("file://"):
        raw_path = raw_path[len("file://"):]
    path = Path(raw_path)
    try:
        canonical = path.resolve(strict=True)
    except OSError:
        canonical = path.resolve()
        problems.append("FIXTURE_ORIGIN_DOES_NOT_EXIST")
    evidence["canonical_origin_path"] = str(canonical)

    if not fixture_root:
        problems.append("FIXTURE_ROOT_NOT_ASSIGNED")
    else:
        try:
            root_canonical = Path(fixture_root).resolve(strict=True)
        except OSError:
            root_canonical = Path(fixture_root).resolve()
            problems.append("FIXTURE_ROOT_DOES_NOT_EXIST")
        evidence["canonical_fixture_root"] = str(root_canonical)
        # ``..`` segments are removed by resolve() above, so a path that climbed out of the root is
        # outside it here even though its literal prefix looked right.
        if root_canonical not in canonical.parents and canonical != root_canonical:
            problems.append("FIXTURE_ORIGIN_ESCAPES_THE_ASSIGNED_FIXTURE_ROOT")
        # A symlink pointing out of the root resolves outside it; comparing the literal path would
        # have missed exactly that.
        if canonical.is_symlink() or (canonical != path.resolve() and canonical != path):
            evidence["symlink_observed"] = True

    # The real repository cannot be a disposable fixture, however it is spelled.
    real_repo = Path(os.environ.get("A7_REPO_ROOT") or "/home/user/Agrisence").resolve()
    evidence["real_repository"] = str(real_repo)
    if canonical == real_repo or real_repo in canonical.parents:
        problems.append("FIXTURE_ORIGIN_IS_THE_REAL_REPOSITORY")
    # If the candidate fixture has a configured origin naming the real repository, it is a clone of
    # the real thing wearing a local path.
    try:
        configured = subprocess.run(["git", "-C", str(canonical), "remote", "get-url", "origin"],
                                    capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        configured = ""
    if configured:
        evidence["fixture_configured_origin"] = configured
        if configured.rstrip("/") in real_forms:
            problems.append("FIXTURE_REPOSITORY_PUBLISHES_TO_THE_REAL_ORIGIN")

    return {
        "isolated": not problems,
        "problems": problems,
        "evidence": evidence,
        # Stated explicitly so no reader can take an isolated fixture for a certification.
        "certification_disposition": ("DISPOSABLE_FIXTURE_ONLY" if not problems
                                      else "REFUSED_NOT_A_FIXTURE"),
        "may_activate_real_publication": False,
        "may_activate_authoritative_execution": False,
    }


def resolve_publication_authority(*, origin: str | None, publication_target: str | None,
                                  caller_origin: str | None = None,
                                  caller_target: str | None = None,
                                  fixture_root: str | None = None) -> dict[str, Any]:
    """Decide the publication authority, from the literals, for this call.

    Two modes exist and they are never mixed:

    * **real** -- the default. The authority is ``FIXED_ORIGIN`` / ``FIXED_PUBLICATION_TARGET`` and
      nothing else. A caller value that disagrees is a refusal, not a preference.
    * **fixture** -- only when ``A7_FIXTURE_AUTHORITY`` explicitly grants it *and* the origin is the
      one that grant names. A fixture grant is scoped to its own literal, so it cannot be widened to
      the real repository, and a real-path call cannot borrow fixture tolerance.

    The return value states which mode applied, so the caller cannot be mistaken about what it got.
    """
    granted = os.environ.get(FIXTURE_AUTHORITY_ENV, "").strip()
    # The disposable root may be declared explicitly; a caller that passes one still wins, so the
    # existing parameter keeps its meaning and the declaration only fills a gap.
    if fixture_root is None:
        fixture_root = os.environ.get(FIXTURE_ROOT_ENV) or None
    if granted:
        # A fixture grant authorises exactly the repository it names. Anything else -- including the
        # real origin -- still has to satisfy the real authority.
        if origin is not None and origin.rstrip("/") == granted.rstrip("/") \
                and granted.rstrip("/") != FIXED_ORIGIN.rstrip("/"):
            # Naming a disposable repository is not the same as *being* one. The isolation question is
            # decided here, before any Git operation could run, rather than assumed from the fact that
            # the grant and the request happen to agree.
            isolation = fixture_isolation(origin=origin, fixture_grant=granted,
                                          fixture_root=fixture_root)
            if not isolation["isolated"]:
                return {"mode": "refused", "reasons": isolation["problems"],
                        "isolation": isolation, "real_publication": False,
                        "fixture_root": fixture_root,
                        "certification_disposition": "REFUSED_NOT_A_FIXTURE"}
            return {"mode": "fixture", "authorised_origin": granted,
                    "authorised_target": publication_target,
                    "real_publication": False, "fixture_root": fixture_root,
                    "isolation": isolation,
                    "fixture_root_enforced": True,
                    # A fixture is never a certification, whatever it proves locally.
                    "certification_disposition": "DISPOSABLE_FIXTURE_ONLY",
                    "may_activate_real_publication": False,
                    "may_activate_authoritative_execution": False,
                    "source": "explicit disposable fixture grant, isolation verified"}
        reasons = []
        if granted.rstrip("/") == FIXED_ORIGIN.rstrip("/"):
            reasons.append("FIXTURE_GRANT_NAMES_THE_REAL_REPOSITORY")
        else:
            reasons.append("FIXTURE_GRANT_DOES_NOT_MATCH_THE_REQUESTED_ORIGIN")
        return {"mode": "refused", "reasons": reasons, "real_publication": False,
                "fixture_root": fixture_root}

    problems = []
    want_origin = FIXED_ORIGIN.rstrip("/")
    if origin is not None and origin.rstrip("/") != want_origin:
        problems.append("ORIGIN_IS_NOT_THE_FIXED_APPROVED_ORIGIN")
    if publication_target is not None:
        got = (publication_target if publication_target.startswith("refs/")
               else f"refs/heads/{publication_target}")
        if got != FIXED_PUBLICATION_TARGET:
            problems.append("TARGET_IS_NOT_THE_FIXED_APPROVED_REF")
    # Caller-supplied "assignments" are advisory at most. Agreement between two caller values is not
    # authority: two untrusted parties agreeing is not evidence.
    advisory_disagreement = {}
    if caller_origin is not None and caller_origin.rstrip("/") != want_origin:
        advisory_disagreement["origin"] = {"caller": caller_origin, "authority": FIXED_ORIGIN}
    if caller_target is not None:
        ct = (caller_target if caller_target.startswith("refs/")
              else f"refs/heads/{caller_target}")
        if ct != FIXED_PUBLICATION_TARGET:
            advisory_disagreement["publication_target"] = {"caller": caller_target,
                                                           "authority": FIXED_PUBLICATION_TARGET}
    return {"mode": "real", "authorised_origin": FIXED_ORIGIN,
            "authorised_target": FIXED_PUBLICATION_TARGET,
            "real_publication": not problems,
            "problems": problems,
            "caller_values_are_advisory_only": True,
            "caller_disagreement": advisory_disagreement,
            "authority_source": "fixed approved literals in the A7 disposition",
            "source": "fixed approved literals"}

#: The stray ref whose head is frozen as the containment literal.
_STRAY_CONTAINMENT_REF = "refs/heads/arena/2992a1da-agrisense"


def observe_remote_refs(origin: str, refs) -> dict[str, Any]:
    """Ask the authenticated remote, once, what it holds for ``refs``.

    This is the only source of protected-reference truth. The previous path took the observations from
    the caller (``A7_OBSERVED_PROTECTED_REFS`` / ``A7_OBSERVED_STRAY_HEAD``) and then recorded them as
    "observed values supplied to the finalizer". A caller that supplied the expected values as the
    observations always agreed with itself, so the check could never fail: it certified the caller's
    claim about the remote, not the remote.

    Each ref is resolved individually so an absent ref is distinguishable from a reachable remote. A
    ref that is absent comes back as ``None`` -- the caller's claim of a specific head for it is then
    a contradiction, not a match.
    """
    observed: dict[str, str | None] = {}
    errors: dict[str, str] = {}
    absent: dict[str, str] = {}
    for name in refs:
        ref = f"refs/heads/{name}"
        proc = subprocess.run(["git", "ls-remote", "--exit-code", origin, ref],
                              capture_output=True, text=True, timeout=180)
        if proc.returncode == 0:
            lines = proc.stdout.splitlines()
            parts = lines[0].split("\t") if len(lines) == 1 else []
            if len(parts) == 2 and parts[1] == ref and re.fullmatch(r"[0-9a-f]{40}", parts[0]):
                observed[name] = parts[0]
            else:
                observed[name] = None
                errors[name] = "noncanonical or incomplete exact ref response"
        elif proc.returncode == 2:
            # ``--exit-code`` returns 2 for "no matching refs": the remote answered, and the answer
            # was that this ref does not exist. That is a missing reference, not a failed
            # authentication, and the two must not be reported as the same thing.
            observed[name] = None
            absent[name] = "ref is absent from the remote"
        else:
            observed[name] = None
            errors[name] = proc.stderr.strip()[:400] or f"ls-remote exit {proc.returncode}"
    return {"origin": origin, "observed": observed, "errors": errors, "absent": absent,
            "method": "git ls-remote against the authenticated origin, one ref at a time",
            "authenticated": not errors}


def observe_remote_head(origin: str, ref: str) -> tuple[str | None, str]:
    """Fresh observation of a single ref, including the absence case."""
    return _ls_remote(origin, ref)

def _fetch_commit_into_scratch(origin: str, commit: str) -> tuple[Path | None, str]:
    """Fetch one commit by identity into its own throwaway object store.

    Separate from ``_fetch_into_scratch`` because it answers a different question. Fetching the
    published ref with ``--depth=1`` deliberately brings only the head, so asking the *scratch*
    store about the candidate could only ever fail - and "the remote advertises this commit" was
    therefore never independently established, only assumed from the local repository.
    """
    scratch = Path(tempfile.mkdtemp(prefix="a7-candidate-"))
    try:
        init = subprocess.run(["git", "init", "--bare", "-q", str(scratch)],
                              capture_output=True, text=True, timeout=120)
        if init.returncode != 0:
            return None, init.stderr.strip()[:400]
        fetch = subprocess.run(["git", "-C", str(scratch), "fetch", "--no-tags", origin, commit],
                               capture_output=True, text=True, timeout=900)
        if fetch.returncode != 0:
            shutil.rmtree(scratch, ignore_errors=True)
            return None, fetch.stderr.strip()[:600]
        # The bytes must actually be present after the fetch, not merely requested.
        check = subprocess.run(["git", "--git-dir", str(scratch), "cat-file", "-e", f"{commit}^{{commit}}"],
                               capture_output=True, text=True, timeout=120)
        if check.returncode != 0:
            shutil.rmtree(scratch, ignore_errors=True)
            return None, "the remote did not supply the object"
        return scratch, ""
    except Exception as exc:
        shutil.rmtree(scratch, ignore_errors=True)
        return None, f"{type(exc).__name__}: {exc}"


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


def _tree_of_commit(scratch: Path, sha: str) -> tuple[str | None, str]:
    """The tree id of a commit fetched into the scratch object store."""
    proc = subprocess.run(["git", "--git-dir", str(scratch), "rev-parse", f"{sha}^{{tree}}"],
                          capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        return None, proc.stderr.strip()[:300]
    return proc.stdout.strip(), ""


def _blob_bytes_and_digest(scratch: Path, sha: str, repo_relpath: str):
    """The fetched object's byte length and SHA-256, read once from the fetched tree.

    Size and digest are taken from the same bytes, so they cannot describe different content. The
    remote size is compared against the *independently finalized* expected size, never against a size
    derived from the fetched object itself -- a comparison against itself always agrees.
    """
    proc = subprocess.run(["git", "-C", str(scratch), "cat-file", "blob", f"{sha}:{repo_relpath}"],
                          capture_output=True, timeout=300)
    if proc.returncode != 0:
        return None, None, proc.stderr.decode("utf-8", "replace")[:300]
    return len(proc.stdout), hashlib.sha256(proc.stdout).hexdigest(), ""


def _blob_digest(scratch: Path, sha: str, repo_relpath: str) -> tuple[str | None, str]:
    proc = subprocess.run(["git", "-C", str(scratch), "cat-file", "blob", f"{sha}:{repo_relpath}"],
                          capture_output=True, timeout=300)
    if proc.returncode != 0:
        return None, proc.stderr.decode("utf-8", "replace")[:300]
    return hashlib.sha256(proc.stdout).hexdigest(), ""


# Historical closeout: only the consumer is newer than the immutable subject.
# The ordinary finalizer retains its candidate-to-head evidence-only rule.
HISTORICAL_CANDIDATE = "3b73fe2f83ed0e94a993cdeae040e8587eb407a6"
HISTORICAL_TREE = "b54fc46ca2953b62564851bad666cf77390ac303"
HISTORICAL_PARENT = "969fde276d6350343a048cd94bbca1a352690440"
HISTORICAL_BOUNDARY = ("205704c31802261fcb21931b60e9e76ad3451465",
                       "d1ffcc96c3a3c1a762fac677d3ef724e6816a95b")
HISTORICAL_INVENTORY = ("cc7b6b5d08eb000f5a7e9ee4e69320836260b407",
                        "1f79323523d74c94f63ffc62dceca61a03085735",
                        "d1afa93bb3d5a7637f10370bf6cb4dc53db4caf9bbfdcd0f169f2ee3094bc07b")
HISTORICAL_RUN = "a7cp01-run.ubSlXhQM"
HISTORICAL_ASSIGNMENT_SHA = "1a44e7d4ab78cc07d0308deae6d930f31791ab7edff5c1048834440a50c7c22e"
HISTORICAL_OBSERVATION_SHA = "c14c1c855e979de661b4208d8411dcb4767cc3cc5eebf56d3a9909b3fe30c4f8"
_A7_REPO_REL = EVIDENCE_ROOTS[0].removesuffix("development/")
HISTORICAL_RUN_REL = (_A7_REPO_REL + "development/r3_authoritative_runner_engineering/"
                      "bounded_readiness/" + HISTORICAL_RUN)
HISTORICAL_INVENTORY_REL = (_A7_REPO_REL + "development/r3_deliverable_gated_source_closure/"
                            "g02_final_binding_closeout/EXPECTED_INVENTORY.json")
CLOSEOUT_RESULT_REL = (_A7_REPO_REL + "development/r3_deliverable_gated_source_closure/"
                       "g02_incident_contained_historical_consumer_closeout/ACTUAL_FINALIZER_RESULT.json")
#: A7-R5 B1. The evidence root every authoritative-capable run publishes under, and the root under
#: which each such subject's *additive* finalizer result is assigned. The assignment is canonical and
#: run-bound: it is derived from the subject's own evidence directory name and from nothing the caller
#: supplies, it lies outside the evidence directory it describes, and the historical subject keeps its
#: own literal path untouched. A subject that is not under the evidence root has no assigned output.
AUTHORITATIVE_EVIDENCE_REL = (_A7_REPO_REL + "development/r3_authoritative_runner_engineering/"
                              "bounded_readiness")
ADDITIVE_RESULT_ROOT_REL = (_A7_REPO_REL + "development/r3_deliverable_gated_source_closure/"
                            "authoritative_subject_closeouts")
ADDITIVE_RESULT_NAME = "ACTUAL_FINALIZER_RESULT.json"
EXPECTED_INVENTORY_NAME = "EXPECTED_INVENTORY.json"
_RUN_ID_RE = re.compile(r"a7cp01-run\.[A-Za-z0-9][A-Za-z0-9._-]{0,120}")


def canonical_run_id(run_id: Any) -> bool:
    """A run id is a single canonical path component in the runner's own namespace."""
    return isinstance(run_id, str) and bool(_RUN_ID_RE.fullmatch(run_id))


def assigned_result_rel(run_rel: str) -> str | None:
    """The assigned additive result path for a real subject, or None when none is assigned.

    ``run_rel`` is the subject's repository-relative evidence directory. The historical subject maps
    to its literal closeout path exactly as before. Any other subject directly under the authoritative
    evidence root, named by a canonical run id, maps to
    ``<ADDITIVE_RESULT_ROOT_REL>/<run_id>/ACTUAL_FINALIZER_RESULT.json``. Nothing else is assigned.
    """
    if not isinstance(run_rel, str) or not run_rel:
        return None
    if run_rel == HISTORICAL_RUN_REL:
        return CLOSEOUT_RESULT_REL
    prefix = AUTHORITATIVE_EVIDENCE_REL + "/"
    if not run_rel.startswith(prefix):
        return None
    run_id = run_rel[len(prefix):]
    if "/" in run_id or not _RUN_ID_RE.fullmatch(run_id) or run_id == HISTORICAL_RUN:
        return None
    return f"{ADDITIVE_RESULT_ROOT_REL}/{run_id}/{ADDITIVE_RESULT_NAME}"


def assigned_inventory_rel(run_rel: str) -> str | None:
    """Where a real subject's independent expected inventory is published (A7-R5 B4).

    Beside the additive result, under the subject's own closeout directory: outside the evidence
    boundary it describes, so publishing it never touches the boundary, and separate from the result
    so the inventory commit precedes finalization. The historical subject keeps its literal path.
    """
    if run_rel == HISTORICAL_RUN_REL:
        return HISTORICAL_INVENTORY_REL
    result = assigned_result_rel(run_rel)
    if result is None:
        return None
    return result.rsplit("/", 1)[0] + "/" + EXPECTED_INVENTORY_NAME


R_REHEARSAL_NEVER_CERTIFIES = "REHEARSAL_MODE_CANNOT_BE_CERTIFIED_UNDER_REAL_AUTHORITY"
#: A7-R5 acceptance (issue B). Under the real fixed authority, ``certified`` is a statement about an
#: *authoritative* execution. A prospective (non-historical) subject whose consumed records say it ran
#: as host-only, readiness or rehearsal may have its publication finalized, but it is never certified:
#: the authoritative population executed under an owner authorization is the only thing the real
#: certification scope names. The fixed historical subject keeps its separately assigned behaviour.
R_NON_AUTHORITATIVE_NEVER_CERTIFIES = "NON_AUTHORITATIVE_EXECUTION_CANNOT_BE_CERTIFIED_UNDER_REAL_AUTHORITY"
R_INVENTORY_NOT_SEPARATE = "INVENTORY_IS_NOT_PUBLISHED_SEPARATELY_FROM_THE_BOUNDARY"


def authoritative_execution_provenance(*, phase_a_mode: Any, assigned_mode: Any, expected_mode: Any,
                                       assignment: Any) -> dict[str, Any]:
    """Whether the consumed records establish an authoritative execution (issue B).

    Five values, no one of which the run can supply for itself: the digest-verified Phase A mode,
    the mode in the pre-spawn assignment (bytes authenticated against the parent's pinned digest),
    the caller's independent mode pin, the owner assignment's approved execution mode as the parent
    recorded it before the spawn, and the parent's read-only authorization preflight. Every one must
    say ``authoritative``; anything else is a finalized-but-uncertified subject under the real
    authority. Pure, so the decision can be tested without a remote.
    """
    consumed = assignment if isinstance(assignment, dict) else {}
    provenance = {
        "phase_a_mode": phase_a_mode,
        "assigned_mode": assigned_mode,
        "expected_mode": expected_mode,
        "approved_execution_mode": (consumed.get("explicit_assignment") or {}).get(
            "approved_execution_mode"),
        "authorization_preflight_record_accepted": (
            (consumed.get("authorization_preflight") or {}).get("record_accepted")),
    }
    executed_authoritative = (
        provenance["phase_a_mode"] == "authoritative"
        and provenance["assigned_mode"] == "authoritative"
        and provenance["expected_mode"] == "authoritative"
        and provenance["approved_execution_mode"] == "authoritative"
        and provenance["authorization_preflight_record_accepted"] is True)
    return {**provenance, "executed_authoritative": executed_authoritative,
            "source": ("digest-verified Phase A; pre-spawn assignment authenticated by the pinned "
                       "digest; the caller's independent mode pin")}
R_PACKAGING_RECORD = "POST_REAP_PACKAGING_RECORD_MISSING_OR_UNBOUND"
R_ADDITIVE_RESULT_NOT_ASSIGNED = "ADDITIVE_RESULT_IS_NOT_THE_ASSIGNED_RUN_BOUND_PATH"
R_CONSUMER_IDENTITY = "CORRECTED_CONSUMER_IDENTITY_MISMATCH"
R_CONSUMED_BYTES = "CONSUMED_RECORD_BYTES_NOT_AUTHENTICATED"
R_STAGE_COHERENCE = "STAGE_ATTEMPT_OK_EXIT_CONTRADICTION"


def _canonical_rel(value: Any) -> bool:
    return (isinstance(value, str) and bool(value) and "\\" not in value
            and not any(ord(ch) < 32 or ord(ch) == 127 for ch in value)
            and all(p not in ("", ".", "..") for p in value.split("/"))
            and not any(p != p.strip() for p in value.split("/")))


def _strict_json(raw: bytes) -> dict[str, Any]:
    def pairs(values):
        obj = {}
        for k, v in values:
            if k in obj:
                raise ValueError("duplicate JSON key: " + k)
            obj[k] = v
        return obj
    def bad_constant(value):
        raise ValueError("nonfinite JSON value: " + value)
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=bad_constant)
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def _same_json(left, right):
    # Unlike Python dict equality, this distinguishes true from 1.
    return json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps(right, sort_keys=True, allow_nan=False)


def _raw_blob(repo: Path, commit: str, path: str) -> bytes:
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or not _canonical_rel(path):
        raise ValueError("noncanonical blob identity")
    proc = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", f"{commit}:{path}"],
                          capture_output=True, timeout=300)
    if proc.returncode != 0:
        raise ValueError("missing committed object: " + path)
    return proc.stdout


def _commit_identity(repo: Path, sha: str):
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("noncanonical commit pin")
    rc, out, _ = _git(repo, "show", "-s", "--format=%H%n%T%n%P", sha)
    lines = out.splitlines()
    if rc or len(lines) != 3 or lines[0] != sha or len(lines[2].split()) != 1:
        raise ValueError("commit is absent or not single-parent: " + sha)
    return tuple(lines)


def _historical_interval(repo, candidate, candidate_tree, candidate_parent, boundary,
                         inventory_commit, inventory_tree, consumer, roots):
    """Two exact historical commits; the later consumer is a different, pinned subject."""
    if _commit_identity(repo, candidate) != (candidate, candidate_tree, candidate_parent):
        raise ValueError("historical candidate identity")
    if _commit_identity(repo, boundary[0]) != (boundary[0], boundary[1], candidate):
        raise ValueError("evidence boundary not direct child of historical candidate")
    if _commit_identity(repo, inventory_commit) != (inventory_commit, inventory_tree, boundary[0]):
        raise ValueError("inventory not direct child of boundary")
    if _commit_identity(repo, consumer[0]) != tuple(consumer):
        raise ValueError("consumer commit/tree/parent mismatch")
    for a, b in ((candidate, boundary[0]), (boundary[0], inventory_commit)):
        ok, offenders = _evidence_only_since(repo, a, b, roots)
        if not ok:
            raise ValueError("historical interval includes non-evidence paths: " + repr(offenders))
    if _git(repo, "merge-base", "--is-ancestor", inventory_commit, consumer[0])[0]:
        raise ValueError("historical inventory is not reachable from consumer")


def _executing_consumer_identity(repo: Path, consumer):
    from . import r3_cli
    if _git(repo, "rev-parse", "HEAD")[1].strip() != consumer[0]:
        raise ValueError("executing HEAD is not assigned consumer")
    rc, dirty, _ = _git(repo, "status", "--porcelain", "--untracked-files=all")
    if rc or dirty.strip():
        raise ValueError("consumer checkout not clean")
    for module, name in ((r3_cli, "r3_cli.py"), (None, "r3_finalize.py")):
        source = Path(module.__file__ if module is not None else __file__)
        expected = repo / (_A7_REPO_REL + "harness/a7h/" + name)
        if source.absolute() != expected.absolute() or source.resolve() != expected.absolute():
            raise ValueError("consumer source is not the assigned checkout: " + name)
        if source.read_bytes() != _raw_blob(repo, consumer[0], expected.relative_to(repo).as_posix()):
            raise ValueError("executing consumer source differs from assigned committed bytes: " + name)


def _stage_coherence(phase_a, observation, *, historical=False, prepublication_witness=False,
                     terminal_outcomes=None):
    stages = phase_a.get("mandatory_stage_outcomes")
    if not isinstance(stages, dict) or not stages:
        raise ValueError("missing stage outcomes")
    stages = {**stages, **terminal_stage_outcomes(terminal_outcomes or {})}
    required = set(mandatory_stages_for(phase_a.get("mode"))) - {"ENCLOSING_PROCESS"}
    if historical and not required.issubset(stages):
        raise ValueError("missing mandatory historical stages")
    failed = []
    for name, row in stages.items():
        if not isinstance(row, dict) or type(row.get("attempted")) is not bool or type(row.get("ok")) is not bool:
            raise ValueError("stage boolean fields invalid: " + name)
        code = row.get("exit_code")
        if row["attempted"]:
            if type(code) is not int or row["ok"] != (code == 0):
                raise ValueError("stage exit disagrees with ok: " + name)
        elif row["ok"] or code is not None:
            raise ValueError("unattempted stage claims result: " + name)
        if name != "ENCLOSING_PROCESS" and not row["ok"]:
            failed.append(name)
    exit_code = observation.get("actual_termination", {}).get("returncode")
    if type(exit_code) is not int or type(phase_a.get("enclosing_exit")) is not int or exit_code != phase_a["enclosing_exit"]:
        raise ValueError("observed and internal exit disagree")
    if prepublication_witness:
        if failed != ["COMMITTED_ARTIFACT_VERIFICATION"] or exit_code != 1:
            raise ValueError("historical nonzero exit is not the assigned prepublication-only refusal")
        row = stages["COMMITTED_ARTIFACT_VERIFICATION"]
        if row.get("reason") != "ARTIFACT_EXCLUDED_BY_IGNORE_RULE,ARTIFACT_STAGED_BUT_NOT_COMMITTED":
            raise ValueError("historical prepublication refusal cause mismatch")
    return failed


def _reconcile_recorded_population(evidence_dir, phase_a, summary, derived_map):
    from . import r3_verify
    ids = set(derived_map)
    nodes = set(derived_map.values())
    for owner, record, fields, expected in (
        ("Phase A", phase_a, ("executed_controls", "executed_population"), ids),
        ("summary", summary, ("executed_controls", "executed_population"), ids),
        ("Phase A", phase_a, ("candidate_population",), nodes),
        ("summary", summary, ("selected_population", "population"), nodes)):
        for field in fields:
            actual = record.get(field)
            if not isinstance(actual, list) or len(actual) != len(expected) or set(actual) != expected:
                raise ValueError(f"{owner} {field} differs from assigned selectors")
    records = r3_verify._as_records(json.loads((evidence_dir / "controls.json").read_bytes()))
    if len(records) != len(ids) or {r.get("control_id") for r in records} != ids:
        raise ValueError("actual emitted control population mismatch")
    for row in records:
        if (row.get("node") != derived_map[row["control_id"]]
                or row.get("status") != "PASS"
                or row.get("candidate_head") != phase_a.get("candidate")
                or row.get("candidate_tree") != phase_a.get("candidate_tree")
                or row.get("run_id") != phase_a.get("run_id")
                or row.get("invocation_id") != phase_a.get("invocation_id")):
            raise ValueError("actual control attribution/outcome mismatch: " + row["control_id"])
    collection = r3_verify.parse_collection_identities((evidence_dir / "collection.txt").read_text(encoding="utf-8"))
    if len(collection) != len(nodes) or set(collection) != nodes:
        raise ValueError("actual collected node population mismatch")
    semantic = _strict_json((evidence_dir / "semantic_verifier.json").read_bytes())
    if not _same_json(semantic, summary.get("semantic_verification")) or not _same_json(semantic, phase_a.get("semantic_verification")):
        raise ValueError("consumed semantic result disagrees with bound record")
    final = semantic.get("final", {})
    if (semantic.get("candidate") != phase_a.get("candidate")
            or semantic.get("run_id") != phase_a.get("run_id")
            or semantic.get("expected_nodes") != len(nodes)
            or semantic.get("collected_nodes") != len(nodes)
            or final.get("ok") is not True or type(final.get("exit_code")) is not int
            or final.get("exit_code") != 0
            or len(final.get("checked_control_ids", [])) != len(ids)
            or set(final.get("checked_control_ids", [])) != ids):
        raise ValueError("semantic result does not establish assigned control population")
    return {"control_count": len(ids), "node_count": len(nodes), "semantic_ok": True}


def finalize(*, run_dir: Path, evidence_dir: Path, repo: Path, origin: str,
             publication_target: str, expected_candidate: str,
             expected_tree: str | None = None, expected_run_id: str | None = None,
             expected_invocation_id: str | None = None,
             protected_refs: dict[str, str] | None = None,
             stray_containment_head: str | None = None,
             observed_protected_refs: dict[str, str] | None = None,
             observed_stray_head: str | None = None,
             expected_mode: str | None = None,
             assigned_origin: str | None = None,
             assigned_publication_target: str | None = None,
             external_observation: dict[str, Any] | None = None,
             expected_boundary: tuple[str, str] | None = None,
             expected_parent: str | None = None,
             expected_supervisor_invocation: str | None = None,
             assignment: dict[str, Any] | None = None,
             assignment_raw_bytes: bytes | None = None,
             expected_assignment_sha256: str | None = None,
             independent_inventory_path: Path | None = None,
             expected_inventory_sha256: str | None = None,
             expected_inventory_commit: str | None = None,
             expected_inventory_tree: str | None = None,
             expected_inventory_repo_relpath: str | None = None,
             assigned_selector_mapping: dict[str, str] | None = None,
             control_manifest_path: Path | None = None,
             assigned_control_ids: list[str] | None = None,
             expected_consumer: tuple[str, str, str] | None = None,
             expected_observation_sha256: str | None = None,
             observation_raw_bytes: bytes | None = None) -> dict[str, Any]:
    """Finalize with a private, independently fetched object store for an assigned historical subject."""
    arguments = dict(locals())
    if expected_consumer is None:
        return _finalize_impl(**arguments)
    with tempfile.TemporaryDirectory(prefix="a7-historical-consumer-") as directory:
        try:
            return _finalize_impl(**arguments, _historical_store=Path(directory) / "objects.git")
        except (ValueError, OSError, TypeError, KeyError, AttributeError, subprocess.SubprocessError) as exc:
            return {"phase": "B", "finalized": False, "certified": False,
                    "reason_codes": ["FINALIZER_INPUT_OR_EXECUTION_ERROR"],
                    "error_type": type(exc).__name__, "detail": str(exc)}


def _finalize_impl(*, run_dir: Path, evidence_dir: Path, repo: Path, origin: str,
             publication_target: str, expected_candidate: str,
             expected_tree: str | None = None, expected_run_id: str | None = None,
             expected_invocation_id: str | None = None,
             protected_refs: dict[str, str] | None = None,
             stray_containment_head: str | None = None,
             observed_protected_refs: dict[str, str] | None = None,
             observed_stray_head: str | None = None,
             expected_mode: str | None = None,
             assigned_origin: str | None = None,
             assigned_publication_target: str | None = None,
             external_observation: dict[str, Any] | None = None,
             expected_boundary: tuple[str, str] | None = None,
             expected_parent: str | None = None,
             expected_supervisor_invocation: str | None = None,
             assignment: dict[str, Any] | None = None,
             assignment_raw_bytes: bytes | None = None,
             expected_assignment_sha256: str | None = None,
             independent_inventory_path: Path | None = None,
             expected_inventory_sha256: str | None = None,
             expected_inventory_commit: str | None = None,
             expected_inventory_tree: str | None = None,
             expected_inventory_repo_relpath: str | None = None,
             assigned_selector_mapping: dict[str, str] | None = None,
             control_manifest_path: Path | None = None,
             assigned_control_ids: list[str] | None = None,
             expected_consumer: tuple[str, str, str] | None = None,
             expected_observation_sha256: str | None = None,
             observation_raw_bytes: bytes | None = None,
             _historical_store: Path | None = None) -> dict[str, Any]:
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

    # --- 0a. the immutable evidence boundary is mandatory, and it is not optional --------------
    # ``expected_boundary`` was an optional parameter that the normal CLI never supplied, so the
    # boundary check - the one that decides *which commit the artifacts are read at* - was dead code
    # on the real path. A verification that reads whatever the publication head happens to be is not
    # a verification of a fixed subject: the branch moves, and the subject moves with it.
    result["expected_boundary"] = ({"commit": expected_boundary[0], "tree": expected_boundary[1]}
                                   if expected_boundary else None)
    if not expected_boundary or not all(expected_boundary):
        reasons.append(R_BOUNDARY_REQUIRED)
        result["boundary_error"] = ("Phase B requires the independently established evidence boundary "
                                    "commit AND tree; a finalizer that reads the publication head "
                                    "instead is verifying whatever the branch happens to hold")
        return result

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

    # --- 0b. the publication authority is the assignment's, not the caller's --------------
    # ``origin`` and ``publication_target`` arrive as parameters, so a caller could point Phase B at
    # any repository and any ref and still receive ``finalized: true``. That made the two most
    # consequential inputs the two least checked. When the assignment's values are supplied they are
    # compared, and a mismatch is a refusal rather than a warning: publishing to the wrong ref is the
    # one outcome that cannot be undone by re-running.
    result["assigned_origin"] = assigned_origin
    result["assigned_publication_target"] = assigned_publication_target
    # The authority is resolved from the fixed literals, not from whether the caller happened to
    # supply an assignment. An unset optional environment variable used to remove the check entirely.
    authority = resolve_publication_authority(
        origin=origin, publication_target=publication_target,
        caller_origin=assigned_origin, caller_target=assigned_publication_target,
        # The assigned disposable root is *declared*. Inferring it from the work tree made the work
        # tree its own boundary, so a fixture repository living beside it - which is the normal
        # arrangement - was reported as escaping the root it was actually inside.
        fixture_root=(os.environ.get(FIXTURE_ROOT_ENV)
                      or (str(repo) if os.environ.get(FIXTURE_AUTHORITY_ENV) else None)))
    result["publication_authority"] = authority
    if authority["mode"] == "refused":
        reasons.append(R_FIXTURE_AUTHORITY_MISUSE)
        return result
    if authority["mode"] == "real" and authority["problems"]:
        for problem in authority["problems"]:
            reasons.append(R_ORIGIN_NOT_FIXED if "ORIGIN" in problem else R_TARGET_NOT_FIXED)
        result["authority_problems"] = authority["problems"]
        return result
    if authority["mode"] == "real" and authority.get("caller_disagreement"):
        # The caller's values do not decide anything, but a caller asserting a different origin or
        # destination is misdescribing the authority, and that is refused rather than ignored.
        reasons.append(R_ORIGIN_NOT_FIXED)
        result["caller_authority_disagreement"] = authority["caller_disagreement"]
        return result

    strict = authority["mode"] == "real" or expected_consumer is not None or expected_observation_sha256 is not None
    historical = expected_consumer is not None
    bound_phase_a_bytes = None
    bound_summary_bytes = None
    result["historical_consumer_mode"] = historical

    def fetch_commit(assigned_commit):
        if not historical:
            return _fetch_commit_into_scratch(origin, assigned_commit)
        if (_historical_store is None or _git(_historical_store, "merge-base", "--is-ancestor",
                                              assigned_commit, expected_consumer[0])[0]):
            return None, "assigned object not reachable in independently fetched publication"
        return _historical_store, ""

    def fetch_head(assigned_ref, assigned_sha):
        if not historical:
            return _fetch_into_scratch(origin, assigned_ref, assigned_sha)
        if assigned_sha != expected_consumer[0]:
            return None, "publication moved from independently assigned consumer"
        return _historical_store, ""

    def discard(store):
        if store is not None and store != _historical_store:
            shutil.rmtree(store, ignore_errors=True)

    if strict:
        required_pins = {"parent": expected_parent, "supervisor": expected_supervisor_invocation,
                         "mode": expected_mode, "assignment_sha256": expected_assignment_sha256,
                         "observation_sha256": expected_observation_sha256,
                         "inventory_commit": expected_inventory_commit,
                         "inventory_tree": expected_inventory_tree,
                         "inventory_path": expected_inventory_repo_relpath,
                         "inventory_sha256": expected_inventory_sha256}
        missing = [name for name, value in required_pins.items() if not value]
        if missing:
            reasons.append(R_EXPECTED_IDENTITY_MISSING)
            result["missing_consumer_pins"] = missing
            return result
        try:
            if not isinstance(assignment_raw_bytes, bytes) or not isinstance(observation_raw_bytes, bytes):
                raise ValueError("both consumed raw records are mandatory")
            if hashlib.sha256(assignment_raw_bytes).hexdigest() != expected_assignment_sha256:
                raise ValueError("assignment raw bytes mismatch")
            if hashlib.sha256(observation_raw_bytes).hexdigest() != expected_observation_sha256:
                raise ValueError("observation raw bytes mismatch")
            parsed_assignment = _strict_json(assignment_raw_bytes)
            parsed_observation = _strict_json(observation_raw_bytes)
            if not _same_json(parsed_assignment, assignment) or not _same_json(parsed_observation, external_observation):
                raise ValueError("supplied dictionary differs from parsed pinned bytes")
        except (ValueError, TypeError, AttributeError) as exc:
            reasons.append(R_CONSUMED_BYTES)
            result["consumed_record_problem"] = str(exc)
            return result
        for key, expected in (("candidate_parent", expected_parent),
                              ("supervisor_invocation_id", expected_supervisor_invocation),
                              ("mode", expected_mode)):
            if parsed_assignment.get(key) != expected:
                reasons.append(R_ASSIGNMENT_MISMATCH)
                result["assignment_pin_problem"] = {"field": key, "expected": expected,
                                                    "actual": parsed_assignment.get(key)}
                return result
        # --- A7-R5: bindings every subject other than the fixed historical one must carry ------
        # The historical subject is pinned by literal identities above. A newly assigned run is bound
        # instead by derivations that the caller cannot choose: its additive result path is derived
        # from its own evidence directory (B1) and must equal the path the supervising parent assigned
        # before the run existed; its inventory must be published in a commit that is not the boundary
        # and at a path outside the boundary (B4/B5); and a rehearsal can never be certified under the
        # real authority, whatever else it satisfies.
        try:
            subject_rel = evidence_dir.resolve().relative_to(repo.resolve()).as_posix()
        except ValueError:
            subject_rel = ""
        result["subject_repo_relative"] = subject_rel
        if not historical:
            if expected_mode == "rehearsal" and authority["mode"] == "real":
                reasons.append(R_REHEARSAL_NEVER_CERTIFIES)
                result["rehearsal_refusal"] = (
                    "the assigned mode is rehearsal: the authoritative population executed without an "
                    "owner authorization; it may finalize inside a disposable fixture and nowhere else")
                return result
            canonical_result = assigned_result_rel(subject_rel)
            declared = (parsed_assignment.get("additive_result") or {})
            result["additive_result_assignment"] = {
                "canonical_repo_relative_path": canonical_result,
                "assigned_before_spawn": declared.get("repo_relative_path"),
                "assigned_by": declared.get("assigned_by"),
            }
            if (canonical_result is None or declared.get("repo_relative_path") != canonical_result
                    or declared.get("outside_evidence_directory") is not True):
                reasons.append(R_ADDITIVE_RESULT_NOT_ASSIGNED)
                result["additive_result_problem"] = (
                    "the pre-execution assignment must name the canonical run-bound additive result "
                    "path for this subject, outside its evidence directory; a result location chosen "
                    "at finalization time is a caller-supplied path authority")
                return result
            canonical_inventory = assigned_inventory_rel(subject_rel)
            result["inventory_separation"] = {
                "canonical_inventory_repo_relative_path": canonical_inventory,
                "pinned_inventory_repo_relative_path": expected_inventory_repo_relpath,
                "boundary_commit": expected_boundary[0],
                "inventory_commit": expected_inventory_commit,
            }
            if (expected_inventory_commit == expected_boundary[0]
                    or expected_inventory_repo_relpath != canonical_inventory
                    or expected_inventory_repo_relpath.startswith(subject_rel + "/")):
                reasons.append(R_INVENTORY_NOT_SEPARATE)
                result["inventory_separation_problem"] = (
                    "the independent inventory must be published in its own commit after the "
                    "boundary, at the subject's assigned inventory path outside the evidence "
                    "directory; an inventory inside the boundary commit is part of the package it "
                    "claims to describe")
                return result
        if historical:
            try:
                if len(expected_consumer) != 3 or not all(re.fullmatch(r"[0-9a-f]{40}", x) for x in expected_consumer):
                    raise ValueError("missing/noncanonical consumer commit/tree/parent")
                if authority["mode"] == "real":
                    if ((expected_candidate, expected_tree, expected_parent) !=
                            (HISTORICAL_CANDIDATE, HISTORICAL_TREE, HISTORICAL_PARENT)
                            or tuple(expected_boundary) != HISTORICAL_BOUNDARY
                            or (expected_inventory_commit, expected_inventory_tree, expected_inventory_sha256) != HISTORICAL_INVENTORY
                            or expected_inventory_repo_relpath != HISTORICAL_INVENTORY_REL
                            or expected_run_id != HISTORICAL_RUN or expected_mode != "host-only"
                            or expected_assignment_sha256 != HISTORICAL_ASSIGNMENT_SHA
                            or expected_observation_sha256 != HISTORICAL_OBSERVATION_SHA
                            or expected_invocation_id != HISTORICAL_RUN + "-producer-1"
                            or expected_supervisor_invocation != HISTORICAL_RUN + "-supervisor-1"
                            or evidence_dir.relative_to(repo).as_posix() != HISTORICAL_RUN_REL):
                        raise ValueError("real historical subject outside the fixed Central assignment")
                _historical_interval(repo, expected_candidate, expected_tree, expected_parent,
                                     expected_boundary, expected_inventory_commit, expected_inventory_tree,
                                     expected_consumer, _evidence_roots_for(repo, evidence_dir))
                _executing_consumer_identity(repo, expected_consumer)
                result["consumer_identity"] = dict(zip(("head", "tree", "parent"), expected_consumer))
                # Authenticate the fixed publication, then prove the same complete ancestry in
                # a new object store. Never use a producer alternate or shallow fetch here.
                ref = publication_target if publication_target.startswith("refs/") else "refs/heads/" + publication_target
                remote_head, why = _ls_remote(origin, ref)
                if remote_head != expected_consumer[0]:
                    raise ValueError("assigned consumer not published on fixed ref: " + str(why))
                if _historical_store is None:
                    raise ValueError("no independent historical object store")
                for argv in (["git", "init", "--bare", "-q", str(_historical_store)],
                             ["git", "-C", str(_historical_store), "fetch", "--no-tags", origin,
                              ref + ":refs/a7/fetched", "--no-write-fetch-head"]):
                    proc = subprocess.run(argv, capture_output=True, text=True, timeout=900)
                    if proc.returncode:
                        raise ValueError("independent publication fetch failed: " + proc.stderr[:300])
                if _git(_historical_store, "rev-parse", "refs/a7/fetched")[1].strip() != expected_consumer[0]:
                    raise ValueError("publication moved during independent fetch")
                if _git(_historical_store, "rev-parse", "--is-shallow-repository")[1].strip() != "false":
                    raise ValueError("independent historical store is shallow")
                _historical_interval(_historical_store, expected_candidate, expected_tree, expected_parent,
                                     expected_boundary, expected_inventory_commit, expected_inventory_tree,
                                     expected_consumer, _evidence_roots_for(repo, evidence_dir))
                # Both the subject and actual consumer source must be reachable from fetched HEAD.
                for name in ("r3_finalize.py", "r3_cli.py"):
                    rel = _A7_REPO_REL + "harness/a7h/" + name
                    if _raw_blob(_historical_store, expected_consumer[0], rel) != _raw_blob(repo, expected_consumer[0], rel):
                        raise ValueError("fetched consumer source mismatch: " + name)
                result["historical_subject_and_consumer_fetched"] = True
            except (ValueError, OSError, TypeError, subprocess.SubprocessError) as exc:
                reasons.append(R_CONSUMER_IDENTITY)
                result["consumer_identity_problem"] = str(exc)
                return result
        try:
            # Read the actual boundary objects independently, not from the local producer store.
            subject_scratch, why = fetch_commit(expected_boundary[0])
            if subject_scratch is None:
                raise ValueError("boundary fetch failed: " + why)
            try:
                if _tree_of_commit(subject_scratch, expected_boundary[0])[0] != expected_boundary[1]:
                    raise ValueError("boundary tree mismatch")
                relroot = evidence_dir.resolve().relative_to(repo.resolve()).as_posix()
                if run_dir.resolve() != evidence_dir.resolve():
                    raise ValueError("run and evidence directory identity disagree")
                def read_record(name):
                    raw = _raw_blob(subject_scratch, expected_boundary[0], relroot + "/" + name)
                    if (evidence_dir / name).read_bytes() != raw:
                        raise ValueError("local consumed bytes differ from boundary: " + name)
                    return raw
                if read_record("assignment.json") != assignment_raw_bytes or read_record(EXTERNAL_OBSERVATION_NAME) != observation_raw_bytes:
                    raise ValueError("consumed raw record differs from authenticated boundary")
                bound_phase_a_bytes = read_record(PHASE_A_NAME)
                bound_summary_bytes = read_record(RUN_SUMMARY_NAME)
                for name in ("controls.json", "collection.txt", "semantic_verifier.json", "MANIFEST.sha256"):
                    read_record(name)
                if historical:
                    read_record("committed_verification.json")
                else:
                    # A7-R5 B2: the supervising parent's post-reap packaging record. It names the
                    # exact bytes it added after the child was reaped and the manifest it replaced,
                    # so the regenerated manifest is an explained step rather than a silent rewrite.
                    packaging = _strict_json(read_record(POST_REAP_PACKAGING_NAME))
                    added = {row.get("name"): row for row in (packaging.get("added") or [])
                             if isinstance(row, dict)}
                    if (packaging.get("schema") != "a7-post-reap-packaging/1"
                            or packaging.get("packaged_by_child") is not False
                            or packaging.get("run_id") != expected_run_id
                            or packaging.get("supervisor_invocation_id") != expected_supervisor_invocation
                            or not _SHA256_RE.fullmatch(str(packaging.get("manifest_sha256_before") or ""))
                            or added.get("assignment.json", {}).get("sha256") != expected_assignment_sha256
                            or added.get(EXTERNAL_OBSERVATION_NAME, {}).get("sha256") != expected_observation_sha256
                            or (packaging.get("screening") or {}).get("ok") is not True):
                        raise ValueError("post-reap packaging record does not bind the consumed records")
                    result["post_reap_packaging"] = {
                        "manifest_sha256_before": packaging.get("manifest_sha256_before"),
                        "added": sorted(added), "sequence": packaging.get("sequence")}
            finally:
                discard(subject_scratch)
            assignment, external_observation = parsed_assignment, parsed_observation
            result["consumed_records_authenticated"] = True
        except (ValueError, OSError, TypeError, subprocess.SubprocessError) as exc:
            reasons.append(R_CONSUMED_BYTES)
            result["consumed_record_problem"] = str(exc)
            return result

    # --- 0c. the run must have been assigned before it existed ---------------------------
    # The identities above arrive from the caller. Without a pre-execution assignment they are a
    # statement about a run nobody assigned: Phase A could carry any candidate/tree/run it liked and
    # the four expected values would simply be compared against that record, which is the
    # self-satisfying shape this checkpoint exists to remove.
    from a7h import g02_supervisor as _supervisor  # noqa: PLC0415
    result["assignment_supplied"] = bool(assignment)
    if not assignment:
        reasons.append(R_ASSIGNMENT_MISSING)
        result["assignment_error"] = ("Phase B requires the assignment written before the run; the "
                                      "identities it compares are otherwise a claim with no author")
        return result
    # --- 0d. the assignment is bound by RAW BYTES, and the binding is mandatory ---------------
    # Three separate defects lived here. The digest was taken over a *re-serialisation* of the parsed
    # dictionary, so a document restyled on disk hashed identically and the check never saw the file.
    # Disagreement was recorded and then ignored, so a wrong assignment still finalized. And the whole
    # block was skipped when the caller omitted the expected value, which made the strongest binding
    # in the sequence optional - the same shape as the optional boundary removed earlier.
    if not expected_assignment_sha256:
        reasons.append(R_ASSIGNMENT_DIGEST_REQUIRED)
        result["assignment_digest_error"] = (
            "Phase B requires the independently pinned SHA-256 of the assignment document; an "
            "unpinned assignment can be swapped for one that agrees with whatever is being certified")
        return result
    assignment_bytes = assignment_raw_bytes if assignment_raw_bytes is not None else b""
    got_digest = hashlib.sha256(assignment_bytes).hexdigest()
    result["assignment_digest"] = got_digest
    result["assignment_digest_expected"] = expected_assignment_sha256
    result["assignment_digest_agrees"] = (got_digest == expected_assignment_sha256)
    if got_digest != expected_assignment_sha256:
        reasons.append(R_ASSIGNMENT_MISMATCH)
        result["assignment_digest_problem"] = {
            "expected": expected_assignment_sha256, "actual": got_digest,
            "why": ("the bytes on disk are not the bytes the independent expectation pins; a "
                    "restyled or substituted document is refused rather than re-serialised into "
                    "agreement")}
        return result
    # The observation attests the digest of the assignment as it stood *before the child existed*.
    # Requiring equality between that attestation and the independently pinned digest is what ties
    # the document being read now to the process that actually ran.
    attested = (external_observation or {}).get("assignment_sha256_before_spawn")
    result["assignment_digest_attested_before_spawn"] = attested
    if not attested:
        reasons.append(R_EXTERNAL_OBSERVATION_INVALID)
        result["assignment_attestation_problem"] = (
            "the external observation carries no assignment_sha256_before_spawn, so nothing ties the "
            "pinned assignment to the process that ran")
        return result
    if attested != expected_assignment_sha256:
        reasons.append(R_ASSIGNMENT_MISMATCH)
        result["assignment_attestation_problem"] = {
            "pinned": expected_assignment_sha256, "attested_in_observation": attested}
        return result

    # --- 1. Phase A must exist, be intact, and actually ask for finalization -----------
    phase_a_path = run_dir / PHASE_A_NAME
    if not phase_a_path.is_file():
        reasons.append(R_NO_PHASE_A)
        return result
    phase_a = (_strict_json(bound_phase_a_bytes) if strict else json.loads(phase_a_path.read_text(encoding="utf-8")))
    result["phase_a_outcome"] = phase_a.get("outcome")
    if phase_a.get("outcome_digest") != phase_a_digest(phase_a):
        reasons.append(R_PHASE_A_TAMPERED)
        return result
    # Eligibility is judged before the "does this record request finalization" test, so the *cause*
    # is reported. Both refusals are correct, but "does not request finalization" describes the
    # symptom: the record does not request it because a mandatory stage failed, and that is the fact
    # the operator needs.
    # The mode has to be valid before anything is re-derived from it. An undefined mode reached
    # ``mandatory_stages_for`` inside the eligibility recompute and raised, so a record naming a mode
    # the runner does not define crashed Phase B instead of being refused with a reason.
    _mode = str(phase_a.get("mode") or "")
    try:
        mandatory_stages_for(_mode)
    except ValueError as exc:
        reasons.append(R_MODE_UNDEFINED)
        result["mode_error"] = str(exc)
        return result
    # The enclosing outcome is checked for *presence* before the general field sweep, so its absence
    # is reported as the condition it is. PHASE_A_RECORD_INCOMPLETE is true but not the cause, and an
    # operator told "the record is incomplete" has no reason to look at the supervisor.
    if "enclosing_exit" not in phase_a or phase_a.get("enclosing_exit") is None:
        reasons.append(R_EXIT_UNBOUND)
        result["enclosing_exit_missing"] = True
        return result
    _mandatory = phase_a.get("mandatory_stage_outcomes")
    if not (isinstance(_mandatory, dict) and _mandatory):
        reasons.append(R_PHASE_A_INCOMPLETE)
        result["mandatory_outcomes_error"] = "Phase A carries no stage outcomes"
        return result
    if not phase_a.get("requires_finalization"):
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
    summary_bytes = bound_summary_bytes if strict else summary_path.read_bytes()
    # The terminal record is read and authenticated before eligibility is decided, because the
    # packaging stages it carries are part of the requirement. Without it the eligibility decision
    # would be made over a subset of the mandatory stages, and a run whose package failed could
    # still present itself as eligible.
    terminal: dict[str, Any] | None = None
    completion: dict[str, Any] | None = None
    if historical:
        # The accepted historical records were produced before the terminal record existed. They are
        # judged exactly as they always were; the new record is not retroactively required of them,
        # and nothing about their historical verdict is reinterpreted.
        result["terminal_record"] = {"required": False, "reason": "historical consumer record"}
    else:
        try:
            terminal = read_terminal_record(run_dir, phase_a=phase_a, summary_bytes=summary_bytes)
            terminal_bytes = (run_dir / TERMINAL_RECORD_NAME).read_bytes()
            completion = read_terminal_completion(run_dir, terminal_record=terminal,
                                                  terminal_bytes=terminal_bytes)
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            reasons.append(R_TERMINAL_RECORD_MISSING)
            result["terminal_record_error"] = str(exc)
            return result
        result["terminal_record"] = {
            "stages": sorted(terminal_stage_outcomes(terminal, completion)),
            "binding_verified": True,
            "sources": [TERMINAL_RECORD_NAME, TERMINAL_COMPLETION_NAME],
        }
    if terminal is None:
        # Historical path: Phase A alone, exactly as before the terminal record was introduced.
        _elig = phase_b_eligibility({str(k): dict(v) for k, v in _mandatory.items()},
                                    mode=str(phase_a.get("mode") or ""))
    else:
        _elig = terminal_eligibility(phase_a, terminal, mode=str(phase_a.get("mode") or ""),
                                     completion=completion)
    result["eligibility_recomputed"] = _elig
    if not _elig["eligible"]:
        reasons.append(R_PHASE_B_NOT_ELIGIBLE)
        return result
    incomplete, phase_a_observations = phase_a_problems(phase_a, summary_bytes)
    result["phase_a_observations"] = phase_a_observations
    if incomplete:
        reasons.append(R_PHASE_A_INCOMPLETE)
        result["phase_a_problems"] = incomplete
        return result
    result["phase_a_complete"] = True
    result["candidate_tree"] = phase_a.get("candidate_tree")
    result["run_summary_digest_verified"] = True

    # --- 2a-iii. the mode is an authority, and the population is bound to it ---------------
    # The mode decides which stages were mandatory, so a Phase B that accepts whatever mode the
    # record claims is judging the run against a standard the run chose for itself. When the
    # assignment states the mode, the record must agree, and an undefined mode has no mandatory
    # population at all - which is a refusal, not an empty requirement.
    mode = str(phase_a.get("mode") or "")
    result["mode"] = mode

    # --- 2a-v. the assignment predates the run, and describes *this* run -------------------
    # Compared against the observation the parent wrote after reaping, and against Phase A. The three
    # records were produced by three different parties at three different times; agreement between
    # them is the only thing that makes the identities meaningful.
    # Every expected value here comes from the caller or from the run, never from the assignment
    # being judged. Reading an expectation out of the document under test is what makes a check
    # decorative: the assignment would always agree with itself.
    assignment_expectation = {
        "candidate_head": expected_candidate,
        "candidate_tree": expected_tree or "",
        "run_id": str(expected_run_id or ""),
        "invocation_id": str(expected_invocation_id or ""),
    }
    if expected_parent:
        assignment_expectation["candidate_parent"] = expected_parent
    if expected_supervisor_invocation:
        assignment_expectation["supervisor_invocation_id"] = expected_supervisor_invocation
    if expected_mode:
        assignment_expectation["mode"] = expected_mode
    result["assignment_expectation_source"] = (
        "the caller's independently fixed identities; no field is read from the assignment itself")
    assignment_judgement = _supervisor.verify_assignment(
        assignment,
        expected=assignment_expectation,
        observation=external_observation,
        phase_a=phase_a)
    result["assignment_judgement"] = assignment_judgement
    if assignment_judgement["problems"]:
        reasons.append(R_ASSIGNMENT_MISSING)
        result["assignment_problems"] = assignment_judgement["problems"]
        return result
    if (assignment_judgement["identity_problems"]
            or assignment_judgement["observation_problems"]
            or assignment_judgement["phase_a_problems"]):
        reasons.append(R_ASSIGNMENT_MISMATCH)
        return result
    # The assignment's own mode and population are the authority. A run that assigned host-only cannot
    # be finalized as something else merely because its Phase A says so.
    assigned_mode = str((assignment or {}).get("mode") or "")
    if assigned_mode and mode and assigned_mode != mode:
        reasons.append(R_MODE_BOUND_POPULATION)
        result["assigned_mode_problem"] = {"assignment": assigned_mode, "record": mode}
        return result
    result["assigned_mode"] = assigned_mode
    if expected_mode is not None and mode != expected_mode:
        reasons.append(R_MODE_UNDEFINED if not mode else R_MODE_BOUND_POPULATION)
        result["mode_problem"] = {"expected": expected_mode, "recorded": mode}
        return result
    try:
        required_stages = mandatory_stages_for(mode)
    except ValueError as exc:
        reasons.append(R_MODE_UNDEFINED)
        result["mode_error"] = str(exc)
        return result
    recorded_stages = set((phase_a.get("mandatory_stage_outcomes") or {}).keys())
    # Phase A is written before the enclosure exists and before the evidence is published, so those
    # two stages cannot be *in* its record. Demanding them here repeated, one level deeper, the same
    # impossibility that was just removed from the eligibility decision: no valid record could carry
    # a stage that is by definition produced after the record. They are required of the *package*, and
    # Phase B judges them from the dispositions it reads alongside this record.
    in_phase_a = [s for s in required_stages if s not in POST_PHASE_A_STAGES]
    after_phase_a = [s for s in required_stages if s in POST_PHASE_A_STAGES]
    bound = {
        "mode": mode,
        "required": list(required_stages),
        "required_in_phase_a_record": in_phase_a,
        "required_after_phase_a": after_phase_a,
        "recorded": sorted(recorded_stages),
        "missing_from_record": sorted(set(in_phase_a) - recorded_stages),
        "unexpected_in_record": sorted(recorded_stages - set(required_stages)
                                       - {s for s in recorded_stages
                                          if s in ("EVIDENCE_COPY", "MANIFEST_COMPLETENESS",
                                                   "COMMITTED_ARTIFACT_VERIFICATION",
                                                   "ENCLOSING_PROCESS")}),
        "source": "a7h.r3_runner stage definitions for this mode",
    }
    result["population_bound_to_mode"] = bound
    if bound["missing_from_record"]:
        reasons.append(R_MODE_BOUND_POPULATION)
        return result

    # --- 2a-iv. the enclosing exit is bound to this record, not merely stored --------------
    # An exit that is recorded but unchecked is decoration. A run that failed a mandatory stage must
    # have a nonzero enclosing exit and one that succeeded must have zero, or the exit is describing
    # a different execution than the record is.
    # The exit is taken from the *external* observation, which is the only record that can honestly
    # state how the runner terminated. The value in the Phase A record is the runner's own proposal,
    # computed from its own ledger before it exited; it is read below for comparison and never
    # accepted as the observation. The previous code did the opposite: it read the internal value and
    # reported derived_from_producer_ledger: False, so the provenance claim was false even when the
    # number happened to be right.
    from . import g02_supervisor  # noqa: PLC0415 - the observer owns its own schema

    if strict:
        try:
            result["stage_coherence_failures"] = _stage_coherence(
                phase_a, external_observation, historical=historical,
                prepublication_witness=historical and expected_run_id == HISTORICAL_RUN,
                terminal_outcomes=terminal_stage_outcomes(terminal or {}, completion or {}))
        except (ValueError, TypeError, AttributeError) as exc:
            reasons.append(R_STAGE_COHERENCE)
            result["stage_coherence_problem"] = str(exc)
            return result
    technical_pre = {str(k): v for k, v in (phase_a.get("mandatory_stage_outcomes") or {}).items()
                     if str(k) != "ENCLOSING_PROCESS" and isinstance(v, dict)}
    technical_ok = not [k for k, v in technical_pre.items() if v.get("ok") is not True]

    if external_observation is None:
        reasons.append(R_EXTERNAL_OBSERVATION_MISSING)
        result["external_observation_missing"] = True
        result["internal_proposed_exit"] = phase_a.get("enclosing_exit")
        result["why"] = ("the enclosing exit must be observed by a process external to the runner; "
                         "the runner's own value is a proposal, not an observation")
        return result

    judgement = g02_supervisor.verify_observation(
        external_observation,
        expected={"candidate_head": str(phase_a.get("candidate") or ""),
                  "candidate_tree": str(phase_a.get("candidate_tree") or ""),
                  "run_id": str(phase_a.get("run_id") or ""),
                  "invocation_id": str(phase_a.get("invocation_id") or "")},
        phase_a=phase_a, technical_successful=technical_ok)
    result["external_observation_judgement"] = judgement
    if judgement["problems"]:
        reasons.append(R_EXTERNAL_OBSERVATION_INVALID)
        return result
    if judgement["identity_problems"]:
        reasons.append(R_EXPECTED_IDENTITY_MISMATCH)
        result["observation_identity_problems"] = judgement["identity_problems"]
        return result
    if judgement["contradicts_technical_outcome"]:
        reasons.append(R_EXIT_UNBOUND)
        result["contradiction"] = {
            "observed_exit": judgement["observed_exit"],
            "technical_stages_all_succeeded": technical_ok}
        return result

    exit_recorded = judgement["observed_exit"]
    # The reference is the *technical* outcome: did every prepublication stage that Phase A is
    # responsible for succeed? It must not be "did every stage in the record succeed", because the
    # record contains the stage that reports this very exit. Deriving the expectation from
    # ``phase_b_authorized`` or from the whole outcome map made the predicate circular -- the record
    # could only ever be consistent with itself, and an early failure in the run made the exit look
    # contradictory rather than merely unsuccessful.
    # Every recorded outcome the exit is supposed to summarise -- that is, every stage that ran --
    # except the stage that *reports* the exit. Excluding only that one stage is what removes the
    # circularity while keeping the exit's full meaning: a failed committed-artifact verification is
    # genuinely an unsuccessful run, so the enclosure must report nonzero, and it does.
    # Only ENCLOSING_PROCESS is excluded: it is the stage that reports this very exit. Every other
    # recorded stage -- including COMMITTED_ARTIFACT_VERIFICATION -- really did run, and its failure
    # must be visible in the exit the enclosure reports.
    technical = {str(k): v for k, v in (phase_a.get("mandatory_stage_outcomes") or {}).items()
                 if str(k) != "ENCLOSING_PROCESS" and isinstance(v, dict)}
    # The post-package stages really ran and their failure is a real failure of this run, so they
    # belong to the outcome the enclosing exit summarises.
    for _name, _row in terminal_stage_outcomes(terminal or {}, completion or {}).items():
        if _name != "ENCLOSING_PROCESS" and isinstance(_row, dict):
            technical.setdefault(_name, _row)
    unsuccessful_technical = sorted(k for k, v in technical.items() if v.get("ok") is not True)
    successful = not unsuccessful_technical
    result["enclosing_exit_binding"] = {
        "recorded": exit_recorded,
        "source": "independently observed termination of the runner process, by its parent",
        "observed_by": external_observation.get("observed_by"),
        "derived_from_producer_ledger": False,
        "internal_proposed_exit": judgement["internal_proposed_exit"],
        "agrees_with_internal_proposal": judgement["agrees_with_internal"],
        "successful_by_technical_stage_outcomes": successful,
        "unsuccessful_technical_stages": unsuccessful_technical,
        "consistent": (exit_recorded == 0) if successful else (exit_recorded != 0),
    }
    if exit_recorded is None or result["enclosing_exit_binding"]["consistent"] is False:
        reasons.append(R_EXIT_UNBOUND)
        return result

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
    if strict and phase_a.get("candidate_parent") != expected_parent:
        identity_problems.append({"field": "candidate_parent", "expected": expected_parent,
                                  "actual": phase_a.get("candidate_parent")})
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
    if terminal is None:
        eligibility = phase_b_eligibility({str(k): dict(v) for k, v in mandatory.items()},
                                          mode=str(phase_a.get("mode") or ""))
    else:
        eligibility = terminal_eligibility(phase_a, terminal,
                                           mode=str(phase_a.get("mode") or ""),
                                           completion=completion)
    result["eligibility_recomputed"] = eligibility
    if not eligibility["eligible"]:
        reasons.append(R_PHASE_B_NOT_ELIGIBLE)
        return result
    # Phase A's own ``phase_b_authorized`` is its prepublication judgement, made before the package
    # existed. It is recorded and may legitimately be false; the terminal eligibility above is the
    # decision Phase B acts on. Requiring the Phase A literal would refuse every first run of new
    # evidence, and ignoring it entirely would discard the record's own statement - so it is bound
    # here as an observation, never as the authority.
    result["phase_a_prepublication_authorized"] = phase_a.get("phase_b_authorized")

    # --- 2e. protected references and stray containment ---------------------------------
    # Mandatory certification predicates. A finalization that cannot state either disposition does
    # not certify: the two references are what keep the publication from being a local act.
    if not protected_refs:
        reasons.append(R_PROTECTED_REFERENCE_UNVERIFIED)
        result["protected_reference_error"] = "no expected protected references were supplied"
        return result
    # The seven frozen references are a fixed authority. A caller-supplied *expectation* map let the
    # caller choose which references to be judged against, so naming one ref and omitting six
    # produced a clean result. The set is compared against the frozen literal by name and by value;
    # only *observations* come from outside, which is the half that genuinely has to be measured.
    from . import r3_gate  # noqa: PLC0415 - the frozen set lives with the gate
    frozen = dict(r3_gate.FROZEN_PROTECTED_REFS)
    supplied = dict(protected_refs)
    ref_set_problem = {
        "missing_from_expectation": sorted(set(frozen) - set(supplied)),
        "unexpected_in_expectation": sorted(set(supplied) - set(frozen)),
        "value_disagreement": {k: {"frozen": frozen[k], "supplied": supplied[k]}
                               for k in sorted(set(frozen) & set(supplied))
                               if frozen[k] != supplied[k]},
    }
    result["protected_reference_expectation"] = {
        "source": "a7h.r3_gate.FROZEN_PROTECTED_REFS", "count": len(frozen),
        "compared": ref_set_problem,
        "is_the_frozen_literal": not any(ref_set_problem.values()),
    }
    if any(ref_set_problem.values()):
        reasons.append(R_PROTECTED_REFERENCE_UNVERIFIED)
        result["protected_reference_problem"] = ref_set_problem
        return result
    from . import r3_gate as _gate  # noqa: PLC0415
    if not stray_containment_head:
        reasons.append(R_STRAY_CONTAINMENT_UNVERIFIED)
        result["stray_containment_error"] = "no containment head was supplied"
        return result
    # The containment head is fixed at 515f0fbe... and is never re-adopted from an observation.
    # A caller that could pass a different expected head could certify that the stray ref sits
    # wherever it now happens to be, which is the opposite of containment.
    if stray_containment_head != _gate.STRAY_CONTAINMENT_HEAD:
        reasons.append(R_STRAY_CONTAINMENT_UNVERIFIED)
        result["stray_containment_error"] = {
            "frozen": _gate.STRAY_CONTAINMENT_HEAD, "supplied": stray_containment_head,
            "why": "the containment head is a fixed literal; an expectation supplied by the caller "
                   "would let the ref be re-adopted at whatever head it currently has"}
        return result
    # --- 1b. the reference set is established by a FRESH authenticated observation ----------
    # Phase A's eligibility is decided from recorded outcomes, but "the protected refs still hold
    # these heads" is a claim about the remote *right now*, so it is asked of the remote right now.
    # The values a caller passes here are advisory at most: they are compared against the fresh
    # observation, and when they disagree the remote wins and the run is refused. That is what turns
    # a supplied dict from authority into a claim that can be caught being wrong.
    fresh = observe_remote_refs(origin, tuple(protected_refs))
    result["reference_observation"] = {
        "method": fresh["method"], "authenticated": True, "origin": origin,
        "per_ref_errors": fresh["errors"], "absent": fresh.get("absent") or {},
        "observed": fresh["observed"]}
    unreachable = sorted(fresh["errors"])
    if unreachable:
        # A ref we could not ask about is not a ref that matched.
        reasons.append(R_REMOTE_UNREACHABLE)
        result["unobserved_references"] = unreachable
        return result
    missing_refs = sorted(fresh.get("absent") or {})
    if missing_refs:
        # The remote answered and said the ref is not there. That is a deleted or renamed protected
        # reference, and it is a different failure from an unauthenticated remote.
        reasons.append(R_PROTECTED_REFERENCE_MISSING)
        result["missing_protected_references"] = missing_refs
        return result
    observed_refs = fresh["observed"]
    mismatched = {name: {"expected": want, "observed": observed_refs.get(name)}
                  for name, want in protected_refs.items() if observed_refs.get(name) != want}
    # An *absent* observation is not a claim. Only a non-empty mapping states something about the
    # remote, and only a statement can contradict it. Treating ``{}`` as "every ref is missing" would
    # report a forged observation for a caller who simply supplied none, which is the ordinary case.
    supplied_claimed = bool(observed_protected_refs)
    supplied_disagrees = {name: {"supplied": (observed_protected_refs or {}).get(name),
                                 "fresh": observed_refs.get(name)}
                          for name in protected_refs
                          if supplied_claimed
                          and (observed_protected_refs or {}).get(name) != observed_refs.get(name)}
    result["protected_reference_disposition"] = {
        "expected": dict(protected_refs), "mismatched": mismatched,
        "all_verified": not mismatched,
        "source": "fresh authenticated observation of the remote",
        "caller_supplied_values_are_authoritative": False,
        "caller_supplied_any_observation": supplied_claimed,
        "supplied_corroborates_fresh_observation": (not supplied_disagrees) if supplied_claimed else None,
        "supplied_disagreements": supplied_disagrees}
    if mismatched:
        reasons.append(R_PROTECTED_REFERENCE_UNVERIFIED)
        return result
    if supplied_disagrees:
        # The caller's claim is not the authority, but a caller whose claim contradicts the remote is
        # reporting something untrue about it, and that is refused rather than quietly corrected.
        reasons.append(R_REFERENCE_OBSERVATION_FORGED)
        return result
    # --- 1c. the stray ref is contained, also observed fresh -------------------------------
    stray_ref = _STRAY_CONTAINMENT_REF
    observed_stray, stray_err = observe_remote_head(origin, stray_ref)
    result["stray_containment_disposition"] = {
        "ref": stray_ref, "expected": stray_containment_head, "observed": observed_stray,
        "verified": observed_stray == stray_containment_head,
        "source": "fresh authenticated observation of the remote",
        "observation_error": stray_err,
        "caller_supplied_values_are_authoritative": False}
    if stray_err and observed_stray is None:
        reasons.append(R_STRAY_CONTAINMENT_UNVERIFIED)
        return result
    if observed_stray != stray_containment_head:
        reasons.append(R_STRAY_CONTAINMENT_UNVERIFIED)
        return result
    if observed_stray_head and observed_stray_head != observed_stray:
        reasons.append(R_REFERENCE_OBSERVATION_FORGED)
        return result

    if historical:
        central_head, central_error = observe_remote_head(origin, "refs/heads/arena/b7904c38-agrisence")
        result["central_protected_reference"] = {"observed": central_head, "error": central_error,
            "expected": "a3d19838a21d3171170545d561fcf727a41a894f"}
        if central_head != "a3d19838a21d3171170545d561fcf727a41a894f":
            reasons.append(R_PROTECTED_REFERENCE_UNVERIFIED)
            return result

    # --- 2. the local tree must be the published candidate, and clean -----------------
    rc, out, _ = _git(repo, "status", "--porcelain")
    # Phase B writes its own record, and committed-artifact verification writes its own, both inside
    # the evidence trees. Counting those as "dirty" meant the finalizer's own output blocked the next
    # finalization attempt, so a run could never be finalized on a retry. The check exists to prove
    # nothing *the measurement describes* moved, and an evidence record cannot alter the measurement.
    # Anything outside the evidence trees still fails.
    dirty_roots = _evidence_roots_for(repo, evidence_dir)
    dirty = [ln for ln in out.splitlines()
             if ln.strip() and not any(root in ln for root in dirty_roots)]
    if rc != 0 or dirty:
        reasons.append(R_DIRTY_WORKTREE)
        result["dirty_paths"] = dirty[:40]
        return result
    rc, out, _ = _git(repo, "rev-parse", "HEAD")
    head = out.strip()
    result["local_head"] = head
    if not historical:
        # The finalizer's own executing source identity, measured and recorded as a separate identity
        # from the candidate, the boundary and the inventory commit. It is not a pin: the invariant
        # that protects it is the post-candidate evidence-only rule below, which is what guarantees
        # the consumer source equals the candidate source. Recording it keeps the five identities
        # distinguishable in the result rather than collapsed into "the branch".
        try:
            c_head, c_tree, c_parent = _commit_identity(repo, head)
        except ValueError:
            c_head, c_tree, c_parent = head, None, None
        result["executing_consumer"] = {"head": c_head, "tree": c_tree, "parent": c_parent,
                                        "pinned": False,
                                        "bound_by": "post-candidate evidence-only interval"}
        result["identity_separation"] = {
            "executing_candidate": {"commit": expected_candidate, "tree": expected_tree},
            "evidence_boundary": {"commit": expected_boundary[0], "tree": expected_boundary[1]},
            "inventory_commit": {"commit": expected_inventory_commit,
                                 "tree": expected_inventory_tree},
            "finalizer_consumer": {"commit": c_head, "tree": c_tree},
            "additive_result": (result.get("additive_result_assignment") or {}).get(
                "canonical_repo_relative_path"),
        }
    # "Every commit since the candidate is evidence-only" is satisfied by a candidate that was never
    # published at all: if HEAD does not contain it, the post-candidate walk is empty and passes
    # vacuously. The candidate must therefore be an ancestor of HEAD *and* produce its own tree.
    rc_anc, _, _ = _git(repo, "merge-base", "--is-ancestor", expected_candidate, head)
    result["candidate_is_ancestor_of_head"] = rc_anc == 0
    if rc_anc != 0:
        reasons.append(R_CANDIDATE_NOT_REACHED)
        result["candidate_reachability"] = {"candidate": expected_candidate, "head": head,
                                            "is_ancestor": False}
        return result
    rc_tree, actual_candidate_tree, _ = _git(repo, "rev-parse", f"{expected_candidate}^{{tree}}")
    actual_candidate_tree = actual_candidate_tree.strip()
    result["candidate_tree_of_commit"] = actual_candidate_tree
    if expected_tree and actual_candidate_tree != expected_tree:
        reasons.append(R_CANDIDATE_TREE_NOT_THE_COMMIT)
        result["candidate_tree_problem"] = {"candidate": expected_candidate,
                                            "expected": expected_tree,
                                            "actual": actual_candidate_tree}
        return result
    roots = _evidence_roots_for(repo, evidence_dir)
    result["evidence_roots_used"] = list(roots)
    evidence_only, offenders = _evidence_only_since(
        repo, expected_candidate, expected_inventory_commit if historical else head, roots)
    result["historical_interval_end" if historical else "post_candidate_interval_end"] = expected_inventory_commit if historical else head
    result["post_candidate_evidence_only"] = evidence_only
    if not evidence_only:
        reasons.append(R_HEAD_MISMATCH)
        result["post_candidate_offenders"] = offenders[:40]
        return result
    # --- 3. the evidence manifest must exist and describe real files ------------------
    # The manifest that governs this verification is the one *committed at the evidence boundary*,
    # not the copy sitting in the local working directory. Reading it locally meant a package could
    # present one manifest to the operator and another to the remote, and the population the finalizer
    # then demanded was the local one's.
    try:
        boundary_manifest_scratch, boundary_manifest_why = fetch_commit(expected_boundary[0]) if expected_boundary else (None, "no boundary")
        if boundary_manifest_scratch is None:
            reasons.append(R_REMOTE_UNREACHABLE)
            result["manifest_commit_error"] = boundary_manifest_why
            return result
        try:
            rel_evidence = evidence_dir.resolve().relative_to(repo.resolve()).as_posix()
            proc = subprocess.run(
                ["git", "-C", str(boundary_manifest_scratch), "cat-file", "blob",
                 f"{expected_boundary[0]}:{rel_evidence}/MANIFEST.sha256"],
                capture_output=True, timeout=300)
            if proc.returncode != 0:
                reasons.append(R_MANIFEST_ABSENT)
                result["manifest_commit_error"] = (
                    f"no MANIFEST.sha256 at {expected_boundary[0]}:{rel_evidence}")
                return result
            committed_manifest_text = proc.stdout.decode("utf-8")
        finally:
            discard(boundary_manifest_scratch)
        local_manifest_text = ((evidence_dir / "MANIFEST.sha256").read_text(encoding="utf-8")
                               if (evidence_dir / "MANIFEST.sha256").is_file() else None)
        result["manifest_source"] = "the committed object at the evidence boundary"
        result["manifest_agrees_with_working_copy"] = (local_manifest_text
                                                      == committed_manifest_text)
        from . import r3_evidence  # noqa: PLC0415 - the manifest parser lives with the evidence module
        parsed_entries, manifest_verdict = r3_evidence.parse_manifest(committed_manifest_text)
        if not manifest_verdict.ok or any(not _canonical_rel(e["path"]) for e in parsed_entries):
            reasons.append(R_MANIFEST_UNREADABLE)
            return result
        entries = {str(e["path"]): str(e["sha256"]) for e in parsed_entries}
        if not entries:
            reasons.append(R_MANIFEST_ABSENT)
            return result
    except ValueError as exc:
        reasons.append(R_MANIFEST_UNREADABLE)
        result["manifest_error"] = str(exc)
        return result
    result["artifact_count"] = len(entries)
    if not entries:
        reasons.append(R_MANIFEST_ABSENT)
        return result
    # Sizes come from the same committed rows, so the size predicate describes the published object
    # rather than whatever the local copy happens to weigh.
    sizes_from_boundary: dict[str, int] = {}
    for line in committed_manifest_text.splitlines():
        if line.strip():
            _h, _size, _rel = line.split("  ", 2)
            if _size.isdigit():
                sizes_from_boundary[_rel] = int(_size)
    declared_sizes.update(sizes_from_boundary)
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

    # --- 3b. the package must contain the artifacts this mode requires ------------------
    # Deliberately independent of the digest loop above. A manifest can list only the files that
    # happen to be there and verify perfectly; every digest would then be valid while the package is
    # missing the record of a mandatory stage. Presence is asked about separately, and a missing
    # mandatory artifact refuses the finalization even when nothing is wrong with any digest.
    try:
        # One derivation, shared with the independent inventory generator (A7-R5 B4).
        required_artifacts = required_artifact_names(
            mode, strict=strict, supervised_packaging=bool(strict and not historical))
    except ValueError as exc:
        reasons.append(R_REQUIRED_ARTIFACT_ABSENT)
        result["required_artifact_error"] = str(exc)
        return result
    # --- 3b-i. selected-control artifact membership, derived from the ASSIGNMENT ------------
    # A mode's mandatory stages are only half of the population. The other half is the evidence the
    # *assigned controls* obliged the package to carry: eight controls in the consumed manifest declare
    # a required_evidence_artifact, and a package that ran them but dropped their evidence would
    # otherwise look complete. The set is measured from the assignment's control ids, so a package
    # cannot define its own completeness.
    try:
        selected_population = selected_control_artifacts(
            manifest_path=control_manifest_path,
            assigned_control_ids=assigned_control_ids)
    except ValueError as exc:
        reasons.append(R_POPULATION_NOT_ASSIGNED)
        result["selected_population_error"] = str(exc)
        return result
    result["required_selected_control_population"] = selected_population
    # The assignment must be the population's author. A caller that supplies control ids the
    # assignment never selected is describing a different run.
    assigned_ids = set(((assignment or {}).get("assigned_population") or {}).get("control_ids") or [])
    if assigned_ids and set(assigned_control_ids or []) != assigned_ids:
        reasons.append(R_POPULATION_NOT_ASSIGNED)
        result["population_author_problem"] = {
            "assignment": len(assigned_ids),
            "supplied": len(set(assigned_control_ids or [])),
            "only_in_supplied": sorted(set(assigned_control_ids or []) - assigned_ids)[:20],
            "only_in_assignment": sorted(assigned_ids - set(assigned_control_ids or []))[:20],
        }
        return result
    # The assignment also fixed which manifest it measured against. A different manifest means a
    # different control population wearing the same ids.
    assigned_manifest = (((assignment or {}).get("assigned_population") or {})
                         .get("consumed_manifest_sha256"))
    if assigned_manifest and control_manifest_path and Path(control_manifest_path).is_file():
        consumed = hashlib.sha256(Path(control_manifest_path).read_bytes()).hexdigest()
        result["consumed_control_manifest"] = {
            "assigned": assigned_manifest, "consumed": consumed,
            "agrees": consumed == assigned_manifest}
        if consumed != assigned_manifest:
            reasons.append(R_POPULATION_NOT_ASSIGNED)
            result["consumed_manifest_problem"] = result["consumed_control_manifest"]
            return result
    # --- 3b-ii. the exact selector population, independently derived ----------------------
    # Comparing the assignment's control ids against a list copied out of the assignment is the
    # self-satisfying shape again. The population is re-derived here from the selector authority over
    # the consumed frozen manifest at the executed candidate, and compared against the assignment.
    # Count alone is not enough: 56 correct labels with a wrong mapping is a different population.
    derived_selectors: dict[str, Any] = {}
    try:
        from . import r3_cli as _cli  # noqa: PLC0415 - the selector authority lives there
        if control_manifest_path and Path(control_manifest_path).is_file():
            spec = _cli.selector_specification(mode, manifest_path=Path(control_manifest_path))
            derived_selectors = {
                "control_to_selector": dict(spec["control_to_selector"]),
                "control_count": spec["control_count"],
                "selector_count": spec["selector_count"],
                "manifest_sha256": spec["manifest_sha256"],
                "modules": list(spec["module_membership"]),
                "source": "a7h.r3_cli.selector_specification over the consumed frozen manifest",
            }
    except (ValueError, ImportError) as exc:
        result["selector_derivation_error"] = str(exc)
    result["derived_selector_population"] = {
        "control_count": derived_selectors.get("control_count"),
        "selector_count": derived_selectors.get("selector_count"),
        "manifest_sha256": derived_selectors.get("manifest_sha256"),
        "modules": derived_selectors.get("modules"),
        "source": derived_selectors.get("source")}
    assigned_map = dict(assigned_selector_mapping or {})
    derived_map = dict(derived_selectors.get("control_to_selector") or {})
    if not derived_map:
        reasons.append(R_SELECTOR_POPULATION)
        result["selector_problem"] = (
            "the exact selector population could not be independently derived from the consumption "
            "authority, so the assigned population cannot be checked against anything")
        return result
    if strict and (assigned_map != derived_map or assigned_ids != set(derived_map)
                   or not _same_json(assigned_map, assignment.get("assigned_population", {}).get("control_to_selector"))):
        reasons.append(R_SELECTOR_POPULATION)
        result["selector_problem"] = "strict assigned ID and mapping correspondence failed"
        return result
    assigned_ids_final = set(assigned_selector_mapping or {}) or assigned_ids
    # A document that states two different populations is refused rather than resolved in favour of
    # whichever one happens to agree: the id list and the mapping are two statements of one fact.
    if assigned_selector_mapping and assigned_ids and set(assigned_ids) != set(assigned_selector_mapping):
        reasons.append(R_SELECTOR_POPULATION)
        result["selector_problem"] = {
            "assigned_ids": len(set(assigned_ids)),
            "assigned_mapping": len(set(assigned_selector_mapping)),
            "only_in_ids": sorted(set(assigned_ids) - set(assigned_selector_mapping))[:20],
            "only_in_mapping": sorted(set(assigned_selector_mapping) - set(assigned_ids))[:20],
            "why": ("the assignment's own control_ids and control_to_selector disagree; one document "
                    "cannot assign two populations")}
        return result
    if assigned_ids_final != set(derived_map):
        reasons.append(R_SELECTOR_POPULATION)
        result["selector_problem"] = {
            "assigned_control_count": len(assigned_ids_final),
            "derived_control_count": len(derived_map),
            "only_assigned": sorted(assigned_ids_final - set(derived_map))[:20],
            "only_derived": sorted(set(derived_map) - assigned_ids_final)[:20]}
        return result
    # The mapping itself, not only its key set.
    wrong_mapping = {cid: {"assigned": assigned_map.get(cid), "derived": derived_map[cid]}
                     for cid in derived_map
                     if cid in assigned_map and assigned_map[cid] != derived_map[cid]}
    result["selector_mapping_agreement"] = {
        "compared": len(derived_map), "disagreements": dict(list(wrong_mapping.items())[:20]),
        "agree": not wrong_mapping}
    if wrong_mapping:
        reasons.append(R_SELECTOR_POPULATION)
        return result
    required_artifacts = tuple(required_artifacts) + tuple(
        rel for rel in selected_population["selected_control_artifact_population"]
        if rel not in required_artifacts)
    absent_required = [name for name in required_artifacts
                       if not (evidence_dir / name).is_file()]
    # Presence on disk is not membership in the published population. A file can sit in the package,
    # verify against nothing, and never be committed -- and the manifest is written by the same party
    # that would benefit from omitting it. The set verified against the remote is therefore the
    # *derived requirement*, not the manifest's own list: every mandatory applicable artifact must
    # appear in the manifest, in the committed tree and in the fetched-object comparison.
    manifest_members = set(entries)
    # A manifest cannot list itself: its own digest would have to be taken after it was written, and
    # any self-referential row is unsatisfiable. The manifest is therefore required to describe every
    # required artifact *other than itself*, and it is still required to exist (MANIFEST.sha256 is in
    # ALWAYS_REQUIRED_ARTIFACTS and is checked for presence above).
    non_manifest_required = [n for n in required_artifacts if n != "MANIFEST.sha256"]
    omitted_from_manifest = [name for name in non_manifest_required
                             if (evidence_dir / name).is_file() and name not in manifest_members]
    result["required_artifact_population"] = {
        "mode": mode,
        "required": list(required_artifacts),
        "absent": absent_required,
        "omitted_from_manifest": omitted_from_manifest,
        "manifest_member_count": len(manifest_members),
        "required_all_in_manifest": not omitted_from_manifest,
        "self_reference_excluded": "MANIFEST.sha256",
        "completeness_source": "derived from the mode's mandatory stages, not from the manifest",
        "manifest_defines_own_completeness": False,
        "judged_independently_of_digests": True,
        "source": "a7h.r3_runner stage definitions for this mode",
        "selected_control_artifacts": list(
            selected_population["selected_control_artifact_population"]),
        "selected_control_source": selected_population["source"],
    }
    if absent_required:
        reasons.append(R_REQUIRED_ARTIFACT_ABSENT)
        result["mandatory_artifacts_absent"] = absent_required
        return result
    if omitted_from_manifest:
        # A required artifact the manifest does not list would never be compared against the remote:
        # it is invisible to a population defined by the manifest itself.
        reasons.append(R_REQUIRED_ARTIFACT_ABSENT)
        result["required_artifacts_omitted_from_manifest"] = omitted_from_manifest
        return result

    if strict:
        try:
            if historical and expected_run_id == HISTORICAL_RUN:
                committed = _strict_json((evidence_dir / "committed_verification.json").read_bytes())
                if (committed.get("ok") is not False or type(committed.get("exit_code")) is not int
                        or committed.get("exit_code") != 1 or set(committed.get("reason_codes", [])) !=
                        {"ARTIFACT_EXCLUDED_BY_IGNORE_RULE", "ARTIFACT_STAGED_BUT_NOT_COMMITTED"}):
                    raise ValueError("historical committed-artifact refusal not established")
            result["recorded_population_reconciliation"] = _reconcile_recorded_population(
                evidence_dir, phase_a, _strict_json(summary_bytes), derived_map)
        except (ValueError, OSError, TypeError, KeyError, AttributeError) as exc:
            reasons.append(R_SELECTOR_POPULATION)
            result["recorded_population_problem"] = str(exc)
            return result

    # Every required artifact must also be in the comparison population below, so the remote loop asks
    # about it explicitly rather than only about what the manifest happened to mention.
    verification_population = dict(entries)
    for name in required_artifacts:
        if name not in verification_population and (evidence_dir / name).is_file():
            verification_population[name] = _sha256_file(evidence_dir / name)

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
    if historical:
        remote_ok = remote_sha == expected_consumer[0] and all(
            _git(repo, "merge-base", "--is-ancestor", x, remote_sha)[0] == 0
            for x in (expected_candidate, expected_boundary[0], expected_inventory_commit))
        remote_offenders = [] if remote_ok else ["fixed ref does not publish assigned consumer and historical subjects"]
    else:
        remote_ok, remote_offenders = _evidence_only_since(repo, expected_candidate, remote_sha, roots) \
            if remote_sha else (False, ["remote head unknown"])
    result["remote_post_candidate_evidence_only"] = remote_ok
    if not remote_ok:
        reasons.append(R_REMOTE_HEAD_MISMATCH)
        result["remote_post_candidate_offenders"] = remote_offenders[:40]
        return result

    # --- 5. fetch the published tree and hash the artifacts out of it ------------------
    scratch, why = fetch_head(ref, remote_sha)
    if scratch is None:
        reasons.append(R_REMOTE_UNREACHABLE)
        result["fetch_error"] = why
        return result
    try:
        # The fetched tree must be the candidate's tree. Comparing only artifact digests proves the
        # artifacts match a manifest; it does not prove the tree they arrived in is the candidate.
        # A different commit carrying the same evidence files would pass every digest check below.
        # The candidate is what was measured; the artifacts were committed *after* it, so they can
        # never be in the candidate's tree. The two questions are therefore separate:
        #   (a) does the authenticated remote actually hold the measured commit, with its tree?
        #   (b) are the artifacts, fetched from the remote head, the ones the manifest names?
        # Comparing the remote head's tree against the candidate's tree answers neither - it fails
        # on every run by construction, because the head is an evidence-only descendant.
        fetched_tree, tree_why = _tree_of_commit(scratch, remote_sha)
        result["fetched_remote_head_tree"] = fetched_tree
        if historical and fetched_tree != expected_consumer[1]:
            reasons.append(R_CONSUMER_IDENTITY)
            return result
        if fetched_tree is None:
            reasons.append(R_REMOTE_UNREACHABLE)
            result["fetched_tree_error"] = tree_why
            return result
        # Asked of a separate fetch, because the head fetch is depth-limited and does not carry it.
        cand_scratch, cand_why = fetch_commit(expected_candidate)
        try:
            if cand_scratch is None:
                reasons.append(R_REMOTE_TREE_MISMATCH)
                result["fetched_remote_tree_problem"] = {
                    "candidate": expected_candidate, "error": cand_why,
                    "why": "the authenticated remote does not hold the measured commit"}
                return result
            candidate_tree_remote, cand_why = _tree_of_commit(cand_scratch, expected_candidate)
        finally:
            if cand_scratch is not None:
                discard(cand_scratch)
        # Conservation, stated separately from the boundary verification above so the two are not
        # confused: the boundary is *what is verified*, and this asserts the boundary commit is
        # actually published on the assigned ref.
        result["evidence_boundary_is_published"] = _git(
            repo, "merge-base", "--is-ancestor", expected_boundary[0], remote_sha)[0] == 0
        if not result["evidence_boundary_is_published"]:
            reasons.append(R_BOUNDARY_MISMATCH)
            result["boundary_publication_problem"] = {
                "boundary": expected_boundary[0], "publication_head": remote_sha}
            return result
        result["fetched_remote_candidate_tree"] = candidate_tree_remote
        result["remote_holds_the_candidate"] = candidate_tree_remote is not None
        if candidate_tree_remote is None:
            reasons.append(R_REMOTE_TREE_MISMATCH)
            result["fetched_remote_tree_problem"] = {
                "candidate": expected_candidate, "error": cand_why}
            return result
        if expected_tree and candidate_tree_remote != expected_tree:
            reasons.append(R_REMOTE_TREE_MISMATCH)
            result["fetched_remote_tree_problem"] = {"candidate": expected_candidate,
                                                     "tree": candidate_tree_remote,
                                                     "expected": expected_tree}
            return result
        # The immutable *evidence boundary* is the commit the artifacts were published at. It is
        # distinct from the later publication head: the branch advances as further evidence is added,
        # and the earlier boundary must keep verifying rather than being dragged along with HEAD. The
        # previous implementation only bound the *candidate* tree, so a package could be verified
        # against any commit that happened to descend from that candidate.
        if expected_boundary is not None:
            boundary_head, boundary_tree = expected_boundary
            bound_scratch, bound_why = fetch_commit(boundary_head)
            try:
                if bound_scratch is None:
                    reasons.append(R_REMOTE_UNREACHABLE)
                    result["boundary_problem"] = {"boundary": boundary_head, "error": bound_why}
                    return result
                actual_boundary_tree, _ = _tree_of_commit(bound_scratch, boundary_head)
            finally:
                if bound_scratch is not None:
                    discard(bound_scratch)
            result["evidence_boundary"] = {
                "declared_head": boundary_head, "declared_tree": boundary_tree,
                "actual_tree": actual_boundary_tree,
                "verified": (actual_boundary_tree == boundary_tree),
                "distinct_from_publication_head": boundary_head != remote_sha,
                "publication_head": remote_sha,
            }
            if actual_boundary_tree != boundary_tree:
                # A different but perfectly valid commit/tree pair, substituted for the declared
                # boundary. It exists, it is reachable, and it is not the boundary that was fixed:
                # accepting it would verify artifacts against a tree nobody declared.
                reasons.append(R_BOUNDARY_MISMATCH)
                return result
            if _git(repo, "merge-base", "--is-ancestor", boundary_head, remote_sha)[0] != 0:
                reasons.append(R_BOUNDARY_MISMATCH)
                result["boundary_not_ancestor_of_publication"] = True
                return result
        repo_relative_root = None
        try:
            repo_relative_root = evidence_dir.resolve().relative_to(repo.resolve()).as_posix()
        except ValueError:
            reasons.append(R_MANIFEST_ABSENT)
            return result
        # --- 4b. the comparison population is the independently fixed one, not the manifest's -----
        # The manifest is written by the same party that would benefit from omitting a row, so a
        # population defined by it is a population the package chose. ``inventory.json`` is published
        # separately, before this comparison, and is the authority for what must be present.
        # --- 4a. the inventory is an authenticated pinned object, not a caller's local file -------
        # Reading it from whatever path the caller named let the expectation be redefined at
        # finalization time: a caller could point at a file it had just written. The pinned commit,
        # tree and digest are now required, the bytes are fetched from the authenticated object store
        # at that commit, and only then is any row compared.
        if not (expected_inventory_sha256 and expected_inventory_commit
                and _canonical_rel(expected_inventory_repo_relpath)
                and (expected_inventory_tree or not strict)):
            reasons.append(R_INVENTORY_UNPINNED)
            result["inventory_error"] = (
                "the expected inventory must be pinned by commit, repository-relative path and "
                "SHA-256; an unpinned local file can be rewritten to match whatever is being judged")
            result["inventory_pinning"] = {
                "commit": expected_inventory_commit, "sha256": expected_inventory_sha256,
                "repo_relative_path": expected_inventory_repo_relpath,
                "tree": expected_inventory_tree}
            return result
        if (_git(repo, "merge-base", "--is-ancestor", expected_boundary[0], expected_inventory_commit)[0]
                or _git(repo, "merge-base", "--is-ancestor", expected_inventory_commit, remote_sha)[0]):
            reasons.append(R_BOUNDARY_MISMATCH)
            result["inventory_error"] = "pinned inventory not on the boundary-to-publication ancestry"
            return result
        inv_scratch, inv_why = fetch_commit(expected_inventory_commit)
        if inv_scratch is None:
            reasons.append(R_REMOTE_UNREACHABLE)
            result["inventory_fetch_error"] = {"commit": expected_inventory_commit, "error": inv_why}
            return result
        try:
            if expected_inventory_tree:
                published_inv_tree, _ = _tree_of_commit(inv_scratch, expected_inventory_commit)
                if published_inv_tree != expected_inventory_tree:
                    reasons.append(R_INVENTORY_DIGEST)
                    result["inventory_tree_problem"] = {
                        "commit": expected_inventory_commit,
                        "expected_tree": expected_inventory_tree,
                        "actual_tree": published_inv_tree}
                    return result
            inv_proc = subprocess.run(
                ["git", "-C", str(inv_scratch), "cat-file", "blob",
                 f"{expected_inventory_commit}:{expected_inventory_repo_relpath}"],
                capture_output=True, timeout=300)
            if inv_proc.returncode != 0:
                reasons.append(R_REQUIRED_ARTIFACT_ABSENT)
                result["inventory_error"] = (
                    f"the pinned inventory is not present at {expected_inventory_commit}:"
                    f"{expected_inventory_repo_relpath}")
                return result
            inventory_bytes = inv_proc.stdout
        finally:
            discard(inv_scratch)
        pinned_digest = hashlib.sha256(inventory_bytes).hexdigest()
        result["independent_inventory"] = {
            "pinned_commit": expected_inventory_commit,
            "pinned_tree": expected_inventory_tree,
            "repo_relative_path": expected_inventory_repo_relpath,
            "sha256": pinned_digest,
            "expected_sha256": expected_inventory_sha256,
            "byte_size": len(inventory_bytes),
            "fetched_from_authenticated_object_store": True,
            "byte_identical_to_pinned": pinned_digest == expected_inventory_sha256,
        }
        if pinned_digest != expected_inventory_sha256:
            reasons.append(R_INVENTORY_DIGEST)
            result["inventory_digest_problem"] = {
                "expected": expected_inventory_sha256, "fetched": pinned_digest}
            return result
        # A pinned object that does not describe *this* subject is not this subject's expectation.
        inventory = _strict_json(inventory_bytes)
        missing_fields = [f for f in ("run_id", "execution_candidate", "evidence_boundary", "artifacts", "required_artifact_names")
                          if not inventory.get(f)]
        if missing_fields:
            reasons.append(R_INVENTORY_UNREQUIRED_FIELD)
            result["inventory_missing_fields"] = missing_fields
            return result
        if str(inventory.get("run_id")) != str(expected_run_id or ""):
            reasons.append(R_INVENTORY_UNREQUIRED_FIELD)
            result["inventory_subject_problem"] = {
                "inventory_run_id": inventory.get("run_id"), "expected_run_id": expected_run_id}
            return result
        if inventory.get("execution_candidate") != expected_candidate:
            reasons.append(R_INVENTORY_UNREQUIRED_FIELD)
            result["inventory_candidate_problem"] = {
                "inventory": inventory["execution_candidate"], "expected": expected_candidate}
            return result
        result["independent_inventory"].update({
            "artifact_count": len(inventory.get("artifacts") or []),
            "published_boundary": inventory.get("evidence_boundary"),
            "population_rule": inventory.get("population_rule")})
        # The inventory names the boundary it describes. If it describes a different boundary than the
        # one being verified, its expectations are about a different subject.
        inv_boundary = inventory.get("evidence_boundary") or {}
        if inv_boundary and (inv_boundary.get("commit") != expected_boundary[0]
                             or inv_boundary.get("tree") != expected_boundary[1]):
            reasons.append(R_BOUNDARY_MISMATCH)
            result["inventory_boundary_problem"] = {
                "inventory": inv_boundary,
                "expected": {"commit": expected_boundary[0], "tree": expected_boundary[1]}}
            return result

        # --- 4c. canonical repository-relative identity, not a bare basename -------------------
        # Rows were keyed by ``Path(p).name``, so an inventory row for ``elsewhere/screening.json``
        # would satisfy the requirement for the evidence root's ``screening.json``. Every row now has
        # to state its full repository-relative path, and that path has to be the canonical one for
        # this evidence root, with no traversal and no duplicate basenames.
        expected_rows: dict[str, dict[str, Any]] = {}
        path_problems: list[str] = []
        seen_names: dict[str, str] = {}
        for row in inventory.get("artifacts") or []:
            if not isinstance(row, dict):
                path_problems.append("non-object inventory row")
                continue
            rel = row.get("path")
            repo_rel = row.get("repo_relative_path")
            if not _canonical_rel(rel) or not _canonical_rel(repo_rel):
                path_problems.append(f"row without both path and repo_relative_path: {row.get('path')!r}")
                continue
            if ".." in Path(repo_rel).parts or repo_rel.startswith("/"):
                path_problems.append(f"traversal or absolute path: {repo_rel!r}")
                continue
            canonical = f"{repo_relative_root}/{rel}"
            if repo_rel != canonical:
                path_problems.append(f"row {rel!r} declares {repo_rel!r}, canonical is {canonical!r}")
                continue
            if rel in expected_rows:
                path_problems.append(f"duplicate row for {rel!r}")
                continue
            if rel in seen_names:
                path_problems.append(f"basename alias: {rel!r} already used")
                continue
            seen_names[rel] = repo_rel
            expected_rows[rel] = row
        result["inventory_path_identity"] = {
            "rows": len(expected_rows), "problems": path_problems[:20],
            "evidence_root_repo_relative": repo_relative_root,
            "canonical": not path_problems}
        if path_problems:
            reasons.append(R_INVENTORY_PATH_NOT_CANONICAL)
            return result
        # Every *required* artifact must appear in the expected inventory. Otherwise the inventory can
        # quietly shrink the population while the package stays complete, and the comparison reports a
        # clean pass over the rows it chose to keep. Presence on disk is not membership in the expected
        # population, for the same reason a manifest cannot define its own completeness.
        inventory_names = set(expected_rows)
        comparison_required = set(verification_population) | set(required_artifacts)
        required_missing_from_inventory = sorted(comparison_required - inventory_names)
        result["required_membership_in_inventory"] = {
            "required": len(comparison_required),
            "present_in_inventory": len(comparison_required) - len(required_missing_from_inventory),
            "missing": required_missing_from_inventory,
        }
        if required_missing_from_inventory:
            reasons.append(R_REQUIRED_ARTIFACT_ABSENT)
            result["required_artifacts_missing_from_inventory"] = required_missing_from_inventory
            result["membership_note"] = (
                "these artifacts are required by the mode or the assignment, exist on disk, and are "
                "absent from the independently expected inventory; the comparison would have skipped "
                "them rather than measuring them")
            return result

        if strict:
            required_names = inventory.get("required_artifact_names")
            if (not isinstance(required_names, list) or not all(_canonical_rel(n) for n in required_names)
                    or len(set(required_names)) != len(required_names)
                    or type(inventory.get("required_count")) is not int
                    or inventory["required_count"] != len(required_names)
                    or not set(required_names).issubset(inventory_names)
                    # The fixed historical inventory predates the derivation and omits
                    # ``controls.json`` from its required names; that is tolerated for it alone. Every
                    # other subject's inventory must carry the complete derived required population,
                    # which is the discriminator for the A7-R4 omission.
                    or not (set(required_artifacts) - ({"controls.json"} if historical else set())
                            ).issubset(required_names)):
                reasons.append(R_INVENTORY_UNREQUIRED_FIELD)
                result["inventory_required_names_problem"] = True
                return result
            if (inventory.get("schema") != "a7-independent-expected-inventory/1"
                    or inventory.get("inventory_class") != "INDEPENDENT_EXPECTED"
                    or inventory.get("evidence_root_repo_relative") != repo_relative_root
                    or type(inventory.get("artifact_count")) is not int
                    or inventory["artifact_count"] != len(expected_rows)
                    or inventory_names != comparison_required):
                reasons.append(R_INVENTORY_UNREQUIRED_FIELD)
                result["inventory_population_problem"] = "inventory subject/count/population mismatch"
                return result
            if historical and authority["mode"] == "real" and len(expected_rows) != 24:
                reasons.append(R_INVENTORY_UNREQUIRED_FIELD)
                return result
            population_store, population_error = fetch_commit(expected_boundary[0])
            if population_store is None:
                reasons.append(R_REMOTE_UNREACHABLE)
                result["inventory_tree_population_error"] = population_error
                return result
            try:
                listing = subprocess.run(["git", "-C", str(population_store), "ls-tree", "-r", "-z",
                                          expected_boundary[0], "--", repo_relative_root + "/"],
                                         capture_output=True, timeout=300)
                actual_names = set()
                if listing.returncode:
                    raise ValueError("boundary tree population unavailable")
                for item in listing.stdout.split(b"\0"):
                    if not item:
                        continue
                    metadata, path_bytes = item.split(b"\t", 1)
                    mode_bytes, kind, _oid = metadata.split(b" ")
                    full_path = path_bytes.decode("utf-8")
                    prefix = repo_relative_root + "/"
                    if (mode_bytes != b"100644" or kind != b"blob" or not full_path.startswith(prefix)
                            or not _canonical_rel(full_path[len(prefix):])):
                        raise ValueError("unexpected noncanonical/nonregular boundary entry")
                    actual_names.add(full_path[len(prefix):])
                if actual_names != inventory_names:
                    raise ValueError("committed package population differs from independent rows")
            except (ValueError, OSError, UnicodeError) as exc:
                reasons.append(R_INVENTORY_UNREQUIRED_FIELD)
                result["inventory_tree_population_error"] = str(exc)
                return result
            finally:
                discard(population_store)
        # Every inventory row must state a size. A missing size is a refusal rather than a skipped
        # comparison: "we did not know how big it should be" is not a pass.
        # A row without a finalised size, or with a malformed digest, is not an expectation. Both are
        # required for every compared object: "we did not know how big it should be" is not a pass,
        # and a digest that is not a full SHA-256 cannot be compared at all.
        no_size, bad_digest = [], []
        for p, row in expected_rows.items():
            size = row.get("byte_size")
            if isinstance(size, bool) or not isinstance(size, int) or size < 0:
                no_size.append(p)
            digest = row.get("sha256")
            if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
                bad_digest.append(p)
        result["inventory_row_completeness"] = {
            "rows": len(expected_rows), "without_size": no_size[:20],
            "without_valid_digest": bad_digest[:20],
            "all_measured": not no_size and not bad_digest}
        if no_size:
            reasons.append(R_REMOTE_ARTIFACT_SIZE)
            result["inventory_rows_without_size"] = no_size[:40]
            return result
        if bad_digest:
            reasons.append(R_INVENTORY_ROW_UNMEASURED)
            result["inventory_rows_without_digest"] = bad_digest[:40]
            return result

        # The boundary commit is what every blob is read at. Reading ``remote_sha`` here was the defect:
        # the branch advances as further evidence lands, and a moving head is not the fixed subject
        # that was published and then described.
        read_at = expected_boundary[0]
        result["evidence_boundary_blob_read_identity"] = {
            "commit": read_at,
            "is_the_assigned_boundary": True,
            "distinct_from_publication_head": read_at != remote_sha,
            "publication_head": remote_sha,
        }
        # A second scratch store, fetched at the boundary commit, so the blobs come from that commit's
        # tree rather than from the publication head's.
        boundary_scratch, boundary_why = fetch_commit(read_at)
        if boundary_scratch is None:
            reasons.append(R_REMOTE_UNREACHABLE)
            result["boundary_fetch_error"] = {"boundary": read_at, "error": boundary_why}
            return result

        missing: list[str] = []
        wrong: list[str] = []
        wrong_size: list[dict[str, Any]] = []
        per_object: list[dict[str, Any]] = []
        # The population compared is the union: what the inventory requires AND what the mode plus the
        # assigned controls require. An artifact the inventory omits but the mode requires is still
        # required, and vice versa.
        comparison = dict(verification_population)
        for rel, row in expected_rows.items():
            comparison.setdefault(rel, row.get("sha256"))
        for rel, want in sorted(comparison.items()):
            remote_path = f"{repo_relative_root}/{rel}"
            row = expected_rows[rel]
            want_digest = row["sha256"]
            got_size, got, why = _blob_bytes_and_digest(boundary_scratch, read_at, remote_path)
            row_record = {
                "path": remote_path,
                "expected_present": True,
                "expected_byte_size": row.get("byte_size"),
                "expected_sha256": want_digest,
                "actual_present": got is not None,
                "actual_byte_size": got_size,
                "actual_sha256": got,
            }
            if got is None:
                row_record["disposition"] = "ABSENT_AT_THE_EVIDENCE_BOUNDARY"
                per_object.append(row_record)
                missing.append(remote_path)
                continue
            # The expected size is the independently finalized one, never the fetched size. When the
            # inventory did not state one, the locally declared size is used. Exactly one disposition
            # per row, decided in order: absent, then size, then digest. Folding these together made
            # the size predicate unobservable, which is the same defect the reason codes below fixed.
            expected_size = row["byte_size"]
            if got_size != expected_size:
                row_record["disposition"] = "SIZE_MISMATCH"
                per_object.append(row_record)
                wrong_size.append({"path": remote_path, "expected": expected_size,
                                   "fetched": got_size})
                continue
            if got != want_digest:
                row_record["disposition"] = "DIGEST_MISMATCH"
                per_object.append(row_record)
                wrong.append({"path": remote_path, "expected": want_digest, "fetched": got})
                continue
            # A row whose expected size nobody stated is verified for presence and digest, and says so
            # rather than quietly counting as fully measured.
            row_record["disposition"] = "VERIFIED"
            per_object.append(row_record)
        result["per_object_expected_actual"] = per_object
        # The fetched tree must actually contain the bytes, not merely a matching object id. The blob
        # is read out of the scratch object store and re-hashed, so the count below is of artifacts
        # whose bytes arrived over the authenticated connection - not of paths that resolved locally.
        verified_ok = [r for r in per_object if r["disposition"] == "VERIFIED"]
        result["verified_from_fetched_remote"] = len(verified_ok)
        result["verification_population_size"] = len(comparison)
        result["verification_population_source"] = (
            "the independent expected inventory union the required mode/selected-control artifacts")
        result["required_unique_artifacts"] = len(comparison)
        result["verified_unique_artifacts"] = len(verified_ok)
        result["verification_operations"] = len(per_object)
        result["reads_at_the_assigned_boundary"] = True
        result["fetched_remote_is_independent_object_store"] = True
        # An artifact that is present but wrong is a *digest* failure, and saying it is also absent
        # made the digest predicate unobservable: the first reason code was always "absent", so an
        # operator was sent to look for a missing file that was right there. Absence is appended only
        # for genuinely missing artifacts, and the digest mismatch speaks for the rest.
        if missing:
            reasons.append(R_REMOTE_ARTIFACT_MISSING)
            result["remote_missing"] = missing[:40]
        if wrong_size:
            reasons.append(R_REMOTE_ARTIFACT_SIZE)
            result["remote_size_mismatch"] = wrong_size[:20]
        if wrong:
            reasons.append(R_REMOTE_ARTIFACT_DIGEST)
            result["remote_digest_mismatch"] = wrong[:20]
        if missing or wrong or wrong_size or len(verified_ok) != len(comparison):
            return result
    finally:
        discard(scratch)
        try:
            discard(boundary_scratch)  # noqa: F821
        except NameError:
            pass

    if reasons:
        return result

    # --- 6. mode vs certification: a fixture is never a real certification -----------------
    # The verification above is real work, but *what it proves* depends on the authority it ran
    # under. A disposable fixture can legitimately finalize inside its own scope; it can never report
    # real certification, because nothing it verified is a real publication. Deciding this at the
    # top-level result - rather than only inside nested authority metadata - is the point: a consumer
    # reads ``certified``, and that is the field that must not lie.
    mode_of_authority = authority.get("mode")
    if mode_of_authority == "real" and "rehearsal" in (mode, expected_mode):
        # Defensive restatement of the strict-path refusal above, at the one place that decides
        # ``certified``: a rehearsal subject is never a real certification, on any path.
        reasons.append(R_REHEARSAL_NEVER_CERTIFIES)
        result["certified"] = False
        return result
    result["finalized"] = True
    if mode_of_authority == "real" and not historical:
        # The executed mode is read from three authenticated places that three different parties
        # produced - the digest-verified Phase A/summary, the pre-spawn assignment whose bytes were
        # authenticated against the parent's pinned digest, and the caller's independent pin - and
        # all three must say ``authoritative``. The pre-spawn assignment must also carry the owner
        # assignment's approved execution mode and the parent's read-only authorization preflight:
        # those are written before the child exists and cannot be supplied by the run itself.
        result["authoritative_execution_provenance"] = authoritative_execution_provenance(
            phase_a_mode=mode, assigned_mode=assigned_mode, expected_mode=expected_mode,
            assignment=assignment)
        if not result["authoritative_execution_provenance"]["executed_authoritative"]:
            result["certified"] = False
            result["certification_scope"] = "REAL_FIXED_AUTHORITY_NON_AUTHORITATIVE_SUBJECT"
            result["certification_withheld_code"] = R_NON_AUTHORITATIVE_NEVER_CERTIFIES
            result["certification_withheld_reason"] = (
                "the publication was verified against the real fixed authority, but the consumed "
                "records do not establish an authoritative execution under an owner authorization; "
                "host-only, readiness and rehearsal subjects are never a real certification")
            return result
    if mode_of_authority == "real":
        result["certified"] = True
        result["certification_scope"] = "REAL_FIXED_AUTHORITY"
        result["note"] = (
            "every required artifact was hashed out of a tree fetched from the authenticated remote "
            "at the assigned evidence boundary, and the publication authority is the fixed approved "
            "literal; the digests do not come from the producer's local objects")
    elif mode_of_authority == "fixture":
        # Finalized within the fixture, explicitly not certified.
        result["certified"] = False
        result["certification_scope"] = "DISPOSABLE_FIXTURE_ONLY"
        result["real_publication"] = False
        result["certification_withheld_reason"] = (
            "the evidence was verified against a disposable local fixture, which cannot establish real "
            "publication, authoritative execution or a real final certification")
        result["note"] = (
            "fixture scope: the object comparison ran and passed, and nothing here is a certification")
    else:
        # An authority this code does not recognise is not a licence to certify.
        result["certified"] = False
        result["certification_scope"] = "REFUSED_UNRECOGNISED_AUTHORITY"
        result["real_publication"] = False
        result["certification_withheld_reason"] = (
            f"publication authority mode {mode_of_authority!r} is not a recognised certification basis")
    return result


def _phase_b_output_path(run_dir: Path, *, repo: Path, output_path: str,
                         fixture_root: str | None = None) -> Path:
    if os.name != "posix" or not all(hasattr(os, n) for n in ("O_NOFOLLOW", "O_DIRECTORY")):
        raise OSError("exclusive no-follow output requires a POSIX filesystem")
    if fixture_root is not None:
        # The fixture path must be outside the subject and the checkout, inside its private root.
        expected = Path(fixture_root) / "ACTUAL_FINALIZER_RESULT.json"
    else:
        # A7-R5 B1: the assignment is derived from the subject, never taken from the caller. The
        # historical subject keeps its literal path; a new run-bound subject gets its canonical one;
        # anything else has none and is refused here, before any subject is read.
        assigned = assigned_result_rel(run_dir.relative_to(repo).as_posix())
        if assigned is None:
            raise ValueError("no additive output assignment for this real subject")
        expected = repo / assigned
    if not expected.is_absolute() or output_path != str(expected) or expected.resolve() != expected:
        raise ValueError("output is not the canonical assigned additive path")
    if run_dir.resolve() in expected.parents or expected == run_dir.resolve():
        raise ValueError("output escapes the historical-subject boundary")
    if fixture_root is not None and repo.resolve() in expected.parents:
        raise ValueError("fixture output must not dirty the consumer checkout")
    if not expected.parent.is_dir() or expected.is_symlink() or expected.exists():
        raise ValueError("assigned output is occupied, symbolic, or has no prepared parent")
    return expected


def write_phase_b(run_dir: Path, result: dict[str, Any], *, repo: Path,
                  output_path: str, fixture_root: str | None = None) -> Path:
    """Write only the independently assigned new result. Never follow or overwrite a link.

    The caller prepares a private, trusted parent directory. Directory descriptors anchor every
    component of the write; a concurrent privileged writer is outside the cooperating model.
    """
    expected = _phase_b_output_path(run_dir, repo=repo, output_path=output_path, fixture_root=fixture_root)
    raw = (json.dumps(result, indent=2, allow_nan=False) + "\n").encode("utf-8")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open("/", flags)
    try:
        for part in expected.parts[1:-1]:
            new = os.open(part, flags, dir_fd=directory)
            os.close(directory)
            directory = new
        fd = os.open(expected.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=directory)
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(directory)
    return expected
