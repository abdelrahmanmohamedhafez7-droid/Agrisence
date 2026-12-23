"""The new risk in the Rule 4 text fix: values the 648-case comparison did not cover.

usage (from the lane root): python <this file> <entry commit>
Runs the module as it was at <entry commit> and as it is now on fine, extreme and unusable moisture
values. Fails if anything but `reasons` differs, if only one of them raises, or if a printed moisture
falls on the other side of a threshold than the value the rule compared. Writes nothing in the lane's code.
"""
import json, pathlib, re, subprocess, sys, types
from datetime import datetime, timedelta, timezone
sys.path.insert(0, ".")
sys.dont_write_bytecode = True
from rules.common import Reading

NOW, base = datetime(2026, 12, 22, 12, tzinfo=timezone.utc), sys.argv[1]
def load(name, text):
    mod = types.ModuleType(name); mod.__file__ = str(pathlib.Path("services/rule4_simulation.py").resolve()); mod.__package__ = "services"
    sys.modules[name] = mod; exec(compile(text, name, "exec"), mod.__dict__); return mod
old = load("r4_entry", subprocess.check_output(["git", "show", f"{base}:./services/rule4_simulation.py"], text=True))
new = load("r4_now", pathlib.Path("services/rule4_simulation.py").read_text())
profile = old.load_simulation_thresholds()
fine = [limit + sign * step for limit in (30, 40, 50) for sign in (1, -1) for step in (0.0, .05, .04, .05 - 1e-9, .005, .0049, 1e-4, 1e-7, 1e-12, 3.6e-15 * limit / 30)]
odd = [0, 0.0, -0.0, 5e-324, 1e-7, 100, 100.0, 99.99999999, 29.950000000000003, 1 / 3 * 90, -0.01, 100.01, 1e308,
       float("nan"), float("inf"), float("-inf"), True, "30", None]
last = {"last_dose_ml": 150.0, "prev_moisture_vwc_pct": 20.0}
states = {"idle": {}, "running": {"irrigating": True, "cycle_active": True}, "open": {"cycle_active": True, "last_dose_time": NOW - timedelta(hours=1), **last}}
def run(mod, v, state):
    try:
        r = mod.simulation_irrigation_decision("tomato", "vegetative", "mineral_soil", None if v is None else Reading(v, "%VWC", NOW - timedelta(seconds=1), "capacitive_calibrated"), None,
            {"dose_ml": 150.0, "max_daily_ml": 5000.0, "max_cycle_ml": 1000.0, "max_run_s": 300.0, "flow_ml_per_min": 105.0, "wait_s": 300.0, "min_response_pct": .5},
            {"daily_used_ml": 0.0, "cycle_used_ml": 0.0, "irrigating": False, "daily_date": NOW.date().isoformat(), **state},
            method="capacitive_calibrated", now=NOW, simulation_profiles=profile, environment="greenhouse",
            water_source={"type": "tank", "tank": {"level_pct": {"value": 80.0, "unit": "%", "timestamp": NOW.isoformat(), "quality": "ok"}}})
        return json.loads(json.dumps(r.to_dict(), default=str))
    except Exception as error:  # the comparison is whether both do the same
        return {"raised": type(error).__name__, "reasons": [str(error)]}
cases = said = contradicted_before = 0; raised = []; longest = ""; decisions = {}
for v in fine + odd:
    for name, state in states.items():
        a, b = run(old, v, state), run(new, v, state); ra, rb = a.pop("reasons"), b.pop("reasons")
        assert repr(a) == repr(b), (v, name, a, b)
        assert len(ra) == len(rb), (v, name, ra, rb)
        cases += 1
        if "raised" in b: raised.append([repr(v), name, b["raised"]]); continue
        decision = b.get("details", {}).get("decision"); decisions[str(decision)] = decisions.get(str(decision), 0) + 1
        for reasons, now in ((ra, False), (rb, True)):
            for text in reasons:
                hit = re.match(r"Moisture (?:is )?([^% ]+)% VWC", text)
                if not hit: continue
                wrong = any((float(hit[1]) >= limit) != (v >= limit) for limit in (30, 40, 50))
                if now:
                    assert not wrong, (v, name, text); said += 1; longest = max(longest, hit[1], key=len)
                else: contradicted_before += wrong
out = {"entry": base, "cases": cases, "non_text_output_identical": cases, "sentences_with_moisture_checked": said, "sentences_on_the_wrong_side_now": 0,
       "sentences_on_the_wrong_side_at_entry": contradicted_before, "raised_by_both_alike": raised, "longest_moisture_text": longest, "decisions": decisions}
pathlib.Path(__file__).parent.with_name("results").joinpath("rule4_text_risks.json").write_text(json.dumps(out, indent=1) + "\n"); print(json.dumps(out))
