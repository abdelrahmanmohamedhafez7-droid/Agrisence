"""CP04: autonomous integrated operation of the services that actually exist.

Each control drives a **service**, not a mock of one: G02's durable job store, G04's alert store and
outbox, G03's capture lifecycle, and the accepted G01 authority. Where a real dependency is missing
(the model runtime, the climate model, any delivery provider) the control asserts that the product
reports it as unavailable, and the evidence records it as environment-blocked.

A "restart" here is a **new object graph over the same durable files**, which is the part of a restart
that changes behaviour: nothing is carried in memory. (CP01's separate-process control covers the
stronger case, a genuinely new interpreter.)
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from services.g01.identity import AuthenticationFailed
from services.g02.store import SchedulerStore, StaleWorkerRefused
from services.g04 import constants as C
from services.g04.a6 import G04_CAMPAIGN_OPENS, run_g04_campaign
from services.g04.errors import G04Refused
from services.g04.facts import g03_capture_evidence
from services.g04.lifecycle import AlertLifecycle
from services.g04.store import G04Store
from tests.g02 import _support as g02_support
from tests.g04 import _support as support4
from tests.g06 import _support as support

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)


# --------------------------------------------------------------------------- #
# G02: durable jobs survive a restart, fencing survives the restart too
# --------------------------------------------------------------------------- #
def _scheduler(tmp_path, *, name: str = "sched") -> SchedulerStore:
    allocation = tmp_path / name
    allocation.mkdir(mode=0o700, exist_ok=True)
    store = SchedulerStore(str(allocation), environment="broker")
    store.install(now=NOW)
    store.root = str(allocation)
    store.auth = g02_support.provision_authority(store.root)
    store.grant = store.auth["grant"]
    return store


def _reopen(store: SchedulerStore) -> SchedulerStore:
    """A new object graph over the same durable state: the memory is gone, the data is not."""
    reopened = SchedulerStore(store.root, environment="broker")
    reopened.root = store.root
    reopened.auth = store.auth
    reopened.grant = store.grant
    return reopened


def test_a_claimed_job_survives_a_restart_and_is_recovered_after_its_lease(tmp_path):
    store = _scheduler(tmp_path)
    job = store.enqueue(job_family="irrigation.schedule", payload={"dose_ml": 120},
                        idempotency_key="g06-restart-1", farm="farm-a", plot="plot-1",
                        **store.grant, now=NOW)
    assert job["state"] == "created"
    claim = store.claim("worker-a", lease_s=30, now=NOW)
    assert claim and claim["job_id"] == job["job"]["job_id"]

    restarted = _reopen(store)
    still_leased = restarted.claim("worker-b", lease_s=30, now=NOW + timedelta(seconds=5))
    assert still_leased is None                        # the lease is honoured across the restart
    # recovery is a declared operation, not an implicit side effect of claiming: the restarted
    # scheduler must sweep the leases it inherits, and it reports a disposition per job
    sweep = restarted.reconcile_expired(now=NOW + timedelta(seconds=31))
    after_sweep = restarted.job(job["job"]["job_id"])
    assert after_sweep["state"] != "leased"       # the inherited lease is never silently held
    assert sweep["count"] >= 1 or after_sweep["state"] in {"blocked", "terminal_failed"}, sweep
    for receipt in sweep["recovered"]:
        assert {"job_id", "state", "code"} <= set(receipt), receipt
        if receipt["state"] == "blocked":
            # an unprovable effect is *blocked for review*, never silently re-run
            assert receipt["code"] == "EFFECT_OUTCOME_UNCERTAIN", receipt
    # without a declared domain probe nothing can prove the dose was or was not applied, so the
    # only honest disposition is "blocked for review" — the job must not be handed to a new worker
    assert after_sweep["state"] == "blocked", after_sweep
    assert sweep["recovered"] and sweep["recovered"][0]["state"] == "blocked"
    assert restarted.claim("worker-b", lease_s=30, now=NOW + timedelta(seconds=31)) is None


def test_the_worker_that_died_cannot_complete_after_its_job_was_recovered(tmp_path):
    store = _scheduler(tmp_path)
    store.enqueue(job_family="irrigation.schedule", payload={"dose_ml": 120},
                  idempotency_key="g06-fence-1", farm="farm-a", plot="plot-1",
                  **store.grant, now=NOW)
    claim = store.claim("worker-a", lease_s=30, now=NOW)
    restarted = _reopen(store)

    def proves_nothing_committed(store_, job_id):
        """A declared probe: the test's irrigation domain keeps no journal, so nothing was written."""
        return "NO_EFFECT"

    sweep = restarted.reconcile_expired(now=NOW + timedelta(seconds=31),
                                        probes={"irrigation.schedule": proves_nothing_committed})
    assert sweep["count"] == 1, sweep
    assert sweep["recovered"][0]["state"] != "blocked", sweep
    recovered = restarted.claim("worker-b", lease_s=30, now=NOW + timedelta(seconds=31))
    assert recovered and recovered["job_id"] == claim["job_id"]
    assert recovered["fence"] > claim["fence"], (claim["fence"], recovered["fence"])
    with pytest.raises(StaleWorkerRefused):
        restarted.complete(claim, outcome_code="SUCCEEDED", effect_kind="irrigation.dose",
                           now=NOW + timedelta(seconds=32))
    state = restarted.job(claim["job_id"])
    assert state["lease_owner"] == "worker-b"
    assert state["state"] != "SUCCEEDED"


def test_one_idempotency_key_is_still_one_job_after_a_restart(tmp_path):
    store = _scheduler(tmp_path)
    first = store.enqueue(job_family="irrigation.schedule", payload={"dose_ml": 100},
                          idempotency_key="g06-dedup-1", farm="farm-a", plot="plot-1",
                          **store.grant, now=NOW)
    restarted = _reopen(store)
    second = restarted.enqueue(job_family="irrigation.schedule", payload={"dose_ml": 100},
                               idempotency_key="g06-dedup-1", farm="farm-a", plot="plot-1",
                               **restarted.grant, now=NOW)
    assert second["state"] == "duplicate"
    assert second["job"]["job_id"] == first["job"]["job_id"]


# --------------------------------------------------------------------------- #
# G04: outbox leases, recovery, duplicate delivery and revocation
# --------------------------------------------------------------------------- #
def _alerts(tmp_path, *, clock):
    store = G04Store(str(tmp_path / "g04"), clock=clock)
    store.install()
    lifecycle = AlertLifecycle(store, allocation=support4.allocation_scope(), clock=clock,
                               authority=support4.fixture_authority(), strict_provenance=True)
    lifecycle.assign_node(node_id="node-1", farm_id="farm-a", plot_id="plot-1", actor="owner-a")
    lifecycle.register_recipient(recipient_id="rcp-a", principal_id="operator-a",
                                 farm_id="farm-a", plot_id="plot-1", actor="owner-a")
    return store, lifecycle


class _Provider:
    """A dispatcher double that is explicit about being a double."""

    def __init__(self, outcome: str = C.PROVIDER_DELIVERED) -> None:
        self.outcome = outcome
        self.sent: list[str] = []

    def send(self, notification: dict) -> dict:
        self.sent.append(notification["notification_id"])
        return {"outcome": self.outcome}


def test_a_claimed_notification_is_recovered_after_a_restart(tmp_path):
    clock = support4.FakeClock(start=NOW)
    store, lifecycle = _alerts(tmp_path, clock=clock)
    lifecycle.admit(support4.fact(observed=clock()))
    claimed = store.claim_due(moment=clock(), worker_id="worker-a", lease_s=C.DELIVERY_LEASE_S)
    assert len(claimed) == 1

    restarted_store = G04Store(str(tmp_path / "g04"), clock=clock)
    restarted = AlertLifecycle(restarted_store, allocation=support4.allocation_scope(),
                               clock=clock, authority=support4.fixture_authority(),
                               strict_provenance=True)
    clock.advance(C.DELIVERY_LEASE_S + 1)
    provider = _Provider()
    result = restarted.worker_pass(worker_id="worker-b", dispatcher=provider)
    assert result["recovered_leases"] == 1
    assert result["claimed"] == 1
    assert len(provider.sent) == 1
    # the worker that died cannot then record a completion for the same claim
    with pytest.raises(G04Refused):
        restarted_store.record_attempt(
            notification_id=claimed[0]["notification_id"], worker_id="worker-a",
            outcome=C.PROVIDER_DELIVERED, moment=clock(),
            lease_token=claimed[0]["lease_token"], lease_epoch=claimed[0]["lease_epoch"])


def test_a_delivered_notification_is_not_delivered_again(tmp_path):
    clock = support4.FakeClock(start=NOW)
    store, lifecycle = _alerts(tmp_path, clock=clock)
    lifecycle.admit(support4.fact(observed=clock()))
    provider = _Provider()
    first = lifecycle.worker_pass(worker_id="worker-1", dispatcher=provider)
    second = lifecycle.worker_pass(worker_id="worker-2", dispatcher=provider)
    assert first["claimed"] == 1 and second["claimed"] == 0
    assert len(provider.sent) == 1
    assert store.notifications()[0]["state"] == C.DELIVERY_DELIVERED


def test_a_duplicate_producer_event_is_one_alert_many_occurrences(tmp_path):
    clock = support4.FakeClock(start=NOW)
    store, lifecycle = _alerts(tmp_path, clock=clock)
    first = lifecycle.admit(support4.fact(observed=clock()))
    second = lifecycle.admit(support4.fact(observed=clock()))
    assert second.duplicate is True
    assert second.alert["alert_id"] == first.alert["alert_id"]
    assert second.alert["occurrences"] == 2
    assert len(store.notifications()) == 1          # one incident owes one notification


def test_a_revoked_operator_session_stops_the_lifecycle_mid_flight(tmp_path, monkeypatch):
    """Revocation is authoritative: the next operational act is refused, not queued.

    The control runs against its own accepted authority (a real G01 authority over a temporary
    database), because revoking the *process-wide* session would leave a revoked principal behind
    for every later suite in the same interpreter -- a test contaminating the product.
    """
    import os

    from services.g01 import operational_authority
    from services.g01.identity import AuthenticationFailed, G01Authority
    from services.g01.operational_authority import OperationalAuthorityError, require_operational
    from tests.g02 import _support as g02_support

    allocation = tmp_path / "authority"
    os.makedirs(str(allocation), mode=0o700)
    grant = g02_support.provision_authority(str(allocation))
    authority = G01Authority(os.path.join(str(allocation), "authority.sqlite3"))
    monkeypatch.setattr(operational_authority, "_authority", lambda: authority)

    # a real login on the real accepted authority: the token, not an id handed back by support
    session = authority.authenticate("owner", g02_support.PASSWORD)
    actor = authority.resolve_session(session)      # a fresh login, not the support session
    allowed = require_operational(operation="rule.activate", target="rule1/x", actor=session)
    assert allowed["mode"].startswith("operator") and allowed["principal"] == actor.user_id

    authority.revoke_session(actor, actor.session_id, reason="g06 revocation control")

    with pytest.raises(AuthenticationFailed):
        authority.resolve_session(session)
    with pytest.raises(OperationalAuthorityError) as refused:
        require_operational(operation="rule.activate", target="rule1/x", actor=session)
    assert refused.value.code == "AUTHORITY_REVOKED"
    # the session is gone from the durable store, not merely from this handle's cache
    with pytest.raises(AuthenticationFailed):
        G01Authority(os.path.join(str(allocation), "authority.sqlite3")).resolve_session(session)


# --------------------------------------------------------------------------- #
# G03 camera degradation is independent of the alert plane
# --------------------------------------------------------------------------- #
def test_camera_degradation_is_durable_and_does_not_depend_on_the_alert_store(tmp_path):
    """The capture plane can degrade while the alert plane keeps working -- and says so.

    Degradation is *produced deliberately* (the supported ``G03Unavailable`` boundary), not
    borrowed from a host that happens to lack torch.
    """
    from tests.g03 import _support as g03_support

    world = support4.provision_g03(tmp_path / "g03root",
                                   predictor=g03_support.unavailable_predictor())
    world["lifecycle"].worker_pass(worker_id="g03-worker-1")
    evidence = g03_capture_evidence(world["root"], world["capture_id"])
    assert evidence["stage"] in {"UNAVAILABLE_OR_DEGRADED", "TERMINAL_FAILURE"}
    assert evidence["projection_module_imported"] is False

    clock = support4.FakeClock()
    store, lifecycle = _alerts(tmp_path, clock=clock)
    lifecycle.admit(support4.fact(observed=clock()))          # the alert plane is unaffected
    assert store.alerts()[0]["fact_kind"] == "tank_low"
    # and G04 admits the camera degradation only from the durable evidence it can re-read
    from services.g04.facts import g03_facts
    facts = g03_facts(evidence, allocation=support4.allocation_scope(), moment=clock())
    assert facts and facts[0].kind == "inference_degraded"


# --------------------------------------------------------------------------- #
# A6 reconciliation over the real operations the campaign performed
# --------------------------------------------------------------------------- #
def test_the_integrated_campaign_reconciles_its_own_operations(tmp_path):
    clock = support4.FakeClock()
    g02 = support4.provision_g02(tmp_path / "g02", moment=clock())
    g03 = support4.provision_g03(tmp_path / "g03world")
    authority, grant = support4.real_authority(tmp_path / "auth")
    from services.g01.identity import VerifiedActor

    actor = VerifiedActor(user_id=grant["subject"], session_id=grant["session"], domain="human")
    operator = support4.add_operator(grant, farm="farm-a", plot="plot-1",
                                     username="g06-operator-1")
    recipient = {"recipient_id": "rcp-operator-1", "principal_id": operator["subject"],
                 "farm": "farm-a", "plot": "plot-1", "session": operator["session"]}
    campaign = run_g04_campaign(g04_root=str(tmp_path / "g04"), g02_root=g02["root"],
                                g03_root=g03["root"], capture_id=g03["capture_id"],
                                allocation=support4.allocation_scope(), authority=authority,
                                actor=actor, recipient=recipient, clock=clock)
    assert campaign["verdict_ok"] is True, campaign["verdict_errors"]
    assert campaign["campaign_opens_observed"] == G04_CAMPAIGN_OPENS
    assert campaign["verdict_facts"]["failures"] == 0
    assert campaign["undeclared_observed"] == []
    assert campaign["stage_failures"] == []
