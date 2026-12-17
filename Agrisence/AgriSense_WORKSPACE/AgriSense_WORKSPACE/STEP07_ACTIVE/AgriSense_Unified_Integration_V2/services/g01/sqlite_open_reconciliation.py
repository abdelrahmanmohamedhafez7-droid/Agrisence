"""G01 managed-SQLite-open strict reconciliation (A6_INT_01 candidate).

Scope and honest status
-----------------------
``IMPLEMENTED_CANDIDATE`` / ``HOST_TESTED_NOT_NATIVE_QUALIFIED`` /
``NOT_AUTHORITY_ACTIVATION``.

This module implements the seven governing strict-reconciliation predicates of
``A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE`` for **managed SQLite opens**.
It is deliberately *not* an F04 broker-connection accountant: broker connection
accounting and managed SQLite open accounting are different populations observed
by different authorities, and conflating them is exactly what the governing
record prohibits.

The authoritative observations are produced by :class:`ManagedSqliteOpener`,
the instrumentation that actually opens databases. A test may declare which
negative cases it *expects* (the approved test-local population) but it can
never supply the observation itself: an observation carrying a producer other
than :data:`AUTHORITATIVE_PRODUCER` is a defect.

Seven predicates
----------------
1. Authorised test-local exceptions are explicit and restricted to the approved
   negative population.
2. An actual authoritative open failure fails, unless it belongs to that
   approved population (and is reported as an approved negative control, kept
   distinct from an unexplained failure).
3. Every successful authoritative persistent open has its required matching
   attestation.
4. Identity, outcome, process, operation and observation linkage reconcile
   exactly.
5. Duplicate, contradictory, unmatched and malformed records fail.
6. Every material validation error propagates to a nonzero verdict.
7. Parent/child attribution and complete population conservation hold.

The reconciler never mutates and never raises on bad input: malformed input
becomes a defect, so a nonzero verdict is always reachable.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

AUTHORITATIVE_PRODUCER = "g01.managed_sqlite_opener/v1"
ATTESTATION_ISSUER = "g01.sqlite_open_attestor/v1"

OUTCOME_OPENED = "opened"
OUTCOME_FAILED = "failed"

ROLE_PARENT = "parent"
ROLE_CHILD = "child"

_QUALITY_OK = ("ok", "good")


@dataclass(frozen=True)
class OpenObservation:
    """One managed open attempt, as recorded by the authoritative opener."""

    observation_id: str
    operation_id: str
    outcome: str
    process_id: int
    producer: str
    database_token: str
    sequence: int
    parent_observation_id: str | None = None
    role: str = ROLE_PARENT
    quality: str = "ok"
    error_kind: str | None = None


@dataclass(frozen=True)
class OpenAttestation:
    """The attestation the authoritative attestor issued for one observation."""

    attestation_id: str
    observation_id: str
    process_id: int
    issuer: str
    outcome: str


@dataclass(frozen=True)
class FailureRecord:
    """A recorded failure claim, which must agree with the actual outcome."""

    record_id: str
    observation_id: str
    claimed_outcome: str
    kind: str


@dataclass(frozen=True)
class ApprovedLocalCase:
    """An explicitly approved test-local negative case.

    Approval is a declared policy input. It authorises *expecting* a failure;
    it never supplies the observation.
    """

    case_id: str
    operation_id: str
    approved_by: str


class ReconcileError(RuntimeError):
    """Raised when the reconciler cannot proceed; never used to hide a defect."""


@dataclass
class Verdict:
    errors: list[dict] = field(default_factory=list)
    facts: dict = field(default_factory=dict)

    def fail(self, kind: str, **detail) -> None:
        self.errors.append({"kind": kind, **detail})

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def exit_code(self) -> int:
        return 0 if self.ok else 1

    def as_json(self) -> dict:
        return {
            "schema": "g01/a6-int-01-verdict/v1",
            "ok": self.ok,
            "exit_code": self.exit_code,
            "error_count": len(self.errors),
            "errors": self.errors,
            "facts": self.facts,
        }


class ManagedSqliteOpener:
    """Authoritative instrumentation for managed SQLite opens.

    Every open attempt — success or failure — writes exactly one observation and
    (on success) exactly one attestation. Outcomes are *observed*, never asserted
    by the caller, which is what makes the population authoritative.
    """

    def __init__(self, *, process_id: int | None = None):
        import os
        self.process_id = os.getpid() if process_id is None else process_id
        self.observations: list[OpenObservation] = []
        self.attestations: list[OpenAttestation] = []
        self.failures: list[FailureRecord] = []
        self._seq = 0

    def _next(self) -> int:
        self._seq += 1
        return self._seq

    def open(
        self,
        database: str,
        *,
        operation_id: str,
        parent_observation_id: str | None = None,
        role: str = ROLE_PARENT,
    ) -> OpenObservation:
        seq = self._next()
        obs_id = f"obs-{seq:04d}"
        att_id = f"att-{seq:04d}"
        try:
            connection = sqlite3.connect(database)
            try:
                connection.execute("SELECT 1").fetchone()
            finally:
                connection.close()
        except sqlite3.Error as exc:
            observation = OpenObservation(
                observation_id=obs_id, operation_id=operation_id, outcome=OUTCOME_FAILED,
                process_id=self.process_id, producer=AUTHORITATIVE_PRODUCER,
                database_token=_token(database), sequence=seq,
                parent_observation_id=parent_observation_id, role=role,
                quality="ok", error_kind=type(exc).__name__,
            )
            self.observations.append(observation)
            self.failures.append(FailureRecord(
                record_id=f"fail-{seq:04d}", observation_id=obs_id,
                claimed_outcome=OUTCOME_FAILED, kind=type(exc).__name__,
            ))
            return observation
        observation = OpenObservation(
            observation_id=obs_id, operation_id=operation_id, outcome=OUTCOME_OPENED,
            process_id=self.process_id, producer=AUTHORITATIVE_PRODUCER,
            database_token=_token(database), sequence=seq,
            parent_observation_id=parent_observation_id, role=role, quality="ok",
        )
        self.observations.append(observation)
        self.attestations.append(OpenAttestation(
            attestation_id=att_id, observation_id=obs_id, process_id=self.process_id,
            issuer=ATTESTATION_ISSUER, outcome=OUTCOME_OPENED,
        ))
        return observation


def _token(database: str) -> str:
    import hashlib
    return "db-" + hashlib.sha256(str(database).encode()).hexdigest()[:16]


def reconcile(
    *,
    observations: Sequence[OpenObservation],
    attestations: Sequence[OpenAttestation],
    failures: Sequence[FailureRecord],
    approved: Sequence[ApprovedLocalCase] = (),
    expected_root_count: int | None = None,
) -> Verdict:
    """Apply the seven predicates. Any material error yields ``ok is False``."""
    verdict = Verdict()

    # ---- predicate 5a: malformed records ---------------------------------- #
    valid_obs: list[OpenObservation] = []
    for item in observations:
        if not isinstance(item, OpenObservation):
            verdict.fail("malformed_record", record="observation", value=repr(item)[:120])
            continue
        if item.producer != AUTHORITATIVE_PRODUCER:
            verdict.fail("unauthorized_producer", observation_id=item.observation_id,
                         producer=item.producer)
            continue
        if item.outcome not in (OUTCOME_OPENED, OUTCOME_FAILED):
            verdict.fail("malformed_record", observation_id=item.observation_id,
                         field="outcome", value=item.outcome)
            continue
        if not isinstance(item.process_id, int) or item.process_id <= 0:
            verdict.fail("malformed_record", observation_id=item.observation_id,
                         field="process_id", value=item.process_id)
            continue
        if item.role not in (ROLE_PARENT, ROLE_CHILD):
            verdict.fail("malformed_record", observation_id=item.observation_id,
                         field="role", value=item.role)
            continue
        if item.quality not in _QUALITY_OK:
            verdict.fail("invalid_quality", observation_id=item.observation_id,
                         quality=item.quality)
            continue
        valid_obs.append(item)

    valid_att: list[OpenAttestation] = []
    for item in attestations:
        if not isinstance(item, OpenAttestation):
            verdict.fail("malformed_record", record="attestation", value=repr(item)[:120])
            continue
        if item.issuer != ATTESTATION_ISSUER:
            verdict.fail("unmatched_attestation", attestation_id=item.attestation_id,
                         reason="issuer is not the authoritative attestor")
            continue
        valid_att.append(item)

    valid_failures: list[FailureRecord] = []
    for item in failures:
        if not isinstance(item, FailureRecord):
            verdict.fail("malformed_record", record="failure", value=repr(item)[:120])
            continue
        if item.claimed_outcome not in (OUTCOME_OPENED, OUTCOME_FAILED):
            verdict.fail("malformed_record", record_id=item.record_id, field="claimed_outcome")
            continue
        valid_failures.append(item)

    # ---- predicate 5b: duplicates ----------------------------------------- #
    by_id: dict[str, OpenObservation] = {}
    for item in valid_obs:
        if item.observation_id in by_id:
            verdict.fail("duplicate_observation", observation_id=item.observation_id)
            continue
        by_id[item.observation_id] = item
    seen_att: set[str] = set()
    for item in valid_att:
        if item.attestation_id in seen_att:
            verdict.fail("duplicate_attestation", attestation_id=item.attestation_id)
        seen_att.add(item.attestation_id)

    # ---- predicate 5c: contradictory outcomes per operation --------------- #
    outcomes: dict[str, set[str]] = {}
    for item in by_id.values():
        outcomes.setdefault(item.operation_id, set()).add(item.outcome)
    for operation_id, seen in outcomes.items():
        if len(seen) > 1:
            verdict.fail("contradictory_outcome", operation_id=operation_id,
                         outcomes=sorted(seen))

    # ---- predicate 1: approved test-local population ---------------------- #
    approved_ops = {case.operation_id for case in approved
                    if isinstance(case, ApprovedLocalCase) and case.approved_by}
    for case in approved:
        if not isinstance(case, ApprovedLocalCase) or not case.approved_by:
            verdict.fail("unapproved_exception", case=repr(case)[:120],
                         reason="no named approver")

    # ---- predicate 2: authoritative open failures ------------------------- #
    approved_negative: list[str] = []
    for item in by_id.values():
        if item.outcome != OUTCOME_FAILED:
            continue
        if item.operation_id in approved_ops:
            approved_negative.append(item.observation_id)
        else:
            verdict.fail("authoritative_open_failure", observation_id=item.observation_id,
                         operation_id=item.operation_id, error_kind=item.error_kind)

    # ---- predicate 3: every successful open has an attestation ------------ #
    att_by_obs: dict[str, list[OpenAttestation]] = {}
    for item in valid_att:
        att_by_obs.setdefault(item.observation_id, []).append(item)
    for item in by_id.values():
        if item.outcome != OUTCOME_OPENED:
            continue
        if item.observation_id not in att_by_obs:
            verdict.fail("missing_attestation", observation_id=item.observation_id,
                         operation_id=item.operation_id)

    # ---- predicate 4: exact linkage -------------------------------------- #
    for observation_id, issued in att_by_obs.items():
        observation = by_id.get(observation_id)
        if observation is None:
            verdict.fail("unmatched_attestation", observation_id=observation_id,
                         attestation_ids=[a.attestation_id for a in issued])
            continue
        for att in issued:
            if att.outcome != observation.outcome:
                verdict.fail("linkage_mismatch", observation_id=observation_id,
                             field="outcome", observation=observation.outcome,
                             attestation=att.outcome)
            if att.process_id != observation.process_id:
                verdict.fail("wrong_process_attribution", observation_id=observation_id,
                             observation_process=observation.process_id,
                             attestation_process=att.process_id)

    # ---- predicate 5d/5e: failure records agree with actual outcomes ------ #
    seen_failure: set[str] = set()
    for record in valid_failures:
        if record.record_id in seen_failure:
            verdict.fail("duplicate_failure_record", record_id=record.record_id)
        seen_failure.add(record.record_id)
        observation = by_id.get(record.observation_id)
        if observation is None:
            verdict.fail("unmatched_failure_record", record_id=record.record_id,
                         observation_id=record.observation_id)
            continue
        if record.claimed_outcome != observation.outcome:
            verdict.fail("failure_record_disagrees_with_outcome", record_id=record.record_id,
                         claimed=record.claimed_outcome, actual=observation.outcome)
    # an observed failure must have a failure record
    recorded = {r.observation_id for r in valid_failures}
    for item in by_id.values():
        if item.outcome == OUTCOME_FAILED and item.observation_id not in recorded:
            verdict.fail("missing_failure_record", observation_id=item.observation_id)

    # ---- predicate 7: parent/child attribution and conservation ----------- #
    for item in by_id.values():
        if item.role == ROLE_CHILD:
            if not item.parent_observation_id:
                verdict.fail("orphan_child", observation_id=item.observation_id)
                continue
            parent = by_id.get(item.parent_observation_id)
            if parent is None:
                verdict.fail("orphan_child", observation_id=item.observation_id,
                             parent=item.parent_observation_id)
            elif parent.role != ROLE_PARENT:
                verdict.fail("parent_attribution_mismatch", observation_id=item.observation_id,
                             parent_role=parent.role)
        elif item.parent_observation_id is not None:
            verdict.fail("parent_attribution_mismatch", observation_id=item.observation_id,
                         reason="parent role carries a parent reference")

    roots = [o for o in by_id.values() if o.role == ROLE_PARENT]
    children = [o for o in by_id.values() if o.role == ROLE_CHILD]
    verdict.facts.update(
        observations=len(by_id), roots=len(roots), children=len(children),
        attestations=len(valid_att), failures=len(valid_failures),
        approved_negative_controls=len(approved_negative),
        approved_negative_observations=sorted(approved_negative),
    )
    if expected_root_count is not None and len(roots) != expected_root_count:
        verdict.fail("population_conservation", expected_roots=expected_root_count,
                     actual_roots=len(roots))
    unattributed = [o.observation_id for o in children
                    if o.parent_observation_id not in by_id]
    if unattributed:
        verdict.fail("population_loss", unattributed_children=sorted(unattributed))

    return verdict


def reconcile_ledger(ledger: ManagedSqliteOpener, **kw) -> Verdict:
    """Reconcile the authoritative opener's own ledgers."""
    return reconcile(
        observations=ledger.observations,
        attestations=ledger.attestations,
        failures=ledger.failures,
        **kw,
    )


class ProducerGuard:
    """Wrap producer/logger/verifier callables so failures cannot be swallowed.

    Predicate 6 requires that a material validation error reaches the final
    verdict. A silent ``except`` in any stage is therefore a defect, and a
    stage failure is recorded and re-surfaced as a nonzero verdict.
    """

    def __init__(self) -> None:
        self.failures: list[dict] = []

    def run(self, stage: str, function, *args, **kwargs):
        try:
            return function(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - deliberate: recorded, then propagated
            self.failures.append({"stage": stage, "error": type(exc).__name__, "detail": str(exc)})
            return None

    def apply(self, verdict: Verdict) -> Verdict:
        for failure in self.failures:
            verdict.fail("stage_failure", **failure)
        return verdict
