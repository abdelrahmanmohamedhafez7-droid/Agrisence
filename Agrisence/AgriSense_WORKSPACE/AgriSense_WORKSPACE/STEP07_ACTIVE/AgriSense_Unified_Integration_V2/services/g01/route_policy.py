"""G01 route classification and enforcement for every registered route.

The middleware here runs on the real application. It matches the request
against the application's actual route table, looks the matched route up in
:data:`POLICY`, and refuses the request unless the policy allows it. A route
that is not explicitly classified is **denied** — that is how a newly
registered, unclassified route is detected instead of silently exposed.

Classes
-------
``PUBLIC_EXPLICIT``
    Reachable without authentication, with a written justification. Limited to
    liveness and API schema; never protected data.
``HUMAN_AUTHENTICATED``
    Requires a verified server-side session (any role).
``HUMAN_RESOURCE_SCOPED``
    Requires a verified session *and* a farm/plot the actor is a member of. When
    the resource scope is carried in a query parameter the middleware enforces
    it; scopes carried in a body are enforced by the handler through
    ``api_scope.require_farm``.
``DEVICE_AUTHORITY``
    A device/internal credential domain, not a human session. These keep their
    existing fail-closed shared-secret behaviour; they are **not** converted to
    human authentication and are listed as residual device-binding work.
``DISABLED_PENDING_QUALIFICATION``
    Not usable in this checkpoint.

Identity always comes from the verified session, never from a header, query
parameter or body field naming a user, farm or role.
"""
from __future__ import annotations

from fastapi import HTTPException
from starlette.responses import JSONResponse

from services.g01 import resource_scope
from services.g01.api_scope import authority
from services.g01.identity import AuthenticationFailed, AuthorizationDenied

PUBLIC_EXPLICIT = "PUBLIC_EXPLICIT"
HUMAN_AUTHENTICATED = "HUMAN_AUTHENTICATED"
HUMAN_RESOURCE_SCOPED = "HUMAN_RESOURCE_SCOPED"
DEVICE_AUTHORITY = "DEVICE_AUTHORITY"
TRUSTED_INTERNAL_ENFORCED = "TRUSTED_INTERNAL_ENFORCED"
HUMAN_PERMISSION_ENFORCED = "HUMAN_PERMISSION_ENFORCED"

#: Sentinel meaning "the permission is checked unscoped here; the handler binds
#: the check to the farm/plot scope stored on the actual resource".
ANY_SCOPE = None

#: ``(method, template) -> (permission, farm scope)`` for permission-enforced routes
REQUIRED_PERMISSION: dict[tuple[str, str], tuple[str, str]] = {}
DISABLED_PENDING_QUALIFICATION = "DISABLED_PENDING_QUALIFICATION"

#: ``(METHOD, route template) -> (class, justification)``
POLICY: dict[tuple[str, str], tuple[str, str]] = {}

#: Query parameters that carry a resource scope and are therefore enforced.
SCOPE_QUERY_PARAMS = ("farm", "plot")


def _set(methods, template, kind, why):
    for method in methods.split():
        POLICY[(method, template)] = (kind, why)


# -- public ---------------------------------------------------------------- #
_set("GET", "/", PUBLIC_EXPLICIT, "service banner; no data")
_set("GET", "/health", PUBLIC_EXPLICIT, "liveness probe; no data")
_set("GET", "/api/v1/health", PUBLIC_EXPLICIT, "liveness probe; no data")
_set("GET", "/docs", PUBLIC_EXPLICIT, "API schema")
_set("GET", "/docs/oauth2-redirect", PUBLIC_EXPLICIT, "API schema helper")
_set("GET", "/openapi.json", PUBLIC_EXPLICIT, "API schema")
_set("GET", "/redoc", PUBLIC_EXPLICIT, "API schema")
_set("POST", "/api/v1/g01/sessions", PUBLIC_EXPLICIT,
     "login endpoint; it is the only way to obtain a session")

# -- governed identity routes (their own dependencies also apply) ---------- #
_set("GET", "/api/v1/g01/me", HUMAN_AUTHENTICATED, "own principal only")
_set("DELETE", "/api/v1/g01/sessions/current", HUMAN_AUTHENTICATED, "own session only")
# UX-CP02-A: self-service account surface. Both act on the session's own principal and take
# no user id, so the identity relationship *is* the authorization; nothing else is granted.
_set("GET", "/api/v1/g01/me/capabilities", HUMAN_AUTHENTICATED,
     "own principal only; derived from the authority's own permission matrix")
_set("POST", "/api/v1/g01/me/password", HUMAN_AUTHENTICATED,
     "own credential only; current password re-verified by the authority, other sessions ended")
# UX-CP02-B: the farm and plot record. Reading is scoped to the caller's memberships in
# the handler; writing is authorized inside the domain per farm, which is stricter than
# a route-level grant because the farm is not known until the request is read.
_set("GET", "/api/v1/g01/farms", HUMAN_AUTHENTICATED,
     "membership-scoped in the handler; an undescribed farm is reported as undescribed")
_set("PUT", "/api/v1/g01/farms/{farm_id}", HUMAN_AUTHENTICATED,
     "owner-only via dependency; describing a farm grants nothing")
_set("PUT", "/api/v1/g01/farms/{farm_id}/plots/{plot_id}", HUMAN_AUTHENTICATED,
     "farm-scoped crops:write inside the domain; '*' is refused as an entity id")
_set("POST", "/api/v1/g01/users", HUMAN_AUTHENTICATED, "owner-only via dependency")
_set("POST", "/api/v1/g01/memberships", HUMAN_AUTHENTICATED,
     "owner-only via dependency; scope from the membership:manage grant on the farm")
_set("POST", "/api/v1/g01/memberships/{membership_id}/role", HUMAN_AUTHENTICATED,
     "owner-only via dependency; target scope read from the stored membership")
_set("POST", "/api/v1/g01/memberships/{membership_id}/revoke", HUMAN_AUTHENTICATED,
     "owner-only via dependency")
_set("POST", "/api/v1/g01/devices", HUMAN_AUTHENTICATED, "owner-only via dependency")
_set("GET", "/api/v1/g01/audit", HUMAN_AUTHENTICATED, "owner-only via dependency")
_set("POST", "/api/v1/g01/devices/bindings", HUMAN_AUTHENTICATED,
     "owner-only via dependency; binds an existing device identity, mints nothing")
_set("POST", "/api/v1/g01/devices/bindings/{binding_id}/revoke", HUMAN_AUTHENTICATED,
     "owner-only via dependency")

# -- device / internal credential domain ----------------------------------- #
_set("PUT", "/api/v1/irrigation/state", DEVICE_AUTHORITY,
     "trusted adapter shared secret; device domain under D04")
_set("POST", "/api/v1/irrigation/confirmed-dose", DEVICE_AUTHORITY,
     "trusted adapter shared secret; device domain under D04")
# GC-S05 §2: the ingestion handlers established no credential boundary. They are
# now enforced here by the existing fail-closed internal-adapter mechanism, so a
# request without the configured secret is refused before any buffer mutation.
# This is a trusted *internal adapter* boundary, not a device principal identity:
# binding ingestion to the F04 wire-credential lifecycle is still outstanding and
# is not claimed.
_set("POST", "/api/v1/readings", TRUSTED_INTERNAL_ENFORCED,
     "sensor ingestion via trusted internal adapter; no device principal claimed")
_set("POST", "/api/v1/readings/batch", TRUSTED_INTERNAL_ENFORCED,
     "batch ingestion via trusted internal adapter")
_set("DELETE", "/api/v1/readings", TRUSTED_INTERNAL_ENFORCED,
     "buffer reset via trusted internal adapter")

# UX-CP03-A: the read surface over accepted sensor history. Not ingestion: this route only
# reads, and the handler admits the requested farm/plot through `resource_scope.admit_scope`
# against the caller's memberships before a single row is fetched. A resource-scoped read
# rather than a route-level grant, because the scope is the point of the request.
_set("GET", "/api/v1/observations", HUMAN_RESOURCE_SCOPED,
     "accepted sensor history for one concrete farm/plot; scope admitted in the handler, "
     "'*' refused as an identity")

# -- authenticated reads ---------------------------------------------------- #
_reads = (
    ("/api/v1/components", "component inventory"),
    ("/api/v1/config", "runtime configuration"),
    ("/api/v1/guidance/coverage", "coverage inventory"),
    ("/api/v1/integration/status", "integration status"),
    ("/api/v1/iot/contracts", "device contracts"),
    ("/api/v1/iot/status", "device status"),
    ("/api/v1/irrigation/state", "irrigation history"),
    ("/api/v1/models", "model inventory"),
    ("/api/v1/models/crops", "crop model routing"),
    ("/api/v1/models/registry", "model registry"),
    ("/api/v1/profiles/crops", "crop profiles"),
    ("/api/v1/profiles/crops/{crop_id}", "crop profile"),
    ("/api/v1/providers", "provider inventory"),
    ("/api/v1/sensors/mapping", "sensor mapping"),
    ("/api/v1/sensors/registry", "sensor registry"),
    ("/api/v1/pump-simulation/accounting", "operational history"),
    ("/api/v1/pump-simulation/operations", "operational history"),
    ("/api/v1/pump-simulation/operations/{operation_id}", "operational history"),
    ("/api/v1/vent-simulation/operations/{operation_id}", "operational history"),
    ("/api/v1/vent-simulation/overrides", "operational history"),
    ("/api/v1/vent-simulation/overrides/{override_id}", "operational history"),
    ("/api/v1/vent-simulation/state", "simulation state"),
    ("/api/v1/workflow/dependencies", "workflow metadata"),
    ("/api/v1/workflow/plan", "workflow metadata"),
    ("/api/v1/image-guidance/{crop_type}", "guidance text"),
)
for _template, _why in _reads:
    _set("GET", _template, HUMAN_AUTHENTICATED, _why)

# -- authenticated mutations ------------------------------------------------ #
_mutations = (
    ("POST", "/api/v1/cycle", "monitoring cycle"),
    ("POST", "/api/v1/disease/predict", "model inference"),
    ("POST", "/api/v1/pre-planting/evaluate", "rule evaluation"),
    ("POST", "/api/v1/rules/5/evaluate", "rule evaluation"),
    ("POST", "/api/v1/models/reload", "asset reload"),
    ("PUT", "/api/v1/models/crops/{crop_id}", "asset mutation"),
    ("DELETE", "/api/v1/models/crops/{crop_id}", "asset mutation"),
    ("POST", "/api/v1/profiles/reload", "asset reload"),
    ("PUT", "/api/v1/profiles/crops/{crop_id}", "asset mutation"),
    ("DELETE", "/api/v1/profiles/crops/{crop_id}", "asset mutation"),
    ("PUT", "/api/v1/sensors/registry/{sensor_id}", "asset mutation"),
    ("DELETE", "/api/v1/sensors/registry/{sensor_id}", "asset mutation"),
    ("POST", "/api/v1/sensors/reload", "asset reload"),
    ("POST", "/api/v1/pump-simulation/operations", "simulation mutation"),
    ("POST", "/api/v1/pump-simulation/operations/{operation_id}/transitions",
     "simulation mutation"),
    ("POST", "/api/v1/vent-simulation/evaluate", "simulation mutation"),
    ("POST", "/api/v1/vent-simulation/initialize", "simulation mutation"),
    ("POST", "/api/v1/vent-simulation/operations", "simulation mutation"),
    ("POST", "/api/v1/vent-simulation/operations/{operation_id}/safety",
     "simulation mutation"),
    ("POST", "/api/v1/vent-simulation/operations/{operation_id}/transitions",
     "simulation mutation"),
    ("POST", "/api/v1/vent-simulation/overrides", "simulation mutation"),
    ("POST", "/api/v1/vent-simulation/overrides/{override_id}/release",
     "simulation mutation"),
)
for _method, _template, _why in _mutations:
    _set(_method, _template, HUMAN_AUTHENTICATED, _why)


def _enforce(method, template, permission, why, farm="*"):
    """A protected mutation that requires a specific permission, not just a session."""
    POLICY[(method, template)] = (HUMAN_PERMISSION_ENFORCED, why)
    REQUIRED_PERMISSION[(method, template)] = (permission, farm)


# GC-G02 S02 / CP06: the scoped scheduler interface. Status is readable by any verified
# member of the scope (the handler filters to that scope); schedule operations require an
# operational write permission and are additionally scope-admitted by the handler.
_set("GET", "/api/v1/g02/scheduler/status", HUMAN_AUTHENTICATED,
     "durable scheduler state, filtered to the caller's own scope")
# Scope is admitted in the handler against the *request's* farm/plot (the accepted
# vent/pump pattern): a wildcard policy entry would silently make every schedule
# operation Owner-only, which is neither the intent nor a scope check.
_set("POST", "/api/v1/g02/scheduler/schedules", HUMAN_AUTHENTICATED,
     "schedule definition creation/revision; the family/mode permission is admitted per "
     "scope in the handler, against the existing identity when one exists")
_set("POST", "/api/v1/g02/scheduler/schedules/{schedule_id}/enabled", HUMAN_AUTHENTICATED,
     "schedule enablement; the identity's own family/mode permission is admitted per scope "
     "in the handler")


# GC-M4-B05-S01-R1 (R1.3): the capture (G03) and alert (G04) adapters.
#
# The domain services already decide everything that matters; these entries decide what a
# *session* may reach. Reads require a verified session and are bound to the stored
# record's own farm/plot in the handler (`resource_scope.admit_scope` /
# `allowed_scopes`), because the scope of a capture or an alert is a property of the
# record, not of the request. Writes are permission-enforced with `ANY_SCOPE` and bound in
# the handler, the same shape as the workflow and vent routes: the middleware proves the
# permission is held somewhere, and the handler proves it is held *here*.
_set("GET", "/api/v1/captures/requests", HUMAN_AUTHENTICATED,
     "pending capture requests, filtered to the caller's own scope")
_set("GET", "/api/v1/captures/history", HUMAN_AUTHENTICATED,
     "the scope's durable capture records — crop binding, receipt digest and job state")
_set("GET", "/api/v1/captures/{capture_id}", HUMAN_AUTHENTICATED,
     "durable capture receipt and inference status, bound to the receipt's own scope")
for _template, _permission, _why in (
        ("/api/v1/captures", "assets:write",
         "an upload is the capture effect: it writes a durable receipt inside the allocation"),
        ("/api/v1/captures/{capture_id}/inference", "assets:write",
         "running the registered inference job spends an execution on a durable capture")):
    _enforce("POST", _template, _permission, _why, farm=ANY_SCOPE)

# UX-CP05 P0-4: the direct-analysis boundary. It writes nothing, but it does spend a model
# execution on a frame the caller supplied, so it is not a free read: the caller must hold
# the capture-write permission on the scope they name. The environment and the crop are read
# from the farm's own records inside the handler, never from the request.
_enforce("POST", "/api/v1/captures/direct-analysis", "assets:write",
         "a direct analysis spends an execution on the plot's pinned model", farm=ANY_SCOPE)

_set("GET", "/api/v1/alerts", HUMAN_AUTHENTICATED,
     "G04 alerts, filtered to the caller's own scope from the authority")
_set("GET", "/api/v1/alerts/summary", HUMAN_AUTHENTICATED,
     "G04 counts and audit head, filtered to the caller's own scope")
_set("GET", "/api/v1/alerts/{alert_id}", HUMAN_AUTHENTICATED,
     "one alert; an id outside the caller's scope answers exactly like an unknown id")
for _template, _why in (
        ("/api/v1/alerts/sync",
         "admitting producer facts writes durable alert and incident rows"),
        ("/api/v1/alerts/{alert_id}/acknowledge", "acknowledgement is an operational act"),
        ("/api/v1/alerts/{alert_id}/resolve", "resolution is an operational act with evidence")):
    _enforce("POST", _template, "alerts:act", _why, farm=ANY_SCOPE)

# UX-CP05-A: the team listing is administrative state -- it names who may act where -- so it
# is an owner's read, checked against the scope it names in the handler.
_enforce("GET", "/api/v1/g01/users", "membership:manage",
         "who may act in a scope is administrative state", farm=ANY_SCOPE)

_enforce("GET", "/api/v1/notifications", "notifications:manage",
         "the notification outbox is administrative state", farm=ANY_SCOPE)


# GC-S05 §2A: authentication alone is not authorization to mutate global assets.
for _method, _template in (
        ("POST", "/api/v1/models/reload"),
        ("PUT", "/api/v1/models/crops/{crop_id}"),
        ("DELETE", "/api/v1/models/crops/{crop_id}"),
        ("POST", "/api/v1/profiles/reload"),
        ("PUT", "/api/v1/profiles/crops/{crop_id}"),
        ("DELETE", "/api/v1/profiles/crops/{crop_id}"),
        ("PUT", "/api/v1/sensors/registry/{sensor_id}"),
        ("DELETE", "/api/v1/sensors/registry/{sensor_id}"),
        ("POST", "/api/v1/sensors/reload")):
    _enforce(_method, _template, "assets:write", "global asset mutation")

for _method, _template in (
        ("POST", "/api/v1/pump-simulation/operations"),
        ("POST", "/api/v1/pump-simulation/operations/{operation_id}/transitions"),
        ("POST", "/api/v1/vent-simulation/operations"),
        ("POST", "/api/v1/vent-simulation/operations/{operation_id}/transitions"),
        ("POST", "/api/v1/vent-simulation/operations/{operation_id}/safety"),
        ("POST", "/api/v1/vent-simulation/overrides"),
        ("POST", "/api/v1/vent-simulation/overrides/{override_id}/release"),
        ("POST", "/api/v1/vent-simulation/initialize")):
    _enforce(_method, _template, "pump:simulate", "operational simulation mutation")


# GC-S06 §2: resource routes. Reads with a mandatory (farm, plot) query scope are
# enforced by the middleware against membership; writes check the permission
# unscoped here and bind it to the resource scope inside the handler.
# UX-CP05-C: the documented simulation thresholds are read-only domain documentation.
POLICY[("GET", "/api/v1/irrigation/simulation-profiles")] = (
    HUMAN_AUTHENTICATED, "simulation threshold documentation")

for _template in ("/api/v1/vent-simulation/state",
                  "/api/v1/vent-simulation/operations/{operation_id}",
                  "/api/v1/vent-simulation/overrides",
                  "/api/v1/vent-simulation/overrides/{override_id}",
                  "/api/v1/pump-simulation/accounting"):
    POLICY[("GET", _template)] = (HUMAN_RESOURCE_SCOPED,
                                  "resource read: farm/plot membership enforced")

for _method, _template, _permission in (
        ("POST", "/api/v1/vent-simulation/initialize", "vent:simulate"),
        ("POST", "/api/v1/vent-simulation/evaluate", "vent:simulate"),
        ("POST", "/api/v1/vent-simulation/operations", "vent:simulate"),
        ("POST", "/api/v1/vent-simulation/operations/{operation_id}/transitions", "vent:simulate"),
        ("POST", "/api/v1/vent-simulation/operations/{operation_id}/safety", "vent:simulate"),
        ("POST", "/api/v1/vent-simulation/overrides", "vent:simulate"),
        ("POST", "/api/v1/vent-simulation/overrides/{override_id}/release", "vent:simulate"),
        ("POST", "/api/v1/pump-simulation/operations", "pump:simulate"),
        ("POST", "/api/v1/pump-simulation/operations/{operation_id}/transitions",
         "pump:simulate")):
    REQUIRED_PERMISSION[(_method, _template)] = (_permission, ANY_SCOPE)
    POLICY[(_method, _template)] = (HUMAN_PERMISSION_ENFORCED,
                                    "resource mutation: scope bound in the handler")


# GC-S10 §7: the persisted crop-session resource. The middleware proves the
# principal holds the permission somewhere; the handler binds it to the session's
# own authoritative (farm, plot) scope, so a nested id is never a scope claim.
# --------------------------------------------------------------------------- #
# GC-G06-S02 CP00 (Central finding B6): the unified workflow evaluation boundary.
#
# These two routes are declared on an included router, so until CP00 they were invisible
# to this census *and* to the enforcer: an anonymous caller could evaluate a workflow.
# They write durable scope state (the irrigation evaluation and its persisted state), so
# a read permission would be a widening. The reviewed role decision is the same shape as
# the alert family: OWNER and OPERATOR may evaluate their own scope; a VIEWER may read
# results through the read routes but may not produce a durable effect.
#
# The middleware proves the permission is held *somewhere* (the scope travels in the
# body, which the middleware never trusts); the handler binds it to the request's own
# authoritative farm/plot through ``api_scope.require_farm``.
# --------------------------------------------------------------------------- #
for _template in ("/api/v1/workflow/evaluate", "/api/v1/workflow/monitor"):
    _enforce("POST", _template, "workflow:evaluate",
             "workflow evaluation writes durable scope state", farm=ANY_SCOPE)


for _method, _template, _permission in (
        ("POST", "/api/v1/g01/crops/sessions", "crops:write"),
        ("GET", "/api/v1/g01/crops/sessions", "crops:read"),
        ("GET", "/api/v1/g01/crops/sessions/{crop_session_id}", "crops:read"),
        ("POST", "/api/v1/g01/crops/sessions/{crop_session_id}/close", "crops:write")):
    REQUIRED_PERMISSION[(_method, _template)] = (_permission, ANY_SCOPE)
    POLICY[(_method, _template)] = (HUMAN_PERMISSION_ENFORCED,
                                    "crop session: scope bound in the handler")


def classify(method: str, template: str) -> tuple[str, str] | None:
    return POLICY.get((method, template))


def iter_effective_routes(container, prefix: str = ""):
    """Every mounted route that a request can actually reach, with its template.

    ``include_router`` does not append plain routes to the application: current FastAPI
    stores a lazy ``_IncludedRouter`` wrapper whose own ``path`` and ``methods`` are
    ``None`` and whose routes are resolved at request time. A policy census -- and a
    middleware matcher -- that only reads top-level ``router.routes`` therefore cannot
    see anything mounted this way, which is exactly how ``POST
    /api/v1/workflow/evaluate`` escaped both the census and the enforcement (GC-G06-S02
    CP00, Central finding B6).

    Yields ``(route, template)`` pairs, recursing into included routers and mounts so the
    census describes the routes that exist rather than the shape they were declared in.
    """
    for route in getattr(container, "routes", None) or ():
        original = getattr(route, "original_router", None)
        if original is not None:
            yield from iter_effective_routes(original, prefix)
            continue
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None)
        if path and methods:
            yield route, prefix + path
            continue
        children = getattr(route, "routes", None)
        if children is not None:
            yield from iter_effective_routes(route, prefix + (path or ""))


class RouteEnforcer:
    """ASGI middleware: authenticate every route the policy protects.

    Unclassified routes are refused, so adding a route without classifying it
    fails closed and is caught by the coverage control.
    """

    def __init__(self, app):
        self.app = app

    @staticmethod
    def _match(app, scope):
        for route, template in iter_effective_routes(app.router):
            methods = getattr(route, "methods", None)
            if not methods or scope["method"] not in methods:
                continue
            match, _child = route.matches(scope)
            if match.name == "FULL":
                return template
        return None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def refuse(payload, status_code):
            response = JSONResponse(payload, status_code=status_code)
            await response(scope, receive, send)

        template = self._match(_APP_HOLDER["app"], scope)
        if template is None:
            return await self.app(scope, receive, send)   # 404/405 downstream

        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        entry = classify(scope["method"], template)
        if entry is None:
            return await refuse(
                {"detail": "route is not classified by G01 policy; access denied",
                 "route": template, "method": scope["method"]}, 403)
        kind = entry[0]
        if kind == PUBLIC_EXPLICIT:
            return await self.app(scope, receive, send)
        if kind in (DEVICE_AUTHORITY, TRUSTED_INTERNAL_ENFORCED):
            # GC-S09 §2: a caller-supplied node identifier is a CLAIM, not a
            # credential. It never satisfies this boundary and never selects a
            # device principal on an HTTP route: no qualified device
            # authentication carrier exists on HTTP, so a device-labelled request
            # is refused outright rather than admitted as a device.
            if headers.get("x-agrisence-device-node"):
                return await refuse(
                    {"detail": "a node identifier is not device authentication; this "
                               "route has no qualified device authentication carrier"},
                    403)
            # enforced here, not delegated to the handler: the S04 readings
            # handlers did not establish any credential boundary at all.
            if not _trusted_internal_ok(headers):
                return await refuse(
                    {"detail": "a trusted internal adapter credential is required for "
                               "this route"}, 403)
            return await self.app(scope, receive, send)
        if kind == DISABLED_PENDING_QUALIFICATION:
            return await refuse({"detail": "route disabled pending qualification"}, 503)

        authorization = headers.get("authorization", "")
        if not authorization.lower().startswith("bearer "):
            return await refuse({"detail": "a bearer session token is required"}, 401)
        try:
            actor = authority().resolve_session(authorization.split(" ", 1)[1].strip())
        except AuthenticationFailed as exc:
            return await refuse({"detail": str(exc)}, 401)
        except AuthorizationDenied as exc:
            return await refuse({"detail": str(exc)}, 403)

        scope.setdefault("state", {})["g01_actor"] = actor
        if kind == HUMAN_PERMISSION_ENFORCED:
            permission, farm = REQUIRED_PERMISSION[(scope["method"], template)]
            try:
                if farm is ANY_SCOPE:
                    authority().require_any(actor, permission)
                else:
                    authority().require(actor, permission, farm=farm)
            except AuthorizationDenied as exc:
                return await refuse({"detail": str(exc)}, 403)
        if kind == HUMAN_RESOURCE_SCOPED:
            query = _query(scope)
            farm = query.get("farm")
            plot = query.get("plot")
            if farm is None:
                return await refuse(
                    {"detail": "this route requires an explicit farm scope"}, 422)
            try:
                authority().require(actor, "inventory:read", farm=farm, plot=plot)
            except AuthorizationDenied as exc:
                return await refuse({"detail": str(exc)}, 403)
        token = resource_scope.set_current_actor(actor)
        try:
            return await self.app(scope, receive, send)
        finally:
            resource_scope.reset_current_actor(token)


_APP_HOLDER: dict = {}


def _trusted_internal_ok(headers: dict) -> bool:
    """The existing fail-closed internal-adapter boundary.

    No configured secret means no external caller may use the route. The secret
    proves an internal adapter, not a scoped device identity.
    """
    import hmac
    import os
    configured = os.environ.get("AGRISENCE_TRUSTED_ADAPTER_TOKEN")
    if not configured:
        return False
    supplied = headers.get("x-agrisence-trusted-adapter-token")
    if not supplied:
        return False
    return hmac.compare_digest(supplied, configured)


def _query(scope) -> dict:
    from urllib.parse import parse_qs
    raw = scope.get("query_string", b"").decode("latin-1")
    return {k: v[0] for k, v in parse_qs(raw).items() if v}


def install(app) -> None:
    """Wrap the application so every classified route is enforced."""
    _APP_HOLDER["app"] = app
    app.add_middleware(RouteEnforcer)


def coverage_report(app) -> dict:
    """Executable coverage check used by the qualification controls."""
    registered = []
    unclassified = []
    for route, template in iter_effective_routes(app.router):
        methods = getattr(route, "methods", None)
        if not methods:
            continue
        for method in sorted(methods - {"HEAD", "OPTIONS"}):
            entry = classify(method, template)
            registered.append({"method": method, "path": template,
                               "class": entry[0] if entry else None})
            if entry is None:
                unclassified.append({"method": method, "path": template})
    # Policy entries that are not bound to any registered (method, path) pair are
    # reported separately: a stale entry must never inflate the census.
    registered_keys = {(item["method"], item["path"]) for item in registered}
    unbound = sorted(f"{m} {t}" for (m, t) in POLICY if (m, t) not in registered_keys)
    by_class: dict[str, int] = {}
    for item in registered:
        by_class[item["class"] or "UNCLASSIFIED"] = \
            by_class.get(item["class"] or "UNCLASSIFIED", 0) + 1
    return {"registered": len(registered), "by_class": by_class,
            "policy_entries": len(POLICY), "unbound_policy_entries": unbound,
            "resource_scoped": sum(1 for item in registered
                                   if item["class"] == HUMAN_RESOURCE_SCOPED),
            "permission_enforced": sum(1 for item in registered
                                       if item["class"] == HUMAN_PERMISSION_ENFORCED),
            "unclassified": unclassified,
            "unclassified_count": len(unclassified),
            "ok": not unclassified, "routes": registered}
