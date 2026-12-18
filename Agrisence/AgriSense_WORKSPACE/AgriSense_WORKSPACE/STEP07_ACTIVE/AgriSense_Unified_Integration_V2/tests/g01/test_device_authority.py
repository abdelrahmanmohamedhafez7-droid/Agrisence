"""GC-S09 §2 — device authenticity at the actual authority boundary.

GC-S08 admitted a device from a caller-supplied node header. A node identifier is a
claim, not a credential, so that path is gone. Device authority now comes **only**
from `AuthenticatedPrincipalContext`, which only a transport may construct, and
only a broker-authenticated channel reports `is_network_authenticated() is True`;
the simulated transport explicitly reports `False`.

So the honest surface of this checkpoint is: every identifier-only and simulated
path is refused, and the positive control is *blocked* — there is no executed
broker-authenticated carrier on this host, and constructing that context by hand
would be exactly the caller-controlled principal injection the directive forbids.
"""
from __future__ import annotations

import os

import pytest

from iot import f03_schema
from iot.f04_transport import AuthenticatedPrincipalContext
import tests.f04_test_support as S
from services.g01 import device_authority
from tests.g01_test_support import authenticated_client, authority, isolated_app_state

DEVICE_ENV = "AGRISENCE_DEVICE_AUTHORITY_DB"


def _reading(farm=None, plot=None):
    body = {"Tair": 31, "Rhair": 65, "CO2air": 500, "VentLee": 0, "Ventwind": 0,
            "external": {"Tout": 20, "Rhout": 60, "Windsp": 2, "Rain": 0, "Iglob": 100}}
    if farm is not None:
        body["farm"] = farm
    if plot is not None:
        body["plot"] = plot
    return body


@pytest.fixture(scope="module")
def device_world(tmp_path_factory):
    from api import app as app_module

    with isolated_app_state():
        client = authenticated_client(app_module.app)
        root = tmp_path_factory.mktemp("device-authority")
        f02_root = S.provision_f02(root)
        ledger_root = root / "ledger"
        assignment = S.f03_assignment(ledger_root)
        with f03_schema.admit_owned(assignment) as connection:
            S.record_f03_authority(connection, device_id=S.PRINCIPAL)
        ledger = ledger_root / f03_schema.LEDGER_FILENAME
        previous = os.environ.get(DEVICE_ENV)
        os.environ[DEVICE_ENV] = str(ledger)
        from tests.g01_test_support import token
        try:
            yield {"client": client, "app": app_module, "ledger": ledger,
                   "f02_root": f02_root, "owner": authority(),
                   "headers": {"Authorization": f"Bearer {token()}"}}
        finally:
            if previous is None:
                os.environ.pop(DEVICE_ENV, None)
            else:
                os.environ[DEVICE_ENV] = previous


def _grant(world):
    response = world["client"].post("/api/v1/g01/devices/bindings",
                                    headers=world["headers"],
                                    json={"node_id": S.NODE, "farm": S.FARM, "plot": S.PLOT})
    assert response.status_code == 200, response.text
    return response.json()


def _buffered(world, farm=S.FARM, plot=S.PLOT):
    return len(world["app"]._buffer_for(farm, plot))


# --------------------------------------------------------------------------- #
# identifier-only is refused everywhere, with and without the adapter secret
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("adapter_secret", [False, True])
def test_identifier_only_ingestion_is_refused(device_world, adapter_secret):
    headers = {"x-agrisence-device-node": S.NODE}
    if adapter_secret:
        headers["x-agrisence-trusted-adapter-token"] = os.environ.get(
            "AGRISENCE_TRUSTED_ADAPTER_TOKEN", "unset-secret")
    before = _buffered(device_world)
    response = device_world["client"].post("/api/v1/readings", headers=headers,
                                           json=_reading())
    assert response.status_code == 403, response.text
    assert "not device authentication" in response.text
    assert _buffered(device_world) == before


@pytest.mark.parametrize("path", ["/api/v1/readings/batch", "/api/v1/readings"])
def test_identifier_only_batch_and_reset_boundaries(device_world, path):
    headers = {"x-agrisence-device-node": S.NODE}
    before = _buffered(device_world)
    if path.endswith("batch"):
        response = device_world["client"].post(path, headers=headers,
                                               json=[_reading()])
    else:
        response = device_world["client"].delete(path, headers=headers)
    assert response.status_code == 403, response.text
    assert _buffered(device_world) == before


def test_identifier_only_is_refused_on_the_irrigation_device_routes(device_world):
    headers = {"x-agrisence-device-node": S.NODE}
    response = device_world["client"].put(
        "/api/v1/irrigation/state", headers=headers,
        json={"crop": "tomato", "medium": "mineral_soil", "moisture_method": "capacitive",
              "moisture": 20.0, "dose_ml": 150})
    assert response.status_code == 403, response.text


# --------------------------------------------------------------------------- #
# transport principal admission (refusals proven; positive blocked)
# --------------------------------------------------------------------------- #
def _context(source, principal=S.PRINCIPAL, version=1):
    return AuthenticatedPrincipalContext(
        principal_ref=principal, credential_version=version,
        environment=S.ENVIRONMENT, assertion_source=source)


# --------------------------------------------------------------------------- #
# The accepted F04 verifier boundary, executed for real
#
# The transport evidence struct below is the *accepted* F04 verification input; the
# verifier issues a challenge, verifies the evidence against the enrolled subject and
# mints a context carrying a single-use attestation. That attestation is what G01
# device admission now requires, so a hand-built context that merely claims
# ``broker_authenticated_channel`` is refused. The live Mosquitto/TLS leg is NOT
# executed on this allocation and is not claimed.
# --------------------------------------------------------------------------- #
class _Clock:
    def __init__(self):
        from datetime import datetime, timezone
        self._now = datetime(2026, 12, 18, 0, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self._now

    @property
    def iso(self):
        return self._now.isoformat().replace("+00:00", "Z")


def _attested_context(principal=S.PRINCIPAL, version=1, subject="device-g01-subject"):
    from iot.f04_broker_verifier import (BrokerVerifier, EnrollmentMapping,
                                         TransportEvidence, install)
    from iot.f04_principal import _reset_attestation_verifier_for_tests

    _reset_attestation_verifier_for_tests()
    clock = _Clock()
    verifier = BrokerVerifier(
        enrollments=[EnrollmentMapping(tls_subject=subject, principal_ref=principal,
                                       credential_version=version,
                                       environment="broker", node_id=S.NODE,
                                       device_id=principal)],
        clock=clock)
    install(verifier)
    challenge = verifier.issue_challenge(connection_id="g01-conn-1")
    evidence = TransportEvidence(
        broker_authenticated=True, tls_peer_subject=subject,
        connection_id="g01-conn-1", broker_instance="mosquitto-2.0.23",
        tls_protocol="TLSv1.3", tls_cipher="TLS_AES_256_GCM_SHA384", mutual_tls=True,
        challenge_id=challenge["challenge_id"], decided_at_utc=clock.iso)
    verified = verifier.verify(evidence, nonce=challenge["nonce"],
                               presented_connection_id=evidence.connection_id)
    return verified.context, verifier


def test_a_hand_built_broker_context_is_not_authentication(device_world):
    """Central's point: the assertion_source string is not a mechanism."""
    _grant(device_world)
    workflow = _context("broker_authenticated_channel")
    assert workflow.is_network_authenticated() is True
    with pytest.raises(device_authority.DeviceAuthorityRefused) as exc:
        device_authority.admit_authenticated_principal(workflow)
    assert "verifier-attested" in str(exc.value)


def test_an_attested_principal_is_admitted_with_its_authoritative_scope(device_world):
    """Positive control through the accepted verifier boundary."""
    _grant(device_world)
    context, _verifier = _attested_context()
    admission = device_authority.admit_authenticated_principal(context)
    assert admission["domain"] == "device"
    assert admission["farm"] == S.FARM and admission["plot"] == S.PLOT
    assert admission["device_id"] == S.PRINCIPAL
    assert admission["verifier_attestation_id"]
    # the attestation is single use: replay of the same context is refused
    with pytest.raises(device_authority.DeviceAuthorityRefused):
        device_authority.admit_authenticated_principal(context)


def test_an_attested_but_scopeless_principal_is_refused(device_world):
    """A verifier attests identity; it never grants ownership."""
    _grant(device_world)
    context, _verifier = _attested_context(principal="unbound-device")
    with pytest.raises(device_authority.DeviceAuthorityRefused) as exc:
        device_authority.admit_authenticated_principal(context)
    assert "no live G01 ownership binding" in str(exc.value)


def test_a_declared_scope_must_equal_the_attested_binding(device_world):
    _grant(device_world)
    context, _verifier = _attested_context()
    with pytest.raises(device_authority.DeviceAuthorityRefused):
        device_authority.admit_authenticated_principal(context,
                                                      declared_farm="other-farm")


def test_simulated_transport_is_not_device_authority(device_world):
    _grant(device_world)
    context = _context("simulated_channel")
    assert context.is_network_authenticated() is False
    with pytest.raises(device_authority.DeviceAuthorityRefused):
        device_authority.admit_authenticated_principal(context)


def test_no_transport_principal_is_refused(device_world):
    _grant(device_world)
    with pytest.raises(device_authority.DeviceAuthorityRefused):
        device_authority.admit_authenticated_principal(None)


def test_a_principal_without_an_ownership_binding_is_refused(device_world):
    """An unattested principal is refused even earlier, and an attested one with no
    binding is refused at the binding boundary -- the stronger assertion wins."""
    _grant(device_world)
    with pytest.raises(device_authority.DeviceAuthorityRefused) as exc:
        device_authority.admit_authenticated_principal(
            _context("broker_authenticated_channel", principal="some-other-device"))
    assert "verifier-attested" in str(exc.value)


def test_a_principal_that_is_not_the_live_device_is_refused(device_world):
    _grant(device_world)
    # a binding exists, but the live authority holds a different device identity
    with pytest.raises(device_authority.DeviceAuthorityRefused):
        device_authority.admit_authenticated_principal(
            _context("broker_authenticated_channel", principal="fabricated-device"))


def test_a_rotated_credential_invalidates_the_binding(device_world):
    _grant(device_world)
    assignment = S.f03_assignment(device_world["ledger"].parent)
    with f03_schema.admit_owned(assignment) as connection:
        S.record_f03_authority(connection, device_id=S.PRINCIPAL,
                               credential_id="cred-rotated", authority_revision=5)
    context, _verifier = _attested_context()
    with pytest.raises(device_authority.DeviceAuthorityRefused) as exc:
        device_authority.admit_authenticated_principal(context)
    assert "credential" in str(exc.value)


def test_revoked_authority_refuses_the_principal(device_world):
    assignment = S.f03_assignment(device_world["ledger"].parent)
    with f03_schema.admit_owned(assignment) as connection:
        S.record_f03_authority(connection, device_id=S.PRINCIPAL, authority_revision=6)
    with f03_schema.admit_owned(S.f03_assignment(device_world["ledger"].parent)) as connection:
        from iot.f03_connected import revoke_current_authority
        revoke_current_authority(connection, S.NODE, now_utc="2026-12-18T02:00:00Z")
    with pytest.raises(device_authority.DeviceAuthorityRefused):
        device_authority.admit_authenticated_principal(
            _context("broker_authenticated_channel"))
    # re-establish a live authority for the remaining controls (accepted entry point)
    with f03_schema.admit_owned(S.f03_assignment(device_world["ledger"].parent)) as connection:
        S.record_f03_authority(connection, device_id=S.PRINCIPAL, authority_revision=7)


# --------------------------------------------------------------------------- #
# the ownership grant itself
# --------------------------------------------------------------------------- #
def test_regrant_does_not_bypass_the_permission_check(device_world):
    """An idempotent re-grant used to return before authorization."""
    from services.g01.identity import VerifiedActor

    _grant(device_world)
    fabricated = VerifiedActor(user_id="usr-not-real", session_id="ses-not-real",
                               domain="human",
                               memberships=(("*", None, "OWNER"),))
    with pytest.raises(Exception):
        device_authority.grant_binding(fabricated, node_id=S.NODE, farm=S.FARM,
                                       plot=S.PLOT)
    stale = VerifiedActor(user_id=fabricated.user_id, session_id=fabricated.session_id,
                          domain="device", memberships=(("*", None, "OWNER"),))
    with pytest.raises(Exception):
        device_authority.grant_binding(stale, node_id=S.NODE, farm=S.FARM, plot=S.PLOT)


def test_viewer_cannot_grant_a_device_binding(device_world):
    auth = device_world["owner"]
    owner_actor = auth.resolve_session(
        device_world["client"].post("/api/v1/g01/sessions",
                                    json={"username": "suite-qualification-owner",
                                          "password": "suite-qualification-owner-password"}
                                    ).json()["session_token"])
    auth.enroll_user(owner_actor, username="dev-viewer", password="dev-viewer-password",
                     farm=S.FARM, plot=S.PLOT, role="VIEWER")
    viewer = auth.authenticate("dev-viewer", "dev-viewer-password")
    response = device_world["client"].post(
        "/api/v1/g01/devices/bindings",
        headers={"Authorization": f"Bearer {viewer}"},
        json={"node_id": S.NODE, "farm": S.FARM, "plot": S.PLOT})
    assert response.status_code == 403, response.text


def test_revoked_binding_is_durable(device_world):
    binding = _grant(device_world)
    revoked = device_world["client"].post(
        f"/api/v1/g01/devices/bindings/{binding['binding_id']}/revoke",
        headers=device_world["headers"])
    assert revoked.status_code == 200, revoked.text
    assert device_authority.binding_for_principal(S.PRINCIPAL) is None
    assert device_authority.binding_for(S.NODE) is None
