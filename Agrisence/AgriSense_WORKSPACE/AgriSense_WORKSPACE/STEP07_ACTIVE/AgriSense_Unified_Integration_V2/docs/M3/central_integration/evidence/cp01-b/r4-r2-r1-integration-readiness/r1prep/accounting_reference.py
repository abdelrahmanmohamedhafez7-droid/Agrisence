"""R4-A diagnostic validators and date/arithmetic references; never imports app code."""
from __future__ import annotations
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from fractions import Fraction
import json

HISTORICAL_NODES=(
('tests.test_f02_b3_2_s3_r16_numerical::test_actual_sqlite_history_direct_and_http_workflow_authority','0.9 vs 0.8','0.8'),
('tests.test_f02_b3_2_s3_r16_numerical::test_sqlite_policy_and_usage_are_read_in_same_snapshot','0.9 vs 0.8','dose 0.8; max_daily 149.0'),
('tests.test_f02_b3_2_s3_r17_accounting::test_real_persisted_confirmations_exact_sum_independent_of_operation_order','Fraction(3602879701896397,36028797018963968)','Fraction(148)+Fraction(0.1)'),
('tests.test_f02_b3_2_s3_r17_accounting::test_confirmation_replaces_only_own_reservation_preserving_prior_exact_usage','Fraction(183746864796716237,36028797018963968)','Fraction(148)+Fraction(0.1)+Fraction(uncertain_ml)'),
('tests.test_f02_b3_2_s3_r17_accounting::test_successful_confirmation_replaces_own_reservation_once','Fraction(3602879701896397,18014398509481984)','Fraction(148)+Fraction(0.1)+Fraction(reservation_ml)'),
('tests.test_f02_b3_2_s3_r18_accounting::test_malformed_confirmed_delivery_direct_http_workflow_fails_closed_and_mutation_recreates','0.9 vs 0.8','0.8'),
('tests.test_f02_b3_2_s3_r18_accounting::test_stale_advisory_does_not_authorize_later_creation_after_policy_change','reservation 0.9 vs 0.8','reservation 0.8'),
('tests.test_f02_b3_2_s3_r18_a06::test_concurrent_policy_commit_between_advisory_and_create_is_recomputed_and_durable','reservation 0.9 vs 0.8','reservation 0.8'),
('tests.test_f02_b3_2_s3_r18_a06::test_workflow_policy_cycle_and_usage_share_one_snapshot_during_concurrent_commit','daily 0.1 vs 148.1','daily 148.1'),)
FIXTURE={'evaluation_utc':'2026-12-03T00:19:54+00:00','events':[
 {'id':'r16-first','operation_created_offset_s':-1600,'confirmed_offset_s':-1513,'amount_ml':'148.0'},
 {'id':'r16-second','operation_created_offset_s':-1100,'confirmed_offset_s':-1091,'amount_ml':'0.1'},
 {'id':'r17-reverse-first','operation_created_offset_s':-1600,'confirmed_offset_s':-1591,'amount_ml':'0.1'},
 {'id':'r17-reverse-second','operation_created_offset_s':-1100,'confirmed_offset_s':-1013,'amount_ml':'148.0'}]}
def local_date(utc_iso:str,zone:str)->str:
 dt=datetime.fromisoformat(utc_iso)
 if dt.tzinfo is None:raise ValueError('timestamp must be timezone-aware')
 return dt.astimezone(ZoneInfo(zone)).date().isoformat()
def reference_partition(zone='UTC',case='forward'):
 if case not in ('forward','reverse'):raise ValueError('unknown fixture case')
 evaluation=datetime.fromisoformat(FIXTURE['evaluation_utc']); rows=[]
 events=FIXTURE['events'][:2] if case=='forward' else FIXTURE['events'][2:]
 for e in events:
  ts=datetime.fromtimestamp(evaluation.timestamp()+e['confirmed_offset_s'],timezone.utc)
  rows.append({'id':e['id'],'confirmed_at_utc':ts.isoformat(),'local_date':ts.astimezone(ZoneInfo(zone)).date().isoformat(),'amount_ml':e['amount_ml']})
 day=evaluation.astimezone(ZoneInfo(zone)).date().isoformat()
 daily={}
 for r in rows:
  if r['local_date']==day:daily[r['id']]=Fraction(float(r['amount_ml']))
 return {'zone':zone,'evaluation_local_date':day,'events':rows,'daily_exact_ml':str(sum(daily.values(),Fraction(0))),'lifetime_exact_ml':str(sum((Fraction(float(r['amount_ml'])) for r in rows),Fraction(0)))}
def validate_application_capture(capture:dict)->list[str]:
 """Compare future actual probe capture with required dimensions; no app methods guessed."""
 problems=[]
 required=('trusted_farm_timezone','farm_locations_sha256','operation_timestamps','confirmation_timestamps','farm_local_dates','daily_usage_ml','lifetime_usage_ml','reservations_ml','policy','dose_decision','direct_result','http_result','workflow_result','sqlite_before_sha256','sqlite_after_sha256','a3_assignment_path')
 for k in required:
  if k not in capture:problems.append('missing:'+k)
 if capture.get('scope')!='ACTUAL_APPLICATION_PROBE':problems.append('not-an-actual-application-capture')
 if not isinstance(capture.get('farm_locations_sha256'),str) or len(capture.get('farm_locations_sha256',''))!=64:problems.append('timezone-source-not-hashed')
 for key in ('direct_result','http_result','workflow_result'):
  if key in capture and not isinstance(capture[key],dict):problems.append('malformed:'+key)
 return problems
def summary():return {'schema':'cp01b-r4-accounting-reference-v1','scope':'STANDARD_LIBRARY_ONLY_NOT_APPLICATION_EVIDENCE','historical_nodes_preserved':[x[0] for x in HISTORICAL_NODES],'utc_forward':reference_partition('UTC'),'cairo_forward':reference_partition('Africa/Cairo'),'utc_reverse_daily_expected':'148.0','all_nine_actual_causes_established':False}
