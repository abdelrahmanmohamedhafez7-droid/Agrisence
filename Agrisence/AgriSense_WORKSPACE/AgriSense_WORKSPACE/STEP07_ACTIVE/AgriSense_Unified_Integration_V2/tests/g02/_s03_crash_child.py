"""GC-G02 S03 / CP02 child: commit a real F02-C projection, then die before acking it.

This is not a simulation of a crash. The projection is produced by the accepted F02-C
worker on the accepted ``SimulationExecutor`` owner thread, in a separate OS process, and
the process terminates with ``os._exit`` at the exact instant between the durable domain
commit and the scheduler's acknowledgement -- no interpreter shutdown, no ``finally``, no
flush.

Usage: ``python -B _s03_crash_child.py <allocation> <f02_root> <job_id>``
Exit 9 means "the domain effect was committed and the acknowledgement was never written".
Any other exit is a failure of the control and must not be mistaken for a crash.
"""
from __future__ import annotations

import os
import sys


def main() -> int:
    allocation, f02_root, job_id = sys.argv[1], sys.argv[2], sys.argv[3]

    from iot.f02_b23_executor import SimulationExecutor
    from services.g02.gateway_composition import SchedulerComposition

    config = {"allocation": allocation, "worker_id": "crash-child",
              "families": ("monitoring.projection",), "interval_s": 0.05,
              "lease_s": 1.0, "max_jobs_per_cycle": 1, "f02_root": f02_root,
              "environment": "broker"}
    composition = SchedulerComposition(config)
    store = composition.store
    original_complete = store.complete

    def complete_then_die(*args, **kwargs):
        # Reached only after the handler returned, i.e. after F02-C committed the
        # projection. The scheduler's own record of that effect is what is lost.
        os._exit(9)

    store.complete = complete_then_die
    try:
        with SimulationExecutor(f02_root, environment="broker", capacity=8,
                                projection_guard=composition.guard) as executor:
            composition._executor = executor
            summary = composition.worker.run_once()
            sys.stderr.write(f"SUMMARY {summary}\n")
            job = store.job(job_id)
            sys.stderr.write(f"JOB {job['state'] if job else None}\n")
    finally:
        store.complete = original_complete
    # No crash happened: the control is void, so say so with a distinct code.
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
