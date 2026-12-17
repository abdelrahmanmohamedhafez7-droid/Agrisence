"""CP01 executable seam #2: F03 caller-authority admission + command ledger.

Encodes the accepted CP01/D06 split: F03 accepts only an already-resolved
``LedgerScope`` and an explicit isolated ``FixtureAuthorization``; it refuses
credential-shaped and unresolved-authority caller fields. The ledger records the
command with ``authorization_provenance='fixture'`` (CHECK-constrained).

Everything here is isolated synthetic verification. ``FixtureAuthorization`` is
explicitly NOT real pump/ventilation authority, and ``admit`` is explicitly not
an authentication boundary (see the accepted module docstrings).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

import iot.f03_ledger as ledger
import iot.f03_schema as schema
from iot.f03_authority import AdmissionRefused, admit
from iot.f03_contracts import (
    CommandSubmission,
    DeviceIdentity,
    FixtureAuthorization,
    LedgerScope,
    OperationIdentity,
    ResourceIdentity,
    command_resource_key,
)

#: Fixed instants for a deterministic isolated ledger. The accepted F03 clock
#: admission (``f03_clock.admit``) refuses a regressed clock; using one fixed
#: ``now`` and a later expiry keeps every submission non-expired.
NOW_UTC = '2026-12-14T00:00:00Z'
EXPIRES_UTC = '2026-12-14T02:00:00Z'

TENANT_ID = 'p5-tenant'
FARM = 'p5-farm'
PLOT = 'p5-plot'


def make_private_ledger_root() -> Path:
    """Create a private 0700 ledger directory under /tmp with a startup lock."""
    root = Path(tempfile.mkdtemp(prefix='p5-cp01-f03-'))
    os.chmod(root, 0o700)
    lock = root / '.f02-b1-startup.lock'
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    return root


def provision_f03_ledger(root: Path):
    """Provision the isolated F03 ledger at ``root`` and return its connection."""
    return schema.provision(root, installed_at_utc=NOW_UTC)


def resolved_scope() -> LedgerScope:
    """Return a fully-resolved simulation scope (no credentials resolved here)."""
    return LedgerScope(mode='simulation', environment='sim', tenant_id=TENANT_ID,
                       farm=FARM, plot=PLOT)


def fixture_authorization(reference: str = 'p5-fixture-auth-1') -> FixtureAuthorization:
    """Return the ONLY authorization kind available to CP02: an isolated fixture."""
    return FixtureAuthorization(kind='simulation_fixture', reference=reference)


def pump_resource(farm: str = FARM, plot: str = PLOT) -> ResourceIdentity:
    key = command_resource_key(resource_type='pump', farm=farm, plot=plot)
    return ResourceIdentity(resource_type='pump', farm=farm, plot=plot, window=None,
                            resource_key=key)


def pump_submission(*, request_id: str = 'p5-req-1',
                    runtime_s: int = 60,
                    operation_id: str = 'p5-op-1',
                    scope: LedgerScope | None = None,
                    device_node: str = 'p5-node',
                    device_id: str = 'p5-dev-1',
                    farm: str = FARM,
                    plot: str = PLOT) -> CommandSubmission:
    scope = scope or resolved_scope()
    return CommandSubmission(
        scope=scope,
        request_id=request_id,
        device=DeviceIdentity(node_id=device_node, device_id=device_id),
        resource=pump_resource(farm, plot),
        operation=OperationIdentity(operation_id, 1),
        intent='pump_run',
        parameters={'authorized_runtime_s': runtime_s},
        expires_at_utc=EXPIRES_UTC,
        authorization=fixture_authorization(),
    )


def ledger_digest(conn) -> str:
    """Digest of all F03 ledger rows/outbox/attempts to prove a denial mutated nothing."""
    tables = ('f03_command_ledger', 'f03_command_outbox', 'f03_dispatch_attempt',
              'f03_operation_inbox')
    captured = []
    for table in tables:
        rows = conn.execute(f'SELECT * FROM "{table}"').fetchall()
        captured.append((table, [list(r) for r in rows]))
    return hashlib.sha256(
        json.dumps(captured, default=str, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()


def run_positive() -> dict:
    """CP01-POSITIVE: a resolved scope + fixture authorization reaches the ledger."""
    root = make_private_ledger_root()
    try:
        conn = provision_f03_ledger(root)
        try:
            scope = resolved_scope()
            admission = admit(scope=scope, authorization=fixture_authorization())
            result = ledger.submit(conn, pump_submission(), now_utc=NOW_UTC)
            command = result.command
            provenance = conn.execute(
                "SELECT authorization_provenance, disposition FROM f03_command_ledger "
                "WHERE command_id=?", (command.command_id,)
            ).fetchone()
            outbox = conn.execute(
                'SELECT COUNT(*) FROM f03_command_outbox WHERE command_id=?',
                (command.command_id,),
            ).fetchone()[0]
            record = {
                'admitted_scope': list(admission.scope.key()),
                'admission_note': admission.note,
                'outcome': result.outcome,
                'disposition': command.disposition,
                'intent': command.intent,
                'resource_key': command.resource_key,
                'authorization_provenance': provenance[0],
                'outbox_intents': outbox,
                'ledger_rows': conn.execute(
                    'SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0],
            }
            if result.outcome != 'recorded':
                raise AssertionError(f'expected recorded, got {result.outcome}')
            if provenance[0] != 'fixture' or command.disposition != 'AUTHORIZED':
                raise AssertionError('fixture provenance / disposition mismatch')
            if outbox != 1:
                raise AssertionError('expected exactly one outbox intent')
            return record
        finally:
            conn.close()
    finally:
        shutil.rmtree(root, ignore_errors=True)


def run_denials() -> list[dict]:
    """CP01-DENIAL: disallowed/missing/malformed/mismatched authority is refused.

    Each case runs against a freshly provisioned ledger so the state-digest
    check isolates the effect of that single refusal. ``refused`` is true only
    when the expected refusal exception was raised; ``state_unchanged`` proves
    the refusal performed no ledger mutation.
    """
    scope = resolved_scope()
    results: list[dict] = []

    gate_cases = [
        ('credential_shaped_token',
         dict(scope=scope, authorization=fixture_authorization(), caller_fields=['token'])),
        ('credential_shaped_password',
         dict(scope=scope, authorization=fixture_authorization(), caller_fields=['password'])),
        ('unresolved_raw_tenant',
         dict(scope=scope, authorization=fixture_authorization(), caller_fields=['raw_tenant'])),
        ('malformed_scope_dict',
         dict(scope={'tenant': 't'}, authorization=fixture_authorization())),
        ('missing_authorization',
         dict(scope=scope, authorization=None)),
        ('wrong_authorization_type',
         dict(scope=scope, authorization=object())),
        ('unresolved_claim_field',
         dict(scope=scope, authorization=fixture_authorization(), caller_fields=['claim'])),
    ]
    for name, kwargs in gate_cases:
        root = make_private_ledger_root()
        try:
            conn = provision_f03_ledger(root)
            try:
                before = ledger_digest(conn)
                refused = False
                detail = ''
                try:
                    admit(**kwargs)
                except AdmissionRefused as exc:
                    refused = True
                    detail = str(exc)
                after = ledger_digest(conn)
                results.append({
                    'case': name,
                    'refused': refused,
                    'exception': 'AdmissionRefused' if refused else None,
                    'detail': detail[:200],
                    'state_unchanged': before == after,
                })
            finally:
                conn.close()
        finally:
            shutil.rmtree(root, ignore_errors=True)

    # LEDGER-level mismatch: a resource that does not belong to the resolved scope is
    # rejected at construction time (not constructible in the first place).
    root = make_private_ledger_root()
    try:
        conn = provision_f03_ledger(root)
        try:
            before = ledger_digest(conn)
            refused = False
            detail = ''
            try:
                pump_submission(request_id='p5-cross-req', plot='p5-other-plot')
            except Exception as exc:  # noqa: BLE001 - expected refusal class varies by type
                refused = True
                detail = f'{type(exc).__name__}: {exc}'
            after = ledger_digest(conn)
            results.append({
                'case': 'cross_scope_resource',
                'refused': refused,
                'exception': 'F03ScopeError' if refused else None,
                'detail': detail[:200],
                'state_unchanged': before == after,
            })
        finally:
            conn.close()
    finally:
        shutil.rmtree(root, ignore_errors=True)

    return results


__all__ = [
    'NOW_UTC', 'EXPIRES_UTC', 'AdmissionRefused', 'make_private_ledger_root',
    'provision_f03_ledger', 'resolved_scope', 'fixture_authorization',
    'pump_resource', 'pump_submission', 'ledger_digest', 'run_positive',
    'run_denials',
]
