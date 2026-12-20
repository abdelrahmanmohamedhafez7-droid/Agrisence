#!/usr/bin/env python3
"""Push a labelled demonstration dataset through the farm's real ingestion path.

Why this exists: the notebook may not invent readings, and it may not write into a read
surface. A demonstration dataset therefore has exactly one legal route into the product —
`POST /api/v1/readings`, the same route a field adapter uses, carrying
`origin: "synthetic_demo"` so every row is labelled as demonstration data forever.

What this tool is *not*: a device. It presents the trusted internal adapter credential
(`x-agrisence-trusted-adapter-token`, from `AGRISENSE_TRUSTED_ADAPTER_TOKEN`) because that
is the credential the ingestion route requires; it claims no device principal, and the
ledger records `origin: synthetic_demo`, never `field_sensor`.

Usage (owner's machine, backend already running):

    AGRISENSE_TRUSTED_ADAPTER_TOKEN=… python scripts/ux_cp03/demo_feed.py \
        --farm farm-a --plot plot-1 --hours 6

The series is deterministic for a given `--seed` so two runs describe the same day.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

INTERVAL_MINUTES = 5
ORIGIN = "synthetic_demo"


def series(hours: int, *, now: datetime, seed: int = 7) -> list[dict]:
    """A plausible day of greenhouse climate, labelled synthetic by the caller.

    Two deliberate shape features, because a dashboard that cannot show them is not
    telling the truth: a 40-minute telemetry gap (the farm goes quiet) and a slow warming
    trend. Nothing here is a measurement.
    """
    import random

    rng = random.Random(seed)
    count = int(hours * 60 / INTERVAL_MINUTES)
    start = now - timedelta(minutes=INTERVAL_MINUTES * count)
    readings = []
    for index in range(count):
        moment = start + timedelta(minutes=INTERVAL_MINUTES * index)
        minutes_ago = (now - moment).total_seconds() / 60
        # The gap: nothing is produced between 145 and 105 minutes ago.
        if 105 < minutes_ago < 145:
            continue
        day_phase = math.sin((index / count) * math.pi * 2 - 1.6)
        air = 24.0 + 5.5 * day_phase + rng.uniform(-0.25, 0.25)
        humidity = 68.0 - 11.0 * day_phase + rng.uniform(-0.6, 0.6)
        light = max(0.0, 620.0 * max(0.0, day_phase) + rng.uniform(-12, 12))
        readings.append({
            "timestamp": moment.isoformat().replace("+00:00", "Z"),
            "features": {
                "Tair": round(air, 2),
                "Rhair": round(min(99.0, max(25.0, humidity)), 2),
                "CO2air": round(520.0 + 40 * day_phase + rng.uniform(-8, 8), 1),
                "Iglob": round(light, 1),
                "VentLee": 0.0,
                "Ventwind": 0.0,
            },
            "external": {
                "Tout": round(air - 4.2 + rng.uniform(-0.4, 0.4), 2),
                "Rhout": round(min(98.0, max(20.0, humidity - 9.0)), 2),
                "Windsp": round(2.4 + rng.uniform(-0.6, 0.9), 2),
                "Rain": 0.0,
            },
        })
    return readings


def post(base: str, token: str, farm: str, plot: str, reading: dict) -> dict:
    body = json.dumps({**reading, "farm": farm, "plot": plot, "origin": ORIGIN}).encode()
    request = urllib.request.Request(
        f"{base.rstrip('/')}/api/v1/readings", data=body, method="POST",
        headers={"Content-Type": "application/json",
                 "x-agrisence-trusted-adapter-token": token})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default=os.environ.get("AGRISENSE_API",
                                                          "http://127.0.0.1:5197"))
    parser.add_argument("--farm", required=True)
    parser.add_argument("--plot", required=True)
    parser.add_argument("--hours", type=int, default=6)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--dry-run", action="store_true",
                        help="print the rows and send nothing")
    args = parser.parse_args()

    token = os.environ.get("AGRISENSE_TRUSTED_ADAPTER_TOKEN", "")
    if not token and not args.dry_run:
        print("AGRISENSE_TRUSTED_ADAPTER_TOKEN is not set; the ingestion route will "
              "refuse the request (that refusal is the control working).", file=sys.stderr)
        return 2

    rows = series(args.hours, now=datetime.now(timezone.utc).replace(microsecond=0),
                  seed=args.seed)
    if args.dry_run:
        print(json.dumps(rows[:2], indent=2))
        print(f"…{len(rows)} rows would be sent as origin={ORIGIN}")
        return 0

    appended = 0
    duplicates = 0
    for row in rows:
        try:
            answer = post(args.base, token, args.farm, args.plot, row)
        except urllib.error.HTTPError as error:
            detail = error.read().decode(errors="replace")
            print(f"refused at {row['timestamp']}: {error.code} {detail}", file=sys.stderr)
            return 1
        receipt = answer.get("observation")
        if receipt and receipt.get("stored"):
            appended += 1
        elif receipt:
            duplicates += 1
    print(json.dumps({"sent": len(rows), "appended": appended, "already_present": duplicates,
                      "origin": ORIGIN, "farm": args.farm, "plot": args.plot}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
