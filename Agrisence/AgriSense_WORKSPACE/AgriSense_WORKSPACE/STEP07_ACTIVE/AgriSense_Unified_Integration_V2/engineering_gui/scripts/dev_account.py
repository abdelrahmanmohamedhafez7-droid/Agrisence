#!/usr/bin/env python3
"""Provision a local Engineering Studio account — safely, and only locally.

This script is the *only* place a credential is created, and it never commits one:

  * the bootstrap token is generated in memory for this run;
  * the account password is random and written to a 0600 file in the state directory;
  * the session token is obtained through the sanctioned
    ``G01Authority.authenticate`` entry point (no SQL, no test seam);
  * nothing is printed to stdout except the account path and the username.

Refuses to run against a directory that is world- or group-readable.

GC-M4-B05-S01-R1 (R1.2): the authority store is created **inside the allocation root**,
which is also the G02 root. The backend's `_g02_binding()` requires
``dirname(realpath(AGRISENCE_G01_DB)) == realpath(AGRISENSE_G02_ROOT)`` and the same for
``AGRISENSE_DB_PATH``; two sibling directories could never satisfy that, which is exactly
the defect R1.2 corrects. One allocation, one root, both databases inside it.

Usage:
  python scripts/dev_account.py --state-dir ~/.local/state/agrisense-studio
  python scripts/dev_account.py --state-dir DIR --allocation DIR/allocation

Exit codes: 0 provisioned (or already present), 2 unsafe state directory,
3 Python environment cannot import the application.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import stat
import sys
from pathlib import Path

LANE = Path(__file__).resolve().parent.parent.parent


def fail(code: int, message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(code)


def ensure_private(path: Path) -> None:
    if path.exists():
        mode = path.stat().st_mode
        if mode & (stat.S_IRWXG | stat.S_IRWXO):
            fail(2, f"refusing to use {path}: it is group/world accessible (chmod 700 it)")
    else:
        path.mkdir(mode=0o700, parents=True)
    os.chmod(path, 0o700)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", required=True,
                        help="private directory for the isolated authority and the account file")
    parser.add_argument("--username", default="owner", help="operator username (default: owner)")
    parser.add_argument("--allocation", default=None,
                        help="allocation root that holds the authority store and the "
                             "scheduler store (default: <state-dir>/allocation)")
    args = parser.parse_args()

    state = Path(args.state_dir).expanduser().resolve()
    ensure_private(state)
    allocation = Path(args.allocation).expanduser().resolve() if args.allocation \
        else state / "allocation"
    ensure_private(allocation)

    sys.path.insert(0, str(LANE))
    try:
        from services.g01.identity import G01Authority, IdentityError
    except Exception as exc:  # pragma: no cover - environment problem
        fail(3, f"cannot import the application from {LANE}: {exc}")

    database = allocation / "authority.sqlite3"
    account_path = state / "account.json"
    bootstrap_token = secrets.token_urlsafe(32)
    os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = bootstrap_token
    try:
        authority = G01Authority(str(database))
        password = secrets.token_urlsafe(24)
        created = True
        try:
            authority.bootstrap_owner(username=args.username, password=password,
                                     authority_token=bootstrap_token)
        except IdentityError:
            # Single-use bootstrap: an owner already exists for this allocation. We do
            # not guess its password; the operator must reuse the existing account file.
            created = False
            if not account_path.exists():
                fail(4, "an owner already exists in this allocation and no account file is "
                        "present; delete the state directory to start a fresh allocation")
            record = json.loads(account_path.read_text())
            payload = {
                "username": record["username"],
                "password": record["password"],
                "session_token": authority.authenticate(record["username"], record["password"]),
                "authority_db": str(database),
                "allocation": str(allocation),
                "state_dir": str(state),
                "created_now": False,
            }
        else:
            payload = {
                "username": args.username,
                "password": password,
                "session_token": authority.authenticate(args.username, password),
                "authority_db": str(database),
                "allocation": str(allocation),
                "state_dir": str(state),
                "created_now": created,
            }
    finally:
        os.environ.pop("AGRISENCE_G01_BOOTSTRAP_TOKEN", None)

    descriptor = os.open(account_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(payload, handle)
    os.chmod(account_path, 0o600)
    print(json.dumps({"account_file": str(account_path),
                      "username": payload["username"],
                      "created_now": payload["created_now"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
