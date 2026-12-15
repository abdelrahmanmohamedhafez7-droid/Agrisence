"""P6 CP04 (Directive 05 Part B) shared test support for the camera lifecycle.

FIXTURE PROVENANCE
------------------
* JPEG payloads come from `p6_cp02_support.generate_valid_jpeg` —
  GENERATED_DETERMINISTIC_TEST_INPUT, not physical camera captures.
* `FixturePredictor` is a SYNTHETIC_FIXTURE_CONTROL double (never counted as a
  real-model success).
* `OwnerCameraFixtureInterface` and the capture/inference authority fixtures
  are lane-local P6 fixtures (NOT deployed G01/G02/G03).
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp03_support as SUP03  # noqa: E402

from scripts.parallel.p6_camera_inference import p6_camera_lifecycle as LC  # noqa: E402
from scripts.parallel.p6_camera_inference import p6_cp04_events as EV  # noqa: E402
from scripts.parallel.p6_camera_inference import p6_cp04_retention as RT  # noqa: E402

W = SUP03.W
ADM = SUP03.ADM
F01 = SUP03.F01
SVC = SUP03.SVC
STORE = SUP03.STORE
SUP = SUP03.SUP
NOW_UTC = SUP03.NOW_UTC
V2 = F01.PROTOCOL_VERSION_V2
V3 = F01.PROTOCOL_VERSION_V3


def make_job_record(
    *,
    job_id: str = "cj-1",
    trigger: str = LC.TRIGGER_ON_DEMAND,
    scope=None,
    capture_id: str = "cap-1",
    capture_job_id: str = "job-1",
    lease_id: str = "lease-1",
    node_id: str = "cam-1",
    boot_id: str = "cb1",
    binding_revision: int = 1,
    session_id: str = "cs1",
    protocol_version: str = V2,
    due_at_utc=None,
    capture_expires_at: str = SUP.CAPTURE_EXPIRES,
    authorization_expires_at: str = SUP.AUTH_EXPIRES,
    lease_expires_at: str = SUP.LEASE_EXPIRES,
):
    return LC.CameraJobRecord(
        job_id=job_id, trigger=trigger,
        scope=scope or ADM.ResourceScope("tenant-a", "farm-1", "plot-1", "cucumber"),
        capture_id=capture_id, capture_job_id=capture_job_id, lease_id=lease_id,
        node_id=node_id, boot_id=boot_id, binding_revision=binding_revision,
        session_id=session_id, protocol_version=protocol_version,
        due_at_utc=due_at_utc, capture_expires_at=capture_expires_at,
        authorization_expires_at=authorization_expires_at,
        lease_expires_at=lease_expires_at,
    )


def make_lifecycle(
    tmp_path: Path,
    *,
    record=None,
    clock=None,
    payload: bytes | None = None,
    status=lambda rec: "captured",
    predictor=None,
    grant_operations=None,
    pre_grant: bool = False,
    jobs=None,
    worker_inference_authority=None,
):
    """Build stores + worker + orchestrator for one lifecycle record.

    The owner inference grant(s) are created lazily after the durable receipt
    exists (a grant is bound to the committed receipt), unless ``pre_grant`` is
    requested (used only for refusal tests).
    """
    record = record or make_job_record()
    clock = clock or SUP03._ListClock()
    service, bs, rs, js, root = SUP03.make_store(tmp_path, clock=clock)
    jobs_list = [record] if jobs is None else list(jobs)
    iface = LC.OwnerCameraFixtureInterface(jobs=jobs_list)
    payload = payload if payload is not None else SUP03.generate_valid_jpeg()
    if grant_operations is None:
        grant_operations = (ADM.GRANT_OPERATION_INFER, ADM.GRANT_OPERATION_READ_RESULT)
    ga = worker_inference_authority or ADM.OwnerInferenceGrantAuthorityFixture()
    worker = SUP03.make_worker(
        service, bs, rs, js, clock,
        authority=iface.capture_authority(record),
        inference_authority=ga,
        predictor=predictor,
        enforce_cpu_policy=False,
    )
    orch = LC.CameraLifecycleOrchestrator(
        interface=iface, worker=worker, service=service, clock=clock,
        inference_authority=ga,
        payload_provider=lambda r: payload,
        status_provider=status,
    )
    return {
        "record": record, "clock": clock, "service": service, "bs": bs,
        "rs": rs, "js": js, "root": root, "iface": iface, "payload": payload,
        "ga": ga, "worker": worker, "orch": orch,
        "grant_operations": tuple(grant_operations),
    }


def add_grants_for_receipt(env, receipt, *, operations=None, **grant_kwargs):
    ops = operations if operations is not None else env["grant_operations"]
    added = []
    for op in ops:
        grant = SUP03.grant_for_receipt(receipt, operation=op, **grant_kwargs)
        env["ga"].add_grant(grant)
        added.append(grant)
    return added


def run_lifecycle(env, *, record=None, **kwargs):
    """Run the full lifecycle, adding grants between ingest and inference.

    The orchestrator performs capture+upload (which commits the durable
    receipt) and then inference in one call, so the owner grants are added via
    a pre-inference hook: we run phase 1 (``run_inference=False``) to obtain
    the committed receipt, register grants, then run the full pass.
    """
    record = record or env["record"]
    first = env["orch"].run_once(record, run_inference=False, **kwargs)
    receipt = first.receipt
    if receipt is not None:
        existing = set(env["ga"].grants.keys())
        for op in env["grant_operations"]:
            probe = SUP03.grant_for_receipt(receipt, operation=op)
            if probe.grant_id not in existing:
                env["ga"].add_grant(probe)
    second_kwargs = dict(kwargs)
    if "read_grant_id" not in second_kwargs and receipt is not None:
        job_id, _ = W.deterministic_job_id(
            receipt, ADM.REGISTRY_ACTIVE_VERSIONS[receipt.scope[3]],
        )
        read_grant = env["ga"].find_grant_for_job(
            job_id, operation=ADM.GRANT_OPERATION_READ_RESULT,
        )
        # Pass the owner-selected credential explicitly. The worker read seam
        # does not discover a grant from the job id.
        second_kwargs["read_grant_id"] = read_grant.grant_id if read_grant else None
    second = env["orch"].run_once(record, **second_kwargs)
    return second
