"""G02 — durable autonomous scheduler and worker integration.

This package is the M3-G autonomous backend scheduler. It is deliberately small and
sits *on top of* the accepted authorities rather than beside them:

* the durable store is a SQLite file inside the allocation, opened only through the
  accepted ``ManagedSqliteOpener`` (G01 admission + A6 instrumentation);
* job handlers call the accepted domain services (F02-C projection, the vent
  controller, the irrigation/rule services, the P6 camera contract) and translate
  their outcomes truthfully;
* scope and revocation decisions come from the accepted G01 readers, never from a
  second identity authority.

There is no second scheduler, no duplicate rule engine and no shadow device registry:
a schedule is a durable row here, and the effect is produced by the existing service.
"""
from __future__ import annotations

__all__ = ["schema", "store", "handlers", "runtime", "camera", "authz"]
