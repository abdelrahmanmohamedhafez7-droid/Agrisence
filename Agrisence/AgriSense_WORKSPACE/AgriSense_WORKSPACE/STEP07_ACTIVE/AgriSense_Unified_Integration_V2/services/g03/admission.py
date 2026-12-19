"""Capture admission: the G02 durable request is the authority, the clock is trusted.

``admit`` answers one question: *may this exact capture identity be turned into an image right
now, for this scope, on behalf of a principal that still holds camera authority?* It answers
it from durable state only -- the G02 request row, its recorded five-field binding, and a G01
re-derivation performed at execution time, which is what makes a revocation effective.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone

import rfc8785

from services.g03.constants import (
    AUTHORITY_NOT_HELD,
    GUARD_NOT_ACQUIRED,
    AUTHORITY_REVOKED,
    BINDING_FIELDS_INCOMPLETE,
    BINDING_MISMATCH,
    CAPTURE_EXPIRED,
    CAPTURE_IDENTITY_MISMATCH,
    CAPTURE_BINDING_FIELDS,
    REQUEST_NOT_PENDING,
    SCOPE_MISMATCH,
)
from services.g03.errors import G03Refused, G03Unavailable


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class TrustedClock:
    """A clock G03 is allowed to authorize with. Caller-supplied times never qualify."""

    now: object = utc_now

    def utc(self) -> datetime:
        moment = self.now()
        if not isinstance(moment, datetime) or moment.tzinfo is None:
            raise G03Unavailable("UNTRUSTED_CLOCK",
                                 "the trusted clock must return an offset-aware datetime")
        return moment.astimezone(timezone.utc)


@dataclass(frozen=True)
class MutableClock:
    """A deterministic clock for controls: expiry between admission and commit, exactly."""

    instant: datetime

    def utc(self) -> datetime:
        return self.instant.astimezone(timezone.utc)

    def __call__(self) -> datetime:
        return self.utc()

    def advance(self, seconds: float) -> "MutableClock":
        from datetime import timedelta

        return MutableClock(self.instant + timedelta(seconds=seconds))


@dataclass(frozen=True)
class CaptureAdmission:
    """The verified right to produce one stored image for one capture."""

    capture_id: str
    job_id: str
    request_id: str
    scope: dict
    binding: dict
    binding_digest: str
    expires_at: datetime
    subject: str
    session: str
    mode: str
    request_contract_version: str | None
    resource: str | None = None
    extra: dict = field(default_factory=dict)

    def describe(self) -> dict:
        """A public description: no session, no lease credential."""
        return {"capture_id": self.capture_id, "job_id": self.job_id,
                "request_id": self.request_id, "scope": dict(self.scope),
                "binding_digest": self.binding_digest,
                "expires_at": self.expires_at.isoformat(),
                "mode": self.mode}


def binding_digest(binding: dict) -> str:
    """The canonical digest of a binding. The one function anyone may use for it."""
    return hashlib.sha256(rfc8785.dumps(_canonical(binding))).hexdigest()


def _canonical(value):
    if isinstance(value, dict):
        return {str(key): _canonical(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    return value


def _parse_utc(text: str) -> datetime:
    if not isinstance(text, str) or not text.strip():
        raise G03Refused(CAPTURE_EXPIRED,
                         "the durable binding carries no absolute expiry; an absent expiry is "
                         "not an infinite one")
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise G03Refused(CAPTURE_EXPIRED, "the durable expiry has no explicit offset")
    return moment.astimezone(timezone.utc)


def _permission_for_camera(mode: str | None) -> str:
    """Reuse G02's single declaration of what a camera occurrence needs."""
    from services.g02 import authz

    permission = authz.permission_for("camera.capture.request", mode or "monitor")
    if permission is None:
        raise G03Refused(AUTHORITY_NOT_HELD,
                         f"no accepted permission is declared for camera mode {mode!r}")
    return permission


def admit(source, *, request_id: str | None = None, capture_id: str | None = None,
          binding: dict, clock: TrustedClock, authority, permission: str | None = None,
          connection=None) -> CaptureAdmission:
    """Verify one capture against durable scheduler state and live G01 authority."""
    if not isinstance(binding, dict):
        raise G03Refused(BINDING_FIELDS_INCOMPLETE, "the caller supplied no binding at all")
    missing = [name for name in CAPTURE_BINDING_FIELDS if name not in binding]
    if missing:
        raise G03Refused(BINDING_FIELDS_INCOMPLETE,
                         f"the caller's binding is missing {sorted(missing)}")

    request = source.request(request_id, capture_id=capture_id)
    durable = request["binding"]
    if not durable:
        raise G03Refused(BINDING_MISMATCH,
                         "the durable request carries no capture binding; G03 cannot invent one")
    if request["state"] != "pending_consumer":
        raise G03Refused(REQUEST_NOT_PENDING,
                         f"the durable request is {request['state']!r}, so it is not awaiting a "
                         f"consumer")

    # 1. every one of the five fields must correspond, to the value G02 recorded
    differences = [name for name in CAPTURE_BINDING_FIELDS
                   if _canonical(binding[name]) != _canonical(durable.get(name))]
    if differences:
        raise G03Refused(BINDING_MISMATCH,
                         f"binding fields disagree with durable state: {differences}")

    # 2. the capture identity is server-derived, and the request must agree with the job
    job = source.job(request["job_id"])
    expected_identity = f"capture:{job['job_id']}"
    if not (durable["capture_id"] == request["capture_identity"] == expected_identity):
        raise G03Refused(CAPTURE_IDENTITY_MISMATCH,
                         "the capture identity is not the identity G02 derived from the job")

    # 3. scope correspondence, from the job row (never from the caller's binding)
    scope = dict(durable.get("resource_scope") or {})
    if scope.get("farm") != job["farm"] or scope.get("plot") != job["plot"]:
        raise G03Refused(SCOPE_MISMATCH,
                         "the binding scope is not the scope of the durable job")

    # 4. absolute expiry, against the trusted clock only
    expires_at = _parse_utc(durable["expires_at"])
    if clock.utc() > expires_at:
        raise G03Refused(CAPTURE_EXPIRED,
                         f"the capture expired at {expires_at.isoformat()}")

    # 5. execution-time authority: the principal recorded on the job must still hold it
    if authority is None:
        raise G03Unavailable("NO_TRUSTED_AUTHORITY",
                             "no G01 authority is composed; a capture may not be admitted "
                             "without one")
    from services.g01.identity import AuthorizationDenied, VerifiedActor

    actor = VerifiedActor(user_id=job["subject"], session_id=job["authz_session"],
                          domain="human")
    needed = permission or _permission_for_camera(job["mode"])
    import sqlite3 as _sqlite3

    try:
        if connection is not None:
            # GC-G03-S02: the caller holds the accepted G01 writer exclusion, so it cannot
            # open a second writing connection -- its audit insert would wait for a lock it
            # itself holds. ``revalidate`` is the accepted entry point for exactly this
            # position: an authoritative read, performed on the excluded connection.
            authority.revalidate(actor, needed, connection=connection, farm=job["farm"],
                                 plot=job["plot"])
        else:
            authority.require(actor, needed, farm=job["farm"], plot=job["plot"])
    except AuthorizationDenied as exc:
        message = str(exc)
        code = AUTHORITY_REVOKED if "revok" in message else AUTHORITY_NOT_HELD
        raise G03Refused(code, f"{needed} at {job['farm']}/{job['plot']}: {message}") from exc
    except _sqlite3.OperationalError as exc:
        # GC-G03-S02: a busy authority store is a refusal with a stated cause, not a leaked
        # driver error. The caller may not proceed on an authorization it could not read.
        raise G03Refused(GUARD_NOT_ACQUIRED,
                         f"the G01 authority store could not be read for {needed!r} at "
                         f"{job['farm']}/{job['plot']}: {exc}") from exc

    return CaptureAdmission(
        capture_id=durable["capture_id"], job_id=job["job_id"],
        request_id=request["request_id"], scope=scope, binding=dict(durable),
        binding_digest=binding_digest(durable), expires_at=expires_at,
        subject=job["subject"], session=job["authz_session"], mode=job["mode"],
        request_contract_version=request["contract_version"], resource=job["resource"])


__all__ = ["CaptureAdmission", "MutableClock", "TrustedClock", "admit", "binding_digest",
           "utc_now"]
