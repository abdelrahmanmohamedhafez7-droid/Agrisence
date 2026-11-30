"""Post-execution two-direction cross-process isolation check (lane-local).

Run AFTER two db_isolation_proof processes with distinct DBs and markers:

    python posthoc_isolation_check.py --db-a <pathA> --marker-a <m> \
        --db-b <pathB> --marker-b <m>

Verifies:
  - DB A contains marker A only (no marker B row)
  - DB B contains marker B only (no marker A row)
  - repository default DB remains ABSENT
Exit 0 on PASS, 1 on FAIL. Databases are opened read-only.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

REPO_DEFAULT = Path(
    "/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
    "STEP07_ACTIVE/AgriSense_Unified_Integration_V2/data/agrisense_state.sqlite3"
)


def markers(db: Path) -> list[tuple[str, str]]:
    if not db.is_file():
        raise SystemExit(f"FAIL missing db {db}")
    uri = "file:" + str(db) + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        return list(conn.execute("SELECT tag, marker FROM a2_cp02_proof"))
    finally:
        conn.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db-a", required=True)
    ap.add_argument("--marker-a", required=True)
    ap.add_argument("--db-b", required=True)
    ap.add_argument("--marker-b", required=True)
    args = ap.parse_args()

    out: dict[str, object] = {}
    a = markers(Path(args.db_a))
    b = markers(Path(args.db_b))
    out["db_a_rows"] = a
    out["db_b_rows"] = b

    ok = True
    ok = ok and a == [("A", args.marker_a)]
    ok = ok and b == [("B", args.marker_b)]
    ok = ok and not any(m == args.marker_b for _, m in a)
    ok = ok and not any(m == args.marker_a for _, m in b)
    default_absent = not REPO_DEFAULT.exists()
    out["default_db_absent"] = bool(default_absent)
    ok = ok and default_absent

    out["status"] = "PASS" if ok else "FAIL"
    out["direction"] = "A_not_visible_in_B_and_B_not_visible_in_A"
    print("POSTHOC_JSON=" + json.dumps(out, sort_keys=True))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
