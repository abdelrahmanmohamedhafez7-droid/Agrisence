"""GC-G02-S03-R1 / §3 child: interrupt the P7 handoff at both candidate moments.

Two failures are possible between a terminal disposition and its handoff, and they are not
the same failure:

``lost``     the terminal row committed and the handoff did not exist (a build that wrote
             only the disposition). The restart must be able to *reconcile* the missing
             event from durable state.
``atomic``   the process dies *inside* the single transaction that writes both. Nothing may
             be half-written: the terminal disposition must not exist without its event.

Usage:
  python -B _s03_r1_handoff_child.py <allocation> <job_id> <lost|atomic>
Exit 7 = the terminal write committed and the handoff was never written (mode ``lost``).
Exit 8 = the process died inside the shared transaction (mode ``atomic``).
"""
from __future__ import annotations

import os
import sys


def main() -> int:
    allocation, job_id, mode = sys.argv[1], sys.argv[2], sys.argv[3]

    from services.g02.store import SchedulerStore

    store = SchedulerStore(allocation, environment="broker")
    claim = store.claim("r1-handoff-child", lease_s=60.0)
    if claim is None or claim["job_id"] != job_id:
        sys.stderr.write(f"CLAIM_MISMATCH {claim}\n")
        return 3
    if mode == "lost":
        # a build that persists the terminal disposition and nothing else
        SchedulerStore._handoff_in_transaction = staticmethod(lambda *a, **k: None)
        store.block(claim, code="CAMERA_CONSUMER_UNAVAILABLE",
                    detail="the consumer is absent; the request stays pending")
        sys.stderr.write(f"BLOCKED {job_id}\n")
        sys.stderr.flush()
        os._exit(7)
    if mode == "atomic":

        def die(*_args, **_kwargs):
            os._exit(8)

        SchedulerStore._handoff_insert = staticmethod(die)
        store.block(claim, code="CAMERA_CONSUMER_UNAVAILABLE",
                    detail="the consumer is absent; the request stays pending")
    sys.stderr.write(f"NO_CRASH {mode}\n")
    return 4


if __name__ == "__main__":
    raise SystemExit(main())
