"""CP06 — a fresh allocation, built only through the farm's own public routes.

Everything here goes through `api.app` over HTTP against the farm's authority: two described
plots, a tomato season on each, the synthetic bench farm, and the bench plot. Nothing is written
into the farm's tables directly, so what CP06 sees is what a grower could create.

Run it with the allocation root as the only argument; the environment (database paths, bootstrap
token) is set by `cp06_execute.sh`.
"""
from __future__ import annotations

import os
import sys
import pathlib

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else os.environ["CP06_ALLOC"]).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
os.chmod(ROOT, 0o700)  # the farm refuses a world-readable root (IdentityError, mode 0o755)

os.environ.setdefault("AGRISENCE_G01_DB", str(ROOT / "authority.sqlite3"))
os.environ.setdefault("AGRISENSE_DB_PATH", str(ROOT / "agrisense_state.sqlite3"))
os.environ.setdefault("AGRISENSE_G02_ROOT", str(ROOT))
os.environ.setdefault("AGRISENSE_G02_ENV", "broker")
os.environ.setdefault("AGRISENSE_TENANT_ID", "tenant-cp06")
os.environ.setdefault("AGRISENCE_G01_BOOTSTRAP_TOKEN", "cp06-bootstrap-once")
os.environ.setdefault("AGRISENCE_NOTEBOOK_SESSION_SECRET", "x" * 48)

from services.g01 import api_scope  # noqa: E402

OWNER = os.environ.get("CP06_OWNER", "owner.cp06")
PASSWORD = os.environ.get("CP06_PASSWORD", "cp06-owner-password")

api_scope.reset_authority()
authority = api_scope.authority()
authority.bootstrap_owner(username=OWNER, password=PASSWORD,
                          authority_token=os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"])
owner = authority.resolve_session(authority.authenticate(OWNER, PASSWORD))
for username, farm, plot in (("grower.house1", "farm-a", "plot-1"),
                             ("grower.field", "farm-a", "plot-2"),
                             ("grower.bench", "synthetic-lab", "bench-1")):
    authority.enroll_user(owner, username=username, password=PASSWORD,
                          farm=farm, plot=plot, role="OPERATOR")

from fastapi.testclient import TestClient  # noqa: E402
from api.app import app  # noqa: E402

client = TestClient(app)
headers = {"Authorization": f"Bearer {authority.authenticate(OWNER, PASSWORD)}"}


def call(method: str, path: str, body: dict | None = None) -> int:
    response = getattr(client, method)(path, json=body, headers=headers)
    print(f"{method.upper():4} {path} -> {response.status_code}")
    return response.status_code


# A greenhouse and an open block, described the way a grower describes them.
call("put", "/api/v1/g01/farms/farm-a",
     {"label": "North field", "timezone_name": "Africa/Cairo"})
call("put", "/api/v1/g01/farms/farm-a/plots/plot-1",
     {"label": "House 1", "environment": "greenhouse",
      "characteristics": {"ventilation_type": "ridge", "ventilation_capacity_m3_h": 12000,
                          "window_area_sqm": 40, "heat_load_kw": 18,
                          "roof_coverage_percent": 90, "wind_shield_installed": True,
                          "roof_insulation_installed": False,
                          "ventilation_controls_present": True}})
call("put", "/api/v1/g01/farms/farm-a/plots/plot-2",
     {"label": "Open block", "environment": "open_field"})
for plot in ("plot-1", "plot-2"):
    call("post", "/api/v1/g01/crops/sessions",
         {"farm": "farm-a", "plot": plot, "crop": "tomato"})

# The bench: an ordinary farm in the same authority, named so nobody mistakes it for land.
call("put", "/api/v1/g01/farms/synthetic-lab",
     {"label": "Synthetic bench (not a real farm)", "timezone_name": "Africa/Cairo"})
call("put", "/api/v1/g01/farms/synthetic-lab/plots/bench-1",
     {"label": "Synthetic bench (not a real farm)", "environment": "greenhouse",
      "characteristics": {"ventilation_type": "ridge", "ventilation_capacity_m3_h": 400,
                          "window_area_sqm": 2, "heat_load_kw": 1, "roof_coverage_percent": 90,
                          "wind_shield_installed": True, "roof_insulation_installed": True,
                          "ventilation_controls_present": True}})
call("post", "/api/v1/g01/crops/sessions",
     {"farm": "synthetic-lab", "plot": "bench-1", "crop": "tomato"})

print("OWNER", owner.user_id)
print("ALLOCATION", ROOT)
