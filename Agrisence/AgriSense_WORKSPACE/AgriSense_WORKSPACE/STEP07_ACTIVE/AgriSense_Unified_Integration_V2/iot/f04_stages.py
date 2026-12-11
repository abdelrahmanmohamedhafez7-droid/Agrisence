"""F04 rejection-stage vocabulary: attributable refusals.

WHY A STAGE IS NOT AN ERROR CODE
--------------------------------
"Rejected" is not evidence. A refusal is only usable if it names the *stage* that
refused, so a control can prove the intended cause rather than a neighbouring one.
A stale binding and a revoked credential both produce ``not_authorized`` from the
F02 ingress boundary — deliberately, so a caller cannot fingerprint the authority
chain. Internally, though, the gateway must still be able to say which *layer*
spoke:

* ``transport``  — the carrier declined; no authority was consulted;
* ``principal``  — the principal claim could not be expressed as an F02 principal;
* ``structure``  — the bytes are not an acceptable F01 message;
* ``authority``  — F01 structure was fine; durable F02 authority refused;
* ``domain``     — F02 accepted; the F03/domain layer refused;
* ``bridge``     — the gateway's own mapping refused;
* ``startup``    — a preflight predicate failed before any message was handled.

The stage is the gateway's attribution, never the device's. It is never derived
from anything the wire contains.
"""
from __future__ import annotations

from dataclasses import dataclass, field


#: Ordered outer-to-inner. The order is load-bearing: a message is attributed to
#: the outermost stage that refused it, because that is the first thing that had
#: to be true.
STAGES = (
    'startup',
    'transport',
    'principal',
    'structure',
    'authority',
    'bridge',
    'domain',
)

#: F02's own bounded refusal reasons, mapped to the stage that owns them. The
#: ingress deliberately does not enumerate *why* authority failed; these are the
#: only reasons it emits.
F02_REASON_TO_STAGE = {
    'protocol_or_structure': 'structure',
    'not_authorized': 'authority',
    'not_applicable': 'structure',
}


@dataclass(frozen=True)
class GatewayRefusal:
    """One attributable refusal, with enough detail to reproduce it.

    ``detail`` is for the operator. It must never contain a credential, a secret,
    an owner path or an enumeration of the authority chain.
    """

    stage: str
    reason: str
    detail: str = ''
    #: Which concrete boundary spoke (e.g. 'f02_ingress', 'f03_connected').
    boundary: str = ''
    #: True only when a durable write was attempted before the refusal. A refusal
    #: that wrote nothing is stronger, and the flag makes the difference visible.
    side_effect_attempted: bool = False
    #: Transport-vs-domain separation, spelled out rather than inferred from stage.
    verdict_class: str = 'domain'
    context: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.stage not in STAGES:
            raise ValueError(f'unknown refusal stage {self.stage!r}')
        if self.verdict_class not in ('transport', 'domain'):
            raise ValueError(
                f'verdict_class must be transport or domain, not {self.verdict_class!r}')

    def as_evidence(self) -> dict:
        return {
            'stage': self.stage,
            'reason': self.reason,
            'detail': self.detail,
            'boundary': self.boundary,
            'side_effect_attempted': self.side_effect_attempted,
            'verdict_class': self.verdict_class,
            'context': dict(self.context),
        }

    def __str__(self) -> str:
        tail = f' ({self.detail})' if self.detail else ''
        return f'{self.stage}:{self.reason}{tail}'


class GatewayRefused(Exception):
    """Raised when the gateway refuses before returning an outcome value.

    Carries the attributable stage so a control asserts the *cause* and not merely
    that something failed.
    """

    def __init__(self, refusal: GatewayRefusal):
        if not isinstance(refusal, GatewayRefusal):
            raise TypeError('GatewayRefused requires a GatewayRefusal')
        self.refusal = refusal
        super().__init__(str(refusal))

    @property
    def stage(self) -> str:
        return self.refusal.stage

    @property
    def reason(self) -> str:
        return self.refusal.reason


# --------------------------------------------------------------------------- #
# Preflight
# --------------------------------------------------------------------------- #
class StartupRefused(GatewayRefused):
    """A preflight predicate failed. Raised before any message is handled."""


@dataclass(frozen=True)
class PreflightObservation:
    """What the preflight actually established. Recorded, not merely asserted."""

    backend_root: str
    profile_resolved: bool
    profile_name: str
    environment: str
    transport_name: str
    transport_is_network_facing: bool
    clock_utc: str

    def as_evidence(self) -> dict:
        return {
            'backend_root': self.backend_root,
            'profile_resolved': self.profile_resolved,
            'profile_name': self.profile_name,
            'environment': self.environment,
            'transport_name': self.transport_name,
            'transport_is_network_facing': self.transport_is_network_facing,
            'clock_utc': self.clock_utc,
        }
