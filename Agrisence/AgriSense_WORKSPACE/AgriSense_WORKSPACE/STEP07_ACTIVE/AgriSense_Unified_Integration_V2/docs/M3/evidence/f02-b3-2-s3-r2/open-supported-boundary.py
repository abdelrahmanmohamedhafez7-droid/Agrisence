"""Reproduce a remaining greenhouse-cycle internal-error classification gap."""
import tempfile
from datetime import datetime, timezone
from types import SimpleNamespace
from fastapi.testclient import TestClient
import api.app as app
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation
from test_m3_e_climate_cycle_vent import _buffer, _Predictor, _Router, FARM, PLOT
store=GreenhouseStore(tempfile.mktemp(suffix='.sqlite'))
app.store=store;app.vent_sim=VentSimulation(store);app.predictor=_Predictor();app.crop_router=_Router();app.models_loaded=True
now=datetime.now(timezone.utc);app._now_utc=lambda:now
app._clear_all_buffers();_buffer(SimpleNamespace(now=now),farm=FARM,plot=PLOT)
def fail(*args,**kwargs):raise RuntimeError('synthetic-secret /private/database/path')
store.get_irrigation_state=fail
payload={'crop':'tomato','stage':'vegetative','farm':FARM,'plot':PLOT,'irrigation':{},'medium':'mineral_soil','moisture_method':'capacitive_calibrated'}
r=TestClient(app.app,raise_server_exceptions=False).post('/api/v1/cycle',json=payload)
print('status:',r.status_code,'response:',r.text)
app._clear_all_buffers()
