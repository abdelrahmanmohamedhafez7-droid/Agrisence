"""Deterministic pre-commit interruption helper for B3.

Run with: python3 -I -S -B interrupt_worker.py <db_path> <private_root> <plan>

It begins an explicit transaction, performs the requested plan, then raises
without commit/rollback to simulate a process interrupted at a deterministic
point. The parent test opens the durable state afterwards. The OS closes the
connection on process exit; no physical power-loss claim is made.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from feasibility.common import isolation  # noqa: E402
from feasibility.storage import migration_experiment as mig  # noqa: E402


def main() -> int:
    db_path, private_root, plan = sys.argv[1], sys.argv[2], sys.argv[3]
    isolation.enable_connection_observation()
    conn, _ = isolation.connect_synthetic(
        db_path, private_root,
        purpose=f"interrupted_migration_worker:{plan}",
        test_identity="feasibility.tests.test_storage_feasibility."
                     "ProcessInterruptionTests."
                     "test_subprocess_interruption_before_commit_leaves_legacy_state",
        execution_candidate=os.environ.get("A6_EXECUTED_CANDIDATE"))
    try:
        conn.execute("BEGIN IMMEDIATE")
        if plan == "greenhouse":
            mig.apply_greenhouse_plan(conn)
        elif plan == "greenhouse_fail":
            mig.apply_greenhouse_plan(conn, fail_at="after_light_copy")
        elif plan == "iot_shadow":
            mig.apply_iot_shadow_plan(conn)
        else:
            raise SystemExit("unknown plan")
        # Deliberate abnormal termination without commit or rollback.
        raise SystemExit(23)
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
