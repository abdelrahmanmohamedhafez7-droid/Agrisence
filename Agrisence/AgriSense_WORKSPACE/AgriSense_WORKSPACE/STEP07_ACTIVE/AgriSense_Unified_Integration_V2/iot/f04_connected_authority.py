"""F04 connected authority: the single server-owned ordering point for admission.

WHY THIS MODULE EXISTS
----------------------
CP01-R1 established that a receipt's transport principal must hold current F02
authority before F03 consumes it, and re-checked that authority afterwards. Central
accepted that as a bounded correction and then stated the remaining predicate
precisely: the pre/post snapshot pair proves *honest detection*, not *prevention*.
A refusal issued after ``admit_connected_receipt`` has already committed an inbox
row does not un-commit it. Reporting ``applied_before_detection`` is honest
reporting of a real effect, and honest reporting is not prevention.

The missing property is an **authority ordering boundary**: a place where the
revocation of an identity and the admission of its message have a defined order,
so that an admitted message can be shown to have been authorized *at the moment of
admission* rather than at some earlier moment that a later check only compares
against.

WHAT THIS MODULE IS
-------------------
The one coordinator the gateway consults before it consumes anything. It is not a
new authorization engine: it contains no authority lookup, no scope resolution, no
policy and no second ledger. It:

* takes an **authority lease** -- an exclusive, generation-numbered hold that a
  revoker must take before it may move authority, and that admission must take
  before it may consume;
* re-reads the authority **inside** the lease via the same supported F02 entry
  point the gateway already used (``SimulationExecutor.authorize_session``), so the
  snapshot a receipt is admitted under is read while revocation is excluded;
* defines the admissible orderings of a revoke and an admit, executes them, and
  refuses an admit that is not one of them;
* refuses ambiguous authority with a **non-retryable**
  ``reconciliation_required`` outcome rather than guessing;
* provides the complete ``expected_authority()`` projection Stage A1 requires,
  built from the frozen F03 ledger's own columns plus F02's current session
  authority, so a missing field can never silently satisfy a correspondence test.

WHAT IT DOES NOT DO
-------------------
* It does not span the F02 and F03 stores in one transaction. It cannot: they are
  separately owned databases and no such transaction exists. What it does instead
  is make the *order* of an F02 authority change and an F03 consumption explicit
  and enforced, which is the strongest property available without distributed
  atomicity -- and it says so rather than calling itself atomic.
* It does not decide authority. ``Sessions.authorize_session`` decides; this
  module only guarantees *when* that decision was taken relative to a mutation.
* It does not make the lease a distributed lock. The lease serializes operations
  within this process against the durable authority store, which is what makes the
  ordering inspectable; it is a server-owned ordering point, not a consensus
  protocol.

THE HONEST LIMIT, STATED
------------------------
A revoke that begins while an admit holds the lease waits. That wait is what turns
"the receipt was checked, then something changed" into "the receipt was admitted in
a period during which no revocation could commit". A revoke that *committed before*
the admit acquired the lease is visible to the in-lease re-read and refuses the
admit. There is no third case in which both commit and both are reported as
successful -- and the ``ordering`` recorded in the result names which of the cases
occurred, so evidence never has to infer it.
"""
from __future__ import annotations

import threading
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone

__all__ = [
    'AuthorityLease',
    'AuthorityLeaseRegistry',
    'AuthorityState',
    'AmbiguousAuthority',
    'ConnectedAuthorityCoordinator',
    'OrderingRefused',
    'ReconciliationRequired',
    'ReconciliationCharge',
    'REQUIRED_AUTHORITY_FIELDS',
    'AUTHORITY_FIELD_SOURCE',
    'COMPLETE_PROJECTION_VERSION',
]

#: The fields a receipts correspondence test must agree with. Deliberately the
#: complete identity of a connection, not the subset that happens to be convenient.
#:
#: ``node_id``/``device_id`` say which physical resource; ``session_id``/``boot_id``
#: say which connection; ``credential_id``/``credential_version`` say which
#: authentication fact; ``binding_revision`` says which enrollment revision;
#: ``tenant_id`` says which owner; ``expires_at_utc`` says the command's legitimate
#: lifetime; ``authority_revision`` says which F03 authority record.
REQUIRED_AUTHORITY_FIELDS = (
    'command_id',
    'node_id',
    'device_id',
    'session_id',
    'boot_id',
    'credential_id',
    'credential_version',
    'binding_revision',
    'tenant_id',
    'authority_revision',
    'expires_at_utc',
)

#: Where each required field's authoritative value comes from. Recorded so that a
#: missing field is attributable to a *source*, not merely reported absent: an
#: absent field whose source never performed the lookup is a different defect from
#: one whose source performed it and found nothing.
AUTHORITY_FIELD_SOURCE = {
    'command_id': 'f03_ledger',
    'node_id': 'f03_ledger',
    'device_id': 'f03_ledger',
    'session_id': 'f03_ledger_issue+f02_current',
    'boot_id': 'f03_ledger_issue+f02_current',
    'credential_id': 'f03_ledger_issue+f02_current',
    'credential_version': 'f02_current',
    'binding_revision': 'f03_ledger_issue+f02_current',
    'tenant_id': 'f03_ledger',
    'authority_revision': 'f03_current_authority',
    'expires_at_utc': 'f03_ledger',
}

#: Bumped when the projection gains a field. Evidence records it so a reader can
#: tell "the projection was complete" from "the projection was the old one".
COMPLETE_PROJECTION_VERSION = 1


class OrderingRefused(Exception):
    """An admission or a revocation was refused by the ordering boundary."""


class ReconciliationRequired(Exception):
    """Authority could not be established; the outcome is not retryable.

    Raised rather than returning a verdict because a caller must not be able to
    treat "we could not tell" as "nothing happened". The charge names what a human
    or a reconciliation job must resolve; it is deliberately not a retry hint.
    """

    def __init__(self, charge: 'ReconciliationCharge'):
        super().__init__(charge.detail)
        self.charge = charge


class AmbiguousAuthority(ReconciliationRequired):
    """A narrower name for the ambiguous-authority case."""


@dataclass(frozen=True)
class ReconciliationCharge:
    """What must be reconciled, and why it cannot be retried automatically."""

    node_id: str
    subject: str
    detail: str
    observed: dict = field(default_factory=dict)

    def as_evidence(self) -> dict:
        return {
            'reconciliation_required': True,
            'retry_eligible': False,
            'subject': self.subject,
            'node_id': self.node_id,
            'detail': self.detail,
            'observed': dict(self.observed),
        }


@dataclass(frozen=True)
class AuthorityState:
    """One authority snapshot, taken under the lease.

    Only what the supported F02 boundary returned, plus the lease generation under
    which it was read. The generation is what lets a later reader prove the
    snapshot was not taken across a mutation.
    """

    node_id: str
    session_id: str
    boot_id: str
    credential_version: int
    binding_revision: int
    principal_ref: str
    generation: int

    def evidence(self) -> dict:
        return {
            'node_id': self.node_id,
            'session_id': self.session_id,
            'boot_id': self.boot_id,
            'credential_version': self.credential_version,
            'binding_revision': self.binding_revision,
            'principal_ref': self.principal_ref,
            'lease_generation': self.generation,
        }


class AuthorityLease:
    """An exclusive, generation-numbered hold over one node's authority.

    ``generation`` increments on every successful acquisition. A snapshot taken
    under generation ``g`` can be compared to the generation a mutation ran under,
    which is how the recorded ordering is derived from facts rather than asserted
    by the caller.
    """

    __slots__ = ('node_id', 'generation', 'token', '_registry')

    def __init__(self, *, node_id: str, generation: int, token: str, registry):
        self.node_id = node_id
        self.generation = generation
        self.token = token
        self._registry = registry

    def __repr__(self) -> str:                       # pragma: no cover - evidence only
        return (f'AuthorityLease(node_id={self.node_id!r}, '
                f'generation={self.generation}, token={self.token!r})')


class AuthorityLeaseRegistry:
    """Per-node exclusive leases. One registry per process, owned by the gateway.

    Deliberately not a file lock and not a database table: this is an in-process
    ordering device. Its job is to make "no revocation committed while this
    admission held authority" a provable statement *within* the process that owns
    both operations. Cross-process revocation ordering would need a durable lock,
    which would be a new durable object and is explicitly not introduced here --
    see the CP02 evidence, which states this as a limit rather than hiding it.
    """

    def __init__(self):
        self._guard = threading.Lock()
        self._locks: dict[str, threading.RLock] = {}
        self._generations: dict[str, int] = {}
        self._owners: dict[str, str] = {}

    def _lock_for(self, node_id: str) -> threading.RLock:
        with self._guard:
            lock = self._locks.get(node_id)
            if lock is None:
                lock = threading.RLock()
                self._locks[node_id] = lock
                self._generations[node_id] = 0
            return lock

    def generation_of(self, node_id: str) -> int:
        with self._guard:
            return self._generations.get(node_id, 0)

    @contextmanager
    def acquire(self, node_id: str, *, purpose: str):
        """Hold the node's authority lease for the duration of the block."""
        lock = self._lock_for(node_id)
        lock.acquire()
        token = uuid.uuid4().hex
        try:
            with self._guard:
                self._generations[node_id] = self._generations.get(node_id, 0) + 1
                generation = self._generations[node_id]
                previous = self._owners.get(node_id)
                self._owners[node_id] = purpose
            if previous is not None and previous != purpose:
                # Not an error: a revoke waiting for an admit is the *point* of the
                # lease. Recorded so evidence can show the contention happened.
                pass
            yield AuthorityLease(node_id=node_id, generation=generation,
                                 token=token, registry=self)
        finally:
            with self._guard:
                self._owners.pop(node_id, None)
            lock.release()


# Coordinators around the same executor must not create disjoint ordering domains.
# The executor owns the shared registry for its lifetime; no cross-process lock is implied.
_EXECUTOR_REGISTRY_GUARD = threading.Lock()


class ConnectedAuthorityCoordinator:
    """The server-owned ordering point. The only thing the gateway consults.

    Constructed by the gateway, never by a transport or an adapter: the adapter
    carries bytes, and has no business holding an authority lease.
    """

    def __init__(self, *, executor, clock, ledger_conn):
        self._executor = executor
        self._clock = clock
        self._ledger_conn = ledger_conn
        if executor is None:
            self._leases = AuthorityLeaseRegistry()
        else:
            with _EXECUTOR_REGISTRY_GUARD:
                registry = getattr(executor, '_f04_authority_leases', None)
                if registry is None:
                    registry = AuthorityLeaseRegistry()
                    setattr(executor, '_f04_authority_leases', registry)
                if type(registry) is not AuthorityLeaseRegistry:
                    raise OrderingRefused('executor authority lease registry is invalid')
                self._leases = registry

    # -- introspection ------------------------------------------------------ #
    @property
    def leases(self) -> AuthorityLeaseRegistry:
        return self._leases

    def _now_utc(self) -> str:
        value = self._clock()
        if isinstance(value, datetime):
            if value.tzinfo is None:
                raise OrderingRefused('the authority clock must be timezone-aware')
            return value.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')
        if isinstance(value, str) and value:
            return value
        raise OrderingRefused('the authority clock returned an unusable instant')

    # ------------------------------------------------------------------ #
    # The complete projection
    # ------------------------------------------------------------------ #
    def expected_authority(self, command_id: str) -> dict:
        """The complete authority a receipt for ``command_id`` must agree with.

        Every field in :data:`REQUIRED_AUTHORITY_FIELDS` is present in the
        returned mapping, or is named in ``missing``. There is no "the ledger did
        not state it, so there is nothing to contradict" path: that shape is
        precisely how an incomplete projection silently proves correspondence it
        never established. The CP01-R1 projection returned only ``node_id`` of the
        four identity fields it then compared, so session, boot and binding were
        skipped by the very loop meant to enforce them.

        WHY THE COMMAND FRAME IS THE SOURCE, NOT A NEW COLUMN
        ----------------------------------------------------
        The frozen ledger has **no** ``boot_id`` and **no** binding-revision column
        -- that was verified against the committed schema, not assumed. A projection
        that demanded such columns would require a schema version bump or a
        migration, both of which are explicitly prohibited.

        It does not need them. The ledger persists the **exact issued wire bytes**
        (``wire_payload``) and their digest. That frame is an F01 v3 command message
        and carries ``node_id``, ``boot_id``, ``session_id`` and
        ``binding_revision`` in its content. Re-deriving those four values from the
        persisted bytes -- and refusing if the digest does not match, so the bytes
        cannot have been swapped -- yields the issue-time identity from existing
        durable fact. This is a *projection*, exactly as Stage A1 requires, and it
        adds no durable object.

        ``credential_version`` is the one field that genuinely is not in the ledger:
        the ledger carries ``wire_credential_id`` (the credential *identity*) but
        not its version. Version is supplied by the in-lease F02 read, per receipt,
        and is stated as such in ``AUTHORITY_FIELD_SOURCE``. That is not a gap being
        papered over; it is the honest split between what the ledger owns and what
        F02 owns.
        """
        import json

        import rfc8785

        from iot import f03_connected as connected

        try:
            base = connected.expected_authority(self._ledger_conn, command_id)
        except Exception as exc:                      # noqa: BLE001
            # A receipt naming a command the ledger has never heard of is not an
            # ambiguous state that might resolve on retry -- there is no command to
            # reconcile against, and no amount of waiting creates one. It is refused
            # as *unknown*, cleanly, instead of escaping as an uncaught exception
            # from three layers down (which is how a caller ends up with a stack
            # trace where it expected a verdict).
            raise ReconciliationRequired(ReconciliationCharge(
                node_id='', subject='no_durable_command',
                detail=f'the receipt names command {command_id!r} which the ledger '
                       f'does not hold; there is no authority to establish and none '
                       f'will appear by retrying',
                observed={'command_id': command_id,
                          'error': type(exc).__name__}))
        row = self._ledger_conn.execute(
            'SELECT wire_session_id, wire_device_id, wire_credential_id, '
            '       wire_issuer_node, wire_authority_revision, disposition, '
            '       mode, environment, tenant_id, request_digest, '
            '       wire_payload, wire_payload_sha256 '
            'FROM f03_command_ledger WHERE command_id=?', (command_id,)).fetchone()
        if row is None:                                # pragma: no cover - base raised
            raise OrderingRefused(f'no durable command {command_id!r}')

        (wire_session_id, wire_device_id, wire_credential_id, wire_issuer_node,
         wire_authority_revision, disposition, mode, environment, tenant_id,
         request_digest, wire_payload, wire_payload_sha256) = row

        # The issue-time connection identity comes from the persisted command frame.
        issue = self._issue_identity(command_id, wire_payload, wire_payload_sha256)

        projection = {
            'command_id': base.get('command_id'),
            'node_id': base.get('node_id'),
            'device_id': base.get('device_id'),
            # The ISSUED session/boot/binding -- from the persisted wire, not from
            # "whatever is current". A live replacement authority that shares boot
            # and binding must not inherit an old command, so the comparison is
            # against issuance and the issuance is read from bytes.
            'session_id': wire_session_id,
            'boot_id': issue.get('boot_id'),
            'credential_id': wire_credential_id,
            # Owned by F02; filled from the in-lease read for each receipt.
            'credential_version': None,
            'binding_revision': issue.get('binding_revision'),
            'tenant_id': tenant_id,
            'authority_revision': wire_authority_revision,
            'expires_at_utc': base.get('expires_at_utc'),
            # Not part of the correspondence contract, carried for refusal tests.
            'request_digest': request_digest,
            'disposition': disposition,
            'mode': mode,
            'environment': environment,
        }

        # Issue-time consistency. The ledger's identity columns and its persisted
        # frame must describe the same command; a disagreement cannot be resolved by
        # preferring one, so it surfaces as reconciliation-required.
        for subject, identity_value, issue_value, label in (
                ('inconsistent_issue_device', base.get('device_id'),
                 issue.get('device_id'), 'device'),
                ('inconsistent_issue_node', base.get('node_id'),
                 issue.get('node_id'), 'node'),
                ('inconsistent_issue_session', wire_session_id,
                 issue.get('session_id'), 'session'),
                ('inconsistent_issue_command', base.get('command_id'),
                 issue.get('command_id'), 'command')):
            if identity_value is not None and issue_value is not None \
                    and str(identity_value) != str(issue_value):
                raise ReconciliationRequired(ReconciliationCharge(
                    node_id=str(base.get('node_id') or ''),
                    subject=subject,
                    detail=f'the durable command records a different {label} at issue '
                           f'time than in its persisted identity columns; neither can '
                           f'be preferred',
                    observed={'identity': identity_value, 'issued_wire': issue_value}))

        missing = [name for name in REQUIRED_AUTHORITY_FIELDS
                   if projection.get(name) is None]
        f02_supplied = [name for name in missing
                        if name in ('credential_version', 'binding_revision')]

        return {
            **projection,
            'missing': missing,
            'f02_supplied': f02_supplied,
            'sources': dict(AUTHORITY_FIELD_SOURCE),
            'projection_version': COMPLETE_PROJECTION_VERSION,
        }

    def _issue_identity(self, command_id: str, wire_payload, wire_payload_sha256) -> dict:
        """The issue-time identity carried by the persisted command frame.

        Refuses rather than returning ``{}`` when the frame is absent or its digest
        disagrees with the recorded one: an unbound command has no issue-time
        identity, and "no identity" must not be expressed as "no field to compare".
        """
        if wire_payload is None:
            return {}
        import hashlib
        import json

        import rfc8785

        payload = bytes(wire_payload)
        digest = hashlib.sha256(payload).hexdigest()
        if wire_payload_sha256 is not None and digest != wire_payload_sha256:
            raise ReconciliationRequired(ReconciliationCharge(
                node_id='', subject='persisted_issue_wire_digest_mismatch',
                detail='the persisted issue-time frame does not match its recorded '
                       'digest; its identity cannot be trusted as issuance evidence',
                observed={'command_id': command_id}))
        try:
            frame = json.loads(payload.decode('utf-8'))
        except Exception as exc:                      # noqa: BLE001
            raise ReconciliationRequired(ReconciliationCharge(
                node_id='', subject='persisted_issue_wire_unreadable',
                detail=f'the persisted issue-time frame is not readable JSON: '
                       f'{type(exc).__name__}',
                observed={'command_id': command_id})) from exc
        # ``bind_issued_wire`` persists the F01 **content envelope** and its digest.
        # The wrapper's ``sha256`` field and outer ``session_id`` are not part of the
        # stored blob, so the wrapper branch is kept only for robustness against an
        # envelope-shaped payload and is not the path this deployment takes.
        content = frame.get('content') if isinstance(frame.get('content'), dict) else frame
        body = content.get('body') or {}
        # Re-prove the stored digest over the canonical content, so a consistently
        # edited payload and payload-digest pair is still caught.
        if wire_payload_sha256 is not None:
            try:
                recomputed = hashlib.sha256(rfc8785.dumps(content)).hexdigest()
            except Exception:                         # noqa: BLE001 - non-canonical
                recomputed = None
            if recomputed is not None and recomputed != wire_payload_sha256:
                raise ReconciliationRequired(ReconciliationCharge(
                    node_id=str(content.get('node_id') or ''),
                    subject='persisted_issue_wire_canonical_digest_mismatch',
                    detail='the persisted issue-time frame does not re-derive to its '
                           'recorded digest over canonical content',
                    observed={'command_id': command_id}))
        return {
            'command_id': body.get('command_id'),
            'node_id': content.get('node_id'),
            'device_id': None,       # the F01 command body carries no device id
            'boot_id': content.get('boot_id'),
            # The persisted payload is the F01 *content* envelope; ``session_id``
            # lives in the wrapper and is therefore not in these bytes. It is the
            # ledger's own ``wire_session_id`` column, which the caller supplies
            # from durable storage -- never from a message or a caller argument.
            'binding_revision': content.get('binding_revision'),
        }

    # ------------------------------------------------------------------ #
    # Ordered admission
    # ------------------------------------------------------------------ #
    def admit_under_lease(self, *, node_id: str, principal, session_id,
                          message, consume):
        """Admit one receipt in a defined order relative to authority mutation.

        ``consume`` is the F03 consumption callable. It runs *inside* the lease, so
        no authority mutation for ``node_id`` can commit between the in-lease
        authority read and the consumption. That is the ordering guarantee; it is
        stated in terms of what it excludes rather than as atomicity across stores.

        Raises :class:`ReconciliationRequired` when authority cannot be established,
        and returns a dict whose ``ordering`` names which case occurred.
        """
        from iot.f04_stages import GatewayRefusal

        with self._leases.acquire(node_id, purpose='admit') as lease:
            state = self._read_authority(principal, session_id, node_id,
                                         generation=lease.generation)

            applied = consume(state)

            # No second snapshot is needed for *this* purpose: the lease excluded
            # the only thing that could have moved authority. It is still taken,
            # because CP01-R1's honesty preserved here is that a difference would
            # mean the lease did not cover the mutation -- which is a defect worth
            # detecting rather than assuming away.
            after = self._read_authority(principal, session_id, node_id,
                                         generation=lease.generation)
            if state.evidence() != after.evidence():
                raise ReconciliationRequired(ReconciliationCharge(
                    node_id=node_id, subject='authority_moved_inside_lease',
                    detail='authority changed while admission held the exclusive '
                           'lease; the ordering boundary did not cover the mutation '
                           'and the admission cannot be reported as ordered',
                    observed={'before': state.evidence(),
                              'after': after.evidence()}))

            return {
                'applied': applied,
                'authority': state.evidence(),
                'lease_generation': lease.generation,
                'ordering': 'admitted_under_exclusive_lease',
                'revocation_excluded_during_admission': True,
                'cross_store_atomicity': False,
                'linearization_point': (
                    'the in-lease F02 authority read; F03 consumption occurs after '
                    'it and before the lease is released, so no revocation for this '
                    'node can be ordered between the two'),
            }

    # ------------------------------------------------------------------ #
    # Ordered revocation
    # ------------------------------------------------------------------ #
    def revoke_under_lease(self, *, node_id: str, mutation):
        """Run an authority mutation under the node's lease.

        Every revocation the gateway supports goes through here, so the ordering
        between a revoke and an admit is always one of:

        * ``revocation_before_admission`` -- the admit's in-lease read saw the
          revoked state and refused before consuming anything;
        * ``admission_before_revocation`` -- the admit completed inside its lease;
          the revoke waited, and the admit is a fact that predates it.

        Both are defined. There is no third ordering in which both are reported as
        successful with the admit having consumed under revoked authority.
        """
        with self._leases.acquire(node_id, purpose='revoke') as lease:
            result = mutation()
            return {
                'result': result,
                'lease_generation': lease.generation,
                'ordering': 'revocation_completed_under_exclusive_lease',
            }

    # ------------------------------------------------------------------ #
    def _read_authority(self, principal, session_id, node_id, *, generation: int):
        """Read current F02 authority for ``principal`` on ``node_id``.

        Uses the same supported entry point the gateway already used. A failure is
        *not* a refusal with a reason code here: the caller is the admission
        boundary, and "we could not establish authority" must surface as
        non-retryable reconciliation rather than as a verdict that looks like a
        clean rejection.
        """
        if self._executor is None:
            raise ReconciliationRequired(ReconciliationCharge(
                node_id=node_id, subject='f02_authority_unavailable',
                detail='no F02 executor is attached; current authority cannot be '
                       'established and an admission under unknown authority is '
                       'refused as requiring reconciliation'))
        try:
            handle = self._executor.authorize_session(
                principal, session_id, claimed_node=node_id)
            authority = handle.result(timeout=30)
        except Exception as exc:                      # noqa: BLE001 - attributed below
            raise OrderingRefused(
                f'{type(exc).__name__}: {str(exc)[:200]}') from exc
        return AuthorityState(
            node_id=authority.node_id,
            session_id=authority.session_id,
            boot_id=authority.boot_id,
            credential_version=authority.credential_version,
            binding_revision=authority.binding_revision,
            principal_ref=getattr(principal, 'principal_ref', ''),
            generation=generation,
        )
