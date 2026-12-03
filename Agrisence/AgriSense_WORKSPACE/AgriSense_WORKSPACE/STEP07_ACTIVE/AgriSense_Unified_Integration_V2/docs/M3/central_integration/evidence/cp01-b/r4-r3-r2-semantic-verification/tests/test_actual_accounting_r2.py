"""Bounded real application accounting diagnostics under the A3 wrapper — R4-R3-R2.

F01 correction.  The previous version of this diagnostic supplied fixture reading
timestamps derived from a chosen `evaluation` instant, but the application evaluates
freshness against its own clock: `api.unified_workflow._independent_rule4` calls
`datetime.now(timezone.utc)` directly.  With a fixture evaluation time in the past,
every reading looked stale, all three decision paths returned `blocked_sensor`
(same-day) / `state_invalid` (midnight), and the independent oracle stayed empty.

This module keeps the production clock untouched and instead pins the clock *inside
this disposable test process only*:

  * `api.unified_workflow.datetime` is replaced with a subclass whose `now()` returns
    the fixture evaluation instant.  Only `_independent_rule4`'s `datetime.now(...)`
    call site is affected; nothing is written to the filesystem, no system clock is
    touched, no freshness threshold is widened.
  * The pump-simulation ledger already accepts an explicit `now=` on every lifecycle
    and policy call, and the fixture passes it, so no patch is needed there.
  * Every patch is installed with `_clock_pinned` and restored in a `finally`, and the
    module verifies restoration before returning.

The test then requires the actual recommended dose produced by the application's own
`_decision_usage_ceiling` + `floor(x*10)/10` semantics, and requires a non-empty
independent exact (binary64) oracle for every path.

Only the two Central-fixed synthetic cases are dispatchable.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import stat
import sys

import pytest

# This module lives under the evidence tree, but reuses the backend's own reviewed
# test helpers.  The A3 launcher constrains sys.path to the runtime, venv, launcher
# directory and backend root, so the backend root is present but <backend>/tests is
# not.  Resolve it from the measured sys.path (never from an environment variable)
# and fail closed if it cannot be found.
_BACKEND_ROOT = next(
    (Path(entry) for entry in sys.path
     if entry and (Path(entry) / 'tests' / 'test_f02_b3_2_s3_r2.py').is_file()
     and (Path(entry) / 'scripts' / 'f02_b3_2_runtime').is_dir()),
    None,
)
if _BACKEND_ROOT is None:
    raise RuntimeError('backend root containing tests/ is not on the constrained sys.path')
_TESTS_DIR = str(_BACKEND_ROOT / 'tests')
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

import api.app as app
import api.unified_workflow as unified_workflow
from api.unified_workflow import WorkflowRequest, _independent_rule4, _result
from services.pump_simulation import PumpSimulation, resource_key
from services.weather_provider import trusted_farm_timezone
from test_f02_b3_2_s3_r2 import dump
from test_m3_d_pump_simulation import (
    _ack, _confirm, _create, _full_run, _good_confirm_evidence,
    _irrigation_block, _start, _stop,
)

# The reused helper fixtures (test_m3_d_pump_simulation) create their operations for
# THEIR module-level FARM/PLOT. A different plot here would put the confirmations in a
# different resource scope than the one the diagnostic then inspects, so the scope is
# taken from the helper module rather than redeclared.
from test_m3_d_pump_simulation import FARM, PLOT  # noqa: E402  (scope of the fixtures)


# --------------------------------------------------------------------------- #
# Bounded, test-local clock control
# --------------------------------------------------------------------------- #
class _PinnedDateTime(datetime):
    """`datetime` whose `now()`/`utcnow()` return a fixed instant.

    Only used to replace `api.unified_workflow.datetime`.  Class-level state is set by
    `_clock_pinned` and cleared on exit so a later test in the same process cannot
    inherit a frozen clock.
    """

    _pinned: datetime | None = None

    @classmethod
    def now(cls, tz=None):  # noqa: D102 - mirrors datetime.now
        pinned = cls._pinned
        if pinned is None:  # pragma: no cover - only if restoration is skipped
            raise RuntimeError("pinned clock is not installed")
        return pinned if tz is None else pinned.astimezone(tz)

    @classmethod
    def utcnow(cls):  # noqa: D102 - mirrors datetime.utcnow
        pinned = cls._pinned
        if pinned is None:  # pragma: no cover
            raise RuntimeError("pinned clock is not installed")
        return pinned.astimezone(timezone.utc).replace(tzinfo=None)


class _clock_pinned:
    """Context manager pinning the application decision clock to `instant`."""

    def __init__(self, instant: datetime):
        if instant.tzinfo is None or instant.utcoffset() is None:
            raise ValueError("pinned clock instant must be timezone-aware")
        self.instant = instant
        self._original = None

    def __enter__(self):
        self._original = unified_workflow.datetime
        _PinnedDateTime._pinned = self.instant
        unified_workflow.datetime = _PinnedDateTime
        return self

    def __exit__(self, *exc):
        unified_workflow.datetime = self._original
        _PinnedDateTime._pinned = None
        return False


def _effective_clock() -> datetime:
    """The clock the application decision path actually reads right now."""
    return unified_workflow.datetime.now(timezone.utc)


def _digest(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --------------------------------------------------------------------------- #
# Independent exact arithmetic oracle (binary64, not decimal reinterpretation)
# --------------------------------------------------------------------------- #
def _decision_usage_ceiling(exact: Fraction) -> float:
    """Mirror of PumpSimulation._decision_usage_ceiling (private decision input).

    Kept here as an INDEPENDENT reimplementation over the same persisted float
    values so the oracle does not trust the application's own answer.
    """
    value = float(exact)
    if Fraction(value) < exact:
        value = math.nextafter(value, math.inf)
    if not math.isfinite(value):
        raise AssertionError("exact accounting usage is not representable")
    return value


def _expected_dose(requested: float, max_daily: float, daily_used: float,
                   max_cycle: float, cycle_used: float,
                   flow: float, max_run_s: float) -> dict:
    """The application's dose rule, rederived from its published semantics.

    daily_left = max(0, max_daily - decision_used)
    amount     = min(requested, daily_left, cycle_left)
    run_s      = amount / flow * 60   (clamped to max_run_s, which recomputes amount)
    safe       = floor(amount * 10) / 10 ;  safe_run = floor(run_s * 10) / 10
    and the Fraction-exact bound check must not reject it.
    """
    daily_left = max(0.0, max_daily - daily_used)
    cycle_left = max(0.0, max_cycle - cycle_used)
    amount = min(float(requested), daily_left, cycle_left)
    run_s = amount / float(flow) * 60
    if run_s > max_run_s:
        run_s = float(max_run_s)
        amount = run_s / 60 * float(flow)
    safe_amount = math.floor(amount * 10) / 10.0
    safe_run_s = math.floor(run_s * 10) / 10.0
    permitted = min(Fraction(requested), Fraction(max_daily) - Fraction(daily_used),
                    Fraction(max_cycle) - Fraction(cycle_used))
    admissible = (Fraction(safe_amount) <= permitted
                  and Fraction(safe_run_s) * Fraction(flow) <= permitted * 60)
    return {
        "daily_left_ml": daily_left,
        "cycle_left_ml": cycle_left,
        "amount_before_truncation": amount,
        "safe_amount_ml": safe_amount,
        "safe_run_s": safe_run_s,
        "permitted_volume_exact": str(permitted),
        "permitted_volume_float": float(permitted),
        "admissible": admissible,
    }


def _persisted(store, sim, evaluation, zone, farm, plot):
    key = resource_key(farm, plot)
    with store._connect() as conn:
        operations = [json.loads(row[0]) for row in conn.execute(
            "SELECT payload FROM pump_simulation_operations WHERE resource_key=? ORDER BY created_at,operation_id", (key,))]
        events = [dict(operation_id=r[0], event_type=r[1], timestamp_utc=r[2], outcome=r[3])
                  for r in conn.execute("SELECT operation_id,event_type,timestamp_utc,outcome FROM pump_simulation_events WHERE resource_key=? ORDER BY timestamp_utc,rowid", (key,))]
        # The accepted schema timestamps a policy with `configured_at` (see
        # services/persistence.py CREATE TABLE pump_simulation_policies);
        # `updated_at` belongs to other tables.  Recorded, never asserted.
        policy = conn.execute("SELECT max_daily_ml,max_cycle_ml,max_run_s,configured_at FROM pump_simulation_policies WHERE resource_key=?", (key,)).fetchone()
        pragma = [list(row) for row in conn.execute("PRAGMA database_list").fetchall()]
        usage = sim._usage_today_and_lifetime(conn, key, evaluation, zone, exact_authorization=True)
    return operations, events, list(policy) if policy else None, pragma, usage


def _run(case: str, evaluation: datetime, expected_timezone: str):
    if os.environ.get("AGRISENSE_R4_ISOLATION_ACTIVE") != "1":
        raise RuntimeError("A3-installed SQLite audit hook is not active")
    run_id = os.environ.get("A3_RUN_ID")
    db_path = Path(os.environ["AGRISENSE_DB_PATH"]).resolve(strict=True)
    if db_path != Path(os.environ["A3_LANE_PROCESS_DIR"]) / "state.sqlite3":
        raise RuntimeError("A3 assignment/database mismatch")
    farm_locations = Path(os.environ["AGRISENCE_FARM_LOCATIONS"])
    farm_digest = _digest(farm_locations)
    if farm_digest != os.environ.get("AGRISENSE_FARM_LOCATIONS_SHA256"):
        raise RuntimeError("private timezone fixture no longer matches the A3 preflight hash pin")
    trusted = trusted_farm_timezone(FARM)
    sim = PumpSimulation(app.store)
    app.pump_sim = sim
    zone = sim._timezone(FARM)
    zone_name = getattr(zone, "key", str(zone))
    if zone_name != expected_timezone or getattr(trusted, "key", None) != expected_timezone:
        raise RuntimeError(f"effective trusted timezone mismatch: expected={expected_timezone!r}, got={zone_name!r}")
    if Path(app.store.db_path).resolve(strict=True) != db_path:
        raise RuntimeError("application Store is not bound to A3-assigned database")
    with app.store._connect() as conn:
        main = [row for row in conn.execute("PRAGMA database_list").fetchall() if row[1] == "main"]
    if len(main) != 1 or Path(main[0][2]).resolve(strict=True) != db_path:
        raise RuntimeError("application Store PRAGMA main differs from A3 assignment")

    # ---- F01: pin the decision clock to the fixture instant, in this process only.
    with _clock_pinned(evaluation):
        clock_seen = _effective_clock()
        if clock_seen != evaluation:
            raise RuntimeError(f"pinned clock not in effect: {clock_seen!r} != {evaluation!r}")

        first_start = evaluation - timedelta(seconds=1600)
        first, _ = _full_run(sim, now=first_start)
        first_confirmation = first_start + timedelta(seconds=87)
        first = _confirm(sim, first, now=first_confirmation,
                         evidence=_good_confirm_evidence(first_confirmation))
        second_create = evaluation - timedelta(seconds=1100)
        sim.set_policy(event_id=f"r4r3-{case}-setup-policy", farm=FARM, plot=PLOT,
                       max_daily_ml=400, max_cycle_ml=300, max_run_s=300,
                       nominal_flow_ml_per_min=1, reason="Central synthetic diagnostic",
                       now=second_create)
        block = _irrigation_block(second_create)
        block["dose"].update(dose_ml=0.1, flow_ml_per_min=1)
        block["moisture"]["value"] = 21
        second = _create(sim, now=second_create, event_id=f"r4r3-{case}-second-create", irrigation=block)
        second = _ack(sim, second, now=second_create + timedelta(seconds=1), event_id=f"r4r3-{case}-second-ack")
        second = _start(sim, second, now=second_create + timedelta(seconds=2), event_id=f"r4r3-{case}-second-start")
        second = _stop(sim, second, now=second_create + timedelta(seconds=8), event_id=f"r4r3-{case}-second-stop")
        second_confirmation = second_create + timedelta(seconds=9)
        second = _confirm(sim, second, now=second_confirmation,
                          event_id=f"r4r3-{case}-second-confirm",
                          evidence=_good_confirm_evidence(second_confirmation,
                              delivered_ml=0.1, flow_ml_per_min=1, execution_duration_s=6))
        if (first.get("status"), first.get("delivered_ml"), second.get("status"), second.get("delivered_ml")) != ("confirmed", 148.0, "confirmed", 0.1):
            raise RuntimeError("actual synthetic lifecycle confirmations differ from fixture")

        # Readings must be genuinely fresh *relative to the pinned clock*.
        request_block = _irrigation_block(evaluation)
        request_block["dose"].update(dose_ml=0.9, flow_ml_per_min=6)
        request_block["moisture"]["value"] = 22
        request_block.update(simulation=True, simulation_confirmed=True)
        request = WorkflowRequest(environment="open_field", scenario="monitor_existing_crop",
            crop="tomato", stage="vegetative", farm=FARM, plot=PLOT, irrigation=request_block)
        sim.set_policy(event_id=f"r4r3-{case}-cap-149", farm=FARM, plot=PLOT,
                       max_daily_ml=149.0, max_cycle_ml=300, max_run_s=300,
                       nominal_flow_ml_per_min=6, reason="Central synthetic diagnostic cap",
                       now=evaluation - timedelta(seconds=5))
        before = repr(dump(app.store)).encode("utf-8")
        direct = _independent_rule4(request)
        workflow = _result(request)
        from fastapi.testclient import TestClient
        with TestClient(app.app, raise_server_exceptions=False) as client:
            response = client.post("/api/v1/workflow/evaluate", json=request.model_dump(mode="json"))
        http_result = response.json() if response.status_code == 200 else response.text
        http_rule4 = http_result.get("rule4_independent") if isinstance(http_result, dict) else None
        after = repr(dump(app.store)).encode("utf-8")
        clock_after_paths = _effective_clock()
        if clock_after_paths != evaluation:
            raise RuntimeError("decision clock drifted between paths")

    # The patch must be gone once the block exits.
    clock_restored = unified_workflow.datetime is datetime
    if not clock_restored:
        raise RuntimeError("test-local clock patch was not restored")
    if _PinnedDateTime._pinned is not None:
        raise RuntimeError("pinned clock state leaked after restoration")

    operations, events, policy, pragma, usage = _persisted(app.store, sim, evaluation, zone, FARM, PLOT)

    local_first = first_confirmation.astimezone(zone).date().isoformat()
    local_second = second_confirmation.astimezone(zone).date().isoformat()
    local_evaluation = evaluation.astimezone(zone).date().isoformat()
    crossing = local_first != local_evaluation
    paths = {"direct": direct, "workflow": workflow.get("rule4_independent"), "http": http_rule4}

    # ---- F02: independent exact oracle. Must be non-empty and must bind to the
    # application's actual decision rather than restating it.
    exact = {}
    first_exact = Fraction.from_float(float(first["delivered_ml"]))
    second_exact = Fraction.from_float(float(second["delivered_ml"]))
    used_exact = first_exact + second_exact
    # The decision input is the per-scope ceiling of the ACTUAL daily/cycle exact
    # sums, which differ across the midnight boundary: the 148.0 mL confirmation
    # belongs to the previous trusted local day, so daily is only 0.1 mL while
    # cycle and lifetime still carry both confirmations.
    daily_exact = Fraction(str(usage["_exact_daily_used"]))
    cycle_exact = Fraction(str(usage["_exact_cycle_used"]))
    daily_decision_used = _decision_usage_ceiling(daily_exact)
    cycle_decision_used = _decision_usage_ceiling(cycle_exact)
    with localcontext() as context:
        context.prec = 1200
        for name, result in paths.items():
            if not isinstance(result, dict):
                exact[name] = {"present": False, "reason": "decision path returned no mapping"}
                continue
            details = result.get("details") or {}
            dose_actual = details.get("dose_ml")
            oracle = _expected_dose(
                requested=0.9, max_daily=149.0, daily_used=daily_decision_used,
                max_cycle=300.0, cycle_used=cycle_decision_used, flow=6.0, max_run_s=300.0)
            exact[name] = {
                "present": True,
                "status": result.get("status"),
                "decision": details.get("decision"),
                "reasons": result.get("reasons"),
                "missing": result.get("missing"),
                "dose_actual_ml": dose_actual,
                "dose_expected_ml": oracle["safe_amount_ml"],
                "dose_matches_oracle": (isinstance(dose_actual, (int, float))
                                        and float(dose_actual) == oracle["safe_amount_ml"]),
                "used_exact_fraction": str(used_exact),
                "used_decimal_ml": str(Decimal(used_exact.numerator) / Decimal(used_exact.denominator)),
                "daily_decision_usage_ceiling": daily_decision_used,
                "cycle_decision_usage_ceiling": cycle_decision_used,
                "oracle": oracle,
            }
        cap = Fraction.from_float(149.0)
        exact["_dose_permissibility"] = {
            "daily_exact_used": str(daily_exact),
            "dose_0_8_permissible": (daily_exact + Fraction.from_float(0.8)) <= cap,
            "dose_0_9_total_exact": str(daily_exact + Fraction.from_float(0.9)),
            "dose_0_9_exceeds_same_day_exact_cap": (daily_exact + Fraction.from_float(0.9)) > cap,
            "cap_exact": str(cap),
        }

    if _digest(farm_locations) != farm_digest:
        raise RuntimeError("timezone fixture changed during the application diagnostic")

    report = {
        "schema": "cp01b-r4r3-r2-actual-accounting-diagnostic-v1",
        "scope": "ACTUAL_APPLICATION_DIAGNOSTIC_NOT_ACCEPTANCE",
        "clock_control": {
            "mechanism": "test-local monkeypatch of api.unified_workflow.datetime.now",
            "pinned_instant_utc": evaluation.isoformat(),
            "decision_clock_observed_at_paths": [evaluation.isoformat(),
                                                 clock_after_paths.isoformat()],
            "restored_after_case": clock_restored,
            "production_clock_modified": False,
            "system_clock_modified": False,
            "freshness_thresholds_widened": False,
        },
        "case": case,
        "candidate": {"head": os.environ.get("AGRISENSE_R4_CANDIDATE_HEAD"),
                      "tree": os.environ.get("AGRISENSE_R4_CANDIDATE_TREE")},
        "attempt_id": os.environ.get("AGRISENSE_R4_ATTEMPT_ID"),
        "nonce_id": os.environ.get("AGRISENSE_R4_NONCE_ID"),
        "a3_run_id": run_id,
        "assignment_id": Path(os.environ["A3_LANE_PROCESS_DIR"]).name,
        "assigned_database": str(db_path),
        "application_store_database": str(Path(app.store.db_path).resolve()),
        "pragma_database_list": pragma,
        "effective_timezone": zone_name,
        "trusted_farm_timezone": getattr(trusted, "key", str(trusted)),
        "store_constructor_timezone": getattr(app.store.trusted_tz, "key", str(app.store.trusted_tz)),
        "farm_locations_path": str(farm_locations),
        "farm_locations_sha256": farm_digest,
        "synthetic_farm_identity": FARM,
        "evaluation_utc": evaluation.isoformat(),
        "confirmation_dates": {
            "148_ml": first_confirmation.isoformat(), "148_ml_local_day": local_first,
            "0_1_ml": second_confirmation.isoformat(), "0_1_ml_local_day": local_second,
            "evaluation_local_day": local_evaluation,
            "first_confirmation_crosses_local_day": crossing},
        "persisted_operations": operations,
        "persisted_events": events,
        "policy_row": policy,
        "daily_exact_used_fraction": str(usage.get("_exact_daily_used")),
        "cycle_exact_used_fraction": str(usage.get("_exact_cycle_used")),
        "lifetime_exact_fraction": str(used_exact),
        "direct_workflow_http": paths,
        "http_status_code": response.status_code,
        "database_snapshot_unchanged_by_advisory_paths": before == after,
        "independent_binary64_oracle": exact,
        "no_physical_actuation": all(isinstance(r, dict) and r.get("pump_command_sent") is False
                                     for r in paths.values()),
        "interpretation": {
            "prospective_mechanism": "MEASURED_FOR_THIS_SYNTHETIC_CASE",
            "historical_failure_consistency": "TO_BE_RECONCILED_PER_NODE",
            "historical_individual_cause": "NOT_ESTABLISHED_BY_SYNTHETIC_REPRODUCTION"},
    }
    result_path = Path(os.environ["A3_ROOT"]) / "evidence" / "r4-r3-r2" / f"{case}-{run_id}.json"
    result_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(result_path.parent, 0o700)
    _write_report(result_path, report)

    # --------------------------------------------------------------------- #
    # F02 semantic assertions. A 200 status is not a semantic pass.
    # --------------------------------------------------------------------- #
    assert response.status_code == 200, f"HTTP workflow status {response.status_code}"
    assert all(isinstance(r, dict) for r in paths.values()), "one or more decision paths missing"
    assert report["no_physical_actuation"] is True, "physical actuation observed; abort"
    assert report["database_snapshot_unchanged_by_advisory_paths"] is True, "advisory path mutated DB"

    # Same-day: 148.1 mL used against a 149.0 mL cap leaves just under 0.9, so the
    # application truncates to 0.8.  Midnight: only 0.1 mL counts against today's
    # cap, so the full 0.9 mL request is permissible and is not truncated.
    expected_dose_ml = 0.8 if case == "same-day" else 0.9

    for name, entry in exact.items():
        if name.startswith("_"):
            continue
        assert entry.get("present") is True, f"{name}: decision path produced no mapping"
        assert entry["status"] != "insufficient_data", (
            f"{name}: decision was blocked: reasons={entry.get('reasons')} missing={entry.get('missing')}")
        assert entry["missing"] in (None, []), f"{name}: missing inputs {entry['missing']}"
        assert entry["decision"] == "irrigate_recommended", (
            f"{name}: unexpected decision {entry['decision']!r} ({entry.get('reasons')})")
        assert isinstance(entry["dose_actual_ml"], (int, float)), f"{name}: no recommended dose"
        assert entry["dose_matches_oracle"] is True, (
            f"{name}: dose {entry['dose_actual_ml']!r} != independent oracle {entry['dose_expected_ml']!r}")
        assert entry["dose_actual_ml"] == expected_dose_ml, (
            f"{name}: expected {expected_dose_ml} mL, got {entry['dose_actual_ml']!r}")

    if case == "same-day":
        # 148.1 mL already used against a 149.0 mL cap: 0.8 mL is the largest
        # recommendable tenth and a 0.9 mL dose would breach the exact cap.
        assert exact["_dose_permissibility"]["dose_0_8_permissible"] is True
        assert exact["_dose_permissibility"]["dose_0_9_exceeds_same_day_exact_cap"] is True
    else:
        # Midnight: only 0.1 mL counts against today's cap, so a 0.9 mL dose is
        # itself permissible and must NOT be reported as breaching the cap.
        assert exact["_dose_permissibility"]["dose_0_9_exceeds_same_day_exact_cap"] is False

    expected_sum = Fraction.from_float(148.0) + Fraction.from_float(0.1)
    if case == "same-day":
        assert crossing is False, "fixture failed to produce same trusted local calendar day"
        assert Fraction(str(usage["_exact_daily_used"])) == expected_sum, (
            f"same-day daily exact usage {usage['_exact_daily_used']} != {expected_sum}")
        assert Fraction(str(usage["_exact_cycle_used"])) == expected_sum
    else:
        assert crossing is True, "fixture failed to cross the trusted local day boundary"
        assert Fraction(str(usage["_exact_daily_used"])) == Fraction.from_float(0.1), (
            f"midnight daily usage {usage['_exact_daily_used']} != 0.1")
        assert Fraction(str(usage["_exact_cycle_used"])) == expected_sum, (
            f"midnight cycle usage {usage['_exact_cycle_used']} != {expected_sum}")

    print(json.dumps({"R4_R3_R2_ACCOUNTING_CASE": case, "report": str(result_path),
                      "effective_timezone": zone_name, "crossed_local_midnight": crossing,
                      "http_status": response.status_code,
                      "dose_ml": {k: v.get("dose_actual_ml") for k, v in exact.items()
                                  if isinstance(v, dict) and v.get("present")},
                      "no_actuation": True}, sort_keys=True))
    return report


def _write_report(path: Path, value: dict) -> None:
    if path.exists() or path.is_symlink() or path.resolve(strict=False) != path:
        raise RuntimeError("accounting evidence output is not a new canonical path")
    st = path.parent.lstat()
    if stat.S_ISLNK(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise RuntimeError("accounting evidence directory is not private and owner-controlled")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def _expected_zone() -> str:
    """The trusted zone the A3 preflight actually pinned for this case.

    Derived from the hash-pinned fixture that the wrapper itself selected, never
    from a constant: a hard-coded zone would silently disagree with the fixture.
    """
    fixture = Path(os.environ["AGRISENCE_FARM_LOCATIONS"])
    if _digest(fixture) != os.environ["AGRISENSE_FARM_LOCATIONS_SHA256"]:
        raise RuntimeError("timezone fixture does not match the A3 preflight hash pin")
    pinned = json.loads(fixture.read_text(encoding="utf-8"))["farms"]["al_zahra"]["timezone"]
    declared = os.environ.get("AGRISENSE_R4_EXPECTED_TIMEZONE")
    if declared is not None and declared != pinned:
        raise RuntimeError(f"declared timezone {declared!r} != pinned fixture zone {pinned!r}")
    return pinned


def test_same_day():
    _run("same-day", datetime.fromisoformat(
        os.environ.get("AGRISENSE_R4_EVALUATION_SAME_DAY", "2026-12-03T12:19:54+00:00")),
        _expected_zone())


def test_midnight_crossing():
    _run("midnight-crossing", datetime.fromisoformat(
        os.environ.get("AGRISENSE_R4_EVALUATION_MIDNIGHT", "2026-12-03T22:19:54+00:00")),
        _expected_zone())
