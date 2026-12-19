"""G03 test support: a real G02 allocation, real authority, real request, real JPEG bytes.

Nothing here stubs authority or durability. Each world provisions the allocation's accepted
G01 authority, an installed scheduler store, an enqueued camera job under a *real* principal,
a claimed lease and the durable pending request G03 consumes. The only synthetic part is the
image content itself: JPEGs are *generated* fixtures, labelled as such, because no photograph
exists in this repository.
"""
from __future__ import annotations

import io
import os
from datetime import datetime, timezone

from services.g02.schema import STORE_FILENAME as SCHEDULER_DB_NAME
from tests.g02 import _support as g02_support

CAMERA_PASSWORD = "g03-camera-principal-password-01"


def now() -> datetime:
    return datetime.now(timezone.utc)


def jpeg_bytes(width: int = 96, height: int = 96, *, quality: int = 80,
               color=(20, 140, 60), mode: str = "RGB", noise: int = 0,
               variant: int = 0) -> bytes:
    """A real, decodable JPEG generated in memory. Not a photograph, and never described as one."""
    from PIL import Image

    if noise:
        pixels = [((x * noise) % 256, (y * noise) % 256, ((x + y) * noise) % 256)
                  for y in range(height) for x in range(width)]
        image = Image.new("RGB", (width, height))
        image.putdata(pixels)
    else:
        image = Image.new(mode, (width, height), color)
    if variant == 2:
        color, quality = (200, 30, 30), 65
        image = Image.new(mode, (width, height), color)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality)
    return buffer.getvalue()


def png_bytes(width: int = 96, height: int = 96) -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (10, 10, 200)).save(buffer, format="PNG")
    return buffer.getvalue()


def provision(tmp_path, *, farm: str = "farm-a", plot: str = "plot-1",
              key: str = "g03-cam-1", name: str = "allocation", payload=None):
    """A real allocation: G01 authority, G02 scheduler store, camera job, pending request."""
    from services.g02 import camera
    from services.g02.store import SchedulerStore

    root = tmp_path / name
    root.mkdir(mode=0o700, exist_ok=True)
    os.chmod(str(root), 0o700)
    store = SchedulerStore(str(root), environment="broker")
    store.install(now=now())
    auth = g02_support.provision_authority(str(root))
    store.grant = auth["grant"]
    # the camera family needs device:manage, which is an Owner permission; a second real Owner
    # (allocation-wide membership) is the principal the capture runs under, so a revocation
    # control can revoke *this* principal without disturbing the provisioner
    principal = g02_support.add_principal(auth, farm="*", username="g03-camera-owner",
                                          role="OWNER")
    created = store.enqueue(
        job_family="camera.capture.request", payload=payload or {"scope": {"farm": farm,
                                                                          "plot": plot}},
        idempotency_key=key, subject=principal["subject"],
        authz_session=principal["session"], mode="monitor", farm=farm, plot=plot, now=now())
    job = store.job(created["job"]["job_id"])
    claim = store.claim("g03-camera-worker", lease_s=600.0, now=now())
    assert claim is not None and claim["job_id"] == job["job_id"]
    scope = {"farm": job["farm"], "plot": job["plot"]}
    record = camera.request_capture(store=store, job=job, scope=scope,
                                    consumer_state=camera.UNAVAILABLE, claim=claim, now=now())
    return {"root": str(root), "store": store, "auth": auth, "principal": principal,
            "job": job, "claim": claim, "request": record,
            "binding": record["detail"]["capture_binding"]}


def authority(world):
    from services.g01.identity import G01Authority

    return G01Authority(os.path.join(world["root"], "authority.sqlite3"))


def lifecycle(world, tmp_path, *, predictor=None, clock=None, require_actual=True,
              observer=None, name: str = "g03", **kwargs):
    from services.g03.admission import TrustedClock
    from services.g03.lifecycle import CameraLifecycle

    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return CameraLifecycle.open(allocation=world["root"],
                                g03_root=str(tmp_path / name),
                                authority=authority(world), clock=clock or TrustedClock(),
                                predictor=predictor, repo_root=repo_root,
                                observer=observer,
                                require_actual_prediction=require_actual, **kwargs)


def revoke(world, *, reason: str = "g03 control revocation") -> None:
    """Revoke the capture principal's session, through the real accepted API."""
    from services.g01.identity import G01Authority, VerifiedActor

    provisioner = world["auth"]
    store = G01Authority(os.path.join(world["root"], "authority.sqlite3"))
    actor = VerifiedActor(user_id=provisioner["subject"], session_id=provisioner["session"],
                          domain="human")
    store.revoke_session(actor, world["principal"]["session"], reason=reason)


def request_row(world) -> dict:
    import sqlite3

    connection = sqlite3.connect(os.path.join(world["root"], SCHEDULER_DB_NAME))
    connection.row_factory = sqlite3.Row
    try:
        row = connection.execute("SELECT * FROM g02_camera_request WHERE request_id=?",
                                 (world["request"]["request_id"],)).fetchone()
    finally:
        connection.close()
    return {key: row[key] for key in row.keys()}


def lifecycle_at(*, allocation_root: str, g03_root: str, **kwargs):
    """Open a lifecycle on paths alone: the form a second PROCESS has to use."""
    from services.g03.admission import TrustedClock
    from services.g03.lifecycle import CameraLifecycle
    from services.g01.identity import G01Authority

    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    kwargs.setdefault("require_actual_prediction", kwargs.pop("require_actual", True))
    return CameraLifecycle.open(allocation=allocation_root, g03_root=g03_root,
                                authority=G01Authority(
                                    os.path.join(allocation_root, "authority.sqlite3")),
                                clock=kwargs.pop("clock", None) or TrustedClock(),
                                repo_root=repo_root, **kwargs)


def stash_world(world, g03_root) -> str:
    """Write the durable facts a second process needs; it re-reads them from disk."""
    import json

    stash = os.path.join(world["root"], "g03-control-handoff.json")
    with open(stash, "w", encoding="utf-8") as handle:
        json.dump({"root": world["root"], "g03_root": str(g03_root),
                   "request_id": world["request"]["request_id"],
                   "binding": world["binding"],
                   "principal": {"subject": world["principal"]["subject"],
                                 "session": world["principal"]["session"]},
                   "provisioner": {"subject": world["auth"]["subject"],
                                   "session": world["auth"]["session"]}}, handle)
    return stash


def world_at(stash: str) -> dict:
    """The world a child process works with: root paths plus the durable request identity."""
    import json

    with open(stash, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    data["auth"] = data["provisioner"]
    return data
