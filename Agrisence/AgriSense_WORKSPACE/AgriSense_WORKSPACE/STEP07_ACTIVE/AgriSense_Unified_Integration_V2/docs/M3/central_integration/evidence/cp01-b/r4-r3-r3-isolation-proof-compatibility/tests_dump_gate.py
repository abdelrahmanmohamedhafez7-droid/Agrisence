"""Fixture that captures the ACTUAL measured gate report from inside a real run."""
import json, os

def test_dump_gate_report(tmp_path):
    import a3_pytest_plugin as plugin
    payload = {
        'gate_report_full': plugin._gate_report,
        'bootstrap_gate_passed': plugin.a3_bootstrap._state.get('gate_passed'),
        'reuse_reason': getattr(plugin, 'A3_REUSE_REASON', None),
        'reused': plugin._creation is not None,
        'run_id': os.environ.get('A3_RUN_ID'),
    }
    out = os.environ['A3_ROOT'] + '/evidence/r4-r3-r3-gate-dump.json'
    with open(out, 'w') as fh:
        json.dump(payload, fh, indent=2, default=str)
    print('GATE_DUMP=' + json.dumps({'reused': payload['reused'], 'reason': payload['reuse_reason']}))
