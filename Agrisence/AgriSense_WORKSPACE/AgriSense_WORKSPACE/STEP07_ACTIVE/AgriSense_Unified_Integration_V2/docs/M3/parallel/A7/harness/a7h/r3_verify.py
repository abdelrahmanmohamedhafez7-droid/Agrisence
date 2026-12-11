"""A7-CP01-R3-B: the semantic control verifier.

Two separate obligations live here, and mixing them is how a runner ends up certifying nonsense:

``reconcile_collection``
    Compares the *actual* pytest collection output with the committed control manifest. Counts alone
    are never sufficient: a substituted node with the same total must be rejected.

``verify_controls``
    Consumes the structured control records and the required evidence artifacts, then decides whether
    each control's *measured semantics* satisfy the manifest. ``status == "PASS"`` written by the
    producer is treated as an unverified claim. A record may say PASS and still be rejected here if
    the observations that would make PASS true are absent, malformed or contradictory.

The reason codes below are the contract used by the causal negative controls.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from . import r3_evidence as evidence

# ---------------------------------------------------------------------------
# reason codes (equivalent-precise set permitted by the assignment)
# ---------------------------------------------------------------------------
V_OK = "OK"

V_MISSING_REQUIRED_TEST = "MISSING_REQUIRED_TEST"
V_UNEXPECTED_TEST_NODE = "UNEXPECTED_CONTROL_SUBSTITUTION"
V_UNEXPECTED_TEST = "UNEXPECTED_TEST_NODE"
V_MISSING_REQUIRED_CONTROL = "MISSING_REQUIRED_CONTROL"
V_DUPLICATE_CONTROL = "DUPLICATE_CONTROL_RECORD"
V_MALFORMED_CONTROL = "MALFORMED_CONTROL_RECORD"
V_FAILED_CONTROL = "FAILED_CONTROL"
V_NOT_EXECUTED = "MANDATORY_CONTROL_NOT_EXECUTED"
V_UNAPPROVED_SKIP = "UNAPPROVED_SKIP"
V_MISSING_EVIDENCE = "MISSING_REQUIRED_EVIDENCE"
V_EVIDENCE_DIGEST = "EVIDENCE_DIGEST_MISMATCH"
V_CONTRADICTORY = "CONTRADICTORY_TEST_AND_SEMANTIC_RESULT"
V_WRONG_IDENTITY = "WRONG_EXECUTION_IDENTITY"
V_IDENTITY_UNBOUND = "EXECUTION_IDENTITY_UNBOUND"
V_CONTROL_CASE_UNBOUND = "CONTROL_RECORD_CASE_UNBOUND"
V_CONTROL_CASE_MISMATCH = "CONTROL_RECORD_CASE_MISMATCH"
V_ARTIFACT_CONTENT = "EVIDENCE_CONTENT_UNSATISFIED"
V_ARTIFACT_UNCHECKED = "EVIDENCE_ARTIFACT_UNCHECKED"
V_ARTIFACT_OUTSIDE_RUN = "EVIDENCE_ARTIFACT_OUTSIDE_RUN_DIRECTORY"
V_MISSING_CAUSAL = "MISSING_REQUIRED_CAUSAL_OBSERVATION"
#: A control record must be attributable to the test the manifest names for that control. Matching on
#: a self-declared control id alone lets any test in the population emit any id it likes.
V_CONTROL_NODE_MISMATCH = "CONTROL_RECORD_NODE_MISMATCH"
#: A bare-node control verified while carrying a parameter case it never ran.
V_CONTROL_CASE_SUBSTITUTION = "CONTROL_RECORD_CASE_SUBSTITUTION"
V_CONTROL_NODE_UNBOUND = "CONTROL_RECORD_NODE_UNBOUND"
V_MANIFEST_MALFORMED = "CONTROL_MANIFEST_MALFORMED"
V_UNEXPECTED_RECORD = "UNEXPECTED_CONTROL_SUBSTITUTION"
#: A control whose PASS is supported by nothing checkable. Distinct from a missing observation: the
#: producer did record something, but the manifest gave the verifier no way to judge it.
V_UNCHECKED_CLAIM = "UNCHECKED_CONTROL_CLAIM"

# Reason codes whose presence in a control's observed payload proves a *refusal* happened.
# PUBACK 16 (no matching subscribers) is deliberately absent: it is not an authorization denial.
AUTHORIZATION_DENIAL_CODES = {135}


@dataclass
class Violation:
    code: str
    subject: str
    detail: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "subject": self.subject, "detail": self.detail,
                "evidence": self.evidence}


@dataclass
class Verdict:
    #: A verdict starts clean. It was previously defaulted to ``False``, which meant a freshly
    #: constructed verdict already reported failure — so an empty evidence verdict with no
    #: violations serialised as ``ok: false, reasons: []``, a self-contradictory record. Failure is
    #: now something that must be *recorded* via :meth:`fail`, never inherited from construction.
    ok: bool = True
    violations: list[Violation] = field(default_factory=list)
    checked_controls: int = 0
    checked_evidence: int = 0
    #: How many control-specific artifact content checks actually ran and were satisfied. Central's
    #: measurement of the accepted run was zero; this counter makes a regression visible instead of
    #: leaving "no artifact checks" indistinguishable from "all artifact checks passed".
    checked_artifact_checks: int = 0
    #: What the satisfied content checks established, per artifact, so the scope travels with the
    #: verdict instead of living only in a comment nobody re-reads.
    content_scope: dict[str, list[str]] = field(default_factory=dict)
    #: The exact control ids this verdict actually adjudicated, in order. ``checked_controls`` is a
    #: count, and a count cannot be handed to a Phase A record that must name the population it
    #: claims executed. Populated where the count is set, so the two can never disagree.
    checked_control_ids: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    @property
    def exit_code(self) -> int:
        return 0 if self.ok else 1

    def fail(self, code: str, subject: str, detail: str = "", **evidence: Any) -> None:
        self.ok = False
        self.violations.append(Violation(code, subject, detail, dict(evidence)))
        if code not in self.reasons:
            self.reasons.append(code)

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "exit_code": self.exit_code,
            "checked_controls": self.checked_controls,
            "checked_control_ids": list(self.checked_control_ids),
            "checked_evidence": self.checked_evidence,
            "checked_artifact_checks": self.checked_artifact_checks,
            "content_scope": self.content_scope,
            "reasons": sorted({v.code for v in self.violations}),
            "violations": [v.as_dict() for v in self.violations],
        }


# ---------------------------------------------------------------------------
# manifest
# ---------------------------------------------------------------------------
def load_manifest(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("schema") != "a7-r3-control-manifest/1":
        raise ValueError(f"{V_MANIFEST_MALFORMED}: unexpected schema {raw.get('schema')!r}")
    controls = raw.get("controls")
    if not isinstance(controls, list) or not controls:
        raise ValueError(f"{V_MANIFEST_MALFORMED}: controls must be a non-empty list")
    seen: set[str] = set()
    for c in controls:
        for key in ("control_id", "pytest_node_id"):
            if not c.get(key):
                raise ValueError(f"{V_MANIFEST_MALFORMED}: control missing {key}")
        if c["control_id"] in seen:
            raise ValueError(f"{V_MANIFEST_MALFORMED}: duplicate control_id {c['control_id']}")
        seen.add(c["control_id"])
    return raw


# ---------------------------------------------------------------------------
# collection reconciliation
# ---------------------------------------------------------------------------
_COLLECTED_RE = re.compile(r"^(?P<node>tests/[^:\s]+::[^\s]+?)::(?P<param>.*)$")


def parse_collection_line(line: str) -> str | None:
    """Extract the exact collected identity from a pytest ``--collect-only -q`` line.

    The parameter case is **kept**. It used to be truncated at the first ``[``, which made a case
    substitution indistinguishable from a legitimate run and hid a required case that never
    executed. Callers that want the bare node ask :func:`node_of`.
    """
    line = line.strip()
    if not line or line.startswith("=") or line.startswith("no tests ran"):
        return None
    if "::" not in line:
        return None
    if line.count("::") >= 2:
        module, func = line.split("::")[0], line.split("::")[1]
        func = func.split("[")[0]
        case = line[len(f"{module}::{func}"):]
        return f"{module}::{func}{case}"
    return line


def node_of(identity: str) -> str:
    """The bare ``module::function`` node of an identity, without its parameter case."""
    return identity.split("[")[0]


_CASE_RE = re.compile(r"^(?P<node>[^\[]+)\[(?P<case>.*)\]$")


def parse_collection_identities(collected_stdout: str) -> list[str]:
    """Return every collected identity **including** its parameter case, exactly as pytest emits it.

    Parameter suffixes used to be discarded here. Two consequences, both defects: a substituted
    case with an unchanged count was invisible, and a required case that never ran looked present
    because its node function had run under a different case.
    """
    identities: list[str] = []
    for line in collected_stdout.splitlines():
        ident = parse_collection_line(line)
        if ident:
            identities.append(ident)
    return identities


def reconcile_collection(
    collected_stdout: str, manifest: dict[str, Any]
) -> tuple[Verdict, set[str]]:
    """Exact case-identity reconciliation; totals are not accepted as proof.

    Both directions are checked per case: a manifest-declared case that did not collect, and a
    collected case the manifest does not declare. A node with declared cases is required to yield
    *exactly* those cases, with the same count — a substitution is a failure even when the total is
    unchanged.
    """
    verdict = Verdict()
    declared_cases: dict[str, list[str]] = {}
    required_identities: set[str] = set()
    for control in manifest["controls"]:
        node = control["pytest_node_id"]
        # A manifest may bind a control to ``function[case]`` directly. The collected case ids then
        # live in the node itself, and taking the case list as well would compose the case twice
        # (``function[case][case]``) and report the real node as missing.
        if "[" in node:
            # The node *is* the case identity. Declaring it as a case of itself let the requirement
            # degrade to "the bare function collected", so a different case of the same function
            # satisfied it. The full identity is required instead.
            declared_cases.setdefault(node, [])
            if control.get("mandatory", True):
                required_identities.add(node)
            continue
        cases = control.get("parameterized_case_identities") or []
        if cases:
            declared_cases.setdefault(node, [])
            for case in cases:
                if case not in declared_cases[node]:
                    declared_cases[node].append(case)
        else:
            declared_cases.setdefault(node, [])
        if not control.get("mandatory", True):
            continue

    actual_identities = set(parse_collection_identities(collected_stdout))
    actual_nodes = {_CASE_RE.match(i).group("node") if _CASE_RE.match(i) else i
                    for i in actual_identities}
    required_nodes = set(declared_cases)

    for node in sorted(required_nodes):
        cases = declared_cases[node]
        if not cases:
            # A case-bound node is required by its exact identity, checked below. Testing it here as
            # a bare function would report it missing even when precisely that case collected.
            if node in required_identities:
                continue
            if node not in actual_nodes:
                verdict.fail(V_MISSING_REQUIRED_TEST, node, "required test node was not collected")
            continue
        expected = {f"{node}[{c}]" for c in cases}
        present = {i for i in actual_identities if i.startswith(node + "[")}
        for missing in sorted(expected - present):
            verdict.fail(V_MISSING_REQUIRED_TEST, missing,
                         "required parameter case was not collected")
        for extra in sorted(present - expected):
            verdict.fail(V_UNEXPECTED_TEST, extra,
                         "collected parameter case is not authorized by the manifest")
            continue
        if node in actual_nodes and not present:
            # the function collected with no case where cases are declared
            verdict.fail(V_MISSING_REQUIRED_TEST, node,
                         "node collected without its declared parameter cases")

    for wanted in sorted(required_identities):
        if wanted not in actual_identities:
            verdict.fail(V_MISSING_REQUIRED_TEST, wanted,
                         "required parameter case was not collected")

    for ident in sorted(actual_identities):
        node = _CASE_RE.match(ident).group("node") if _CASE_RE.match(ident) else ident
        if node in required_nodes or ident in required_identities:
            continue
        verdict.fail(V_UNEXPECTED_TEST, ident,
                     "collected identity is not authorized by the manifest")

    verdict.ok = not verdict.violations
    verdict.checked_controls = len(required_nodes)
    return verdict, actual_identities


# ---------------------------------------------------------------------------
# semantic control verification
# ---------------------------------------------------------------------------
def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _as_records(controls_json: Any) -> list[dict[str, Any]]:
    if isinstance(controls_json, list):
        return list(controls_json)
    for key in ("controls", "results"):
        if isinstance(controls_json, dict) and isinstance(controls_json.get(key), list):
            return list(controls_json[key])
    raise ValueError(f"{V_MALFORMED_CONTROL}: unrecognized controls.json shape")


def verify_controls(
    *,
    manifest: dict[str, Any],
    controls_json: Any,
    run_dir: Path,
    expected_candidate: str,
    expected_tree: str | None = None,
    expected_run_id: str | None = None,
    expected_invocation_id: str | None = None,
) -> Verdict:
    verdict = Verdict()
    try:
        records = _as_records(controls_json)
    except ValueError as exc:
        verdict.fail(V_MALFORMED_CONTROL, "controls.json", str(exc))
        return verdict

    by_id: dict[str, dict[str, Any]] = {}
    for rec in records:
        cid = rec.get("control_id")
        if not cid:
            verdict.fail(V_MALFORMED_CONTROL, "<anon>", "record has no control_id")
            continue
        if cid in by_id:
            verdict.fail(V_DUPLICATE_CONTROL, cid, "the same control was recorded more than once")
            continue
        by_id[cid] = rec

    # Execution identity binding. Every record must *carry* the identity of the run that produced it
    # and it must be the expected one. Accepting an absent identity (``cand is None``) meant a record
    # with no attribution at all passed this check: absence was read as consent. A missing field is a
    # failure here, exactly like a wrong value.
    for cid, rec in by_id.items():
        for field, expected, label in (
            ("candidate_head", expected_candidate, "candidate head"),
            ("candidate_tree", expected_tree, "candidate tree"),
            ("run_id", expected_run_id, "run"),
            ("invocation_id", expected_invocation_id, "producer invocation"),
        ):
            actual = rec.get(field)
            if expected is None:
                # No expectation was supplied, so there is nothing this check can establish. Say so
                # rather than silently accepting whatever the record contains.
                verdict.fail(V_IDENTITY_UNBOUND, cid,
                             f"no expected {label} was supplied to the verifier; the record's "
                             f"{field} cannot be checked",
                             expected=None, actual=actual)
                continue
            if actual in (None, ""):
                verdict.fail(V_WRONG_IDENTITY, cid,
                             f"control record carries no {field}; an absent identity is not a match",
                             expected=expected, actual=actual)
            elif actual != expected:
                verdict.fail(V_WRONG_IDENTITY, cid,
                             f"control record is attributed to a different {label}",
                             expected=expected, actual=actual)
        # The legacy ``candidate`` alias must agree when present, so an older record cannot pass by
        # carrying the new field while contradicting it in the old one.
        alias = rec.get("candidate")
        if alias not in (None, "") and alias != expected_candidate:
            verdict.fail(V_WRONG_IDENTITY, cid,
                         "control record's candidate alias disagrees with its bound head",
                         expected=expected_candidate, actual=alias)

    # Identity binding: the record must say which test produced it, and that test must be the one the
    # manifest assigns to this control. A record with no node cannot be attributed at all.
    declared_rows = {c["control_id"]: c for c in manifest["controls"]}
    for cid, rec in sorted(by_id.items()):
        spec = declared_rows.get(cid)
        if spec is None:
            continue
        node = rec.get("node")
        if not node:
            verdict.fail(V_CONTROL_NODE_UNBOUND, cid,
                         "control record does not identify the test that produced it")
            continue
        if node != spec.get("pytest_node_id"):
            verdict.fail(V_CONTROL_NODE_MISMATCH, cid,
                         "control record was produced by a test the manifest does not assign "
                         "to this control",
                         expected=spec.get("pytest_node_id"), actual=node)
        # The exact parameter case is part of the attribution: a node can be parameterised over many
        # controls, so the node alone does not establish which case produced this record.
        case = rec.get("parameter_case")
        # The expected case is derived from the manifest's own node identity. `parameter_case` is
        # declared explicitly on nothing in the consumed manifest; the case lives inside the node id
        # as ``::test_x[CASE]``. Comparing only against an explicit `parameter_case` field therefore
        # compared against None for the entire 165-control population and checked nothing. Both
        # representations are honoured, so this stays correct whichever one a manifest uses.
        node_id = str(spec.get("pytest_node_id") or "")
        embedded_case = node_id.split("[", 1)[1].rstrip("]") if "[" in node_id else None
        declared_case = spec.get("parameter_case")
        expected_case = declared_case if declared_case is not None else embedded_case
        if expected_case is not None:
            if case in (None, ""):
                verdict.fail(V_CONTROL_CASE_UNBOUND, cid,
                             "control record does not carry the parameter case that produced it",
                             expected=expected_case, actual=case)
            elif case != expected_case:
                verdict.fail(V_CONTROL_CASE_MISMATCH, cid,
                             "control record was produced by a different parameter case than the "
                             "manifest assigns to this control",
                             expected=expected_case, actual=case)
        elif case not in (None, ""):
            # The converse, which was previously unchecked. A control the manifest declares as a
            # bare node runs exactly one function with no parameter case, so a record that claims a
            # case is claiming an attribution the manifest does not grant it. This is not a
            # cosmetic mismatch: it was measured on a real host-only run that 50 of 56 bare-node
            # records carried a case belonging to another test, and every one of them verified,
            # because only the declared-case direction was ever compared.
            verdict.fail(V_CONTROL_CASE_SUBSTITUTION, cid,
                         "bare-node control record claims a parameter case the manifest does not "
                         "assign to it",
                         expected=None, actual=case)

    declared = {c["control_id"] for c in manifest["controls"]}
    for cid in sorted(declared - set(by_id)):
        verdict.fail(V_MISSING_REQUIRED_CONTROL, cid, "required control produced no record")
    for cid in sorted(set(by_id) - declared):
        verdict.fail(V_UNEXPECTED_RECORD, cid, "record is not authorized by the manifest")

    for spec in manifest["controls"]:
        cid = spec["control_id"]
        rec = by_id.get(cid)
        if rec is None:
            continue
        _verify_one(spec, rec, run_dir=run_dir, verdict=verdict)

    verdict.ok = not verdict.violations
    verdict.checked_controls = len(declared)
    # The ids of the controls the manifest required *and* a record supplied. A required control with
    # no record is refused above, so this is the population the loop actually judged.
    verdict.checked_control_ids = [c["control_id"] for c in manifest["controls"]
                                   if c["control_id"] in by_id]
    return verdict


def _verify_one(spec: dict[str, Any], rec: dict[str, Any], *, run_dir: Path,
                verdict: Verdict) -> None:
    cid = spec["control_id"]
    status = rec.get("status")

    if not isinstance(status, str) or not status:
        verdict.fail(V_MALFORMED_CONTROL, cid, "control has no status")
        return
    if status == "NOT_EXECUTED":
        if spec.get("mandatory", True):
            verdict.fail(V_NOT_EXECUTED, cid, "mandatory control was not executed")
        return
    if status in {"SKIPPED", "SKIP"}:
        if not spec.get("permitted_skip_reason"):
            verdict.fail(V_UNAPPROVED_SKIP, cid, "skip is not approved for this control")
        return
    if status != "PASS":
        verdict.fail(V_FAILED_CONTROL, cid, f"control status is {status!r}", status=status)
        return

    # --- declared causal stage is enforced, not merely published -------------------------
    # F02-E. The manifest declares ``expected_causal_rejection_stage`` on every control, but nothing
    # in this verifier ever read it: a record could attribute its outcome to any stage at all and the
    # declaration was decoration. Where a stage is declared, the record must carry it.
    #
    # ``permitted_nonapplicability`` is how the generator states, per field and with its source
    # authority, that a control genuinely claims no rejection stage (a positive or structural
    # control). In that case a record that *invents* a stage is the contradiction, and it is refused:
    # attributing a refusal stage to a control whose purpose is to establish a positive fact would be
    # relabelling the control.
    declared_stage = spec.get("expected_causal_rejection_stage")
    declared_categories = spec.get("expected_causal_categories") or []
    recorded_stage = rec.get("causal_stage")
    nonapp = spec.get("permitted_nonapplicability") or {}
    stage_waived = isinstance(nonapp, dict) and "causal_rejection_stage" in nonapp
    if declared_stage:
        if recorded_stage != declared_stage:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "record does not carry the causal stage its control declares",
                         expected=declared_stage, actual=recorded_stage)
            return
    elif declared_categories:
        # A composite or positive control records the *category* of the experiment, not a
        # single rejection boundary. The category is declared by the contract and checked
        # here; the per-case rejection stages are enforced by the semantic rules, so a
        # record cannot satisfy this by inventing one stage for a control that has none.
        if recorded_stage not in declared_categories:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "record does not carry a causal category its control declares",
                         expected=declared_categories, actual=recorded_stage)
            return
    elif stage_waived and recorded_stage not in (None, ""):
        verdict.fail(V_CONTRADICTORY, cid,
                     "control declares that it claims no rejection stage, but the record attributed "
                     "its outcome to one", actual=recorded_stage)
        return

    # --- artifacts ------------------------------------------------------
    for rel in spec.get("required_evidence_artifacts", []):
        # A required artifact is only ever read from inside this run's directory. A relative path
        # that escapes it would let a control borrow another run's evidence, which is exactly the
        # substitution this check exists to prevent.
        resolved = evidence.resolve_artifact(run_dir, rel)
        if resolved is None:
            verdict.fail(V_ARTIFACT_OUTSIDE_RUN, cid, f"artifact path escapes the run directory: {rel}")
            continue
        if not resolved.is_file():
            verdict.fail(V_MISSING_EVIDENCE, cid, f"required artifact absent: {rel}")
            continue
        verdict.checked_evidence += 1
        want = (spec.get("required_evidence_digests") or {}).get(rel)
        if want and _digest(resolved) != want:
            verdict.fail(V_EVIDENCE_DIGEST, cid, f"artifact digest mismatch: {rel}",
                         expected=want, actual=_digest(resolved))

        # Content, not presence. A required artifact with no content checks is a file whose meaning
        # nobody has stated, so declaring one without a check is itself a refusal.
        declared_checks = (spec.get("required_evidence_checks") or {}).get(rel)
        if not declared_checks:
            verdict.fail(V_ARTIFACT_UNCHECKED, cid,
                         f"artifact is required but no content check is declared for it: {rel}")
            continue
        problems, unknown = evidence.run_artifact_checks(run_dir, rel, declared_checks)
        verdict.checked_artifact_checks += len(declared_checks) - len(unknown)
        if unknown:
            verdict.fail(V_ARTIFACT_UNCHECKED, cid,
                         f"artifact declares content checks that do not exist: {sorted(unknown)}",
                         artifact=rel)
        if problems:
            verdict.fail(V_ARTIFACT_CONTENT, cid,
                         f"artifact content does not support the claim: {rel}",
                         problems=problems)
        # What each satisfied check actually established. A clean content check must not be readable
        # as a stronger claim than it is - in particular, wire-byte digests recorded by the boundary
        # are attested, not recomputed, because the wire bytes are not retained in the artifact.
        verdict.content_scope.setdefault(rel, []).extend(
            f"{c.get('check')}: {evidence.CHECK_SCOPE.get(str(c.get('check')), 'unspecified')}"
            for c in declared_checks if str(c.get("check")) in evidence.CHECKS)

    # --- semantics ------------------------------------------------------
    sem = spec.get("semantics") or {}
    observed = rec.get("observed")
    if not isinstance(observed, dict) or not observed:
        verdict.fail(V_MISSING_CAUSAL, cid, "control recorded no structured observations")
        return

    # A PASS string is not semantic coverage. For every control the manifest must either declare
    # what its PASS means, or require an artifact that is checked. Otherwise the only evidence for
    # the control is the producer's own word.
    if not sem and not spec.get("required_evidence_artifacts"):
        verdict.fail(V_UNCHECKED_CLAIM, cid,
                     "control declares neither a semantic contract nor a required evidence "
                     "artifact; its PASS cannot be verified")
        return
    # Semantic rules read the *record*; they cannot detect a producer that wrote plausible
    # observations. A control whose evidence-bearing claims are not backed by a content-checked
    # artifact is only as strong as the producer's own word, so the gap is named here.
    if spec.get("requires_artifact_content_check") and not any(
            (spec.get("required_evidence_checks") or {}).values()):
        verdict.fail(V_ARTIFACT_UNCHECKED, cid,
                     "control requires artifact-level evidence but declares no content check")
        return

    for key, want in (sem.get("required_observations") or {}).items():
        actual = _lookup(observed, key)
        if actual != want:
            verdict.fail(V_MISSING_CAUSAL, cid, f"required observation {key} != {want!r}",
                         expected=want, actual=actual)

    for key in sem.get("required_present", []):
        if _lookup(observed, key) in (None, "", [], {}):
            verdict.fail(V_MISSING_CAUSAL, cid, f"required observation {key} is absent")

    for key in sem.get("required_absent", []):
        # Presence of a field the contract requires to be absent is a contradiction: it means the
        # control recorded the very condition it claims did not happen.
        present = _lookup(observed, key)
        if present not in (None, "", [], {}):
            verdict.fail(V_CONTRADICTORY, cid,
                         f"observation {key} must be absent but was recorded", actual=present)

    for key, want in (sem.get("required_minimum") or {}).items():
        actual = _lookup(observed, key)
        if not isinstance(actual, (int, float)) or actual < want:
            verdict.fail(V_MISSING_CAUSAL, cid, f"observed {key} below required minimum",
                         expected_minimum=want, actual=actual)

    for rule in sem.get("semantic_rules", []):
        _apply_rule(rule, cid, observed, verdict, record=rec)


def _authority_root(rule: dict[str, Any]) -> Path:
    """The corrected-authority evidence root, anchored to this repository's A7 tree.

    When the contract supplies ``authority_evidence_base`` that base is used. When it does not, the
    root is resolved against the A7 directory this module lives in -- the trusted repository anchor --
    and never against the process working directory. `Path(evidence_root)` looked equivalent but made
    the result depend on where the verifier was invoked from: from an unrelated cwd the same record
    silently failed to resolve, and from a cwd containing a look-alike tree it could resolve against
    the wrong bytes.
    """
    evidence_root = rule.get("authority_evidence_root", "development/r2_r2_final_narrow_closure")
    base = rule.get("authority_evidence_base")
    if base:
        return Path(base) / evidence_root
    return Path(__file__).resolve().parents[2] / evidence_root

def _rule_field(rule: dict[str, Any]) -> str:
    """The field a rule reads. Kept as one accessor so no rule silently defaults to the wrong path."""
    return rule.get("field") or ""


def _apply_rule(rule: dict[str, Any], cid: str, observed: dict[str, Any],
                verdict: Verdict, *, record: dict[str, Any] | None = None) -> None:
    """Finite set of named semantic rules.

    Each rule encodes a domain fact that a bare PASS string cannot express. They are deliberately
    explicit rather than a mini-expression language so their meaning is auditable.
    """
    kind = rule.get("rule")
    field_path = rule.get("field", "")
    value = _lookup(observed, field_path)

    if kind == "puback_is_authorization_denial":
        codes = value if isinstance(value, list) else [value]
        bad = [c for c in codes if c not in AUTHORIZATION_DENIAL_CODES]
        if not codes or bad:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "refusal codes are not authorization denial (135)",
                         actual=codes, offending=bad)
        return
    if kind == "puback_is_not_authorization_denial":
        # PUBACK 16 means "no matching subscribers" and must never be read as a denial.
        codes = value if isinstance(value, list) else [value]
        if any(c in AUTHORIZATION_DENIAL_CODES for c in codes):
            verdict.fail(V_CONTRADICTORY, cid,
                         "control labels a non-denial code as an authorization denial", actual=codes)
        return
    if kind == "puback_zero_is_not_admission":
        # broker acceptance (0) alone does not establish application admission
        if value == 0 and _lookup(observed, rule.get("admission_field", "admitted")) is not False:
            verdict.fail(V_CONTRADICTORY, cid,
                         "PUBACK 0 was treated as application admission",
                         actual=value)
        return
    if kind == "admitted_requires_stage":
        # F02-A. This rule used to check the stage *only when* admission was already True. So a record
        # that omitted the admission, or recorded it False, satisfied "admission requires stage" by
        # never admitting anything - the requirement vanished exactly when the claim failed. Where the
        # admission is mandatory the rule must require it:
        #     admission IS True and stage == required_stage
        # Conditional consistency is preserved only where the source requirement is genuinely
        # conditional, which the rule must ask for explicitly with `admission_required=False`.
        admission_field = rule.get("admission_field", "admitted")
        admitted = _lookup(observed, admission_field)
        stage = _lookup(observed, rule.get("stage_field", "stage"))
        required_stage = rule.get("required_stage")
        if rule.get("admission_required", True):
            if admitted is not True:
                # Covers absent (None), Boolean false, and every non-Boolean value: "admitted": 1 or
                # "true" is not a measured admission.
                verdict.fail(V_MISSING_CAUSAL, cid,
                             "mandatory admission is not a measured Boolean true",
                             field=admission_field, actual=admitted,
                             actual_type=type(admitted).__name__)
            elif stage != required_stage:
                verdict.fail(V_MISSING_CAUSAL, cid,
                             "admission recorded without the required attributable stage",
                             admitted=admitted, stage=stage, required=required_stage)
        elif admitted is True and stage != required_stage:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "admission recorded without the required attributable stage",
                         admitted=admitted, stage=stage, required=required_stage)
        return
    if kind == "rejection_requires_stage":
        # F02-B. Three defects in one line. ``value in (False, "false")`` accepted the *string*
        # "false" as a measured rejection, and ``value is False`` excluded numeric 0, so the same
        # field was both too loose and too strict depending on how a producer typed it. The stage was
        # then checked only when the value happened to look rejected, so an absent value or a
        # successful admission skipped the check entirely and the control passed having verified
        # nothing. Where rejection is mandatory:
        #     admission IS False (a real Boolean) and stage in permitted_stages
        admission_field = rule.get("admission_field") or field_path
        admitted = _lookup(observed, admission_field)
        stage = _lookup(observed, rule.get("stage_field", "stage"))
        allowed = set(rule.get("allowed_stages", []))
        if rule.get("rejection_required", True):
            if admitted is not False:
                verdict.fail(V_MISSING_CAUSAL, cid,
                             "mandatory rejection is not a measured Boolean false",
                             field=admission_field, actual=admitted,
                             actual_type=type(admitted).__name__)
            elif stage not in allowed:
                verdict.fail(V_MISSING_CAUSAL, cid,
                             "rejection has no attributable permitted stage", stage=stage,
                             allowed=sorted(allowed))
        elif admitted is False and stage not in allowed:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "rejection has no attributable permitted stage", stage=stage,
                         allowed=sorted(allowed))
        return
    if kind == "declared_totals_match_rows":
        # The manifest's reported totals must describe the rows it actually contains. Pinning the
        # expected totals as literals made the control assert a number that went stale the moment a
        # test was added, which says nothing about whether the manifest is honest about its own
        # contents. This recomputes them from the reported population instead.
        control_count = _lookup(observed, rule.get("control_count_field", "control_count"))
        node_count = _lookup(observed, rule.get("node_count_field", "test_node_count"))
        rows = _lookup(observed, rule.get("rows_field", "rows"))
        if not isinstance(rows, list) or not rows:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "manifest reported no rows to check its own totals against", actual=rows)
            return
        distinct_nodes = {(r or {}).get("pytest_node_id") for r in rows if isinstance(r, dict)}
        ids = [(r or {}).get("control_id") for r in rows if isinstance(r, dict)]
        if control_count != len(rows):
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "declared control_count does not match the rows the manifest lists",
                         declared=control_count, actual_rows=len(rows))
        if node_count != len(distinct_nodes):
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "declared test_node_count does not match the distinct nodes listed",
                         declared=node_count, actual_nodes=len(distinct_nodes))
        if len(set(ids)) != len(ids):
            verdict.fail(V_CONTRADICTORY, cid,
                         "the same control id is listed more than once across nodes")
        return
    if kind == "row_count_equals_field":
        # The reported count must describe the rows actually listed. Distinct from
        # declared_totals_match_rows, which compares against the *manifest's* own totals: here the
        # count is a domain quantity (vectors covered) and the rows are that population's rows.
        rows = _lookup(observed, rule.get("rows_field", "rows"))
        declared = _lookup(observed, rule.get("count_field", ""))
        if not isinstance(rows, list) or not rows:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"{rule.get('rows_field', 'rows')} lists no rows to count", actual=type(rows).__name__)
        elif not isinstance(declared, int) or declared != len(rows):
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "reported count does not equal the rows the record lists",
                         declared=declared, actual_rows=len(rows))
        return
    if kind == "nonempty_record":
        # A mapping asserted as evidence must actually contain something.
        if not isinstance(value, dict) or not value:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"{field_path} is not a populated record", actual=value)
        return
    if kind == "nonempty_collection":
        # A list of refusals is only evidence if something is in it. An empty list would otherwise
        # satisfy "every refused item was refused" vacuously.
        if not isinstance(value, list) or not value:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "collection asserted as evidence is empty or not a collection",
                         actual=value)
        return
    if kind == "verdict_names_reason":
        # A negative control drives the verifier and asserts what the verifier said. Checking that
        # the verdict merely "failed" would also pass when it failed for an unrelated reason, so the
        # specific reason code is required to be among the reported reasons.
        reasons = value if isinstance(value, list) else [value]
        want = rule.get("reason")
        if want not in reasons:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "verifier verdict does not report the reason the control induces",
                         expected=want, actual=reasons)
        return
    if kind == "absence_requires_positive_control":
        # F02-D. ``value is True or value == 0`` conflated three different field semantics and, worse,
        # ``value == 0`` is also true for ``False``, so a Boolean false and a zero count were treated
        # as the same claim. Absence also has to be *claimed* for the rule to apply at all: an absent
        # field silently skipped the positive-control requirement, which is the failure mode the rule
        # exists to prevent.
        #
        # The representation is now declared by the contract, not guessed:
        #   representation="boolean_absence"  - the field is False meaning "the thing was absent"
        #   representation="presence_boolean" - the field is a *presence* flag reporting False
        #   representation="zero_count"       - the field is an integer count reporting 0
        # In every case the field must be present and correctly typed, the observed value must
        # actually claim absence, and the positive comparison must have succeeded in the same record.
        representation = rule.get("representation", "boolean_absence")
        if representation == "zero_count":
            claims_absence = isinstance(value, int) and not isinstance(value, bool) and value == 0
            wrong_type = not isinstance(value, int) or isinstance(value, bool)
            claim_text = "an integer occurrence count of zero"
        elif representation == "asserted_absence_true":
            # The field is an *assertion of absence*: True means "the thing was absent". Reading it
            # as a presence flag inverted the claim, and reading it as boolean_absence required False
            # and refused the only correct record.
            claims_absence = value is True
            wrong_type = value is not None and not isinstance(value, bool)
            claim_text = "a Boolean true absence assertion"
        elif representation in ("boolean_absence", "presence_boolean"):
            claims_absence = value is False
            wrong_type = value is not None and not isinstance(value, bool)
            claim_text = ("a Boolean false absence claim" if representation == "boolean_absence"
                          else "a Boolean presence flag reporting false")
        else:
            verdict.fail(V_MANIFEST_MALFORMED, cid,
                         f"unknown absence representation {representation!r}")
            return

        if value is None:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "absence is claimed by a field that was never recorded",
                         field=field_path, representation=representation)
            return
        if wrong_type:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "absence field has the wrong type for its declared representation",
                         field=field_path, actual=value, actual_type=type(value).__name__,
                         representation=representation)
            return
        if not claims_absence:
            # A positive presence observation alongside an absence claim is a contradiction, not an
            # absence. The rule does not interpret it as one.
            verdict.fail(V_CONTRADICTORY, cid,
                         "field does not make the absence claim its contract declares; a positive "
                         "presence observation cannot be read as absence",
                         field=field_path, actual=value, expected=claim_text)
            return
        pc_field = rule.get("positive_control_field", "positive_control")
        pc = _lookup(observed, pc_field)
        if pc is not True:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "absence was asserted without a successful positive comparison",
                         actual=value, positive_control=pc, positive_control_field=pc_field)
        return
    # ---- negative-observation integrity -------------------------------------------------
    # A record that reports "the bad thing did not happen" is only evidence if the bad thing was
    # attempted. These four rules keep a refusal attributable to the thing that was refused.
    if kind == "observed_false":
        # The named field must be present and False. Absent is not False: a record that omits the
        # field is making no claim, and reading omission as "did not happen" is how a control passes
        # without ever having attempted the action.
        present = _lookup(observed, _rule_field(rule))
        if present is not False:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"required negative observation {_rule_field(rule)} is not False",
                         actual=present)
        return
    if kind == "observed_present":
        present = _lookup(observed, _rule_field(rule))
        if present in (None, "", [], {}):
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"required observation {_rule_field(rule)} is absent", actual=present)
        return
    if kind == "failure_is_the_expected_refusal":
        # A refusal must be the *specific* refusal the control is about. An unrelated setup failure,
        # a timeout or a missing broker all produce "not connected" and none of them is the intended
        # causal negative. The observed cause has to name the expected refusal class.
        cause = _lookup(observed, _rule_field(rule))
        want = rule.get("expect_type")
        forbidden = set(rule.get("forbid_types") or [])
        if want is not None and cause != want:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "refusal is not the expected certificate-validation refusal",
                         expected=want, actual=cause)
        if cause in forbidden:
            verdict.fail(V_CONTRADICTORY, cid,
                         "control claims a certificate refusal but the failure was something else",
                         actual=cause, forbidden=sorted(forbidden))
        return
    if kind == "non_admission":
        # F02-B. The peer was not admitted. The claim is about a session, so only a measured Boolean
        # false establishes it:
        #   absent          -> nothing was measured (not a refusal)
        #   True            -> contradiction: a session was established in a negative control
        #   0 / "" / "false" -> an incorrectly typed value; reading 0 as "false" is how a numeric
        #                       field that happens to be zero becomes a measured refusal
        admitted = _lookup(observed, _rule_field(rule))
        if admitted is True:
            verdict.fail(V_CONTRADICTORY, cid,
                         "negative control recorded a successful admission", actual=admitted)
        elif admitted is not False:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "admission outcome is not a measured Boolean false",
                         actual=admitted, actual_type=type(admitted).__name__)
        return
    if kind == "reconciliation_names_both_sides":
        # A reconciliation must report both populations. A single count is satisfied by an empty
        # selection on both sides.
        left = _lookup(observed, _rule_field(rule))
        right = _lookup(observed, rule.get("right_field", "expected_nodes"))
        if not left and not right:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "reconciliation reports neither side, so agreement is vacuous",
                         left=left, right=right)
        return
    if kind == "qos_retransmission_distinct_from_republish":
        dup = _lookup(observed, rule.get("dup_field", "dup"))
        mid_same = _lookup(observed, rule.get("same_packet_id_field", "same_packet_id"))
        if not (dup is True and mid_same is True):
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "retransmission evidence requires DUP=true and an unchanged packet id",
                         dup=dup, same_packet_id=mid_same)
        return
    if kind == "selected_tls_transport_verified":
        # An admission is only evidence about the selected supported transport if the transport
        # actually was that profile. Asserting the broker name is not evidence; the negotiated TLS
        # state and the listener kind are.
        verify_mode = _lookup(observed, rule.get("field", "tls_verify_mode"))
        hostname = _lookup(observed, rule.get("hostname_field", "tls_check_hostname"))
        listener = _lookup(observed, rule.get("listener_field", "listener_kind"))
        if listener != "tls":
            verdict.fail(V_CONTRADICTORY, cid,
                         "control claims the selected TLS profile but not on a TLS listener",
                         listener=listener)
        if verify_mode != "CERT_REQUIRED" or hostname is not True:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "the connection was not server-authenticated TLS with hostname checking",
                         verify_mode=verify_mode, check_hostname=hostname)
        return
    if kind == "synthetic_non_admission_not_production_claim":
        claim = _lookup(observed, rule.get("claim_field", "production_effect_claimed"))
        if claim is True:
            verdict.fail(V_CONTRADICTORY, cid,
                         "synthetic non-admission was reported as a production-side-effect claim")
        return
    # ---- presence, collection and comparison rules --------------------------------------
    if kind == "observed_minimum":
        # A numeric field asserted to be at least some value. Distinct from required_minimum because
        # it is expressed as a rule, so it can be attached where the threshold is a predicate rather
        # than a declared expectation.
        actual = _lookup(observed, _rule_field(rule))
        floor = rule.get("minimum")
        if isinstance(actual, bool) or not isinstance(actual, (int, float)):
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"{_rule_field(rule)} is not a number", actual=actual,
                         actual_type=type(actual).__name__)
        elif floor is not None and actual < floor:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"{_rule_field(rule)} is below the declared minimum",
                         actual=actual, minimum=floor)
        return
    if kind == "observed_true":
        if value is not True:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"required observation {field_path} is not True", actual=value)
        return
    if kind == "empty_collection":
        # A list asserted to be empty is evidence only if it *is* a list: None is not "no
        # discrepancies", it is "the producer never computed the discrepancies".
        if not isinstance(value, list) or value:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"{field_path} must be an empty collection", actual=value)
        return
    if kind == "collection_contains":
        items = value if isinstance(value, list) else [value]
        if rule.get("item") not in items:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"{field_path} does not report {rule.get('item')!r}", actual=value)
        return
    if kind == "collection_empty":
        if not isinstance(value, list) or value:
            verdict.fail(V_CONTRADICTORY, cid,
                         f"{field_path} was expected to be empty for the accepted case",
                         actual=value)
        return
    if kind == "expiry_qualification_preserved":
        # F05. A retained-value experiment that publishes a comparison message to the same topic
        # cannot attribute late absence to message expiry: the newer retained value supersedes the
        # earlier one in the broker's per-topic retained store. The record must say so, and must not
        # be presented as affirmative causal expiry proof.
        #
        # Required, in the record itself:
        #   - the expiring class was really delivered live (a transport positive control)
        #   - the disposition names the confounder
        #   - the disposition does NOT claim causal isolation was achieved
        #   - the classification is the non-established one, or an explicitly separate corrected
        #     experiment is named as the authority for any expiry claim
        disp = _lookup(observed, rule.get("disposition_field", "disposition"))
        early = _lookup(observed, rule.get("early_delivery_field", "early_delivery"))
        if not isinstance(disp, dict) or not disp:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "the experiment recorded no qualification disposition", actual=disp)
            return
        if not isinstance(early, dict) or early.get("admitted") is None:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "the expiring class's live delivery was not recorded", actual=early)
            return
        basis = disp.get("source_basis") or {}
        text = " ".join(str(v) for v in basis.values()).lower()
        if "supersed" not in text and "latest" not in text and "most recent" not in text:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "the disposition does not name the same-topic overwrite confounder",
                         actual=dict(basis))
            return
        if disp.get("causal_isolation_achieved") is True:
            # The only way this is legitimate is if a *separately named* corrected experiment, not
            # this one, is the authority. This experiment publishes twice to one topic.
            #
            # The check used to be `if not corrected:` -- any truthy value in the record satisfied
            # it, so a record could assert causal isolation by pointing at the string "yes". It now
            # resolves through the existing expiry authority helper, which binds the reference to the
            # committed corrected experiment and refuses everything else. The helper is called here,
            # from the normal verifier, because a helper that only its own tests call is not a
            # connected implementation.
            from . import r2_authority  # local import: keeps the verifier's import surface unchanged

            reference = _lookup(observed, rule.get("corrected_authority_field", ""))
            if not reference:
                verdict.fail(V_CONTRADICTORY, cid,
                             "this experiment claims causal isolation, but it published a comparison "
                             "message to the expiring topic, so late absence cannot be attributed to "
                             "expiry; a separately named corrected experiment is required",
                             causal_isolation_achieved=True,
                             classification=disp.get("classification"))
                return
            # The evidence root is resolved against the run directory's own repository anchor, never
            # against the process working directory: a relative path resolved from cwd would silently
            # depend on where the verifier happened to be invoked from.
            evidence_root = rule.get("authority_evidence_root",
                                     "development/r2_r2_final_narrow_closure")
            resolve_root = _authority_root(rule)
            authority = r2_authority.retrieve_expiry_authority(resolve_root, reference)
            if authority.refuse():
                # The *historical* record stays non-causal whatever the reference says: a valid
                # corrected-authority reference is evidence about a different experiment, and must
                # never upgrade this confounded one. A refusal here means the record's claim is
                # unsupported, not that the historical experiment became causal.
                verdict.fail(V_CONTRADICTORY, cid,
                             "claimed corrected-expiry authority did not resolve to the accepted "
                             "committed corrected experiment",
                             authority_refusal=authority.reason,
                             authority_detail=authority.detail,
                             classification=disp.get("classification"))
                return
            verdict.content_scope.setdefault(cid, []).append(
                f"corrected_expiry_authority: {authority.reason} ({authority.bound['control_id']})")
            return
        # A corrected-authority reference, if the record carries one at all, must be valid even when
        # the record itself makes no causal claim. Otherwise a record could carry a fabricated
        # reference -- or the bare string "yes" -- and be accepted because nothing looked: the
        # reference was only ever examined on the branch where causal isolation was claimed. A
        # reference is an assertion about the accepted corrected experiment, so it is resolved
        # wherever it appears.
        supplied_reference = _lookup(observed, rule.get("corrected_authority_field", ""))
        if supplied_reference:
            from . import r2_authority as _r2_authority

            evidence_root = rule.get("authority_evidence_root",
                                     "development/r2_r2_final_narrow_closure")
            resolve_root = _authority_root(rule)
            supplied_authority = _r2_authority.retrieve_expiry_authority(resolve_root,
                                                                        supplied_reference)
            if supplied_authority.refuse():
                verdict.fail(V_CONTRADICTORY, cid,
                             "the record names a corrected-expiry authority that did not resolve "
                             "to the accepted committed corrected experiment",
                             authority_refusal=supplied_authority.reason,
                             authority_detail=supplied_authority.detail)
                return
            verdict.content_scope.setdefault(cid, []).append(
                f"corrected_expiry_authority: {supplied_authority.reason}")

        classification = disp.get("classification")
        unestablished = rule.get("unestablished")
        label = rule.get("not_established_label")
        if classification == unestablished:
            # the qualified historical observation: correct, and explicitly not causal proof
            if not disp.get("reason"):
                verdict.fail(V_MISSING_CAUSAL, cid,
                             "a not-established classification must state its reason",
                             classification=classification)
            return
        if label and classification == label:
            return
        verdict.fail(V_MISSING_CAUSAL, cid,
                     "the expiry disposition is neither the qualified non-established "
                     "classification nor an explicit corrected-experiment authority",
                     classification=classification, expected=[unestablished, label])
        return
    if kind == "tls_diagnostic_content":
        # R01. The contract previously consumed `broker_attribution`, which the *emitter* writes as a
        # literal string. A verifier that reads a producer-supplied classification is checking that
        # the producer can type, not that the broker said anything: T04/T06/T07 could each assert
        # their own label with no diagnostic behind it, and a generic SSL failure would satisfy all
        # three if the emitter labelled it correctly.
        #
        # The evidence is now derived from the recorded broker lines themselves. The record's
        # `evidence.broker_lines` is the existing recorder interface, so no new evidence channel is
        # invented and no separately permitted verification specification is introduced.
        required_text = rule.get("required_text")
        forbidden = list(rule.get("forbidden_text") or [])
        attribution_fields = rule.get("attribution_fields") or {}
        lines_field = rule.get("lines_field", "evidence.broker_lines")
        # Resolved against the whole control record, not only its `observed` block: the broker lines
        # travel through the recorder's existing evidence interface, which is a sibling of `observed`.
        lines = _lookup(record if record is not None else observed, lines_field)
        lines = lines if isinstance(lines, list) else []
        text_lines = [str(x) for x in lines if isinstance(x, str)]
        # The predicate codes are resolved before the content checks so the missing-evidence and
        # wrong-cause refusals are attributable too. Without this, a record with no lines at all was
        # refused without saying which predicate failed, and a test that deleted the evidence could
        # not be told apart from one that moved the window.
        predicate_codes = rule.get("predicate_codes") or {}
        predicate_names: list[str] = []

        def _attribution_fail(predicate: str, code: str, detail: str, **evidence: Any) -> None:
            predicate_name = predicate_codes.get(predicate, predicate)
            verdict.fail(code, cid, detail, predicate=predicate_name, **evidence)
            predicate_names.append(predicate_name)

        if not text_lines:
            # distinct from a wrong cause: nothing was recorded at all, so the failure is absence
            # of evidence rather than a diagnostic belonging to another refusal.
            _attribution_fail("missing_evidence", V_MISSING_CAUSAL,
                              "no recorded broker diagnostic lines back the claimed rejection cause",
                              required=required_text, field=lines_field, actual=lines)
            verdict.content_scope.setdefault(cid, []).extend(predicate_names)
            return
        haystack = "\n".join(text_lines)
        if required_text and required_text.lower() not in haystack.lower():
            _attribution_fail("required_text", V_CONTRADICTORY,
                              "the recorded broker lines do not contain the required diagnostic",
                              required=required_text, lines=text_lines[:4])
            verdict.content_scope.setdefault(cid, []).extend(predicate_names)
            return
        # A wrong-cause substitution is refused from content, not from a label: the other control's
        # diagnostic must not be what these lines actually say.
        contradicted = [t for t in forbidden if t.lower() in haystack.lower()]
        if contradicted:
            _attribution_fail("forbidden_text", V_CONTRADICTORY,
                              "the recorded broker lines carry a diagnostic belonging to a "
                              "different refusal cause",
                              forbidden_present=contradicted, required=required_text)
        # Attribution: listener, attempt and the observation window the lines were taken over. These
        # are facts about *which* exchange produced the lines; a diagnostic with no attribution could
        # belong to any connection, including an unrelated one.
        #
        # Each refusal is reported under its own predicate name so a control can be read as having
        # failed for the reason it was mutated, rather than merely having failed. A silent generic
        # code would let an unrelated predicate failing stand in for the one under test.
        for field_path, expected in attribution_fields.items():
            actual_value = _lookup(observed, field_path)
            if actual_value in (None, ""):
                _attribution_fail(field_path, V_MISSING_CAUSAL,
                                  f"diagnostic evidence carries no {field_path} attribution",
                                  required=expected, actual=actual_value)
            elif actual_value != expected:
                _attribution_fail(field_path, V_CONTRADICTORY,
                                  f"diagnostic evidence is attributed to a different {field_path}",
                                  expected=expected, actual=actual_value)

        # The observation window must be *measured* and internally consistent: an interval whose end
        # is not beyond its start, or whose line count disagrees with the lines actually recorded,
        # does not establish that the lines were taken over a real interval.
        window_path = rule.get("window_field")
        if window_path:
            window = _lookup(observed, window_path)
            if not isinstance(window, dict):
                _attribution_fail("window", V_MISSING_CAUSAL,
                                  "diagnostic evidence carries no measured observation window",
                                  required=window_path, actual=window)
            else:
                start = window.get("from_log_offset")
                end = window.get("to_log_offset")
                spanned = window.get("byte_span")
                if not isinstance(start, int) or not isinstance(end, int):
                    _attribution_fail("window", V_MISSING_CAUSAL,
                                      "observation window boundaries are not measured integer "
                                      "log offsets", actual=window)
                elif end <= start:
                    _attribution_fail("window", V_CONTRADICTORY,
                                      "observation window ends at or before it starts, so it does "
                                      "not bound any observation", actual=window)
                elif isinstance(spanned, int) and spanned != end - start:
                    _attribution_fail("window", V_CONTRADICTORY,
                                      "observation window byte span disagrees with its own "
                                      "boundaries", actual=window)
                elif window.get("line_count") != len(text_lines):
                    _attribution_fail("window", V_CONTRADICTORY,
                                      "observation window line count disagrees with the lines "
                                      "actually recorded",
                                      window_lines=window.get("line_count"),
                                      recorded_lines=len(text_lines))

        # Positions are REQUIRED, and their absence is a refusal rather than a skipped check.
        #
        # The previous implementation only validated when the resolved value already happened to be a
        # list. Combined with the emitter publishing positions at `observed.diagnostic_line_offsets`
        # while this contract resolves `evidence.diagnostic_line_offsets`, the containment check
        # received nothing and passed silently: every real record bypassed the position requirement.
        # A check that disappears when its input is absent is not a check.
        offsets = rule.get("line_offsets_field")
        if offsets:
            source = record if record is not None else observed
            recorded_offsets = _lookup(source, offsets)
            window = _lookup(observed, window_path) if window_path else None
            if recorded_offsets in (None, "", [], {}):
                _attribution_fail("positions", V_MISSING_CAUSAL,
                                  "diagnostic evidence carries no measured line positions",
                                  required=offsets, actual=recorded_offsets)
            elif not isinstance(recorded_offsets, list):
                _attribution_fail("positions", V_MALFORMED_CONTROL,
                                  "diagnostic line positions are not a list of measured offsets",
                                  required=offsets, actual=type(recorded_offsets).__name__)
            else:
                # strictly typed: a position is a non-negative integer, and `True` is not 1
                bad_types = [o for o in recorded_offsets
                             if not isinstance(o, int) or isinstance(o, bool) or o < 0]
                if bad_types:
                    _attribution_fail("positions", V_MALFORMED_CONTROL,
                                      "diagnostic line positions are not strictly typed "
                                      "non-negative integers",
                                      offending=bad_types[:5])
                # one attributable position per diagnostic line
                elif len(recorded_offsets) != len(text_lines):
                    _attribution_fail("positions", V_CONTRADICTORY,
                                      "the number of measured positions does not equal the number "
                                      "of diagnostic lines it must attribute",
                                      positions=len(recorded_offsets), lines=len(text_lines))
                elif not isinstance(window, dict) \
                        or not isinstance(window.get("from_log_offset"), int) \
                        or not isinstance(window.get("to_log_offset"), int):
                    # containment is unprovable without a measured window, so it is a refusal
                    _attribution_fail("positions", V_MISSING_CAUSAL,
                                      "line positions cannot be checked against a window that is "
                                      "not measured", window=window)
                else:
                    lo, hi = window["from_log_offset"], window["to_log_offset"]
                    outside = [o for o in recorded_offsets if not (lo <= o < hi)]
                    if outside:
                        _attribution_fail("positions", V_CONTRADICTORY,
                                          "measured diagnostic line positions fall outside the "
                                          "claimed observation window",
                                          outside=outside[:5], window=[lo, hi])

        # Exact count: an equality, not a floor. A stale or duplicated record carrying more lines
        # than the claim describes is as wrong as one carrying fewer.
        expected_count = rule.get("expected_line_count")
        if isinstance(expected_count, int) and len(text_lines) != expected_count:
            _attribution_fail("count", V_CONTRADICTORY,
                              "recorded broker diagnostic count does not equal the claimed count",
                              expected=expected_count, actual=len(text_lines))

        minimum = rule.get("minimum_lines")
        if isinstance(minimum, int) and len(text_lines) < minimum:
            _attribution_fail("count", V_MISSING_CAUSAL,
                              "fewer recorded broker lines than the claim requires",
                              minimum=minimum, actual=len(text_lines))

        # A negative admission result is part of a diagnostic claim: a listener that emitted a
        # diagnostic *and* admitted the connection did not refuse it.
        for field_path, expected in (rule.get("negative_admission") or {}).items():
            actual_value = _lookup(observed, field_path)
            if actual_value is not expected:
                _attribution_fail("admission", V_CONTRADICTORY,
                                  f"negative admission is not established for {field_path}",
                                  expected=expected, actual=actual_value)

        verdict.content_scope.setdefault(cid, []).extend(predicate_names)
        return
    if kind == "case_substitution_detected":
        # F01. The contract for A7-R3R1-G04-CASES used ``fields_equal`` over the two collected
        # identity sets. That is the opposite of what the emitting test establishes: the test collects
        # ``test_case[A-1]``+``test_case[B-2]`` and then ``test_case[A-1]``+``test_case[C-3]``, and its
        # whole point is that the identities DIFFER while the cardinality stays equal, so only exact
        # identity reconciliation can refuse the substitution. Equality of the sets would have
        # demanded that no substitution occurred.
        #
        # The corrected predicates, all of which must hold:
        #   1. both collections are non-empty
        #   2. cardinalities are equal (so a count check cannot be what detects the swap)
        #   3. the exact identity sets differ (the substitution is real)
        #   4. the correct collection is accepted
        #   5. the substituted collection is refused
        left_field = rule.get("left_field", "good_nodes")
        right_field = rule.get("right_field", "swapped_nodes")
        accepted_field = rule.get("accepted_verdict_field", "good")
        refused_field = rule.get("refused_verdict_field", "swapped")
        refused_reason = rule.get("refused_reason", "MISSING_REQUIRED_TEST")
        left = _lookup(observed, left_field)
        right = _lookup(observed, right_field)
        problems: list[str] = []
        if not isinstance(left, list) or not left:
            problems.append(f"{left_field} is not a populated collection")
        if not isinstance(right, list) or not right:
            problems.append(f"{right_field} is not a populated collection")
        if problems:
            verdict.fail(V_MISSING_CAUSAL, cid, "; ".join(problems), left=left, right=right)
            return
        if len(left) != len(right):
            verdict.fail(V_CONTRADICTORY, cid,
                         "the two collections must have equal cardinality, otherwise the count "
                         "itself would detect the substitution and identity reconciliation is "
                         "untested",
                         left_count=len(left), right_count=len(right))
        if set(left) == set(right):
            verdict.fail(V_CONTRADICTORY, cid,
                         "the two collections carry identical case identities, so no substitution "
                         "occurred and the control establishes nothing",
                         identities=sorted(set(left)))
        accepted = _lookup(observed, accepted_field)
        refused = _lookup(observed, refused_field)
        if not isinstance(accepted, dict) or accepted.get("ok") is not True:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "the exact collection was not accepted", actual=accepted)
        if not isinstance(refused, dict) or refused.get("ok") is not False:
            verdict.fail(V_CONTRADICTORY, cid,
                         "the substituted collection was not refused", actual=refused)
        elif refused_reason:
            violations = [v for v in (refused.get("violations") or []) if isinstance(v, dict)]
            reasons = [v.get("code") for v in violations]
            if refused_reason not in reasons:
                verdict.fail(V_MISSING_CAUSAL, cid,
                             "the substituted collection was refused for a reason other than the "
                             "substituted case identity",
                             expected=refused_reason, actual=reasons)
            # M05-B. Naming the right reason code is not enough: a refusal that says
            # MISSING_REQUIRED_TEST while naming the *wrong* case satisfies every check above and
            # still attributes the defect to an identity that was never missing. The reported
            # missing/unexpected identities are reconciled against the exact set difference, which
            # is derivable from the two collections the record itself published.
            left_set, right_set = set(left), set(right)
            # A case the control declares but the substituted set omits must be reported missing.
            expected_reported_missing = {i for i in left_set - right_set}
            # A case present only by substitution was never declared, so it is unexpected, not
            # missing. Reporting it as missing would silently relabel a substitution.
            expected_reported_unexpected = {i for i in right_set - left_set}
            reported_missing = {v.get("subject") for v in violations
                                if v.get("code") == V_MISSING_REQUIRED_TEST}
            reported_unexpected = {v.get("subject") for v in violations
                                   if v.get("code") == V_UNEXPECTED_TEST}
            if expected_reported_missing:
                if reported_missing != expected_reported_missing:
                    verdict.fail(V_CONTRADICTORY, cid,
                                 "the refusal does not name exactly the missing case identities",
                                 expected=sorted(expected_reported_missing),
                                 actual=sorted(m for m in reported_missing if m))
            elif reported_missing - set(left_set):
                # Nothing was actually missing, so any missing claim names an unrelated identity.
                verdict.fail(V_CONTRADICTORY, cid,
                             "the refusal names missing identities unrelated to the substitution",
                             actual=sorted(reported_missing))
            if reported_unexpected != expected_reported_unexpected:
                verdict.fail(V_CONTRADICTORY, cid,
                             "the refusal does not name exactly the unexpected case identities",
                             expected=sorted(expected_reported_unexpected),
                             actual=sorted(u for u in reported_unexpected if u))
        return
    if kind == "collection_is_sorted":
        if not isinstance(value, list) or not value:
            verdict.fail(V_MISSING_CAUSAL, cid, f"{field_path} is not a populated collection")
        elif list(value) != sorted(value):
            verdict.fail(V_MISSING_CAUSAL, cid, f"{field_path} is not ordered as declared")
        return
    if kind == "collection_is_strict_subset":
        other = _lookup(observed, rule.get("of_field", ""))
        left = set(value or []) if isinstance(value, list) else set()
        right = set(other or []) if isinstance(other, list) else set()
        if not left or not right:
            # Two empty sets are vacuously "subset": requiring both populated is what makes the
            # containment claim mean something.
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "subset comparison needs two populated populations",
                         left=sorted(left), right=sorted(right))
        elif not (left < right):
            verdict.fail(V_CONTRADICTORY, cid,
                         f"{field_path} is not a strict subset of {rule.get('of_field')}",
                         unexpected=sorted(left - right), equal=left == right)
        return
    if kind == "fields_equal":
        left = _lookup(observed, rule.get("left_field", ""))
        right = _lookup(observed, rule.get("right_field", ""))
        if left in (None, "", [], {}) or right in (None, "", [], {}):
            verdict.fail(V_MISSING_CAUSAL, cid, "comparison needs two recorded values",
                         left=left, right=right)
        elif left != right:
            verdict.fail(V_CONTRADICTORY, cid, "the two recorded values must be equal",
                         left=left, right=right)
        return
    if kind == "fields_differ":
        left = _lookup(observed, rule.get("left_field", ""))
        right = _lookup(observed, rule.get("right_field", ""))
        if left in (None, "", [], {}) or right in (None, "", [], {}):
            verdict.fail(V_MISSING_CAUSAL, cid, "comparison needs two recorded values",
                         left=left, right=right)
        elif left == right:
            verdict.fail(V_CONTRADICTORY, cid,
                         "the two recorded values must differ but are identical",
                         left=left, right=right)
        return
    if kind == "every_row_field_is":
        rows = value
        if not isinstance(rows, list) or not rows:
            verdict.fail(V_MISSING_CAUSAL, cid, f"{field_path} lists no rows to check")
            return
        row_field = rule.get("row_field")
        want = rule.get("want")
        where_field = rule.get("where_row_field")
        where_value = rule.get("where_value")
        checked = 0
        for row in rows:
            if not isinstance(row, dict):
                verdict.fail(V_MANIFEST_MALFORMED, cid, "row is not an object")
                return
            if where_field is not None and row.get(where_field) != where_value:
                continue
            checked += 1
            if row.get(row_field) != want:
                verdict.fail(V_CONTRADICTORY, cid,
                             f"row {row.get('vector_id') or row.get('VECTOR_ID')!r} records "
                             f"{row_field}={row.get(row_field)!r}, expected {want!r}",
                             row=row.get("vector_id") or row.get("VECTOR_ID"))
                return
        if checked == 0:
            # Selecting nothing and then finding nothing wrong is the failure mode this rule exists
            # to prevent.
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"no row matched {where_field}={where_value!r}; the check was vacuous")
        return
    if kind == "declared_sum_matches_total":
        total = _lookup(observed, rule.get("total_field", ""))
        parts = [_lookup(observed, p) for p in rule.get("parts") or []]
        if not isinstance(total, int) or any(not isinstance(p, int) for p in parts):
            verdict.fail(V_MISSING_CAUSAL, cid, "declared total or parts are not integers",
                         total=total, parts=parts)
        elif sum(parts) != total:
            verdict.fail(V_CONTRADICTORY, cid,
                         "declared parts do not account for the declared total",
                         total=total, parts=parts, sum=sum(parts))
        return
    if kind == "exit_is_strictly_nonzero_integer":
        # F02-C. The affected contract applied ``non_admission`` to a process exit code with a
        # ``forbid`` list that no rule read, so nothing was enforced at all. A process exit is not an
        # admission, and "nonzero" must mean an actual integer: ``True`` is an int in Python and
        # ``"1"`` is a string, and neither is a measured exit status.
        #
        #   absent / None  -> the enclosing process exit was never observed
        #   True / False   -> a Boolean, not an exit status
        #   0              -> the process succeeded, which is the opposite of the intended refusal
        #   "1"            -> a string representation, not a measured exit
        exit_value = _lookup(observed, _rule_field(rule))
        if exit_value is None:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"{_rule_field(rule)} was not observed", actual=exit_value)
            return
        if isinstance(exit_value, bool):
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"{_rule_field(rule)} is a Boolean, not an exit status",
                         actual=exit_value, actual_type="bool")
            return
        if not isinstance(exit_value, int):
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"{_rule_field(rule)} is not an integer exit status",
                         actual=exit_value, actual_type=type(exit_value).__name__)
            return
        if exit_value == 0:
            verdict.fail(V_CONTRADICTORY, cid,
                         "control expects a causal failure but the process exited zero",
                         actual=exit_value)
            return
        forbidden = [v for v in (rule.get("forbid_exit_codes") or []) if v == exit_value]
        if forbidden:
            verdict.fail(V_CONTRADICTORY, cid,
                         "exit status is one the contract forbids as an unattributable failure",
                         actual=exit_value, forbidden=forbidden)
        return
    if kind == "exit_is_nonzero":
        if value in (None, 0):
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "the enclosing process did not exit nonzero", actual=value)
        return
    if kind == "text_names_field":
        text = value if isinstance(value, str) else ("" if value is None else str(value))
        if rule.get("names", "") not in text:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"recorded text does not name {rule.get('names')!r}",
                         actual=text[:300])
        return
    if kind == "text_does_not_name_field":
        text = value if isinstance(value, str) else ("" if value is None else str(value))
        if rule.get("names", "") in text:
            verdict.fail(V_CONTRADICTORY, cid,
                         f"recorded value names {rule.get('names')!r}, which attributes the outcome "
                         f"to the wrong field", actual=text[:300])
        return
    if kind == "text_starts_with":
        text = value if isinstance(value, str) else ("" if value is None else str(value))
        if not text.startswith(rule.get("prefix", "")):
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"recorded text does not start with {rule.get('prefix')!r}",
                         actual=text[:300])
        return
    if kind == "json_field_is":
        # The CLI prints its refusal as JSON. Reading a *field* keeps the claim tied to the record
        # rather than to a substring a message could contain by accident.
        parsed: Any = None
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except ValueError:
                try:
                    parsed = json.loads(value[value.index("{"):value.rindex("}") + 1])
                except (ValueError, IndexError):
                    parsed = None
        elif isinstance(value, dict):
            parsed = value
        if not isinstance(parsed, dict):
            verdict.fail(V_MISSING_CAUSAL, cid, "recorded output is not parseable JSON")
            return
        actual = _lookup(parsed, rule.get("json_field", ""))
        if actual != rule.get("want"):
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"printed record reports {rule.get('json_field')}={actual!r}",
                         expected=rule.get("want"), actual=actual)
        return
    if kind == "nonempty_string":
        # A principal, topic or reason asserted as a string must actually be a non-empty string.
        # Truthiness accepted 1 and True as "a principal"; this does not.
        if not isinstance(value, str) or not value:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"required observation {field_path} is not a non-empty string",
                         actual=value, actual_type=type(value).__name__)
        return
    if kind == "observed_value_is":
        # Exact value with the exact type. ``required_observations`` compares with ``!=``, under
        # which True == 1; a stage, code or count asserted as a number must not be satisfiable by a
        # Boolean, and a Boolean claim must not be satisfiable by 1.
        want = rule.get("want")
        if type(value) is not type(want) or value != want:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"required observation {field_path} is not {want!r}",
                         expected=want, actual=value,
                         actual_type=type(value).__name__,
                         expected_type=type(want).__name__)
        return
    if kind == "identity_object_is":
        # A receiver-identity claim is an object with typed fields and a verified TLS state, not a
        # Boolean. Reading ``worker.final_validation is True`` accepted any truthy value, including
        # a string, so the identity the control is about was never actually checked.
        obj = value
        if not isinstance(obj, dict) or not obj:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"{field_path} is not a populated identity object", actual=obj)
            return
        problems = []
        for name, type_name in (rule.get("require_fields") or {}).items():
            actual = obj.get(name)
            py_type = {"int": int, "str": str, "bool": bool}.get(type_name)
            if py_type is None:
                verdict.fail(V_MANIFEST_MALFORMED, cid,
                             f"unknown identity field type {type_name!r}")
                return
            if py_type is bool:
                ok = isinstance(actual, bool)
            elif py_type is int:
                ok = isinstance(actual, int) and not isinstance(actual, bool)
            else:
                ok = isinstance(actual, str) and bool(actual)
            if not ok:
                problems.append(f"{name} is not a {type_name} (actual {actual!r})")
        tls = obj.get("tls")
        if not isinstance(tls, dict):
            problems.append("tls is not an object")
        else:
            for key, want in (rule.get("tls_require") or {}).items():
                if tls.get(key) != want:
                    problems.append(f"tls.{key}={tls.get(key)!r} != {want!r}")
        if problems:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"{field_path} is not the required receiver identity",
                         problems=problems)
        return
    if kind == "wiretap_retransmission":
        # Q01. The retransmission claim is read from the ordered wiretap, not from two loose
        # booleans a producer could type. Required, in order: an original client PUBLISH, a dropped
        # server PUBACK for that packet id, a connection cut and a re-established session, then a
        # client PUBLISH with DUP set on the *same* packet id and the *same* payload digest.
        # The wiretap travels through the recorder's existing ``evidence`` interface, a sibling of
        # ``observed``; reading only ``observed`` made a recorded tap look absent.
        events = _lookup(record if record is not None else observed, field_path)
        events = events if isinstance(events, list) else []
        if not events:
            verdict.fail(V_MISSING_CAUSAL, cid, "no wiretap events were recorded", actual=value)
            return
        ordered = [e for e in events if isinstance(e, dict)]
        seq = [e.get("seq") for e in ordered]
        if seq != sorted(x for x in seq if isinstance(x, int)):
            verdict.fail(V_MISSING_CAUSAL, cid, "wiretap events are not in recorded order",
                         seq=seq)
            return

        def _first(pred):
            return next((e for e in ordered if pred(e)), None)

        original = _first(lambda e: e.get("dir") == "c2s" and e.get("type") == "PUBLISH"
                          and e.get("dup") is False)
        if original is None:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "wiretap records no original non-DUP client PUBLISH")
            return
        dropped = _first(lambda e: e.get("dir") == "s2c" and e.get("type") == "PUBACK"
                         and e.get("dropped") is True
                         and e.get("mid") == original.get("mid"))
        if dropped is None:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "wiretap records no dropped server PUBACK for the original packet id",
                         mid=original.get("mid"))
            return
        if not any(e.get("event") == "client_connection_cut" for e in ordered):
            verdict.fail(V_MISSING_CAUSAL, cid, "wiretap records no connection cut")
            return
        resumed = _first(lambda e: e.get("type") == "CONNACK"
                         and e.get("session_present") is True)
        if resumed is None:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "wiretap records no re-established session with session_present=true")
            return
        repeats = [e for e in ordered if e.get("dir") == "c2s"
                   and e.get("type") == "PUBLISH" and e.get("dup") is True]
        if not repeats:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "wiretap records no DUP client PUBLISH after the reconnect")
            return
        repeat = repeats[0]
        if repeat.get("seq") is not None and resumed.get("seq") is not None \
                and repeat["seq"] < resumed["seq"]:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "the DUP PUBLISH precedes the re-established session")
            return
        if repeat.get("mid") != original.get("mid"):
            verdict.fail(V_CONTRADICTORY, cid,
                         "the retransmitted publish uses a different packet id",
                         original_mid=original.get("mid"), repeat_mid=repeat.get("mid"))
            return
        if repeat.get("payload_sha256") != original.get("payload_sha256"):
            verdict.fail(V_CONTRADICTORY, cid,
                         "the retransmitted publish carries different payload bytes",
                         original_sha=original.get("payload_sha256"),
                         repeat_sha=repeat.get("payload_sha256"))
            return
        return
    if kind == "mapping_exact_keys":
        # A fixed case population is a mapping with exactly the declared keys. An omitted case and
        # an invented case are both refusals; a list would silently reorder and duplicate.
        keys = list(rule.get("keys") or [])
        if not isinstance(value, dict):
            verdict.fail(V_MISSING_CAUSAL, cid, f"{field_path} is not a mapping", actual=value)
            return
        actual_keys = set(value)
        if actual_keys != set(keys):
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"{field_path} does not carry exactly the declared case population",
                         missing=sorted(set(keys) - actual_keys),
                         unexpected=sorted(actual_keys - set(keys)))
            return
        if any(not isinstance(v, dict) or not v for v in value.values()):
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"{field_path} has a case that is not a populated record")
            return
        return
    if kind == "mapping_entry_field_is":
        key = rule.get("key")
        row = value.get(key) if isinstance(value, dict) else None
        if not isinstance(row, dict):
            verdict.fail(V_MISSING_CAUSAL, cid, f"{field_path}.{key} is absent", actual=row)
            return
        row_field = rule.get("row_field")
        want = rule.get("want")
        actual = row.get(row_field)
        if type(actual) is not type(want) or actual != want:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"{field_path}.{key}.{row_field} is not {want!r}",
                         expected=want, actual=actual,
                         actual_type=type(actual).__name__,
                         expected_type=type(want).__name__)
        return
    if kind == "denial_population":
        # The exact denial population: each declared case refused with the declared broker code
        # and not delivered. Code 16 is not a denial, and a delivered row is not a refusal.
        keys = list(rule.get("keys") or [])
        if not isinstance(value, dict):
            verdict.fail(V_MISSING_CAUSAL, cid, f"{field_path} is not a mapping", actual=value)
            return
        actual_keys = set(value)
        if actual_keys != set(keys):
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "the denial population is not exactly the declared one",
                         missing=sorted(set(keys) - actual_keys),
                         unexpected=sorted(actual_keys - set(keys)))
            return
        code_field = rule.get("code_field", "puback_reason_code")
        delivered_field = rule.get("delivered_field", "delivered")
        want_code = rule.get("want_code")
        problems = []
        for key in keys:
            row = value.get(key) or {}
            code = row.get(code_field)
            if code != want_code:
                problems.append(f"{key} carries {code_field}={code!r}, expected {want_code!r}")
            if row.get(delivered_field) is not False:
                problems.append(f"{key} records {delivered_field}={row.get(delivered_field)!r}, "
                                "expected a measured False")
        if problems:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         "the denial population is not entirely refused as declared",
                         problems=problems)
        return
    if kind == "row_field_equals_field":
        rows = value if isinstance(value, list) else []
        if not rows:
            verdict.fail(V_MISSING_CAUSAL, cid, f"{field_path} lists no rows to check")
            return
        a = rule.get("row_field_a")
        b = rule.get("row_field_b")
        for row in rows:
            if not isinstance(row, dict):
                verdict.fail(V_MANIFEST_MALFORMED, cid, "row is not an object")
                return
            left, right = _lookup(row, a), _lookup(row, b)
            if left != right:
                verdict.fail(V_CONTRADICTORY, cid,
                             f"row {row.get('vector_id') or row.get('VECTOR_ID')!r} records "
                             f"{a}={left!r} but {b}={right!r}",
                             row=row.get("vector_id") or row.get("VECTOR_ID"))
                return
        return
    if kind == "row_field_is_boolean":
        rows = value if isinstance(value, list) else []
        if not rows:
            verdict.fail(V_MISSING_CAUSAL, cid, f"{field_path} lists no rows to check")
            return
        row_field = rule.get("row_field")
        for row in rows:
            if not isinstance(row, dict):
                verdict.fail(V_MANIFEST_MALFORMED, cid, "row is not an object")
                return
            actual = _lookup(row, row_field)
            if not isinstance(actual, bool):
                verdict.fail(V_MISSING_CAUSAL, cid,
                             f"row {row.get('vector_id') or row.get('VECTOR_ID')!r} records "
                             f"{row_field} as {type(actual).__name__}, expected bool",
                             row=row.get("vector_id") or row.get("VECTOR_ID"))
                return
        return
    if kind == "row_field_is_string":
        rows = value if isinstance(value, list) else []
        if not rows:
            verdict.fail(V_MISSING_CAUSAL, cid, f"{field_path} lists no rows to check")
            return
        row_field = rule.get("row_field")
        for row in rows:
            if not isinstance(row, dict):
                verdict.fail(V_MANIFEST_MALFORMED, cid, "row is not an object")
                return
            actual = _lookup(row, row_field)
            if not isinstance(actual, str) or not actual:
                verdict.fail(V_MISSING_CAUSAL, cid,
                             f"row {row.get('vector_id') or row.get('VECTOR_ID')!r} records "
                             f"{row_field} as {type(actual).__name__}, expected a non-empty string",
                             row=row.get("vector_id") or row.get("VECTOR_ID"))
                return
        return
    if kind == "collection_equals":
        # Exact ordered population. Distinct from ``empty_collection`` and from a subset check: a
        # count, a membership flag or an unordered set cannot express "exactly these rows".
        want = list(rule.get("values") or [])
        if not isinstance(value, list) or list(value) != want:
            verdict.fail(V_MISSING_CAUSAL, cid,
                         f"{field_path} is not exactly the declared population",
                         expected=want, actual=value)
        return
    verdict.fail(V_MANIFEST_MALFORMED, cid, f"unknown semantic rule {kind!r}")


def _lookup(observed: dict[str, Any], dotted: str) -> Any:
    """Resolve ``a.b.c`` and ``list[0].field`` style paths without raising.

    The separator is ambiguous: a *literal key* can contain a dot (``cases.current_live`` is often a
    single key, because the tests build their case labels as one identifier). Splitting unconditionally
    made such a path unresolvable, so a record that genuinely carried ``{"cases.current_live": ...}``
    was reported as missing its observation. Resolution therefore tries the longest literal key at each
    step before descending: the composed key wins where it exists, and a nested descent is used only
    when no composed key matches. Both spellings are supported, so neither is silently preferred.
    """
    if not isinstance(observed, dict) or not dotted:
        return None if not isinstance(observed, dict) else observed.get(dotted)
    remaining = dotted
    cur: Any = observed
    while remaining:
        # longest literal prefix first: "cases.current_live.admitted" must look for the key
        # "cases.current_live" before it looks for "cases".
        pieces = remaining.split(".")
        matched = False
        for take in range(len(pieces), 0, -1):
            candidate = ".".join(pieces[:take])
            m = re.fullmatch(r"([^\[]*)((?:\[\d+\])*)", candidate)
            name, indexes = (m.group(1), m.group(2)) if m else (candidate, "")
            if isinstance(cur, dict) and name in cur:
                cur = cur[name]
                for idx in re.findall(r"\[(\d+)\]", indexes):
                    if not isinstance(cur, list) or int(idx) >= len(cur):
                        return None
                    cur = cur[int(idx)]
                remaining = ".".join(pieces[take:])
                matched = True
                break
        if not matched:
            return None
    return cur


def overall(
    collection: Verdict, controls: Verdict, *, exit_code: int,
    exit_code_path: Path | None, extra_verdicts: Iterable[Verdict] = (),
) -> Verdict:
    """Combine stage verdicts with the producer's own exit status.

    A zero producer exit does not rescue a failed semantic check, and a nonzero producer exit is
    never overridden by a hopeful verifier result.

    ``extra_verdicts`` carries *independent* contributions such as the evidence verdict. Callers
    previously passed the control verdict in both positional slots, which made the collection
    verdict unable to affect the outcome at all. Contributions are now additive and none of them can
    be absorbed into another.
    """
    extras = list(extra_verdicts)
    combined = Verdict()
    combined.violations = collection.violations + controls.violations
    for extra in extras:
        combined.violations = combined.violations + extra.violations
    combined.checked_controls = controls.checked_controls
    # Identity of the population is carried through the combination, so a combined verdict can
    # still name what was judged rather than only how many.
    combined.checked_control_ids = list(controls.checked_control_ids)
    combined.checked_evidence = controls.checked_evidence
    if exit_code != 0:
        combined.fail(V_FAILED_CONTROL, "producer",
                      f"test producer exited {exit_code}", exit_code=exit_code)
    if exit_code_path is not None:
        raw = exit_code_path.read_text(encoding="utf-8").strip() if exit_code_path.is_file() else ""
        if raw != str(exit_code):
            combined.fail(V_CONTRADICTORY, "producer",
                          "child-written exit file disagrees with the independently observed exit",
                          observed=exit_code, child_written=raw or None)
    combined.reasons = sorted({v.code for v in combined.violations})
    combined.ok = not combined.violations
    return combined


def main(argv: list[str] | None = None) -> int:
    import sys

    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print("usage: python3 -m a7h.r3_verify <spec.json>", file=sys.stderr)
        return 64
    spec = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    manifest = load_manifest(Path(spec["manifest_path"]))
    run_dir = Path(spec["run_dir"])

    verdicts: list[Verdict] = []
    if spec.get("collection_stdout_path"):
        text = Path(spec["collection_stdout_path"]).read_text(encoding="utf-8", errors="replace")
        v, _ = reconcile_collection(text, manifest)
        verdicts.append(v)
    controls_json = json.loads(Path(spec["controls_json_path"]).read_text(encoding="utf-8"))
    verdicts.append(verify_controls(
        manifest=manifest, controls_json=controls_json, run_dir=run_dir,
        expected_candidate=spec["expected_candidate"],
        expected_tree=spec.get("expected_candidate_tree"),
        expected_run_id=spec.get("expected_run_id"),
        expected_invocation_id=spec.get("expected_invocation_id"),
    ))
    final = overall(
        verdicts[0] if len(verdicts) > 1 else Verdict(ok=True),
        verdicts[-1],
        exit_code=int(spec.get("producer_exit", 0)),
        exit_code_path=Path(spec["producer_exit_path"]) if spec.get("producer_exit_path") else None,
    )
    print(json.dumps(final.as_dict(), indent=2))
    return final.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
