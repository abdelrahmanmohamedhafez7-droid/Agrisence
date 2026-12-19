"""F02-C projection contracts: typed policy, states and pure derivation.

This module never opens a path and never mutates anything. It is the mechanism; the
numerical values are an explicit synthetic test policy, not production defaults.
Production liveness and channel thresholds remain UNAPPROVED.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from datetime import datetime, timezone
import re

# --------------------------------------------------------------------------- #
# State vocabulary
# --------------------------------------------------------------------------- #

LIVENESS_STATES = ('ONLINE', 'DEGRADED', 'OFFLINE', 'UNKNOWN')
FRESHNESS_STATES = ('FRESH', 'STALE', 'UNAVAILABLE', 'UNKNOWN')

# Reason codes are bounded and stable. A reason is evidence, not a message.
REASONS = (
    'NO_ACCEPTED_EVIDENCE',
    'THRESHOLD_POLICY_UNAPPROVED',
    'POLICY_INVALID',
    'AUTHORITY_NOT_ACTIVE',
    'RECENT_ACCEPTED_EVIDENCE',
    'EVIDENCE_AGING',
    'EVIDENCE_EXPIRED',
    'CLOCK_REGRESSION',
    'RECEIPT_IN_FUTURE',
    'NEGATIVE_AGE',
    'NORMALIZATION_UNSUPPORTED',
    'NORMALIZATION_UNKNOWN',
    'NORMALIZATION_RAW_ONLY',
    'NO_ELIGIBLE_VALUE',
    'RECENT_ELIGIBLE_MEASUREMENT',
    'MEASUREMENT_EXPIRED',
    'MEASUREMENT_OUTSIDE_SOURCE_WINDOW',
    'AMBIGUOUS_MEASUREMENT_ORDER',
    'PLOT_SCOPE_CONFLICT',
)

_NORMALIZATION_KINDS = ('supported', 'raw_only', 'unsupported', 'unknown')


class PolicyError(ValueError):
    """The policy contract itself is not acceptable."""


# --------------------------------------------------------------------------- #
# Policy contract
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class FreshnessPolicy:
    """Immutable, versioned simulation freshness policy.

    ``approved`` is False by default and a False policy can never yield a
    permissive current status. The numeric fields exist so that an explicit
    *synthetic* policy can exercise the whole mechanism; they are not production
    thresholds and are never written back into source as defaults.
    """

    policy_id: str
    version: int
    approved: bool
    qualification: str                     # must be 'synthetic_simulation'
    online_seconds: int
    degraded_seconds: int
    # measurement_type -> window seconds. '*' is the explicit fallback.
    channel_seconds: dict[str, int] = field(default_factory=dict)
    # how far the device source time may lead the server receipt instant
    source_future_grace_seconds: int = 0
    # how old a source observation may be relative to receipt and still be usable
    source_age_limit_seconds: int = 0
    evaluation_interval_seconds: int = 0

    def __post_init__(self):
        self._validate()
        # C03: the frozen dataclass contains a mutable dict. Freezing the attribute
        # is not enough -- a caller could still mutate the mapping in place and
        # silently change the effective thresholds while keeping the same identity.
        # Wrapped only after validation, so validation sees a plain mapping.
        object.__setattr__(self, 'channel_seconds',
                           MappingProxyType(dict(self.channel_seconds)))

    def _validate(self):
        if not isinstance(self.policy_id, str) or not self.policy_id:
            raise PolicyError('policy_id must be nonempty text')
        if type(self.version) is not int or self.version < 1:
            raise PolicyError('policy version must be a positive integer')
        if type(self.approved) is not bool:
            raise PolicyError('approved must be boolean')
        for name in ('online_seconds', 'degraded_seconds', 'source_future_grace_seconds',
                     'source_age_limit_seconds', 'evaluation_interval_seconds'):
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise PolicyError(f'{name} must be a finite nonnegative integer')
        # Ordering is contractual: an inverted band would make DEGRADED unreachable
        # and OFFLINE premature. Strict > is required to demonstrate all four states.
        if self.degraded_seconds <= self.online_seconds:
            raise PolicyError('degraded_seconds must be strictly greater than online_seconds')
        if not isinstance(self.channel_seconds, dict) or not self.channel_seconds:
            raise PolicyError('channel_seconds must be a nonempty mapping')
        for key, value in self.channel_seconds.items():
            if not isinstance(key, str) or not key:
                raise PolicyError('channel policy keys must be nonempty text')
            if type(value) is not int or value < 0:
                raise PolicyError('channel windows must be finite nonnegative integers')
        if '*' not in self.channel_seconds:
            raise PolicyError("channel_seconds must declare an explicit '*' fallback")

    def require_registered_identity(self) -> str | None:
        """Refuse a policy whose configuration does not match its identity.

        R3/D. ``configuration_digest`` alone was a property nobody had to consult: the
        worker wrote ``policy_id`` and ``policy_version`` and never compared the digest,
        so two different threshold configurations could be attributed to the same
        immutable identity.

        The binding is enforced here. Each identity maps to exactly one effective
        configuration digest; a policy whose digest differs is refused rather than
        silently recorded under an existing identity.

        An *unusable* policy is exempt and returns ``None``: it applies no thresholds
        at all and produces ``THRESHOLD_POLICY_UNAPPROVED``, so there is nothing to
        attribute. Exempting it keeps the non-permissive path available without making
        an unapproved configuration look as though it had been approved.
        """
        if not self.usable:
            return None
        key = (self.policy_id, self.version)
        expected = REGISTERED_POLICY_DIGESTS.get(key)
        actual = self.configuration_digest
        if expected is not None and actual != expected:
            raise PolicyError(
                'policy configuration does not match its registered identity: '
                f'{self.policy_id}/{self.version}')
        # R4/A04: when this build does not pin the identity, the durable registry is
        # the authority. A build that pins it can never drift from the pin.
        return actual

    @property
    def configuration_digest(self) -> str:
        """Digest of the actual effective configuration.

        Policy identity can no longer be reused for changed parameters: a consumer
        that pins ``policy_id`` may additionally compare this digest, and the worker
        refuses a policy whose digest conflicts with its id/version.
        """
        import hashlib
        import json
        payload = json.dumps({
            'policy_id': self.policy_id, 'version': self.version,
            'approved': self.approved, 'qualification': self.qualification,
            'online_seconds': self.online_seconds,
            'degraded_seconds': self.degraded_seconds,
            'channel_seconds': dict(sorted(self.channel_seconds.items())),
            'source_future_grace_seconds': self.source_future_grace_seconds,
            'source_age_limit_seconds': self.source_age_limit_seconds,
            'evaluation_interval_seconds': self.evaluation_interval_seconds,
        }, sort_keys=True, separators=(',', ':'))
        return hashlib.sha256(payload.encode()).hexdigest()

    def channel_window(self, measurement_type: str | None) -> int:
        """Explicit per-type window; '*' only when the type is genuinely unknown."""
        if measurement_type is not None and measurement_type in self.channel_seconds:
            return self.channel_seconds[measurement_type]
        return self.channel_seconds['*']

    @property
    def usable(self) -> bool:
        return self.approved and self.qualification == 'synthetic_simulation'


# The only policy this checkpoint constructs. Explicitly synthetic.
#
# C03: it must be selected *explicitly*. Nothing may silently fall back to these
# numbers, because "quietly active fixture thresholds" is indistinguishable in
# production from real approved configuration.
SYNTHETIC_POLICY_ID = 'f02c-synthetic-simulation'

# R3/D: the immutable identity -> effective-configuration binding.
#
# This mapping is deliberately written out literally rather than derived from the
# policy object below. Deriving it would make the check circular: editing a threshold
# would move the reference digest with it and the conflict would never be detectable.
# A digest changes here only by an explicit, reviewable edit that also decides whether
# a new version is required.
#
# Changing thresholds under an existing (id, version) is a PolicyError, not a silent
# re-attribution. Legitimate policy change gets a new identity.
_REGISTERED_POLICY_DIGESTS = {
    (SYNTHETIC_POLICY_ID, 1):
        '25ed7cc43fe5633f9761626136abe924ca7b7b5a6b6935bf62b6c76862c1842d',
}

# Read-only view: the approved record cannot be edited in place by a caller.
REGISTERED_POLICY_DIGESTS = MappingProxyType(_REGISTERED_POLICY_DIGESTS)


def register_policy_identity(policy) -> str:
    """Explicitly adopt a new immutable policy identity.

    This is the *only* way a new (policy_id, version) becomes usable, and it is an
    explicit, reviewable act -- not a side effect of constructing an object. Re-using
    an existing identity with a different configuration is refused here as well as at
    enforcement time, so the registry cannot be pointed at a changed threshold set.
    """
    key = (policy.policy_id, policy.version)
    digest = policy.configuration_digest
    existing = _REGISTERED_POLICY_DIGESTS.get(key)
    if existing is not None and existing != digest:
        raise PolicyError(
            'refusing to re-register an identity with a different configuration: '
            f'{policy.policy_id}/{policy.version}')
    _REGISTERED_POLICY_DIGESTS[key] = digest
    return digest

# --------------------------------------------------------------------------- #
# F02-C R4/A04 -- durable effective-policy identity
# --------------------------------------------------------------------------- #
#
# ``_REGISTERED_POLICY_DIGESTS`` above is the *reviewable seed*: it is the only place
# the effective configuration of an identity is stated in source, and changing it is an
# explicit, reviewed edit. It is not, on its own, proof.
#
# The proof is ``f02c_policy_registry``. An identity is adopted by writing its digest
# there exactly once, and every worker cycle re-reads the stored digest and compares it
# with the configuration it is about to enforce. A process that starts from a different
# source file cannot silently enforce different thresholds under an existing identity:
# either it does not find the identity (and refuses to project with it) or its computed
# digest disagrees with the durable row (and it is refused).
#
# ``f02c_policy_registry`` is simulation-only, like every table in this extension.

def expected_digest(policy_id: str, version: int) -> str | None:
    """The digest this build expects for an identity, or ``None`` if unregistered."""
    return REGISTERED_POLICY_DIGESTS.get((policy_id, int(version)))


def durable_registry_row(conn, policy_id: str, version: int):
    """Read the durable registration for an identity, if any."""
    return conn.execute(
        "SELECT configuration_digest, qualification, approved "
        "FROM f02c_policy_registry WHERE policy_id=? AND version=?",
        (policy_id, int(version))).fetchone()


def register_policy_identity_durable(conn, policy, *, registered_at_utc: str) -> str:
    """Adopt a policy identity durably. Idempotent for an identical configuration.

    The write is a plain INSERT: SQLite's primary key on ``(policy_id, version)`` is
    what refuses a second, conflicting registration. Callers must own the transaction.
    """
    if not policy.usable:
        raise PolicyError('an unusable policy has no effective configuration to register')
    digest = policy.configuration_digest
    # The code-level seed is a *pin*, not the sole authority. When this build states an
    # expected digest for the identity it must agree; when it does not, the durable row
    # is what decides. That keeps new identities registrable without editing source,
    # while any identity this build does pin can never drift from it.
    seeded = expected_digest(policy.policy_id, policy.version)
    if seeded is not None and seeded != digest:
        raise PolicyError(
            'policy configuration does not match its reviewed identity: '
            f'{policy.policy_id}/{policy.version}')
    existing = durable_registry_row(conn, policy.policy_id, policy.version)
    if existing is not None:
        if existing[0] != digest:
            raise PolicyError(
                'durable registration conflicts with this configuration: '
                f'{policy.policy_id}/{policy.version}')
        return digest
    conn.execute(
        "INSERT INTO f02c_policy_registry "
        "(policy_id, version, configuration_digest, qualification, approved, "
        " registered_at_utc) VALUES (?,?,?,?,?,?)",
        (policy.policy_id, int(policy.version), digest, policy.qualification,
         1 if policy.approved else 0, registered_at_utc))
    return digest


def verify_policy_identity_durable(conn, policy) -> str:
    """Refuse a policy whose configuration disagrees with its durable registration.

    This is the check a worker cycle makes before it projects anything. It is a *read*
    of durable state, so two processes started from different sources cannot both claim
    the same identity: the second one is refused here.
    """
    if not policy.usable:
        raise PolicyError('unusable policy cannot be enforced')
    digest = policy.configuration_digest
    row = durable_registry_row(conn, policy.policy_id, policy.version)
    if row is None:
        raise PolicyError(
            'policy identity is not durably registered: '
            f'{policy.policy_id}/{policy.version}')
    stored, qualification, approved = row
    if stored != digest:
        raise PolicyError(
            'durable registration holds a different configuration for this identity: '
            f'{policy.policy_id}/{policy.version}')
    if qualification != policy.qualification or bool(approved) != bool(policy.approved):
        raise PolicyError(
            'durable registration qualification/approval does not match: '
            f'{policy.policy_id}/{policy.version}')
    return digest


#: The approved policy selectors a *trusted deployment configuration* may name.
#
# GC-G02-S03-R1: the owner-thread projection used to run with ``policy=None``, so every
# channel it projected was ``UNKNOWN``/``THRESHOLD_POLICY_UNAPPROVED`` and no scheduled
# occurrence could ever read a *fresh* authoritative value through the operational path.
# Policy selection stays out of the caller's hands (a request that carries one is refused);
# it is configuration, and this is the only place a selector resolves.
APPROVED_POLICY_SELECTORS = {}


def select_approved_policy(selector):
    """Resolve a trusted-configuration selector to its approved policy.

    An unknown selector is refused rather than defaulted: silently running with "no
    policy" would make every projected channel UNKNOWN while the deployment believed it
    had selected thresholds.
    """
    if selector is None or selector == "":
        return None
    policy = APPROVED_POLICY_SELECTORS.get(selector)
    if policy is None:
        raise PolicyError(f"unknown or unapproved projection policy selector {selector!r}")
    if not policy.approved:
        raise PolicyError(f"projection policy {selector!r} is not approved")
    return policy


SYNTHETIC_TEST_POLICY = FreshnessPolicy(
    policy_id='f02c-synthetic-simulation',
    version=1,
    approved=True,
    qualification='synthetic_simulation',
    online_seconds=60,
    degraded_seconds=180,
    channel_seconds={'soil_moisture': 300, 'air_temperature': 120, 'co2': 600, '*': 240},
    source_future_grace_seconds=30,
    source_age_limit_seconds=3600,
    evaluation_interval_seconds=30,
)

APPROVED_POLICY_SELECTORS['synthetic_test_policy'] = SYNTHETIC_TEST_POLICY


# --------------------------------------------------------------------------- #
# Time helpers
# --------------------------------------------------------------------------- #

def parse_instant(value) -> datetime:
    """Parse a canonical UTC instant; naive or unparseable values are a programming
    error, not a client error (mirrors the accepted ``_iso`` discipline)."""
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).strip()
        try:
            parsed = datetime.fromisoformat(text.replace('Z', '+00:00'))
        except ValueError as exc:
            raise PolicyError('unparseable instant') from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise PolicyError('naive instant')
    return parsed.astimezone(timezone.utc)


def age_seconds(earlier, now) -> float:
    """Signed age of *earlier* relative to *now*."""
    return (parse_instant(now) - parse_instant(earlier)).total_seconds()


def canonical_instant(value) -> str:
    """Fixed-width UTC instant for columns this projection owns.

    Accepted evidence instants are rendered by ``_iso``/``_now``, whose output is
    **not** fixed width: sub-second digits are omitted when they are zero, so
    ``2026-12-02T00:00:00Z`` and ``2026-12-02T00:00:00.5Z`` compare *inverted* as
    text. Any ordering or comparison of instants must therefore never rely on
    SQLite's default text collation.

    Columns the projection writes itself (clock high-water, evaluation time, cycle
    boundaries) are normalised here to a fixed-width form so that ``MAX`` and ``<``
    on those columns are sound. Accepted evidence is never rewritten through this
    function; it is compared exactly via ``parse_instant`` instead.
    """
    return parse_instant(value).isoformat(timespec='microseconds').replace('+00:00', 'Z')


# --------------------------------------------------------------------------- #
# Liveness derivation
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class LivenessVerdict:
    state: str
    reason: str


def project_liveness(*, policy: FreshnessPolicy | None,
                     last_accepted_receipt_at_utc: str | None,
                     authority_active: bool,
                     now: str) -> LivenessVerdict:
    """Derive server liveness from durable receipt evidence only.

    Evaluation order is contractual: policy, then authority, then clock sanity,
    then age. A negative or future receipt age must never be classified ONLINE
    merely because it satisfies an upper bound.
    """
    if policy is None or not isinstance(policy, FreshnessPolicy) or not policy.usable:
        return LivenessVerdict('UNKNOWN', 'THRESHOLD_POLICY_UNAPPROVED')
    if not authority_active:
        return LivenessVerdict('UNKNOWN', 'AUTHORITY_NOT_ACTIVE')
    if last_accepted_receipt_at_utc is None:
        return LivenessVerdict('UNKNOWN', 'NO_ACCEPTED_EVIDENCE')

    age = age_seconds(last_accepted_receipt_at_utc, now)
    if age < 0:
        # Future receipt evidence: the trusted clock and the durable receipt
        # disagree. This is never ONLINE, even though age < online_seconds.
        return LivenessVerdict('UNKNOWN', 'RECEIPT_IN_FUTURE')
    if age <= policy.online_seconds:
        return LivenessVerdict('ONLINE', 'RECENT_ACCEPTED_EVIDENCE')
    if age <= policy.degraded_seconds:
        return LivenessVerdict('DEGRADED', 'EVIDENCE_AGING')
    return LivenessVerdict('OFFLINE', 'EVIDENCE_EXPIRED')


# --------------------------------------------------------------------------- #
# Channel freshness derivation
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class MeasurementCandidate:
    """One accepted observation, identified by its complete event identity."""

    boot_id: str
    sequence: int
    channel_id: str
    received_at_utc: str
    observed_at_utc: str | None
    normalization_status: str
    normalized_value: float | None
    normalized_unit: str | None
    measurement_type: str | None
    binding_revision: int
    # C04: complete originating provenance. ``event_id`` is the identifier the
    # ingest actually assigned; it is never synthesised from boot/sequence.
    quality: str | None = None
    verification_status: str | None = None
    calibration_profile_id: str | None = None
    calibration_profile_version: str | None = None
    tenant_id: str | None = None
    farm_key: str | None = None
    plot_key: str | None = None
    event_id: str | None = None
    session_id: str | None = None
    credential_version: int | None = None

    @property
    def identity(self) -> tuple:
        """Complete accepted event identity.

        This is the tuple ``iot_event`` is keyed on, so it identifies the *event*
        rather than a projection row. It deliberately does not use ``event_id``
        alone: a device may reuse an event_id across streams.
        """
        return (self.boot_id, 'telemetry', self.sequence)

    @property
    def provenance(self) -> dict:
        return {
            'event_id': self.event_id,
            'boot_id': self.boot_id,
            'sequence': self.sequence,
            'session_id': self.session_id,
            'credential_version': self.credential_version,
            'binding_revision': self.binding_revision,
            'calibration_profile_id': self.calibration_profile_id,
            'calibration_profile_version': self.calibration_profile_version,
            'verification_status': self.verification_status,
            'quality': self.quality,
        }


@dataclass(frozen=True)
class FreshnessVerdict:
    state: str
    reason: str
    #: latest eligible usable measurement
    selected: MeasurementCandidate | None = None
    #: newest eligible value ever, retained as history
    last_known: MeasurementCandidate | None = None
    #: newest applicable attempt regardless of usability
    latest_attempt: MeasurementCandidate | None = None
    #: whether ``selected`` may be presented as the *current* value
    current_available: bool = False


_NO_SOURCE_TIME = datetime.min.replace(tzinfo=timezone.utc)


def _source_order(candidate: MeasurementCandidate) -> tuple:
    """Total order for 'which measurement is the current one'.

    Measurement recency is established by SOURCE time, never by receipt time:
    a newly received old measurement must not displace a newer eligible one.
    Tie-breaks are deterministic and carry no chronology claim: received_at is the
    server's own ordering of equals, sequence orders within a boot, and boot_id is
    an opaque final disambiguator.
    """
    # Instants are compared as parsed values, never as text: accepted evidence is
    # rendered with variable-width sub-second digits, so text ordering inverts
    # whenever one instant has a zero and the other a non-zero fraction.
    return (parse_instant(candidate.observed_at_utc) if candidate.observed_at_utc
            else _NO_SOURCE_TIME,
            parse_instant(candidate.received_at_utc),
            candidate.sequence,
            candidate.boot_id)


def _source_ambiguous(a: MeasurementCandidate, b: MeasurementCandidate) -> bool:
    """Two distinct events indistinguishable on source instant and receipt instant.

    Ordering cannot be established safely, so the caller must refuse rather than
    pick. This is the case §10 requires to surface as an explicit disposition.
    """
    return (a.observed_at_utc == b.observed_at_utc
            and a.received_at_utc == b.received_at_utc)


def _device_quality_disposition(candidate: MeasurementCandidate) -> tuple[bool, str]:
    """C04: device-reported quality is a *claim*, never a server verdict.

    It may withhold usability — the server declines to present a value the device
    itself flagged — but it can never *grant* usability, and it never overrides the
    server's own normalization result. A reassuring ``good`` does not rescue an
    unsupported observation, and a ``fault`` does not by itself prove staleness.
    """
    quality = (candidate.quality or 'unknown').strip().lower()
    if quality in ('fault', 'bad', 'error'):
        return False, 'DEVICE_QUALITY_WITHHELD'
    return True, 'DEVICE_QUALITY_ACCEPTABLE'


def _eligibility(candidate: MeasurementCandidate, policy: FreshnessPolicy,
                 now: str) -> tuple[bool, str]:
    """All applicable eligibility reasons, evaluated independently.

    C04 distinguishes three time relationships that were previously conflated:

      * source-time consistency at receipt -- ``observed_at`` vs ``received_at``;
      * source-time age at evaluation       -- ``observed_at`` vs ``now``;
      * receipt-time age at evaluation      -- ``received_at`` vs ``now``.

    ``source_future_grace`` and ``source_age_limit`` are declared by the policy as
    relations to the *receipt* instant, so they are applied that way. Evaluation-time
    ages are applied separately by the caller.
    """
    reasons: list[str] = []

    # 1. Server normalization. Authoritative; device claims cannot override it.
    if candidate.normalization_status == 'supported':
        if candidate.normalized_value is None or candidate.normalized_unit is None:
            reasons.append('NO_ELIGIBLE_VALUE')
    elif candidate.normalization_status == 'raw_only':
        reasons.append('NORMALIZATION_RAW_ONLY')
    elif candidate.normalization_status == 'unsupported':
        reasons.append('NORMALIZATION_UNSUPPORTED')
    elif candidate.normalization_status == 'unknown':
        reasons.append('NORMALIZATION_UNKNOWN')
    else:
        reasons.append('NO_ELIGIBLE_VALUE')

    # 2. Device quality may withhold, never grant.
    quality_ok, quality_reason = _device_quality_disposition(candidate)
    if not quality_ok:
        reasons.append(quality_reason)

    # 3. Source-time consistency at receipt.
    if candidate.observed_at_utc is None:
        reasons.append('NO_ELIGIBLE_VALUE')
    else:
        try:
            skew = age_seconds(candidate.observed_at_utc, candidate.received_at_utc)
        except PolicyError:
            reasons.append('NO_ELIGIBLE_VALUE')
            skew = None
        if skew is not None:
            if skew < -policy.source_future_grace_seconds:
                reasons.append('MEASUREMENT_OUTSIDE_SOURCE_WINDOW')
            if (policy.source_age_limit_seconds
                    and skew > policy.source_age_limit_seconds):
                reasons.append('MEASUREMENT_OUTSIDE_SOURCE_WINDOW')
            # 4. Source-time age at evaluation.
            try:
                source_age = age_seconds(candidate.observed_at_utc, now)
            except PolicyError:
                reasons.append('NO_ELIGIBLE_VALUE')
                source_age = None
            if source_age is not None:
                if source_age < -policy.source_future_grace_seconds:
                    reasons.append('MEASUREMENT_IN_FUTURE')
                if (policy.source_age_limit_seconds
                        and source_age > policy.source_age_limit_seconds):
                    reasons.append('MEASUREMENT_OUTSIDE_SOURCE_WINDOW')

    mode = reasons[0] if reasons else 'RECENT_ELIGIBLE_MEASUREMENT'
    return (not reasons), mode


def _eligible(candidate: MeasurementCandidate, policy: FreshnessPolicy,
              now: str) -> tuple[bool, str]:
    """Backwards-compatible single-reason form of ``_eligibility``."""
    return _eligibility(candidate, policy, now)


def project_freshness(*, policy: FreshnessPolicy | None,
                      candidates: list[MeasurementCandidate],
                      authority_active: bool,
                      now: str) -> FreshnessVerdict:
    """Derive channel freshness, keeping four facts strictly separate.

      1. ``latest_attempt``   -- newest applicable attempt of any usability;
      2. ``selected``         -- latest eligible *usable* measurement;
      3. ``last_known``       -- newest eligible value ever (history);
      4. ``current_available``-- whether ``selected`` may be shown as *current*.

    C04 correction: a newer unusable attempt does not silently leave an older value
    presented as newly current. ``selected`` keeps the newer eligible measurement,
    but ``current_available`` becomes False with the newer attempt's disposition, and
    the read contract distinguishes that from history.

    Ordering is by parsed source time. Sequence numbers are never used to infer
    chronology across boots.
    """
    if policy is None or not isinstance(policy, FreshnessPolicy) or not policy.usable:
        return FreshnessVerdict('UNKNOWN', 'THRESHOLD_POLICY_UNAPPROVED')
    if not authority_active:
        return FreshnessVerdict('UNAVAILABLE', 'AUTHORITY_NOT_ACTIVE')
    if not candidates:
        return FreshnessVerdict('UNKNOWN', 'NO_ACCEPTED_EVIDENCE')

    judged = [(c, _eligibility(c, policy, now)) for c in candidates]
    usable = [c for c, (ok, _) in judged if ok]

    # R3/D: retention is not eligibility.
    #
    # ``last_known`` is the historical record. Previously it was drawn only from the
    # usable set, and usability includes evaluation-time age -- so a measurement that
    # was perfectly valid when received silently vanished from history the moment its
    # current-use window expired. That is a retention bug, not a freshness decision.
    #
    # The set below separates the two axes explicitly:
    #   * intrinsic validity AT RECEIPT -- ``_eligibility`` evaluated with the receipt
    #     instant as "now", so present-time age cannot influence it;
    #   * present-time eligibility      -- the normal judgement, used for ``selected``.
    #
    # A candidate that was invalid when received stays invalid forever: advancing the
    # clock cannot retroactively validate it. A candidate that was valid when received
    # remains in history after its window closes.
    intrinsic = [c for c, (ok, _) in
                 ((c, _eligibility(c, policy, c.received_at_utc)) for c in candidates)
                 if ok]
    last_known = max(intrinsic, key=_source_order) if intrinsic else None
    latest_attempt = max(candidates, key=_source_order)

    if not usable:
        # R3/D: this branch used to hard-code ``last_known=None``, which discarded the
        # historical record at exactly the moment it became history. The current value
        # is unavailable, but an intrinsically valid observation that has merely aged
        # out is still legitimate history and must survive. ``current_available`` stays
        # False, so retention cannot be mistaken for present availability.
        _, reason = _eligibility(latest_attempt, policy, now)
        return FreshnessVerdict('UNAVAILABLE', reason, selected=None,
                                last_known=last_known, latest_attempt=latest_attempt,
                                current_available=False)

    ordered = sorted(usable, key=_source_order, reverse=True)
    current = ordered[0]
    if len(ordered) > 1 and _source_ambiguous(current, ordered[1]):
        return FreshnessVerdict('UNAVAILABLE', 'AMBIGUOUS_MEASUREMENT_ORDER',
                                selected=None, last_known=last_known,
                                latest_attempt=latest_attempt,
                                current_available=False)

    # A newer applicable attempt that is NOT usable supersedes the older value as
    # the *current* statement, even though the measured value is retained below.
    if _source_order(latest_attempt) > _source_order(current):
        ok, attempt_reason = _eligibility(latest_attempt, policy, now)
        if not ok:
            return FreshnessVerdict('UNAVAILABLE', attempt_reason,
                                    selected=None, last_known=last_known,
                                    latest_attempt=latest_attempt,
                                    current_available=False)

    if age_seconds(current.received_at_utc, now) < 0:
        return FreshnessVerdict('UNKNOWN', 'RECEIPT_IN_FUTURE', selected=None,
                                last_known=last_known,
                                latest_attempt=latest_attempt,
                                current_available=False)

    receipt_age = age_seconds(current.received_at_utc, now)
    window = policy.channel_window(current.measurement_type)
    if receipt_age <= window:
        return FreshnessVerdict('FRESH', 'RECENT_ELIGIBLE_MEASUREMENT',
                                selected=current, last_known=last_known,
                                latest_attempt=latest_attempt,
                                current_available=True)
    # R04: CP02-R2 resolves the ambiguity R1 left open. A STALE measurement is
    # historical context only. It remains ``selected`` so it is still reachable as
    # authorized history, and ``last_known`` keeps it after it ages out entirely --
    # but it is never presently available.
    return FreshnessVerdict('STALE', 'MEASUREMENT_EXPIRED', selected=current,
                            last_known=last_known, latest_attempt=latest_attempt,
                            current_available=False)
