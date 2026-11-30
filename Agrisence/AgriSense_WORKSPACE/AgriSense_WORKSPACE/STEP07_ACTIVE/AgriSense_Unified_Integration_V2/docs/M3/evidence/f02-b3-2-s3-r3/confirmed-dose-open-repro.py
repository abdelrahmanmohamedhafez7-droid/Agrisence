"""Reproduce remaining confirmed-dose unexpected storage failure classification."""
import tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from pytest import MonkeyPatch
import api.app as app
from test_confirmed_dose_trusted_adapter import _client, _payload, ADAPTER
m=MonkeyPatch()
client,store=_client(m,Path(tempfile.mkdtemp()))
def fail(*a,**kw): raise RuntimeError('synthetic-secret /private/dose-db')
m.setattr(store,'record_confirmed_irrigation',fail)
r=client.post('/api/v1/irrigation/confirmed-dose',json=_payload(farm='f',plot='p'),headers=ADAPTER)
print('status:',r.status_code,'body:',r.text)
m.undo()
