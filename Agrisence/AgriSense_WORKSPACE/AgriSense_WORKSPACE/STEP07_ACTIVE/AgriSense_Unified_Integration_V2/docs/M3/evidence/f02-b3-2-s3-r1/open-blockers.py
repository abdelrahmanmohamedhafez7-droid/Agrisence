"""Reproduce remaining S3-R1 blockers at executable b050c95; no actuation."""
import tempfile
from datetime import datetime, timezone
from iot.sensor_math_reference import source_result
from test_f02_b3_2_feature_compatibility import sample
from test_m3_d_safety_contracts import _mk_block, _tank
from preprocessing.feature_compatibility import _consumer_feature, _feature_matrix
from services.vent_simulation import VentSimulation
from services.persistence import GreenhouseStore
import api.app as app
import api.unified_workflow as workflow

e = source_result(sample())
p = 'initialization_evidence.provenance'
print('1. supported vent initialization path:', p, '=>', _consumer_feature('vent_lifecycle', p))
sim = VentSimulation(GreenhouseStore(tempfile.mktemp(suffix='.sqlite')))
try:
    sim.initialize_state(farm='f', plot='p', state='closed', quality='ok',
        initialization_evidence={'provenance': e, 'synthetic': True}, event_id='e',
        simulation=True, simulation_confirmed=True, window='a')
except Exception as exc:
    print('   actual boundary:', type(exc).__name__, str(exc))
    print('   typed compatibility decision retained:', hasattr(exc, 'decision'))
print('2. tank.level_pct.unit ledger category:',
      _feature_matrix()['contracts']['s3.water_tank_level_pct_unit']['category'])
now = datetime.now(timezone.utc)
block = _mk_block(now, water_source=_tank(now))
block.update(simulation=True, simulation_confirmed=True)
item = workflow.WorkflowRequest(environment='open_field', scenario='monitor_existing_crop',
    crop='tomato', stage='vegetative', irrigation=block)
app.store = GreenhouseStore(tempfile.mktemp(suffix='.sqlite'))
def unexpected(*args, **kwargs):
    raise RuntimeError('reproduced unexpected programming error')
workflow.PumpSimulation.project_simulation_state = unexpected
r = workflow._independent_rule4(item)
print('3. unexpected error result:', r['status'], r['reason'])
print('   pump_command_sent:', r['pump_command_sent'])
