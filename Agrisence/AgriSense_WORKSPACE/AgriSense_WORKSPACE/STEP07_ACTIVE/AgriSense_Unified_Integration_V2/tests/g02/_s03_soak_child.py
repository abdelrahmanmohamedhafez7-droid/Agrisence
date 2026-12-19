"""GC-G02 S03 / CP07 child: a supervised scheduler worker that can be SIGKILLed.

The supervisor starts this process, lets it claim and hold real work, then kills it with
``SIGKILL`` — no handler, no ``finally``, no chance to release a lease. What the supervisor
then checks is the interesting part: the durable state must still be recoverable *from
evidence*, with no duplicated effect and no invented outcome.

Progress is written as JSON lines so a killed process's last committed state is visible
without relying on stdout buffering surviving a kill.

Usage:
  python -B _s03_soak_child.py <allocation> <progress.jsonl> <seconds> [slow]
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone


def _now():
    return datetime.now(timezone.utc)


def main() -> int:
    allocation, progress_path, seconds = sys.argv[1], sys.argv[2], float(sys.argv[3])
    slow = len(sys.argv) > 4 and sys.argv[4] == "slow"

    from services.g02.runtime import Worker, WorkerConfig
    from services.g02.store import SchedulerStore
    from tests.g02 import _support

    store = SchedulerStore(allocation, environment="broker")
    store.install(now=_now())
    worker = Worker(
        WorkerConfig(root=allocation, environment="broker", worker_id="s03-soak-child",
                     lease_s=1.0, interval_s=0.25, max_jobs_per_cycle=2),
        store=store, authority=_support.operational_authority(allocation),
        sensor_reader=_support.sensor_reader(now=_now()))

    if slow:
        # Work that legitimately outlives one lease: the delay is *inside* the handler, so
        # the worker's renewal thread is already running while it sleeps. The renewal is the
        # only reason this can finish at all, so a completed cycle is the renewal evidence.
        from services.g02 import handlers

        original_handler_for = handlers.handler_for

        def slow_handler_for(family):
            handler = original_handler_for(family)
            if handler is None:
                return None

            def slow_handler(claim, context):
                time.sleep(2.5)
                return handler(claim, context)

            return slow_handler

        handlers.handler_for = slow_handler_for

    started = time.monotonic()
    cycles = 0
    with open(progress_path, "a", encoding="utf-8") as progress:
        def record(entry: dict) -> None:
            progress.write(json.dumps(entry, sort_keys=True) + "\n")
            progress.flush()
            os.fsync(progress.fileno())

        record({"event": "started", "cycle": 0, "slow": slow, "at": _now().isoformat()})
        while time.monotonic() - started < seconds:
            summary = worker.run_once()
            cycles += 1
            record({"event": "cycle", "cycle": cycles,
                    "summary": {key: summary.get(key) for key in
                                ("claimed", "completed", "blocked", "failed", "deferred",
                                 "recovered", "materialized", "clock_regressed")},
                    "renewal": getattr(worker, "last_renewal", None),
                    "handoff_errors": getattr(worker, "handoff_errors", []),
                    "elapsed_s": round(time.monotonic() - started, 3),
                    "at": _now().isoformat()})
            time.sleep(0.25)
        record({"event": "finished", "cycle": cycles, "at": _now().isoformat()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
