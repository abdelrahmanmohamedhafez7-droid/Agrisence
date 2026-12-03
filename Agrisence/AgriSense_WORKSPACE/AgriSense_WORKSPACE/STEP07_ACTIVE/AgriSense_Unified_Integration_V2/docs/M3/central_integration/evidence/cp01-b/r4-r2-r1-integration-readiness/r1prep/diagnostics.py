"""Future diagnostic case compiler; parses source, never imports application.

A case set is generated only from an actual farm entry in the trusted source
config. The current config has zero farms, so no timezone is synthesized here.
"""
from __future__ import annotations
import ast,hashlib,json
from datetime import datetime,timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

HISTORICAL_FAILED_NODE_IDS=(
 'tests.test_f02_b3_2_s3_r16_numerical::test_actual_sqlite_history_direct_and_http_workflow_authority',
 'tests.test_f02_b3_2_s3_r16_numerical::test_sqlite_policy_and_usage_are_read_in_same_snapshot',
 'tests.test_f02_b3_2_s3_r17_accounting::test_real_persisted_confirmations_exact_sum_independent_of_operation_order',
 'tests.test_f02_b3_2_s3_r17_accounting::test_confirmation_replaces_only_own_reservation_preserving_prior_exact_usage',
 'tests.test_f02_b3_2_s3_r17_accounting::test_successful_confirmation_replaces_own_reservation_once',
 'tests.test_f02_b3_2_s3_r18_accounting::test_malformed_confirmed_delivery_direct_http_workflow_fails_closed_and_mutation_recreates',
 'tests.test_f02_b3_2_s3_r18_accounting::test_stale_advisory_does_not_authorize_later_creation_after_policy_change',
 'tests.test_f02_b3_2_s3_r18_a06::test_concurrent_policy_commit_between_advisory_and_create_is_recomputed_and_durable',
 'tests.test_f02_b3_2_s3_r18_a06::test_workflow_policy_cycle_and_usage_share_one_snapshot_during_concurrent_commit',
)
REQUIRED_CAPTURE=('trusted_farm_timezone','farm_locations_sha256','operation_timestamps','confirmation_timestamps','farm_local_dates','daily_usage_ml','lifetime_usage_ml','reservations_ml','policy','dose_decision','direct_result','http_result','workflow_result','sqlite_before_sha256','sqlite_after_sha256','a3_assignment_path')

def production_signatures(pump_source:Path,weather_source:Path,persistence_source:Path)->dict:
 result={}
 for label,path,names in (
  ('pump',pump_source,{'_trusted_farm_timezone','_local_day','_usage_today_and_lifetime','get_usage'}),
  ('weather',weather_source,{'trusted_farm_timezone','load_farm_locations'})):
  tree=ast.parse(path.read_text(encoding='utf-8'));found=[]
  for node in ast.walk(tree):
   if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name in names:
    found.append({'name':node.name,'line':node.lineno,'signature':ast.unparse(node.args)})
  result[label]={'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'functions':sorted(found,key=lambda x:(x['line'],x['name']))}
 path=persistence_source;tree=ast.parse(path.read_text(encoding='utf-8'));schemas=[]
 for node in ast.walk(tree):
  if isinstance(node,ast.Constant) and isinstance(node.value,str) and 'CREATE TABLE IF NOT EXISTS pump_simulation_' in node.value:
   sql=node.value.strip()
   schemas.append({'table':sql.split('CREATE TABLE IF NOT EXISTS ',1)[1].split('(',1)[0].strip(),'source_line':node.lineno if hasattr(node,'lineno') else None,'sql':sql,'sql_sha256':hashlib.sha256(sql.encode()).hexdigest()})
 result['persistence']={'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'pump_tables':sorted(schemas,key=lambda x:x['table'])}
 return result

def trusted_farm_timezone(config_path:Path,farm:str)->tuple[str,str]:
 def unique_pairs(pairs):
  result={}
  for key,value in pairs:
   if key in result:raise ValueError('duplicate trusted configuration key')
   result[key]=value
  return result
 raw=config_path.read_bytes();data=json.loads(raw,object_pairs_hook=unique_pairs)
 farms=data.get('farms') if isinstance(data,dict) else None
 if not isinstance(farms,dict) or not farms:raise ValueError('trusted farm timezone unavailable: configured farm map is empty')
 names=[name.strip().lower() for name in farms if isinstance(name,str) and name.strip()]
 if len(names)!=len(set(names)):raise ValueError('ambiguous farm identity in trusted configuration')
 matches=[entry for name,entry in farms.items() if isinstance(name,str) and name.strip().lower()==farm.strip().lower()]
 if len(matches)!=1 or not isinstance(matches[0],dict):raise ValueError('farm identity is absent or ambiguous in trusted configuration')
 zone=matches[0].get('timezone')
 if not isinstance(zone,str) or not zone.strip():raise ValueError('farm entry has no trusted timezone')
 ZoneInfo(zone)
 return zone,hashlib.sha256(raw).hexdigest()

def deterministic_cases(zone:str, evaluation_local_date:str)->dict:
 """Make independent same-day and midnight-crossing expected partitions."""
 tz=ZoneInfo(zone);day=datetime.fromisoformat(evaluation_local_date).date()
 if day.isoformat()!=evaluation_local_date:raise ValueError('evaluation date must be ISO local date')
 same=[datetime.combine(day,datetime.min.time(),tz)+timedelta(hours=9),datetime.combine(day,datetime.min.time(),tz)+timedelta(hours=15)]
 cross=[datetime.combine(day,datetime.min.time(),tz)+timedelta(hours=23,minutes=50),datetime.combine(day+timedelta(days=1),datetime.min.time(),tz)+timedelta(minutes=10)]
 def serialize(name,events,evaluation):
  dates=[x.astimezone(tz).date().isoformat() for x in events]
  usage=[{'timestamp':x.isoformat(),'local_date':d,'confirmed_ml':str(v)} for x,d,v in zip(events,dates,('148.0','0.1'))]
  today=evaluation.astimezone(tz).date().isoformat()
  daily=sum((Decimal(x['confirmed_ml']) for x in usage if x['local_date']==today),Decimal(0))
  lifetime=sum((Decimal(x['confirmed_ml']) for x in usage),Decimal(0))
  return {'case_id':name,'timezone':zone,'evaluation_at':evaluation.isoformat(),'events':usage,'expected_local_dates':dates,'expected_daily_usage_ml':str(daily),'expected_lifetime_usage_ml':str(lifetime),'required_observation':'persisted actual confirmation timestamp; direct, HTTP, workflow surfaces; same assigned SQLite DB'}
 return {'schema':'cp01b-r1-diagnostic-case-set-v1','timezone':zone,'same_local_day':serialize('same-local-day',same,same[1]),'midnight_crossing':serialize('midnight-crossing',cross,cross[1]),'application_execution':'NOT_RUN','synthetic_expected_partition_only':True}

def validate_actual_capture(capture:dict,case:dict)->list[str]:
 problems=[]
 for key in REQUIRED_CAPTURE:
  if key not in capture:problems.append('missing:'+key)
 if capture.get('scope')!='ACTUAL_APPLICATION_PROBE':problems.append('scope-not-actual')
 if capture.get('trusted_farm_timezone')!=case.get('timezone'):problems.append('trusted-timezone-mismatch')
 if capture.get('farm_local_dates')!=case.get('expected_local_dates'):problems.append('local-date-semantic-mismatch')
 if capture.get('daily_usage_ml')!=case.get('expected_daily_usage_ml'):problems.append('daily-usage-semantic-mismatch')
 if capture.get('lifetime_usage_ml')!=case.get('expected_lifetime_usage_ml'):problems.append('lifetime-usage-semantic-mismatch')
 for key in ('direct_result','http_result','workflow_result'):
  if key in capture and not isinstance(capture[key],dict):problems.append('malformed:'+key)
 return problems
