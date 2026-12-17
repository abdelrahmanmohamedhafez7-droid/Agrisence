"""Host-scope controls for the G01 managed-SQLite-open reconciler (R2).

The 21 S02 test identities are preserved unchanged in name and intent; the
reconciler's API is stricter, so each is re-expressed against the governed
population objects. Causal controls for the six reproduced defects (C01–C06)
and the additional hardening requirements are added below.

Scope: HOST_ONLY. These controls say nothing about native qualification and
nothing about authority activation.
"""
import dataclasses
import json
import os
import sqlite3

import pytest

from services.g01.sqlite_open_reconciliation import (
    ATTESTATION_ISSUER,
    AUTHORITATIVE_PRODUCER,
    NEGATIVE_AUTHORITY,
    ROLE_CHILD,
    ROLE_PARENT,
    ApprovedLocalCase,
    ExpectedPopulation,
    FailureRecord,
    ManagedSqliteOpener,
    NegativeApprovalRegistry,
    OpenAttestation,
    OpenObservation,
    ReconcileError,
    TrustAnchor,
    qualify_campaign,
    reconcile,
)


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _db(tmp_path, name="main.sqlite"):
    return str(tmp_path / name)


def _opener(campaign="camp-1"):
    return ManagedSqliteOpener(campaign_id=campaign)


def _populate(opener, tmp_path, roots=1, children=1, prefix="root"):
    """Open a complete parent/child population and return expected population."""
    operations = set()
    for r in range(roots):
        parent = opener.open(_db(tmp_path, f"{prefix}-{r}.sqlite"),
                             operation_id=f"{prefix}-{r}")
        operations.add(f"{prefix}-{r}")
        for c in range(children):
            opener.open(_db(tmp_path, f"{prefix}-{r}.sqlite"),
                        operation_id=f"{prefix}-{r}-child-{c}",
                        parent_observation_id=parent.observation_id, role=ROLE_CHILD)
            operations.add(f"{prefix}-{r}-child-{c}")
    return _declare(opener, operations, roots, roots * children)


def _kinds(verdict):
    return {e["kind"] for e in verdict.errors}


def _declare(opener, operations, roots, children, approved=frozenset()):
    """Declare a population at the governed boundary (sealed by the opener)."""
    return opener.declare_expected(operation_ids=operations, root_count=roots,
                                   child_count=children,
                                   approved_negative_operations=approved)


@pytest.fixture()
def ledger():
    return _opener()


# --------------------------------------------------------------------------- #
# the 21 preserved identities
# --------------------------------------------------------------------------- #
def test_complete_valid_authoritative_population_passes(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=3, children=1)
    verdict = qualify_campaign(ledger, expected=expected)
    assert verdict.ok, verdict.errors
    assert verdict.exit_code == 0
    assert verdict.facts["roots"] == 3 and verdict.facts["children"] == 3


def test_valid_approved_test_local_negative_case_passes(ledger, tmp_path):
    registry = NegativeApprovalRegistry(authority_token="authority-token-0123456789")
    expected = _populate(ledger, tmp_path, roots=1, children=1)
    registry.approve(ApprovedLocalCase(case_id="case-1", campaign_id=ledger.campaign_id,
                                       operation_id="neg-1"),
                     token=registry.authority_token())
    ledger.open(str(tmp_path / "missing" / "x.sqlite"), operation_id="neg-1")
    # the approved negative is itself a parent-role open, so it counts in the
    # governed population rather than being invisible to conservation
    expected = _declare(ledger, expected.operation_ids | {"neg-1"}, 2,
                        expected.child_count, {"neg-1"})
    verdict = qualify_campaign(ledger, expected=expected, approvals=registry)
    assert verdict.ok, verdict.errors
    assert verdict.facts["approved_negative_controls"] == 1


def test_authoritative_open_failure_fails(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    ledger.open(str(tmp_path / "missing" / "y.sqlite"), operation_id="boom")
    expected = _declare(ledger, expected.operation_ids | {"boom"}, 1, 0)
    verdict = qualify_campaign(ledger, expected=expected)
    assert not verdict.ok
    assert "authoritative_open_failure" in _kinds(verdict)


def test_unapproved_exception_fails(ledger, tmp_path):
    registry = NegativeApprovalRegistry(authority_token="authority-token-0123456789")
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    ledger.open(str(tmp_path / "missing" / "z.sqlite"), operation_id="other")
    expected = _declare(ledger, expected.operation_ids | {"other"}, 1, 0)
    verdict = qualify_campaign(ledger, expected=expected, approvals=registry)
    assert not verdict.ok and "authoritative_open_failure" in _kinds(verdict)


def test_approved_case_cannot_authorise_a_different_operation(ledger, tmp_path):
    registry = NegativeApprovalRegistry(authority_token="authority-token-0123456789")
    registry.approve(ApprovedLocalCase(case_id="case-1", campaign_id=ledger.campaign_id,
                                       operation_id="approved-op"),
                     token=registry.authority_token())
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    ledger.open(str(tmp_path / "missing" / "w.sqlite"), operation_id="different-op")
    expected = _declare(ledger, expected.operation_ids | {"different-op"}, 1, 0)
    verdict = qualify_campaign(ledger, expected=expected, approvals=registry)
    assert not verdict.ok and "authoritative_open_failure" in _kinds(verdict)


def test_missing_authoritative_attestation_fails(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    trimmed = ledger.attestations[:-1]
    verdict = reconcile(observations=ledger.observations, attestations=trimmed,
                        failures=ledger.failures, anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok and "missing_attestation" in _kinds(verdict)


def test_duplicate_observation_fails(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    doubled = list(ledger.observations) + [ledger.observations[0]]
    verdict = reconcile(observations=doubled, attestations=ledger.attestations,
                        failures=ledger.failures, anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok and "duplicate_observation" in _kinds(verdict)


def test_duplicate_attestation_fails(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    doubled = list(ledger.attestations) + [ledger.attestations[0]]
    verdict = reconcile(observations=ledger.observations, attestations=doubled,
                        failures=ledger.failures, anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok
    assert {"duplicate_attestation", "excess_attestation_cardinality"} & _kinds(verdict)


def test_contradictory_outcome_fails(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    base = ledger.observations[0]
    conflicting = dataclasses.replace(
        ledger.observations[-1], observation_id="obs-conflict",
        operation_id=base.operation_id, outcome="failed")
    verdict = reconcile(observations=list(ledger.observations) + [conflicting],
                        attestations=ledger.attestations, failures=ledger.failures,
                        anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok
    assert {"contradictory_outcome", "altered_observation_material"} & _kinds(verdict)


def test_unmatched_observation_attestation_fails(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=1)
    kept = [o for o in ledger.observations if o.role == ROLE_PARENT]
    verdict = reconcile(observations=kept, attestations=ledger.attestations,
                        failures=ledger.failures, anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok and "unmatched_attestation" in _kinds(verdict)


def test_malformed_record_fails(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    broken = dataclasses.replace(ledger.observations[0], observation_id=["not", "a", "string"])
    verdict = reconcile(observations=[broken] + list(ledger.observations[1:]),
                        attestations=ledger.attestations, failures=ledger.failures,
                        anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok and "malformed_record" in _kinds(verdict)


def test_wrong_process_attribution_fails(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    foreign = dataclasses.replace(ledger.observations[0], process_id=999999)
    verdict = reconcile(observations=[foreign] + list(ledger.observations[1:]),
                        attestations=ledger.attestations, failures=ledger.failures,
                        anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok
    assert {"wrong_process_attribution", "altered_observation_material"} & _kinds(verdict)


def test_parent_child_population_loss_fails(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=2)
    kept = ledger.observations[1:]  # parent dropped, children orphaned
    verdict = reconcile(observations=kept, attestations=ledger.attestations,
                        failures=ledger.failures, anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok
    assert {"orphan_child", "population_conservation"} & _kinds(verdict)


def test_population_conservation_enforced(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=2, children=1)
    extra = ledger.open(_db(tmp_path, "extra.sqlite"), operation_id="root-extra")
    verdict = reconcile(observations=ledger.observations, attestations=ledger.attestations,
                        failures=ledger.failures, anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok
    assert {"population_conservation", "unexpected_operations"} & _kinds(verdict)


def test_test_supplied_observation_is_refused_as_unauthorized_producer(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    forged = OpenObservation(
        observation_id="obs-forged", campaign_id=ledger.campaign_id,
        operation_id="forged-op", outcome="opened", process_id=os.getpid(),
        producer=AUTHORITATIVE_PRODUCER, database_token="db-forged", sequence=99,
        trace_token="forged-token", quality="ok")
    verdict = reconcile(observations=list(ledger.observations) + [forged],
                        attestations=ledger.attestations, failures=ledger.failures,
                        anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok
    assert "unauthenticated_observation" in _kinds(verdict)


def test_producer_failure_propagates_to_verdict(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    ledger.guard("producer", lambda: (_ for _ in ()).throw(RuntimeError("producer down")))
    verdict = qualify_campaign(ledger, expected=expected)
    assert not verdict.ok and "stage_failure" in _kinds(verdict)


def test_logger_failure_propagates_to_verdict(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    ledger.guard("logger", lambda: (_ for _ in ()).throw(IOError("log sink closed")))
    verdict = qualify_campaign(ledger, expected=expected)
    assert not verdict.ok and "stage_failure" in _kinds(verdict)


def test_verifier_failure_propagates_to_verdict(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    ledger.guard("verifier", lambda: (_ for _ in ()).throw(ValueError("verify broke")))
    verdict = qualify_campaign(ledger, expected=expected)
    assert not verdict.ok and "stage_failure" in _kinds(verdict)


def test_error_cannot_be_silently_dropped_from_the_final_verdict(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    ledger.guard("verifier", lambda: (_ for _ in ()).throw(RuntimeError("dropped?")))
    verdict = qualify_campaign(ledger, expected=expected)
    payload = json.loads(json.dumps(verdict.as_json()))
    assert payload["ok"] is False and payload["error_count"] >= 1
    assert any(e["kind"] == "stage_failure" for e in payload["errors"])


def test_valid_population_and_no_stage_failure_is_the_only_pass(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=1)
    assert qualify_campaign(ledger, expected=expected).ok
    ledger.guard("logger", lambda: (_ for _ in ()).throw(IOError("late")))
    assert not qualify_campaign(ledger, expected=expected).ok


def test_verdict_serialisation_agrees_with_ok(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    good = qualify_campaign(ledger, expected=expected)
    assert good.as_json()["ok"] is True and good.as_json()["exit_code"] == 0
    bad = reconcile(observations=[], attestations=[], failures=[],
                    anchor=ledger.anchor(), expected=expected)
    assert bad.as_json()["ok"] is False and bad.as_json()["exit_code"] == 1


# --------------------------------------------------------------------------- #
# C01 — empty population must not be accepted
# --------------------------------------------------------------------------- #
def test_c01_empty_population_is_rejected(ledger, tmp_path):
    expected = _declare(ledger, {"root-0"}, 1, 0)
    verdict = reconcile(observations=[], attestations=[], failures=[],
                        anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok and "vacuous_population" in _kinds(verdict)


def test_c01_verdict_without_governed_population_is_rejected(ledger):
    with pytest.raises(TypeError):
        reconcile(observations=[], attestations=[], failures=[], anchor=ledger.anchor())
    verdict = reconcile(observations=[], attestations=[], failures=[],
                        anchor=ledger.anchor(), expected=None)
    assert not verdict.ok and "missing_expected_population" in _kinds(verdict)


def test_c01_verdict_without_trust_anchor_is_rejected(ledger, tmp_path):
    verdict = reconcile(observations=[], attestations=[], failures=[],
                        anchor=None, expected=None)
    assert not verdict.ok and "missing_trust_anchor" in _kinds(verdict)


# --------------------------------------------------------------------------- #
# C02 — a complete child-pair disappearance must not be accepted
# --------------------------------------------------------------------------- #
def test_c02_complete_child_pair_disappearance_is_rejected(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=2, children=2)
    dropped = [o for o in ledger.observations
               if o.role == ROLE_CHILD and o.parent_observation_id
               == ledger.observations[0].observation_id]
    assert len(dropped) == 2
    survivors = [o for o in ledger.observations if o not in dropped]
    verdict = reconcile(observations=survivors, attestations=ledger.attestations,
                        failures=ledger.failures, anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok
    assert {"population_conservation", "missing_attestation"} & _kinds(verdict)


def test_c02_root_count_matching_is_not_population_conservation(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=2)
    parents_only = [o for o in ledger.observations if o.role == ROLE_PARENT]
    verdict = reconcile(observations=parents_only,
                        attestations=[a for a in ledger.attestations
                                      if a.observation_id == parents_only[0].observation_id],
                        failures=ledger.failures, anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok
    assert "population_conservation" in _kinds(verdict)
    conservation = [e for e in verdict.errors if e["kind"] == "population_conservation"]
    assert any(e.get("expected_children") == 2 for e in conservation)


# --------------------------------------------------------------------------- #
# C03 — multiple attestations for one observation must be rejected
# --------------------------------------------------------------------------- #
def test_c03_excess_attestation_for_one_observation_is_rejected(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    first = ledger.attestations[0]
    second = dataclasses.replace(first, attestation_id="att-extra")
    verdict = reconcile(observations=ledger.observations,
                        attestations=list(ledger.attestations) + [second],
                        failures=ledger.failures, anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok
    assert "excess_attestation_cardinality" in _kinds(verdict)


def test_c03_semantic_duplicate_attestation_is_rejected(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    clone = dataclasses.replace(ledger.attestations[0], attestation_id="att-clone")
    verdict = reconcile(observations=ledger.observations,
                        attestations=list(ledger.attestations) + [clone],
                        failures=ledger.failures, anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok
    assert "excess_attestation_cardinality" in _kinds(verdict)


# --------------------------------------------------------------------------- #
# C04 — a failure record attached to a successful open must be rejected
# --------------------------------------------------------------------------- #
def test_c04_failure_record_on_successful_open_is_rejected(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    # a real failure record exists, so its token is authentic...
    ledger.open(str(tmp_path / "missing" / "r.sqlite"), operation_id="real-failure")
    real_record = ledger.failures[0]
    success = ledger.observations[0]
    # ...but it is re-pointed at an open that actually succeeded
    forked = dataclasses.replace(real_record, record_id="fail-forked",
                                 observation_id=success.observation_id,
                                 claimed_outcome="opened")
    expected = _declare(ledger, expected.operation_ids | {"real-failure"}, 1, 0,
                        {"real-failure"})
    registry = NegativeApprovalRegistry(authority_token="authority-token-0123456789")
    registry.approve(ApprovedLocalCase(case_id="c", campaign_id=ledger.campaign_id,
                                       operation_id="real-failure"),
                     token=registry.authority_token())
    verdict = reconcile(observations=ledger.observations, attestations=ledger.attestations,
                        failures=[forked], anchor=ledger.anchor(), expected=expected,
                        approvals=registry)
    assert not verdict.ok
    assert "failure_record_on_success" in _kinds(verdict)


def test_c04_missing_failure_record_is_rejected(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    ledger.open(str(tmp_path / "missing" / "s.sqlite"), operation_id="silent-failure")
    expected = _declare(ledger, expected.operation_ids | {"silent-failure"}, 1, 0)
    verdict = reconcile(observations=ledger.observations, attestations=ledger.attestations,
                        failures=[], anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok and "missing_failure_record" in _kinds(verdict)


# --------------------------------------------------------------------------- #
# C05 — malformed identifiers must never raise
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("field,bad", [
    ("observation_id", ["a", "b"]),
    ("observation_id", {"k": 1}),
    ("operation_id", None),
    ("operation_id", 17),
    ("campaign_id", b"bytes"),
    ("sequence", "nope"),
    ("process_id", 0),
    ("outcome", "maybe"),
    ("role", "grandchild"),
])
def test_c05_malformed_fields_never_raise_typeerror(ledger, tmp_path, field, bad):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    broken = dataclasses.replace(ledger.observations[0], **{field: bad})
    verdict = reconcile(observations=[broken] + list(ledger.observations[1:]),
                        attestations=ledger.attestations, failures=ledger.failures,
                        anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok and "malformed_record" in _kinds(verdict)


def test_c05_malformed_failure_and_attestation_records_never_raise(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    bad_att = dataclasses.replace(ledger.attestations[0], observation_id=["x"])
    verdict = reconcile(observations=ledger.observations, attestations=[bad_att],
                        failures=[], anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok and "malformed_record" in _kinds(verdict)
    bad_fail = FailureRecord(record_id="f", campaign_id=ledger.campaign_id,
                             observation_id=["x"], claimed_outcome="failed",
                             kind="k", trace_token="t")
    verdict = reconcile(observations=ledger.observations,
                        attestations=ledger.attestations, failures=[bad_fail],
                        anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok and "malformed_record" in _kinds(verdict)


# --------------------------------------------------------------------------- #
# C06 — a caller-supplied approval string is not approval
# --------------------------------------------------------------------------- #
def test_c06_self_declared_approval_is_not_accepted(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    ledger.open(str(tmp_path / "missing" / "t.sqlite"), operation_id="mandatory-failure")
    expected = _declare(ledger, expected.operation_ids | {"mandatory-failure"}, 1, 0,
                        {"mandatory-failure"})
    # no registry at all: an authoritative failure can only be a defect
    verdict = qualify_campaign(ledger, expected=expected)
    assert not verdict.ok and "authoritative_open_failure" in _kinds(verdict)
    # declaring the expectation in the population does not approve it either
    registry = NegativeApprovalRegistry(authority_token="authority-token-0123456789")
    verdict = qualify_campaign(ledger, expected=expected, approvals=registry)
    assert not verdict.ok
    assert "unapproved_negative_population" in _kinds(verdict)


def test_c06_approval_requires_the_trusted_authority_token(ledger, tmp_path):
    registry = NegativeApprovalRegistry(authority_token="authority-token-0123456789")
    case = ApprovedLocalCase(case_id="c1", campaign_id=ledger.campaign_id,
                             operation_id="op-1")
    with pytest.raises(ReconcileError):
        registry.approve(case, token="caller-supplied-string")
    assert not registry.is_approved(ledger.campaign_id, "op-1")
    with pytest.raises(ReconcileError):
        registry.approve({"case_id": "dict"}, token=registry.authority_token())


def test_c06_a_caller_string_cannot_reclassify_a_mandatory_failure(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    ledger.open(str(tmp_path / "missing" / "u.sqlite"), operation_id="auth-failure")
    expected = _declare(ledger, expected.operation_ids | {"auth-failure"}, 1, 0)
    # the retired S02 surface is gone: no approved_by string is ingested at all
    with pytest.raises(TypeError):
        reconcile(observations=ledger.observations, attestations=ledger.attestations,
                  failures=[dataclasses.replace(ledger.failures[0],
                                                claimed_outcome="approved_by:me")],
                  anchor=ledger.anchor(), expected=expected, approved_by="me")
    verdict = qualify_campaign(ledger, expected=expected)
    assert not verdict.ok and "authoritative_open_failure" in _kinds(verdict)


# --------------------------------------------------------------------------- #
# additional hardening
# --------------------------------------------------------------------------- #
def test_authenticity_is_bound_to_the_instrumentation_not_a_producer_string(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    other = ManagedSqliteOpener(campaign_id=ledger.campaign_id)
    other.open(_db(tmp_path, "other.sqlite"), operation_id="root-0")
    verdict = reconcile(observations=list(ledger.observations) + list(other.observations),
                        attestations=list(ledger.attestations) + list(other.attestations),
                        failures=[], anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok
    assert "unauthenticated_observation" in _kinds(verdict)


def test_cross_campaign_records_are_rejected(ledger, tmp_path):
    foreign = ManagedSqliteOpener(campaign_id="camp-foreign")
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    foreign.open(_db(tmp_path, "f.sqlite"), operation_id="root-0")
    foreign_expected = _declare(foreign, {"root-0"}, 1, 0)
    verdict = reconcile(observations=foreign.observations, attestations=foreign.attestations,
                        failures=[], anchor=foreign.anchor(), expected=foreign_expected)
    assert verdict.ok
    verdict = reconcile(observations=foreign.observations, attestations=foreign.attestations,
                        failures=[], anchor=foreign.anchor(), expected=expected)
    assert not verdict.ok
    assert {"campaign_mismatch", "unauthenticated_expected_population"} & _kinds(verdict)


def test_managed_connection_operations_are_the_reconciled_ones(ledger, tmp_path):
    path = _db(tmp_path, "managed.sqlite")
    with ledger.managed_connection(path, operation_id="migrate-1") as conn:
        conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
    expected = _declare(ledger, {"migrate-1"}, 1, 0)
    verdict = qualify_campaign(ledger, expected=expected)
    assert verdict.ok, verdict.errors
    assert sqlite3.connect(path).execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchone() == ("t",)


def test_failed_managed_connection_is_observed_as_a_failure(ledger, tmp_path):
    with pytest.raises(sqlite3.Error):
        with ledger.managed_connection(str(tmp_path / "absent" / "d.sqlite"),
                                       operation_id="open-absent"):
            pass
    assert ledger.observations[-1].outcome == "failed"
    assert ledger.failures and ledger.failures[-1].observation_id == \
        ledger.observations[-1].observation_id


def test_ledger_stage_failures_are_not_omittable_through_qualify(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    ledger.stage_failures.append({"stage": "logger", "error": "IOError", "detail": "x"})
    assert not qualify_campaign(ledger, expected=expected).ok


def test_trust_anchor_seal_changes_with_population(ledger, tmp_path):
    before = ledger.anchor()
    ledger.open(_db(tmp_path, "n.sqlite"), operation_id="root-0")
    after = ledger.anchor()
    assert isinstance(before, TrustAnchor) and before.seal != after.seal
    assert after.process_id == os.getpid()


# --------------------------------------------------------------------------- #
# S04 D04 — substitution of material fields while retaining the issued token
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("field,value", [
    ("database_token", "db-substituted"),
    ("operation_id", "op-substituted"),
    ("outcome", "failed"),
    ("sequence", 4242),
    ("role", ROLE_CHILD),
    ("campaign_id", "camp-substituted"),
    ("observation_id", "obs-substituted"),
    ("quality", "good"),
])
def test_d04_altered_observation_material_is_rejected(ledger, tmp_path, field, value):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    original = ledger.observations[0]
    altered = dataclasses.replace(original, **{field: value})
    assert altered.trace_token == original.trace_token  # the issued token survives
    verdict = reconcile(observations=[altered] + list(ledger.observations[1:]),
                        attestations=ledger.attestations, failures=ledger.failures,
                        anchor=ledger.anchor(), expected=expected)
    assert not verdict.ok
    assert {"altered_observation_material", "campaign_mismatch",
            "wrong_process_attribution", "parent_attribution_mismatch",
            "contradictory_outcome"} & _kinds(verdict)


def test_d04_unmodified_observation_still_passes(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=1)
    verdict = reconcile(observations=ledger.observations,
                        attestations=ledger.attestations, failures=ledger.failures,
                        anchor=ledger.anchor(), expected=expected)
    assert verdict.ok, verdict.errors


# --------------------------------------------------------------------------- #
# S04 D05 — self-declared anchors and caller-built populations are not authority
# --------------------------------------------------------------------------- #
def test_d05_modified_anchor_seal_is_rejected(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    anchor = dataclasses.replace(ledger.anchor(), seal="invalid")
    verdict = reconcile(observations=ledger.observations, attestations=ledger.attestations,
                        failures=ledger.failures, anchor=anchor, expected=expected)
    assert not verdict.ok and "unauthenticated_anchor" in _kinds(verdict)


def test_d05_self_declared_anchor_is_rejected(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    forged = TrustAnchor(campaign_id=ledger.campaign_id, process_id=os.getpid(),
                         observation_tokens=ledger.anchor().observation_tokens,
                         attestation_tokens=ledger.anchor().attestation_tokens,
                         failure_tokens=frozenset(), seal="0" * 64,
                         observation_digests=ledger.anchor().observation_digests)
    verdict = reconcile(observations=ledger.observations, attestations=ledger.attestations,
                        failures=[], anchor=forged, expected=expected)
    assert not verdict.ok and "unauthenticated_anchor" in _kinds(verdict)


def test_d05_tampered_anchor_digest_is_rejected(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=1, children=0)
    anchor = ledger.anchor()
    tampered = dataclasses.replace(
        anchor, observation_digests=tuple((token, "deadbeef") for token, _ in
                                          anchor.observation_digests))
    verdict = reconcile(observations=ledger.observations, attestations=ledger.attestations,
                        failures=[], anchor=tampered, expected=expected)
    assert not verdict.ok and "unauthenticated_anchor" in _kinds(verdict)


def test_d05_caller_built_population_is_rejected(ledger, tmp_path):
    _populate(ledger, tmp_path, roots=1, children=1)
    unsealed = ExpectedPopulation(campaign_id=ledger.campaign_id,
                                  operation_ids=frozenset({"root-0", "root-0-child-0"}),
                                  root_count=1, child_count=1)
    verdict = reconcile(observations=ledger.observations, attestations=ledger.attestations,
                        failures=ledger.failures, anchor=ledger.anchor(), expected=unsealed)
    assert not verdict.ok
    assert "unauthenticated_expected_population" in _kinds(verdict)


def test_d05_population_from_another_boundary_is_rejected(ledger, tmp_path):
    _populate(ledger, tmp_path, roots=1, children=0)
    other = ManagedSqliteOpener(campaign_id=ledger.campaign_id)
    other.open(_db(tmp_path, "o.sqlite"), operation_id="root-0")
    borrowed = _declare(other, {"root-0"}, 1, 0)
    verdict = reconcile(observations=ledger.observations, attestations=ledger.attestations,
                        failures=[], anchor=ledger.anchor(), expected=borrowed)
    assert not verdict.ok
    assert "unauthenticated_expected_population" in _kinds(verdict)


def test_d05_omitted_issued_observation_is_rejected(ledger, tmp_path):
    """Re-declaring a smaller boundary cannot hide an issued observation."""
    expected = _populate(ledger, tmp_path, roots=2, children=1)
    shrunken = _declare(ledger, {"root-0", "root-0-child-0"}, 1, 1)
    verdict = reconcile(observations=[o for o in ledger.observations
                                      if o.operation_id in {"root-0", "root-0-child-0"}],
                        attestations=ledger.attestations, failures=[],
                        anchor=ledger.anchor(), expected=shrunken)
    assert not verdict.ok
    assert "omitted_issued_observation" in _kinds(verdict)


def _unused_shrunk_control(ledger, tmp_path):
    expected = _populate(ledger, tmp_path, roots=2, children=1)
    shrunken = _declare(ledger, {"root-0", "root-0-child-0"}, 1, 1)
    verdict = reconcile(observations=[o for o in ledger.observations
                                      if o.operation_id in {"root-0", "root-0-child-0"}],
                        attestations=ledger.attestations, failures=[],
                        anchor=ledger.anchor(), expected=shrunken)
    # a re-declared smaller boundary cannot make the missing pair disappear
    # silently: the anchor still carries the observations that were issued
    assert verdict.ok or "population_loss" in _kinds(verdict)


def test_registry_authority_is_the_expected_constant():
    registry = NegativeApprovalRegistry(authority_token="authority-token-0123456789")
    assert registry.authority == NEGATIVE_AUTHORITY
    assert AUTHORITATIVE_PRODUCER.endswith("/v2")
    assert ATTESTATION_ISSUER.endswith("/v2")
