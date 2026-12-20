#!/usr/bin/env python3
"""Collect UX-CP03-A live evidence against a running farm backend.

Every line this writes is an observation of the running service, not a restatement of a
test: the history read, its empty and refused forms, a rejected reading that must leave no
row, and an accepted reading that must appear as one row with its own receipt.

    AGRISENSE_TRUSTED_ADAPTER_TOKEN=… python scripts/ux_cp03/cp03a_evidence.py \
        --base http://127.0.0.1:5197 --farm farm-a --plot plot-1 --hours 6

The transcript goes to stdout; redirect it into the evidence directory.
"""
from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone


def call(base: str, path: str, *, token: str | None = None, method: str = "GET",
         body: dict | None = None, adapter: str | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if adapter:
        headers["x-agrisence-trusted-adapter-token"] = adapter
    request = urllib.request.Request(f"{base}{path}", data=data, method=method,
                                     headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read().decode() or "{}")
    except urllib.error.HTTPError as error:
        raw = error.read().decode(errors="replace")
        try:
            return error.code, json.loads(raw)
        except json.JSONDecodeError:
            return error.code, {"raw": raw}


def say(marker: str, text: str = "") -> None:
    print(f"[{marker}] {text}" if text else f"[{marker}]")


def summarise(payload: dict) -> dict:
    latest = payload.get("latest") or {}
    return {
        "state": payload.get("state"),
        "count": payload.get("count"),
        "window": payload.get("window"),
        "cadence": payload.get("cadence"),
        "ledger": payload.get("ledger"),
        "latestObservedAtUtc": latest.get("observedAtUtc"),
        "latestOrigin": latest.get("origin"),
        "latestUnits": latest.get("units"),
        "latestProvenance": latest.get("provenance"),
        "originsInWindow": sorted({row.get("origin") for row in payload.get("observations", [])}),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:5197")
    parser.add_argument("--farm", required=True)
    parser.add_argument("--plot", required=True)
    parser.add_argument("--hours", type=int, default=24)
    args = parser.parse_args()

    account = json.load(open(os.environ.get("AGRISENSE_ACCOUNT_FILE",
                                            "/tmp/ux-cp01-notebook/account.json")))
    token = account["session_token"]
    adapter = os.environ.get("AGRISENSE_TRUSTED_ADAPTER_TOKEN", "")
    now = datetime.now(timezone.utc)
    window = f"?farm={args.farm}&plot={args.plot}&hours={args.hours}"

    print(f"UX-CP03-A live evidence  base={args.base}  at={now.isoformat()}")
    print(f"scope: farm={args.farm} plot={args.plot} window={args.hours}h")

    say("1", "the accepted history the running host holds for this scope")
    status, history = call(args.base, f"/api/v1/observations{window}", token=token)
    print(f"    HTTP {status}")
    print("    " + json.dumps(summarise(history), ensure_ascii=False))

    say("2", "a plot in the same farm with no accepted reading")
    status, empty = call(args.base, f"/api/v1/observations?farm={args.farm}&plot=plot-none&hours={args.hours}",
                         token=token)
    print(f"    HTTP {status} " + json.dumps({"state": empty.get("state"),
                                             "count": empty.get("count"),
                                             "latest": empty.get("latest")}))

    say("3", "the wildcard is not a place")
    status, wild = call(args.base, "/api/v1/observations?farm=*&plot=*&hours=1", token=token)
    print(f"    HTTP {status} " + json.dumps(wild.get("detail")))

    say("4", "no session, no history")
    status, anonymous = call(args.base, f"/api/v1/observations{window}")
    print(f"    HTTP {status} " + json.dumps(anonymous))

    before = history.get("count")

    say("5", "a reading the ingestion path rejects leaves no row")
    bad = {"timestamp": now.isoformat(), "features": {"Tair": "not-a-number"},
           "farm": args.farm, "plot": args.plot, "origin": "synthetic_demo"}
    status, refused = call(args.base, "/api/v1/readings", method="POST", body=bad, adapter=adapter)
    print(f"    HTTP {status} " + json.dumps(refused.get("detail")))
    status, after_reject = call(args.base, f"/api/v1/observations{window}", token=token)
    print(f"    count before={before} after={after_reject.get('count')}")

    say("6", "an accepted reading appears as one labelled row, with its receipt")
    good = {"timestamp": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "features": {"Tair": 25.4, "Rhair": 63.0, "CO2air": 545.0, "Iglob": 120.0,
                         "VentLee": 0.0, "Ventwind": 0.0},
            "external": {"Tout": 21.1, "Rhout": 54.0, "Windsp": 2.2, "Rain": 0.0},
            "farm": args.farm, "plot": args.plot, "origin": "synthetic_demo"}
    status, accepted = call(args.base, "/api/v1/readings", method="POST", body=good,
                            adapter=adapter)
    print(f"    HTTP {status} observation=" + json.dumps(accepted.get("observation"))
          + ("" if status == 200 else " detail=" + json.dumps(accepted.get("detail"))))
    status, after_accept = call(args.base, f"/api/v1/observations{window}", token=token)
    print(f"    count after={after_accept.get('count')}")
    print("    latest=" + json.dumps(summarise(after_accept)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
