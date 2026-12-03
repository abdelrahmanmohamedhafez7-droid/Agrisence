"""Bounded real application accounting diagnostics under the A3 wrapper.

Only the two Central-fixed synthetic cases are dispatchable.  Fixtures use the
existing lifecycle helpers, the actual A3-assigned database, and no actuation.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
from fractions import Fraction
import hashlib
import json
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
from api.unified_workflow import WorkflowRequest, _independent_rule4, _result
from services.pump_simulation import PumpSimulation, resource_key
from services.weather_provider import trusted_farm_timezone
from test_f02_b3_2_s3_r2 import dump
from test_m3_d_pump_simulation import (
    _ack, _confirm, _create, _full_run, _good_confirm_evidence,
    _irrigation_block, _start, _stop,
)

FARM = "al_zahra"
PLOT = "A-7"


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_report(path: Path, value: dict) -> None:
    if path.exists() or path.is_symlink() or path.resolve(strict=False) != path:
        raise RuntimeError("accounting evidence output is not a new canonical path")
    st = path.parent.lstat()
    if stat.S_ISLNK(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise RuntimeError("accounting evidence directory is not private and owner-controlled")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write("\n"); stream.flush(); os.fsync(stream.fileno())


def _persisted(store, sim, evaluation, zone, farm, plot):
    key = resource_key(farm, plot)
    with store._connect() as conn:
        operations = [json.loads(row[0]) for row in conn.execute(
            "SELECT payload FROM pump_simulation_operations WHERE resource_key=? ORDER BY created_at,operation_id", (key,))]
        events = [dict(operation_id=r[0], event_type=r[1], timestamp_utc=r[2], outcome=r[3])
                  for r in conn.execute("SELECT operation_id,event_type,timestamp_utc,outcome FROM pump_simulation_events WHERE resource_key=? ORDER BY timestamp_utc,rowid", (key,))]
        # The accepted application schema timestamps a policy with `configured_at`
        # (services/persistence.py CREATE TABLE pump_simulation_policies +
        # services/pump_simulation.py set_policy).  `updated_at` belongs to other
        # tables.  This value is diagnostic only - it is recorded, never asserted -
        # so the fix is to read the column the application actually writes.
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
    operations, events, policy, pragma, usage = _persisted(app.store, sim, evaluation, zone, FARM, PLOT)

    local_first = first_confirmation.astimezone(zone).date().isoformat()
    local_second = second_confirmation.astimezone(zone).date().isoformat()
    local_evaluation = evaluation.astimezone(zone).date().isoformat()
    crossing = local_first != local_evaluation
    paths = {"direct": direct, "workflow": workflow.get("rule4_independent"), "http": http_rule4}
    exact = {}
    with localcontext() as context:
        context.prec = 1200
        prior = Fraction.from_float(float(first["delivered_ml"])) + Fraction.from_float(float(second["delivered_ml"]))
        for name, result in paths.items():
            if not isinstance(result, dict):
                continue
            dose = result.get("details", {}).get("dose_ml")
            if isinstance(dose, (int, float)):
                exact[name] = {
                    "used_plus_dose_le_149": (Fraction.from_float(float(first["delivered_ml"])) + Fraction.from_float(float(second["delivered_ml"])) + Fraction.from_float(float(dose))) <= Fraction.from_float(149.0),
                    "prior_confirmations_exact_fraction": str(prior),
                    "dose_exact_binary64_fraction": str(Fraction.from_float(float(dose))),
                    "dose_decimal_from_float": str(Decimal.from_float(float(dose))),
                }
    if _digest(farm_locations) != farm_digest:
        raise RuntimeError("timezone fixture changed during the application diagnostic")
    result_path = Path(os.environ["A3_ROOT"]) / "evidence" / "r4-r3" / f"{case}-{run_id}.json"
    report = {
        "schema": "cp01b-r4r3-actual-accounting-diagnostic-v1",
        "scope": "ACTUAL_APPLICATION_DIAGNOSTIC_NOT_ACCEPTANCE",
        "case": case,
        "candidate": {"head": os.environ.get("AGRISENSE_R4_CANDIDATE_HEAD"), "tree": os.environ.get("AGRISENSE_R4_CANDIDATE_TREE")},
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
        "confirmation_dates": {"148_ml": first_confirmation.isoformat(), "148_ml_local_day": local_first,
            "0_1_ml": second_confirmation.isoformat(), "0_1_ml_local_day": local_second,
            "evaluation_local_day": local_evaluation, "first_confirmation_crosses_local_day": crossing},
        "persisted_operations": operations,
        "persisted_events": events,
        "policy_row": policy,
        "daily_exact_used_fraction": str(usage.get("_exact_daily_used")),
        "cycle_exact_used_fraction": str(usage.get("_exact_cycle_used")),
        "lifetime_exact_fraction": str(prior),
        "direct_workflow_http": paths,
        "http_status_code": response.status_code,
        "database_snapshot_unchanged_by_advisory_paths": before == after,
        "independent_binary64_oracle": exact,
        "no_physical_actuation": all(isinstance(r, dict) and r.get("pump_command_sent") is False for r in paths.values()),
        "interpretation": {"prospective_mechanism": "MEASURED_FOR_THIS_SYNTHETIC_CASE",
            "historical_failure_consistency": "TO_BE_RECONCILED_PER_NODE",
            "historical_individual_cause": "NOT_ESTABLISHED_BY_SYNTHETIC_REPRODUCTION"},
    }
    result_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(result_path.parent, 0o700)
    _write_report(result_path, report)
    assert response.status_code == 200, f"HTTP workflow status {response.status_code}"
    assert all(isinstance(r, dict) for r in paths.values()), "one or more actual decision paths missing"
    assert report["no_physical_actuation"] is True, "physical actuation observed; abort"
    assert report["database_snapshot_unchanged_by_advisory_paths"] is True, "advisory decision path mutated DB"
    if case == "same-day":
        assert crossing is False, "fixture failed to produce same trusted local calendar day"
    else:
        assert crossing is True, "fixture failed to cross trusted local midnight"
    print(json.dumps({"R4_R3_ACCOUNTING_CASE": case, "report": str(result_path),
                      "effective_timezone": zone_name, "crossed_local_midnight": crossing,
                      "http_status": response.status_code, "no_actuation": True}, sort_keys=True))


def test_same_day():
    _run("same-day", datetime.fromisoformat("2026-12-03T12:19:54+00:00"), "UTC")


def test_midnight_crossing():
    _run("midnight-crossing", datetime.fromisoformat("2026-12-03T22:19:54+00:00"), "Africa/Cairo")
