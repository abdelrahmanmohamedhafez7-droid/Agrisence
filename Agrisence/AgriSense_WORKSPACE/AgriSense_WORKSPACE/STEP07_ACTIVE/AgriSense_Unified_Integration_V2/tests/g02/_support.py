"""Test support: a *real* allocation authority for the G02 controls.

Nothing here stubs authority. Each allocation gets an accepted G01 authority store
(``authority.sqlite3``) with a bootstrapped owner, a real session and real memberships,
because the S02 contract is that protected scheduled work is authorized by exactly that.
"""
from __future__ import annotations

import os

BOOTSTRAP_TOKEN = "g02-host-control-bootstrap-token-01"
PASSWORD = "correct-horse-battery-staple-g02"


def provision_authority(allocation: str) -> dict:
    """Create (once) the allocation's accepted authority and return the job grant."""
    from services.g01.identity import G01Authority

    # Explicit, not ``setdefault``: another control (or the operational gateway harness)
    # may legitimately have pointed the bootstrap token at its own value, and a test-support
    # helper that silently inherits it turns "bootstrap refused" into an unrelated failure.
    #
    # CP07: and *scoped*, because the token is read from the ambient environment by the
    # bootstrap call and by nothing else. Setting it for the whole process leaked a G02
    # token into any later suite that checks environment discipline (the G01 harness
    # restores "what was there before *it* ran", so a value left behind by us is
    # indistinguishable from a real misconfiguration). Explicit for the call, gone after it.
    previous_token = os.environ.get("AGRISENCE_G01_BOOTSTRAP_TOKEN")
    os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = BOOTSTRAP_TOKEN
    path = os.path.join(str(allocation), "authority.sqlite3")
    authority = G01Authority(path)
    from services.g01.identity import IdentityError
    try:
        try:
            authority.bootstrap_owner(username="owner", password=PASSWORD,
                                      authority_token=BOOTSTRAP_TOKEN)
        except IdentityError as exc:
            if "already exists" not in str(exc):
                raise
    finally:
        if previous_token is None:
            os.environ.pop("AGRISENCE_G01_BOOTSTRAP_TOKEN", None)
        else:
            os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = previous_token
    session = authority.authenticate("owner", PASSWORD)
    actor = authority.resolve_session(session)
    # Only the durable grant travels with the job; the scope travels with the job row.
    return {"grant": {"subject": actor.user_id, "authz_session": actor.session_id,
                      "mode": "advisory"},
            "authority": authority, "actor": actor, "allocation": str(allocation),
            "subject": actor.user_id, "session": actor.session_id}


def operational_authority(allocation: str, **kwargs):
    from services.g02.authz import OperationalAuthority
    return OperationalAuthority.from_allocation(str(allocation), **kwargs)


def add_operator(grant: dict, *, farm: str, plot: str | None = None,
                 username: str = "operator") -> dict:  # noqa: D401
    """A second real principal with a narrower membership (cross-tenant controls)."""
    return add_principal(grant, farm=farm, plot=plot, username=username, role="OPERATOR")


def add_principal(grant: dict, *, farm: str, plot: str | None = None,
                  username: str = "operator", role: str = "OPERATOR") -> dict:
    """A real enrolled principal with exactly one membership.

    ``farm="*"`` is the explicit allocation-wide membership the R2 correction distinguishes
    from a farm-only one; nothing here synthesizes a role that G01 does not define.
    """
    authority = grant["authority"]
    user_id = authority.enroll_user(grant["actor"], username=username, password=PASSWORD,
                                    farm=farm, plot=plot, role=role)
    token = authority.authenticate(username, PASSWORD)
    actor = authority.resolve_session(token)
    return {"grant": {"subject": user_id, "authz_session": actor.session_id,
                      "mode": "advisory"},
            "authority": authority, "actor": actor, "subject": user_id,
            "session": actor.session_id, "farm": farm, "plot": plot}


def sensor_reader(now=None, **overrides):
    """A labelled *fixture* reader for controls (never used by production).

    GC-G02 S03 / CP04: a scheduled irrigation occurrence no longer accepts readings in its
    payload, so a control that wants a reading supplies it through the same reader seam the
    worker composes. The items here deliberately carry no ``channel_id`` and no
    ``provenance``: they are unattributed fixtures, and the handler labels them
    ``synthetic_fixture`` rather than pretending they are station observations.
    """
    from datetime import datetime, timedelta, timezone

    from services.g02 import sensors

    moment = now or datetime.now(timezone.utc)
    values = {
        "soil_moisture": {"value": 18.0, "unit": "%VWC"},
        "water_level": {"value": 80.0, "unit": "%"},
    }
    for name, override in overrides.items():
        values[name] = override

    def read(measurement_type):
        spec = values.get(measurement_type)
        if spec is None:
            raise sensors.SensorUnavailable("SENSOR_CHANNEL_ABSENT", measurement_type)
        return {**spec, "quality": spec.get("quality", "ok"), "freshness": "FRESH",
                "observed_at": (moment - timedelta(minutes=2)).isoformat()}

    return read
