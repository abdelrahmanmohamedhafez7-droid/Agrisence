"""The human read surface over accepted sensor history (UX-CP03-A).

One route, and three properties it must have.

**It is not the ingestion route.** `POST /api/v1/readings` is device authority: a network
principal writes samples there. Nothing in this module writes, and the notebook's proxy is
given a read path only — a browser can never reach the trusted internal ingress through this
surface.

**It is scope-bound in the handler.** The farm and plot in the query are a request to read a
place, authorized against the caller's memberships and the role matrix by the accepted
`resource_scope.admit_scope`, exactly like the alert and capture reads. `*` is refused: it is
how the authority spells the global lane internally, and it is not an address a sensor stands
at.

**It says how fresh the data is and where it came from.** Each point carries its own instant,
its values in their canonical units, and per-value provenance; the response carries the window
it actually applied, the ledger's own span, and — when nothing has been accepted — an explicit
`state: "EMPTY"` rather than a plausible zero.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from services.g01 import resource_scope as _rs
from services.g01.api_scope import current_actor
from services.g01.identity import VerifiedActor
from services.observations import (
    MAX_RANGE_DAYS,
    ObservationHistory,
    ObservationHistoryError,
)

router = APIRouter()

CONTRACT = "g0-observation-http/1"

#: The matrix's reviewed read permission for crop/plot state. A sensor history read is a
#: crops:read act: it is the same plot state, over time.
PERMISSION_OBSERVATION_READ = "crops:read"

_history: ObservationHistory | None = None


def history() -> ObservationHistory:
    """The history over the same SQLite allocation the rest of the domain state uses."""
    global _history
    if _history is None:
        from api.app import _db_path  # imported late: the app owns the configured path

        _history = ObservationHistory(_db_path)
    return _history


def configure(path) -> ObservationHistory:
    """Point the history at an explicit file (tests, and the migration harness)."""
    global _history
    _history = ObservationHistory(path)
    return _history


def reset() -> None:
    global _history
    _history = None


def _instant(value: str | None, field: str) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(status_code=422,
                            detail=f"{field} is not an ISO-8601 instant") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise HTTPException(status_code=422,
                            detail=f"{field} must carry a timezone offset")
    return parsed.astimezone(timezone.utc)


@router.get("/api/v1/observations")
def read_observations(
    farm: str | None = Query(default=None),
    plot: str | None = Query(default=None),
    start: str | None = Query(default=None, description="ISO-8601 instant, inclusive"),
    end: str | None = Query(default=None, description="ISO-8601 instant, inclusive"),
    limit: int = Query(default=500, ge=1, le=2000),
    actor: VerifiedActor = Depends(current_actor),
) -> dict:
    """Accepted readings for one farm and plot inside a bounded window, oldest first.

    The window is required to be *bounded*: absent `start`/`end`, the last 24 hours are
    applied and echoed back, so a caller always knows what it asked for and what it got.
    """
    if (farm or "").strip() == "*" or (plot or "").strip() == "*":
        raise HTTPException(status_code=422,
                            detail="a scope selector names a concrete farm and plot; "
                                   "'*' is not an identity")
    if not (farm or "").strip() or not (plot or "").strip():
        raise HTTPException(status_code=422,
                            detail="a history read names one concrete farm and plot")
    farm, plot = farm.strip(), plot.strip()
    _rs.admit_scope(PERMISSION_OBSERVATION_READ, farm, plot, actor=actor)

    start_at = _instant(start, "start")
    end_at = _instant(end, "end")
    if start_at is None and end_at is None:
        end_at = datetime.now(timezone.utc)
        start_at = end_at - timedelta(hours=24)
    elif end_at is None:
        end_at = datetime.now(timezone.utc)
    elif start_at is None:
        start_at = end_at - timedelta(days=1)
    # The ledger stores whole seconds, so the window is applied — and echoed — at whole
    # seconds. A boundary quoted to the microsecond and applied to the second would describe
    # a window that was never used.
    start_at = start_at.replace(microsecond=0)
    end_at = end_at.replace(microsecond=0)
    if end_at < start_at:
        raise HTTPException(status_code=422, detail="the window ends before it begins")
    if (end_at - start_at) > timedelta(days=MAX_RANGE_DAYS):
        raise HTTPException(
            status_code=422,
            detail=f"a history window is at most {MAX_RANGE_DAYS} days")

    ledger = history()
    try:
        rows = ledger.query(farm=farm, plot=plot, since=start_at, until=end_at, limit=limit)
    except ObservationHistoryError as exc:  # pragma: no cover - guarded by the checks above
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # The cadence the climate buffer is configured for. The notebook needs it to say "fresh"
    # or "stale" without keeping its own copy of a scientific setting.
    from config.settings import (READING_INTERVAL_MINUTES, READING_INTERVAL_TOLERANCE_SECONDS,
                                 REQUIRED_READINGS)

    cadence = {"requiredReadings": REQUIRED_READINGS,
               "intervalMinutes": READING_INTERVAL_MINUTES,
               "toleranceSeconds": READING_INTERVAL_TOLERANCE_SECONDS}
    span = ledger.spans()
    latest = ledger.latest(farm=farm, plot=plot, since=start_at, until=end_at)
    return {
        "contract": CONTRACT,
        "scope": {"farm": farm, "plot": plot},
        "window": {"startUtc": start_at.isoformat().replace("+00:00", "Z"),
                   "endUtc": end_at.isoformat().replace("+00:00", "Z"),
                   "limit": limit},
        # No rows is a state, not a zero: the notebook must say "nothing accepted yet".
        "state": "RECORDED" if rows else "EMPTY",
        "count": len(rows),
        "observations": rows,
        "latest": latest,
        "ledger": span,
        "cadence": cadence,
        "note": ("each point was accepted by the ingestion path; nothing is back-filled, and a "
                 "rejected reading never appears here"),
    }


def install(app) -> None:
    """Attach the route once, deterministically (same pattern as the G01 surface)."""
    existing = {(getattr(route, "path", None), frozenset(getattr(route, "methods", ()) or ()))
                for route in app.router.routes}
    for route in router.routes:
        key = (getattr(route, "path", None), frozenset(getattr(route, "methods", ()) or ()))
        if key not in existing:
            app.router.routes.append(route)
