"""The pinned P6 camera interface, read from Git objects — never from an import name.

Central's S02 finding: the camera consumer was considered "ready" whenever a module name
resolved in the Python path. ``AGRISENSE_G03_CAMERA_CONSUMER=json`` therefore made the
scheduler report an installed camera consumer, which is a fabricated readiness claim: the
``json`` module is not a G03 capture consumer, and no capture could ever be consumed.

This module replaces that with the one thing that *can* be verified:

* the official P6 lane pin is a fixed commit (``P6_PIN``);
* the interface register is read **from the Git object database** (``git cat-file``), so the
  contract being relied on is exactly the one that lane published, byte for byte;
* the register's own status is reported honestly — P6 published its interfaces as
  ``PROPOSED / NONDEPLOYABLE``, so a request produced against them is a *pending* request
  with a proposed contract, never a completed capture;
* an arbitrary importable module is refused by name (``CONSUMER_MODULE_REFUSED``), because
  import-ability was never evidence of a consumer.

Nothing here writes, fetches, imports the consumer, or claims G03 exists. G03 remains
unstarted, and the reportable outcome of a camera occurrence is ``pending_consumer``.
"""
from __future__ import annotations

import os
import subprocess

#: The official P6 lane pin (``parallel/p6-g03-camera-inference``). A pin, not a branch:
#: a branch could move, and the interface this scheduler relies on must not.
P6_PIN = "d14cd7a4b8fbd6537912ef7c57d79a3f92d53de1"
P6_REF = "parallel/p6-g03-camera-inference"

#: The register P6 published for consumers. The path is inside the pinned tree.
INTERFACE_REGISTER = ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                      "AgriSense_Unified_Integration_V2/docs/M3/parallel/P6-camera-inference/"
                      "INTERFACE_REGISTER.md")

#: The one P6 interface the scheduler produces against, and the fields it declares.
INTERFACE_ID = "IF-G02-01"
CAPTURE_BINDING_FIELDS = ("capture_id", "resource_scope", "job_id", "lease_id", "expires_at")

#: The scheduler's own versioned request contract.
CONTRACT_VERSION = "g02-camera-request/1"

#: The historical switch is kept only so a misconfiguration is *refused by name* instead of
#: silently accepted. Nothing is ever imported from it.
CONSUMER_ENV = "AGRISENSE_G03_CAMERA_CONSUMER"

UNAVAILABLE = "UNAVAILABLE"
#: No build of this lane ships a G03 consumer. Even a perfect pin cannot change that: the
#: consumer does not exist yet, and saying otherwise would be the fabrication Central named.
G03_STARTED = False


class ContractUnavailable(RuntimeError):
    """The pinned interface cannot be verified. Never degraded into 'assume it is fine'."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


def _git(args: list[str], repo: str) -> str:
    completed = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True,
                               timeout=120)
    if completed.returncode != 0:
        raise ContractUnavailable("P6_PIN_UNREADABLE",
                                  completed.stderr.strip().splitlines()[-1]
                                  if completed.stderr.strip() else "git refused the read")
    return completed.stdout


def repo_root() -> str:
    """The repository the running build lives in (explicit, never guessed per call site)."""
    return os.path.abspath(os.environ.get("AGRISENSE_REPO_ROOT")
                           or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                           "..", "..", "..", "..", ".."))


def resolve(repo: str | None = None) -> dict:
    """Verify the pin and parse the interface it declares. Raises, never guesses."""
    root = repo or repo_root()
    try:
        kind = _git(["cat-file", "-t", P6_PIN], root).strip()
    except ContractUnavailable:
        raise
    except (OSError, subprocess.SubprocessError) as exc:
        raise ContractUnavailable("P6_PIN_UNREADABLE", f"{type(exc).__name__}: {exc}")
    if kind != "commit":
        raise ContractUnavailable("P6_PIN_NOT_A_COMMIT", kind)
    try:
        register = _git(["cat-file", "-p", f"{P6_PIN}:{INTERFACE_REGISTER}"], root)
    except ContractUnavailable as exc:
        raise ContractUnavailable("P6_INTERFACE_REGISTER_ABSENT", str(exc))
    if INTERFACE_ID not in register:
        raise ContractUnavailable("P6_INTERFACE_ABSENT",
                                  f"{INTERFACE_ID} is not declared in the pinned register")
    missing = [field for field in CAPTURE_BINDING_FIELDS if field not in register]
    if missing:
        raise ContractUnavailable("P6_INTERFACE_FIELDS_CHANGED", ", ".join(missing))
    # the register states its own maturity; the scheduler reports it rather than upgrading it
    if "PROPOSED / NONDEPLOYABLE" in register or "PROPOSED" in register.split("\n", 1)[0]:
        status = "PROPOSED_NONDEPLOYABLE"
    elif "APPROVED" in register:
        status = "APPROVED"
    else:
        status = "UNSTATED"
    return {"pin": P6_PIN, "ref": P6_REF, "interface": INTERFACE_ID, "status": status,
            "fields": list(CAPTURE_BINDING_FIELDS), "contract": CONTRACT_VERSION,
            "register_bytes": len(register.encode("utf-8"))}


def consumer_state(*, store=None) -> dict:
    """What this build can honestly say about the G03 consumer.

    Two independent facts, both required before anything but ``UNAVAILABLE`` may be
    reported: the pinned interface must verify, *and* a G03 consumer must exist. The second
    is false in this milestone by construction.
    """
    named = (os.environ.get(CONSUMER_ENV) or "").strip()
    detail: dict = {"consumer_env": CONSUMER_ENV, "declared_module": named or None,
                    "g03_started": G03_STARTED, "state": UNAVAILABLE}
    if named:
        # import-ability is not evidence; the value is recorded and refused
        detail["module_refused"] = "CONSUMER_MODULE_REFUSED"
        detail["reason"] = ("an importable module name is not a camera consumer; the "
                            "scheduler refuses it rather than reporting readiness")
    try:
        interface = resolve()
    except ContractUnavailable as exc:
        detail["contract"] = {"pin": P6_PIN, "verified": False, "code": exc.code,
                              "detail": exc.detail}
        detail["reason"] = detail.get("reason") or exc.code
        return detail
    detail["contract"] = {**interface, "verified": True}
    detail["reason"] = ("G03 is not started in this milestone: the pinned interface is "
                        "verifiable and proposed, but no consumer exists")
    return detail


def capture_binding(job: dict, *, lease_expires_at: str, now) -> dict:
    """The one binding shape the pinned interface defines, derived from durable state."""
    return {
        "capture_id": f"capture:{job['job_id']}",
        "resource_scope": {"farm": job.get("farm"), "plot": job.get("plot"),
                           "resource": job.get("resource")},
        "job_id": job["job_id"],
        "lease_id": f"lease:{job['job_id']}:{job.get('fence')}",
        "expires_at": lease_expires_at,
    }


__all__ = ["ContractUnavailable", "resolve", "consumer_state", "capture_binding", "P6_PIN",
           "P6_REF", "INTERFACE_ID", "CAPTURE_BINDING_FIELDS", "CONTRACT_VERSION",
           "CONSUMER_ENV", "UNAVAILABLE", "G03_STARTED", "repo_root"]
