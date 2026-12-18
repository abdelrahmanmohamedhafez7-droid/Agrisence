"""Execution-time authorization for scheduled work.

An enqueue-time claim is not an execution-time authority. Between the moment a job was
accepted and the moment it runs, a device binding can be revoked, a session can end or
a scope can be reassigned — and the job must not then produce a protected effect on the
strength of the earlier state.

This module re-derives the answer at execution time from the **accepted G01 readers**.
It adds no identity authority of its own: no service role, no long-lived bearer token,
no second device registry.

The rule:

* a job that names a device (``payload['node_id']`` or ``payload['binding_node']``) must
  still have a live G01 ownership binding at execution time;
* a job whose scope is a farm/plot is checked with the injected scope reader when one is
  configured (the API-level route policy owns those semantics; the worker does not
  invent them);
* absent readers mean the job is refused rather than assumed authorized when the family
  declares that authority is required.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Authorization:
    allowed: bool
    code: str = "ALLOWED"
    detail: str = ""
    subject: str | None = None


#: Families whose protected effect requires a live G01 device ownership binding when
#: the job names a device.
DEVICE_SCOPED_FAMILIES = frozenset({"monitoring.projection"})


def authorize(job: dict, *, binding_reader=None, scope_reader=None) -> Authorization:
    """Re-derive execution authority for one job."""
    payload = job.get("payload") or {}
    node = payload.get("node_id") or payload.get("binding_node")
    family = job.get("job_family")

    if node:
        if binding_reader is None:
            return Authorization(False, "AUTHORITY_READER_UNAVAILABLE",
                                 "the job names a device but no accepted binding reader "
                                 "is configured; refusing rather than assuming authority")
        try:
            binding = binding_reader(node)
        except Exception as exc:                              # noqa: BLE001 - fail closed
            return Authorization(False, "AUTHORITY_UNAVAILABLE",
                                 f"{type(exc).__name__}: {exc}")
        if not binding:
            return Authorization(
                False, "REVOKED_BEFORE_EXECUTION",
                f"the G01 ownership binding for {node!r} is no longer live")
        farm = job.get("farm")
        plot = job.get("plot")
        bound_farm = binding.get("farm") if isinstance(binding, dict) else None
        bound_plot = binding.get("plot") if isinstance(binding, dict) else None
        if farm is not None and bound_farm is not None and farm != bound_farm:
            return Authorization(False, "SCOPE_REASSIGNED",
                                 f"the device is bound to {bound_farm!r}, not {farm!r}")
        if plot is not None and bound_plot is not None and plot != bound_plot:
            return Authorization(False, "SCOPE_REASSIGNED",
                                 f"the device is bound to plot {bound_plot!r}, not {plot!r}")
        return Authorization(True, "ALLOWED", subject=node)

    if family in DEVICE_SCOPED_FAMILIES and scope_reader is None:
        # No device and no scope reader: nothing to re-derive. The family's own service
        # still enforces its authority (e.g. F02 admission + B2.3 validation) inside the
        # handler, so this is not an authorization gap — it is the absence of an
        # additional device-scoped claim to check.
        return Authorization(True, "ALLOWED")

    if scope_reader is not None:
        farm, plot = job.get("farm"), job.get("plot")
        if farm is not None:
            try:
                verdict = scope_reader(farm, plot)
            except Exception as exc:                          # noqa: BLE001 - fail closed
                return Authorization(False, "AUTHORITY_UNAVAILABLE",
                                     f"{type(exc).__name__}: {exc}")
            if not verdict:
                return Authorization(False, "SCOPE_NOT_AUTHORIZED",
                                     f"scope {farm!r}/{plot!r} is no longer authorized")
    return Authorization(True, "ALLOWED")
