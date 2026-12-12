"""F04 CP01 authority controls: preflight, principal derivation, F03 bridge.

Split from ``test_f04_gateway.py`` so the authority-boundary claims are separable
from the ingress-consumption claims. Everything here uses the real frozen
boundaries: real F02 provisioning, real F03 assignment, real validators.
"""
from __future__ import annotations

import os

import pytest

import iot.f03_connected as connected_module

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
    """The context/ingress environment equality is enforced on its OWN merits.

    A first attempt at this control passed ``environment='other'`` with the ingress in
    ``sim``, which was refused by the *non-simulated environment* guard instead -- a
    refusal for an unrelated reason, which proves nothing about the equality check.
    Here the ingress IS the isolated environment and only the CONTEXT disagrees, so
    the equality guard is the only thing that can refuse it.
    """
    ctx = simulated_context(principal_ref='principal', credential_version=1,
                            environment='elsewhere')
    assert ctx.is_network_authenticated() is False
    with pytest.raises(PrincipalRefused, match='does not match'):
        derive_f02_principal(ctx, environment=S.ENVIRONMENT)


def test_a_context_that_agrees_with_its_environment_is_accepted():
    """The positive half: the equality guard is not refusing everything."""
    ctx = simulated_context(principal_ref='principal', credential_version=1,
                            environment=S.ENVIRONMENT)
    derived = derive_f02_principal(ctx, environment=S.ENVIRONMENT)
    assert derived.principal.environment == S.ENVIRONMENT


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
    """A3: a command that did NOT exist is created, framed, bound and queued.

    Replaces the CP01 test, which pre-created the command through ``ledger.submit``
    and then handed ``issue_command`` a frame naming it. That exercised a replay of an
    existing row and could not fail for the reason its name claimed. This one asserts
    the ledger is EMPTY before the call, so creation is what is under test.
    """
    from iot.f03_contracts import (CommandSubmission, DeviceIdentity,
                                   FixtureAuthorization, LedgerScope,
                                   OperationIdentity, ResourceIdentity,
                                   command_resource_key)
    root = tmp_path / 'ledger'; root.mkdir(mode=0o700)
    assignment = S.f03_assignment(root)
    with f03_schema.admit_owned(assignment) as conn:
        S.record_f03_authority(conn)
        gw = Gateway(executor=None, environment=S.ENVIRONMENT,
                     transport=SimulationTransport(environment=S.ENVIRONMENT),
                     clock=S.DEFAULT_CLOCK, ledger_conn=conn,
                     node_topics={'up': 'agrisense/up/{node_id}',
                                  'down': 'agrisense/down/{node_id}'})
        assert conn.execute(
            'SELECT count(*) FROM f03_command_ledger').fetchone()[0] == 0, \
            'the ledgers must be empty before issue_command for this to be creation'

        sc = LedgerScope(mode='simulation', environment=S.ENVIRONMENT,
                         tenant_id=S.TENANT, farm=S.FARM, plot=S.PLOT)
        sub = CommandSubmission(
            scope=sc, request_id='req-fresh-issue',
            device=DeviceIdentity(node_id=S.NODE, device_id='dev-1'),
            resource=ResourceIdentity(
                resource_type='pump', farm=S.FARM, plot=S.PLOT, window=None,
                resource_key=command_resource_key(resource_type='pump', farm=S.FARM,
                                                  plot=S.PLOT)),
            operation=OperationIdentity('op-fresh', 1), intent='pump_run',
            parameters={'authorized_runtime_s': round(150.0 / 105.0 * 60.0, 1)},
            expires_at_utc='2026-12-06T01:00:00Z',
            authorization=FixtureAuthorization(kind='simulation_fixture',
                                               reference='fixture-auth-fresh'))

        result = gw.issue_command(submission=sub)

        assert result.command is not None
        command_id = result.command.command_id
        # Created, exactly once.
        assert conn.execute('SELECT count(*) FROM f03_command_ledger').fetchone()[0] == 1
        import iot.f03_ledger as _ledger
        command = _ledger.get_command(conn, command_id)
        assert command.disposition == 'AUTHORIZED'
        # The issued bytes are durably bound and re-derivable.
        digest = connected.issued_wire_digest(conn, command_id)
        assert digest is not None and len(digest) == 64
        # The binding names the SESSION/CREDENTIAL the live authority holds, so the
        # frame describes what was recorded rather than what was asked.
        row = conn.execute(
            'SELECT wire_session_id, wire_credential_id, wire_issuer_node, '
            '       wire_authority_revision FROM f03_command_ledger '
            ' WHERE command_id=?', (command_id,)).fetchone()
        assert row[0] == 's1' and row[1] == 'cred-1' and row[2] == S.NODE, row
        # A valid outbox intent exists and is PENDING.
        pending = conn.execute(
            "SELECT count(*) FROM f03_command_outbox WHERE command_id=? "
            "AND state='PENDING'", (command_id,)).fetchone()[0]
        assert pending == 1
        # Repeating the identical submission creates NO duplicate and does not rebind.
        again = gw.issue_command(submission=sub)
        assert again.command.command_id == command_id
        assert conn.execute(
            'SELECT count(*) FROM f03_command_ledger').fetchone()[0] == 1
        assert connected.issued_wire_digest(conn, command_id) == digest


def test_issue_command_refuses_a_caller_supplied_frame(tmp_path):
    """A3: the caller may not supply the frame. That was the CP01 defect."""
    root = tmp_path / 'ledger2'; root.mkdir(mode=0o700)
    assignment = S.f03_assignment(root)
    with f03_schema.admit_owned(assignment) as conn:
        gw = Gateway(executor=None, environment=S.ENVIRONMENT,
                     transport=SimulationTransport(environment=S.ENVIRONMENT),
                     clock=S.DEFAULT_CLOCK, ledger_conn=conn)
        with pytest.raises(GatewayRefused) as exc:
            gw.issue_command(submission=object(), wire_frame={'content': {}})
        assert exc.value.refusal.reason == 'caller_supplied_wire_frame'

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
