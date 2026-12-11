"""G01: actual controlled selected receiver process reassignment; nonauthoritative."""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import subprocess
import sys

import pytest


def _run(run_root, pki, password_file, passwords, ports, recorder, mode):
    port = ports.next()
    child_exit_path = run_root.path("g01-" + mode + "-child-exit.txt")
    worker = Path(__file__).with_name("g01_worker.py")
    assignment = json.dumps({"pki": {k: str(v) for k, v in pki.items()},
                             "password_file": str(password_file), "passwords": passwords,
                             "port": port}).encode()
    # The wrapper's exit is the worker's exit; both are recorded independently.
    shell = '"$1" "$2" "$3"; rc=$?; printf "%s\\n" "$rc" > "$4"; exit "$rc"'
    cmd = ["sh", "-c", shell, "g01-wrapper", sys.executable, str(worker), mode, str(child_exit_path)]
    assert not run_root.path("g01-" + mode + ".json").exists()
    with recorder.control("A7-R1-G01-" + mode, family="supported_configuration",
                          title="real selected receiver process assignment " + mode,
                          expected=("valid selected TLS lifecycle delivers original bytes and the "
                                    "bounded child exits zero" if mode == "positive" else
                                    "valid selected TLS lifecycle then a live same-namespace, "
                                    "different-executable replacement is causally refused"),
                          causal_stage="selected_receiver_process_identity") as ctl:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, start_new_session=True)
        try:
            stdout, stderr = proc.communicate(assignment, timeout=90)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            raise
        run_root.path("g01-" + mode + "-stdout.txt").write_bytes(stdout)
        run_root.path("g01-" + mode + "-stderr.txt").write_bytes(stderr)
        assert child_exit_path.is_file(), stderr[-2000:]
        child_exit = int(child_exit_path.read_text().strip())
        result = json.loads(run_root.path("g01-" + mode + ".json").read_text())
        ctl.observe(worker=result, child_exit=child_exit, enclosing_exit=proc.returncode,
                    expected_negative_child_failure=(mode == "negative"))
        assert child_exit == proc.returncode
        assert result["mode"] == mode and result["initial_validation"]
        assert result["delivery_exact"] and result["delivery_principal"]
        assert result["broker"]["alive"] is True and result["receiver"]["alive"] is True
        assert result["broker"]["netns"] == result["executor_netns"]
        assert result["receiver"]["netns"] == result["broker"]["netns"]
        assert result["broker"]["netns"] != result["host_netns_exported"]
        assert result["original_exit"] == 0 and result["broker_exit"] == 0
        assert result["listener_connect_ex_after"] != 0
        if mode == "positive":
            assert child_exit == 0 and proc.returncode == 0
            assert result["final_validation"]
            assert result["replacement"] is None and result["replacement_exit"] is None
        else:
            assert child_exit != 0 and proc.returncode != 0
            assert result["original_reaped"] is True and result["original_receiver_exit"] == 0
            assert result["original_exit"] == 0
            assert result["replacement"]["alive"] is True
            assert result["replacement_alive_at_validator_call"] is True
            assert result["replacement_same_namespace"] is True
            assert result["replacement_executable_differs"] is True
            assert result["replacement"]["netns"] == result["broker_netns"]
            assert result["replacement"]["exe"] != result["receiver"]["exe"]
            assert result["receiver_netns_initial"] == result["broker_netns"]
            at_call = result["replacement_at_validator_call"]
            assert result["replacement"]["exe"] == os.path.realpath("/usr/bin/sleep")
            assert at_call["alive"] is True and at_call["exe"] == result["replacement"]["exe"]
            assert at_call["netns"] == result["broker_netns"]
            assert result["rejection_type"] == "UnsupportedProfile"
            assert result["rejection_message"] == "receiver process identity or namespace mismatch"
            assert result["replacement_exit"] is not None
            assert b"UnsupportedProfile: receiver process identity or namespace mismatch" in stderr
        assert not stdout
        ctl.note("Bounded controlled handle reassignment of an executor-owned process; "
                 "not in-place attacker replacement, a continuous monitor or an R3 postcondition.")
        ctl.finish("PASS")


def test_g01_positive_selected_lifecycle(run_root, pki, password_file, passwords, ports, recorder):
    _run(run_root, pki, password_file, passwords, ports, recorder, "positive")


def test_g01_controlled_process_reassignment_refused(run_root, pki, password_file, passwords, ports, recorder):
    _run(run_root, pki, password_file, passwords, ports, recorder, "negative")
