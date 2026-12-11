"""F04 CP01 authority controls: preflight, principal derivation, F03 bridge.

Split from ``test_f04_gateway.py`` so the authority-boundary claims are separable
from the ingress-consumption claims. Everything here uses the real frozen
boundaries: real F02 provisioning, real F03 assignment, real validators.
"""
from __future__ import annotations

import os

import pytest

import iot.f03_schema as f03_schema
from iot import f01_contracts as F01
from iot import f03_connected as connected
from iot.f04_gateway import Gateway, REQUIRED_PROFILE
from iot.f04_principal import (
    ISOLATED_ENVIRONMENT,
    PrincipalRefused,
    broker_context,
    derive_f02_principal,
    simulated_context,
)
from iot.f04_stages import GatewayRefused, StartupRefused
from iot.f04_transport import SimulationTransport
from tests import f04_test_support as S

BACKEND = S.__file__.rsplit('/tests/', 1)[0]


# --------------------------------------------------------------------------- #
# Startup preflight: profile resolution must be real, not assumed
# --------------------------------------------------------------------------- #
def test_preflight_passes_at_the_canonical_backend_root():
    obs = Gateway.preflight(backend_root=BACKEND, environment=S.ENVIRONMENT,
                           transport=SimulationTransport(environment=S.ENVIRONMENT),
                           clock=S.DEFAULT_CLOCK)
    assert obs.profile_resolved is True
    assert obs.profile_name == REQUIRED_PROFILE
    assert obs.environment == S.ENVIRONMENT
    assert obs.transport_is_network_facing is False


def test_preflight_refuses_when_cwd_is_not_the_backend_root(monkeypatch, tmp_path):
    """The exact misattribution hazard: profile resolves against cwd."""
    monkeypatch.chdir(tmp_path)
    with pytest.raises(StartupRefused) as exc:
        Gateway.preflight(backend_root=BACKEND, environment=S.ENVIRONMENT,
                          transport=SimulationTransport(environment=S.ENVIRONMENT),
                          clock=S.DEFAULT_CLOCK)
    assert exc.value.refusal.reason == 'working_directory_not_backend_root'


def test_preflight_refuses_a_missing_backend_root():
    with pytest.raises(StartupRefused) as exc:
        Gateway.preflight(backend_root='/nonexistent/backend', environment='sim',
                          transport=SimulationTransport(environment='sim'),
                          clock=S.DEFAULT_CLOCK)
    assert exc.value.refusal.reason == 'backend_root_missing'


def test_preflight_refuses_a_non_isolated_environment():
    with pytest.raises(StartupRefused) as exc:
        Gateway.preflight(backend_root=BACKEND, environment='prod',
                          transport=SimulationTransport(environment='sim'),
                          clock=S.DEFAULT_CLOCK)
    assert exc.value.refusal.reason == 'environment_not_isolated'


def test_preflight_refuses_a_naive_clock():
    import datetime
    with pytest.raises(StartupRefused):
        Gateway.preflight(backend_root=BACKEND, environment=S.ENVIRONMENT,
                          transport=SimulationTransport(environment=S.ENVIRONMENT),
                          clock=lambda: datetime.datetime(2026, 12, 6, 0, 0, 0))


# --------------------------------------------------------------------------- #
# Principal derivation
# --------------------------------------------------------------------------- #
def test_simulated_context_derives_an_f02_principal():
    d = derive_f02_principal(simulated_context(principal_ref='principal',
                                               credential_version=1),
                             environment=S.ENVIRONMENT)
    assert d.principal.principal_ref == 'principal'
    assert d.principal.credential_version == 1
    assert d.as_evidence()['network_authenticated'] is False


def test_a_bare_string_is_not_a_principal_context():
    with pytest.raises(PrincipalRefused, match='AuthenticatedPrincipalContext'):
        derive_f02_principal('principal', environment=S.ENVIRONMENT)


def test_an_unvalidatable_assertion_source_is_refused():
    ctx = simulated_context(principal_ref='principal', credential_version=1)
    object.__setattr__(ctx, 'assertion_source', 'payload_claims')
    with pytest.raises(PrincipalRefused, match='not one this boundary'):
        derive_f02_principal(ctx, environment=S.ENVIRONMENT)


def test_derivation_refuses_a_non_simulation_environment():
    """CP01 has no network authenticator; it refuses rather than inventing one."""
    ctx = simulated_context(principal_ref='principal', credential_version=1)
    with pytest.raises(PrincipalRefused, match='no network authenticator'):
        derive_f02_principal(ctx, environment='prod')


def test_environment_mismatch_between_context_and_ingress_is_refused():
    ctx = simulated_context(principal_ref='principal', credential_version=1,
                            environment='other')
    with pytest.raises(PrincipalRefused, match='does not match'):
        derive_f02_principal(ctx, environment=S.ENVIRONMENT)


def test_broker_context_type_exists_but_is_refused_in_simulation():
    """The CP02 type is complete, and the gateway still refuses to trust the label."""
    ctx = broker_context(principal_ref='principal', credential_version=1,
                         environment='sim', provenance={'plugin': 'f04'})
    assert ctx.is_network_authenticated() is True
    # The claim is unverifiable in CP01, so it is refused rather than trusted.
    with pytest.raises(PrincipalRefused, match='unverifiable'):
        derive_f02_principal(ctx, environment=S.ENVIRONMENT)


# --------------------------------------------------------------------------- #
# F03 connected bridge: issued-wire digest and live-handle checks
# --------------------------------------------------------------------------- #
def _bound_command(conn, *, request_id='req-f04-1'):
    import iot.f03_ledger as ledger
    from iot.f03_contracts import (DeviceIdentity, LedgerScope, OperationIdentity,
                                   ResourceIdentity, FixtureAuthorization,
                                   CommandSubmission, command_resource_key)
    sc = LedgerScope(mode='simulation', environment=S.ENVIRONMENT, tenant_id=S.TENANT,
                     farm=S.FARM, plot=S.PLOT)
    resource = ResourceIdentity(
        resource_type='pump', farm=S.FARM, plot=S.PLOT, window=None,
        resource_key=command_resource_key(resource_type='pump', farm=S.FARM,
                                          plot=S.PLOT))
    sub = CommandSubmission(
        scope=sc, request_id=request_id,
        device=DeviceIdentity(node_id=S.NODE, device_id='dev-1'),
        resource=resource, operation=OperationIdentity('op-1', 1),
        intent='pump_run',
        parameters={'authorized_runtime_s': round(150.0 / 105.0 * 60.0, 1)},
        expires_at_utc='2026-12-06T01:00:00Z',
        authorization=FixtureAuthorization(kind='simulation_fixture',
                                            reference='fixture-auth-1'))
    authority = connected.CurrentAuthority(
        node_id=S.NODE, device_id='dev-1', boot_id='b1', session_id='s1',
        credential_id='cred-1', binding_revision=1, authority_revision=1,
        effective_at_utc=S.NOW)
    connected.record_current_authority(conn, authority)
    result = ledger.submit(conn, sub, now_utc=S.NOW)
    command = ledger.get_command(conn, result.command.command_id)
    wire_msg = connected.build_connected_command(
        command=command, command_boot_id='b1', session_id='s1', sequence=1,
        event_id=f'ev-out-{command.command_id}', binding_revision=1,
        mode='simulation', environment=S.ENVIRONMENT, sent_at_utc=S.NOW)
    sha = connected.bind_issued_wire(conn, command_id=command.command_id,
                                     frame=wire_msg, now_utc=S.NOW)
    return command, authority, wire_msg, sha, sub


def test_issue_command_records_and_binds_the_wire_digest(tmp_path):
    root = tmp_path / 'ledger'; root.mkdir(mode=0o700)
    assignment = S.f03_assignment(root)
    with f03_schema.admit_owned(assignment) as conn:
        gw = Gateway(executor=None, environment=S.ENVIRONMENT,
                     transport=SimulationTransport(environment=S.ENVIRONMENT),
                     clock=S.DEFAULT_CLOCK, ledger_conn=conn)
        # Build the same command independently to get its wire frame.
        command, authority, wire_msg, sha, sub = _bound_command(conn)
        # submit_connected is the real entry point; the command already exists so
        # this resolves to the existing row rather than issuing a second message.
        result = gw.issue_command(submission=sub, wire_frame=wire_msg,
                                  authority=authority)
        assert result.command is not None
        assert connected.issued_wire_digest(conn, command.command_id) == sha


def test_issue_command_requires_an_admitted_ledger():
    gw = Gateway(executor=None, environment=S.ENVIRONMENT,
                 transport=SimulationTransport(environment=S.ENVIRONMENT),
                 clock=S.DEFAULT_CLOCK, ledger_conn=None)
    with pytest.raises(GatewayRefused) as exc:
        gw.issue_command(submission=None, wire_frame={}, authority=None)
    assert exc.value.refusal.reason == 'no_admitted_ledger'


def test_raw_handle_is_refused_by_the_connected_boundary(tmp_path):
    """P1: a provisioned connection that was never admitted has no connected authority."""
    import iot.f03_ledger as ledger
    root = tmp_path / 'raw'; root.mkdir(mode=0o700)
    raw = f03_schema.provision(root, installed_at_utc=S.NOW,
                               environment=S.ENVIRONMENT)
    try:
        with pytest.raises(Exception) as exc:
            connected.require_live_owned_handle(raw, consumer='test')
        assert 'live owned' in str(exc.value).lower() or 'handle' in str(exc.value).lower()
    finally:
        raw.close()
