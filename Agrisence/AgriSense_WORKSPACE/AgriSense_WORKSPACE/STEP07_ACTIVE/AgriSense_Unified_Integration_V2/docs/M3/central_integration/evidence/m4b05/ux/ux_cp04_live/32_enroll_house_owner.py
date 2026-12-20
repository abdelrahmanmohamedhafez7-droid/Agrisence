"""Enrol a farm-scoped owner for the CP04 UI evidence, through G01's own service.

The notebook's camera and alert screens act inside one plot. The account used for the
earlier checkpoints is allocation-wide (``*``), and the notebook deliberately refuses to
guess a farm for such a principal — so the screens that need a *place* are exercised by a
real farm-scoped owner, enrolled here by the allocation-wide owner through the accepted
``G01Authority.enroll_user`` path (the same path the earlier checkpoints used).

Nothing is written by hand: the service hashes the password, writes the membership row and
appends its own audit entry.
"""
from __future__ import annotations

import json
import os
import secrets
import sys

ROOT = "/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
sys.path.insert(0, ROOT)

from services.g01.identity import G01Authority  # noqa: E402

DB = "/tmp/ux-cp01-notebook/allocation/authority.sqlite3"
USERNAME = "owner.house1"
PASSWORD = "cp04-house1-" + secrets.token_hex(6)
OUT = "/tmp/ux-cp04-grower.json"

service = G01Authority(DB)
owner_password = json.load(open("/tmp/ux-cp01-notebook/account.json"))["password"]
owner_token = service.authenticate("owner", owner_password)
actor = service.resolve_session(owner_token)

try:
    user_id = service.enroll_user(actor, username=USERNAME, password=PASSWORD,
                                 farm="farm-a", plot="plot-1", role="OWNER")
except Exception as exc:
    existing = json.load(open(OUT))
    print(json.dumps({"existing": str(exc), "reused": existing["username"]}, indent=2))
    raise SystemExit(0)

account = {"username": USERNAME, "password": PASSWORD, "user_id": user_id,
           "farm": "farm-a", "plot": "plot-1", "role": "OWNER"}
json.dump(account, open(OUT, "w"), indent=2)
print(json.dumps({key: account[key] for key in ("username", "user_id", "farm", "plot", "role")},
                 indent=2))
