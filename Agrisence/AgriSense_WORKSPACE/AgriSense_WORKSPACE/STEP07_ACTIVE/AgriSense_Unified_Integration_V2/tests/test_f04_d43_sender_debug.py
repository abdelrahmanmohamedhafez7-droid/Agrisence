"""Diagnostic retaining the sender gate failure; no mutation of Paho."""
import traceback
from iot import f04_sender_fence
from test_f04_normal_receiver_reconcile import _normal_run


def test_observe_sender_fence_initial_failure(tmp_path, f04_plugin_path, monkeypatch):
    original = f04_sender_fence.authorize
    def traced(*a, **kw):
        try: return original(*a, **kw)
        except Exception:
            traceback.print_exc()
            raise
    monkeypatch.setattr(f04_sender_fence, 'authorize', traced)
    _normal_run(tmp_path, f04_plugin_path, qualified=True, correlation_fault=True)
