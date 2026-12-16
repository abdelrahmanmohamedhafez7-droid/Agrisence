"""F03 command ledger — contracts, identity and typed values (CP02, isolated).

This module is the *vocabulary* of the ledger and nothing else: no storage, no
transaction, no policy. Splitting it out is not architectural decoration — the identity
rules below are the ones F03 CP01/D02 identified as the defect to exclude (the collapse
of device == resource == command == operation == ack == result), and they are easier to
hold in one reviewed place than to rediscover in five.

Scope boundaries, stated once here and enforced elsewhere:

  * simulation only. ``SIMULATION_MODE`` is the only mode this module will name.
  * the accepted resource keys are *derived*, never retyped. ``command_resource_key``
    delegates to ``services.pump_simulation.resource_key`` and
    ``services.vent_contracts.vent_resource_key``. Those functions are the authority for
    what a resource identity means, including their collision-safe JSON encoding.
  * no legacy windowless default. A vent command must name ``"a"`` or ``"b"``. The
    window-less ``vent_v1:[farm,plot]`` key is the pre-dual-window *legacy lane*, not a
    window, and defaulting to it would move the wrong actuator.
  * a fixture authorization is explicitly not evidence of real authority. The types
    below carry ``fixture`` provenance and a public caller path cannot mint one; see
    ``f03_ledger.CallerAuthority``.

Wire fields are derived from the accepted F01 contracts (``iot.f01_contracts``) rather
than invented: ``Command`` supplies command_id/operation_id/operation_version/resource/
intent/expires_at, ``CommandAck`` supplies command_id/command_sha256/status, and
``CommandResult``/``CommandResultV3`` supply the result correlation fields. F03 adds
only what has no F01 home: the stable *request* identity, the ledger's own delivery
states, and provenance.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from dataclasses import dataclass, field

# --------------------------------------------------------------------------- #
# Fixed vocabulary
# --------------------------------------------------------------------------- #

#: The only mode F03 will operate in. There is no production branch to select.
SIMULATION_MODE = 'simulation'

#: Ledger schema identity. Exact-match validated on open; never migrated in place.
#: Bumped 1 -> 2 for the pre-send dispatch reservation (A01). The reservation is a new
#: durable column, so an old ledger is *not* silently usable: ``open_existing`` refuses a
#: version mismatch rather than adding the column to a database whose state nobody
#: designed for it.
# 4: C01 binds the exact issued F01 v3 wire digest to the durable command and adds the
#    current-authority relation the connected boundary reads. Both are new tables/
#    columns on NEWLY PROVISIONED ledgers; no historical ledger is migrated.
SCHEMA_VERSION = 9

LEDGER_CONTRACT = 'f03-command-ledger/1'

#: Server-side command disposition (the server half of CP01/D03's lifecycle).
#:
#: Deliberately NOT a superset of the domain lifecycle: ACKNOWLEDGED and
#: RUNNING_OR_MOVING live beside the domain operation, and CONFIRMED/FAILED belong to
#: result evidence. A single flat enum here is how "ack == complete" bugs are born.
DISPOSITIONS = (
    'DESIRED',       # recorded, not yet authorized
    'AUTHORIZED',    # authority resolved; may be dispatched
    'EXPIRED',       # terminal: expiry passed before dispatch
    'REFUSED',       # terminal: authority or scope refused
    'CANCELLED',     # terminal: explicitly cancelled (a decision)
    'SUPERSEDED',    # terminal: a newer operation_version exists (an ordering fact)
)

TERMINAL_DISPOSITIONS = frozenset({'EXPIRED', 'REFUSED', 'CANCELLED', 'SUPERSEDED'})

#: Outbox delivery states. ``SENT`` means "handed to the transport" and nothing else.
OUTBOX_STATES = ('PENDING', 'CLAIMED', 'SENT', 'ABANDONED')

#: Receipt kinds accepted by the inbox.
RECEIPT_KINDS = ('ack', 'result')

#: Intent names, restricted to what the accepted domain features actually accept.
INTENTS = ('pump_run', 'pump_stop', 'window_state')

#: Which intents belong to which resource type, and the window rule for each.
INTENT_RESOURCE_TYPE = {
    'pump_run': 'pump',
    'pump_stop': 'pump',
    'window_state': 'window',
}

#: Window intents must name an explicit window; pump intents must not.
WINDOW_REQUIRED_INTENTS = frozenset({'window_state'})

#: The legacy vent lane. F03 refuses it for *commands* while still acknowledging that
#: it exists and is a valid historical identity (CP01/D02).
LEGACY_VENT_WINDOW = 'legacy'
DUAL_WINDOW_IDS = ('a', 'b')


# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #

class F03Error(ValueError):
    """Base class for every refusal this package raises."""


class F03ContractError(F03Error):
    """A typed value violated its own contract."""


class F03IdentityError(F03Error):
    """An identity was reused with different content, or could not be resolved."""


class F03StateError(F03Error):
    """A state transition that the ledger does not permit."""


class F03ScopeError(F03Error):
    """A scope, resource or device binding was refused."""


class F03ClockError(F03StateError):
    """A supplied instant is behind the durable trusted-time high-water.

    Subclasses ``F03StateError`` because it is a state refusal, not a malformed value:
    the instant may be perfectly well formed and still be inadmissible.
    """


class F03SchemaError(F03Error):
    """The assigned database is not the exact F03 schema."""


# --------------------------------------------------------------------------- #
# Resource identity -- derived from the accepted implementations
# --------------------------------------------------------------------------- #

def command_resource_key(*, resource_type: str, farm: str, plot: str,
                         window: str | None = None) -> str:
    """Return the accepted resource key for a command's target.

    Delegates to the accepted domain implementations rather than re-encoding JSON, so
    F03 cannot drift from what the pump/vent services consider the same resource.

    A window resource must name ``"a"`` or ``"b"``. ``None`` and ``"legacy"`` are both
    refused for commands: they denote the window-less identity, which is a real
    historical lane but never a valid command target (CP01/D02 -- "no legacy windowless
    default", and the F03 consequence: refuse rather than default).
    """
    if resource_type == 'pump':
        if window is not None:
            raise F03ContractError('a pump resource has no window dimension')
        from services.pump_simulation import resource_key
        key = resource_key(farm, plot)
        return key

    if resource_type == 'window':
        if window is None:
            raise F03ContractError(
                'a window command must name window "a" or "b"; the window-less vent '
                'identity is the legacy lane and is never a command target')
        canonical = str(window).strip().lower()
        if canonical in ('', LEGACY_VENT_WINDOW):
            raise F03ContractError(
                'a window command must name window "a" or "b", not the legacy lane')
        if canonical not in DUAL_WINDOW_IDS:
            raise F03ContractError(
                f'window must be one of {DUAL_WINDOW_IDS} for a command')
        from services.vent_contracts import vent_resource_key
        return vent_resource_key(farm, plot, canonical)

    raise F03ContractError(f'unknown resource type: {resource_type!r}')


def expected_resource_key(*, resource_type: str, farm: str, plot: str,
                          window: str | None = None) -> str:
    """Independent re-derivation used to *check* a stored key, not to produce one.

    Kept separate from :func:`command_resource_key` so that a stored key is verified
    against the canonical encoders rather than compared to itself.
    """
    if resource_type == 'pump':
        from services.pump_simulation import resource_key
        return resource_key(farm, plot)
    if resource_type == 'window':
        from services.vent_contracts import vent_resource_key
        return vent_resource_key(farm, plot, window)
    raise F03ContractError(f'unknown resource type: {resource_type!r}')


# --------------------------------------------------------------------------- #
# Digests
# --------------------------------------------------------------------------- #

_SHA256_HEX = re.compile(r'^[0-9a-f]{64}$')


def is_sha256_hex(value) -> bool:
    return isinstance(value, str) and bool(_SHA256_HEX.match(value))


def require_sha256_hex(value, *, name: str) -> str:
    if not is_sha256_hex(value):
        raise F03ContractError(f'{name} must be 64 lowercase hex characters')
    return value


def canonical_json(payload) -> bytes:
    """RFC 8785-shaped canonical JSON, matching the accepted contract module.

    F03 must produce the same digest a peer would produce for the same content, so it
    uses the same canonicalizer the accepted F01 evidence path uses rather than
    ``json.dumps(sort_keys=True)``, which is not the same thing for numbers.
    """
    import rfc8785
    return rfc8785.dumps(payload)


def content_digest(payload) -> str:
    return hashlib.sha256(canonical_json(payload)).hexdigest()


def command_digest(*, command_id: str, operation_id: str, operation_version: int,
                   resource_key: str, intent: str, parameters: dict,
                   expires_at_utc: str, request_id: str) -> str:
    """The digest a device echoes back and the ledger verifies.

    Includes the request identity because two submissions that differ only by request
    identity are genuinely different commands; excluding it would let a re-issue
    masquerade as a re-transmission.
    """
    return content_digest({
        'command_id': command_id,
        'operation_id': operation_id,
        'operation_version': int(operation_version),
        'resource_key': resource_key,
        'intent': intent,
        'parameters': parameters,
        'expires_at_utc': expires_at_utc,
        'request_id': request_id,
    })


# --------------------------------------------------------------------------- #
# Instants
# --------------------------------------------------------------------------- #

_INSTANT = re.compile(
    r'^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(\.\d{1,6})?Z$')


def require_utc_instant(value, *, name: str) -> str:
    """Validate a ``YYYY-MM-DDTHH:MM:SS[.ffffff]Z`` instant.

    Shape is not validity. The regex alone accepts ``2026-13-45T99:99:99Z`` -- month 13,
    day 45, hour 99 -- and every such value sorts wrongly against a real instant while
    still passing a pattern test. The groups are therefore parsed as an actual calendar
    instant through ``datetime``, which rejects impossible months, days (including
    2026-02-31) and times, and which is also what makes the lexical ordering used by
    :func:`compare_instants` agree with chronological order.

    F03 stores instants as text, so that agreement is not cosmetic: a value that sorts
    wrongly would let an expired command compare as current.
    """
    if not isinstance(value, str):
        raise F03ContractError(
            f'{name} must be an RFC 3339 UTC instant with a trailing Z')
    match = _INSTANT.match(value)
    if match is None:
        raise F03ContractError(
            f'{name} must be an RFC 3339 UTC instant with a trailing Z')
    year, month, day, hour, minute, second = (int(g) for g in match.groups()[:6])
    try:
        datetime(year, month, day, hour, minute, second)
    except ValueError as exc:
        raise F03ContractError(
            f'{name} is not a real calendar instant: {value!r} ({exc})') from exc
    return value


def instant_sort_key(value: str):
    """Lexical key that agrees with chronological order for validated instants."""
    canonical = require_utc_instant(value, name='instant')
    body, _, frac = canonical[:-1].partition('.')
    if frac:
        frac = (frac + '000000')[:6]
    else:
        frac = '000000'
    return body, frac


def compare_instants(a: str, b: str) -> int:
    ka, kb = instant_sort_key(a), instant_sort_key(b)
    return (ka > kb) - (ka < kb)


# --------------------------------------------------------------------------- #
# Identity categories (CP01/D02)
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class CommandIdentity:
    """COMMAND_IDENTITY -- server-minted, device echoes. Never device-minted.

    D2's rule: the server mints the command id, and the *request* identity is stable
    and peer-supplied. Two are needed because a client retry after a lost response must
    resolve to the first command rather than mint a second.
    """
    command_id: str
    request_id: str

    def __post_init__(self):
        for name, value in (('command_id', self.command_id),
                            ('request_id', self.request_id)):
            if not isinstance(value, str) or not value or len(value) > 128:
                raise F03ContractError(
                    f'{name} must be a non-empty string of at most 128 characters')
            if '\x00' in value:
                raise F03ContractError(f'{name} may not contain NUL')


@dataclass(frozen=True)
class DeviceIdentity:
    """DEVICE_IDENTITY -- separate from the resource it acts on."""
    node_id: str
    device_id: str

    def __post_init__(self):
        for name, value in (('node_id', self.node_id),
                            ('device_id', self.device_id)):
            if not isinstance(value, str) or not value:
                raise F03ContractError(f'{name} must be a non-empty string')


@dataclass(frozen=True)
class ResourceIdentity:
    """RESOURCE_IDENTITY -- the accepted canonical key plus its decomposition."""
    resource_type: str
    farm: str
    plot: str
    window: str | None
    resource_key: str

    def __post_init__(self):
        if self.resource_type not in ('pump', 'window'):
            raise F03ContractError(f'unknown resource type: {self.resource_type!r}')
        expected = expected_resource_key(
            resource_type=self.resource_type, farm=self.farm, plot=self.plot,
            window=self.window)
        if self.resource_key != expected:
            raise F03IdentityError(
                f'resource key does not match its canonical encoding: '
                f'{self.resource_key!r} != {expected!r}')


@dataclass(frozen=True)
class OperationIdentity:
    """OPERATION_IDENTITY -- the domain operation this command refers to.

    Kept a distinct type from :class:`CommandIdentity` so that "one operation, two
    commands" is expressible and so that no code can accept either in the other's
    place. For CP02 these are *fixture* operations: an isolated deterministic object,
    never a real pump or ventilation operation.
    """
    operation_id: str
    operation_version: int

    def __post_init__(self):
        if not isinstance(self.operation_id, str) or not self.operation_id:
            raise F03ContractError('operation_id must be a non-empty string')
        if type(self.operation_version) is not int or self.operation_version < 1:
            raise F03ContractError('operation_version must be a positive integer')


@dataclass(frozen=True)
class AcknowledgementIdentity:
    """ACKNOWLEDGEMENT_IDENTITY -- receipt, never completion (CP01/D03)."""
    command_id: str
    command_sha256: str
    status: str
    #: The device/node/boot that asserted this acknowledgement. Defaulted to None for the
    #: fixture-era constructor; the connected path always supplies it, and
    #: ``stable_receipt_id`` treats the absent case as its own distinct source.
    source_id: str | None = None

    def __post_init__(self):
        require_sha256_hex(self.command_sha256, name='ack.command_sha256')
        if not isinstance(self.status, str) or not self.status:
            raise F03ContractError('ack.status must be a non-empty string')

    @property
    def stable_receipt_id(self) -> str:
        """The receipt identity that is conserved across *mutable content*.

        A03 requires receipt identity to be bound separately from receipt content. The
        receipt_id already excludes the verdict so a contradiction cannot become two
        receipts, but it still mixes in ``command_sha256``, so it is a *content-derived*
        identity: two messages differing only in the claimed command digest are different
        receipts by construction, and a contradiction between them is never observable.

        This identity is built from the durable correlation triple only -- kind, the
        command identity the receipt is *about*, and the source that asserted it. The
        reported status and the claimed digest are content: they are compared against the
        expected authority after the receipt has been identified, so a receipt that
        contradicts what the ledger knows is refused as a conflicting receipt rather than
        admitted as a second, unrelated one.
        """
        return 'ack-stable:' + content_digest({
            'kind': 'ack', 'command_id': self.command_id,
            'source': self.source_id or ''})

    @property
    def receipt_id(self) -> str:
        """Receipt identity for one command's acknowledgement.

        Derived from the correlated command only -- deliberately NOT from the reported
        status. One command has one acknowledgement verdict, so including the status
        would make ``accepted`` and a later ``failed`` two independent receipts that
        both apply, and the contradiction would vanish into the ledger.

        Excluding it gives exactly the two required behaviours:
          * identical redelivery -> same identity, same content -> idempotent duplicate
          * different verdict     -> same identity, different content -> refused conflict

        Result evidence is the opposite on purpose: one command may legitimately
        accumulate several observations over time, so ``ResultEvidenceIdentity`` keys on
        content and lets ordering decide which observation is newest.
        """
        return 'ack:' + content_digest({
            'kind': 'ack', 'command_id': self.command_id,
            'command_sha256': self.command_sha256})


@dataclass(frozen=True)
class ResultEvidenceIdentity:
    """RESULT_EVIDENCE_IDENTITY -- qualified evidence, never authority by itself.

    ``provenance`` is recorded verbatim and ``synthetic`` is a three-valued field
    (True/False/None) because the accepted F01 evidence types use exactly that, and
    "unknown provenance" must not be silently promoted to "real".

    D1 additions -- all optional, all defaulting to None so a legacy identity is
    byte-for-byte the identity it always was:

    * ``reported_quality`` -- a window result's own quality for the position it reports.
      Previously validated by F01 and then dropped.
    * ``result_kind`` -- ``pump_run`` / ``pump_stop`` / ``window_set_state``. A
      ``pump_stop`` result must never be read as a run measurement.
    * ``delivered_ml`` / ``flow_ml_per_min`` / ``execution_duration_s`` -- reserved for
      the operation-evidence path. They are **always None today**: the frozen v3
      ``result`` kind maps pump evidence to ``PumpStateEvidence``, which carries no
      measurements, and F01 rejects any attempt to add them. See D1_DIAGNOSIS.
    """
    command_id: str
    command_sha256: str
    outcome: str
    observed_at_utc: str
    evidence_source: str
    evidence_quality: str
    reported_state: str | None
    provenance: str
    synthetic: bool | None
    reported_quality: str | None = None
    result_kind: str | None = None
    delivered_ml: float | None = None
    flow_ml_per_min: float | None = None
    execution_duration_s: float | None = None
    # -- CP03 operation evidence (version 3) ------------------------------- #
    #: ``'operation_evidence'`` when this receipt is an operation-level MEASUREMENT
    #: rather than an ordinary pump/window state result. Absent on every ordinary
    #: result, which is how long-standing readers keep seeing what they always saw.
    evidence_kind: str | None = None
    #: The original run this measurement belongs to, RESOLVED from server-owned durable
    #: records -- never supplied by the caller.
    operation_id: str | None = None
    operation_version: int | None = None
    #: The device's stated calibration basis for the measurement.
    calibration_provenance: str | None = None
    #: The device's OWN measurement instant. Distinct from ``observed_at_utc``, which is
    #: the observation the result reports; neither may be replaced by the receipt's
    #: arrival time.
    evidence_timestamp: str | None = None

    def __post_init__(self):
        require_sha256_hex(self.command_sha256, name='result.command_sha256')
        require_utc_instant(self.observed_at_utc, name='result.observed_at_utc')
        if not isinstance(self.outcome, str) or not self.outcome:
            raise F03ContractError('result.outcome must be a non-empty string')
        if self.synthetic not in (True, False, None):
            raise F03ContractError('result.synthetic must be True, False or None')

    def _digest_fields(self) -> dict:
        """The exact field set this identity contributes to its receipt digest."""
        return {
            'kind': 'result', 'command_id': self.command_id,
            'command_sha256': self.command_sha256, 'outcome': self.outcome,
            'observed_at_utc': self.observed_at_utc,
            'source': self.evidence_source, 'quality': self.evidence_quality,
            'reported_state': self.reported_state,
            'provenance': self.provenance, 'synthetic': self.synthetic}

    #: Fields that make an identity a version-3 OPERATION EVIDENCE identity.
    _V3_FIELDS = ('evidence_kind', 'operation_id', 'operation_version',
                  'calibration_provenance', 'evidence_timestamp')

    def _v1_digest_fields(self) -> dict:
        """Exactly the pre-D1 field set, so legacy identities keep their ids."""
        return {
            'kind': 'result', 'command_id': self.command_id,
            'command_sha256': self.command_sha256, 'outcome': self.outcome,
            'observed_at_utc': self.observed_at_utc,
            'source': self.evidence_source, 'quality': self.evidence_quality,
            'reported_state': self.reported_state,
            'provenance': self.provenance, 'synthetic': self.synthetic}

    @property
    def evidence_version(self) -> int:
        """1 for the legacy identity, 2 once any D1 evidence field is present.

        Version 1 is exactly the field set published before this amendment. An identity
        that carries none of the new fields is version 1 and MUST hash identically to
        the way it always hashed, so every receipt already in a durable inbox keeps its
        id and keeps replaying as a duplicate. Backfilling a stored row to version 2
        would silently rewrite receipt identity, which is forbidden.
        """
        if any(getattr(self, name) is not None for name in self._V3_FIELDS):
            return 3
        if (self.reported_quality is not None or self.result_kind is not None
                or self.delivered_ml is not None or self.flow_ml_per_min is not None
                or self.execution_duration_s is not None):
            return 2
        return 1

    @property
    def receipt_id(self) -> str:
        """Content-keyed receipt identity, version aware.

        Why versioning rather than simply appending
        --------------------------------------------
        ``receipt_id`` is the inbox's dedupe and conflict key: a redelivery with the
        same id and the same stored payload is ``IDENTICAL_REPLAY``; the same id with a
        different payload is ``CONFLICTING_RECEIPT_CONTENT``. Appending new fields to
        the v1 digest would change the id of *every* new receipt, so

          * a legacy redelivery would compute a NEW id, miss its stored row, and apply a
            second time -- silently, and with no evidence to show for it;
          * worst of all, the conflict scanner would stop comparing, because the ids
            would no longer collide.

        So the version is part of the preimage, and each version hashes only its own
        field set. A version-2 receipt keys on its D1 evidence too, which is what makes
        changed execution evidence a genuine CONFLICT instead of a silent
        IDENTICAL_REPLAY. A version-1 receipt is untouched.
        """
        fields = self._digest_fields()
        if self.evidence_version == 3:
            fields = dict(fields)
            fields['evidence_version'] = 3
            fields['reported_quality'] = self.reported_quality
            fields['result_kind'] = self.result_kind
            fields['delivered_ml'] = self.delivered_ml
            fields['flow_ml_per_min'] = self.flow_ml_per_min
            fields['execution_duration_s'] = self.execution_duration_s
            # CP03: the measurement's own identity. These are what make this receipt an
            # OPERATION EVIDENCE receipt rather than an ordinary state result, and they
            # are in the digest so altered measurement content cannot collide with the
            # original.
            fields['evidence_kind'] = self.evidence_kind
            fields['operation_id'] = self.operation_id
            fields['operation_version'] = self.operation_version
            fields['calibration_provenance'] = self.calibration_provenance
            fields['evidence_timestamp'] = self.evidence_timestamp
        elif self.evidence_version == 2:
            fields = dict(fields)
            fields['evidence_version'] = 2
            fields['reported_quality'] = self.reported_quality
            fields['result_kind'] = self.result_kind
            fields['delivered_ml'] = self.delivered_ml
            fields['flow_ml_per_min'] = self.flow_ml_per_min
            fields['execution_duration_s'] = self.execution_duration_s
        return 'result:' + content_digest(fields)


# --------------------------------------------------------------------------- #
# Fixture authorization / operation reference (CP02 only)
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class FixtureAuthorization:
    """An isolated, explicitly non-operational authorization reference.

    This exists because CP02 must exercise the ledger without real domain authority,
    and inventing a fake-but-plausible authority object would be worse than naming the
    limitation. It records *why* it is not real, so no downstream reader can mistake
    a fixture for evidence that a pump was cleared to run.

    ``kind`` is a closed literal. There is no code path that upgrades a fixture into a
    real authorization, and the ledger records ``authorization_provenance='fixture'``
    in its own column so the distinction survives into durable state.
    """
    kind: str
    reference: str
    note: str = 'isolated simulation fixture; not real pump or ventilation authority'

    def __post_init__(self):
        if self.kind != 'simulation_fixture':
            raise F03ContractError(
                'the only permitted authorization kind in CP02 is '
                "'simulation_fixture'")
        if not isinstance(self.reference, str) or not self.reference:
            raise F03ContractError('fixture authorization needs a reference')

    @property
    def provenance(self) -> str:
        return 'fixture'


@dataclass(frozen=True)
class FixtureOperation:
    """The isolated stand-in for a domain operation.

    CP02 exercises the *boundary* through this type. It is not a pump operation and not
    a window operation; it records the shape a connected adapter will have to satisfy
    (a stable identity plus a version) without claiming to have one.
    """
    operation_id: str
    operation_version: int
    note: str = 'isolated fixture operation; no connected domain object exists'

    def __post_init__(self):
        OperationIdentity(self.operation_id, self.operation_version)


# --------------------------------------------------------------------------- #
# Scope
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class LedgerScope:
    """Resolved tenant/farm/plot scope plus the environment it applies to.

    Called *resolved* on purpose: CP01/D06 puts authentication in G01 and authority
    resolution in F02-C, so F03 accepts only a scope that a caller has already
    resolved. Handing F03 a raw credential is a programming error, and the refusal
    message says so rather than pretending to check one.
    """
    mode: str
    environment: str
    tenant_id: str
    farm: str
    plot: str

    def __post_init__(self):
        if self.mode != SIMULATION_MODE:
            raise F03ScopeError(
                f'the only supported mode is {SIMULATION_MODE!r}; got {self.mode!r}')
        for name in ('environment', 'tenant_id', 'farm', 'plot'):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise F03ScopeError(f'{name} must be a non-empty resolved value '
                                    '(F03 does not resolve raw credentials)')
            if '\x00' in value:
                raise F03ScopeError(f'{name} may not contain NUL')
        # Normalise exactly as the accepted resource encoders do, so a scope and the
        # key derived from it cannot disagree about case or padding.
        object.__setattr__(self, 'farm', self.farm.strip().lower())
        object.__setattr__(self, 'plot', self.plot.strip().lower())

    def key(self) -> tuple:
        return (self.mode, self.environment, self.tenant_id, self.farm, self.plot)


# --------------------------------------------------------------------------- #
# Command submission (the value the ledger records)
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class CommandSubmission:
    """Everything needed to record a command, before any storage happens.

    Constructing one validates the whole request. The ledger then has one place to
    read the intended content from, and the request-identity comparison compares exactly
    the same projection both times.
    """
    scope: LedgerScope
    request_id: str
    device: DeviceIdentity
    resource: ResourceIdentity
    operation: OperationIdentity
    intent: str
    parameters: dict
    expires_at_utc: str
    authorization: FixtureAuthorization

    def __post_init__(self):
        if not isinstance(self.request_id, str) or not self.request_id:
            raise F03ContractError('request_id must be a non-empty string')
        if self.intent not in INTENTS:
            raise F03ContractError(f'unknown intent: {self.intent!r}')
        expected_type = INTENT_RESOURCE_TYPE[self.intent]
        if self.resource.resource_type != expected_type:
            raise F03ContractError(
                f'intent {self.intent!r} targets a {expected_type}, not '
                f'{self.resource.resource_type!r}')
        if self.intent in WINDOW_REQUIRED_INTENTS:
            if self.resource.window not in DUAL_WINDOW_IDS:
                raise F03ContractError(
                    'a window command must name an explicit window')
        if self.resource.farm != self.scope.farm or \
                self.resource.plot != self.scope.plot:
            raise F03ScopeError(
                'the resource does not belong to the resolved scope')
        require_utc_instant(self.expires_at_utc, name='expires_at_utc')
        _require_parameters(self.intent, self.parameters)

    def content(self) -> dict:
        """The projection compared for request idempotency and digested for the wire."""
        return {
            'request_id': self.request_id,
            'scope': list(self.scope.key()),
            'node_id': self.device.node_id,
            'device_id': self.device.device_id,
            'resource_key': self.resource.resource_key,
            'operation_id': self.operation.operation_id,
            'operation_version': int(self.operation.operation_version),
            'intent': self.intent,
            'parameters': dict(self.parameters),
            'expires_at_utc': self.expires_at_utc,
        }

    def request_digest(self) -> str:
        return content_digest(self.content())


def _require_parameters(intent: str, parameters) -> None:
    """Bound the parameter shapes to what the accepted domain features accept.

    Only the fields that exist in ``iot.f01_contracts`` are permitted. An unknown key
    is refused rather than stored, so the ledger cannot become a place where a
    plausible-looking directive nobody implements sits waiting for a device.
    """
    if not isinstance(parameters, dict):
        raise F03ContractError('parameters must be a mapping')
    allowed = {
        'pump_run': {'authorized_runtime_s'},
        # I03: a stop must name its EXACT target. These are F03 durable-correlation fields,
        # not F01 wire fields -- F01 is untouched, and the command body keeps its canonical
        # shape; the target travels in F03's own ledger and is consumed by the adapter.
        'pump_stop': {'stop_operation_id', 'stop_operation_version',
                     'stop_run_command_id', 'stop_target_event_id'},
        'window_state': {'desired_state'},
    }[intent]
    unknown = set(parameters) - allowed
    if unknown:
        raise F03ContractError(
            f'unknown parameter(s) for {intent}: {sorted(unknown)}')
    # A stop MAY omit its target (the legacy fixture refusal path), so 'missing' does
    # not apply to it; a stop that NAMES a target must name it completely.
    missing = (allowed - set(parameters)) if intent != 'pump_stop' else set()
    if missing:
        raise F03ContractError(
            f'missing parameter(s) for {intent}: {sorted(missing)}')

    if intent == 'pump_stop':
        if 'stop_operation_id' in parameters or 'stop_operation_version' in parameters:
            if not parameters.get('stop_operation_id'):
                raise F03ContractError('stop_operation_id must be a non-empty string')
            version = parameters.get('stop_operation_version')
            if isinstance(version, bool) or not isinstance(version, int) or version < 1:
                raise F03ContractError('stop_operation_version must be a positive integer')
            # P2: a targeted stop must also name the ORIGINAL run it belongs to, so the target
            # is resolved from that run's persisted link rather than taken on the caller's word.
            for field in ('stop_run_command_id', 'stop_target_event_id'):
                value = parameters.get(field)
                if not isinstance(value, str) or not value.strip():
                    raise F03ContractError(f'{field} must be a non-empty string')
    if intent == 'pump_run':
        runtime = parameters['authorized_runtime_s']
        if isinstance(runtime, bool) or not isinstance(runtime, (int, float)):
            raise F03ContractError('authorized_runtime_s must be a number')
        if runtime <= 0:
            raise F03ContractError('authorized_runtime_s must be positive')
    elif intent == 'window_state':
        state = parameters['desired_state']
        if state not in ('open', 'closed'):
            raise F03ContractError("desired_state must be 'open' or 'closed'")
