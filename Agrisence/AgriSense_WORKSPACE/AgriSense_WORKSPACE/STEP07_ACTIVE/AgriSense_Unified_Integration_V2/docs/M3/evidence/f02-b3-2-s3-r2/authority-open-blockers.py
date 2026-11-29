"""Read-only reproductions: malformed location config and malformed policy ranges."""
import os,tempfile
from pathlib import Path
from services.pump_simulation import _trusted_farm_timezone, resolve_effective_policy
p=Path(tempfile.mkdtemp())/'locations.json';p.write_text('{bad json')
os.environ['AGRISENCE_FARM_LOCATIONS']=str(p)
print('malformed location timezone:',repr(_trusted_farm_timezone('farm')),'(None enables store.trusted_tz fallback)')
row={'resource_key':'synthetic','max_daily_ml':-1,'max_cycle_ml':-2,'max_run_s':-3,'nominal_flow_ml_per_min':-4,'tolerance_pct':-5,'low_tank_pct':-100,'tank_max_age_s':-7,'wait_s':-8,'min_response_pct':-9,'configured_by_event_id':'synthetic','configured_at':'synthetic','changes_audit':'[]'}
class C:
 def execute(self,*a):return self
 def fetchone(self):return row
policy,source=resolve_effective_policy(C(),'synthetic')
print('invalid numeric policy accepted:',source,{k:v for k,v in policy.items() if isinstance(v,float)})
