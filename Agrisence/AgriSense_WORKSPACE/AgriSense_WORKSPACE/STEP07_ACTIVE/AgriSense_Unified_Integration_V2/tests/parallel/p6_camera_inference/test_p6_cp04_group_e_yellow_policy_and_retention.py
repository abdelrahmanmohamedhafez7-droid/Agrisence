"""P6 CP04 (Directive 05 Part B) — Group E: yellow-LED policy + retention.

Approved contract wording (master plan / F01 communication contract): "yellow
nonblocking 2-second pulse after backend durable upload receipt (not model
accuracy)". The committed durable receipt is the trigger; the 2 seconds is the
pulse DURATION, not a delay before eligibility (Directive 05-R1 reconciliation).

Proves:
* a yellow indication is PROPOSED ONLY for a verified durable receipt — never
  metadata-only, never uncommitted, never conflicting, never inference-derived,
  and NEVER actuated (no GPIO/LED); a trusted clock earlier than the commit
  instant fails closed;
* the lifecycle never claims or drives an LED;
* retention is a PROPOSAL + DRY-RUN report only: it deletes nothing, invents
  no durations, and a missing owner duration stays unconfigured.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp04_support as CS  # noqa: E402

LC = CS.LC
EV = CS.EV
RT = CS.RT


def _stored(tmp_path):
    env = CS.make_lifecycle(tmp_path)
    run = env["orch"].run_once(env["record"], run_inference=False)
    assert run.receipt is not None
    return env, run


# --------------------------------------------------------------------------- #
# E1 — yellow proposed for a verified durable receipt: the 2 s is the pulse
#      DURATION after the durable receipt, NOT a delay before eligibility
# --------------------------------------------------------------------------- #
def test_cp04_e1_yellow_pulse_after_durable_receipt_not_a_delay(tmp_path):
    env, run = _stored(tmp_path)
    committed = run.receipt.receipt_time_utc
    # The durable receipt is the trigger: eligible immediately at commit.
    p = EV.yellow_led_eligibility(
        verified_durable_receipt=run.receipt,
        receipt_store=env["rs"],
        now_utc=committed,  # zero elapsed
    )
    assert p.eligible is True
    assert p.reason_code == "YELLOW_ELIGIBLE_PROPOSAL_ONLY"
    assert p.pulse_seconds == 2.0
    assert p.nonblocking is True
    assert p.yellow_led_claimed is False
    assert p.physical_actuation_claimed is False
    # still eligible after the pulse window (the pulse is nonblocking; the
    # proposal never expires and never blocks anything).
    import datetime
    from scripts.parallel.p6_camera_inference import p6_inference_worker as W
    t = W.parse_utc(committed) + datetime.timedelta(seconds=2)
    after_iso = t.strftime("%Y-%m-%dT%H:%M:%SZ")
    p2 = EV.yellow_led_eligibility(
        verified_durable_receipt=run.receipt,
        receipt_store=env["rs"], now_utc=after_iso,
    )
    assert p2.eligible is True
    assert p2.reason_code == "YELLOW_ELIGIBLE_PROPOSAL_ONLY"
    assert p2.pulse_seconds == 2.0
    assert p2.yellow_led_claimed is False
    assert p2.physical_actuation_claimed is False
    # a trusted clock BEFORE the commit instant fails closed
    before_iso = (W.parse_utc(committed) - datetime.timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    p3 = EV.yellow_led_eligibility(
        verified_durable_receipt=run.receipt,
        receipt_store=env["rs"], now_utc=before_iso,
    )
    assert p3.eligible is False
    assert p3.reason_code == "YELLOW_TIME_BEFORE_COMMIT"
    assert p3.yellow_led_claimed is False
    assert p3.physical_actuation_claimed is False


def test_cp04_e2_yellow_never_for_metadata_only_or_uncommitted_or_conflicting(tmp_path):
    env, run = _stored(tmp_path)
    import datetime
    from scripts.parallel.p6_camera_inference import p6_inference_worker as W
    after_iso = (W.parse_utc(run.receipt.receipt_time_utc)
                 + datetime.timedelta(seconds=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    base = dict(
        verified_durable_receipt=run.receipt, receipt_store=env["rs"], now_utc=after_iso,
    )
    assert EV.yellow_led_eligibility(**base, metadata_only=True).reason_code == "YELLOW_NOT_METADATA_ONLY"
    assert EV.yellow_led_eligibility(**base, uncommitted=True).reason_code == "YELLOW_NOT_UNCOMMITTED_RECEIPT"
    assert EV.yellow_led_eligibility(**base, conflicting=True).reason_code == "YELLOW_NOT_CONFLICTING_CAPTURE"
    assert EV.yellow_led_eligibility(**base, inference_dependent=True).reason_code == "YELLOW_NOT_INFERENCE_DEPENDENT"
    for kw in ({"metadata_only": True}, {"uncommitted": True},
               {"conflicting": True}, {"inference_dependent": True}):
        p = EV.yellow_led_eligibility(**base, **kw)
        assert p.eligible is False
        assert p.yellow_led_claimed is False
        assert p.physical_actuation_claimed is False


def test_cp04_e3_yellow_requires_real_receipt_object():
    class _Fake:
        status = "provisional"
        receipt_id = "r1"
        receipt_time_utc = "2026-12-14T12:00:00Z"
    p = EV.yellow_led_eligibility(
        verified_durable_receipt=_Fake(), receipt_store=object(),
        now_utc="2026-12-14T12:00:10Z",
    )
    assert p.eligible is False
    assert p.reason_code == "YELLOW_REQUIRES_VERIFIED_DURABLE_RECEIPT"


def test_cp04_e4_lifecycle_never_claims_yellow_or_gpio(tmp_path):
    env = CS.make_lifecycle(tmp_path)
    rec = CS.run_lifecycle(env).record
    assert rec.yellow_led_claimed is False
    # Yellow eligibility is proposal-only and never an actuation.
    assert rec.durable_receipt is True
    assert rec.yellow_led_eligible in (True, False)


def test_cp04_e5_yellow_policy_pulse_is_contract_duration_constant():
    assert EV.YELLOW_POLICY_PULSE_SECONDS == 2.0
    assert not hasattr(EV, "YELLOW_POLICY_DELAY_SECONDS")


# --------------------------------------------------------------------------- #
# E5 — retention: proposal only, no deletion, no invented durations
# --------------------------------------------------------------------------- #
def test_cp04_e5b_retention_not_implemented_is_explicit():
    e = RT.retention_is_not_implemented()
    assert e.eligible is False
    assert e.reason_code == "RETENTION_NOT_IMPLEMENTED_PROPOSAL_ONLY"
    assert e.action_taken == "NONE"


def test_cp04_e6_retention_proposal_rejects_invalid_class_and_duration():
    import pytest
    with pytest.raises(ValueError):
        RT.Cp04LifecycleRetentionPolicyProposal(
            policy_version="p/1.0", tenant_id="t", farm_id="f", plot_id="p",
            crop="cucumber", subject_class="not_a_class",
        )
    with pytest.raises(ValueError):
        RT.Cp04LifecycleRetentionPolicyProposal(
            policy_version="p/1.0", tenant_id="t", farm_id="f", plot_id="p",
            crop="cucumber", subject_class="durable_receipt", retention_seconds=0,
        )


def test_cp04_e7_retention_dry_run_invents_no_duration_and_mutates_nothing(tmp_path):
    env, run = _stored(tmp_path)
    # Owner supplied NO duration -> reported unconfigured, never defaulted.
    policy = RT.Cp04LifecycleRetentionPolicyProposal(
        policy_version="owner-retention/1.0", tenant_id="tenant-a", farm_id="farm-1",
        plot_id="plot-1", crop="cucumber", subject_class="durable_receipt",
        retention_seconds=None,
    )
    before = env["service"].receipt_store.lookup(env["record"].scope, "cap-1")
    report = RT.dry_run_evaluate(
        policies=(policy,), now_utc="2027-01-01T00:00:00Z",
        subject_times_utc={run.receipt.receipt_id: run.receipt.receipt_time_utc},
    )
    assert report.deletions_performed == 0
    assert report.mutated_anything is False
    assert report.status == RT.CP04_RETENTION_STATUS
    assert report.mode == "DRY_RUN_REPORT_ONLY"
    assert report.entries[0].reason_code == "RETENTION_DURATION_NOT_CONFIGURED_BY_OWNER"
    assert report.entries[0].eligible is False
    # store mutated NOTHING
    after = env["service"].receipt_store.lookup(env["record"].scope, "cap-1")
    assert after == before


def test_cp04_e8_retention_dry_run_owner_duration_eligibility_report_only(tmp_path):
    env, run = _stored(tmp_path)
    policy = RT.Cp04LifecycleRetentionPolicyProposal(
        policy_version="owner-retention/1.0", tenant_id="tenant-a", farm_id="farm-1",
        plot_id="plot-1", crop="cucumber", subject_class="durable_receipt",
        retention_seconds=3600,
    )
    committed = run.receipt.receipt_time_utc
    # 1 hour + 1s after commit -> dry-run eligible (report only)
    from scripts.parallel.p6_camera_inference import p6_inference_worker as W
    import datetime
    later = (W.parse_utc(committed) + datetime.timedelta(seconds=3601)).strftime("%Y-%m-%dT%H:%M:%SZ")
    report = RT.dry_run_evaluate(
        policies=(policy,), now_utc=later,
        subject_times_utc={run.receipt.receipt_id: committed},
    )
    assert report.deletions_performed == 0
    assert report.entries[0].eligible is True
    assert report.entries[0].reason_code == "RETENTION_DRY_RUN_ELIGIBLE_REPORT_ONLY"
    assert report.entries[0].action_taken == "NONE"
    # The receipt row still exists (nothing deleted).
    assert env["service"].receipt_store.lookup_by_receipt_id(run.receipt.receipt_id) is not None
    # not-yet-eligible before the owner duration
    report2 = RT.dry_run_evaluate(
        policies=(policy,), now_utc=committed,
        subject_times_utc={run.receipt.receipt_id: committed},
    )
    assert report2.entries[0].eligible is False
    assert report2.entries[0].reason_code == "RETENTION_NOT_YET_ELIGIBLE"


def test_cp04_e9_retention_unknown_subject_time_not_guessed():
    policy = RT.Cp04LifecycleRetentionPolicyProposal(
        policy_version="owner-retention/1.0", tenant_id="t", farm_id="f",
        plot_id="p", crop="cucumber", subject_class="durable_receipt",
        retention_seconds=60,
    )
    report = RT.dry_run_evaluate(
        policies=(policy,), now_utc="2027-01-01T00:00:00Z",
        subject_times_utc={"r1": None},
    )
    assert report.entries[0].eligible is False
    assert report.entries[0].reason_code == "RETENTION_SUBJECT_TIME_UNKNOWN"
    assert report.deletions_performed == 0
