"""G01: actual controlled receiver process reassignment; nonauthoritative."""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import subprocess
import sys

import pytest


@pytest.mark.parametrize('mode', ['positive', 'negative'])
def test_g01_selected_process_identity(mode, run_root, pki, password_file, passwords, ports, recorder):
    port = ports.next()
    child_exit_path = run_root.path('g01-' + mode + '-child-exit.txt')
    worker = Path(__file__).with_name('g01_worker.py')
    assignment = json.dumps({'pki': {k: str(v) for k, v in pki.items()},
                             'password_file': str(password_file), 'passwords': passwords,
                             'port': port}).encode()
    # Shell preserves actual worker exit as its own exit; the parent records both.
    shell = '"$1" "$2" "$3"; rc=$?; printf "%s\\n" "$rc" > "$4"; exit "$rc"'
    cmd = ['sh', '-c', shell, 'g01-wrapper', sys.executable, str(worker), mode, str(child_exit_path)]
    with recorder.control('A7-R1-G01-' + mode, family='supported_configuration',
                          title='real selected process assignment ' + mode,
                          expected='valid selected lifecycle and causal bounded ' + mode,
                          causal_stage='selected_receiver_process_identity') as ctl:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, start_new_session=True)
        try:
            stdout, stderr = proc.communicate(assignment, timeout=90)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            raise
        run_root.path('g01-' + mode + '-stdout.txt').write_bytes(stdout)
        run_root.path('g01-' + mode + '-stderr.txt').write_bytes(stderr)
        child_exit = int(child_exit_path.read_text().strip())
        result = json.loads(run_root.path('g01-' + mode + '.json').read_text())
        ctl.observe(worker=result, child_exit=child_exit, enclosing_exit=proc.returncode,
                    expected_negative_child_failure=(mode == 'negative'))
        assert child_exit == proc.returncode
        assert result['initial_validation'] and result['delivery_exact']
        assert result['listener_connect_ex_after'] != 0
        assert result['original_exit'] == 0 and result['broker_exit'] == 0
        if mode == 'positive':
            assert child_exit == 0 and result['final_validation']
            assert result['replacement_exit'] is None
        else:
            assert child_exit != 0
            assert result['original_reaped'] and result['original_receiver_exit'] == 0
            assert result['replacement']['alive'] and result['replacement_alive_at_validator_call']
            assert result['replacement_same_namespace'] and result['replacement_executable_differs']
            assert result['rejection_type'] == 'UnsupportedProfile'
            assert result['rejection_message'] == 'receiver process identity or namespace mismatch'
            assert result['replacement_exit'] is not None
            assert b'UnsupportedProfile: receiver process identity or namespace mismatch' in stderr
        assert not stdout
        ctl.note('Controlled handle reassignment of an owned process, not in-place attack or continuous monitoring.')
        ctl.finish('PASS')
