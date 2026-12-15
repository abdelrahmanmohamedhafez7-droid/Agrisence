"""P6 Directive 06 (CP05) — PRE-CORRECTION FINDINGS REPRODUCER (R14..R16).

Runs against the UNMODIFIED entry subject (96d2544e) using the CP01 venv.
Every discriminator (A..H) exercises a candidate finding on the entry code;
controls (A..J) are behaviours that must hold before AND after correction.

Output convention (mirrors CP02/CP03 corrective evidence):
  == R1x: <title> ==
  ...observed fact lines...
  R1x_DISCRIMINATOR_<letter>_REPRODUCED: True|False
  CONTROL_<letter>: ...
"""
from __future__ import annotations

import copy
import dataclasses
import datetime
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path("/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2")
TESTS = ROOT / "tests/parallel/p6_camera_inference"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TESTS))

import p6_cp04_support as CS  # noqa: E402
import p6_cp03_support as SUP03  # noqa: E402

LC = CS.LC
W = CS.W
ADM = CS.ADM
EV = CS.EV
RT = CS.RT
STORE = CS.STORE

ENV = os.environ.get("P6_REPRO_ENV", "cp01-venv")


def sec(title):
    print("\n== " + title + " ==")


def handoff_of(service, env, record):
    payload = env["payload"]
    envelope = SUP03.make_upload_envelope(
        payload, capture_id=record.capture_id, node_id=record.node_id,
        boot_id=record.boot_id, session_id=record.session_id,
        binding_revision=record.binding_revision,
    )
    res = service.ingest(
        envelope, payload, admission=LC.build_admission_for(record),
        authority=env["iface"].capture_authority(record),
    )
    assert res.accepted and res.handoff is not None, (res.reason_code, res.detail)
    return res


def stored_env(tmp, name, **kw):
    """Phase-1 lifecycle: durable receipt + owner grants registered."""
    d = tmp / name
    env = CS.make_lifecycle(d, **kw)
    first = env["orch"].run_once(env["record"], run_inference=False)
    assert first.receipt is not None, first.record.as_dict()
    CS.add_grants_for_receipt(env, first.receipt)
    return env, first


def make_bare_worker(env, **kw):
    return W.P6InferenceWorker(
        byte_store=env["bs"], receipt_store=env["rs"], job_store=env["js"],
        clock=env["clock"], authority=None, inference_authority=None,
        predictor=SUP03.FixturePredictor(), service=env["service"],
        enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
        **kw,
    )


def digest_iso(committed, delta_s):
    return (W.parse_utc(committed) + datetime.timedelta(seconds=delta_s)).strftime("%Y-%m-%dT%H:%M:%SZ")


def main():
    print("P6 Directive 06 (CP05) — ORIGINAL FINDINGS REPRODUCERS R14..R16 (entry code 96d2544e, unmodified)")
    print("entry_head=96d2544ee079492db3db78729d449155c0f41cca")
    print("entry_tree=1db831aa74f6c3d69889b03ae65eaa2f8271e3b3")
    print("runtime=" + sys.version.split()[0] + " env=" + ENV)

    with tempfile.TemporaryDirectory(prefix="p6-d06-repro-") as td:
        tmp = Path(td)
        os.chmod(tmp, 0o700)

        # ================================================================= #
        # R14 — CP03 handoff identity policy + persisted job identity
        # ================================================================= #
        sec("R14: handoff identity comparison vs ONE receipt identity policy (identities_match)")
        env, first = stored_env(tmp, "r14a")
        record = env["record"]
        receipt = first.receipt
        res = handoff_of(env["service"], env, record)
        handoff = res.handoff
        # A1: worker equipped ONLY with the owner inference-grant authority
        #     (R11 separation: no legacy upload authority) must accept a valid handoff.
        bare_worker = make_bare_worker(env)
        bare_worker.inference_authority = env["ga"]  # configured owner inference authority only
        acc = bare_worker.accept_handoff(handoff)
        print(f"worker configured with inference authority only (authority=None): accepted={acc.accepted} reason={acc.reason_code} detail={acc.detail[:110]}")
        # A2: stripping the legacy authority_id from the handoff flips the outcome.
        stripped = copy.deepcopy(handoff)
        stripped["authority_id"] = None
        acc2 = bare_worker.accept_handoff(stripped)
        print(f"same handoff with legacy authority_id=None: accepted={acc2.accepted} reason={acc2.reason_code}")
        # A3: lease_id (explicitly NOT an identity field per R05 policy) is compared
        #     as if it were identity by the ad-hoc 15-pair list.
        lease_tampered = copy.deepcopy(handoff)
        lease_tampered["lease_id"] = "lease-OTHER"
        acc3 = env["worker"].accept_handoff(lease_tampered, admission=LC.build_admission_for(record),
                                            authority=env["iface"].capture_authority(record))
        print(f"lease_id tampered (non-identity field per RECEIPT_IDENTITY_FIELDS): accepted={acc3.accepted} reason={acc3.reason_code} detail={acc3.detail[-70:]}")
        print(f"RECEIPT_IDENTITY_FIELDS={list(STORE.RECEIPT_IDENTITY_FIELDS)}")
        print(f"lease_id_in_identity_policy={'lease_id' in STORE.RECEIPT_IDENTITY_FIELDS} authority_id_in_identity_policy={'authority_id' in STORE.RECEIPT_IDENTITY_FIELDS}")
        r14a = (acc.accepted is False and acc.reason_code == "HANDOFF_RECEIPT_MISMATCH"
                and "authority_id" in acc.detail
                and acc2.accepted is True
                and acc3.accepted is False)
        print(f"R14_DISCRIMINATOR_A_REPRODUCED: {r14a}")

        sec("R14: persisted job deterministic identity is not re-derived on consumption")
        env2, first2 = stored_env(tmp, "r14b")
        rec2 = env2["record"]
        res2 = handoff_of(env2["service"], env2, rec2)
        acc_j = env2["worker"].accept_handoff(
            res2.handoff, admission=LC.build_admission_for(rec2),
            authority=env2["iface"].capture_authority(rec2),
            inference_authority=env2["ga"],
        )
        assert acc_j.accepted, (acc_j.reason_code, acc_j.detail)
        job_id = acc_j.job.job_id
        expected_id, expected_sha = W.deterministic_job_id(
            res2.receipt, ADM.REGISTRY_ACTIVE_VERSIONS["cucumber"]
        )
        with sqlite3.connect(str(env2["js"].path)) as conn:
            conn.execute("UPDATE inference_jobs SET job_identity_sha256=? WHERE job_id=?", ("0" * 64, job_id))
        row = env2["js"].get_job(job_id)
        print(f"tampered persisted job_identity_sha256={row.job_identity_sha256[:16]}... (expected deterministic {expected_sha[:16]}...)")
        run = env2["worker"].process_persisted_job(job_id)
        print(f"process_persisted_job after job_identity_sha256 tamper: outcome={run.outcome} reason={run.reason_code} published={run.published}")
        r14b = (row.job_identity_sha256 != expected_sha and run.published is True)
        print(f"R14_DISCRIMINATOR_B_REPRODUCED: {r14b}")

        # ================================================================= #
        # R15 — result read authority: operation confusion + authority override
        # ================================================================= #
        sec("R15: read_terminal_result operation confusion (infer grant discloses result)")
        env3 = CS.make_lifecycle(tmp / "r15a", grant_operations=(ADM.GRANT_OPERATION_INFER,))
        run3 = CS.run_lifecycle(env3)
        rec3 = run3.record
        job3 = rec3.inference_job_id
        assert rec3.inference_state == W.STATE_SUCCEEDED and job3, rec3.as_dict()
        rb_default = env3["worker"].read_terminal_result(job3)
        print(f"read_terminal_result(default read_result): found={rb_default.found} reason={rb_default.reason_code}")
        rb_infer = env3["worker"].read_terminal_result(job3, operation=ADM.GRANT_OPERATION_INFER)
        pred = (rb_infer.payload or {}).get("prediction") or {}
        print(f"read_terminal_result(operation='infer') with only an infer grant: found={rb_infer.found} reason={rb_infer.reason_code} authorized={rb_infer.authorized} predicted_class={pred.get('predicted_class')}")
        r15a = (rb_default.found is False and rb_infer.found is True and rb_infer.authorized is True)
        print(f"R15_DISCRIMINATOR_C_REPRODUCED: {r15a}")

        sec("R15: caller-supplied inference authority overrides configured authority + ambient auto-discovery")
        env4, first4 = stored_env(tmp, "r15b")
        rec4 = env4["record"]
        res4 = handoff_of(env4["service"], env4, rec4)
        acc4 = env4["worker"].accept_handoff(
            res4.handoff, admission=LC.build_admission_for(rec4),
            authority=env4["iface"].capture_authority(rec4),
            inference_authority=env4["ga"],
        )
        assert acc4.accepted
        job4 = acc4.job.job_id
        minted_infer = SUP03.inference_authority_with(
            SUP03.grant_for_receipt(res4.receipt, operation=ADM.GRANT_OPERATION_INFER))
        minted_read = SUP03.inference_authority_with(
            SUP03.grant_for_receipt(res4.receipt, operation=ADM.GRANT_OPERATION_READ_RESULT))
        # C1: a worker with NO configured authority accepts a caller-minted authority
        #     and auto-discovers the grant by job id (no explicit grant_id).
        bare4 = make_bare_worker(env4)
        run4 = bare4.process_persisted_job(job4, inference_authority=minted_infer)
        print(f"bare worker process_persisted_job(inference_authority=<caller-minted>) no grant_id: outcome={run4.outcome} reason={run4.reason_code} published={run4.published}")
        # C2: read_terminal_result with a caller-minted grant_authority, no grant_id.
        bare5 = make_bare_worker(env4)
        rb4 = bare5.read_terminal_result(job4, grant_authority=minted_read)
        print(f"bare worker read_terminal_result(grant_authority=<caller-minted>) no grant_id: found={rb4.found} reason={rb4.reason_code} authorized={rb4.authorized}")
        # C3: override of a CONFIGURED authority by a caller-supplied one.
        configured = env4["worker"].read_terminal_result(job4)
        overridden = env4["worker"].read_terminal_result(job4, grant_authority=minted_read)
        print(f"configured-authority read: found={configured.found} reason={configured.reason_code}; overridden read: found={overridden.found} reason={overridden.reason_code}")
        r15b = (run4.published is True and rb4.found is True and rb4.authorized is True and overridden.found is True)
        print(f"R15_DISCRIMINATOR_D_REPRODUCED: {r15b}")

        sec("R15: service read_bytes_for_inference auto-discovers grant for caller-supplied authority")
        data = env4["service"].read_bytes_for_inference(
            grant_authority=minted_infer, receipt_id=res4.receipt.receipt_id,
            inference_job_id=job4, authorized_operation=ADM.GRANT_OPERATION_INFER,
            model_version="cucumber-model-v1.0.0",
        )
        print(f"read_bytes_for_inference(grant_authority=<caller-minted>, grant_id absent): bytes={len(data)}")
        r15c = len(data) == res4.receipt.byte_length
        print(f"R15_DISCRIMINATOR_E_REPRODUCED: {r15c}")

        # ================================================================= #
        # R16 — CP04 yellow policy + retention trusted facts
        # ================================================================= #
        sec("R16: yellow_led_eligibility caller-supplied commit instant + duck-typed receipt")
        env6, first6 = stored_env(tmp, "r16a")
        receipt6 = first6.receipt
        committed6 = receipt6.receipt_time_utc
        before6 = digest_iso(committed6, -1)
        natural = EV.yellow_led_eligibility(verified_durable_receipt=receipt6, now_utc=before6)
        overridden = EV.yellow_led_eligibility(
            verified_durable_receipt=receipt6, now_utc=before6,
            receipt_committed_at_utc="2020-01-01T00:00:00Z",
        )
        print(f"trusted now = commit - 1s: eligible={natural.eligible} reason={natural.reason_code}")
        print(f"trusted now = commit - 1s + receipt_committed_at_utc='2020-01-01T00:00:00Z': eligible={overridden.eligible} reason={overridden.reason_code} seconds_since_receipt={overridden.seconds_since_receipt}")
        class _DuckDurable:
            status = "durable"
            receipt_id = "rcpt-DUCK"
            receipt_time_utc = committed6
        duck = EV.yellow_led_eligibility(verified_durable_receipt=_DuckDurable(), now_utc=committed6)
        print(f"duck-typed object with status='durable' (not a CommittedReceipt): eligible={duck.eligible} reason={duck.reason_code}")
        r16a = (natural.eligible is False and natural.reason_code == "YELLOW_TIME_BEFORE_COMMIT"
                and overridden.eligible is True and duck.eligible is True)
        print(f"R16_DISCRIMINATOR_F_REPRODUCED: {r16a}")

        sec("R16: lifecycle yellow derivation bypasses the approved yellow policy (no trusted-time check)")
        future_receipt = dataclasses.replace(receipt6, receipt_time_utc=digest_iso(committed6, 3600))
        policy_view = EV.yellow_led_eligibility(
            verified_durable_receipt=future_receipt, now_utc=env6["clock"].now().strftime("%Y-%m-%dT%H:%M:%SZ"))
        lifecycle_view = env6["orch"]._yellow_eligible(future_receipt)
        print(f"receipt commit instant = trusted clock + 3600s:")
        print(f"  CP04 yellow policy -> eligible={policy_view.eligible} reason={policy_view.reason_code}")
        print(f"  lifecycle _yellow_eligible -> yellow_led_eligible={lifecycle_view}")
        r16g = (policy_view.eligible is False and policy_view.reason_code == "YELLOW_TIME_BEFORE_COMMIT"
                and lifecycle_view is True)
        print(f"R16_DISCRIMINATOR_G_REPRODUCED: {r16g}")

        sec("R16: retention dry-run ignores policy scope + accepts a bool duration")
        policy_a = RT.Cp04LifecycleRetentionPolicyProposal(
            policy_version="owner-retention/1.0", tenant_id="tenant-A", farm_id="farm-1",
            plot_id="plot-1", crop="cucumber", subject_class="durable_receipt", retention_seconds=60)
        report = RT.dry_run_evaluate(
            policies=(policy_a,), now_utc="2027-01-01T00:00:00Z",
            subject_times_utc={"tenant-B/farm-9/plot-9/tomato/rcpt-x": "2026-12-14T12:00:00Z"})
        entry = report.entries[0]
        print(f"policy scope=tenant-A/farm-1/plot-1/cucumber vs subject 'tenant-B/farm-9/plot-9/tomato/rcpt-x': eligible={entry.eligible} reason={entry.reason_code}")
        try:
            pol_bool = RT.Cp04LifecycleRetentionPolicyProposal(
                policy_version="p/1.0", tenant_id="t", farm_id="f", plot_id="p", crop="cucumber",
                subject_class="durable_receipt", retention_seconds=True)
            bool_accepted = True
            print(f"retention_seconds=True accepted: {pol_bool.retention_seconds!r}")
        except ValueError as exc:
            bool_accepted = False
            print(f"retention_seconds=True rejected: {exc}")
        r16h = (entry.eligible is True and bool_accepted is True)
        print(f"R16_DISCRIMINATOR_H_REPRODUCED: {r16h}")

        # ================================================================= #
        # CONTROLS A..J — must hold BEFORE and AFTER the corrections
        # ================================================================= #
        sec("CONTROLS A..J (must hold before and after)")
        # Control A: valid handoff accepted by a fully configured worker.
        envc, firstc = stored_env(tmp, "ctl")
        recc = envc["record"]
        res_c = handoff_of(envc["service"], envc, recc)
        acc_c = envc["worker"].accept_handoff(
            res_c.handoff, admission=LC.build_admission_for(recc),
            authority=envc["iface"].capture_authority(recc),
            inference_authority=envc["ga"],
        )
        print(f"CONTROL_A: valid handoff accepted={acc_c.accepted} reason={acc_c.reason_code} state={acc_c.job.state if acc_c.job else None} created={acc_c.created}")
        # Control B: trusted internal path auto-discovery succeeds (R10 requirement)
        run_c = envc["worker"].process_persisted_job(acc_c.job.job_id)
        rb_c = envc["worker"].read_terminal_result(acc_c.job.job_id)
        print(f"CONTROL_B: configured-authority read_terminal_result(job_id) found={rb_c.found} digest_ok={rb_c.digest_ok} authorized={rb_c.authorized} reason={rb_c.reason_code}")
        # Control C: bare worker / empty configured authority refusals
        rbc1 = make_bare_worker(envc).read_terminal_result(acc_c.job.job_id)
        env_empty = copy.copy(envc)
        empty_worker = SUP03.make_worker(
            envc["service"], envc["bs"], envc["rs"], envc["js"], envc["clock"],
            authority=envc["iface"].capture_authority(recc),
            inference_authority=SUP03.inference_authority_with(),
            enforce_cpu_policy=False,
        )
        rbc2 = empty_worker.read_terminal_result(acc_c.job.job_id)
        print(f"CONTROL_C: bare -> found={rbc1.found} reason={rbc1.reason_code}; empty-configured -> found={rbc2.found} reason={rbc2.reason_code}")
        # Control D: explicit grant_id with a caller-supplied authority is verified on binding
        wrong_cap_grant = SUP03.grant_for_receipt(res_c.receipt, capture_id="cap-OTHER",
                                                  operation=ADM.GRANT_OPERATION_INFER)
        envd, firstd = stored_env(tmp, "ctld")
        res_d = handoff_of(envd["service"], envd, envd["record"])
        acc_d = envd["worker"].accept_handoff(
            res_d.handoff, inference_authority=SUP03.inference_authority_with(wrong_cap_grant),
            grant_id=wrong_cap_grant.grant_id,
        )
        print(f"CONTROL_D: explicit grant_id wrong capture -> accepted={acc_d.accepted} reason={acc_d.reason_code}")
        # Control E: revoked/expired/wrong-scope grants refused on the configured path
        env_e = CS.make_lifecycle(tmp / "ctle")
        first_e = env_e["orch"].run_once(env_e["record"], run_inference=False)
        for op in (ADM.GRANT_OPERATION_INFER, ADM.GRANT_OPERATION_READ_RESULT):
            env_e["ga"].add_grant(SUP03.grant_for_receipt(first_e.receipt, operation=op))
        res_e = handoff_of(env_e["service"], env_e, env_e["record"])
        acc_e = env_e["worker"].accept_handoff(
            res_e.handoff, admission=LC.build_admission_for(env_e["record"]),
            authority=env_e["iface"].capture_authority(env_e["record"]),
            inference_authority=env_e["ga"])
        ok_e = acc_e.accepted
        run_e = env_e["worker"].process_persisted_job(acc_e.job.job_id)
        for g in list(env_e["ga"].grants.values()):
            if g.authorized_operation == ADM.GRANT_OPERATION_READ_RESULT:
                env_e["ga"].revoke_grant(g.grant_id)
        rb_e = env_e["worker"].read_terminal_result(acc_e.job.job_id)
        print(f"CONTROL_E: accepted={ok_e} run={run_e.outcome} after-revoke read: found={rb_e.found} reason={rb_e.reason_code}")
        # Control F: identity-field tamper still refused naming the field
        bad = copy.deepcopy(res_c.handoff)
        bad["node_id"] = "cam-EVIL"
        acc_f = envc["worker"].accept_handoff(bad, admission=LC.build_admission_for(recc),
                                              authority=envc["iface"].capture_authority(recc))
        print(f"CONTROL_F: node_id tamper -> accepted={acc_f.accepted} reason={acc_f.reason_code} names_node_id={'node_id' in acc_f.detail}")
        # Control G: yellow policy core controls
        cg = firstc.receipt
        at = EV.yellow_led_eligibility(verified_durable_receipt=cg, now_utc=cg.receipt_time_utc)
        after = EV.yellow_led_eligibility(verified_durable_receipt=cg, now_utc=digest_iso(cg.receipt_time_utc, 2))
        before = EV.yellow_led_eligibility(verified_durable_receipt=cg, now_utc=digest_iso(cg.receipt_time_utc, -1))
        base = dict(verified_durable_receipt=cg, now_utc=after.receipt_id and digest_iso(cg.receipt_time_utc, 10))
        flags = [
            EV.yellow_led_eligibility(**base, metadata_only=True).reason_code,
            EV.yellow_led_eligibility(**base, uncommitted=True).reason_code,
            EV.yellow_led_eligibility(**base, conflicting=True).reason_code,
            EV.yellow_led_eligibility(**base, inference_dependent=True).reason_code,
        ]
        print(f"CONTROL_G: at_commit={at.eligible}/{at.reason_code} pulse={at.pulse_seconds} nonblocking={at.nonblocking}; +2s={after.eligible}; -1s={before.eligible}/{before.reason_code}; flags={flags}")
        # Control H: retention dry-run with owner duration (store untouched)
        pol = RT.Cp04LifecycleRetentionPolicyProposal(
            policy_version="owner-retention/1.0", tenant_id="tenant-a", farm_id="farm-1",
            plot_id="plot-1", crop="cucumber", subject_class="durable_receipt",
            retention_seconds=3600)
        committed_c = firstc.receipt.receipt_time_utc
        rep0 = RT.dry_run_evaluate(policies=(pol,), now_utc=committed_c,
                                   subject_times_utc={firstc.receipt.receipt_id: committed_c})
        rep1 = RT.dry_run_evaluate(policies=(pol,), now_utc=digest_iso(committed_c, 3601),
                                   subject_times_utc={firstc.receipt.receipt_id: committed_c})
        pol_none = RT.Cp04LifecycleRetentionPolicyProposal(
            policy_version="owner-retention/1.0", tenant_id="tenant-a", farm_id="farm-1",
            plot_id="plot-1", crop="cucumber", subject_class="durable_receipt", retention_seconds=None)
        rep_none = RT.dry_run_evaluate(policies=(pol_none,), now_utc=committed_c,
                                       subject_times_utc={firstc.receipt.receipt_id: committed_c})
        print(f"CONTROL_H: age0={rep0.entries[0].eligible}/{rep0.entries[0].reason_code} age3601={rep1.entries[0].eligible}/{rep1.entries[0].reason_code} none={rep_none.entries[0].reason_code} deletions={rep1.deletions_performed} mutated={rep1.mutated_anything}")
        # Control I: full synthetic lifecycle
        env_i = CS.make_lifecycle(tmp / "ctli")
        run_i = CS.run_lifecycle(env_i)
        rec_i = run_i.record
        print(f"CONTROL_I: lifecycle status={rec_i.status} state={rec_i.inference_state} readable={rec_i.result_readable} digest_ok={rec_i.result_digest_ok}")
        # Control J: persisted consumer happy path on fresh worker
        env_j, first_j = stored_env(tmp, "ctlj")
        res_j = handoff_of(env_j["service"], env_j, env_j["record"])
        acc_j2 = env_j["worker"].accept_handoff(
            res_j.handoff, admission=LC.build_admission_for(env_j["record"]),
            authority=env_j["iface"].capture_authority(env_j["record"]),
            inference_authority=env_j["ga"])
        consumer = SUP03.make_worker(
            env_j["service"], env_j["bs"], env_j["rs"], env_j["js"], env_j["clock"],
            authority=env_j["iface"].capture_authority(env_j["record"]),
            inference_authority=env_j["ga"], enforce_cpu_policy=False)
        run_j = consumer.process_persisted_job(acc_j2.job.job_id)
        print(f"CONTROL_J: independent consumer outcome={run_j.outcome} published={run_j.published} digest_ok={bool(run_j.result_digest)}")

    print("\nREPRODUCER_DONE")


if __name__ == "__main__":
    main()
