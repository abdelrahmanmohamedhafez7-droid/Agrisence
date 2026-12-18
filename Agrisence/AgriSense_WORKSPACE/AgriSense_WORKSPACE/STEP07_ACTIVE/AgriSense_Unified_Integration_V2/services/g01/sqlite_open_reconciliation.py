"""G01 managed-SQLite-open strict reconciliation (A6_INT_01 candidate) — R2.

Status: ``IMPLEMENTED_CANDIDATE`` / ``HOST_TESTED_NOT_NATIVE_QUALIFIED`` /
``NOT_AUTHORITY_ACTIVATION``.

R2 closes six reproduced defects found by General Central in the S02 candidate:

C01 empty population accepted            -> non-vacuity now mandatory
C02 child-pair disappearance accepted    -> complete expected population required
C03 excess attestation cardinality       -> cardinality must be exactly 1
C04 failure record on a successful open  -> records must match a real failure
C05 malformed identifier raised TypeError-> all fields validated before use
C06 caller-declared approval accepted    -> approval must come from the trusted
                                            negative-authority registry

Additional hardening required by the directive:

* Authenticity is bound to the actual instrumentation. An observation is only
  authoritative if its token was issued by the opener that produced it; public
  dataclass construction is **not** provenance, even with the correct producer
  string.
* Exact campaign / operation / database / process / observation linkage.
* Missing or extra attestation and failure records are defects, including
  semantic duplicates (same observation, different identifier).
* The complete expected population is derived from a governed execution
  boundary object, not from whatever happens to be in the ledger.
* Producer/logger/verifier failures propagate automatically at the mandatory
  enclosing boundary (:func:`qualify_campaign`), so a caller cannot forget to
  apply them.
* An authoritative mandatory failure can never be reclassified as an expected
  test failure by a caller-supplied string.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import contextmanager
import dataclasses
from dataclasses import dataclass, field
from typing import Iterable, Sequence

class PolicyRefusal(RuntimeError):
    """A required authoritative open was refused by the maintenance boundary.

    Declared here so the opener can account for a refusal without importing the
    storage module at module import time (no cycle), and so the refusal is never
    confused with a SQLite error.
    """


AUTHORITATIVE_PRODUCER = "g01.managed_sqlite_opener/v2"
ATTESTATION_ISSUER = "g01.sqlite_open_attestor/v2"
NEGATIVE_AUTHORITY = "g01.trusted_negative_authority/v1"

OUTCOME_OPENED = "opened"
OUTCOME_FAILED = "failed"

ROLE_PARENT = "parent"
ROLE_CHILD = "child"

_QUALITY_OK = ("ok", "good")

# Per-process key. Anchors and declared populations are MACed with it, so a
# self-declared anchor, a modified seal or a caller-built expected population is
# detectable. This is standard HMAC-SHA256 over a canonical encoding, not a
# custom protocol, and it claims nothing beyond the in-process instrumentation
# trust model: an attacker already running inside this process is out of scope.
_ANCHOR_KEY = os.urandom(32)
_FIELD_SEP = "\x1f"
_RECORD_SEP = "\x1e"


# --------------------------------------------------------------------------- #
# Records
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class OpenObservation:
    observation_id: str
    campaign_id: str
    operation_id: str
    outcome: str
    process_id: int
    producer: str
    database_token: str
    sequence: int
    trace_token: str
    parent_observation_id: str | None = None
    role: str = ROLE_PARENT
    quality: str = "ok"
    error_kind: str | None = None


@dataclass(frozen=True)
class OpenAttestation:
    attestation_id: str
    campaign_id: str
    observation_id: str
    process_id: int
    issuer: str
    outcome: str
    trace_token: str


@dataclass(frozen=True)
class FailureRecord:
    record_id: str
    campaign_id: str
    observation_id: str
    claimed_outcome: str
    kind: str
    trace_token: str


@dataclass(frozen=True)
class ApprovedLocalCase:
    """A negative case the campaign intends to exercise."""

    case_id: str
    campaign_id: str
    operation_id: str


@dataclass(frozen=True)
class TrustAnchor:
    """Evidence issued by the opener that actually performed the opens."""

    campaign_id: str
    process_id: int
    observation_tokens: frozenset
    attestation_tokens: frozenset
    failure_tokens: frozenset
    seal: str
    issuer: str = AUTHORITATIVE_PRODUCER
    instance: str = ""
    observation_digests: tuple = ()      # ((trace_token, canonical digest), )


@dataclass(frozen=True)
class ExpectedPopulation:
    """The complete population the governed execution boundary must produce."""

    campaign_id: str
    operation_ids: frozenset
    root_count: int
    child_count: int
    approved_negative_operations: frozenset = frozenset()
    seal: str = ""          # set only by ManagedSqliteOpener.declare_expected
    issuer_instance: str = ""


class ReconcileError(RuntimeError):
    pass


# --------------------------------------------------------------------------- #
# Trusted negative authority
# --------------------------------------------------------------------------- #
class NegativeApprovalRegistry:
    """The only accepted source of 'this failure was expected'.

    A caller cannot self-declare an approval: registration requires the
    campaign's authority token, which the reconciler checks, and only
    operations registered here can be classified as approved negatives.
    """

    def __init__(self, *, authority_token: str):
        if not isinstance(authority_token, str) or len(authority_token) < 16:
            raise ReconcileError("negative authority token is required")
        self._authority_token = authority_token
        self._cases: dict[tuple[str, str], ApprovedLocalCase] = {}

    @property
    def authority(self) -> str:
        return NEGATIVE_AUTHORITY

    def authority_token(self) -> str:
        return self._authority_token

    def approve(self, case: ApprovedLocalCase, *, token: str) -> None:
        if not isinstance(case, ApprovedLocalCase):
            raise ReconcileError("only an explicit ApprovedLocalCase may be approved")
        if token != self._authority_token:
            raise ReconcileError("approval rejected: authority token mismatch")
        if not isinstance(case.operation_id, str) or not case.operation_id:
            raise ReconcileError("approval rejected: operation id required")
        self._cases[(case.campaign_id, case.operation_id)] = case

    def is_approved(self, campaign_id: str, operation_id: str) -> bool:
        return (campaign_id, operation_id) in self._cases

    def operations(self, campaign_id: str) -> frozenset:
        return frozenset(op for (camp, op) in self._cases if camp == campaign_id)


# --------------------------------------------------------------------------- #
# Authoritative instrumentation
# --------------------------------------------------------------------------- #
class ManagedSqliteOpener:
    """The authoritative instrumentation for managed SQLite opens.

    Every open — and every managed connection handed to the integrated storage
    path — produces exactly one observation, one attestation on success and one
    failure record on failure. Outcomes are observed, never asserted by callers.
    """

    def __init__(self, *, campaign_id: str, process_id: int | None = None):
        if not isinstance(campaign_id, str) or not campaign_id:
            raise ReconcileError("campaign id is required")
        self.campaign_id = campaign_id
        self.process_id = os.getpid() if process_id is None else process_id
        self.observations: list[OpenObservation] = []
        self.attestations: list[OpenAttestation] = []
        self.failures: list[FailureRecord] = []
        self.stage_failures: list[dict] = []
        self._seq = 0
        self._issued = secrets.token_hex(8)
        self.instance = 'opn-' + secrets.token_hex(8)

    # -- internals -------------------------------------------------------- #
    def _record(self, *, operation_id: str, outcome: str, database: str,
                parent_observation_id: str | None, role: str,
                error_kind: str | None) -> OpenObservation:
        self._seq += 1
        seq = self._seq
        token = f"{self._issued}-{seq:04d}"
        observation = OpenObservation(
            observation_id=f"obs-{seq:04d}", campaign_id=self.campaign_id,
            operation_id=operation_id, outcome=outcome, process_id=self.process_id,
            producer=AUTHORITATIVE_PRODUCER, database_token=_token(database),
            sequence=seq, trace_token=token,
            parent_observation_id=parent_observation_id, role=role,
            quality="ok", error_kind=error_kind,
        )
        self.observations.append(observation)
        if outcome == OUTCOME_OPENED:
            self.attestations.append(OpenAttestation(
                attestation_id=f"att-{seq:04d}", campaign_id=self.campaign_id,
                observation_id=observation.observation_id, process_id=self.process_id,
                issuer=ATTESTATION_ISSUER, outcome=OUTCOME_OPENED, trace_token=token))
        else:
            self.failures.append(FailureRecord(
                record_id=f"fail-{seq:04d}", campaign_id=self.campaign_id,
                observation_id=observation.observation_id,
                claimed_outcome=OUTCOME_FAILED,
                kind=error_kind or "unknown", trace_token=token))
        return observation

    # -- public ------------------------------------------------------------ #
    def open(self, database: str, *, operation_id: str,
             parent_observation_id: str | None = None,
             role: str = ROLE_PARENT) -> OpenObservation:
        try:
            connection = sqlite3.connect(database)
            try:
                connection.execute("SELECT 1").fetchone()
            finally:
                connection.close()
        except sqlite3.Error as exc:
            return self._record(operation_id=operation_id, outcome=OUTCOME_FAILED,
                                database=database, parent_observation_id=parent_observation_id,
                                role=role, error_kind=type(exc).__name__)
        return self._record(operation_id=operation_id, outcome=OUTCOME_OPENED,
                            database=database, parent_observation_id=parent_observation_id,
                            role=role, error_kind=None)

    @contextmanager
    def managed_connection(self, database: str, *, operation_id: str,
                           parent_observation_id: str | None = None,
                           role: str = ROLE_PARENT,
                           isolation_level: str | None = "DEFERRED",
                           commit_on_success: bool = True):
        """Yield the *actual* connection an integrated operation will use.

        The observation is emitted by this instrumentation, so the reconciled
        population covers real managed-path operations rather than probes.
        """
        try:
            # GC-S11 §3 D02: the real exclusion boundary. Every managed open -- the
            # application store, the G01 authority, the F02 registry and the F03
            # ledger -- passes here, so a normal operation cannot write after a
            # maintenance admission merely because a momentary quiescence check
            # succeeded earlier.
            from services.g01.storage_adoption import (
                assert_not_under_maintenance, register_authoritative_open,
                unregister_authoritative_open)
            # registration and the admission check are one atomic step against
            # maintenance admission, so an operation either drains before the lease
            # or is refused by it -- it cannot straddle the boundary.
            allocation_root, operation = register_authoritative_open(database)
            try:
                assert_not_under_maintenance(database, operation_id=operation_id)
                connection = sqlite3.connect(database, isolation_level=isolation_level)
                connection.execute("PRAGMA foreign_keys=ON")
            except BaseException:
                unregister_authoritative_open(allocation_root)
                raise
        except (sqlite3.Error, PolicyRefusal) as exc:
            # GC-S12 §7: a REFUSED required operation is a failed open. It must be
            # accounted here, or a policy refusal would vanish from the population and
            # the reconciled verdict would describe a campaign that never happened.
            self._record(operation_id=operation_id, outcome=OUTCOME_FAILED,
                         database=database, parent_observation_id=parent_observation_id,
                         role=role, error_kind=type(exc).__name__)
            self.stage_failures.append(
                {"stage": "admission", "error": type(exc).__name__, "detail": str(exc),
                 "operation_id": operation_id, "refusal": True})
            raise
        self._record(operation_id=operation_id, outcome=OUTCOME_OPENED,
                     database=database, parent_observation_id=parent_observation_id,
                     role=role, error_kind=None)
        try:
            yield connection
            if commit_on_success and isolation_level != None:
                connection.commit()
        except BaseException:
            try:
                connection.rollback()
            except sqlite3.Error:
                pass
            raise
        finally:
            connection.close()
            try:
                from services.g01.storage_adoption import unregister_authoritative_open
                unregister_authoritative_open(allocation_root)
            except UnboundLocalError:      # refused before registration completed
                pass

    def guard(self, stage: str, function, *args, **kwargs):
        """Run a producer/logger/verifier stage; failures are recorded, not lost."""
        try:
            return function(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - recorded then propagated
            self.stage_failures.append(
                {"stage": stage, "error": type(exc).__name__, "detail": str(exc)})
            return None

    def anchor(self) -> TrustAnchor:
        digests = tuple((o.trace_token, _canonical_observation(o))
                        for o in self.observations)
        observation_tokens = frozenset(o.trace_token for o in self.observations)
        attestation_tokens = frozenset(a.trace_token for a in self.attestations)
        failure_tokens = frozenset(f.trace_token for f in self.failures)
        payload = _RECORD_SEP.join([
            "anchor/v2", self.campaign_id, str(self.process_id),
            AUTHORITATIVE_PRODUCER, self.instance,
            _RECORD_SEP.join(sorted(f"{token}={digest}" for token, digest in digests)),
            ",".join(sorted(observation_tokens)),
            ",".join(sorted(attestation_tokens)),
            ",".join(sorted(failure_tokens)),
        ])
        return TrustAnchor(
            campaign_id=self.campaign_id, process_id=self.process_id,
            observation_tokens=observation_tokens,
            attestation_tokens=attestation_tokens, failure_tokens=failure_tokens,
            seal=_mac("anchor", payload), issuer=AUTHORITATIVE_PRODUCER,
            instance=self.instance, observation_digests=digests,
        )

    def declare_expected(self, *, operation_ids, root_count: int, child_count: int,
                         approved_negative_operations=frozenset()) -> ExpectedPopulation:
        """Seal the expected population at the governed execution boundary.

        A population assembled by a caller is not authority; only one declared
        here carries the instrumentation MAC that :func:`reconcile` accepts.
        """
        expected = ExpectedPopulation(
            campaign_id=self.campaign_id, operation_ids=frozenset(operation_ids),
            root_count=root_count, child_count=child_count,
            approved_negative_operations=frozenset(approved_negative_operations),
            issuer_instance=self.instance)
        return dataclasses.replace(expected, seal=_mac("population",
                                                       _canonical_population(expected)))


def _canonical_observation(observation: OpenObservation) -> str:
    """Complete canonical identity of an observation (D04).

    Every material field participates, so retaining a valid ``trace_token``
    while substituting the database, operation, campaign, process, sequence,
    outcome, role or parent relationship changes the digest.
    """
    return _FIELD_SEP.join((
        "obs/v2", observation.observation_id, observation.campaign_id,
        observation.operation_id, observation.outcome, str(observation.process_id),
        observation.producer, observation.database_token, str(observation.sequence),
        observation.trace_token, observation.parent_observation_id or "-",
        observation.role, observation.quality, observation.error_kind or "-"))


def _canonical_population(expected: ExpectedPopulation) -> str:
    return _FIELD_SEP.join((
        "pop/v2", expected.campaign_id, expected.issuer_instance,
        ",".join(sorted(expected.operation_ids)),
        str(expected.root_count), str(expected.child_count),
        ",".join(sorted(expected.approved_negative_operations))))


def _mac(kind: str, payload: str) -> str:
    return hmac.new(_ANCHOR_KEY, f"{kind}{_FIELD_SEP}{payload}".encode(),
                    hashlib.sha256).hexdigest()


def verify_anchor(anchor: TrustAnchor) -> bool:
    """Verify the anchor's binding and seal (D05)."""
    if not isinstance(anchor, TrustAnchor):
        return False
    payload = _RECORD_SEP.join([
        "anchor/v2", anchor.campaign_id, str(anchor.process_id), anchor.issuer,
        anchor.instance,
        _RECORD_SEP.join(sorted(f"{token}={digest}"
                                for token, digest in anchor.observation_digests)),
        ",".join(sorted(anchor.observation_tokens)),
        ",".join(sorted(anchor.attestation_tokens)),
        ",".join(sorted(anchor.failure_tokens)),
    ])
    return hmac.compare_digest(anchor.seal, _mac("anchor", payload))


def verify_population(expected: ExpectedPopulation, anchor: TrustAnchor) -> bool:
    """A declared population is only authoritative if the instrumentation sealed it."""
    if not isinstance(expected, ExpectedPopulation):
        return False
    if expected.campaign_id != anchor.campaign_id:
        return False
    if not expected.issuer_instance or expected.issuer_instance != anchor.instance:
        return False
    return hmac.compare_digest(expected.seal,
                               _mac("population", _canonical_population(expected)))


def _token(database: str) -> str:
    return "db-" + hashlib.sha256(str(database).encode()).hexdigest()[:16]


# --------------------------------------------------------------------------- #
# Verdict
# --------------------------------------------------------------------------- #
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
        return {"schema": "g01/a6-int-01-verdict/v2", "ok": self.ok,
                "exit_code": self.exit_code, "error_count": len(self.errors),
                "errors": self.errors, "facts": self.facts}


# --------------------------------------------------------------------------- #
# Field validation (C05) — nothing is hashed/compared before its type is known
# --------------------------------------------------------------------------- #
def _is_text(value, *, allow_none=False) -> bool:
    if value is None:
        return allow_none
    return isinstance(value, str) and bool(value.strip())


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _valid_observation(item, verdict: Verdict) -> bool:
    if not isinstance(item, OpenObservation):
        verdict.fail("malformed_record", record="observation", value=repr(item)[:120])
        return False
    checks = (
        ("observation_id", _is_text(item.observation_id)),
        ("campaign_id", _is_text(item.campaign_id)),
        ("operation_id", _is_text(item.operation_id)),
        ("producer", _is_text(item.producer)),
        ("database_token", _is_text(item.database_token)),
        ("trace_token", _is_text(item.trace_token)),
        ("parent_observation_id", _is_text(item.parent_observation_id, allow_none=True)),
        ("process_id", _is_int(item.process_id)),
        ("sequence", _is_int(item.sequence)),
        ("outcome", item.outcome in (OUTCOME_OPENED, OUTCOME_FAILED)),
        ("role", item.role in (ROLE_PARENT, ROLE_CHILD)),
        ("quality", item.quality in _QUALITY_OK),
    )
    for name, good in checks:
        if not good:
            verdict.fail("malformed_record", record="observation",
                         field=name, value=repr(getattr(item, name, None))[:80])
            return False
    return True


def _valid_attestation(item, verdict: Verdict) -> bool:
    if not isinstance(item, OpenAttestation):
        verdict.fail("malformed_record", record="attestation", value=repr(item)[:120])
        return False
    for name in ("attestation_id", "campaign_id", "observation_id", "trace_token"):
        if not _is_text(getattr(item, name)):
            verdict.fail("malformed_record", record="attestation", field=name,
                         value=repr(getattr(item, name, None))[:80])
            return False
    if not _is_int(item.process_id):
        verdict.fail("malformed_record", record="attestation", field="process_id")
        return False
    if item.outcome not in (OUTCOME_OPENED, OUTCOME_FAILED):
        verdict.fail("malformed_record", record="attestation", field="outcome")
        return False
    return True


def _valid_failure(item, verdict: Verdict) -> bool:
    if not isinstance(item, FailureRecord):
        verdict.fail("malformed_record", record="failure", value=repr(item)[:120])
        return False
    for name in ("record_id", "campaign_id", "observation_id", "kind", "trace_token"):
        if not _is_text(getattr(item, name)):
            verdict.fail("malformed_record", record="failure", field=name,
                         value=repr(getattr(item, name, None))[:80])
            return False
    if item.claimed_outcome not in (OUTCOME_OPENED, OUTCOME_FAILED):
        verdict.fail("malformed_record", record_id=item.record_id, field="claimed_outcome")
        return False
    return True


# --------------------------------------------------------------------------- #
# The reconciler
# --------------------------------------------------------------------------- #
def reconcile(
    *,
    observations: Sequence[OpenObservation],
    attestations: Sequence[OpenAttestation],
    failures: Sequence[FailureRecord],
    anchor: TrustAnchor,
    expected: ExpectedPopulation,
    approvals: NegativeApprovalRegistry | None = None,
    stage_failures: Sequence[dict] = (),
) -> Verdict:
    """Apply the governing predicates. Any material error yields ``ok is False``.

    ``anchor`` and ``expected`` are mandatory: a verdict without provenance and
    without a governed population is exactly the vacuous acceptance C01 forbids.
    """
    verdict = Verdict()

    # ---- mandatory scope objects ----------------------------------------- #
    if not isinstance(anchor, TrustAnchor):
        verdict.fail("missing_trust_anchor")
        return verdict
    if not isinstance(expected, ExpectedPopulation):
        verdict.fail("missing_expected_population")
        return verdict
    if not verify_anchor(anchor):
        verdict.fail("unauthenticated_anchor",
                     reason="the anchor is not the one this instrumentation issued "
                            "(seal or canonical material does not verify)")
        return verdict
    if not verify_population(expected, anchor):
        verdict.fail("unauthenticated_expected_population",
                     reason="the expected population was not declared by the governed "
                            "execution boundary")
        return verdict
    if anchor.campaign_id != expected.campaign_id:
        verdict.fail("campaign_mismatch", anchor=anchor.campaign_id,
                     expected=expected.campaign_id)
    if approvals is not None and getattr(approvals, "authority", None) != NEGATIVE_AUTHORITY:
        verdict.fail("untrusted_negative_authority")

    # ---- predicate 5 (C05): validate every field before use -------------- #
    valid_obs = [o for o in observations if _valid_observation(o, verdict)]
    valid_att = [a for a in attestations if _valid_attestation(a, verdict)]
    valid_fail = [f for f in failures if _valid_failure(f, verdict)]

    # ---- authenticity (fabrication refusal) ------------------------------ #
    authentic_obs = []
    for item in valid_obs:
        if item.producer != AUTHORITATIVE_PRODUCER:
            verdict.fail("unauthorized_producer", observation_id=item.observation_id,
                         producer=item.producer)
            continue
        issued = dict(anchor.observation_digests)
        if item.trace_token not in anchor.observation_tokens:
            verdict.fail("unauthenticated_observation",
                         observation_id=item.observation_id,
                         reason="trace token was not issued by this instrumentation")
            continue
        if item.trace_token not in issued or not hmac.compare_digest(
                issued[item.trace_token], _canonical_observation(item)):
            verdict.fail("altered_observation_material",
                         observation_id=item.observation_id,
                         reason="a material field was substituted while retaining the "
                                "issued trace token")
            continue
        if item.campaign_id != anchor.campaign_id:
            verdict.fail("campaign_mismatch", observation_id=item.observation_id,
                         observation_campaign=item.campaign_id,
                         anchor_campaign=anchor.campaign_id)
            continue
        if item.process_id != anchor.process_id:
            verdict.fail("wrong_process_attribution", observation_id=item.observation_id,
                         observation_process=item.process_id,
                         anchor_process=anchor.process_id)
            continue
        authentic_obs.append(item)

    authentic_att = []
    for item in valid_att:
        if item.issuer != ATTESTATION_ISSUER:
            verdict.fail("unmatched_attestation", attestation_id=item.attestation_id,
                         reason="issuer is not the authoritative attestor")
            continue
        if item.trace_token not in anchor.attestation_tokens:
            verdict.fail("unauthenticated_attestation", attestation_id=item.attestation_id)
            continue
        if item.campaign_id != anchor.campaign_id:
            verdict.fail("campaign_mismatch", attestation_id=item.attestation_id)
            continue
        authentic_att.append(item)

    authentic_fail = []
    for item in valid_fail:
        if item.trace_token not in anchor.failure_tokens:
            verdict.fail("unauthenticated_failure_record", record_id=item.record_id)
            continue
        if item.campaign_id != anchor.campaign_id:
            verdict.fail("campaign_mismatch", record_id=item.record_id)
            continue
        authentic_fail.append(item)

    # ---- an issued observation cannot be omitted from the presentation ---- #
    presented_tokens = {item.trace_token for item in authentic_obs}
    omitted = sorted(anchor.observation_tokens - presented_tokens)
    if omitted:
        verdict.fail("omitted_issued_observation", count=len(omitted),
                     reason="the instrumentation issued observations that are absent "
                            "from the reconciled population")

    # ---- predicate 5: duplicates ----------------------------------------- #
    by_id: dict[str, OpenObservation] = {}
    for item in authentic_obs:
        if item.observation_id in by_id:
            verdict.fail("duplicate_observation", observation_id=item.observation_id)
            continue
        by_id[item.observation_id] = item
    seen_att_ids: set[str] = set()
    for item in authentic_att:
        if item.attestation_id in seen_att_ids:
            verdict.fail("duplicate_attestation", attestation_id=item.attestation_id)
        seen_att_ids.add(item.attestation_id)

    # ---- predicate 5: contradictory outcomes ----------------------------- #
    outcomes: dict[str, set[str]] = {}
    for item in by_id.values():
        outcomes.setdefault(item.operation_id, set()).add(item.outcome)
    for operation_id, seen in sorted(outcomes.items()):
        if len(seen) > 1:
            verdict.fail("contradictory_outcome", operation_id=operation_id,
                         outcomes=sorted(seen))

    # ---- C03: cardinality of attestations per observation ---------------- #
    att_by_obs: dict[str, list[OpenAttestation]] = {}
    for item in authentic_att:
        att_by_obs.setdefault(item.observation_id, []).append(item)
    for observation_id, issued in sorted(att_by_obs.items()):
        observation = by_id.get(observation_id)
        if observation is None:
            verdict.fail("unmatched_attestation", observation_id=observation_id,
                         attestation_ids=[a.attestation_id for a in issued])
            continue
        if observation.outcome != OUTCOME_OPENED:
            verdict.fail("attestation_for_failed_open", observation_id=observation_id)
        if len(issued) > 1:
            verdict.fail("excess_attestation_cardinality", observation_id=observation_id,
                         count=len(issued),
                         attestation_ids=sorted(a.attestation_id for a in issued))
        for att in issued:
            if att.outcome != observation.outcome:
                verdict.fail("linkage_mismatch", observation_id=observation_id,
                             field="outcome", observation=observation.outcome,
                             attestation=att.outcome)
            if att.process_id != observation.process_id:
                verdict.fail("wrong_process_attribution", observation_id=observation_id,
                             observation_process=observation.process_id,
                             attestation_process=att.process_id)

    # ---- predicate 3: every successful open has exactly one attestation --- #
    for item in by_id.values():
        if item.outcome == OUTCOME_OPENED and item.observation_id not in att_by_obs:
            verdict.fail("missing_attestation", observation_id=item.observation_id,
                         operation_id=item.operation_id)

    # ---- C04: failure records must correspond to a real failure ---------- #
    recorded_obs: set[str] = set()
    seen_fail_ids: set[str] = set()
    for record in authentic_fail:
        if record.record_id in seen_fail_ids:
            verdict.fail("duplicate_failure_record", record_id=record.record_id)
        seen_fail_ids.add(record.record_id)
        observation = by_id.get(record.observation_id)
        if observation is None:
            verdict.fail("unmatched_failure_record", record_id=record.record_id,
                         observation_id=record.observation_id)
            continue
        if record.observation_id in recorded_obs:
            verdict.fail("duplicate_failure_record", record_id=record.record_id,
                         reason="more than one record for the same observation")
            continue
        recorded_obs.add(record.observation_id)
        if observation.outcome != OUTCOME_FAILED:
            verdict.fail("failure_record_on_success", record_id=record.record_id,
                         observation_id=record.observation_id,
                         claimed=record.claimed_outcome, actual=observation.outcome)
            continue
        if record.claimed_outcome != observation.outcome:
            verdict.fail("failure_record_disagrees_with_outcome", record_id=record.record_id,
                         claimed=record.claimed_outcome, actual=observation.outcome)
    for item in by_id.values():
        if item.outcome == OUTCOME_FAILED and item.observation_id not in recorded_obs:
            verdict.fail("missing_failure_record", observation_id=item.observation_id)

    # ---- C06 / predicate 1: approval must be authoritative --------------- #
    approved_ops = approvals.operations(expected.campaign_id) if approvals else frozenset()
    if approvals is not None:
        for operation_id in expected.approved_negative_operations:
            if operation_id not in approved_ops:
                verdict.fail("unapproved_negative_population",
                             operation_id=operation_id,
                             reason="declared expected negative is not registered by the "
                                    "trusted negative authority")
    approved_negative: list[str] = []
    for item in by_id.values():
        if item.outcome != OUTCOME_FAILED:
            continue
        if approvals is not None and approvals.is_approved(expected.campaign_id,
                                                          item.operation_id):
            approved_negative.append(item.observation_id)
        else:
            verdict.fail("authoritative_open_failure", observation_id=item.observation_id,
                         operation_id=item.operation_id, error_kind=item.error_kind)

    # ---- predicate 7: parent/child attribution --------------------------- #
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
                verdict.fail("parent_attribution_mismatch",
                             observation_id=item.observation_id, parent_role=parent.role)
        elif item.parent_observation_id is not None:
            verdict.fail("parent_attribution_mismatch", observation_id=item.observation_id,
                         reason="parent role carries a parent reference")

    roots = [o for o in by_id.values() if o.role == ROLE_PARENT]
    children = [o for o in by_id.values() if o.role == ROLE_CHILD]

    # ---- C01 non-vacuity and C02 complete population --------------------- #
    if not by_id:
        verdict.fail("vacuous_population",
                     reason="an empty population carries no evidence; zero-operation "
                            "authority must be established outside this reconciler")
    observed_operations = {o.operation_id for o in by_id.values()}
    missing_ops = sorted(expected.operation_ids - observed_operations)
    extra_ops = sorted(observed_operations - expected.operation_ids)
    if missing_ops:
        verdict.fail("population_loss", missing_operations=missing_ops)
    if extra_ops:
        verdict.fail("unexpected_operations", extra_operations=extra_ops)
    if len(roots) != expected.root_count:
        verdict.fail("population_conservation", expected_roots=expected.root_count,
                     actual_roots=len(roots))
    if len(children) != expected.child_count:
        verdict.fail("population_conservation", expected_children=expected.child_count,
                     actual_children=len(children),
                     reason="root count alone does not establish child-pair conservation")
    unattributed = [o.observation_id for o in children
                    if o.parent_observation_id not in by_id]
    if unattributed:
        verdict.fail("population_loss", unattributed_children=sorted(unattributed))

    # ---- predicate 6: stage failures at the mandatory boundary ----------- #
    for failure in stage_failures:
        verdict.fail("stage_failure", **(failure if isinstance(failure, dict)
                                         else {"stage": "unknown",
                                               "detail": repr(failure)[:120]}))

    verdict.facts.update(
        campaign_id=expected.campaign_id, observations=len(by_id), roots=len(roots),
        children=len(children), attestations=len(authentic_att),
        failures=len(authentic_fail),
        approved_negative_controls=len(approved_negative),
        approved_negative_observations=sorted(approved_negative),
        expected_operations=len(expected.operation_ids),
        observed_operations=len(observed_operations),
    )
    return verdict


def qualify_campaign(ledger: ManagedSqliteOpener, *,
                     expected: ExpectedPopulation,
                     approvals: NegativeApprovalRegistry | None = None) -> Verdict:
    """The mandatory enclosing boundary.

    Ledger stage failures are included automatically, so a caller cannot obtain
    a passing verdict by forgetting to propagate them.
    """
    return reconcile(
        observations=ledger.observations,
        attestations=ledger.attestations,
        failures=ledger.failures,
        anchor=ledger.anchor(),
        expected=expected,
        approvals=approvals,
        stage_failures=tuple(ledger.stage_failures),
    )


class ProducerGuard:
    """Backwards-compatible helper; prefer ``opener.guard`` / ``qualify_campaign``."""

    def __init__(self) -> None:
        self.failures: list[dict] = []

    def run(self, stage: str, function, *args, **kwargs):
        try:
            return function(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001
            self.failures.append({"stage": stage, "error": type(exc).__name__,
                                  "detail": str(exc)})
            return None

    def apply(self, verdict: Verdict) -> Verdict:
        for failure in self.failures:
            verdict.fail("stage_failure", **failure)
        return verdict
