"""M3-B — production startup / import-order regression (REAL models).

The backend lazy-imports torch (disease path) and tensorflow (climate path).
If TensorFlow loads first, the disease path's torch import aborts the process
("bitcode-mdindex-threshold registered more than once"). This test encodes both
import orders in isolated subprocesses and requires both to exit cleanly.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run_order(order: str):
    snippet = f"""
import sys, io, math
from datetime import datetime, timezone, timedelta
from PIL import Image
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from api.app import app

print('IMPORTED {order}')
client = TestClient(app)

def post_readings(client, farm):
    now = datetime.now(timezone.utc)
    for i in range(6):
        r = client.post('/api/v1/readings', json={{
            'Tair': 23.5 + 0.1*i, 'Rhair': 78.0 + 0.1*i, 'CO2air': 435,
            'VentLee': 0, 'Ventwind': 0,
            'timestamp': (now - timedelta(minutes=25 - 5*i)).isoformat(),
            'external': {{'Tout': 18.5, 'Rhout': 82.0, 'Windsp': 2.5, 'Rain': 0, 'Iglob': 100}},
            'farm': farm, 'plot': 'plot-startup',
        }})
        assert r.status_code == 200, r.text

def disease_predict(client):
    img = Image.new('RGB', (1400, 900), (34, 120, 40))
    buf = io.BytesIO()
    img.save(buf, format='JPEG')
    img_bytes = buf.getvalue()
    r = client.post('/api/v1/disease/predict',
                    files={{'file': ('t.jpg', img_bytes, 'image/jpeg')}},
                    data={{'crop_type': 'tomato'}})
    assert r.status_code == 200, r.text
    pred = r.json()['prediction']
    assert pred.get('crop_type') == 'tomato', pred
    assert pred.get('status') == 'classified', pred
    assert isinstance(pred.get('predicted_class'), str) and pred.get('predicted_class'), pred
    assert pred.get('predicted_class').startswith('Tomato___'), pred
    assert 0.0 <= pred.get('confidence', -1) <= 1.0, pred
    assert pred.get('model_version') == 'tomato-model-v1.0.0-integration', pred
    return pred

def climate_cycle(client, farm):
    r = client.post('/api/v1/cycle', json={{'crop': 'tomato', 'stage': 'vegetative', 'farm': farm, 'plot': 'plot-startup'}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body.get('status') == 'completed', body
    pred = body.get('prediction') or {{}}
    assert pred.get('temperature_forecast_method') == 'persistence_fallback', pred
    assert math.isfinite(pred.get('Predicted_Tair', float('nan'))), pred
    assert math.isfinite(pred.get('Predicted_Rhair', float('nan'))), pred
    assert 0.0 <= pred.get('Predicted_Rhair', -1) <= 100.0, pred
    safety = body.get('safety') or {{}}
    assert safety.get('actuator_execution_performed') is False, safety
    assert safety.get('pump_command_sent') is False, safety
    assert safety.get('esp32_connected') is False, safety
    ventilation = (body.get('controllers') or {{}}).get('ventilation') or {{}}
    assert ventilation.get('executed') is False, ventilation
    # Rule 3 receives the real model forecast (never synthetic/replaced).
    decisions = body.get('decisions') or {{}}
    rule3 = (decisions.get('results') or {{}}).get('rule3') or {{}}
    details = rule3.get('details') or {{}}
    forecast = details.get('forecast')
    assert isinstance(forecast, dict) and 'temp_10m' in forecast and 'rh_10m' in forecast, details
    assert abs(forecast.get('temp_10m', 0) - pred.get('Predicted_Tair', 0)) < 1e-6, details
    assert forecast.get('rh_10m') == forecast.get('rh_10m') and abs(forecast.get('rh_10m', 0) - pred.get('Predicted_Rhair')) < 1e-4, details
    return body

farm = 'startup-probe-{order}'
if {order!r} == 'disease_first':
    pred = disease_predict(client)
    print('DISEASE_OK class=' + str(pred.get('predicted_class')))
    post_readings(client, farm)
    body = climate_cycle(client, farm)
    print('CLIMATE_OK status=' + str(body.get('status')))
    for code in ['climate-cycle']:
        print('CLIMATE_CYCLE_COMPLETE {order}')
else:
    post_readings(client, farm)
    body = climate_cycle(client, farm)
    print('CLIMATE_OK status=' + str(body.get('status')))
    pred = disease_predict(client)
    print('DISEASE_OK class=' + str(pred.get('predicted_class')))
print('SEQUENCE_COMPLETE {order}')
"""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    result = subprocess.run(
        [sys.executable, "-c", snippet],
        capture_output=True, text=True, env=env, cwd=str(ROOT), timeout=300,
    )
    out = result.stdout + "\n" + result.stderr
    return result.returncode, out
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    result = subprocess.run(
        [sys.executable, "-c", snippet],
        capture_output=True, text=True, env=env, cwd=str(ROOT), timeout=300,
    )
    out = result.stdout + "\n" + result.stderr
    return result.returncode, out


def test_import_order_disease_first_subprocess():
    code, output = _run_order("disease_first")
    assert code == 0, output
    assert "DISEASE_OK" in output
    assert "CLIMATE_OK" in output
    assert "SEQUENCE_COMPLETE disease_first" in output


def test_import_order_climate_first_subprocess():
    code, output = _run_order("climate_first")
    assert code == 0, output
    assert "CLIMATE_OK" in output
    assert "DISEASE_OK" in output
    assert "SEQUENCE_COMPLETE climate_first" in output


def test_pure_import_subprocess():
    snippet = "import api.app\nprint('STARTUP_OK')"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    result = subprocess.run(
        [sys.executable, "-c", snippet],
        capture_output=True, text=True, env=env, cwd=str(ROOT), timeout=120,
    )
    out = result.stdout + result.stderr
    assert result.returncode == 0, out
    assert "STARTUP_OK" in out
