"""Run every test file. Usage: python3 run_all_tests.py"""
import os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__))
bad = 0
for t in ("test_rules", "test_sim_greenhouse", "test_sim_irrigation", "test_decision_log", "test_integration"):
    r = subprocess.run([sys.executable, os.path.join(here, "tests", t + ".py")],
                       capture_output=True, text=True)
    last = (r.stderr.strip().splitlines() or ["?"])[-1]
    print(f"{t:22s} {'OK' if r.returncode == 0 else 'FAIL'}  {last}")
    bad += r.returncode != 0
sys.exit(1 if bad else 0)
