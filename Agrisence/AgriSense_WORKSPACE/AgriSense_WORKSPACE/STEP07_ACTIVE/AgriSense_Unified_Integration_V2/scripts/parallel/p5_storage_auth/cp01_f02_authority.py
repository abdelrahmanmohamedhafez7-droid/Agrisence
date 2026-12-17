"""CP01 executable seam #1: F02 managed synthetic principal/session authority.

The accepted source resolves a synthetic device principal against durable
credential, node, tenant, deployment and binding state inside the session's
own write transaction (``Sessions._authority`` + ``validate_boundary`` +
``validate_replay``). This module exercises that exact seam, not a mock:

  * POSITIVE: the enrolled, active synthetic principal reaches ``start_boot``,
    ``authorize_session`` and ``replay_state`` and receives a bounded result.
  * DENIAL: an unknown principal, a wrong credential version, a foreign
    environment, a mismatched claimed node, a missing/forged administrator
    authorization, a non-principal context, or an unknown session are refused
    with no logical-state mutation.

Everything is bounded synthetic authority verification. No real credential,
password, token, human user or production identity store is involved.
"""
from __future__ import annotations

from scripts.parallel.p5_storage_auth import cp01_fixture as fixture
from scripts.parallel.p5_storage_auth.cp01_fixture import (
    BOOT_ID,
    ENVIRONMENT,
    NODE_ID,
    OTHER_NODE_ID,
    PRINCIPAL_REF,
    SESSION_ID,
    UNKNOWN_PRINCIPAL_REF,
    ManagedSimulation,
    ProvisioningError,
    Registry,
    Sessions,
    SyntheticAdministrator,
    SyntheticPrincipal,
)


def _prepare(root):
    """Open a managed lease and reconstruct the accepted registry/sessions."""
    lease = ManagedSimulation(root, environment=ENVIRONMENT)
    return lease


def _sessions(lease) -> Sessions:
    return Sessions(Registry(lease, administrator=SyntheticAdministrator()))


def run_positive() -> dict:
    """CP01-POSITIVE: the supported synthetic trusted context reaches the primitive."""
    sandbox = fixture.build_sandbox()
    root = sandbox['root']
    try:
        principal = fixture.synthetic_principal()
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            sessions = _sessions(lease)
            boot = sessions.start_boot(
                principal,
                BOOT_ID,
                SESSION_ID,
                authorization=SyntheticAdministrator(),
            )
            authority = sessions.authorize_session(principal, SESSION_ID)
            replay = sessions.replay_state(principal, BOOT_ID)
            audit_actions = [
                row[0] for row in lease._conn.execute(
                    'SELECT action FROM iot_registry_audit ORDER BY rowid'
                ).fetchall()
            ]
            audit_actor = lease._conn.execute(
                "SELECT actor_ref FROM iot_registry_audit WHERE action='boot_started'"
            ).fetchone()
            record = {
                'boot': boot,
                'authority': {
                    'node_id': authority.node_id,
                    'boot_id': authority.boot_id,
                    'session_id': authority.session_id,
                    'credential_version': authority.credential_version,
                    'binding_revision': authority.binding_revision,
                    'replay_telemetry': authority.replay.telemetry,
                    'replay_heartbeat': authority.replay.heartbeat,
                },
                'replay': {
                    'node_id': replay.node_id,
                    'boot_id': replay.boot_id,
                    'telemetry': replay.telemetry,
                    'heartbeat': replay.heartbeat,
                },
                'audit_actions': audit_actions,
                'audit_actor': audit_actor[0] if audit_actor else None,
            }
        _verify_positive(record)
        return record
    finally:
        fixture.dispose_sandbox(root)


def _verify_positive(record: dict) -> None:
    if record['boot'].get('node_id') != NODE_ID:
        raise AssertionError('boot did not resolve to the enrolled node')
    if record['boot'].get('new_session') != SESSION_ID:
        raise AssertionError('boot did not create the requested session')
    if record['boot'].get('authorized_by') != 'simulation-harness-admin':
        raise AssertionError('boot authorization was not the synthetic administrator')
    authority = record['authority']
    if authority['node_id'] != NODE_ID or authority['session_id'] != SESSION_ID:
        raise AssertionError('session authority did not resolve to the fixture session')
    if authority['credential_version'] != 1 or authority['binding_revision'] != 1:
        raise AssertionError('credential/binding revision mismatch')
    if authority['replay_telemetry'] is not None or authority['replay_heartbeat'] is not None:
        raise AssertionError('a fresh boot must have no accepted sequences yet')
    if record['replay']['node_id'] != NODE_ID or record['replay']['boot_id'] != BOOT_ID:
        raise AssertionError('replay state is not bound to the boot')
    if 'boot_started' not in record['audit_actions']:
        raise AssertionError('boot_started audit row missing')
    if record['audit_actor'] != 'synthetic-principal:' + PRINCIPAL_REF:
        raise AssertionError('audit actor is not the synthetic principal reference')


# --------------------------------------------------------------------------- #
# Denial cases
# --------------------------------------------------------------------------- #

DENIAL_CASE_NAMES = (
    'unknown_principal',
    'wrong_credential_version',
    'wrong_environment',
    'claimed_node_mismatch',
    'missing_administrator_authorization',
    'wrong_authorization_type',
    'forged_administrator_actor',
    'unknown_session',
    'non_principal_context',
)


def run_denial(name: str) -> dict:
    """Run one denial case against a fresh sandbox; report refusal + mutation."""
    if name not in DENIAL_CASE_NAMES:
        raise ValueError(f'unknown denial case {name!r}')
    sandbox = fixture.build_sandbox()
    root = sandbox['root']
    try:
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            sessions = _sessions(lease)
            conn = lease._conn
            refused = False
            exception = None
            detail = ''
            state_unchanged = True

            if name == 'unknown_principal':
                bad = fixture.synthetic_principal(UNKNOWN_PRINCIPAL_REF)
                before = fixture.logical_state_digest(conn)['digest']
                refused, exception, detail = _expect_refusal(
                    lambda: sessions.start_boot(
                        bad, BOOT_ID, SESSION_ID,
                        authorization=SyntheticAdministrator()))
                state_unchanged = fixture.logical_state_digest(conn)['digest'] == before
            elif name == 'wrong_credential_version':
                bad = fixture.synthetic_principal(credential_version=2)
                before = fixture.logical_state_digest(conn)['digest']
                refused, exception, detail = _expect_refusal(
                    lambda: sessions.start_boot(
                        bad, BOOT_ID, SESSION_ID,
                        authorization=SyntheticAdministrator()))
                state_unchanged = fixture.logical_state_digest(conn)['digest'] == before
            elif name == 'wrong_environment':
                bad = fixture.synthetic_principal(environment='other')
                before = fixture.logical_state_digest(conn)['digest']
                refused, exception, detail = _expect_refusal(
                    lambda: sessions.start_boot(
                        bad, BOOT_ID, SESSION_ID,
                        authorization=SyntheticAdministrator()))
                state_unchanged = fixture.logical_state_digest(conn)['digest'] == before
            elif name == 'claimed_node_mismatch':
                principal = fixture.synthetic_principal()
                before = fixture.logical_state_digest(conn)['digest']
                refused, exception, detail = _expect_refusal(
                    lambda: sessions.start_boot(
                        principal, BOOT_ID, SESSION_ID,
                        authorization=SyntheticAdministrator(),
                        claimed_node=OTHER_NODE_ID))
                state_unchanged = fixture.logical_state_digest(conn)['digest'] == before
            elif name == 'missing_administrator_authorization':
                principal = fixture.synthetic_principal()
                before = fixture.logical_state_digest(conn)['digest']
                refused, exception, detail = _expect_refusal(
                    lambda: sessions.start_boot(
                        principal, BOOT_ID, SESSION_ID, authorization=None))
                state_unchanged = fixture.logical_state_digest(conn)['digest'] == before
            elif name == 'wrong_authorization_type':
                principal = fixture.synthetic_principal()
                before = fixture.logical_state_digest(conn)['digest']
                refused, exception, detail = _expect_refusal(
                    lambda: sessions.start_boot(
                        principal, BOOT_ID, SESSION_ID, authorization=object()))
                state_unchanged = fixture.logical_state_digest(conn)['digest'] == before
            elif name == 'forged_administrator_actor':
                before = fixture.logical_state_digest(conn)['digest']
                refused, exception, detail = _expect_refusal(
                    lambda: SyntheticAdministrator(actor_ref='forged-admin'))
                state_unchanged = fixture.logical_state_digest(conn)['digest'] == before
            elif name == 'unknown_session':
                principal = fixture.synthetic_principal()
                sessions.start_boot(principal, BOOT_ID, SESSION_ID,
                                    authorization=SyntheticAdministrator())
                before = fixture.logical_state_digest(conn)['digest']
                refused, exception, detail = _expect_refusal(
                    lambda: sessions.authorize_session(principal, 'p5-session-unknown'))
                state_unchanged = fixture.logical_state_digest(conn)['digest'] == before
            elif name == 'non_principal_context':
                principal = fixture.synthetic_principal()
                sessions.start_boot(principal, BOOT_ID, SESSION_ID,
                                    authorization=SyntheticAdministrator())
                before = fixture.logical_state_digest(conn)['digest']
                refused, exception, detail = _expect_refusal(
                    lambda: sessions.authorize_session('p5-principal', SESSION_ID))
                state_unchanged = fixture.logical_state_digest(conn)['digest'] == before

            return {
                'case': name,
                'refused': refused,
                'exception': exception,
                'detail': detail[:200],
                'state_unchanged': state_unchanged,
            }
    finally:
        fixture.dispose_sandbox(root)


def _expect_refusal(callable_):
    """Invoke ``callable_`` and report whether it was refused (raised)."""
    try:
        callable_()
    except Exception as exc:  # noqa: BLE001 - any refusal exception is the signal
        return True, type(exc).__name__, str(exc)
    return False, None, 'operation was NOT refused'


def run_denials() -> list[dict]:
    """Run every F02 denial case and return their structured results."""
    return [run_denial(name) for name in DENIAL_CASE_NAMES]


# --------------------------------------------------------------------------- #
# Bounded revocation observation (existing primitive; NOT a P5-T05 claim)
# --------------------------------------------------------------------------- #

def run_revocation_bounded() -> dict:
    """Observe existing credential revocation + session invalidation + restart.

    This is a bounded observation of the accepted F02 primitive: revoking the
    active credential atomically invalidates the active session with an audit
    row, and the refusal persists across a clean lease close/reopen. It is NOT a
    claim that P5-T05 (revocation during operation and after restart across the
    whole system) is satisfied.
    """
    sandbox = fixture.build_sandbox()
    root = sandbox['root']
    try:
        principal = fixture.synthetic_principal()
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            registry = Registry(lease, administrator=SyntheticAdministrator())
            sessions = Sessions(registry)
            sessions.start_boot(principal, BOOT_ID, SESSION_ID,
                                authorization=SyntheticAdministrator())
            registry.transition_credential(NODE_ID, 1, 'revoked')
            session_state = lease._conn.execute(
                "SELECT state FROM iot_session WHERE session_id=?", (SESSION_ID,)
            ).fetchone()[0]
            invalidated_audits = lease._conn.execute(
                "SELECT COUNT(*) FROM iot_registry_audit "
                "WHERE action='authority_session_invalidated'"
            ).fetchone()[0]
            refused_authorize, exc_authorize, _ = _expect_refusal(
                lambda: sessions.authorize_session(principal, SESSION_ID))

        # Clean lease close/reopen: the refusal must survive a restart.
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            sessions = _sessions(lease)
            refused_reconnect, exc_reconnect, _ = _expect_refusal(
                lambda: sessions.reconnect(principal, BOOT_ID, 'p5-session-2'))
            refused_authorize_after_restart, exc_after, _ = _expect_refusal(
                lambda: sessions.authorize_session(principal, SESSION_ID))

        record = {
            'session_state_after_revocation': session_state,
            'invalidation_audit_rows': invalidated_audits,
            'refused_authorize_before_restart': refused_authorize,
            'exception_authorize_before_restart': exc_authorize,
            'refused_reconnect_after_restart': refused_reconnect,
            'exception_reconnect_after_restart': exc_reconnect,
            'refused_authorize_after_restart': refused_authorize_after_restart,
            'exception_authorize_after_restart': exc_after,
        }
        if session_state != 'revoked':
            raise AssertionError('revocation did not invalidate the active session')
        if invalidated_audits != 1:
            raise AssertionError('expected exactly one invalidation audit row')
        if not refused_authorize or not refused_reconnect or not refused_authorize_after_restart:
            raise AssertionError('a revoked credential was still accepted')
        return record
    finally:
        fixture.dispose_sandbox(root)


__all__ = [
    'DENIAL_CASE_NAMES', 'run_positive', 'run_denial', 'run_denials',
    'run_revocation_bounded',
]
