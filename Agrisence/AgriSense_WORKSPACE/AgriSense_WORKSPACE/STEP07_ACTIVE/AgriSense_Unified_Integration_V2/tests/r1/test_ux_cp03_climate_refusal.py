"""UX-CP03-C — a declaration the profile engine cannot accept is a refusal, not a crash.

The farm's cycle route used to answer `500 Internal cycle failure` when the rules engine
raised `ValueError` for a caller-supplied declaration it could not accept — an unknown growth
stage for that crop and environment, for instance. Nothing was wrong with the farm: the
*request* was wrong, and the engine had already said precisely why. The cycle route now maps
that case to `422` carrying the engine's own sentence, so a screen can show the grower which
field to change instead of "internal failure".

The controls below reach the engine boundary by seeding the six cadenced readings the climate
cycle needs — through `POST /api/v1/readings`, the same device route a field adapter uses, and
the only route that may write a reading — and then stubbing the engine itself. The engine's
real `ValueError` is proven live, through the notebook's own route, in
`docs/M3/central_integration/evidence/m4b05/ux/UX_CP03_C_PACKET.txt`.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest

from fastapi.testclient import TestClient

PASSWORD = "ux-cp03-c-owner-password"
BOOTSTRAP = "ux-cp03-c-bootstrap-token-01"
ADAPTER_TOKEN = "ux-cp03-c-adapter-secret-01"
TRUSTED = {"X-Agrisence-Trusted-Adapter-Token": ADAPTER_TOKEN}

ENGINE_WORDS = "Unknown growth stage 'flowering' for crop 'tomato' in environment 'greenhouse'"

CYCLE = {
    "environment": "greenhouse",
    "scenario": "monitor_existing_crop",
    "crop": "tomato",
    "stage": "flowering",
    "farm": "farm-a",
    "plot": "plot-1",
    "run_climate_cycle": True,
}


def _reading(start: datetime, index: int) -> dict:
    return {
        "Tair": 24.0 + index * 0.1, "Rhair": 65.0, "CO2air": 500.0,
        "VentLee": 0.0, "Ventwind": 0.0,
        "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
        "external": {"Tout": 20.0, "Rhout": 60.0, "Windsp": 2.0, "Rain": 0.0, "Iglob": 100.0},
        "farm": "farm-a", "plot": "plot-1",
    }


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("ux-cp03-c")
    allocation = root / "allocation"
    allocation.mkdir(mode=0o700)

    names = ("AGRISENCE_G01_DB", "AGRISENCE_G01_BOOTSTRAP_TOKEN", "AGRISENSE_G02_ROOT",
             "AGRISENSE_DB_PATH", "AGRISENSE_G02_ENV", "AGRISENSE_TENANT_ID",
             "AGRISENCE_TRUSTED_ADAPTER_TOKEN")
    previous = {name: os.environ.get(name) for name in names}
    os.environ["AGRISENCE_G01_DB"] = str(allocation / "authority.sqlite3")
    os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = BOOTSTRAP
    os.environ["AGRISENSE_G02_ROOT"] = str(allocation)
    os.environ["AGRISENSE_DB_PATH"] = str(allocation / "agrisense_state.sqlite3")
    os.environ["AGRISENSE_G02_ENV"] = "broker"
    os.environ["AGRISENSE_TENANT_ID"] = "tenant-ux-cp03-c"
    os.environ["AGRISENCE_TRUSTED_ADAPTER_TOKEN"] = ADAPTER_TOKEN

    from services.g01 import api_scope

    api_scope.reset_authority()
    authority = api_scope.authority()
    if not authority.membership_rows():
        authority.bootstrap_owner(username="cp03c-owner", password=PASSWORD,
                                  authority_token=BOOTSTRAP)
    owner_token = authority.authenticate("cp03c-owner", PASSWORD)
    owner = authority.resolve_session(owner_token)
    authority.enroll_user(owner, username="cp03c-operator", password=PASSWORD,
                          farm="farm-a", plot="plot-1", role="OPERATOR")

    from api import app as app_module
    from api.app import app

    client = TestClient(app, headers=TRUSTED)
    # The climate buffer is process-wide and cadence-ordered; start from a known-empty one and
    # hand the next suite the same courtesy, so this module cannot make another suite's
    # reading look out of order.
    app_module._clear_all_buffers()
    # Six cadenced readings, accepted through the device route: without them the climate
    # branch answers "awaiting" and the engine is never consulted at all.
    start = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=25)
    accepted = []
    for index in range(6):
        response = client.post("/api/v1/readings", headers=TRUSTED, json=_reading(start, index))
        accepted.append(response.status_code)
    assert all(status == 200 for status in accepted), accepted

    yield {"client": client, "owner_token": owner_token}

    app_module._clear_all_buffers()
    api_scope.reset_authority()
    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


def _login(world):
    response = world["client"].post("/api/v1/g01/sessions", headers=TRUSTED,
                                    json={"username": "cp03c-owner", "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()["session_token"]


def _cycle(world, token):
    return world["client"].post("/api/v1/workflow/evaluate",
                                headers={**TRUSTED, "Authorization": f"Bearer {token}"},
                                json=CYCLE)


def test_an_unacceptable_declaration_is_422_with_the_engines_own_words(world, monkeypatch):
    """The engine's `ValueError` reaches the caller as a 422, verbatim."""
    import api.app as app_module

    def refuse(request):
        raise ValueError(ENGINE_WORDS)

    monkeypatch.setattr(app_module, "evaluate_request", refuse)
    response = _cycle(world, _login(world))
    assert response.status_code == 422, response.text
    assert response.json()["detail"] == ENGINE_WORDS


def test_a_genuine_internal_fault_is_still_a_500(world, monkeypatch):
    """The mapping is narrow: only a refused declaration becomes a 422."""
    import api.app as app_module

    def explode(request):
        raise RuntimeError("a bug, not a refusal")

    monkeypatch.setattr(app_module, "evaluate_request", explode)
    response = _cycle(world, _login(world))
    assert response.status_code == 500, response.text
    assert response.json()["detail"] == "Internal cycle failure"


def test_an_unauthorised_caller_never_reaches_the_engine(world, monkeypatch):
    """No session, no cycle: the route refuses before the engine is consulted."""
    import api.app as app_module

    called = []

    def record(request):
        called.append(request)
        return {"status": "evaluated"}

    monkeypatch.setattr(app_module, "evaluate_request", record)
    response = world["client"].post("/api/v1/workflow/evaluate", headers=TRUSTED, json=CYCLE)
    assert response.status_code in (401, 403), response.text
    assert called == []
