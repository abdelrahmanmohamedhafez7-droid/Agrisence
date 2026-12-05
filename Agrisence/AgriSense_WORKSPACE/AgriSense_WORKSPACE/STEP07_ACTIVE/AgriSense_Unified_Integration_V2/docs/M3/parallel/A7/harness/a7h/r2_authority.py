"""A7 Gate 1 R02: immutable corrected-expiry authority.

The corrected expiry experiment (``A7-R2R2-G03C``) exists and was accepted. The residual this module
closes is that *nothing bound the claim to that experiment*: a consumer could point "corrected
expiry authority" at any truthy reference -- the failed earlier attempt, a different run, a control
that was never executed -- and still read as authoritative. The earlier experiment is the specific
hazard: it published the expiring value to the *same* topic as its comparison value, so its "expiry"
result was confounded and it is exactly what an unanchored reference would most plausibly resolve to.

So the authority is a fixed identity set, each element independently established here from committed
evidence, and the retrieval refuses anything that does not reproduce the whole set. A reference that
merely resolves to *something* is not authority.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# refusal reasons -- one per required refusal, so a caller can tell them apart
# ---------------------------------------------------------------------------
R_OK = "OK"
R_EVIDENCE_ROOT_ABSENT = "EXPIRY_EVIDENCE_ROOT_ABSENT"
R_ARBITRARY_TRUTHY_REFERENCE = "ARBITRARY_TRUTHY_REFERENCE_REFUSED"
R_WRONG_CANDIDATE = "WRONG_CANDIDATE"
R_WRONG_RUN_OR_CONTROL = "WRONG_RUN_OR_CONTROL"
R_MISSING_EVIDENCE = "MISSING_EVIDENCE"
R_MISSING_REFERENCE_IDENTITY = "MISSING_REQUIRED_REFERENCE_IDENTITY"
R_DIGEST_MISMATCH = "EVIDENCE_DIGEST_MISMATCH"
R_UNSUPPORTED_CAUSAL_ISOLATION_CLAIM = "UNSUPPORTED_G03C_CAUSAL_ISOLATION_CLAIM"

# ---------------------------------------------------------------------------
# the accepted corrected experiment, as published
# ---------------------------------------------------------------------------
# Candidate and tree are the published identities of attempt 09 of the narrowed R2 closure.
ACCEPTED_CANDIDATE = "196838422483c7360e7959bc8a801877cbbf9418"
ACCEPTED_TREE = "17d75ef9b1ae352be4dccfd98baff4c541ff8dd6"
ACCEPTED_PARENT = "2dc0b61473451fa5d92007384dd263d5fbff4d97"
#: The full publication commit, not the 7-character abbreviation. A short prefix cannot express
#: publication identity: it compares equal to any commit that merely shares those seven characters.
ACCEPTED_PUBLICATION = "b06ff9c91de4f5544bd4597b1124d764e60aebd9"

#: The control that carries the causal expiry claim.
ACCEPTED_CONTROL_ID = "A7-R2R2-G03C"
#: The node that emits it. Asserted as a literal so a renamed/moved test is a refusal, not a pass.
ACCEPTED_NODE = (
    "tests/test_18_r2r2_final_narrow_closure.py::test_r2r2_g03c_causal_expiry"
)
ACCEPTED_RUN_ID = "r2r2-final-narrow-closure.attempt-09"

#: Committed evidence, with the digests measured from the committed bytes.
ACCEPTED_EVIDENCE: dict[str, str] = {
    "focused_execution/evidence/g04_corrected_temporal.json":
        "693a285f1d81d35230b70f6e737debdc23a176f0970c1ee2c3da61bb6dd50620",
    "focused_execution/controls.json":
        "8fe5c6727ee854e3c93d1c882d29817659c517e4d3a55be5b729c51fc7a18374",
}

#: The properties the accepted run measured. Each is required to be literally true; a claim of
#: causal isolation that does not carry all of them is unsupported, whatever else it asserts.
REQUIRED_CAUSAL_PROPERTIES = (
    "expiring_value_present_early",
    "expiring_value_absent_late",
    "comparison_value_present_late",
    "late_reader_positive_control",
    "no_intervening_publish",
    "late_receiver_admitted_sentinel",
)


@dataclass(frozen=True)
class AuthorityResult:
    ok: bool
    reason: str
    detail: str
    bound: dict[str, Any] | None = None

    def refuse(self) -> bool:
        return not self.ok


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _truthy_reference(ref: Any) -> bool:
    """Whether a reference *merely* looks like one.

    This is deliberately the lax test -- "is it a non-empty thing at all" -- because the point of the
    rule is that this is not enough. Anything that satisfies it but not the full identity set below
    is refused as arbitrary.
    """
    if ref is None:
        return False
    if isinstance(ref, str):
        return bool(ref.strip())
    if isinstance(ref, (list, tuple, set, dict)):
        return len(ref) > 0
    return bool(ref)


def retrieve_expiry_authority(root: Path, reference: dict[str, Any]) -> AuthorityResult:
    """Resolve corrected-expiry authority from committed evidence, or refuse.

    ``reference`` is the caller's assertion of what it is talking about. It must reproduce the full
    accepted identity set; it is never trusted to *tell* this function which run was accepted.
    """
    if not (root / "focused_execution").is_dir():
        return AuthorityResult(False, R_EVIDENCE_ROOT_ABSENT, f"no corrected experiment under {root}")

    if not _truthy_reference(reference):
        return AuthorityResult(False, R_ARBITRARY_TRUTHY_REFERENCE,
                               "empty reference cannot denote an experiment")

    # A reference that is truthy but carries no identities -- a bare string, a non-empty list -- is
    # the arbitrary-reference case, not a crash. This is precisely the "any truthy thing" the rule
    # exists to refuse, so it is refused explicitly rather than raising.
    if not isinstance(reference, dict):
        return AuthorityResult(
            False, R_ARBITRARY_TRUTHY_REFERENCE,
            f"reference of type {type(reference).__name__} carries no experiment identity")

    # Candidate. A reference naming the failed earlier attempt, or any other candidate, is refused --
    # including one that is a perfectly valid-looking 40-hex sha.
    cand = reference.get("candidate")
    if cand != ACCEPTED_CANDIDATE:
        return AuthorityResult(
            False, R_WRONG_CANDIDATE,
            f"reference candidate {cand!r} is not the accepted corrected candidate {ACCEPTED_CANDIDATE}")

    if reference.get("tree") != ACCEPTED_TREE:
        return AuthorityResult(False, R_WRONG_RUN_OR_CONTROL,
                               f"reference tree {reference.get('tree')!r} is not {ACCEPTED_TREE}")

    # Run and control. Both must be the ones that produced the accepted result.
    if reference.get("run_id") != ACCEPTED_RUN_ID:
        return AuthorityResult(False, R_WRONG_RUN_OR_CONTROL,
                               f"reference run {reference.get('run_id')!r} is not {ACCEPTED_RUN_ID}")
    if reference.get("control_id") != ACCEPTED_CONTROL_ID:
        return AuthorityResult(False, R_WRONG_RUN_OR_CONTROL,
                               f"reference control {reference.get('control_id')!r} is not {ACCEPTED_CONTROL_ID}")
    # The executable node identity is required. Treating it as optional meant a reference could
    # name a control that no test emits and still resolve, because nothing checked which executable
    # produced the claim.
    if not reference.get("node"):
        return AuthorityResult(False, R_MISSING_REFERENCE_IDENTITY,
                               "reference carries no executable node identity")
    # Parent and publication are part of the full publication identity, and were previously reported
    # in the bound result without ever being checked against the reference: a reference could name
    # the accepted candidate yet a different publication of it and still resolve.
    if reference.get("parent") != ACCEPTED_PARENT:
        return AuthorityResult(False, R_WRONG_RUN_OR_CONTROL,
                               f"reference parent {reference.get('parent')!r} is not {ACCEPTED_PARENT}")
    if reference.get("publication") != ACCEPTED_PUBLICATION:
        return AuthorityResult(
            False, R_WRONG_RUN_OR_CONTROL,
            f"reference publication {reference.get('publication')!r} is not {ACCEPTED_PUBLICATION}")

    if reference.get("node") != ACCEPTED_NODE:
        return AuthorityResult(False, R_WRONG_RUN_OR_CONTROL,
                               f"reference node {reference.get('node')!r} is not the accepted node")

    # Evidence must be present and byte-identical to what was committed.
    for rel, want in ACCEPTED_EVIDENCE.items():
        path = root / rel
        if not path.is_file():
            return AuthorityResult(False, R_MISSING_EVIDENCE, f"accepted evidence missing: {rel}")
        got = _sha256(path)
        if got != want:
            return AuthorityResult(
                False, R_DIGEST_MISMATCH,
                f"{rel} digest {got} is not the committed digest {want}")
        # Each evidence object is bound to its *own* digest. A single ambiguous `evidence_digest`
        # was compared against both objects, so it could not distinguish them: whichever value the
        # reference carried, one of the two comparisons was guaranteed to be about the wrong file.
        supplied = (reference.get("evidence_digests") or {}).get(rel)
        if supplied is not None and supplied != want:
            return AuthorityResult(
                False, R_DIGEST_MISMATCH,
                f"reference digest for {rel} is {supplied}, not the committed {want}")

    # The emitted record must actually exist and must be the accepted control, executed.
    controls_path = root / "focused_execution/controls.json"
    try:
        controls = json.loads(controls_path.read_text())
    except (OSError, ValueError) as exc:
        return AuthorityResult(False, R_MISSING_EVIDENCE, f"unreadable controls record: {exc}")
    records = [c for c in controls.get("controls", []) if c.get("control_id") == ACCEPTED_CONTROL_ID]
    if len(records) != 1:
        return AuthorityResult(False, R_MISSING_EVIDENCE,
                               f"expected exactly one {ACCEPTED_CONTROL_ID} record, found {len(records)}")
    rec = records[0]
    if rec.get("status") != "PASS":
        return AuthorityResult(False, R_WRONG_RUN_OR_CONTROL,
                               f"{ACCEPTED_CONTROL_ID} status is {rec.get('status')!r}, not PASS")

    # Causal isolation. The claim must be carried by the measured properties, not by the assertion.
    causal = verify_causal_isolation(rec, reference)
    if causal.refuse():
        return causal

    return AuthorityResult(True, R_OK, "accepted corrected-expiry authority reproduced", bound={
        "candidate": ACCEPTED_CANDIDATE,
        "tree": ACCEPTED_TREE,
        "parent": ACCEPTED_PARENT,
        "publication": ACCEPTED_PUBLICATION,
        "run_id": ACCEPTED_RUN_ID,
        "control_id": ACCEPTED_CONTROL_ID,
        "node": ACCEPTED_NODE,
        "evidence": dict(ACCEPTED_EVIDENCE),
        "causal_properties": list(REQUIRED_CAUSAL_PROPERTIES),
    })


def verify_causal_isolation(record: dict[str, Any],
                            reference: dict[str, Any] | None = None) -> AuthorityResult:
    """Decide whether a G03C record actually supports a causal-isolation claim.

    Split out from ``retrieve_expiry_authority`` so the causal rule can be exercised against the
    field it consumes. Testing it through retrieval is not a real proof: altering the record to
    remove a property also changes the evidence digest, so the digest check fires first and the
    causal rule is never reached -- a refusal that looks like evidence the rule works but is not.

    The properties are recorded under ``causal_requirements``, the block the emitter measured them
    into, not at the top of ``observed``, where reading them would silently find nothing and let
    every claim through.
    """
    reference = reference or {}
    observed = record.get("observed") or {}
    requirements = observed.get("causal_requirements")
    if not isinstance(requirements, dict):
        return AuthorityResult(
            False, R_UNSUPPORTED_CAUSAL_ISOLATION_CLAIM,
            "G03C record carries no measured causal_requirements block")
    missing = [p for p in REQUIRED_CAUSAL_PROPERTIES if requirements.get(p) is not True]
    if missing:
        return AuthorityResult(
            False, R_UNSUPPORTED_CAUSAL_ISOLATION_CLAIM,
            f"G03C causal isolation is not supported; unmet properties: {missing}")
    # The hazard the earlier attempt had: both arms on one topic means the comparison arm can
    # satisfy "present" for the expiring arm, so no property above can be attributed to expiry.
    if reference.get("same_topic_arms") is True:
        return AuthorityResult(
            False, R_UNSUPPORTED_CAUSAL_ISOLATION_CLAIM,
            "both arms on one topic confounds expiry with the comparison arm")
    return AuthorityResult(True, R_OK, "causal isolation supported by measured properties")


def accepted_reference() -> dict[str, Any]:
    """The one reference that resolves. Used by the positive case and by consumers."""
    return {
        "candidate": ACCEPTED_CANDIDATE,
        "tree": ACCEPTED_TREE,
        "run_id": ACCEPTED_RUN_ID,
        "control_id": ACCEPTED_CONTROL_ID,
        "node": ACCEPTED_NODE,
        "parent": ACCEPTED_PARENT,
        "publication": ACCEPTED_PUBLICATION,
        "evidence_digests": dict(ACCEPTED_EVIDENCE),
    }
