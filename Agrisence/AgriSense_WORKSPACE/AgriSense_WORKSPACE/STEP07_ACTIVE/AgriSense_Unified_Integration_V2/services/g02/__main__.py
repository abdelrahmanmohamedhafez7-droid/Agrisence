"""Standalone G02 scheduler/worker entrypoint.

    python -m services.g02 --root <allocation> --environment broker --once

There is no HTTP here, no Swagger, no GUI and no import of ``api.app``. The only
authority this process uses is the allocation's own durable state, reached through the
accepted managed-opener path.

Safety rules encoded in the CLI rather than in documentation:

* an allocation root inside the repository tree is refused — a worker must never
  create or modify the repository's default databases;
* the store must already be installed (``--install`` is an explicit, separate act), so
  a typo cannot silently provision a new database;
* the schedule is read from the durable store, never invented from flags.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from services.g02 import authz
from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerError, SchedulerStore

REPO_MARKERS = (os.path.join("STEP07_ACTIVE"),)


def _repository_roots() -> list[str]:
    roots = []
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    roots.append(os.path.abspath(here))
    try:
        git_root = os.path.abspath(os.path.join(here, "..", "..", "..", ".."))
        roots.append(git_root)
    except OSError:
        pass
    return roots


def refuse_repository_path(root: str) -> str | None:
    target = os.path.abspath(root)
    for candidate in _repository_roots():
        if target == candidate or target.startswith(candidate + os.sep):
            return (f"DEFAULT_PATH_REFUSED: {target} is inside the repository tree "
                    f"({candidate}); an isolated allocation is required")
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m services.g02",
        description="G02 durable scheduler and worker (no HTTP, no GUI, no API import).")
    parser.add_argument("--root", required=True, help="isolated allocation root")
    parser.add_argument("--environment", required=True)
    parser.add_argument("--worker-id", default=None)
    parser.add_argument("--families", default="",
                        help="comma-separated job families (default: all installed)")
    parser.add_argument("--lease", type=float, default=60.0)
    parser.add_argument("--interval", type=float, default=5.0)
    parser.add_argument("--max-cycles", type=int, default=None)
    parser.add_argument("--once", action="store_true", help="one cycle only")
    parser.add_argument("--install", action="store_true",
                        help="install the durable schema (explicit, separate act)")
    parser.add_argument("--status", action="store_true",
                        help="print durable schedule/job/worker state and exit")
    args = parser.parse_args(argv)

    refusal = refuse_repository_path(args.root)
    if refusal:
        print(json.dumps({"G02_ERROR": refusal}), flush=True)
        return 2
    if not os.path.isdir(args.root):
        print(json.dumps({"G02_ERROR": f"allocation root is not a directory: {args.root}"}),
              flush=True)
        return 2

    store = SchedulerStore(args.root, environment=args.environment)
    try:
        if args.install:
            version = store.install()
            print(json.dumps({"G02_INSTALL": {"schema_version": version,
                                              "store": store.path}}), flush=True)
            return 0
        if args.status:
            # The status is a read. It reports the composed authority so an operator can
            # see "configured: false" instead of inferring it from blocked jobs.
            authority = authz.OperationalAuthority.from_allocation(args.root)
            print(json.dumps({"G02_STATUS": {
                "schedules": store.schedules(), "workers": store.worker_health(),
                "jobs": store.jobs(), "camera_requests": store.camera_requests(),
                "authority": authority.describe()}},
                sort_keys=True, default=str), flush=True)
            return 0
        if not store.installed():
            print(json.dumps({"G02_ERROR": "durable scheduler schema is not installed; "
                                           "run with --install inside the allocation"}),
                  flush=True)
            return 2
        families = tuple(name for name in (args.families or "").split(",") if name)
        worker_id = args.worker_id or f"g02-{os.uname().nodename}-{os.getpid()}"
        config = WorkerConfig(root=args.root, environment=args.environment,
                             worker_id=worker_id, families=families,
                             lease_s=args.lease, interval_s=args.interval,
                             max_cycles=1 if args.once else args.max_cycles)
        # CP03: the standalone entry composes the allocation's accepted G01 authority.
        # It is not a special case with fewer checks; it is the same composition.
        authority = authz.OperationalAuthority.from_allocation(args.root)
        # GC-G02-S03-R2: this process has no F02 owner thread, so it can never provide the
        # guarded owner-thread projection. ``guard_required=True`` makes the worker say so:
        # a monitoring occurrence is refused by name (PROJECTION_GUARD_ABSENT) instead of
        # calling ``evaluate_once`` outside the operational boundary, while every other
        # family still commits inside the validated protected-effect window. There is no
        # flag that relaxes this -- a deployment that wants monitoring runs the supervised
        # gateway.
        worker = Worker(config, store=store, authority=authority, guard_required=True)
        if args.once:
            summary = worker.run_once()
            print(json.dumps({"G02_CYCLE": summary}, sort_keys=True, default=str), flush=True)
            return 0
        return worker.run()
    except SchedulerError as exc:
        print(json.dumps({"G02_ERROR": str(exc)}), flush=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
