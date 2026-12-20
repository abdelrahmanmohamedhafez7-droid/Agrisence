"""UX-CP05 P0-4 — the direct analysis runs in the *plot's* environment, not a default.

The notebook sent ``setting=greenhouse`` with every frame, so an open-field plot received
greenhouse Rule-5 guidance and nothing in the answer said where the setting came from.

``POST /api/v1/captures/direct-analysis`` resolves both facts from the farm's own records:

* the crop from the plot's active crop session;
* the environment from the plot's authoritative record in G01.

This control drives the real application over a real authority: one greenhouse plot, one
open-field plot, one plot with no record, and one scope the caller does not hold. The model
itself may or may not be runnable on the host; either way the answer names the environment it
used, or refuses before the model is asked.
"""
from __future__ import annotations

import os

import pytest

PASSWORD = "ux-cp05-owner-password"
BOOTSTRAP = "ux-cp05-bootstrap-token-01"


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("ux-cp05-env")
    allocation = root / "allocation"
    allocation.mkdir(mode=0o700)

    names = ("AGRISENCE_G01_DB", "AGRISENCE_G01_BOOTSTRAP_TOKEN", "AGRISENSE_G02_ROOT",
             "AGRISENSE_DB_PATH", "AGRISENSE_G02_ENV", "AGRISENSE_TENANT_ID")
    previous = {name: os.environ.get(name) for name in names}
    os.environ["AGRISENCE_G01_DB"] = str(allocation / "authority.sqlite3")
    os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = BOOTSTRAP
    os.environ["AGRISENSE_G02_ROOT"] = str(allocation)
    os.environ["AGRISENSE_DB_PATH"] = str(allocation / "agrisense_state.sqlite3")
    os.environ["AGRISENSE_G02_ENV"] = "broker"
    os.environ["AGRISENSE_TENANT_ID"] = "tenant-ux-cp05"

    from services.g01 import api_scope

    api_scope.reset_authority()
    authority = api_scope.authority()
    if not authority.membership_rows():
        authority.bootstrap_owner(username="cp05-owner", password=PASSWORD,
                                  authority_token=BOOTSTRAP)
    owner = authority.resolve_session(authority.authenticate("cp05-owner", PASSWORD))
    authority.enroll_user(owner, username="cp05-house", password=PASSWORD,
                          farm="farm-a", plot="plot-1", role="OPERATOR")
    authority.enroll_user(owner, username="cp05-field", password=PASSWORD,
                          farm="farm-a", plot="plot-2", role="OPERATOR")
    authority.enroll_user(owner, username="cp05-other", password=PASSWORD,
                          farm="farm-b", plot="plot-9", role="OPERATOR")

    from fastapi.testclient import TestClient

    from api.app import app

    client = TestClient(app)
    headers = {"Authorization": f"Bearer {authority.authenticate('cp05-owner', PASSWORD)}"}
    written = client.put("/api/v1/g01/farms/farm-a", headers=headers,
                         json={"label": "North field", "timezone_name": "Africa/Cairo"})
    assert written.status_code == 200, written.text
    greenhouse = client.put("/api/v1/g01/farms/farm-a/plots/plot-1", headers=headers,
                            json={"label": "House 1", "environment": "greenhouse"})
    assert greenhouse.status_code == 200, greenhouse.text
    open_field = client.put("/api/v1/g01/farms/farm-a/plots/plot-2", headers=headers,
                            json={"label": "Open block", "environment": "open_field"})
    assert open_field.status_code == 200, open_field.text
    # a third plot is a membership with no record: the environment cannot be invented
    authority.enroll_user(owner, username="cp05-bare", password=PASSWORD,
                          farm="farm-a", plot="plot-3", role="OPERATOR")
    for season in ({"farm": "farm-a", "plot": "plot-1", "crop": "tomato"},
                   {"farm": "farm-a", "plot": "plot-2", "crop": "tomato"},
                   {"farm": "farm-a", "plot": "plot-3", "crop": "tomato"}):
        opened = client.post("/api/v1/g01/crops/sessions", headers=headers, json=season)
        assert opened.status_code == 200, opened.text

    operator_headers = {"Authorization": f"Bearer {authority.authenticate('cp05-house', PASSWORD)}"}
    yield {"client": client, "authority": authority, "headers": headers,
           "operator_headers": operator_headers, "owner": owner}

    from api import g0_lifecycle

    g0_lifecycle._CAMERA.clear()
    g0_lifecycle._ALERTS.clear()
    api_scope.reset_authority()
    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


def jpeg() -> bytes:
    from tests.g03._support import jpeg_bytes

    return jpeg_bytes(160, 160)


def post_frame(world, *, farm: str, plot: str, headers=None):
    return world["client"].post(
        "/api/v1/captures/direct-analysis",
        headers=headers or world["headers"],
        files={"file": ("frame.jpg", jpeg(), "image/jpeg")},
        data={"farm": farm, "plot": plot})


def test_the_environment_is_the_plot_record_and_the_answer_names_it(world):
    answer = post_frame(world, farm="farm-a", plot="plot-1")
    if answer.status_code == 200:
        body = answer.json()
        assert body["environment"] == "greenhouse"
        assert body["environment_source"] == "plot_record"
        assert body["crop"] == "tomato"
        assert body["crop_source"] == "plot_crop_session"
        # the point of the route: no record is created
        assert body["durableCapture"] is False
        assert body["physicalCaptureClaimed"] is False
        assert body["diagnosisConfirmed"] is False
    else:
        # the model's own blocker is reported — and it is the *model's*, not the environment's
        assert answer.status_code == 503, answer.text
        detail = answer.json()["detail"]
        assert detail["boundary"] == "g03-model", detail
        assert "ultralytics" in detail["detail"] or "runtime" in detail["detail"].lower()


def test_an_open_field_plot_is_not_analysed_as_a_greenhouse(world):
    """The defect this closes: a default would have answered `greenhouse` here."""
    from api.g0_lifecycle import _plot_environment

    actor = world["authority"].resolve_session(
        world["authority"].authenticate("cp05-owner", PASSWORD))
    assert _plot_environment(actor, farm="farm-a", plot="plot-2") == "open_field"
    assert _plot_environment(actor, farm="farm-a", plot="plot-1") == "greenhouse"


def test_a_plot_with_no_record_is_refused_rather_than_defaulted(world):
    from fastapi import HTTPException

    from api.g0_lifecycle import _plot_environment

    actor = world["authority"].resolve_session(
        world["authority"].authenticate("cp05-owner", PASSWORD))
    with pytest.raises(HTTPException) as refusal:
        _plot_environment(actor, farm="farm-a", plot="plot-3")
    assert refusal.value.status_code == 404
    assert refusal.value.detail["code"] == "PLOT_RECORD_ABSENT"


def test_a_scope_the_caller_does_not_hold_is_refused_before_the_record_is_read(world):
    """A farm-scoped member asking for another farm is refused, and the answer says why."""
    answer = post_frame(world, farm="farm-b", plot="plot-9",
                        headers=world["operator_headers"])
    assert answer.status_code == 403, answer.text
    assert "not a member" in answer.json()["detail"]

    # the same member, in its own scope, passes the scope check and reaches the record
    own = post_frame(world, farm="farm-a", plot="plot-1", headers=world["operator_headers"])
    assert own.status_code in (200, 503), own.text


def test_the_route_is_classified_and_refuses_an_anonymous_caller(world):
    from services.g01 import route_policy

    classified = route_policy.classify("POST", "/api/v1/captures/direct-analysis")
    assert classified is not None
    assert classified[0] == "HUMAN_PERMISSION_ENFORCED", classified
    assert "pinned model" in classified[1]

    anonymous = world["client"].post(
        "/api/v1/captures/direct-analysis",
        files={"file": ("frame.jpg", jpeg(), "image/jpeg")},
        data={"farm": "farm-a", "plot": "plot-1"})
    assert anonymous.status_code in (401, 403), anonymous.text
