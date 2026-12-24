"""Adds made-up records to a throwaway farm, so that every page has times to show. Never for a real farm.

Two sensor readings marked `synthetic_demo`, written with the farm's own history class. A camera schedule,
its requests, one stored photo and its alert come from the farm's own routes and worker. The photo is a
made-up pattern and no leaf, and the leaf model is not installed, so its check fails: that is the alert.
"""
import io, os, subprocess, sys, time
from datetime import datetime, timedelta, timezone

import requests
from PIL import Image
from services.observations import ObservationHistory

farm, place = os.environ["FARM"], {"farm": "farm-a", "plot": "plot-1"}
g02 = [sys.executable, "-m", "services.g02", "--root", os.environ["BOX"], "--environment", "broker"]
subprocess.run([*g02, "--install"], check=True, capture_output=True)
ledger, now = ObservationHistory(os.environ["AGRISENSE_DB_PATH"]), datetime.now(timezone.utc)
for index, ago in enumerate((10, 5)):
    ledger.record(**place, observed_at=now - timedelta(minutes=ago), values={"Tair": 21.5, "Rhair": 60.0}, units={"Tair": "°C", "Rhair": "%"},
                  provenance={"Tair": "synthetic_demo", "Rhair": "synthetic_demo"}, origin="synthetic_demo", sequence=index)
bff, head = os.environ["ORIGIN"] + "/api/bff", {"x-notebook-request": "1", "origin": os.environ["ORIGIN"]}
web = requests.Session(); web.headers.update(head)
assert web.post(f"{bff}/session", json={"username": os.environ["UX_OWNER"], "password": os.environ["UX_PASSWORD"]}).status_code == 200
assert web.post(f"{bff}/captures/schedules", json={**place, "intervalMinutes": 1}).status_code == 200
for _ in range(3):
    time.sleep(62); subprocess.run([*g02, "--once"], check=True, capture_output=True)
asked = web.get(f"{bff}/capture-requests", params=place).json()["requests"]; print("requests", len(asked))
picture = Image.effect_mandelbrot((256, 256), (-2, -1.5, 1, 1.5), 60).convert("RGB"); raw = io.BytesIO(); picture.save(raw, "JPEG")
sent = web.post(f"{bff}/captures", files={"file": ("pattern.jpg", raw.getvalue(), "image/jpeg")}, data={"request_id": max(asked, key=lambda row: row["requestedAtUtc"])["requestId"], "media_type": "image/jpeg"})
print("photo", sent.status_code, sent.text[:200])
print("check", (check := web.post(f"{bff}/captures/{requests.utils.quote(sent.json()['captureId'], safe='')}/inference", json={})).status_code, check.text[:200])
print("alerts", (sync := web.post(f"{bff}/alerts/sync", json=place)).status_code, sync.text[:300])
