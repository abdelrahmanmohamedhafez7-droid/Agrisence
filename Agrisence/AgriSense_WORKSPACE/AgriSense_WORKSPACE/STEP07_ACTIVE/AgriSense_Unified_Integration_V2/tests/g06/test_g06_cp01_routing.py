"""CP01 (b): rule routing through the reviewed lifecycle and the active version.

The finding was that ``api/unified_workflow.py`` imported Rule 1's module directly, so the version
the registry had *activated* was not necessarily the version that answered a request. CP01 routed the
call through ``services.core_component_registry.invoke`` and recorded the route in the response.

Every control below therefore asserts the same two things at once: the workflow reports which
version it routed to, and the response *content* proves that version is the one that executed. A
route label on its own would be a claim, not evidence.
"""
from __future__ import annotations

import threading
import time

import pytest

from api.app import app
from services import core_component_registry as core
from tests.g01_test_support import authenticated_client
from tests.g06 import _support as support


@pytest.fixture
def client(monkeypatch):
    """A real session, and a workflow that cannot run a climate cycle unrequested."""
    import api.app as app_module

    monkeypatch.setattr(app_module, "run_cycle", lambda *_, **__: pytest.fail(
        "unrequested climate cycle"))
    return authenticated_client(app)


def _evaluate(client, **kwargs):
    """The product's own entry point: an authenticated POST, not a direct call into the workflow."""
    response = client.post("/api/v1/workflow/evaluate", json=support.monitor_payload(**kwargs))
    assert response.status_code == 200, response.text
    return response.json()


def test_the_workflow_executes_the_version_the_registry_has_active(sandbox, client):
    """Registry-only activation is not routing: the served response must carry the plugin's stamp."""
    support.authorized_register(sandbox, "g06_v2")
    support.authorized_activate(sandbox, "g06_v2")
    payload = _evaluate(client)
    assert payload["soil_monitoring"]["plugin_marker"] == "g06_v2"
    routing = payload["rule1_routing"]
    assert routing == {"component_key": "g06_v2",
                       "route": "services.core_component_registry.invoke",
                       "direct_module_import": False}


def test_the_shipped_builtin_serves_when_it_is_the_active_version(sandbox, client):
    """The negative control: with nothing activated, no plugin stamp can appear."""
    payload = _evaluate(client)
    assert payload["rule1_routing"]["component_key"] == "team_v1_2_4"
    assert "plugin_marker" not in payload["soil_monitoring"]


def test_an_in_flight_rule1_call_is_pinned_to_the_version_it_started_with(sandbox, client,
                                                                        monkeypatch):
    """A competing activation must not change the answer an in-flight request gets."""
    ready = sandbox.root / "g06-ready"
    release = sandbox.root / "g06-release"
    support.authorized_register(sandbox, "g06_v2", gate=(ready, release))
    support.authorized_register(sandbox, "g06_v3")
    support.authorized_activate(sandbox, "g06_v2")

    captured: dict = {}

    def drive():
        captured["payload"] = _evaluate(client)

    monkeypatch.setenv("G06_GATE", "g06_v2")
    thread = threading.Thread(target=drive, daemon=True)
    thread.start()
    deadline = time.time() + 60
    while not ready.exists():
        assert time.time() < deadline, "the in-flight call never reached the plugin"
        time.sleep(0.02)
    try:
        # the competing activation happens *while* the first request is inside the plugin
        support.authorized_activate(sandbox, "g06_v3")
        assert core.selected("rule1")[0] == "g06_v3"
    finally:
        release.write_text("released", encoding="utf-8")
        thread.join(timeout=120)
        monkeypatch.delenv("G06_GATE", raising=False)
    assert not thread.is_alive()
    in_flight = captured["payload"]
    assert in_flight["soil_monitoring"]["plugin_marker"] == "g06_v2"
    assert in_flight["rule1_routing"]["component_key"] == "g06_v2"
    # and the *next* request is served by the version activated in the meantime
    following = _evaluate(client)
    assert following["soil_monitoring"]["plugin_marker"] == "g06_v3"
    assert following["rule1_routing"]["component_key"] == "g06_v3"


def test_rollback_moves_the_route_without_a_code_edit(sandbox, client):
    support.authorized_register(sandbox, "g06_v2")
    support.authorized_activate(sandbox, "g06_v2")
    assert _evaluate(client)["rule1_routing"]["component_key"] == "g06_v2"
    support.authorized_rollback(sandbox)
    back = _evaluate(client)
    assert back["rule1_routing"]["component_key"] == "team_v1_2_4"
    assert "plugin_marker" not in back["soil_monitoring"]
    assert core.status()["previous_active"]["rule1"] == "g06_v2"


def test_the_auxiliaries_report_which_module_served_them(sandbox, client):
    """The auxiliaries are resolved from the active version, and the response says so."""
    payload = _evaluate(client)
    auxiliary = payload["rule1_auxiliary"]
    assert set(auxiliary) == {"nutrition", "texture"}
    for route in auxiliary.values():
        assert route["resolution"] in {"active-version-module", "pinned-reviewed-helper"}
        assert route["component_key"] == "team_v1_2_4"


def test_a_genuinely_separate_process_reads_the_activated_version_from_disk(sandbox, client):
    """Clearing a cache is not a restart. This is a new interpreter, reading the registry file."""
    import os as os_module

    support.authorized_register(sandbox, "g06_v2")
    support.authorized_activate(sandbox, "g06_v2")
    before = support.run_in_separate_process(sandbox)
    assert before["pid"] != os_module.getpid()
    assert before["selected"] == "g06_v2"
    assert before["active_module_key"] == "g06_v2"
    assert before["marker"] == "g06_v2"
    assert before["module_file"].endswith("component.py")

    support.authorized_rollback(sandbox)
    after = support.run_in_separate_process(sandbox)
    assert after["pid"] not in {os_module.getpid(), before["pid"]}
    assert after["selected"] == "team_v1_2_4"
    assert after["marker"] is None
    assert after["module_file"].endswith("rule1_soil_analysis.py")

    # the two children agree with the workflow in this process, and with each other's file source
    assert _evaluate(client)["rule1_routing"]["component_key"] == after["selected"]


def test_the_workflow_never_reaches_into_the_rule_module_directly():
    """A regression guard on the shape of the correction, not on a single request."""
    source = (support.LANE / "api" / "unified_workflow.py").read_text(encoding="utf-8")
    assert "from rules.rule1_soil_analysis import" not in source
    assert 'invoke("rule1"' in source
    assert "active_module(" in source
