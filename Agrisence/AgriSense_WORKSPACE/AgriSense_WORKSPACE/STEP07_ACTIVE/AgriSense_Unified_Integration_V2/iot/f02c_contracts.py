"""F02-C projection contracts: typed policy, states and pure derivation.

This module never opens a path and never mutates anything. It is the mechanism; the
numerical values are an explicit synthetic test policy, not production defaults.
Production liveness and channel thresholds remain UNAPPROVED.
"""
from __future__ import annotations

from dataclasses import dataclass, field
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

    def channel_window(self, measurement_type: str | None) -> int:
        """Explicit per-type window; '*' only when the type is genuinely unknown."""
        if measurement_type is not None and measurement_type in self.channel_seconds:
            return self.channel_seconds[measurement_type]
        return self.channel_seconds['*']

    @property
    def usable(self) -> bool:
        return self.approved and self.qualification == 'synthetic_simulation'


# The only policy this checkpoint constructs. Explicitly synthetic.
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

    @property
    def identity(self) -> tuple:
        # The complete relevant event key. channel_id is included because this is a
        # candidate set that may in principle span channels; it is never used as a
        # tie-break inside a channel-scoped selection.
        return (self.boot_id, self.sequence, self.channel_id)


@dataclass(frozen=True)
class FreshnessVerdict:
    state: str
    reason: str
    selected: MeasurementCandidate | None = None
    last_known: MeasurementCandidate | None = None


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


def _eligible(candidate: MeasurementCandidate, policy: FreshnessPolicy,
              now: str) -> tuple[bool, str]:
    """Apply the accepted eligibility contract plus source-time limits."""
    if candidate.normalization_status == 'supported':
        if candidate.normalized_value is None or candidate.normalized_unit is None:
            return False, 'NO_ELIGIBLE_VALUE'
    elif candidate.normalization_status == 'raw_only':
        return False, 'NORMALIZATION_RAW_ONLY'
    elif candidate.normalization_status == 'unsupported':
        return False, 'NORMALIZATION_UNSUPPORTED'
    elif candidate.normalization_status == 'unknown':
        return False, 'NORMALIZATION_UNKNOWN'
    else:
        return False, 'NO_ELIGIBLE_VALUE'

    if candidate.observed_at_utc is None:
        # An eligible normalized value with no usable source instant cannot be
        # ordered or age-checked against source time.
        return False, 'NO_ELIGIBLE_VALUE'
    try:
        source_age = age_seconds(candidate.observed_at_utc, now)
    except PolicyError:
        return False, 'NO_ELIGIBLE_VALUE'
    if source_age < -policy.source_future_grace_seconds:
        return False, 'MEASUREMENT_OUTSIDE_SOURCE_WINDOW'
    if policy.source_age_limit_seconds and source_age > policy.source_age_limit_seconds:
        return False, 'MEASUREMENT_OUTSIDE_SOURCE_WINDOW'
    return True, 'RECENT_ELIGIBLE_MEASUREMENT'


def project_freshness(*, policy: FreshnessPolicy | None,
                      candidates: list[MeasurementCandidate],
                      authority_active: bool,
                      now: str) -> FreshnessVerdict:
    """Derive channel freshness and the currently usable measurement.

    Three facts are kept separate, as required:
      1. the latest *attempt* (any candidate, eligible or not);
      2. the latest *eligible usable* measurement;
      3. the historical last-known eligible value, which may remain displayable
         while the current value is unavailable.
    """
    if policy is None or not isinstance(policy, FreshnessPolicy) or not policy.usable:
        return FreshnessVerdict('UNKNOWN', 'THRESHOLD_POLICY_UNAPPROVED')
    if not authority_active:
        return FreshnessVerdict('UNAVAILABLE', 'AUTHORITY_NOT_ACTIVE')
    if not candidates:
        return FreshnessVerdict('UNKNOWN', 'NO_ACCEPTED_EVIDENCE')

    # Historical last-known: the newest eligible value ever, regardless of age.
    eligible = [(c, _eligible(c, policy, now)) for c in candidates]
    usable = [c for c, (ok, _) in eligible if ok]
    last_known = max(usable, key=_source_order) if usable else None

    if not usable:
        # Distinguish "we have evidence but none of it is usable" from "nothing".
        newest_attempt = max(candidates, key=_source_order)
        _, reason = _eligible(newest_attempt, policy, now)
        return FreshnessVerdict('UNAVAILABLE', reason, selected=None,
                                last_known=None)

    ordered = sorted(usable, key=_source_order, reverse=True)
    current = ordered[0]
    if len(ordered) > 1 and _source_ambiguous(current, ordered[1]):
        return FreshnessVerdict('UNAVAILABLE', 'AMBIGUOUS_MEASUREMENT_ORDER',
                                selected=None, last_known=last_known)

    window = policy.channel_window(current.measurement_type)
    if age_seconds(current.received_at_utc, now) < 0:
        return FreshnessVerdict('UNKNOWN', 'RECEIPT_IN_FUTURE', selected=None,
                                last_known=last_known)
    receipt_age = age_seconds(current.received_at_utc, now)
    if receipt_age <= window:
        return FreshnessVerdict('FRESH', 'RECENT_ELIGIBLE_MEASUREMENT',
                                selected=current, last_known=last_known)
    return FreshnessVerdict('STALE', 'MEASUREMENT_EXPIRED', selected=current,
                            last_known=last_known)
