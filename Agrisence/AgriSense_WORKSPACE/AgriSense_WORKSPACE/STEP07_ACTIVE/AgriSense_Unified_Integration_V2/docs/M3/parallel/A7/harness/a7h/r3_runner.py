"""A7-CP01-R3-D/E/F: the connected authoritative-capable runner core.

This module is the single orchestration object used by *all* three entry paths, so the causal failure
controls cannot be "disconnected demonstrations": they drive the same ``Runner`` that the bounded
readiness path drives.

Three properties matter and are enforced structurally rather than by convention:

1. A mandatory stage failure can never be erased by a later success. ``RunLedger.ok`` is the
   conjunction of every executed stage, and stages are only ever appended.
2. Downstream dispatch is gated on the ledger, and ``observed`` records which stages were actually
   invoked, so "downstream work was prevented" is a fact in the execution history rather than a
   boolean the caller asserts.
3. Fault injection marks the run as a negative control. Such a run can never certify success and can
   never write into a publication target, so a fault cannot accidentally publish an invalid result.

Modes:
    host-only    no broker, no namespace, no runtime-dependent dispatch
    readiness    bounded R3 readiness; approved finite population only
    authoritative  remains fail-closed pending explicit Central R4 authorization
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

# ---------------------------------------------------------------------------
# stage identifiers (exactly the R3-D1 mandatory set, plus runner-engineering extras)
# ---------------------------------------------------------------------------
ST_ENTRY_GATE = "ENTRY_GATE"
ST_RUNTIME_QUALIFICATION = "RUNTIME_QUALIFICATION"
ST_ADAPTER_BUILD = "ADAPTER_BUILD"
ST_NAMESPACE_SETUP = "NAMESPACE_SETUP"
#: Isolation evidence is a distinct property from namespace creation, so it gets a distinct stage
#: name. Sharing ``NAMESPACE_SETUP`` made the ledger show the same stage twice and hid the isolation
#: verdict entirely from the recorded outcome.
ST_ISOLATION_EVIDENCE = "ISOLATION_EVIDENCE"
ST_TEST_COLLECTION = "TEST_COLLECTION"
ST_TEST_PRODUCER = "TEST_PRODUCER"
ST_PRODUCER_WRAPPER = "PRODUCER_WRAPPER"
ST_LOGGER = "LOGGER"
#: Building an adapter and *loading* it are different properties. A build-only stage certified a
#: plugin the broker never mapped, so the binding of the loaded artifact gets its own stage.
ST_LOADED_ADAPTER_BINDING = "LOADED_ADAPTER_BINDING"
ST_POST_REPO_INTEGRITY = "POST_EXECUTION_REPOSITORY_INTEGRITY"
ST_POST_RUNTIME_INTEGRITY = "POST_EXECUTION_RUNTIME_INTEGRITY"
ST_SEMANTIC_VERIFIER = "SEMANTIC_VERIFIER"
ST_PROCESS_CLEANUP = "PROCESS_CLEANUP"
ST_LISTENER_CLEANUP = "LISTENER_CLEANUP"
ST_EVIDENCE_SCREENING = "EVIDENCE_SCREENING"
ST_PHASE_A = "PHASE_A"
ST_EVIDENCE_COPY = "EVIDENCE_COPY"
ST_MANIFEST_COMPLETENESS = "MANIFEST_COMPLETENESS"
ST_COMMITTED_ARTIFACT_VERIFICATION = "COMMITTED_ARTIFACT_VERIFICATION"
ST_ENCLOSING_PROCESS = "ENCLOSING_PROCESS"

#: Order matters: a stage may only run after every stage before it that is mandatory succeeded.
READINESS_STAGES: tuple[str, ...] = (
    ST_ENTRY_GATE,
    ST_RUNTIME_QUALIFICATION,
    ST_ADAPTER_BUILD,
    ST_NAMESPACE_SETUP,
    ST_TEST_COLLECTION,
    ST_TEST_PRODUCER,
    ST_PRODUCER_WRAPPER,
    ST_LOGGER,
    ST_LOADED_ADAPTER_BINDING,
    # Integrity is confirmed before the results are certified: a result whose source or runtime
    # changed underneath it must not be semantically verified as if it were attributable.
    ST_POST_REPO_INTEGRITY,
    ST_POST_RUNTIME_INTEGRITY,
    ST_SEMANTIC_VERIFIER,
    ST_PROCESS_CLEANUP,
    ST_LISTENER_CLEANUP,
    ST_EVIDENCE_SCREENING,
    ST_EVIDENCE_COPY,
    ST_MANIFEST_COMPLETENESS,
    ST_COMMITTED_ARTIFACT_VERIFICATION,
    ST_ENCLOSING_PROCESS,
)

HOST_ONLY_STAGES: tuple[str, ...] = (
    ST_ENTRY_GATE,
    ST_TEST_COLLECTION,
    ST_TEST_PRODUCER,
    ST_SEMANTIC_VERIFIER,
    ST_EVIDENCE_SCREENING,
    ST_EVIDENCE_COPY,
    ST_MANIFEST_COMPLETENESS,
    ST_ENCLOSING_PROCESS,
)

# ---------------------------------------------------------------------------
# finite fault points (reviewed fixtures only; never caller shell)
# ---------------------------------------------------------------------------
FAULTS: tuple[str, ...] = (
    "NONE",
    "FAILED_ADAPTER_BUILD",
    "FAILED_NAMESPACE_SETUP",
    "FAILED_TEST_PRODUCER",
    "FAILED_OR_MISSING_VERIFIER_RESULT",
    "MISSING_REQUIRED_CONTROL",
    "FAILED_POST_RUN_INTEGRITY_CHECK",
    "FAILED_CLEANUP",
    "FAILED_SCREENING",
    "FAILED_EVIDENCE_COPY",
    "MISSING_MANIFEST_LISTED_ARTIFACT",
    "CONTRADICTORY_CHILD_AND_WRAPPER_RESULTS",
    # R3-R1 additions: each covers a mandatory predicate Central identified as unexercised.
    "FAILED_ENTRY_PREREQUISITE",
    "MISSING_PRODUCER_LOG",
    "MISSING_REQUIRED_CONTROL_EVIDENCE",
    "FAILED_MANDATORY_POSTCONDITION",
    "MISSING_COMMITTED_ARTIFACT",
    "ISOLATION_PREREQUISITE_MISSING",
    "UNCONTROLLED_IMPORT_PATH",
    "FAILED_POST_RUN_RUNTIME_FREEZE",
)

#: A fault that is injected downstream of a stage must not have executed.
DOWNSTREAM_OF: dict[str, tuple[str, ...]] = {
    "FAILED_ADAPTER_BUILD": (ST_ADAPTER_BUILD,),
    "FAILED_NAMESPACE_SETUP": (ST_NAMESPACE_SETUP,),
    "FAILED_TEST_PRODUCER": (ST_TEST_PRODUCER,),
    "FAILED_OR_MISSING_VERIFIER_RESULT": (ST_SEMANTIC_VERIFIER,),
    "MISSING_REQUIRED_CONTROL": (ST_SEMANTIC_VERIFIER,),
    "FAILED_POST_RUN_INTEGRITY_CHECK": (ST_POST_REPO_INTEGRITY,),
    "FAILED_CLEANUP": (ST_PROCESS_CLEANUP,),
    "FAILED_SCREENING": (ST_EVIDENCE_SCREENING,),
    "FAILED_EVIDENCE_COPY": (ST_EVIDENCE_COPY,),
    "MISSING_MANIFEST_LISTED_ARTIFACT": (ST_MANIFEST_COMPLETENESS,),
    "CONTRADICTORY_CHILD_AND_WRAPPER_RESULTS": (ST_PRODUCER_WRAPPER,),
    "FAILED_ENTRY_PREREQUISITE": (ST_ENTRY_GATE,),
    "MISSING_PRODUCER_LOG": (ST_LOGGER,),
    "MISSING_REQUIRED_CONTROL_EVIDENCE": (ST_SEMANTIC_VERIFIER,),
    "FAILED_MANDATORY_POSTCONDITION": (ST_POST_REPO_INTEGRITY,),
    "MISSING_COMMITTED_ARTIFACT": (ST_COMMITTED_ARTIFACT_VERIFICATION,),
    "ISOLATION_PREREQUISITE_MISSING": (ST_NAMESPACE_SETUP,),
    "UNCONTROLLED_IMPORT_PATH": (ST_ENTRY_GATE,),
    "FAILED_POST_RUN_RUNTIME_FREEZE": (ST_POST_RUNTIME_INTEGRITY,),
    "ADAPTER_NOT_LOADED_BY_BROKER": (ST_LOADED_ADAPTER_BINDING,),
    "ADAPTER_SOURCE_MISSING": (ST_ADAPTER_BUILD,),
    "NO_BUILT_ADAPTER": (ST_LOADED_ADAPTER_BINDING,),
}

#: Stages that are cleanup or diagnostics. They are still executed after an earlier failure, because
#: leaving a broker running or discarding diagnostics would be worse than stopping.
SAFE_AFTER_FAILURE = {ST_PROCESS_CLEANUP, ST_LISTENER_CLEANUP}


class StageRefused(RuntimeError):
    """Raised when a stage is not reachable because a mandatory predecessor failed."""

    def __init__(self, stage: str, blocked_by: str, reason: str):
        super().__init__(f"{stage} refused: blocked by {blocked_by} ({reason})")
        self.stage = stage
        self.blocked_by = blocked_by
        self.reason = reason


@dataclass
class Stage:
    name: str
    action: Callable[["Runner"], "StageOutcome"]
    mandatory: bool = True

    #: Permitted to run even when a mandatory predecessor failed (cleanup / diagnostics only).
    runs_after_failure: bool = False


@dataclass
class StageOutcome:
    stage: str
    attempted: bool
    exit_code: int
    ok: bool
    reason: str = ""
    detail: str = ""
    child_exit: int | None = None
    wrapper_exit: int | None = None
    observed: dict[str, Any] = field(default_factory=dict)
    invoked_utc: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "attempted": self.attempted,
            "exit_code": self.exit_code,
            "ok": self.ok,
            "reason": self.reason,
            "detail": self.detail,
            "child_exit": self.child_exit,
            "wrapper_exit": self.wrapper_exit,
            "observed": self.observed,
            "invoked_utc": self.invoked_utc,
        }


@dataclass
class RunLedger:
    """Append-only record of stage outcomes for one run."""

    mode: str
    run_id: str
    fault: str = "NONE"
    candidate: str = ""
    outcomes: list[StageOutcome] = field(default_factory=list)
    #: Stages that were actually invoked, in order. This is the observable execution history.
    invoked: list[str] = field(default_factory=list)
    #: Stages that were refused because a mandatory predecessor had failed.
    prevented: list[str] = field(default_factory=list)

    @property
    def fault_injected(self) -> bool:
        return self.fault not in (None, "", "NONE")

    @property
    def first_failed(self) -> StageOutcome | None:
        for o in self.outcomes:
            if o.attempted and not o.ok:
                return o
        return None

    @property
    def mandatory_ok(self) -> bool:
        failed = {o.stage for o in self.outcomes if o.attempted and not o.ok}
        return not failed

    def record(self, outcome: StageOutcome) -> StageOutcome:
        self.outcomes.append(outcome)
        if outcome.attempted:
            self.invoked.append(outcome.stage)
        return outcome

    def refuse(self, stage: str, blocked_by: str, reason: str) -> None:
        self.prevented.append(stage)

    @property
    def prevented_stages(self) -> list[str]:
        """Stages recorded as prevented by an earlier mandatory failure."""
        return list(self.prevented)

    def as_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "run_id": self.run_id,
            "candidate": self.candidate,
            "fault_injected": self.fault_injected,
            "fault": self.fault,
            "mandatory_ok": self.mandatory_ok,
            "invoked_stages": list(self.invoked),
            "prevented_stages": list(self.prevented),
            "outcomes": [o.as_dict() for o in self.outcomes],
        }

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.as_dict(), indent=2) + "\n", encoding="utf-8")


# Internal construction capability. The trusted factory is the only production issuer.
# This is an integration boundary, not a defence against arbitrary Python code execution.
_EVALUATED_AUTHORITY_SEAL = object()


@dataclass(frozen=True)
class _EvaluatedAuthoritativeConstruction:
    seal: object
    candidate: str
    tree: str
    run_id: str
    run_dir: Path
    manifest_sha256: str
    inventory_sha256: str
    population: tuple[str, ...]


class Runner:
    """Runs an ordered stage list under mandatory-failure enforcement."""

    @classmethod
    def from_authoritative_assignment(cls, *, assignment, manifest_path: Path,
                                      run_dir: Path, fault: str = "NONE") -> "Runner":
        """Construct only from the actual existing authority and live preconditions.

        No caller-supplied decision, callback or Boolean can grant this capability.
        Re-evaluate at the construction boundary, using the existing trusted CLI
        predicates. The separate entry gate and stages remain unchanged.
        """
        from . import r3_cli, private_root, r3_gate
        import hashlib

        if fault != "NONE":
            raise ValueError("fault injection is not permitted in authoritative mode")
        if (type(assignment) is not r3_gate.Assignment
                or assignment.mode != "authoritative"
                or assignment.approved_execution_mode != "authoritative"
                or assignment.derived):
            raise PermissionError("authoritative construction requires explicit authoritative assignment")
        run_dir = Path(run_dir)
        if os.environ.get("A7_REPO_ROOT") != assignment.repository:
            raise PermissionError("authoritative construction repository binding mismatch")
        if (str(run_dir) != assignment.fresh_run_assignment
                or run_dir.name != assignment.run_id
                or os.environ.get("A7_RUN_ROOT") != str(run_dir)
                or os.environ.get("A7_TOOLCHAIN_ROOT") != assignment.private_runtime_assignment):
            raise PermissionError("authoritative construction run/runtime binding mismatch")
        private_root.validate_root(str(run_dir), "run")
        private_root.validate_root(assignment.private_runtime_assignment, "toolchain")
        manifest_path = Path(manifest_path)
        manifest_digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        if manifest_digest != assignment.control_manifest_sha256:
            raise PermissionError("authoritative construction manifest binding mismatch")
        selectors = tuple(r3_cli.selector_specification(
            "authoritative", manifest_path=manifest_path)["selectors"])
        if not selectors or tuple(assignment.population) != selectors:
            raise PermissionError("authoritative construction selector binding mismatch")
        allowed, reason, detail = r3_cli._authoritative_authorized(
            assignment=assignment, manifest_path=manifest_path)
        if allowed is not True or reason != "AUTHORIZED" or detail.get("problems"):
            raise PermissionError("authoritative construction authorization refused: " + reason)
        preconditions = r3_cli._authoritative_preconditions(
            assignment=assignment, manifest_path=manifest_path)
        checks = preconditions.get("checks") or {}
        if (preconditions.get("authorized") is not True
                or preconditions.get("decision") != "AUTHORIZED"
                or preconditions.get("unconditional_literal") is not False
                or preconditions.get("decided_by") != "evaluated mandatory preconditions"
                or preconditions.get("failed") != []
                or len(checks) != preconditions.get("mandatory_check_count")
                or not checks or any(c.get("ok") is not True for c in checks.values())):
            raise PermissionError("authoritative construction mandatory preconditions refused")
        observed = detail.get("inventory_observed") or {}
        inventory_digest = observed.get("inventory_sha256")
        if (not inventory_digest or observed.get("candidate_head") != assignment.candidate_head
                or observed.get("candidate_tree") != assignment.candidate_tree):
            raise PermissionError("authoritative construction authority inventory binding mismatch")
        context = _EvaluatedAuthoritativeConstruction(
            _EVALUATED_AUTHORITY_SEAL, assignment.candidate_head, assignment.candidate_tree,
            assignment.run_id, run_dir, manifest_digest, inventory_digest, selectors)
        return cls(mode="authoritative", run_id=assignment.run_id,
                   candidate=assignment.candidate_head, run_dir=run_dir, fault=fault,
                   _evaluated_authority=context)

    def __init__(self, *, mode: str, run_id: str, candidate: str, run_dir: Path,
                 fault: str = "NONE", faults_enabled: bool = True,
                 _evaluated_authority: _EvaluatedAuthoritativeConstruction | None = None):
        if fault not in FAULTS:
            raise ValueError(f"unknown finite fault {fault!r}")
        if mode == "authoritative" and fault not in ("NONE",):
            raise ValueError("fault injection is not permitted in authoritative mode")
        if mode == "authoritative":
            if (type(_evaluated_authority) is not _EvaluatedAuthoritativeConstruction
                    or _evaluated_authority.seal is not _EVALUATED_AUTHORITY_SEAL
                    or _evaluated_authority.candidate != candidate
                    or _evaluated_authority.run_id != run_id
                    or _evaluated_authority.run_dir != Path(run_dir)):
                raise PermissionError(
                    "authoritative mode requires explicit Central R4 authorization and is fail closed "
                    "during R3")
            self._evaluated_authority = _evaluated_authority
        self.mode = mode
        self.run_dir = run_dir
        #: The candidate identity stages attribute their observations to. Exposed directly because a
        #: stage must be able to hand it to a child process without reaching into the ledger.
        self.candidate = candidate
        self.candidate_tree = (_evaluated_authority.tree if mode == "authoritative" else "")
        self.ledger = RunLedger(mode=mode, run_id=run_id, fault=fault, candidate=candidate)
        self._fault = fault
        self._faults_enabled = faults_enabled
        #: set by a stage action to publish extra artefacts
        self.context: dict[str, Any] = {}

    # -- fault plumbing --------------------------------------------------
    def fault_is(self, name: str) -> bool:
        return self._faults_enabled and self._fault == name

    # -- execution -------------------------------------------------------
    def run_stage(self, stage: Stage) -> StageOutcome:
        name = stage.name
        failed_before = self.ledger.first_failed
        if failed_before is not None and not (stage.runs_after_failure
                                              or name in SAFE_AFTER_FAILURE):
            self.ledger.refuse(name, failed_before.stage, failed_before.reason)
            return StageOutcome(stage=name, attempted=False, exit_code=0, ok=False,
                                reason="DOWNSTREAM_PREVENTED",
                                detail=f"blocked by mandatory failure in {failed_before.stage}",
                                invoked_utc=_utc())
        try:
            outcome = stage.action(self)
        except StageRefused:
            raise
        except Exception as exc:  # recorded, never hidden
            outcome = StageOutcome(stage=name, attempted=True, exit_code=1, ok=False,
                                   reason=f"{type(exc).__name__}", detail=str(exc)[:600],
                                   invoked_utc=_utc())
        if not outcome.invoked_utc:
            outcome.invoked_utc = _utc()
        self.ledger.record(outcome)
        return outcome

    def run(self, stages: Sequence[Stage]) -> RunLedger:
        for stage in stages:
            self.run_stage(stage)
        return self.ledger

    # -- certification ---------------------------------------------------
    def certify(self) -> tuple[bool, str]:
        """Decide whether this run may be presented as a successful bounded readiness result."""
        # A mandatory failure is reported first because it is the more specific and more useful
        # fact. Fault-injected runs are refused regardless, both here and by the flag below.
        if not self.ledger.mandatory_ok:
            failed = self.ledger.first_failed
            return False, f"MANDATORY_STAGE_FAILED:{failed.stage if failed else 'unknown'}"
        if self.ledger.fault_injected:
            return False, "FAULT_INJECTED_RUN_IS_A_NEGATIVE_CONTROL"
        unattempted = [
            o.stage for o in self.ledger.outcomes if not o.attempted
        ]
        if unattempted:
            return False, f"MANDATORY_STAGE_NOT_EXECUTED:{','.join(sorted(unattempted))}"
        return True, "OK"

    def enclosing_exit(self) -> int:
        ok, _ = self.certify()
        return 0 if ok else 1


def _utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# ---------------------------------------------------------------------------
# small reusable stage actions
# ---------------------------------------------------------------------------
def shell_stage(name: str, argv: list[str], *, env: dict[str, str] | None = None,
                cwd: Path | None = None, timeout: float = 1200.0) -> Stage:
    """A stage backed by a real child process whose exit is independently observed.

    The child exit is taken from ``subprocess`` rather than from a file the child writes, which is
    what makes ``CONTRADICTORY_CHILD_AND_WRAPPER_RESULTS`` detectable.
    """

    def action(runner: Runner) -> StageOutcome:
        proc = subprocess.run(argv, cwd=str(cwd) if cwd else None,
                              env={**os.environ, **(env or {})},
                              capture_output=True, text=True, timeout=timeout)
        log = runner.run_dir / "stages" / f"{name}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(
            f"CMD: {argv}\nEXIT={proc.returncode}\n--- stdout ---\n{proc.stdout}\n"
            f"--- stderr ---\n{proc.stderr}\n", encoding="utf-8")
        # Independently observed exit vs any child-written exit file.
        child_written = None
        for candidate in ("pytest_exit.txt",):
            p = runner.run_dir / candidate
            if p.is_file():
                child_written = p.read_text(encoding="utf-8").strip()
                break
        obs = {"command": argv, "exit": proc.returncode, "child_written_exit": child_written,
               "log": str(log.relative_to(runner.run_dir))}
        if child_written is not None and child_written != str(proc.returncode):
            return StageOutcome(stage=name, attempted=True, exit_code=1, ok=False,
                                reason="CONTRADICTORY_CHILD_AND_WRAPPER_RESULTS",
                                detail="child-written exit disagrees with observed exit",
                                child_exit=int(child_written) if child_written.isdigit() else None,
                                wrapper_exit=proc.returncode, observed=obs)
        return StageOutcome(stage=name, attempted=True, exit_code=proc.returncode,
                            ok=proc.returncode == 0,
                            reason="OK" if proc.returncode == 0 else "CHILD_NONZERO",
                            child_exit=proc.returncode, wrapper_exit=proc.returncode,
                            observed=obs)

    return Stage(name=name, action=action)
