"""Durable scalar history of **accepted** sensor readings (UX-CP03-A).

The six-sample ``DataBuffer`` is a model input, not a record. It is bounded, in memory, and a
cadence break discards it *by design* — which is correct for a climate model and useless for a
dashboard that has to show what the farm measured an hour ago. This module adds the other
thing, next to it and without touching it:

  * an append-only table of readings the ingestion path **accepted**, in the same SQLite
    allocation the rest of the domain state already uses;
  * for each row: the instant the farm observed the sample, the instant this host received it,
    every model feature's value, the canonical unit the merger already validated, and which
    source each value came from (a field sensor, or an external weather provider);
  * an honest label for samples that were declared synthetic at ingestion.

Three rules hold the table together, and each one is a refusal:

1. **Only accepted readings are written.** The caller records *after* the buffer admitted the
   sample, so a reading rejected for cadence, shape, quality or unit has no row. A rejected
   reading cannot appear as history because it never reaches this module.
2. **No back-fill, ever.** There is no seed, no default row, no "demo mode" insert. An empty
   table is an empty history and the API says so; nothing here invents a timestamp, a value or
   a provenance.
3. **Provenance is per value, not per row.** A reading is normally a mix: air temperature from
   a field sensor, outdoor wind from a weather provider. Storing one provenance word for the
   row would make the mix unreadable later, so each feature carries its own.

The migration is additive and idempotent: ``CREATE TABLE IF NOT EXISTS`` plus indexes inside
``_initialize``. An owner's existing runtime database gains the table on first open and keeps
every row it had; nothing is rewritten, dropped or back-dated.
"""
from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

#: Where a value came from. Two words, because there are exactly two ways a value arrives on
#: this host: a field sensor packet, or an external weather provider fetched during ingestion.
SOURCE_SENSOR = "field_sensor"
SOURCE_EXTERNAL = "external_provider"

#: What the caller said the sample was. `unspecified` is a real answer: an unlabelled packet
#: is not silently promoted to a field measurement, and it is not hidden either.
ORIGIN_FIELD = "field_sensor"
ORIGIN_SYNTHETIC = "synthetic_demo"
ORIGIN_UNSPECIFIED = "unspecified"
ORIGINS = (ORIGIN_FIELD, ORIGIN_SYNTHETIC, ORIGIN_UNSPECIFIED)

#: The widest window a single history query may ask for. A dashboard shows a day or a week;
#: an unbounded scan is a load question nobody asked for.
MAX_RANGE_DAYS = 31
#: The most rows one query may return.
MAX_ROWS = 2000


class ObservationHistoryError(RuntimeError):
    """A history read or write that the module refuses to perform."""


def _epoch(value: datetime) -> int:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ObservationHistoryError("an observation instant must be timezone-aware")
    return int(value.astimezone(timezone.utc).timestamp())


def _iso(seconds: int) -> str:
    return datetime.fromtimestamp(int(seconds), tz=timezone.utc).isoformat().replace("+00:00", "Z")


class ObservationHistory:
    """The accepted-reading ledger. One instance per process; safe across threads."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    # -- storage ----------------------------------------------------------- #
    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.db_path), timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("""CREATE TABLE IF NOT EXISTS sensor_observations (
                observation_id TEXT PRIMARY KEY,
                farm TEXT NOT NULL,
                plot TEXT NOT NULL,
                observed_at INTEGER NOT NULL,
                received_at INTEGER NOT NULL,
                sequence INTEGER NOT NULL,
                origin TEXT NOT NULL CHECK (origin IN ('field_sensor','synthetic_demo',
                                                       'unspecified')),
                values_json TEXT NOT NULL,
                units_json TEXT NOT NULL,
                provenance_json TEXT NOT NULL,
                created_at INTEGER NOT NULL)""")
            connection.execute("""CREATE UNIQUE INDEX IF NOT EXISTS
                sensor_observations_instant ON sensor_observations(farm, plot, observed_at)""")
            connection.execute("""CREATE INDEX IF NOT EXISTS
                sensor_observations_window ON sensor_observations(farm, plot, observed_at DESC)""")

    # -- write ------------------------------------------------------------- #
    def record(self, *, farm: str, plot: str, observed_at: datetime,
               received_at: datetime | None = None, values: dict, units: dict | None = None,
               provenance: dict | None = None, origin: str = ORIGIN_UNSPECIFIED,
               sequence: int = 0) -> dict:
        """Append one accepted reading. Returns the row's own view of itself.

        ``values`` is the merged feature map the ingestion path produced; only finite numbers
        are stored, because a stored value is a measurement and `None` is not one. A feature
        that is absent stays absent — it does not become zero here.
        """
        farm_text = str(farm or "").strip()
        plot_text = str(plot or "").strip()
        if not farm_text or not plot_text:
            raise ObservationHistoryError("an observation belongs to one concrete farm and plot")
        if farm_text == "*" or plot_text == "*":
            raise ObservationHistoryError("'*' is not a place where a sensor stands")
        if origin not in ORIGINS:
            raise ObservationHistoryError(f"unknown observation origin {origin!r}")

        import json
        import math

        clean_values: dict[str, float] = {}
        for key, value in (values or {}).items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            number = float(value)
            if not math.isfinite(number):
                continue
            clean_values[str(key)] = number
        if not clean_values:
            raise ObservationHistoryError("a reading with no numeric value is not an observation")

        clean_units = {str(k): str(v) for k, v in (units or {}).items() if isinstance(v, str)}
        clean_provenance = {str(k): str(v) for k, v in (provenance or {}).items()
                            if v in (SOURCE_SENSOR, SOURCE_EXTERNAL)}
        observed = _epoch(observed_at)
        received = _epoch(received_at or datetime.now(timezone.utc))
        observation_id = f"obs-{uuid.uuid4().hex[:20]}"
        with self._connect() as connection:
            inserted = connection.execute(
                "INSERT OR IGNORE INTO sensor_observations (observation_id, farm, plot,"
                " observed_at, received_at, sequence, origin, values_json, units_json,"
                " provenance_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (observation_id, farm_text, plot_text, observed, received, int(sequence), origin,
                 json.dumps(clean_values, sort_keys=True),
                 json.dumps({k: v for k, v in clean_units.items() if k in clean_values},
                            sort_keys=True),
                 json.dumps({k: v for k, v in clean_provenance.items() if k in clean_values},
                            sort_keys=True),
                 int(datetime.now(timezone.utc).timestamp()))).rowcount > 0
            row = connection.execute(
                "SELECT * FROM sensor_observations WHERE farm=? AND plot=? AND observed_at=?",
                (farm_text, plot_text, observed)).fetchone()
        view = self._view(row)
        view["stored"] = bool(inserted)
        return view

    # -- read -------------------------------------------------------------- #
    @staticmethod
    def _view(row: sqlite3.Row) -> dict:
        import json

        values = json.loads(row["values_json"])
        return {
            "observationId": row["observation_id"],
            "farm": row["farm"],
            "plot": row["plot"],
            "observedAtUtc": _iso(row["observed_at"]),
            "receivedAtUtc": _iso(row["received_at"]),
            "sequence": row["sequence"],
            "origin": row["origin"],
            "values": values,
            "units": json.loads(row["units_json"]),
            "provenance": json.loads(row["provenance_json"]),
        }

    def query(self, *, farm: str, plot: str, since: datetime | None = None,
              until: datetime | None = None, limit: int = 500) -> list[dict]:
        """Read one concrete farm/plot's history inside a bounded window, oldest first."""
        if not str(farm or "").strip() or not str(plot or "").strip():
            raise ObservationHistoryError("a history read names one farm and one plot")
        window_limit = max(1, min(int(limit), MAX_ROWS))
        clauses = ["farm = ?", "plot = ?"]
        params: list = [str(farm).strip(), str(plot).strip()]
        if since is not None:
            clauses.append("observed_at >= ?")
            params.append(_epoch(since))
        if until is not None:
            clauses.append("observed_at <= ?")
            params.append(_epoch(until))
        if since is not None and until is not None and _epoch(since) > _epoch(until):
            raise ObservationHistoryError("the window ends before it begins")
        sql = ("SELECT * FROM sensor_observations WHERE " + " AND ".join(clauses)
               + " ORDER BY observed_at ASC LIMIT ?")
        params.append(window_limit)
        with self._connect() as connection:
            rows = connection.execute(sql, params).fetchall()
        return [self._view(row) for row in rows]

    def latest(self, *, farm: str, plot: str, since: datetime | None = None,
               until: datetime | None = None) -> dict | None:
        """The newest row **inside the window asked for**.

        Deliberately not "the newest row in the ledger": a caller that asks for last Tuesday
        and receives Friday's reading as `latest` has been told about a different question.
        """
        clauses = ["farm = ?", "plot = ?"]
        params: list = [str(farm).strip(), str(plot).strip()]
        if since is not None:
            clauses.append("observed_at >= ?")
            params.append(_epoch(since))
        if until is not None:
            clauses.append("observed_at <= ?")
            params.append(_epoch(until))
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM sensor_observations WHERE " + " AND ".join(clauses)
                + " ORDER BY observed_at DESC LIMIT 1", params).fetchone()
        return self._view(row) if row is not None else None

    def count(self, *, farm: str | None = None, plot: str | None = None) -> int:
        clauses, params = [], []
        if farm is not None:
            clauses.append("farm = ?")
            params.append(str(farm).strip())
        if plot is not None:
            clauses.append("plot = ?")
            params.append(str(plot).strip())
        sql = "SELECT COUNT(*) FROM sensor_observations"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        with self._connect() as connection:
            return int(connection.execute(sql, params).fetchone()[0])

    def spans(self) -> dict:
        """How far the ledger reaches, and nothing more. Empty means empty."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS n, MIN(observed_at) AS first, MAX(observed_at) AS last"
                " FROM sensor_observations").fetchone()
        if not row["n"]:
            return {"count": 0, "firstObservedAtUtc": None, "lastObservedAtUtc": None}
        return {"count": int(row["n"]), "firstObservedAtUtc": _iso(row["first"]),
                "lastObservedAtUtc": _iso(row["last"])}


def default_window_end() -> datetime:
    return datetime.now(timezone.utc)


def window_start(days: float) -> datetime:
    return default_window_end() - timedelta(days=days)
