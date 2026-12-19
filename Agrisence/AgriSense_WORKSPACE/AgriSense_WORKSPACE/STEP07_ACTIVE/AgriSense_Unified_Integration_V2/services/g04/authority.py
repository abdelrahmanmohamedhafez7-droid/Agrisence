"""G04 authority: operational permission is *required*, and a synthetic fixture says so.

GC-G04-S01-R1.2/R1.3 found that the S01 lifecycle silently skipped every authority check when no
authority object was supplied -- an unguarded operational bypass. This module closes it in the way
that keeps the difference visible:

* an **operational** action (acknowledge, resolve, mute, recipient registration/revocation,
  dispatch) requires an authority object. Absent authority is a refusal, not a pass;
* a **synthetic** authority (test fixtures, evidence harnesses) must declare itself synthetic. It
  works -- the tests need it -- but every audit row it writes carries
  ``authority_mode="synthetic-fixture"``, and an operational deployment that finds that mode in its
  audit trail is looking at test authority, not a person;
* a **real** authority is G01's accepted ``G01Authority``, used through its own ``require``.

Producer admission is separate and deliberate: a producer fact is not a person acting, so it is
authorized by the *producer contract* (a declared provenance label from a configured set) and
never by a human session. That is a guard, not a bypass: an unknown producer label is refused.
"""
from __future__ import annotations

from services.g04 import constants as C
from services.g04.errors import G04Refused

#: The declared producers whose facts G04 may admit (see constants.DEFAULT_PRODUCERS).
DEFAULT_PRODUCERS = C.DEFAULT_PRODUCERS

MODE_OPERATOR = "operator-authority"
MODE_SYNTHETIC = "synthetic-fixture"
MODE_PRODUCER = "producer-contract"


class G04Authority:
    """One authority, with its mode made explicit."""

    def __init__(self, authority, *, synthetic: bool = False, label: str | None = None) -> None:
        if authority is None:
            raise G04Refused(C.AUTHORITY_UNAVAILABLE,
                             "an operational G04 action requires an authority; refusing to "
                             "proceed without one")
        self._authority = authority
        self.synthetic = bool(synthetic)
        self.label = label or f"{type(authority).__name__}{'-synthetic' if synthetic else ''}"

    @property
    def mode(self) -> str:
        return MODE_SYNTHETIC if self.synthetic else MODE_OPERATOR

    def require(self, actor, permission: str, *, farm: str | None,
                plot: str | None) -> None:
        """Re-derive the permission from durable authority state. Never cached, never assumed."""
        if actor is None or not str(actor).strip():
            raise G04Refused(C.AUTHORITY_NOT_HELD, "an operational action needs a named actor")
        try:
            self._authority.require(actor, permission, farm=farm, plot=plot)
        except Exception as exc:                      # noqa: BLE001 - translated, not masked
            code = C.AUTHORITY_NOT_HELD
            if "revok" in str(exc).lower():
                code = "AUTHORITY_REVOKED"
            raise G04Refused(code, f"{permission} at {farm}/{plot}: {exc}") from exc

    def describe(self) -> dict:
        return {"mode": self.mode, "label": self.label, "synthetic": self.synthetic}


def as_actor(principal_id: str, session_id: str | None, *, synthetic: bool):
    """Rebuild the actor a dispatch revalidation must re-derive authority *from*.

    A synthetic fixture authority takes a plain principal label. G01's accepted authority takes a
    ``VerifiedActor`` and re-derives their memberships from durable state -- which is the whole
    point of revalidating at dispatch: an expired or revoked session is refused there, not assumed
    good because it was good when the alert was queued.
    """
    if synthetic:
        return principal_id
    from services.g01.identity import VerifiedActor

    return VerifiedActor(user_id=principal_id, session_id=session_id or "", domain="human")


class ProducerContract:
    """The declared producers whose facts G04 may admit, and how origin is *proven*.

    GC-G06-S01 CP02. A configured label used to be sufficient, which meant a caller could assert
    ``producer="g03-camera-lifecycle"`` and be believed. Now:

    * a **verified producer** (``VERIFIED_PRODUCERS``) must bring evidence that G04 re-derives from
      that producer's own durable record through the supplied ``verifier``; a label alone is
      ``PRODUCER_UNVERIFIED``;
    * an **unverifiable producer** (``UNVERIFIED_PRODUCERS``) is admitted as attention evidence only
      and is reported as unverified, so it can never support a healthy claim;
    * anything else is still ``PRODUCER_NOT_AUTHORIZED``.
    """

    def __init__(self, producers=DEFAULT_PRODUCERS) -> None:
        self.producers = tuple(producers)
        self.verified = tuple(p for p in C.VERIFIED_PRODUCERS if p in self.producers)
        self.unverified = tuple(p for p in C.UNVERIFIED_PRODUCERS if p in self.producers)

    def require(self, fact, *, evidence=None, verifier=None, strict: bool = True) -> str:
        producer = ((fact.provenance or {}).get("producer") or "").strip()
        if not producer:
            raise G04Refused(C.PRODUCER_NOT_AUTHORIZED,
                             "a producer fact must name the producer contract it came from")
        if producer not in self.producers:
            raise G04Refused(C.PRODUCER_NOT_AUTHORIZED,
                             f"{producer!r} is not a configured producer; G04 does not accept "
                             f"facts from unknown origins")
        if producer in self.verified:
            proof = evidence if evidence is not None else (fact.provenance or {}).get("evidence")
            if strict:
                if not proof:
                    raise G04Refused(C.PRODUCER_UNVERIFIED,
                                     f"{producer!r} is a verified producer: the label alone is not "
                                     f"proof of origin, and this fact carries no durable evidence")
                if verifier is None:
                    raise G04Refused(C.PRODUCER_UNVERIFIED,
                                     f"no verifier is wired for {producer!r}; refusing an unproven "
                                     f"fact")
            if proof and verifier is not None:
                verifier(producer, fact, proof)
        return producer

    def origin_state(self, producer: str, *, verified: bool) -> dict:
        return {"producer": producer,
                "origin": "durable-evidence" if verified else "unverified-label",
                "verifiable": producer in self.verified,
                "supports_healthy_claim": producer in self.verified}

    def describe(self) -> dict:
        return {"mode": MODE_PRODUCER, "producers": list(self.producers),
                "verified_producers": list(self.verified),
                "unverified_producers": list(self.unverified)}


__all__ = ["G04Authority", "ProducerContract", "as_actor", "DEFAULT_PRODUCERS", "MODE_OPERATOR",
           "MODE_SYNTHETIC", "MODE_PRODUCER"]
