"""G01 resource ownership enforcement for resource-bearing API routes.

This is the seam Central required in GC-S06 §2: classification is not
authorization, so a route that names a farm, plot, crop session, device or
operation must be authorized against **server-established** ownership before any
data is selected, counted, paginated or mutated.

What is reused (nothing competing is created)
---------------------------------------------
* ``G01Authority`` memberships are the only ownership authority. There is no
  second tenant store.
* The existing farm/plot scope representations already carried by the
  application (``_buffer_for``, ``resource_key(farm, plot)``,
  ``vent_sim`` scope fields) are the resource identity. Ownership of an
  operation/override/state record is the scope persisted **with the record**,
  never the scope the caller types.
* ``api_scope.authority().require`` performs the authoritative, audited check.

Rules
-----
* A caller-supplied farm, plot, tenant, crop session or operation identifier is
  never authority. It is either matched against a membership or refused.
* Record detail is authorized by resolving the *record's* scope and comparing it
  with the caller's memberships; a record outside the caller's scope is reported
  as an indistinguishable ``404`` so its existence is not disclosed.
* List/count/accounting/export are authorized by constraining the record set
  **before** the response is built, never by filtering afterwards.
* An ambiguous legacy scope (no farm declared) is refused for a non-global
  principal instead of silently reading the default buffer.
"""
from __future__ import annotations

from contextvars import ContextVar

from fastapi import HTTPException

from services.g01.api_scope import authority
from services.g01.identity import AuthorizationDenied, VerifiedActor

#: The verified actor of the request currently being served. The route middleware
#: sets it; handlers never read identity from a header, body or query parameter.
CURRENT_ACTOR: ContextVar[VerifiedActor | None] = ContextVar(
    "g01_current_actor", default=None)


def set_current_actor(actor: VerifiedActor | None):
    return CURRENT_ACTOR.set(actor)


def reset_current_actor(token) -> None:
    CURRENT_ACTOR.reset(token)


def actor_of(request=None) -> VerifiedActor:
    """The verified actor, or a fail-closed refusal."""
    if request is not None:
        actor = getattr(request.state, "g01_actor", None)
        if actor is not None:
            return actor
    actor = CURRENT_ACTOR.get()
    if actor is None:
        raise HTTPException(status_code=401,
                            detail="a verified session is required for this resource")
    return actor


def _norm(value):
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    text = value.strip().lower()
    return text or None


def scopes(actor: VerifiedActor) -> set[tuple[str | None, str | None]]:
    return {(_norm(f), _norm(p)) for (f, p, _role) in actor.memberships}


def is_global(actor: VerifiedActor) -> bool:
    """A principal whose membership is the global ``*`` scope."""
    return any(f == "*" for (f, _p) in scopes(actor))


def covers(actor: VerifiedActor, farm, plot) -> bool:
    """Does a membership of *actor* cover this concrete resource scope?

    Coverage is **directional** (GC-S07 §4, demonstrated by Central):

    * a global ``*`` membership covers every scope;
    * a farm-wide membership ``(farm, None)`` covers that farm *and* any plot of
      it — an explicitly farm-wide grant stays legitimate;
    * a plot membership ``(farm, plot)`` covers exactly that plot and **never**
      the farm-wide scope, so a plot-specific grant cannot silently broaden into
      "all plots of the farm" by omitting the plot;
    * an absent plot on the *requested* side is only covered by a farm-wide or
      global membership, never by a plot-specific one.
    """
    farm, plot = _norm(farm), _norm(plot)
    if farm is None:
        return False
    if is_global(actor):
        return True
    for (f, p) in scopes(actor):
        if f != farm:
            continue
        if p is None:                       # explicit farm-wide grant
            return True
        if plot is not None and p == plot:  # exact plot grant
            return True
    return False


def admit_scope(permission: str, farm, plot, *, actor: VerifiedActor | None = None,
                status_code: int = 403) -> VerifiedActor:
    """Authorize a caller-declared scope for a *new* operation or a read.

    The declared scope is checked against membership and then against the
    authoritative role matrix; it is admitted only as a **request** to act on
    that scope, never as proof of ownership of an existing record.
    """
    actor = actor or actor_of()
    farm_n, plot_n = _norm(farm), _norm(plot)
    if farm_n is None and plot_n is None:
        # no declared scope: only a global principal may read the global lane
        if not is_global(actor):
            raise HTTPException(
                status_code=status_code,
                detail="an explicit farm scope is required; the default scope is "
                       "not available to a farm-scoped principal")
        farm_n = "*"
    if farm_n is not None and farm_n != "*" and not covers(actor, farm_n, plot_n):
        raise HTTPException(
            status_code=status_code,
            detail="the caller is not a member of the requested farm/plot scope")
    try:
        authority().require(actor, permission, farm=farm_n, plot=plot_n)
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
    return actor


def admit_record(permission: str, record, *, actor: VerifiedActor | None = None,
                 not_found: str = "unknown resource") -> VerifiedActor:
    """Authorize access to an **existing** record by the scope stored on it."""
    actor = actor or actor_of()
    farm = record.get("farm") if isinstance(record, dict) else getattr(record, "farm", None)
    plot = record.get("plot") if isinstance(record, dict) else getattr(record, "plot", None)
    if not is_global(actor) and not covers(actor, farm, plot):
        # indistinguishable from a nonexistent record
        raise HTTPException(status_code=404, detail=not_found)
    try:
        authority().require(actor, permission, farm=_norm(farm), plot=_norm(plot))
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return actor


def record_scope(record) -> tuple[str | None, str | None]:
    if isinstance(record, dict):
        return record.get("farm"), record.get("plot")
    return getattr(record, "farm", None), getattr(record, "plot", None)


def allowed_scopes(actor: VerifiedActor | None = None) -> tuple[bool, tuple]:
    """The authoritative scope population for a data-selection constraint.

    Returns ``(is_global, ((farm, plot), ...))`` so a store can constrain its own
    query instead of returning every tenant's rows for later filtering.
    """
    actor = actor or actor_of()
    # fresh authoritative membership: a revocation that commits before this
    # selection is observed, and nothing is selected from a stale snapshot
    memberships = authority().fresh_memberships(actor)
    global_scope = any((f or "") == "*" for (f, _p, _r) in memberships)
    return global_scope, tuple(sorted((f or "", p or "") for (f, p, _r) in memberships))


def selection_constraints(actor: VerifiedActor | None = None):
    """``(is_global, ((farm, plot|None), ...))`` for a source-level constraint.

    A farm-wide membership yields ``(farm, None)`` so the store selects every
    authorized plot of that farm; a plot membership yields its exact plot.
    """
    actor = actor or actor_of()
    memberships = authority().fresh_memberships(actor)
    global_scope = any((f or "") == "*" for (f, _p, _r) in memberships)
    constraints = tuple(sorted({((f or "").strip().lower(),
                                  ((p or "").strip().lower() or None))
                                 for (f, p, _r) in memberships}))
    return global_scope, constraints


def resource_keys_for(scopes_now) -> list[str]:
    """Canonical ``resource_key`` values for a scope population."""
    from services.pump_simulation import resource_key
    keys = []
    for farm, plot in scopes_now:
        try:
            keys.append(resource_key(farm or None, plot or None))
        except Exception:
            continue
    return sorted(set(keys))


def split_resource_key(encoded):
    """Decode a canonical resource key back to ``(farm, plot)`` for admission."""
    import json
    text = encoded[3:] if isinstance(encoded, str) and encoded.startswith("v1:") else encoded
    try:
        payload = json.loads(text)
    except Exception:
        return None, None
    if isinstance(payload, dict):
        return payload.get("farm"), payload.get("plot")
    if isinstance(payload, (list, tuple)) and len(payload) == 2:
        return payload[0], payload[1]
    return None, None


def filter_records(records, *, actor: VerifiedActor | None = None):
    """Constraint applied *before* count/pagination, not a display filter."""
    actor = actor or actor_of()
    if is_global(actor):
        return list(records)
    out = []
    for record in records:
        farm, plot = record_scope(record)
        if covers(actor, farm, plot):
            out.append(record)
    return out


def require_declared_match(record, farm, plot, *, not_found: str) -> None:
    """A declared scope must equal the scope stored on the record.

    This is the nested/substitution control: naming an authorized farm never
    authorizes a record that belongs to another farm or plot.
    """
    r_farm, r_plot = _norm(record_scope(record)[0]), _norm(record_scope(record)[1])
    if _norm(farm) != r_farm:
        raise HTTPException(status_code=404, detail=not_found)
    if _norm(plot) is not None and _norm(plot) != r_plot:
        raise HTTPException(status_code=404, detail=not_found)
