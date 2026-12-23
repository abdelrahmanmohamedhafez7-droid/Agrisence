"""Adds to the CP06 test farm what the R3 checks and the owner's preview need. Throwaway farms only.

  viewer.house1   may only read House 1
  manager.farm    runs the whole farm, and shares House 1 with the viewer
  plot-3          a greenhouse with a long Arabic name, with nothing in it
  Windows A and B of House 1 are recorded as closed: a starting position, not a movement.
"""
import os
import uuid

from services.g01 import api_scope
from fastapi.testclient import TestClient
from api.app import app

password = os.environ["CP06_PASSWORD"]
authority = api_scope.authority()
token = authority.authenticate(os.environ["CP06_OWNER"], password)
owner = authority.resolve_session(token)
authority.enroll_user(owner, username="viewer.house1", password=password, farm="farm-a", plot="plot-1", role="VIEWER")
authority.enroll_user(owner, username="manager.farm", password=password, farm="farm-a", plot=None, role="OPERATOR")
client, headers = TestClient(app), {"Authorization": f"Bearer {token}"}
made = client.put("/api/v1/g01/farms/farm-a/plots/plot-3", headers=headers,
                  json={"label": "صوبة الطماطم الشرقية الكبيرة بجوار بئر المياه القديم", "environment": "greenhouse"})
print("plot-3", made.status_code)
for window in ("a", "b"):
    answer = client.post("/api/v1/vent-simulation/initialize", headers=headers, json={
        "event_id": f"sample-{uuid.uuid4()}", "farm": "farm-a", "plot": "plot-1", "window": window, "state": "closed",
        "initialization_evidence": {"provenance": "ux_r3_sample_farm", "synthetic": True},
        "simulation": True, "simulation_confirmed": True})
    print("window", window, answer.status_code)
    assert answer.status_code == 200, answer.text
