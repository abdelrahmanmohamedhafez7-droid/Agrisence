"""Compare simulated Rule 4 before and after the text change, over a state matrix.

usage (from the lane root): python <this file> <base commit>
Loads the module as it was at <base commit> and as it is now, runs both on the same inputs, and
fails if anything except `reasons` differs. Writes the changed sentences beside this file.
"""
import importlib.util, json, pathlib, subprocess, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, "."); sys.path.insert(0, "tests")
from rules.common import Reading

NOW = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)
base = sys.argv[1]
def load(name, text):
    path = pathlib.Path("services") / f"_{name}.py"            # beside the original: it resolves config by path
    path.write_text(text)
    try:
        spec = importlib.util.spec_from_file_location(name, path); mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod; spec.loader.exec_module(mod); return mod
    finally:
        path.unlink()
old = load("r4_before", subprocess.check_output(["git", "show", f"{base}:./services/rule4_simulation.py"], text=True))
new = load("r4_after", pathlib.Path("services/rule4_simulation.py").read_text())
last = {"last_dose_ml": 150.0, "prev_moisture_vwc_pct": 20.0}
states = {"idle": {}, "running": {"irrigating": True, "cycle_active": True},
          "open cycle, dosed 1 h ago": {"cycle_active": True, "last_dose_time": NOW - timedelta(hours=1), **last},
          "open cycle, dosed 100 s ago": {"cycle_active": True, "last_dose_time": NOW - timedelta(seconds=100), **last},
          "closed cycle, dosed 1 h ago": {"last_dose_time": NOW - timedelta(hours=1), **last},
          "open cycle, allowance spent": {"cycle_active": True, "cycle_used_ml": 1000.0}}
doses = {"150 ml": {}, "run limit 20 s": {"max_run_s": 20.0}, "4 s": {"max_run_s": 4.0}}
values = [None, 0, 12.4, 20.3, 29.9, 29.96, 30, 30.0001, 33, 36, 39.9, 39.96, 40, 45, 49.96, 50, 77, 100]
profile = old.load_simulation_thresholds()
cases = changed = 0; pairs = {}
for sname, state in states.items():
    for dname, dose in doses.items():
        for v in values:
            for tank in (80.0, 2.0):
                def run(mod):
                    r = mod.simulation_irrigation_decision("tomato", "vegetative", "mineral_soil",
                        None if v is None else Reading(v, "%VWC", NOW - timedelta(seconds=1), "capacitive_calibrated"), None,
                        {"dose_ml": 150.0, "max_daily_ml": 5000.0, "max_cycle_ml": 1000.0, "max_run_s": 300.0,
                         "flow_ml_per_min": 105.0, "wait_s": 300.0, "min_response_pct": .5, **dose},
                        {"daily_used_ml": 0.0, "cycle_used_ml": 0.0, "irrigating": False, "daily_date": NOW.date().isoformat(), **state},
                        method="capacitive_calibrated", now=NOW, simulation_profiles=profile, environment="greenhouse",
                        water_source={"type": "tank", "tank": {"level_pct": {"value": tank, "unit": "%", "timestamp": NOW.isoformat(), "quality": "ok"}}})
                    return json.loads(json.dumps(r.to_dict(), default=str))
                a, b = run(old), run(new); ra, rb = a.pop("reasons"), b.pop("reasons")
                assert a == b, (sname, dname, v, tank, a, b)
                assert len(ra) == len(rb)
                cases += 1
                if ra != rb:
                    changed += 1
                    if dname == "150 ml": pairs[f"{sname} | {v}% | {a['details']['decision']}"] = {
                        "before": [x for x in ra if x not in rb], "after": [x for x in rb if x not in ra]}
out = {"base": base, "cases": cases, "cases_with_identical_non_text_output": cases, "cases_with_changed_text": changed, "examples": pairs}
pathlib.Path(__file__).with_name("rule4_text_comparison.json").write_text(json.dumps(out, indent=1) + "\n")
print({k: v for k, v in out.items() if k != "examples"})
