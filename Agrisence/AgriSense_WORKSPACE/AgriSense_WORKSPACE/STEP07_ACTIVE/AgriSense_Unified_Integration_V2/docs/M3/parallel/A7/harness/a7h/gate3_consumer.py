"""Gate 3 R1 - read-only consumer with fixed authority binding.

One normal entrypoint, no second runner: ``python -m a7h.gate3_consumer --assignment FILE``.
It reads a fixed assignment plus a scoped local object store, derives the expected population from
an *independently assigned* authority, and judges pinned committed objects against it.

The correction this revision carries (R1) is a single idea applied everywhere: **the authority must
not be the same caller-selected document it is meant to validate.** The previous revision took lists
and rows out of the assignment and then checked the assignment against them, so two mutually
consistent caller-controlled lists established "independent" completeness. Now:

* ``authority`` names the release-level expectations (mode, mandatory stages, artifact names,
  recovery pins, event ordering). It is read from the object store at a pinned commit, never from
  the assignment.
* ``subject`` names what is being judged, ``records`` names the pinned documents that carry the
  actual observation, stage and timing records. The assignment supplies *pointers only*.
* Every substantive claim - an observation, a stage outcome, a timestamp, a manifest completeness
  statement - is parsed from committed bytes. A caller row is never evidence.
* Missing required evidence produces FAILED, BLOCKED or NOT_OBSERVED. ``NOT_APPLICABLE`` is used
  only where the fixed authority establishes genuine non-applicability.
* ``qualified_transport_certified`` is false, unconditionally.

The module composes frozen read-only helpers where their contract is sufficient and adds narrow
validation here where it is not. It never invokes a producer, supervisor, finalizer or publisher.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

__all__ = ["Verdict", "consume", "main"]

#: The `a7h` package root this executable was loaded from. The frozen mode authority is read from
#: here, never from the scoped object store: the store supplies committed objects, not code.
CODE_ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------------------------
# reason codes
# --------------------------------------------------------------------------------------------
R_ASSIGNMENT_UNREADABLE = "ASSIGNMENT_UNREADABLE"
R_ASSIGNMENT_INCOMPLETE = "ASSIGNMENT_MISSING_A_REQUIRED_FIELD"
R_ASSIGNMENT_SELF_PIN = "ASSIGNMENT_PINS_ITSELF_OR_ITS_OWN_RESULT"
R_REPO_NOT_A_STORE = "SCOPED_OBJECT_STORE_UNREADABLE"
R_AUTHORITY_UNBOUND = "AUTHORITY_IS_NOT_INDEPENDENTLY_ASSIGNED"
R_AUTHORITY_MISMATCH = "AUTHORITY_DOCUMENT_DOES_NOT_MATCH_ITS_PIN"
R_AUTHORITY_INCOMPLETE = "AUTHORITY_DOCUMENT_IS_INCOMPLETE"
R_AUTHORITY_SUBJECT = "AUTHORITY_DESCRIBES_A_DIFFERENT_SUBJECT"
R_CANDIDATE_IDENTITY = "CANDIDATE_IDENTITY_DOES_NOT_MATCH_THE_ASSIGNMENT"
R_CANDIDATE_NOT_SINGLE_PARENT = "CANDIDATE_IS_NOT_SINGLE_PARENT"
R_BOUNDARY_IDENTITY = "EVIDENCE_BOUNDARY_DOES_NOT_MATCH_THE_ASSIGNMENT"
R_BOUNDARY_NOT_ANCESTOR = "EVIDENCE_BOUNDARY_IS_NOT_AN_ANCESTOR_OF_THE_CANDIDATE"
R_NOT_EVIDENCE_ONLY = "COMMITS_AFTER_THE_CANDIDATE_ARE_NOT_EVIDENCE_ONLY"
R_POPULATION_UNKNOWN = "EXPECTED_POPULATION_IS_NOT_INDEPENDENTLY_ASSIGNED"
R_POPULATION_COMMIT = "POPULATION_COMMIT_IS_NOT_THE_CANDIDATE_OR_THE_BOUNDARY"
R_PATH_NOT_CANONICAL = "POPULATION_ROW_PATH_IS_NOT_CANONICAL"
R_PATH_TRAVERSAL = "POPULATION_ROW_TRAVERSES_OR_IS_ABSOLUTE"
R_MODE_NOT_ORDINARY = "POPULATION_ROW_MODE_IS_NOT_ORDINARY_FILE"
R_MODE_NOT_ASSIGNED = "POPULATION_ROW_MODE_IS_NOT_THE_ASSIGNED_MODE"
R_ROW_DUPLICATE = "POPULATION_ROW_IS_A_DUPLICATE"
R_ROW_UNKNOWN = "POPULATION_ROW_IS_NOT_ASSIGNED_BY_THE_AUTHORITY"
R_ROW_MISSING = "POPULATION_ROW_IS_MISSING_FROM_THE_INVENTORY"
R_SIZE_MISSING = "POPULATION_ROW_LACKS_A_FINALISED_SIZE"
R_SIZE_INVALID = "POPULATION_ROW_SIZE_IS_NOT_A_NON_NEGATIVE_INTEGER"
R_DIGEST_MALFORMED = "POPULATION_ROW_DIGEST_IS_NOT_A_SHA_256"
R_OBJECT_MISSING = "COMMITTED_OBJECT_IS_MISSING"
R_SIZE_MISMATCH = "COMMITTED_OBJECT_SIZE_DOES_NOT_MATCH"
R_DIGEST_MISMATCH = "COMMITTED_OBJECT_DIGEST_DOES_NOT_MATCH"
R_WORKTREE_SUBSTITUTION = "EXPECTED_BYTES_CAME_FROM_A_WORKTREE_NOT_AN_OBJECT"
R_INVENTORY_IDENTITY = "INDEPENDENT_INVENTORY_IDENTITY_DOES_NOT_MATCH"
R_INVENTORY_DIGEST = "INDEPENDENT_INVENTORY_BYTES_DO_NOT_MATCH_THE_PIN"
R_INVENTORY_UNTRUSTED = "INDEPENDENT_INVENTORY_DECLARES_ITSELF_DERIVED_FROM_THE_SUBJECT"
R_INVENTORY_SUBJECT = "INDEPENDENT_INVENTORY_DESCRIBES_A_DIFFERENT_SUBJECT"
R_INVENTORY_IDENTITY_MISSING = "REQUIRED_INVENTORY_SUBJECT_IDENTITY_IS_ABSENT"
R_HISTORY_INTERMEDIATE = "A_PROHIBITED_INTERMEDIATE_COMMIT_CHANGE_IS_PRESENT"
R_HISTORY_INCOMPLETE = "THE_COMPLETE_HISTORY_INTERVAL_IS_NOT_AVAILABLE"
R_HISTORY_CONTAINMENT = "EXECUTABLE_OR_PROTECTED_CONTENT_WAS_NOT_CONSERVED"
R_STORE_NOT_AUTHENTICATED = "THE_SELECTED_STORE_IS_NOT_THE_AUTHENTICATED_HISTORICAL_OBJECT_STORE"
R_INVENTORY_EMPTY = "INDEPENDENT_INVENTORY_STATES_NO_ROWS"
R_INVENTORY_UNPARSABLE = "INDEPENDENT_INVENTORY_IS_NOT_A_STRICT_JSON_OBJECT"
R_NOT_OBSERVED = "TRANSPORT_OR_ADVERSE_CLAIM_HAS_NO_ATTRIBUTABLE_ACTUAL_RECORD"
R_OBSERVATION_UNATTRIBUTED = "OBSERVATION_IS_NOT_ATTRIBUTABLE_TO_THIS_RUN_AND_STAGE"
R_OBSERVATION_WRONG_STAGE = "OBSERVATION_NAMES_A_STAGE_THE_AUTHORITY_DOES_NOT_DEFINE"
R_OBSERVATION_WRONG_DIRECTION = "OBSERVATION_DIRECTION_DISAGREES_WITH_THE_ACTUAL_RECORD"
R_OBSERVATION_WRONG_TRANSPORT = "OBSERVATION_TRANSPORT_IS_NOT_THE_CLAIMED_ONE"
R_OBSERVATION_UNGROUNDED = "OBSERVATION_IS_NOT_IN_THE_INDEPENDENTLY_ASSIGNED_POPULATION"
R_OBSERVATION_DUPLICATE = "OBSERVATION_IDENTITY_IS_RECORDED_TWICE"
R_OBSERVATION_TIME = "OBSERVATION_TIME_IS_NOT_STRICT_UTC"
R_OBSERVATION_TIME_MISSING = "OBSERVATION_CARRIES_NO_TIME"
R_OBSERVATION_TIME_OUTSIDE = "OBSERVATION_FALLS_OUTSIDE_ITS_AUTHORITATIVE_BOUNDARY"
R_OBSERVATION_DIRECTION_CONTRADICTS = "POSITIVE_OBSERVATION_CONTRADICTS_THE_CANONICAL_DIRECTION"
R_ROUTE_MISLABELLED = "CANONICAL_ROUTE_LABEL_OFFERED_AS_AN_ACTUAL_OBSERVATION"
R_ACK_IS_NOT_ADMISSION = "ACKNOWLEDGEMENT_OFFERED_AS_ADMISSION"
R_STRUCTURAL_NO_STREAM = "STRUCTURAL_ROW_HAS_NO_TRANSPORT_TO_OBSERVE"
R_TIME_MALFORMED = "TIMESTAMP_IS_NOT_STRICT_TIMEZONE_AWARE_UTC"
R_TIME_NAIVE = "TIMESTAMP_HAS_NO_UTC_DESIGNATOR"
R_TIME_INVERTED = "INTERVAL_IS_INVERTED"
R_TIME_OUTSIDE = "OBSERVATION_FALLS_OUTSIDE_THE_GLOBAL_INTERVAL"
R_TIME_IDENTITY = "TIMESTAMP_SOURCE_IDENTITY_DOES_NOT_MATCH_THE_ASSIGNMENT"
R_TIME_MISSING_OBSERVATION = "MANDATORY_PER_OBSERVATION_TIME_IS_ABSENT"
R_TIME_MISSING_PUBLICATION = "MANDATORY_PUBLICATION_TIME_IS_ABSENT"
R_TIME_MISSING_EVENT = "MANDATORY_EVENT_TIME_IS_ABSENT_FROM_THE_RECORD"
R_TIME_CAUSAL_ORDER = "CAUSAL_ORDER_CONTRADICTS_ANCESTRY"
R_TIME_CAUSAL_UNSUPPORTED = "CAUSAL_RELATION_IS_UNSUPPORTED_BY_AN_ACTUAL_RECORD"
R_TIME_MIXED_SUBJECT = "TIMESTAMPS_FROM_A_DIFFERENT_RUN_THAN_THE_PINNED_SUBJECT"
R_STAGE_FAILED = "RECORDED_STAGE_OUTCOME_IS_A_FAILURE"
R_STAGE_CONTRADICTION = "STAGE_RECORD_CONTRADICTS_ITSELF"
R_STAGE_DUPLICATE = "STAGE_IDENTITY_IS_RECORDED_TWICE"
R_STAGE_MISSING = "MANDATORY_STAGE_OBSERVATION_IS_ABSENT"
R_STAGE_EMPTY = "STAGE_POPULATION_IS_EMPTY"
R_STAGE_UNATTRIBUTED = "STAGE_RECORD_IS_FOR_A_DIFFERENT_RUN"
R_STAGE_UNATTEMPTED = "MANDATORY_STAGE_WAS_NEVER_ATTEMPTED"
R_STAGE_EXIT_NOT_INTEGER = "STAGE_EXIT_IS_NOT_A_STRICT_INTEGER"
R_STAGE_NOT_RECORDED = "PINNED_STAGE_RECORD_CANNOT_BE_READ"
R_GENERIC_MASKS_STAGE = "RUN_LEVEL_SUCCESS_MASKS_A_FAILED_STAGE"
R_RECOVERY_REFERENCE = "RECOVERY_REFERENCE_DOES_NOT_MATCH_THE_FROZEN_RECORD"
R_RECOVERY_INCOMPLETE = "RECOVERY_PROOF_IS_INCOMPLETE"
R_RECOVERY_EMPTY = "RECOVERY_REFERENCE_STATES_NO_CONTENT"
R_RECOVERY_DISAGREES = "RECOVERY_PROOF_DISAGREES_WITH_THE_PRIMARY_VERIFICATION"
R_REPRODUCTION_DISAGREES = "INDEPENDENT_READER_DISAGREES_WITH_THE_PRIMARY_RESULT"
R_REPRODUCTION_ABSENT = "INDEPENDENT_READER_PRODUCED_NO_RESULT"
R_REPRODUCTION_SOURCE = "INDEPENDENT_READER_DID_NOT_RUN_THE_REVIEWED_SOURCE"
R_PROHIBITED_CERTIFICATION = "QUALIFIED_TRANSPORT_CERTIFICATION_IS_NOT_AVAILABLE_HERE"
R_INTERNAL = "CONSUMER_RAISED_AN_UNEXPECTED_ERROR_AND_REFUSED_TO_REPORT_A_PASS"
R_OUTPUT_OPTION_REFUSED = "STDOUT_ONLY_CONSUMER_REFUSES_AN_OUTPUT_DESTINATION"

PASS = "PASS"
FAILED = "FAILED"
NOT_OBSERVED = "NOT_OBSERVED"
NOT_APPLICABLE = "NOT_APPLICABLE"
BLOCKED = "BLOCKED"

_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_COMMIT_RE = re.compile(r"[0-9a-f]{40}\Z")
_UTC_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?Z\Z")

#: the modes a row may legitimately carry; anything else is not an ordinary file
ORDINARY_MODES = ("100644", "100755")


class Verdict:
    """A deterministic verdict for one predicate."""

    __slots__ = ("predicate", "disposition", "reason", "detail", "coverage")

    def __init__(self, predicate: str, disposition: str, reason: str | None = None,
                 detail: Any = None, coverage: str | None = None):
        self.predicate = predicate
        self.disposition = disposition
        self.reason = reason
        self.detail = detail
        self.coverage = coverage

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"predicate": self.predicate, "disposition": self.disposition,
                               "reason": self.reason}
        if self.coverage is not None:
            out["coverage"] = self.coverage
        if self.detail is not None:
            out["detail"] = self.detail
        return out

    @property
    def failed(self) -> bool:
        return self.disposition == FAILED


# --------------------------------------------------------------------------------------------
# strict primitives
# --------------------------------------------------------------------------------------------
def _git_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update({"GIT_ALLOW_PROTOCOL": "file", "GIT_TERMINAL_PROMPT": "0",
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
                "GIT_NO_REPLACE_OBJECTS": "1"})
    return env


def _run(repo: Path, *args: str, binary: bool = False):
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=600,
                          env=_git_env())
    if proc.returncode != 0:
        return (None if binary else ""), proc.stderr.decode("utf-8", "replace")[:400]
    return (proc.stdout if binary else proc.stdout.decode("utf-8", "replace").strip()), ""


def strict_json(raw: bytes) -> Any:
    """JSON with duplicate keys and non-finite numbers refused, and bools kept distinct."""
    def pairs(values):
        obj = {}
        for k, v in values:
            if k in obj:
                raise ValueError(f"duplicate JSON key: {k}")
            obj[k] = v
        return obj

    def bad(value):
        raise ValueError(f"non-finite JSON value: {value}")

    return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=bad)


def canonical_rel(path: Any) -> bool:
    """A single canonical repository-relative path. `//` is refused, not normalised."""
    if not isinstance(path, str) or not path or "\\" in path or path.startswith("/"):
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in path):
        return False
    if "//" in path or path.endswith("/"):
        return False
    return all(part not in ("", ".", "..") and part == part.strip() for part in path.split("/"))


def parse_utc(value: Any) -> tuple[_dt.datetime | None, str | None]:
    if not isinstance(value, str):
        return None, R_TIME_MALFORMED
    if not value.endswith("Z"):
        return None, R_TIME_NAIVE
    m = _UTC_RE.match(value)
    if not m:
        return None, R_TIME_MALFORMED
    y, mo, d, h, mi, s, frac = m.groups()
    try:
        return _dt.datetime(int(y), int(mo), int(d), int(h), int(mi), int(s),
                            int((frac or "0").ljust(6, "0")), tzinfo=_dt.timezone.utc), None
    except ValueError:
        return None, R_TIME_MALFORMED


def dig(doc: Any, field: str) -> Any:
    """Resolve a dotted field path. A missing step resolves to None, never to a default."""
    cur = doc
    for part in str(field or "").split("."):
        if isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        elif isinstance(cur, Mapping) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def commit_identity(repo: Path, commit: str) -> dict[str, Any]:
    if not isinstance(commit, str) or not _COMMIT_RE.match(commit):
        return {"ok": False, "why": "not a 40-hex commit id"}
    out, err = _run(repo, "show", "-s", "--format=%H%n%T%n%P", commit)
    if not out:
        return {"ok": False, "why": err or "absent"}
    lines = out.splitlines()
    if len(lines) != 3 or lines[0] != commit:
        return {"ok": False, "why": "unexpected rev-parse shape"}
    return {"ok": True, "head": lines[0], "tree": lines[1],
            "parents": [p for p in lines[2].split() if p]}


def committed(repo: Path, commit: str, path: str) -> tuple[bytes | None, str | None, str]:
    """``(bytes, mode, why)`` for ``commit:path``. bytes None means proven absent at that commit."""
    if not isinstance(commit, str) or not _COMMIT_RE.match(commit) or not canonical_rel(path):
        return None, None, "noncanonical identity"
    entry, err = _run(repo, "ls-tree", "-z", commit, "--", path)
    if err:
        return None, None, err
    mode = None
    for record in (entry or "").split("\0"):
        if not record.strip():
            continue
        meta, _, name = record.partition("\t")
        if name == path:
            mode = meta.split()[0]
            break
    if mode is None:
        return None, None, ""
    data, err = _run(repo, "cat-file", "blob", f"{commit}:{path}", binary=True)
    if data is None:
        return None, mode, err or "blob unreadable"
    return data, mode, ""


def is_ancestor(repo: Path, ancestor: str, descendant: str) -> bool:
    if not (_COMMIT_RE.match(ancestor or "") and _COMMIT_RE.match(descendant or "")):
        return False
    proc = subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor",
                           ancestor, descendant], capture_output=True, timeout=600, env=_git_env())
    return proc.returncode == 0



# ============================================================================================
# R2-A: the trusted authority. Resolved from the executable or the invocation boundary, never
# from the assignment. The assignment's `authority` is a claim to be checked against this.
# ============================================================================================
R_TRUSTED_MISSING = "TRUSTED_AUTHORITY_RESOLVED_EMPTY"
R_TRUSTED_MALFORMED = "TRUSTED_AUTHORITY_IS_NOT_A_VALID_PROFILE"
R_TRUSTED_SCOPE = "FIXTURE_AUTHORITY_CANNOT_GOVERN_THE_HISTORICAL_SUBJECT"
R_TRUSTED_REPLACED = "TRUSTED_AUTHORITY_REPLACEMENT_REFUSED"
R_TRUSTED_FIELD = "ASSIGNMENT_CLAIM_DISAGREES_WITH_THE_TRUSTED_AUTHORITY"
R_TRUSTED_PIN = "TRUSTED_AUTHORITY_IS_NOT_THE_REVIEWED_RELEASE"

#: the one immutable historical subject this release is willing to speak about. Data, not a
#: pointer: an assignment cannot add to, remove from or re-point any of it.
TRUSTED_HISTORICAL_AUTHORITY: dict[str, Any] = {
    "profile": "HISTORICAL_A7CP01_REVIEWED",
    "scope": "HISTORICAL_READ_ONLY",
    "run_id": "a7cp01-run.ubSlXhQM",
    "mode": "host-only",
    "candidate_head": "3b73fe2f83ed0e94a993cdeae040e8587eb407a6",
    "candidate_tree": "b54fc46ca2953b62564851bad666cf77390ac303",
    "candidate_parent": "969fde276d6350343a048cd94bbca1a352690440",
    "boundary_head": "205704c31802261fcb21931b60e9e76ad3451465",
    "boundary_tree": "d1ffcc96c3a3c1a762fac677d3ef724e6816a95b",
    "inventory_commit": "cc7b6b5d08eb000f5a7e9ee4e69320836260b407",
    "inventory_tree": "1f79323523d74c94f63ffc62dceca61a03085735",
    "inventory_sha256": "d1afa93bb3d5a7637f10370bf6cb4dc53db4caf9bbfdcd0f169f2ee3094bc07b",
    "evidence_root": ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                      "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7/development/"
                      "r3_authoritative_runner_engineering/bounded_readiness/a7cp01-run.ubSlXhQM/"),
    "required_artifact_names": ["entry_gate.json", "collection.txt", "producer_execution.json",
                                "semantic_verifier.json", "screening.json",
                                "evidence_exclusions.json", "manifest_gate.json",
                                "phase_a_outcome.json", "MANIFEST.sha256", "run_summary.json"],
    "inventory_path": ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                       "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7/development/"
                       "r3_deliverable_gated_source_closure/g02_final_binding_closeout/"
                       "EXPECTED_INVENTORY.json"),
    "accepted_preparation_records": {
        "stages": "phase_a_outcome.json",
        "termination": "external_termination_observation.json",
        "summary": "run_summary.json",
    },
    "mandatory_stages_source": "a7h.r3_finalize.mandatory_stages_for('host-only')",
    "authenticated_acquisition": ("immutable history authenticated read-only from the reviewed "
                                  "remote; the local store is a read-only object view, not an "
                                  "authority"),
    # --- event order: DERIVED READ-ONLY from the frozen records of the subject, not invented ----
    # termination started  <- external_termination_observation.json actual_termination.started_utc
    # summary finished     <- run_summary.json finished_utc
    # reaped/terminated    <- external_termination_observation.json actual_termination.terminated_utc
    # The frozen records label the middle event `run_summary.finished_utc`, not `started_utc`.
    "event_order": [
        {"event": "termination", "record": "termination",
         "field": "actual_termination.started_utc"},
        {"event": "summary", "record": "summary", "field": "finished_utc",
         "after": "termination"},
        {"event": "reap", "record": "termination",
         "field": "actual_termination.terminated_utc", "after": "summary"},
    ],
    # --- recovery reference: the reviewed document states these, so the authority must too -------
    # read read-only from the entry commit's durable_recovery_reference.json
    "recovery_archives": {
        "OpenSSL": "3ece7b957a36cdbbe4dde080d96efe099dc46287bdb586687f277e4f20444c52",
        "mosquitto": "8edc7c2a7e71637795bb697367de08e9d7d00e21f7550adb983859428dafdf42",
    },
    "recovery_dependencies": {
        "python": "3.11.2", "paho-mqtt": "2.1.0", "pytest": "8.3.4",
        "jsonschema": "4.23.0", "rfc8785": "0.1.4",
    },
    # preparation records are accepted as the named documents, never as arbitrary stage names
    "accept_extra_recorded_stages": True,
    "observation_population": [],
    "canonical_routes": {},
    "observation_stages": [],
    "run_level_success_values": ["PASS", "SUCCESS", "CERTIFIED"],
    # commit order is the subject's own fixed topology: the reviewed candidate precedes the
    # evidence boundary, and the boundary precedes the inventory document's commit.
    "commit_order": [
        {"id": "candidate-before-boundary", "earlier": "candidate_head", "later": "boundary_head"},
        {"id": "boundary-before-inventory", "earlier": "boundary_head", "later": "inventory_commit"},
    ],
}


# Authenticated reviewer GETs of GitHub commit/tree/path identities. The owner invocation must
# supply this exact acquisition record separately from the mutable assignment, and the actual
# local bytes are rehashed against these independently retrieved content identities.
_HIST_ROOT = ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
              "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7/")
_HIST_RUN = TRUSTED_HISTORICAL_AUTHORITY["evidence_root"]
_HIST_C = TRUSTED_HISTORICAL_AUTHORITY["candidate_head"]
_HIST_B = TRUSTED_HISTORICAL_AUTHORITY["boundary_head"]
_HIST_I = TRUSTED_HISTORICAL_AUTHORITY["inventory_commit"]
_HIST_ENTRY = "99775ab7b01c4d358cc207a3f11dd6f07a3d66ec"
HISTORICAL_ACQUISITION = {
    "origin": "https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git",
    "reviewer_source": "authenticated GitHub read-only commit, tree and file endpoints",
    "commits": {
        _HIST_C: ["b54fc46ca2953b62564851bad666cf77390ac303", "969fde276d6350343a048cd94bbca1a352690440"],
        _HIST_B: ["d1ffcc96c3a3c1a762fac677d3ef724e6816a95b", _HIST_C],
        _HIST_I: ["1f79323523d74c94f63ffc62dceca61a03085735", _HIST_B],
        _HIST_ENTRY: ["277eca5ab2a1d281afbb7108f8b618605c67211f", "97f7bb0340bd536047764ccb7320f68586b71838"],
    },
    "blobs": {
        "frozen_finalize": [_HIST_C, _HIST_ROOT+"harness/a7h/r3_finalize.py", "bcc64d1ae2159c12de998676489d83c73d3347e9", 113944],
        "frozen_runner": [_HIST_C, _HIST_ROOT+"harness/a7h/r3_runner.py", "2b782492376a35d14f7b23e21a34e524015a5c54", 16638],
        "stages": [_HIST_B, _HIST_RUN+"phase_a_outcome.json", "b090a4f9249f1c3eb8034a68cc35a51fce7931af", 71072],
        "summary": [_HIST_B, _HIST_RUN+"run_summary.json", "b82533c155e78e32f4e0872fe151d08d2acbf111", 40937],
        "termination": [_HIST_B, _HIST_RUN+"external_termination_observation.json", "9d5920c4d6bec0b2903118a5752a35931c36ff47", 13529],
        "observations": [_HIST_B, _HIST_RUN+"boundaries.json", "fe51488c7066f6687ef680d6bfaa4f7768ef205c", 3],
        "producer": [_HIST_B, _HIST_RUN+"producer_execution.json", "b3fde0653edacf192cdf5281295934219a496a23", None],
        "inventory": [_HIST_I, TRUSTED_HISTORICAL_AUTHORITY["inventory_path"], "bae853195825a92d92eefbd2ce1786d87acfdc91", 13013],
        "recovery": [_HIST_ENTRY, _HIST_ROOT+"development/r3_finite_integration_closeout/g05_final_authority/durable_recovery_reference.json", "0a7cd0b1d7143b752bcd06896cf2f691fe4980fd", 2743],
    },
}
# Observed ledger invocation timestamps are not stage completion timestamps. Fixed indexes
# are tied to their stage labels; absent completion/publication/finalization times remain absent.
_HIST_LEDGER_STAGES = ["ENTRY_GATE", "TEST_COLLECTION", "TEST_PRODUCER", "PRODUCER_WRAPPER", "LOGGER",
    "POST_EXECUTION_REPOSITORY_INTEGRITY", "SEMANTIC_VERIFIER", "PROCESS_CLEANUP", "EVIDENCE_COPY",
    "EVIDENCE_SCREENING", "MANIFEST_COMPLETENESS", "COMMITTED_ARTIFACT_VERIFICATION"]
TRUSTED_HISTORICAL_AUTHORITY["event_order"] += [
    {"event": "stage_invoked:"+stage, "record": "summary", "field": f"ledger.outcomes.{i}.invoked_utc",
     "stage_field": f"ledger.outcomes.{i}.stage", "stage_expected": stage,
     "after": "termination", "before": "summary"}
    for i, stage in enumerate(_HIST_LEDGER_STAGES)] + [
    {"event": "producer_started", "record": "producer", "field": "observation.started_utc", "after": "termination"},
    {"event": "producer_finished", "record": "producer", "field": "observation.finished_utc", "after": "producer_started", "before": "summary"},
    {"event": "phase_a_recorded", "record": "stages", "field": "recorded_utc", "after": "termination", "before": "reap"},
]
TRUSTED_HISTORICAL_AUTHORITY["unavailable_event_relationships"] = [
    {"relationship": "mandatory ENCLOSING_PROCESS invocation/completion", "why": "missing historical stage record"},
    {"relationship": "individual stage completion ordering", "why": "invocation times do not establish all completion times"},
    {"relationship": "live transport observation timing", "why": "boundaries.json records an empty population"},
    {"relationship": "evidence publication UTC versus execution", "why": "Git ancestry is established separately; no independently established publication time"},
    {"relationship": "historical finalization UTC versus publication", "why": "no independently established event UTC; later Gate 2 success is not original runner success"},
]

def historical_acquisition_check(repo: Path, profile: Mapping[str, Any], assignment: Mapping[str, Any],
                                 trusted_origin: str) -> Verdict:
    def refuse(why, **detail):
        return Verdict("G3-AUTH-historical-acquisition", BLOCKED, R_STORE_NOT_AUTHENTICATED,
                       {"why": why, **detail})
    if trusted_origin != "the authorized invocation boundary (--trusted-authority)" or profile.get("acquisition_receipt") != HISTORICAL_ACQUISITION:
        return refuse("separately trusted reviewed acquisition receipt absent or different")
    supplied = {k: v for k, v in profile.items() if k not in ("acquisition_receipt", "resolved_from", "mandatory_stages_resolved")}
    if supplied != TRUSTED_HISTORICAL_AUTHORITY:
        return refuse("historical profile differs from fixed reviewed release")
    measured_commits = {}
    for oid, (tree, parent) in HISTORICAL_ACQUISITION["commits"].items():
        raw, err = _run(repo, "cat-file", "commit", oid, binary=True)
        traw, terr = _run(repo, "cat-file", "tree", tree, binary=True)
        if raw is None or traw is None or _object_oid("commit", raw) != oid or _object_oid("tree", traw) != tree:
            return refuse("immutable commit or root tree missing or hash mismatch", commit=oid, error=err or terr)
        ident = commit_identity(repo, oid)
        if not ident.get("ok") or ident["tree"] != tree or ident["parents"] != [parent]:
            return refuse("commit identity differs from authenticated observation", commit=oid)
        measured_commits[oid] = {"tree": tree, "parent": parent, "raw_sha256": sha256_bytes(raw)}
    measured = {}
    for name, (commit, path, oid, size) in HISTORICAL_ACQUISITION["blobs"].items():
        data, mode, why = committed(repo, commit, path)
        if data is None or mode != "100644" or _object_oid("blob", data) != oid or (size is not None and len(data) != size):
            return refuse("pinned historical blob unavailable or different", name=name, path=path, detail=why)
        pin = {"commit": commit, "path": path, "sha256": sha256_bytes(data)}
        measured[name] = {**pin, "blob": oid, "bytes": len(data), "mode": mode}
        if name in ("inventory", "recovery"):
            claim = assignment.get(name)
        elif name in ("stages", "summary", "termination", "observations", "producer"):
            claim = (assignment.get("records") or {}).get(name)
        else:
            continue
        if claim != pin:
            return refuse("historical assignment pointer differs from independently pinned object", name=name)
    if measured["inventory"]["sha256"] != TRUSTED_HISTORICAL_AUTHORITY["inventory_sha256"]:
        return refuse("historical inventory SHA256 disagrees with central pin")
    if assignment.get("population") != {"root": _HIST_RUN, "commit": _HIST_B}:
        return refuse("historical population must be read at the fixed boundary")
    return Verdict("G3-AUTH-historical-acquisition", PASS, detail={"commits": measured_commits, "blobs": measured,
        "scope": "authenticated reviewer remote identities + locally rehashed object equivalence; no assertion of local store provenance from URL text"})


def _object_oid(kind: str, raw: bytes) -> str:
    return hashlib.sha1(f"{kind} {len(raw)}\0".encode()+raw).hexdigest()


#: the fields an assignment may claim but can never select
_TRUSTED_COMPARABLE = (
    ("subject.run_id", ("subject", "run_id"), ("run_id",)),
    ("subject.mode", ("subject", "mode"), ("mode",)),
    ("subject.candidate_head", ("subject", "candidate_head"), ("candidate_head",)),
    ("subject.candidate_tree", ("subject", "candidate_tree"), ("candidate_tree",)),
    ("subject.candidate_parent", ("subject", "candidate_parent"), ("candidate_parent",)),
    ("subject.boundary_head", ("subject", "boundary_head"), ("boundary_head",)),
    ("subject.boundary_tree", ("subject", "boundary_tree"), ("boundary_tree",)),
    ("subject.inventory_commit", ("subject", "inventory_commit"), ("inventory_commit",)),
    ("inventory.commit", ("inventory", "commit"), ("inventory_commit",)),
    ("inventory.path", ("inventory", "path"), ("inventory_path",)),
    ("inventory.sha256", ("inventory", "sha256"), ("inventory_sha256",)),
    ("population.root", ("population", "root"), ("evidence_root",)),
)


def _dotted(doc: Mapping[str, Any], path: Sequence[str]) -> Any:
    cur: Any = doc
    for part in path:
        if not isinstance(cur, Mapping) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _profile_wellformed(profile: Mapping[str, Any]) -> str | None:
    required = ("profile", "scope", "run_id", "mode", "candidate_head", "candidate_tree",
                "candidate_parent", "boundary_head", "boundary_tree", "inventory_commit",
                "inventory_tree", "inventory_sha256", "evidence_root",
                "required_artifact_names", "mandatory_stages_source")
    missing = [k for k in required if profile.get(k) in (None, "", [])]
    if missing:
        return f"missing: {missing}"
    for k in ("candidate_head", "candidate_tree", "candidate_parent", "boundary_head",
              "boundary_tree", "inventory_commit", "inventory_tree"):
        if not (_COMMIT_RE.match(str(profile[k]))):
            return f"{k} is not a 40-hex object id"
    if not _SHA256_RE.match(str(profile["inventory_sha256"])):
        return "inventory_sha256 is not a sha256"
    if not isinstance(profile["required_artifact_names"], list):
        return "required_artifact_names is not a list"
    if not canonical_rel(str(profile["evidence_root"]).rstrip("/")):
        return "evidence_root is not a canonical relative path"
    if profile.get("scope") not in ("HISTORICAL_READ_ONLY", "DETERMINISTIC_FIXTURE"):
        return "scope is not one of the two supported trust scopes"
    return None


def resolve_trusted_authority(trusted_path: Path | None, *, require_profile: str | None = None
                              ) -> tuple[dict[str, Any] | None, str | None]:
    """Resolve the trusted profile. Never consults the assignment.

    ``trusted_path`` is the authorized invocation boundary's own argument. When it is absent the
    only authority that exists is the embedded reviewed historical profile, and it is only
    reachable for the subject it names.
    """
    if trusted_path is None:
        return dict(TRUSTED_HISTORICAL_AUTHORITY), None
    try:
        profile = strict_json(Path(trusted_path).read_bytes())
    except Exception as exc:  # noqa: BLE001
        return None, f"{R_TRUSTED_MALFORMED}: {type(exc).__name__}: {exc}"
    if not isinstance(profile, dict):
        return None, R_TRUSTED_MALFORMED
    problem = _profile_wellformed(profile)
    if problem:
        return None, f"{R_TRUSTED_MALFORMED}: {problem}"
    return profile, None


def bind_trusted_authority(profile: Mapping[str, Any], assignment: Mapping[str, Any],
                           repo: Path) -> dict[str, Any]:
    """Validate the assignment's claims against the trusted profile, then build the authority.

    A disagreement refuses. An assignment cannot contribute a required population, a stage
    population, a boundary, an inventory digest or an accepted preparation record.
    """
    problems: list[dict[str, Any]] = []
    for label, claim_path, trusted_path in _TRUSTED_COMPARABLE:
        claimed = _dotted(assignment, claim_path)
        if claimed is None:
            continue
        if claimed != profile[trusted_path[0]]:
            problems.append({"field": label, "assignment": claimed,
                             "trusted": profile[trusted_path[0]]})

    # the claimed authority document, if present, must BE the trusted release
    claimed_auth = assignment.get("authority") or {}
    if isinstance(claimed_auth, Mapping) and claimed_auth:
        subj = assignment.get("subject") or {}
        if profile.get("scope") == "HISTORICAL_READ_ONLY":
            problems.append({
                "field": "authority",
                "why": "a historical subject may not nominate its own authority document; the "
                       "reviewed profile is the only historical authority",
                "claimed": dict(claimed_auth)})
        # a fixture claim is allowed only when it describes the same governed subject
        claim_subject = claimed_auth.get("governs_run_id")
        if claim_subject is not None and claim_subject != profile.get("run_id"):
            problems.append({"field": "authority.governs_run_id",
                             "assignment": claim_subject, "trusted": profile.get("run_id")})
        # The claim may not widen or narrow the required population. `mandatory_stages_resolved`
        # is filled from the trusted profile *before* this check and never from the claim, so the
        # comparison itself cannot be supplied by the document under test.
        # The claim is a POINTER to a document, so the document itself has to be read and its
        # content compared. A pointer's digest only proves which bytes were read.
        _raw_claim, _mode, _why_claim = committed(repo, str(claimed_auth.get("commit") or ""),
                                                  str(claimed_auth.get("path") or ""))
        if _raw_claim is None:
            problems.append({"field": "authority",
                             "why": "the claimed authority document cannot be read at its own "
                                    "pin, so it cannot be validated",
                             "claimed": dict(claimed_auth)})
        elif sha256_bytes(_raw_claim) != claimed_auth.get("sha256"):
            problems.append({"field": "authority.sha256",
                             "why": "the claimed authority document does not match its own claim"})
        else:
            try:
                _doc_claim = strict_json(_raw_claim)
            except Exception:  # noqa: BLE001
                _doc_claim = None
            if isinstance(_doc_claim, Mapping):
                _claimed_doc_stages = _doc_claim.get("mandatory_stages")
                _trusted_stages = list(profile.get("mandatory_stages_resolved") or [])
                if _claimed_doc_stages is not None and _trusted_stages:
                    if list(_claimed_doc_stages) != _trusted_stages:
                        problems.append({
                            "field": "authority_document.mandatory_stages",
                            "assignment": list(_claimed_doc_stages),
                            "trusted": _trusted_stages,
                            "why": "the claimed authority document states a different mandatory "
                                   "population than the trusted release; a valid commit and "
                                   "digest do not authorize it"})
                for _f in ("run_id", "mode"):
                    _v = _doc_claim.get(_f)
                    if _v is not None and _v != profile.get(_f):
                        problems.append({"field": f"authority_document.{_f}",
                                         "assignment": _v, "trusted": profile.get(_f)})
        if claimed_auth.get("mandatory_stages") is not None:
            claimed_stages = list(claimed_auth.get("mandatory_stages") or [])
            trusted_stages = list(profile.get("mandatory_stages_resolved") or [])
            if not trusted_stages:
                problems.append({"field": "authority.mandatory_stages",
                                 "why": "the trusted population could not be resolved, so no "
                                        "claim can be validated against it"})
            elif claimed_stages != trusted_stages:
                problems.append({"field": "authority.mandatory_stages",
                                 "assignment": claimed_stages, "trusted": trusted_stages})
    if problems:
        return {"ok": False, "reason": R_TRUSTED_REPLACED, "problems": problems}
    return {"ok": True, "reason": None, "problems": []}


def resolve_mandatory_stages(profile: Mapping[str, Any], repo: Path) -> tuple[list[str] | None, str | None]:
    """Derive the mandatory population from the frozen mode authority AS COMMITTED.

    Two rules make this trustworthy rather than convenient:

    * the module is loaded from the bytes committed at the pinned identity, never from a working
      tree, so a local edit cannot change what "mandatory" means and the historical subject is
      judged by the authority that actually governed it;
    * the store supplies objects only. Code is never executed out of the scoped object store.
    """
    declaration = str(profile.get("mandatory_stages_source") or "")
    m = re.match(r"a7h\.r3_finalize\.mandatory_stages_for\('([^']+)'\)\Z", declaration)
    if not m:
        return None, f"unsupported mandatory stage source: {declaration!r}"
    mode = m.group(1)
    if mode != profile.get("mode"):
        return None, "the stage source names a different mode than the profile"

    root = ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
            "AgriSense_Unified_Integration_V2/docs/M3/parallel/A7/harness/a7h/")
    at = str(profile.get("harness_commit") or profile.get("candidate_head") or "")
    sources: dict[str, str] = {}
    for name in ("r3_finalize.py", "r3_runner.py"):
        blob, _mode, why = committed(repo, at, root + name)
        if blob is None:
            return None, (f"the frozen mode authority component {name} is not committed at "
                          f"{at[:12]}: {why or 'absent'}")
        sources[name] = blob

    # materialise exactly the committed bytes into a throwaway package and import from there
    tmp = Path(tempfile.mkdtemp(prefix="g3frozen."))
    pkg = tmp / "a7h"
    pkg.mkdir()
    (pkg / "__init__.py").write_bytes(b"")
    for name, blob in sources.items():
        (pkg / name).write_bytes(blob)
    added = str(tmp) not in sys.path
    if added:
        sys.path.insert(0, str(tmp))
    saved = {k: v for k, v in sys.modules.items() if k == "a7h" or k.startswith("a7h.")}
    for k in saved:
        del sys.modules[k]
    try:
        module = __import__("a7h.r3_finalize", fromlist=["mandatory_stages_for"])
        if Path(module.__file__).resolve() != (pkg / "r3_finalize.py").resolve():
            return None, "the loaded mode authority is not the pinned materialized file"
        stages = [str(x) for x in module.mandatory_stages_for(mode)]
        loaded_runner = sys.modules.get("a7h.r3_runner")
        if loaded_runner is not None and Path(loaded_runner.__file__).resolve() != (pkg / "r3_runner.py").resolve():
            return None, "the loaded runner authority is not the pinned materialized file"
    except Exception as exc:  # noqa: BLE001
        return None, f"the frozen mode authority refused: {type(exc).__name__}: {exc}"
    finally:
        for k in [k for k in sys.modules if k == "a7h" or k.startswith("a7h.")]:
            del sys.modules[k]
        sys.modules.update(saved)
        if added and str(tmp) in sys.path:
            sys.path.remove(str(tmp))
        shutil.rmtree(tmp, ignore_errors=True)
    if not stages:
        return None, "the frozen mode authority states no mandatory stages"
    return stages, None


def build_authority(profile: Mapping[str, Any], repo: Path) -> tuple[dict[str, Any] | None, Verdict]:
    """Compose the expectation document the predicates consume, from the trusted profile."""
    stages, why = resolve_mandatory_stages(profile, repo)
    if stages is None:
        return None, Verdict("G3-AUTH-trusted-authority", FAILED, R_TRUSTED_MALFORMED,
                             {"why": why})
    names = list(profile["required_artifact_names"])
    authority = {
        "run_id": profile["run_id"],
        "mode": profile["mode"],
        "mandatory_stages": stages,
        "required_artifact_names": names,
        "artifact_modes": {n: "100644" for n in names},
        "recovery_archives": dict(profile.get("recovery_archives") or {}),
        "recovery_dependencies": dict(profile.get("recovery_dependencies") or {}),
        "observation_population": list(profile.get("observation_population") or []),
        "canonical_routes": dict(profile.get("canonical_routes") or {}),
        "observation_stages": list(profile.get("observation_stages") or []),
        # the boundary is trusted authority: if it is not carried here the time binding silently
        # degrades to "any strict UTC is fine", which is exactly the acceptance R2-B closes
        "observation_boundary": dict(profile.get("observation_boundary") or {}),
        "evidence_roots": list(profile.get("evidence_roots") or [profile["evidence_root"]]),
        "run_level_success_values": list(profile.get("run_level_success_values")
                                         or ["PASS", "SUCCESS", "CERTIFIED"]),
        "event_order": list(profile.get("event_order") or []),
        "commit_order": list(profile.get("commit_order") or []),
        "unavailable_event_relationships": list(profile.get("unavailable_event_relationships") or []),
        "accept_extra_recorded_stages": bool(profile.get("accept_extra_recorded_stages")),
        "trust": {
            "profile": profile["profile"],
            "scope": profile["scope"],
            "resolved_from": profile.get("resolved_from", "the executable release"),
            "assignment_contributed_any_expectation": False,
            "mandatory_stage_source": profile["mandatory_stages_source"],
        },
    }
    return authority, Verdict("G3-AUTH-trusted-authority", PASS,
                              detail=dict(authority["trust"],
                                          mandatory_stages=stages,
                                          required_artifact_names=names))

# --------------------------------------------------------------------------------------------
# R1: the fixed authority. Read from the object store, never from the assignment's claims.
# --------------------------------------------------------------------------------------------
def committed_population(repo: Path, commit: str, root: str) -> tuple[list[str] | None, str | None]:
    """Every path committed under ``root`` at ``commit``, measured from the object store.

    This is the completeness oracle. It is not a caller list and not a document's own count, so no
    amount of mutually consistent metadata can shrink or extend it.
    """
    if not canonical_rel(root.rstrip("/")):
        return None, R_PATH_NOT_CANONICAL
    out, err = _run(repo, "ls-tree", "-r", "-z", "--name-only", commit, "--", root)
    if err or out is None:
        return None, err or "unreadable"
    paths = [q for q in out.split("\0") if q.strip()]
    if not paths:
        return None, "the boundary commit carries no path under the assigned evidence root"
    return sorted(paths), None


def derive_population(authority: Mapping[str, Any]) -> tuple[list[str] | None, str | None]:
    """The mandatory subset, from the frozen mode authority embedded in the authority document."""
    names = authority.get("required_artifact_names")
    if not isinstance(names, list) or not names:
        return None, R_POPULATION_UNKNOWN
    if not all(isinstance(n, str) and canonical_rel(n) for n in names):
        return None, R_PATH_NOT_CANONICAL
    if len(set(names)) != len(names):
        return None, R_ROW_DUPLICATE
    return sorted(names), None


# --------------------------------------------------------------------------------------------
# R1-D: inventory
# --------------------------------------------------------------------------------------------
def verify_inventory(assignment: Mapping[str, Any], authority: Mapping[str, Any], repo: Path,
                     subject_root: str, stats: dict[str, int]) -> Verdict:
    author = authority
    inv = assignment.get("inventory") or {}
    raw, mode, why = committed(repo, inv.get("commit") or "", inv.get("path") or "")
    if raw is None:
        return Verdict("G3-INV-independent-authority", BLOCKED, R_INVENTORY_IDENTITY,
                       {"why": why or "absent at the pinned commit"})
    measured = sha256_bytes(raw)
    if measured != inv.get("sha256"):
        return Verdict("G3-INV-independent-authority", FAILED, R_INVENTORY_DIGEST,
                       {"pinned": inv.get("sha256"), "measured": measured})
    if mode not in ORDINARY_MODES:
        return Verdict("G3-INV-independent-authority", FAILED, R_MODE_NOT_ORDINARY, {"mode": mode})
    try:
        doc = strict_json(raw)
    except Exception as exc:  # noqa: BLE001
        return Verdict("G3-INV-independent-authority", FAILED, R_INVENTORY_UNPARSABLE,
                       {"why": f"{type(exc).__name__}: {exc}"})
    if not isinstance(doc, dict):
        return Verdict("G3-INV-independent-authority", FAILED, R_INVENTORY_UNPARSABLE,
                       {"why": "not a JSON object"})
    untrusted = [k for k in ("derived_from_the_package_being_judged", "derived_from_fetched_remote")
                 if doc.get(k) is True]
    if untrusted:
        return Verdict("G3-INV-independent-authority", FAILED, R_INVENTORY_UNTRUSTED,
                       {"flags": untrusted})

    # --- relatedness to the subject comes from the TRUSTED profile, not from the claim ----
    subj = {
        "run_id": author.get("run_id"), "candidate_head": author.get("candidate_head"),
        "boundary_head": author.get("boundary_head"), "boundary_tree": author.get("boundary_tree"),
    }
    # --- semantic identity: required fields must be PRESENT and correct --------------------
    REQUIRED_IDENTITY = ("run_id", "execution_candidate", "evidence_boundary")
    absent = [f for f in REQUIRED_IDENTITY if doc.get(f) in (None, "", {})]
    if absent:
        return Verdict("G3-INV-independent-authority", FAILED, R_INVENTORY_IDENTITY_MISSING,
                       {"absent_fields": absent,
                        "why": "a required subject identity is absent; this is refused on absence "
                               "so it cannot be mistaken for a digest mismatch",
                        "digest_of_the_document_was_valid": True})
    problems: list[dict[str, Any]] = []
    if doc.get("run_id") not in (None, subj.get("run_id")):
        problems.append({"field": "run_id", "inventory": doc.get("run_id"),
                         "assigned": subj.get("run_id")})
    if doc.get("execution_candidate") not in (None, subj.get("candidate_head")):
        problems.append({"field": "execution_candidate", "inventory": doc.get("execution_candidate"),
                         "assigned": subj.get("candidate_head")})
    bnd = doc.get("evidence_boundary") or {}
    if not isinstance(bnd, Mapping):
        return Verdict("G3-INV-independent-authority", FAILED, R_INVENTORY_IDENTITY_MISSING,
                       {"absent_fields": ["evidence_boundary (not an object)"]})
    # The reviewed independent inventory names the boundary as {commit, tree}. Accept that name
    # and the `head` alias, but require the identity to be PRESENT: an omitted boundary is the
    # omission this predicate exists to catch, and a blank one is not an identity.
    _bnd_head = bnd.get("commit", bnd.get("head"))
    if _bnd_head in (None, "") or bnd.get("tree") in (None, ""):
        return Verdict("G3-INV-independent-authority", FAILED, R_INVENTORY_IDENTITY_MISSING,
                       {"absent_fields": ["evidence_boundary.head/tree"]})
    if isinstance(bnd, Mapping):
        if _bnd_head != subj.get("boundary_head"):
            problems.append({"field": "evidence_boundary.commit",
                             "inventory": _bnd_head,
                             "assigned": subj.get("boundary_head")})
        if bnd.get("tree") not in (None, subj.get("boundary_tree")):
            problems.append({"field": "evidence_boundary.tree",
                             "inventory": bnd.get("tree"),
                             "assigned": subj.get("boundary_tree")})
    if problems:
        return Verdict("G3-INV-independent-authority", FAILED, R_INVENTORY_SUBJECT,
                       {"problems": problems})

    rows = doc.get("artifacts")
    if rows is None:
        rows = doc.get("rows")
    if not isinstance(rows, list):
        return Verdict("G3-INV-independent-authority", FAILED, R_INVENTORY_UNPARSABLE,
                       {"why": "no artifacts list"})
    if not rows:
        return Verdict("G3-INV-independent-authority", FAILED, R_INVENTORY_EMPTY,
                       {"why": "a correctly hashed inventory that states no rows is not an "
                               "expectation; zero rows cannot describe a non-empty subject"})

    required, why_pop = derive_population(authority)
    if required is None:
        return Verdict("G3-INV-set-equality", FAILED, why_pop)

    assigned_modes = authority.get("artifact_modes") or {}
    seen: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for row in rows:
        stats["rows_examined"] += 1
        if not isinstance(row, Mapping):
            return Verdict("G3-INV-row-wellformedness", FAILED, R_INVENTORY_UNPARSABLE,
                           {"why": f"row is not an object: {row!r}"[:160]})
        path = row.get("repo_relative_path") or row.get("path")
        if not isinstance(path, str) or not path:
            return Verdict("G3-INV-row-wellformedness", FAILED, R_INVENTORY_UNPARSABLE,
                           {"why": "row with no path"})
        if path.startswith("/") or ".." in path.split("/"):
            return Verdict("G3-INV-row-wellformedness", FAILED, R_PATH_TRAVERSAL, {"path": path})
        if not canonical_rel(path):
            return Verdict("G3-INV-row-wellformedness", FAILED, R_PATH_NOT_CANONICAL,
                           {"path": path})
        if path in seen:
            # refused BEFORE any dedup could hide it
            return Verdict("G3-INV-row-wellformedness", FAILED, R_ROW_DUPLICATE, {"path": path})
        size = row.get("byte_size", row.get("bytes"))
        if size is None:
            return Verdict("G3-INV-row-wellformedness", FAILED, R_SIZE_MISSING, {"path": path})
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            return Verdict("G3-INV-row-wellformedness", FAILED, R_SIZE_INVALID,
                           {"path": path, "size": repr(size)})
        digest = row.get("sha256")
        if not isinstance(digest, str) or not _SHA256_RE.match(digest):
            return Verdict("G3-INV-row-wellformedness", FAILED, R_DIGEST_MALFORMED,
                           {"path": path})
        row_mode = row.get("mode", "100644")
        if row_mode not in ORDINARY_MODES:
            return Verdict("G3-INV-row-wellformedness", FAILED, R_MODE_NOT_ORDINARY,
                           {"path": path, "mode": row_mode})
        want_mode = assigned_modes.get(path.rsplit("/", 1)[-1])
        if want_mode is not None and row_mode != want_mode:
            return Verdict("G3-INV-row-wellformedness", FAILED, R_MODE_NOT_ASSIGNED,
                           {"path": path, "assigned": want_mode, "row": row_mode})
        seen[path] = {"path": path, "byte_size": size, "sha256": digest, "mode": row_mode}
        order.append(path)

    # --- completeness is measured from the committed tree, not from any list --------------
    measured, why_tree = committed_population(repo, subj.get("boundary_head") or "", subject_root)
    if measured is None:
        return Verdict("G3-INV-set-equality", BLOCKED, R_POPULATION_UNKNOWN, {"why": why_tree})
    missing = [p for p in required if subject_root + p not in seen]
    if missing:
        return Verdict("G3-INV-set-equality", FAILED, R_ROW_MISSING,
                       {"missing_required": missing,
                        "required_from_the_frozen_mode": len(required)})
    unstated = [p for p in measured if p not in seen]
    if unstated:
        return Verdict("G3-INV-set-equality", FAILED, R_ROW_MISSING,
                       {"omitted_rows": unstated[:40], "committed_under_the_root": len(measured),
                        "stated": len(seen),
                        "why": "the inventory omits rows that exist at the boundary commit"})
    unknown = [p for p in order if p not in measured]
    if unknown:
        return Verdict("G3-INV-set-equality", FAILED, R_ROW_UNKNOWN,
                       {"unknown": unknown[:40], "committed_under_the_root": len(measured),
                        "why": "the inventory rows a path the boundary commit does not carry"})
    declared = doc.get("artifact_count")
    if declared is not None:
        if isinstance(declared, bool) or not isinstance(declared, int):
            return Verdict("G3-INV-set-equality", FAILED, R_INVENTORY_UNPARSABLE,
                           {"artifact_count": repr(declared)})
        if declared != len(seen):
            return Verdict("G3-INV-set-equality", FAILED, R_ROW_MISSING,
                           {"declared_count": declared, "stated": len(seen)})

    # --- measure every committed object ---------------------------------------------------
    read_at = (assignment.get("population") or {}).get("commit") or subj.get("candidate_head")
    allowed = {subj.get("candidate_head"), subj.get("boundary_head")}
    if read_at not in allowed:
        return Verdict("G3-INV-committed-objects", FAILED, R_POPULATION_COMMIT, {"read_at": read_at})
    for path in measured:
        row = seen[path]
        stats["presence_checks"] += 1
        data, mode, why2 = committed(repo, read_at, path)
        if data is None:
            if why2:
                return Verdict("G3-INV-committed-objects", BLOCKED, R_OBJECT_MISSING,
                               {"path": path, "why": why2})
            return Verdict("G3-INV-committed-objects", FAILED, R_OBJECT_MISSING,
                           {"path": path, "proven": "absent at the assigned commit"})
        if mode not in ORDINARY_MODES:
            return Verdict("G3-INV-committed-objects", FAILED, R_MODE_NOT_ORDINARY,
                           {"path": path, "mode": mode})
        if mode != row["mode"]:
            return Verdict("G3-INV-committed-objects", FAILED, R_MODE_NOT_ASSIGNED,
                           {"path": path, "inventory": row["mode"], "committed": mode})
        stats["size_checks"] += 1
        if len(data) != row["byte_size"]:
            return Verdict("G3-INV-committed-objects", FAILED, R_SIZE_MISMATCH,
                           {"path": path, "assigned": row["byte_size"], "measured": len(data)})
        stats["digest_checks"] += 1
        got = sha256_bytes(data)
        if got != row["sha256"]:
            return Verdict("G3-INV-committed-objects", FAILED, R_DIGEST_MISMATCH,
                           {"path": path, "assigned": row["sha256"], "measured": got})
        stats["objects_verified"] += 1
    return Verdict("G3-INV-exact-committed-population", PASS,
                   detail={"rows": len(measured), "required_rows": len(required),
                           "read_at": read_at,
                           "completeness_oracle": "the committed tree under the assigned root",
                           "operations": dict(stats)})


# --------------------------------------------------------------------------------------------
# R1-C: stages, from the pinned record and the AUTHORITY's population
# --------------------------------------------------------------------------------------------
def stage_records_from(doc: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    """The stage outcomes a pinned record actually carries."""
    for key in ("mandatory_stage_outcomes", "stage_outcomes", "stages"):
        value = doc.get(key)
        if isinstance(value, Mapping):
            return {str(k): v for k, v in value.items() if isinstance(v, Mapping)}
    return {}


def judge_history(repo: Path, authority: Mapping[str, Any], subject: Mapping[str, Any],
                  profile: Mapping[str, Any]) -> Verdict:
    """Complete candidate-to-boundary-to-inventory interval, transition by transition.

    A net diff is not evidence. An intermediate commit could add a prohibited change and a later
    commit restore it, leaving a diff that looks evidence-only. This walks every commit in the
    interval and judges each transition on its own.
    """
    candidate = profile.get("candidate_head")
    boundary = profile.get("boundary_head")
    inventory = profile.get("inventory_commit")
    for label, oid in (("candidate", candidate), ("boundary", boundary),
                       ("inventory_commit", inventory)):
        if not (_COMMIT_RE.match(str(oid or ""))):
            return Verdict("G3-HIST-complete-interval", BLOCKED, R_HISTORY_INCOMPLETE,
                           {"why": f"the trusted profile does not pin {label}"})
    if not is_ancestor(repo, candidate, boundary):
        return Verdict("G3-HIST-complete-interval", FAILED, R_BOUNDARY_NOT_ANCESTOR,
                       {"candidate": candidate, "boundary": boundary})
    if not is_ancestor(repo, boundary, inventory):
        return Verdict("G3-HIST-complete-interval", FAILED, R_BOUNDARY_NOT_ANCESTOR,
                       {"boundary": boundary, "inventory_commit": inventory})

    revs, err = _run(repo, "rev-list", "--reverse", "--topo-order",
                     f"{candidate}..{inventory}")
    if err:
        return Verdict("G3-HIST-complete-interval", BLOCKED, R_HISTORY_INCOMPLETE,
                       {"why": err, "interval": f"{candidate}..{inventory}"})
    commits = [c for c in revs.splitlines() if c.strip()]
    if not commits:
        return Verdict("G3-HIST-complete-interval", FAILED, R_HISTORY_INCOMPLETE,
                       {"why": "the interval carries no commit, so there is nothing to verify"})

    allowed_prefixes = tuple(authority.get("evidence_roots")
                             or [profile.get("evidence_root")])
    evidence_allowed = tuple(profile.get("evidence_only_roots") or allowed_prefixes)
    exact_evidence = {profile["inventory_path"]} if profile.get("inventory_path") else set()
    def allowed(path):
        return canonical_rel(path) and (path in exact_evidence or any(
            path.startswith(prefix.rstrip("/") + "/") for prefix in evidence_allowed if prefix))
    steps: list[dict[str, Any]] = []
    for commit in commits:
        parents, _ = _run(repo, "rev-list", "--parents", "-n1", commit)
        fields = parents.split()
        if len(fields) != 2 or fields[0] != commit:
            steps.append({"commit": commit, "disposition": FAILED,
                          "reason": R_HISTORY_INCOMPLETE, "why": "bounded linear interval requires exactly one parent"})
            continue
        parent = fields[1]
        changed, derr = _run(repo, "diff-tree", "-r", "--no-commit-id", "--no-renames", "--raw", "-z",
                             parent, commit, binary=True)
        if derr:
            steps.append({"commit": commit, "disposition": BLOCKED,
                          "reason": R_HISTORY_INCOMPLETE, "why": derr})
            continue
        # --raw -z emits metadata/path pairs with full path spelling (no quoting or renames).
        tokens = changed.rstrip(b"\0").split(b"\0") if changed else []
        rows = []
        offenders = []
        if len(tokens) % 2:
            return Verdict("G3-HIST-complete-interval", BLOCKED, R_HISTORY_INCOMPLETE,
                           {"why": "malformed raw diff", "commit": commit})
        for i in range(0, len(tokens), 2):
            fields = tokens[i].decode("ascii").split()
            path = tokens[i+1].decode("utf-8", "strict")
            if len(fields) != 5:
                return Verdict("G3-HIST-complete-interval", BLOCKED, R_HISTORY_INCOMPLETE,
                               {"why": "malformed raw transition", "commit": commit})
            old_mode, new_mode, old_oid, new_oid, status = fields
            rows.append((status, path))
            if not allowed(path) or old_mode.lstrip(":") not in ("000000", "100644") or new_mode not in ("000000", "100644"):
                offenders.append({"status": status, "path": path, "old_mode": old_mode,
                                  "new_mode": new_mode, "why": "outside authorized regular evidence changes"})
        if offenders:
            steps.append({"commit": commit, "parent": parent, "disposition": FAILED,
                          "reason": R_HISTORY_INTERMEDIATE, "offenders": offenders,
                          "changed_paths": len(rows)})
        else:
            steps.append({"commit": commit, "parent": parent, "disposition": PASS,
                          "changed_paths": len(rows)})

    # containment: no executable content may change anywhere in the interval
    exe, eerr = _run(repo, "diff", "--no-renames", "--name-only", "-z", candidate, inventory, binary=True)
    if eerr:
        return Verdict("G3-HIST-complete-interval", BLOCKED, R_HISTORY_INCOMPLETE, {"why": eerr})
    net_paths = [p.decode("utf-8", "strict") for p in exe.split(b"\0") if p]
    protected = [p for p in net_paths if not allowed(p)]

    bad = [s for s in steps if s["disposition"] == FAILED]
    unk = [s for s in steps if s["disposition"] == BLOCKED]
    net = len(net_paths)
    if bad:
        return Verdict("G3-HIST-complete-interval", FAILED, bad[0]["reason"],
                       {"first_violation": bad[0], "commits_inspected": len(steps),
                        "net_diff_paths": net,
                        "net_diff_alone_would_have_passed": not protected,
                        "why": "the net diff cannot conceal an intermediate violation, and here it "
                               "was concealing one"})
    if unk:
        return Verdict("G3-HIST-complete-interval", BLOCKED, R_HISTORY_INCOMPLETE,
                       {"unavailable": unk[0], "commits_inspected": len(steps)})
    if protected:
        return Verdict("G3-HIST-complete-interval", FAILED, R_HISTORY_CONTAINMENT,
                       {"protected_paths": protected[:20]})
    return Verdict("G3-HIST-complete-interval", PASS,
                   detail={"commits_inspected": len(steps), "net_diff_paths": net,
                           "transitions": steps,
                           "net_diff_used_as_evidence": False,
                           "evidence_roots": list(evidence_allowed), "exact_evidence_paths": sorted(exact_evidence),
                           "interval": [candidate, boundary, inventory]})


def judge_stages(authority: Mapping[str, Any], record: Mapping[str, Any] | None,
                 subject: Mapping[str, Any], record_why: str) -> dict[str, Any]:
    """Stage population and stage outcomes, judged separately so neither masks the other.

    ``population`` answers "did every mandatory stage run".  ``outcomes`` answers "did each stage
    that ran record a coherent result".  A missing mandatory stage does not excuse a recorded
    failure elsewhere, and a clean population does not excuse a coerced exit code.
    """
    if record is None:
        return {"population": {"disposition": BLOCKED, "reason": R_STAGE_NOT_RECORDED,
                               "why": record_why or "the pinned stage record is unavailable"},
                "outcomes": {"disposition": BLOCKED, "reason": R_STAGE_NOT_RECORDED}}
    mandatory = [str(s) for s in (authority.get("mandatory_stages") or [])]
    if not mandatory:
        return {"population": {"disposition": FAILED, "reason": R_STAGE_EMPTY,
                               "why": "the authority states no mandatory population"},
                "outcomes": {"disposition": FAILED, "reason": R_STAGE_EMPTY}}
    recorded = stage_records_from(record)
    if not recorded:
        return {"population": {"disposition": FAILED, "reason": R_STAGE_EMPTY,
                               "why": "the pinned record states no stage outcomes"},
                "outcomes": {"disposition": FAILED, "reason": R_STAGE_EMPTY}}
    run_id = subject.get("run_id")
    if record.get("run_id") not in (None, run_id):
        return {"population": {"disposition": FAILED, "reason": R_STAGE_UNATTRIBUTED,
                               "record_run": record.get("run_id"), "assigned": run_id},
                "outcomes": {"disposition": FAILED, "reason": R_STAGE_UNATTRIBUTED}}

    out: dict[str, dict[str, Any]] = {}
    for sid, raw in recorded.items():
        attempted = raw.get("attempted")
        ok = raw.get("ok")
        code = raw.get("exit", raw.get("exit_code"))
        if not isinstance(attempted, bool) or not isinstance(ok, bool):
            return {"population": {"disposition": FAILED, "reason": R_STAGE_CONTRADICTION,
                                   "stage": sid, "why": "attempted/ok must be booleans"},
                    "outcomes": {"disposition": FAILED, "reason": R_STAGE_CONTRADICTION,
                                 "stage": sid}}
        if code is not None and (isinstance(code, bool) or not isinstance(code, int)):
            # `False` is not zero. A bool exit is a type error, not a success.
            return {"population": {"disposition": FAILED, "reason": R_STAGE_EXIT_NOT_INTEGER,
                                   "stage": sid, "exit": repr(code)},
                    "outcomes": {"disposition": FAILED, "reason": R_STAGE_EXIT_NOT_INTEGER,
                                 "stage": sid, "exit": repr(code)}}
        if attempted and ok and code not in (0, None):
            return {"population": {"disposition": FAILED, "reason": R_STAGE_CONTRADICTION,
                                   "stage": sid, "why": f"ok=true beside exit={code}"},
                    "outcomes": {"disposition": FAILED, "reason": R_STAGE_CONTRADICTION,
                                 "stage": sid}}
        if attempted and not ok and code == 0:
            return {"population": {"disposition": FAILED, "reason": R_STAGE_CONTRADICTION,
                                   "stage": sid, "why": "ok=false beside exit=0"},
                    "outcomes": {"disposition": FAILED, "reason": R_STAGE_CONTRADICTION,
                                 "stage": sid}}
        if not attempted and ok:
            return {"population": {"disposition": FAILED, "reason": R_STAGE_CONTRADICTION,
                                   "stage": sid, "why": "ok=true without having been attempted"},
                    "outcomes": {"disposition": FAILED, "reason": R_STAGE_CONTRADICTION,
                                 "stage": sid}}
        out[sid] = {"stage": sid, "attempted": attempted, "ok": ok, "exit": code,
                    "reason": raw.get("reason"),
                    "causes": [{"kind": k} for k in
                               str(raw.get("reason") or "").split(",") if k] if raw.get("reason")
                    else []}

    # ---- population: did every mandatory stage actually run? -------------------------
    missing = [s for s in mandatory if s not in out]
    unattempted = [s for s in mandatory if s in out and not out[s]["attempted"]]
    if missing or unattempted:
        reason = R_STAGE_MISSING if missing else R_STAGE_UNATTEMPTED
        population = {"disposition": FAILED, "reason": reason, "missing": missing,
                      "never_attempted": unattempted,
                      "mandatory": mandatory,
                      "recorded_but_not_mandatory": sorted(set(out) - set(mandatory)),
                      "why": "a stage that never ran did not 'not apply'; it did not happen"}
    else:
        population = {"disposition": PASS, "reason": None, "mandatory": mandatory,
                      "recorded": len(out)}

    # ---- outcomes: for the stages that ran, is the record coherent? ------------------
    failed = [s for s in out if out[s]["attempted"] and not out[s]["ok"]]
    if failed:
        primary = sorted(failed)[0]
        order = {"ARTIFACT_EXCLUDED_BY_IGNORE_RULE": 0, "ARITFACT_ABSENT": 0, "size": 1,
                 "digest": 2}
        causes = sorted(out[primary]["causes"], key=lambda c: order.get(c["kind"], 9))
        outcomes = {"disposition": FAILED, "reason": R_STAGE_FAILED, "primary_stage": primary,
                    "primary_cause": causes[0] if causes else None,
                    "subsidiary_causes": causes[1:], "failed_stages": failed,
                    "failed_outside_the_mandatory_population":
                        sorted(set(failed) - set(mandatory)),
                    "all_stages_recorded_and_evaluated": True,
                    "run_level_used_as_stage_evidence": False}
    else:
        outcomes = {"disposition": PASS, "reason": None,
                    "failed_stages": [],
                    "all_stages_recorded_and_evaluated": True,
                    "run_level_used_as_stage_evidence": False}
    return {"population": population, "outcomes": outcomes}


def judge_masking(record: Mapping[str, Any] | None, stages: Mapping[str, Any],
                  authority: Mapping[str, Any]) -> dict[str, Any]:
    run_level = (record or {}).get("outcome")
    success = set(authority.get("run_level_success_values") or ["PASS", "SUCCESS", "CERTIFIED"])
    if run_level in success and stages.get("disposition") == FAILED:
        return {"disposition": FAILED, "reason": R_GENERIC_MASKS_STAGE,
                "run_level": run_level, "stage_disposition": stages.get("disposition")}
    return {"disposition": PASS, "reason": None, "run_level": run_level}


# --------------------------------------------------------------------------------------------
# R1-A: observations, parsed from committed records
# --------------------------------------------------------------------------------------------
def judge_observations(assignment: Mapping[str, Any], authority: Mapping[str, Any], repo: Path,
                       subject: Mapping[str, Any]) -> dict[str, Any]:
    """Every route claim needs an actual committed record, attributable and in the assigned set.

    The canonical direction is the *expectation*. The observed direction is read from the record.
    A caller row cannot supply either, and the assignment's observation list is a pointer to a
    committed document, not a list of observations.
    """
    pointer = assignment.get("records", {}).get("observations")
    expected_pop = {str(r) for r in (authority.get("observation_population") or [])}
    canonical = authority.get("canonical_routes") or {}
    if not pointer:
        return {"disposition": NOT_OBSERVED, "reason": R_NOT_OBSERVED, "live_observations": 0,
                "why": "the assignment pins no observation record for this subject",
                "required_population": sorted(expected_pop)}

    raw, mode, why = committed(repo, pointer.get("commit") or "", pointer.get("path") or "")
    if raw is None:
        return {"disposition": BLOCKED, "reason": R_NOT_OBSERVED, "why": why or "absent"}
    if sha256_bytes(raw) != pointer.get("sha256"):
        return {"disposition": FAILED, "reason": R_AUTHORITY_MISMATCH,
                "why": "the observation record does not match its pin"}
    try:
        doc = strict_json(raw)
    except Exception as exc:  # noqa: BLE001
        return {"disposition": FAILED, "reason": R_AUTHORITY_MISMATCH,
                "why": f"{type(exc).__name__}: {exc}"}
    rows = doc.get("observations") if isinstance(doc, dict) else None
    if rows is None and isinstance(doc, list):
        rows = doc
    if not isinstance(rows, list):
        return {"disposition": FAILED, "reason": R_AUTHORITY_MISMATCH,
                "why": "the observation document carries no list"}

    if not rows and not expected_pop:
        return {"disposition": NOT_OBSERVED, "reason": R_NOT_OBSERVED,
                "live_observations": 0, "fixture_observation_count": 0,
                "qualified_live_observation_count": 0, "source": dict(pointer),
                "why": "the pinned observation document records an empty population"}

    # ---- R2-B: identity is unique, time is strict, direction must not contradict ----------
    boundary = authority.get("observation_boundary") or {}
    run_start, run_end = boundary.get("start_utc"), boundary.get("end_utc")
    # an observation cannot be called bound to a run when the trusted authority states no window
    if not (run_start and run_end):
        return {"disposition": BLOCKED, "reason": R_AUTHORITY_MISMATCH,
                "why": "the trusted authority states no authoritative observation window, so no "
                       "observation time can be called bound to its run boundary",
                "authoritative_boundary": boundary}
    # 1. identity is judged over the WHOLE population first, so a duplicate is never masked by an
    #    unrelated content defect in an earlier row and never silently merged by a set conversion.
    _ids = [row.get("record_id") for row in rows if isinstance(row, Mapping)]
    _declared = [i for i in _ids if isinstance(i, str)]
    _first_dup = next((i for i in _declared if _declared.count(i) > 1), None)
    if _first_dup is not None:
        return {"disposition": FAILED, "reason": R_OBSERVATION_DUPLICATE,
                "record_id": _first_dup, "rows_stated": len(rows),
                "unique_after_dedup": len(set(_declared)),
                "why": "two observation records claim the same identity; a set would have "
                       "silently merged them and hidden the defect, and the duplication is judged "
                       "over the whole population before any row content is considered"}
    seen_ids: set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        rid = row.get("record_id")
        if isinstance(rid, str) and rid in seen_ids:
            return {"disposition": FAILED, "reason": R_OBSERVATION_DUPLICATE,
                    "record_id": rid, "rows_stated": len(rows), "unique_after_dedup": len(seen_ids),
                    "why": "two observation records claim the same identity; a set would have "
                           "silently merged them and inflated nothing while hiding the defect"}
        if isinstance(rid, str):
            seen_ids.add(rid)
        if row.get("evidence_kind") in ("STRUCTURAL_NO_STREAM", "CANONICAL_ROUTE_LABEL",
                                        "PUBACK"):
            continue        # later predicates own these; they carry no observation time
        # 2. strict actual timestamp
        raw_time = row.get("observed_utc")
        if raw_time is None:
            return {"disposition": FAILED, "reason": R_OBSERVATION_TIME_MISSING,
                    "record_id": rid,
                    "why": "an actual observation must carry the time it was observed"}
        at, err = parse_utc(raw_time)
        if err:
            return {"disposition": FAILED, "reason": R_OBSERVATION_TIME, "record_id": rid,
                    "value": raw_time, "why": err}
        # 3. bind the time to its authoritative run/stage boundary
        if run_start or run_end:
            lo, _ = parse_utc(run_start) if run_start else (None, None)
            hi, _ = parse_utc(run_end) if run_end else (None, None)
            if (lo and at < lo) or (hi and at > hi):
                return {"disposition": FAILED, "reason": R_OBSERVATION_TIME_OUTSIDE,
                        "record_id": rid, "observed_utc": raw_time,
                        "authoritative_start_utc": run_start,
                        "authoritative_end_utc": run_end,
                        "why": "the observation claims a time outside the run it is attributed to"}
        # 4. a positive, non-adverse observation must not contradict the canonical direction
        if not row.get("adverse"):
            canonical_dir = (authority.get("canonical_routes") or {}).get(row.get("route"))
            observed_dir = row.get("observed_direction")
            if canonical_dir and observed_dir and observed_dir != canonical_dir:
                return {"disposition": FAILED, "reason": R_OBSERVATION_DIRECTION_CONTRADICTS,
                        "record_id": rid, "route": row.get("route"),
                        "observed_direction": observed_dir,
                        "canonical_direction": canonical_dir,
                        "why": "a positive observation cannot establish a direction the canonical "
                               "contract does not allow; if the mismatch is genuine it is adverse "
                               "evidence and must be recorded as such"}

    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, Mapping):
            return {"disposition": FAILED, "reason": R_OBSERVATION_UNATTRIBUTED,
                    "why": f"observation is not an object: {row!r}"[:160]}
        rid = row.get("record_id")
        if rid not in expected_pop:
            return {"disposition": FAILED, "reason": R_OBSERVATION_UNGROUNDED,
                    "record_id": rid, "assigned_population": sorted(expected_pop)}
        if row.get("run_id") != subject.get("run_id"):
            return {"disposition": FAILED, "reason": R_OBSERVATION_UNATTRIBUTED,
                    "record_id": rid, "run": row.get("run_id")}
        stage = row.get("stage")
        if stage not in set(authority.get("mandatory_stages") or []) | \
                set(authority.get("observation_stages") or []):
            return {"disposition": FAILED, "reason": R_OBSERVATION_WRONG_STAGE,
                    "record_id": rid, "stage": stage}
        kind = row.get("evidence_kind")
        if kind == "STRUCTURAL_NO_STREAM":
            out.append({"record_id": rid, "status": NOT_APPLICABLE,
                        "reason": R_STRUCTURAL_NO_STREAM})
            continue
        if kind == "CANONICAL_ROUTE_LABEL":
            return {"disposition": FAILED, "reason": R_ROUTE_MISLABELLED, "record_id": rid,
                    "why": "the canonical map states what a route should be; it observed nothing"}
        if kind == "PUBACK":
            return {"disposition": FAILED, "reason": R_ACK_IS_NOT_ADMISSION, "record_id": rid,
                    "why": f"PUBACK {row.get('puback_code')} is an acknowledgement, not admission"}
        transported = row.get("observed_transport")
        direction = row.get("observed_direction")
        if not transported or not direction:
            return {"disposition": FAILED, "reason": R_OBSERVATION_UNATTRIBUTED,
                    "record_id": rid, "why": "no observed transport or no observed direction"}
        expect_dir = canonical.get(row.get("route"))
        if row.get("claimed_direction") and row["claimed_direction"] != direction:
            return {"disposition": FAILED, "reason": R_OBSERVATION_WRONG_DIRECTION,
                    "record_id": rid, "claimed": row["claimed_direction"], "observed": direction}
        if row.get("claimed_transport") and row["claimed_transport"] != transported:
            return {"disposition": FAILED, "reason": R_OBSERVATION_WRONG_TRANSPORT,
                    "record_id": rid, "claimed": row["claimed_transport"], "observed": transported}
        if row.get("adverse") and not row.get("adverse_reason"):
            return {"disposition": FAILED, "reason": R_NOT_OBSERVED, "record_id": rid,
                    "why": "an adverse observation must name its cause"}
        out.append({"record_id": rid, "stage": stage, "status": PASS,
                    "observed_transport": transported, "observed_direction": direction,
                    "canonical_direction": expect_dir,
                    "direction_matches_the_canonical_contract": (expect_dir in (None, direction)),
                    "adverse": bool(row.get("adverse")),
                    "adverse_reason": row.get("adverse_reason"),
                    "observed_utc": row.get("observed_utc")})
    observed = [r for r in out if r["status"] == PASS]
    covered = {r["record_id"] for r in out}
    uncovered = sorted(expected_pop - covered)
    if uncovered:
        return {"disposition": NOT_OBSERVED, "reason": R_NOT_OBSERVED, "rows": out,
                "uncovered": uncovered, "live_observations": len(observed),
                "why": "the assigned observation population is not fully covered by records"}
    if not observed:
        return {"disposition": NOT_OBSERVED, "reason": R_NOT_OBSERVED, "rows": out,
                "live_observations": 0,
                "why": "the subject recorded no transport observation"}
    return {"disposition": PASS, "reason": None, "rows": out,
            "live_observations": len(observed),
            "fixture_observation_count": len(observed),
            "qualified_live_observation_count": 0,
            "canonical_used_as_observation": False}


# --------------------------------------------------------------------------------------------
# R1-B: time and causal order, bound to actual records
# --------------------------------------------------------------------------------------------
def judge_time(assignment: Mapping[str, Any], authority: Mapping[str, Any],
               records: Mapping[str, Any], subject: Mapping[str, Any]) -> dict[str, Any]:
    """Every mandatory causal relation is resolved, evaluated and reported.

    R2-C closes the P04 defect: an edge whose endpoint never resolved used to be skipped, so an
    "unsupported" relation read exactly like a supported one. Now each edge must resolve to a
    readable pinned record carrying a strict UTC value, and an unresolved endpoint is a named
    nonpassing finding for that edge rather than a silent omission.
    """
    edges = authority.get("event_order") or []
    if not edges:
        return {"disposition": FAILED, "reason": R_TIME_CAUSAL_UNSUPPORTED,
                "why": "the authority states no required event order"}
    times: dict[str, tuple[_dt.datetime, str, str]] = {}
    findings: list[dict[str, Any]] = []
    for edge in edges:
        event = edge.get("event")
        pointer = (records or {}).get(edge.get("record") or event)
        if not pointer:
            findings.append({"edge": edge.get("id") or f"{edge.get('after')}->{event}",
                             "event": event, "disposition": NOT_OBSERVED,
                             "reason": R_TIME_CAUSAL_UNSUPPORTED,
                             "why": "the mandatory relation's endpoint is not present in the "
                                    "resolved event population",
                             "silently_skipped": False})
            continue
        raw, mode, why = committed(_repo_of(assignment), pointer.get("commit") or "",
                                   pointer.get("path") or "")
        if raw is None or sha256_bytes(raw) != pointer.get("sha256"):
            findings.append({"edge": edge.get("id") or f"{edge.get('after')}->{event}",
                             "event": event, "disposition": BLOCKED,
                             "reason": R_TIME_CAUSAL_UNSUPPORTED,
                             "why": why or "the endpoint record does not match its pin",
                             "silently_skipped": False})
            continue
        try:
            doc = strict_json(raw)
        except Exception:  # noqa: BLE001
            findings.append({"edge": edge.get("id") or f"{edge.get('after')}->{event}",
                             "event": event, "disposition": BLOCKED,
                             "reason": R_TIME_CAUSAL_UNSUPPORTED,
                             "why": "the endpoint record is not strict JSON",
                             "silently_skipped": False})
            continue
        if edge.get("stage_expected") and dig(doc, edge.get("stage_field") or "") != edge["stage_expected"]:
            findings.append({"event": event, "disposition": FAILED, "reason": R_TIME_IDENTITY,
                             "why": "historical ledger stage identity mismatch"})
            continue
        value = dig(doc, edge.get("field") or "")
        if value is None:
            findings.append({"edge": edge.get("id") or f"{edge.get('after')}->{event}",
                             "event": event, "field": edge.get("field"),
                             "disposition": FAILED, "reason": R_TIME_MISSING_EVENT,
                             "why": "the endpoint record carries no time at the assigned field",
                             "silently_skipped": False})
            continue
        at, err = parse_utc(value)
        if err:
            findings.append({"edge": edge.get("id") or f"{edge.get('after')}->{event}",
                             "event": event, "value": value, "disposition": FAILED,
                             "reason": err, "silently_skipped": False})
            continue
        if subject.get("run_id") and doc.get("run_id") not in (None, subject["run_id"]):
            findings.append({"edge": edge.get("id") or f"{edge.get('after')}->{event}",
                             "event": event, "record_run": doc.get("run_id"),
                             "disposition": FAILED, "reason": R_TIME_MIXED_SUBJECT,
                             "silently_skipped": False})
            continue
        times[event] = (at, value, pointer["path"])
        findings.append({"edge": edge.get("id") or f"{edge.get('after')}->{event}",
                         "event": event, "utc": value, "disposition": PASS,
                         "reason": None, "silently_skipped": False})

    # Each required relationship is explicitly evaluated, including an upper boundary.
    for edge in edges:
        relations = []
        if edge.get("after") is not None:
            relations.append((edge["after"], edge["event"]))
        if edge.get("before") is not None:
            relations.append((edge["event"], edge["before"]))
        for left, right in relations:
            before, after = times.get(left), times.get(right)
            if before is None or after is None:
                findings.append({"edge": f"{left}->{right}", "disposition": NOT_OBSERVED,
                                 "reason": R_TIME_CAUSAL_UNSUPPORTED,
                                 "missing_endpoints": [name for name, value in ((left, before), (right, after)) if value is None],
                                 "silently_skipped": False})
                continue
            if after[0] < before[0]:
                findings.append({"edge": f"{left}->{right}", "disposition": FAILED,
                                 "reason": R_TIME_INVERTED, "values": [before[1], after[1]]})
            else:
                findings.append({"edge": f"{left}->{right}", "disposition": PASS, "reason": None,
                                 "values": [before[1], after[1]]})
    for item in authority.get("unavailable_event_relationships") or []:
        findings.append({**item, "disposition": NOT_OBSERVED, "reason": R_TIME_CAUSAL_UNSUPPORTED,
                         "silently_skipped": False})

    bad = [f for f in findings if f["disposition"] in (FAILED, BLOCKED)]
    unk = [f for f in findings if f["disposition"] == NOT_OBSERVED]
    if bad:
        return {"disposition": FAILED, "reason": bad[0]["reason"], "relations": findings,
                "endpoints_resolved": len(times), "edges_required": len(edges),
                "silently_skipped": False,
                "why": "a mandatory causal relation did not resolve to supported evidence"}
    if unk:
        return {"disposition": NOT_OBSERVED, "reason": R_TIME_CAUSAL_UNSUPPORTED,
                "relations": findings, "endpoints_resolved": len(times),
                "edges_required": len(edges), "silently_skipped": False,
                "why": "a required chronological fact is not established by any pinned record"}
    return {"disposition": PASS, "reason": None,
            "events": {k: {"utc": v[1], "source": v[2]} for k, v in times.items()},
            "relations": findings, "endpoints_resolved": len(times),
            "edges_required": len(edges), "silently_skipped": False,
            "clock_is_not_commit_metadata": True, "unavailable": []}


def _repo_of(assignment: Mapping[str, Any]) -> Path:
    return Path(assignment.get("__repo__") or ".")


def assignment_repo(assignment: Mapping[str, Any]) -> Path:
    return _repo_of(assignment)


def judge_causal_order(assignment: Mapping[str, Any], authority: Mapping[str, Any],
                       repo: Path, subject: Mapping[str, Any]) -> dict[str, Any]:
    """Mandatory causal edges come from the AUTHORITY; a caller cannot delete them.

    Ancestry establishes commit order only. It is never offered as proof of an event's time.
    """
    edges = authority.get("commit_order") or []
    if not edges:
        return {"disposition": FAILED, "reason": R_TIME_CAUSAL_UNSUPPORTED,
                "why": "the authority states no required commit order"}
    rows = []
    for edge in edges:
        earlier = subject.get(edge.get("earlier"))
        later = subject.get(edge.get("later"))
        if not (isinstance(earlier, str) and isinstance(later, str)):
            rows.append({"edge": edge.get("id"), "disposition": NOT_OBSERVED,
                         "reason": R_TIME_CAUSAL_UNSUPPORTED,
                         "why": "the endpoint is not assigned by the subject"})
            continue
        ok = is_ancestor(repo, earlier, later)
        rows.append({"edge": edge.get("id"), "disposition": PASS if ok else FAILED,
                     "reason": None if ok else R_TIME_CAUSAL_ORDER,
                     "earlier": earlier, "later": later})
    bad = [r for r in rows if r["disposition"] == FAILED]
    unk = [r for r in rows if r["disposition"] == NOT_OBSERVED]
    if bad:
        return {"disposition": FAILED, "reason": R_TIME_CAUSAL_ORDER, "edges": rows}
    if unk:
        return {"disposition": NOT_OBSERVED, "reason": R_TIME_CAUSAL_UNSUPPORTED, "edges": rows}
    return {"disposition": PASS, "reason": None, "edges": rows,
            "ancestry_is_not_a_timestamp": True}


# --------------------------------------------------------------------------------------------
# R1-E: recovery
# --------------------------------------------------------------------------------------------
def judge_recovery(assignment: Mapping[str, Any], authority: Mapping[str, Any], repo: Path) -> dict[str, Any]:
    pointer = assignment.get("recovery") or {}
    raw, mode, why = committed(repo, pointer.get("commit") or "", pointer.get("path") or "")
    if raw is None or not pointer.get("sha256"):
        return {"disposition": BLOCKED, "reason": R_RECOVERY_INCOMPLETE,
                "why": why or "the recovery reference is not pinned"}
    measured = sha256_bytes(raw)
    if measured != pointer.get("sha256"):
        return {"disposition": FAILED, "reason": R_RECOVERY_REFERENCE,
                "pinned": pointer.get("sha256"), "measured": measured}
    try:
        doc = strict_json(raw)
    except Exception as exc:  # noqa: BLE001
        return {"disposition": FAILED, "reason": R_RECOVERY_REFERENCE,
                "why": f"{type(exc).__name__}: {exc}"}
    if not doc:
        return {"disposition": FAILED, "reason": R_RECOVERY_EMPTY,
                "why": "an empty but correctly hashed recovery document states nothing to recover"}
    want_arch = authority.get("recovery_archives") or {}
    want_deps = authority.get("recovery_dependencies") or {}
    archives = doc.get("source_archives") or []
    deps = doc.get("python_dependencies") or []
    if not archives or not deps:
        return {"disposition": FAILED, "reason": R_RECOVERY_EMPTY,
                "counts": {"archives": len(archives), "dependencies": len(deps)}}
    got_arch: dict[str, str] = {}
    for a in archives:
        name = a.get("component")
        if name in got_arch:
            return {"disposition": FAILED, "reason": R_RECOVERY_REFERENCE,
                    "why": f"duplicate archive entry: {name}"}
        got_arch[name] = a.get("sha256")
    got_deps: dict[str, str] = {}
    for d in deps:
        name = d.get("name")
        if name in got_deps:
            return {"disposition": FAILED, "reason": R_RECOVERY_REFERENCE,
                    "why": f"duplicate dependency entry: {name}"}
        got_deps[name] = d.get("version")
    if got_arch != dict(want_arch):
        return {"disposition": FAILED, "reason": R_RECOVERY_REFERENCE,
                "why": "archive set/identity disagrees with the authority",
                "authority": dict(want_arch), "reference": got_arch}
    missing_deps = {k: v for k, v in want_deps.items() if got_deps.get(k) != v}
    if missing_deps:
        return {"disposition": FAILED, "reason": R_RECOVERY_REFERENCE,
                "why": "dependency set/identity disagrees with the authority",
                "disagreeing": missing_deps}
    return {"disposition": PASS, "reason": None,
            "reference": {"commit": pointer.get("commit"), "path": pointer.get("path"),
                          "sha256": measured, "byte_size": len(raw), "mode": mode},
            "archives": got_arch, "dependencies": got_deps,
            "reconstruction_performed": False,
            "evidentiary_recovery_not_provisioning": True}


#: the substantive fields a reproduction must agree on. A changed verdict, reason code,
#: observed count, subject, authority identity, input identity or certification scope is never
#: normalised away.
# Compare complete evaluation documents; only outer protocol/orchestration fields differ.
NON_SUBSTANTIVE_FIELDS = ("interface", "result_written", "reproduction")


def substantive_view(result: Mapping[str, Any]) -> dict[str, Any]:
    """Preserve all substantive fields, including unknown coverage, pins and predicate details."""
    return {key: value for key, value in result.items() if key not in NON_SUBSTANTIVE_FIELDS}


def compare_results(primary: Mapping[str, Any], second: Mapping[str, Any]) -> dict[str, Any]:
    """The production comparison seam. Two results agree only when nothing substantive differs."""
    left, right = substantive_view(primary), substantive_view(second)
    differences: list[dict[str, Any]] = []
    for field in sorted(set(left) | set(right)):
        if field not in left or field not in right or left[field] != right[field]:
            differences.append({
                "field": field,
                "primary": left.get(field),
                "independent_reader": right.get(field),
                "kind": "SUBSTANTIVE"})
    return {"agree": not differences, "differences": differences,
            "compared_fields": sorted(set(left) - set(NON_SUBSTANTIVE_FIELDS)),
            "excluded_as_non_substantive": list(NON_SUBSTANTIVE_FIELDS),
            "normalisation_applied": False}


def reproduce(repo: Path, assignment: Mapping[str, Any], authority: Mapping[str, Any],
              profile: Mapping[str, Any], subject_root: str,
              primary_result: Mapping[str, Any]) -> dict[str, Any]:
    """R2-E: evaluate the whole consuming operation again through a separate reader.

    The second reader is a distinct allocation: its own working directory, its own assignment
    file, its own read-only view of the same immutable objects, and the same reviewed source. It
    is invoked through the same normal entrypoint. It starts nothing from the primary result; the
    comparison happens afterwards, in this process, over two independently produced documents.
    """
    import shutil
    import tempfile
    reader_dir = Path(tempfile.mkdtemp(prefix="g3r2reader."))
    reader_home = Path(tempfile.mkdtemp(prefix="g3r2home."))
    reader_assignment = reader_dir / "assignment.json"
    reader_assignment.write_bytes(json.dumps(
        {k: v for k, v in assignment.items() if k != "__repo__"},
        indent=2, sort_keys=True).encode() + b"\n")
    profile_path = reader_dir / "trusted_authority.json"
    profile_path.write_bytes(json.dumps(
        {k: v for k, v in profile.items() if k != "mandatory_stages_resolved"},
        indent=2, sort_keys=True).encode() + b"\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update({"PYTHONPATH": str(Path(__file__).resolve().parents[1]),
                "HOME": str(reader_home),
                "GIT_ALLOW_PROTOCOL": "file", "GIT_TERMINAL_PROMPT": "0",
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"})
    argv = [sys.executable, "-m", "a7h.gate3_consumer",
            "--assignment", str(reader_assignment), "--repo", str(repo),
            "--trusted-authority", str(profile_path), "--no-reproduction"]
    proc = subprocess.run(argv, capture_output=True, env=env, cwd=str(reader_dir), timeout=900)
    reader_evidence = {"argv": argv, "cwd": str(reader_dir),
                       "assignment": reader_assignment.read_text(), "trusted_profile": profile_path.read_text(),
                       "stdout_hex": proc.stdout.hex(), "stderr_hex": proc.stderr.hex(), "exit": proc.returncode}
    second: dict[str, Any] = {}
    try:
        second = json.loads(proc.stdout)
    except Exception:  # noqa: BLE001
        second = {}
    if not second:
        return {"disposition": BLOCKED, "reason": R_REPRODUCTION_ABSENT,
                "reader_exit": proc.returncode, "reader_stderr": proc.stderr.decode("utf-8", "replace")[-600:], "reader_evidence": reader_evidence,
                "reader_allocation": reader_dir.name}
    comparison = compare_results(primary_result, second)
    reader_exit = proc.returncode
    primary_exit = 0 if primary_result.get("exit_ok") else 1
    exit_agrees = (reader_exit == primary_exit)
    if not comparison["agree"]:
        return {"disposition": FAILED, "reason": R_REPRODUCTION_DISAGREES,
                "differences": comparison["differences"], "reader_evidence": reader_evidence,
                "reader_allocation": reader_dir.name,
                "primary_result_preserved": True, "reader_result_preserved": True,
                "primary_result": dict(primary_result),
                "reader_result": second,
                "compared_fields": comparison["compared_fields"],
                "excluded_as_non_substantive": comparison["excluded_as_non_substantive"]}
    if not exit_agrees:
        return {"disposition": FAILED, "reason": R_REPRODUCTION_DISAGREES,
                "differences": [{"field": "process_exit", "primary": primary_exit,
                                 "independent_reader": reader_exit, "kind": "SUBSTANTIVE"}],
                "reader_allocation": reader_dir.name, "reader_evidence": reader_evidence,
                "primary_result": dict(primary_result), "reader_result": second}
    return {"disposition": PASS, "reason": None,
            "reader_allocation": reader_dir.name,
            "reader_exit": reader_exit, "primary_exit": primary_exit,
            "reader_evidence": reader_evidence,
            "compared_fields": comparison["compared_fields"],
            "excluded_as_non_substantive": comparison["excluded_as_non_substantive"],
            "differences": [],
            "read_in_a_separate_reader_over_the_same_immutable_inputs": True,
            "reader_started_from_the_primary_result": False,
            "primary_result": dict(primary_result),
            "reader_result": second}


# --------------------------------------------------------------------------------------------
# the consumer
# --------------------------------------------------------------------------------------------
def consume(assignment_path: Path, repo: Path,
            trusted_profile: Mapping[str, Any] | None = None,
            trusted_origin: str = "the executable release",
            allow_reproduction: bool = True) -> dict[str, Any]:
    """Core evaluation.

    ``allow_reproduction`` is False only for the independent reader, whose whole job is to
    evaluate the substantive predicates once; without this the reader would start a reader, which
    would start another, and the reproduction seam would not terminate.
    """
    result: dict[str, Any] = {
        "consumer": "a7h.gate3_consumer", "schema": "a7-gate3-consumer-result/3",
        "authority_model": "FIXED_AUTHORITY_BOUND_R1",
        "predicates": [], "reason_codes": [], "fixture_deterministic": True,
        "qualified_transport_certified": False,
        "certification_scope": "DETERMINISTIC_FIXTURE_SCOPE_NOT_A_CERTIFICATION",
        "real_candidate_committed_verification": "PENDING_INDEPENDENT_PUBLICATION",
    }
    try:
        assignment = strict_json(assignment_path.read_bytes())
    except Exception as exc:  # noqa: BLE001
        result["reason_codes"] = [R_ASSIGNMENT_UNREADABLE]
        result["detail"] = f"{type(exc).__name__}: {exc}"
        return _finish(result, [], exit_ok=False)
    assignment["__repo__"] = str(repo)
    # `authority` is deliberately NOT required. The authority is the trusted one supplied through
    # the authorized invocation boundary; an assignment that names no authority is the normal,
    # stronger case. An authority the assignment DOES name is only ever a claim (see
    # bind_trusted_authority), so requiring one would make the weaker form mandatory.
    missing = [f for f in ("release", "subject", "inventory", "population",
                           "records", "recovery")
               if f not in assignment or assignment.get(f) is None]
    if missing:
        result["reason_codes"] = [R_ASSIGNMENT_INCOMPLETE]
        result["detail"] = {"missing": missing}
        return _finish(result, [], exit_ok=False)
    if not repo.is_dir():
        result["reason_codes"] = [R_REPO_NOT_A_STORE]
        return _finish(result, [], exit_ok=False)

    subject = assignment["subject"] or {}
    verdicts: list[Verdict] = []
    stats = {"rows_examined": 0, "presence_checks": 0, "size_checks": 0, "digest_checks": 0,
             "objects_verified": 0}

    # --- authority first: nothing else means anything without it --------------------------
    # R2-A: the expectation comes from the trusted profile, resolved outside the assignment.
    profile = dict(trusted_profile or TRUSTED_HISTORICAL_AUTHORITY)
    profile.setdefault("resolved_from", trusted_origin)
    problem = _profile_wellformed(profile)
    if problem:
        verdicts.append(Verdict("G3-AUTH-trusted-authority", FAILED, R_TRUSTED_MALFORMED,
                                {"why": problem, "resolved_from": trusted_origin}))
        return _finish(result, verdicts, exit_ok=False)
    # a fixture profile may not speak about the historical subject, and vice versa
    if profile.get("scope") == "DETERMINISTIC_FIXTURE" and \
            profile.get("run_id") == TRUSTED_HISTORICAL_AUTHORITY["run_id"]:
        verdicts.append(Verdict("G3-AUTH-trusted-authority", FAILED, R_TRUSTED_SCOPE,
                                {"why": "a fixture profile attempted to govern the historical "
                                        "subject", "run_id": profile.get("run_id")}))
        return _finish(result, verdicts, exit_ok=False)
    if profile.get("scope") == "HISTORICAL_READ_ONLY":
        acquisition = historical_acquisition_check(repo, profile, assignment, trusted_origin)
        verdicts.append(acquisition)
        if acquisition.disposition != PASS:
            return _finish(result, verdicts, exit_ok=False)
    _stages, _why_stages = resolve_mandatory_stages(profile, repo)
    profile["mandatory_stages_resolved"] = list(_stages or [])
    bound = bind_trusted_authority(profile, assignment, repo)
    if not bound["ok"]:
        verdicts.append(Verdict("G3-AUTH-trusted-authority", FAILED, bound["reason"],
                                {"problems": bound["problems"],
                                 "resolved_from": trusted_origin,
                                 "trusted_profile": profile.get("profile"),
                                 "assignment_authority_is_only_a_claim": True}))
        # deliberately do not fall through: a refused authority must not judge anything else
        return _finish(result, verdicts, exit_ok=False)
    authority, auth_v = build_authority(profile, repo)
    verdicts.append(auth_v)
    result["trusted_authority"] = {
        "profile": profile.get("profile"), "scope": profile.get("scope"),
        "resolved_from": trusted_origin,
        "assignment_contributed_any_expectation": False,
        "assignment_authority_claim_validated_not_selected": True,
        "profile_sha256": sha256_bytes(json.dumps({k: v for k, v in profile.items()
            if k not in ("resolved_from", "mandatory_stages_resolved")}, sort_keys=True,
            separators=(",", ":")).encode()),
    }
    result["immutable_input_identities"] = {k: assignment.get(k) for k in
                                           ("subject", "records", "inventory", "population", "recovery")}
    result["immutable_input_identities"]["consumer_source_sha256"] = sha256_bytes(Path(__file__).read_bytes())
    if authority is None:
        return _finish(result, verdicts, exit_ok=False)
    profile["mandatory_stages_resolved"] = list(authority["mandatory_stages"])
    if authority.get("run_id") not in (None, subject.get("run_id")):
        verdicts.append(Verdict("G3-AUTH-subject", FAILED, R_AUTHORITY_SUBJECT,
                                {"authority": authority.get("run_id"),
                                 "subject": subject.get("run_id")}))

    # --- subject identity ----------------------------------------------------------------
    ident = commit_identity(repo, subject.get("candidate_head") or "")
    if not ident.get("ok"):
        verdicts.append(Verdict("G3-INV-candidate-identity", BLOCKED, R_CANDIDATE_IDENTITY,
                                {"why": ident.get("why")}))
    elif ident["tree"] != subject.get("candidate_tree") or \
            ident["parents"] != [subject.get("candidate_parent")]:
        verdicts.append(Verdict("G3-INV-candidate-identity", FAILED, R_CANDIDATE_IDENTITY,
                                {"tree": ident["tree"], "parents": ident["parents"],
                                 "assigned_tree": subject.get("candidate_tree"),
                                 "assigned_parent": subject.get("candidate_parent")}))
    else:
        verdicts.append(Verdict("G3-INV-candidate-identity", PASS,
                                detail={"head": ident["head"], "tree": ident["tree"],
                                        "parent": ident["parents"][0]}))
    bident = commit_identity(repo, subject.get("boundary_head") or "")
    if not bident.get("ok"):
        verdicts.append(Verdict("G3-INV-boundary-identity", BLOCKED, R_BOUNDARY_IDENTITY,
                                {"why": bident.get("why")}))
    elif bident["tree"] != subject.get("boundary_tree"):
        verdicts.append(Verdict("G3-INV-boundary-identity", FAILED, R_BOUNDARY_IDENTITY,
                                {"assigned": subject.get("boundary_tree"),
                                 "measured": bident["tree"]}))
    elif ident.get("ok"):
        ok_cb = is_ancestor(repo, subject["candidate_head"], subject["boundary_head"])
        ok_bi = is_ancestor(repo, subject["boundary_head"], (assignment["inventory"] or {}).get("commit") or "")
        verdicts.append(Verdict("G3-INV-boundary-ancestry", PASS if (ok_cb and ok_bi) else FAILED,
                                None if (ok_cb and ok_bi) else R_BOUNDARY_NOT_ANCESTOR,
                                {"candidate_precedes_boundary": ok_cb,
                                 "boundary_precedes_publication": ok_bi}))

    # --- R2-D: the complete intermediate history, not a net diff --------------------------
    hist_v = judge_history(repo, authority, subject, profile)
    verdicts.append(hist_v)

    # --- evidence-only interval (kept as a cheap net check, never as the evidence) --------
    root = assignment["population"].get("root")
    if root and ident.get("ok") and bident.get("ok") and \
            is_ancestor(repo, subject["candidate_head"], subject["boundary_head"]):
        changed, err = _run(repo, "diff", "--name-only",
                            f"{subject['candidate_head']}..{subject['boundary_head']}")
        if err:
            verdicts.append(Verdict("G3-INV-evidence-only", BLOCKED, R_NOT_EVIDENCE_ONLY,
                                    {"why": err}))
        else:
            paths = [p for p in changed.splitlines() if p.strip()]
            allowed_prefixes = tuple(authority.get("evidence_roots") or [root])
            offenders = [p for p in paths if not p.startswith(allowed_prefixes)]
            verdicts.append(Verdict("G3-INV-evidence-only", PASS if not offenders else FAILED,
                                    None if not offenders else R_NOT_EVIDENCE_ONLY,
                                    {"changed": len(paths), "offenders": offenders[:40]}))

    # --- inventory -----------------------------------------------------------------------
    inv_v = verify_inventory(assignment, {**authority, **profile}, repo, root, stats)
    verdicts.append(inv_v)

    # --- stages --------------------------------------------------------------------------
    stage_ptr = (assignment.get("records") or {}).get("stages")
    stage_doc, stage_mode, stage_why = (None, None, "no pinned stage record")
    if stage_ptr:
        raw, stage_mode, stage_why = committed(repo, stage_ptr.get("commit") or "",
                                               stage_ptr.get("path") or "")
        if raw is not None:
            if sha256_bytes(raw) != stage_ptr.get("sha256"):
                verdicts.append(Verdict("G3-DISP-stage-record", FAILED, R_AUTHORITY_MISMATCH,
                                        {"why": "the stage record does not match its pin"}))
                stage_doc = None
            else:
                try:
                    stage_doc = strict_json(raw)
                except Exception as exc:  # noqa: BLE001
                    verdicts.append(Verdict("G3-DISP-stage-record", FAILED,
                                            R_STAGE_NOT_RECORDED,
                                            {"why": f"{type(exc).__name__}: {exc}"}))
    stages = judge_stages(authority, stage_doc, subject, stage_why)
    for key, predicate in (("population", "G3-DISP-stage-population"),
                           ("outcomes", "G3-DISP-stage-outcomes")):
        part = stages[key]
        verdicts.append(Verdict(predicate, part["disposition"], part.get("reason"),
                                {k: v for k, v in part.items()
                                 if k not in ("disposition", "reason")}))
    masking = judge_masking(stage_doc, stages["outcomes"], authority)
    verdicts.append(Verdict("G3-DISP-run-level-masking", masking["disposition"],
                            masking.get("reason"), masking))

    # --- observations --------------------------------------------------------------------
    obs = judge_observations(assignment, authority, repo, subject)
    verdicts.append(Verdict("G3-DIR-attribution", obs["disposition"], obs.get("reason"),
                            {k: v for k, v in obs.items()
                             if k not in ("disposition", "reason")}))

    # --- time ----------------------------------------------------------------------------
    time_facts = judge_time(assignment, authority, assignment.get("records") or {}, subject)
    verdicts.append(Verdict("G3-TIME-event-binding", time_facts["disposition"],
                            time_facts.get("reason"),
                            {k: v for k, v in time_facts.items()
                             if k not in ("disposition", "reason")}))
    order = judge_causal_order(assignment, authority, repo, subject)
    verdicts.append(Verdict("G3-TIME-causal-order", order["disposition"], order.get("reason"),
                            {k: v for k, v in order.items()
                             if k not in ("disposition", "reason")}))

    # --- recovery, then independent reproduction ------------------------------------------
    rec = judge_recovery(assignment, authority, repo)
    verdicts.append(Verdict("G3-REC-durable-recovery", rec["disposition"], rec.get("reason"), rec))
    result["observations"] = obs
    result["time"] = time_facts
    result["order"] = order
    result["stages"] = stages
    result["recovery"] = rec
    result["authority"] = auth_v.detail
    result["actual_live_observation_count"] = obs.get("qualified_live_observation_count", 0)
    result["fixture_observation_count"] = obs.get("fixture_observation_count", 0)
    result["actual_operation_counts"] = dict(stats)

    if allow_reproduction and rec["disposition"] == PASS and inv_v.disposition == PASS:
        # R2-E: hand the seam the actual result so far, not a couple of counters
        provisional = dict(result)
        provisional["predicates"] = [v.as_dict() for v in verdicts]
        provisional["dispositions"] = {d: sorted(v.predicate for v in verdicts
                                                 if v.disposition == d)
                                       for d in (PASS, FAILED, NOT_OBSERVED, NOT_APPLICABLE,
                                                 BLOCKED)
                                       if any(v.disposition == d for v in verdicts)}
        provisional["reason_codes"] = sorted({v.reason for v in verdicts if v.reason})
        provisional["exit_ok"] = all(v.disposition in (PASS, NOT_APPLICABLE)
                                     for v in verdicts)
        provisional["actual_operation_counts"] = dict(stats)
        provisional["unestablished_coverage"] = [
            {"predicate": v.predicate, "coverage": v.coverage, "disposition": v.disposition}
            for v in verdicts if v.disposition in (NOT_OBSERVED, NOT_APPLICABLE, BLOCKED)]
        repro = reproduce(repo, assignment, authority, profile, root, provisional)
        verdicts.append(Verdict("G3-REC-independent-reproduction", repro["disposition"],
                                repro.get("reason"),
                                {k: v for k, v in repro.items()
                                 if k not in ("primary_result", "reader_result",
                                              "disposition", "reason")}))
        result["reproduction"] = repro

    result["unestablished_coverage"] = [
        {"predicate": v.predicate, "coverage": v.coverage, "disposition": v.disposition}
        for v in verdicts if v.disposition in (NOT_OBSERVED, NOT_APPLICABLE, BLOCKED)]

    if result.get("qualified_transport_certified"):
        verdicts.append(Verdict("G3-CERT-no-false-certification", FAILED,
                                R_PROHIBITED_CERTIFICATION))
    exit_ok = all(v.disposition in (PASS, NOT_APPLICABLE) for v in verdicts)
    return _finish(result, verdicts, exit_ok=exit_ok)


def _finish(result: dict[str, Any], verdicts: Sequence[Verdict], *, exit_ok: bool) -> dict[str, Any]:
    result["predicates"] = [v.as_dict() for v in verdicts]
    # a refusal raised before any predicate ran must keep the cause it already published
    result["reason_codes"] = sorted({v.reason for v in verdicts if v.reason}
                                    | set(result.get("reason_codes") or ()))
    result["dispositions"] = {d: sorted(v.predicate for v in verdicts if v.disposition == d)
                              for d in (PASS, FAILED, NOT_OBSERVED, NOT_APPLICABLE, BLOCKED)
                              if any(v.disposition == d for v in verdicts)}
    result["exit_ok"] = bool(exit_ok)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m a7h.gate3_consumer",
        description="Gate 3 read-only consumer. Deterministic; never certifies transport.")
    parser.add_argument("--assignment", required=True, type=Path)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--trusted-authority", type=Path, default=None,
                        help="trusted authority profile supplied by the authorized caller; "
                             "absent means the reviewed historical profile embedded in this "
                             "release. Never read from the assignment.")
    parser.add_argument("--out", type=Path, default=None,
                        help="refused: this consumer is stdout-only")
    parser.add_argument("--no-reproduction", action="store_true",
                        help="evaluate the substantive predicates only (used by the independent "
                             "reader so reproduction cannot recurse)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    # R2-F: stdout-only. A supplied --out is refused before any destination is created,
    # opened for writing, overwritten or mutated.
    if args.out is not None:
        refusal = Verdict("G3-OUT-stdout-only", FAILED, R_OUTPUT_OPTION_REFUSED,
                          {"path": str(args.out), "result_written": False,
                           "why": "the consuming executable is stdout-only; it never creates, "
                                  "opens for writing, overwrites or mutates a destination",
                           "checked_before_any_write": True})
        doc = {"consumer": "a7h.gate3_consumer", "schema": "a7-gate3-consumer-result/3",
               "predicates": [refusal.as_dict()], "reason_codes": [refusal.reason],
               "exit_ok": False, "result_written": False,
               "interface": "STDOUT_ONLY",
               "qualified_transport_certified": False,
               "certification_scope": "DETERMINISTIC_FIXTURE_SCOPE_NOT_A_CERTIFICATION"}
        sys.stdout.write(json.dumps(doc, indent=2, sort_keys=True) + "\n")
        return 2

    assignment: dict[str, Any] = {}
    if args.assignment.is_file():
        try:
            assignment = strict_json(args.assignment.read_bytes())
        except Exception:  # noqa: BLE001 - consume() reports the real reason
            assignment = {}

    profile, why = resolve_trusted_authority(args.trusted_authority)
    if profile is None:
        doc = {"consumer": "a7h.gate3_consumer", "schema": "a7-gate3-consumer-result/3",
               "predicates": [], "reason_codes": [R_TRUSTED_MALFORMED], "exit_ok": False,
               "detail": why, "result_written": False, "interface": "STDOUT_ONLY",
               "qualified_transport_certified": False,
               "certification_scope": "DETERMINISTIC_FIXTURE_SCOPE_NOT_A_CERTIFICATION"}
        sys.stdout.write(json.dumps(doc, indent=2, sort_keys=True) + "\n")
        return 3
    origin = ("the authorized invocation boundary (--trusted-authority)"
              if args.trusted_authority is not None else "the executable release")

    try:
        result = consume(args.assignment, args.repo, trusted_profile=profile,
                         trusted_origin=origin,
                         allow_reproduction=not args.no_reproduction)
    except Exception as exc:  # noqa: BLE001 - an internal fault must never look like a pass
        doc = {"consumer": "a7h.gate3_consumer", "schema": "a7-gate3-consumer-result/3",
               "predicates": [], "reason_codes": [R_INTERNAL], "exit_ok": False,
               "detail": f"{type(exc).__name__}: {exc}", "result_written": False,
               "interface": "STDOUT_ONLY",
               "qualified_transport_certified": False,
               "certification_scope": "DETERMINISTIC_FIXTURE_SCOPE_NOT_A_CERTIFICATION"}
        sys.stdout.write(json.dumps(doc, indent=2, sort_keys=True) + "\n")
        return 3
    result["result_written"] = False
    result["interface"] = "STDOUT_ONLY"
    sys.stdout.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0 if result.get("exit_ok") else 1


if __name__ == "__main__":
    sys.exit(main())
