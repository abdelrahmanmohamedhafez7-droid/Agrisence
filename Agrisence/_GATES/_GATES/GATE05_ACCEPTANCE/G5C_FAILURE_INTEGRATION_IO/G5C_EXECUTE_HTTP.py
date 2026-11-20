"""Gate05 G5C: read-only deterministic HTTP I/O capture of failure, safety and integration.
No model mocks are invoked: climate/disease real-weight capture is preserved in G5B.
The weather provider is INJECTED for deterministic negative/variation tests, never live.
All inputs/outputs are captured verbatim; unavailable safety/agronomic evidence stays blocked.
"""
from __future__ import annotations

import argparse
import copy
import html
import json
import os
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
BASE='/api/v2'
FEATURES=('Tair','Rhair','CO2air','VentLee','Ventwind','Tout','Rhout','Windsp','Rain','Iglob')
READINGS={'Tair':26.0,'Rhair':71.0,'CO2air':570.0,'VentLee':15.0,'Ventwind':12.0,'Tout':23.0,'Rhout':60.0,'Windsp':2.0,'Rain':0.0,'Iglob':180.0}


def write(p,value):
 p.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False,default=str)+'\n',encoding='utf-8')


def scope(crop='tomato',farm='g5cFarm1',session='g5cSession1',plot='g5cPlot1',device='g5cDevice1'):
 return {'farm_id':farm,'plot_id':plot,'crop_id':crop,'device_id':device,'session_id':session}


def weather(mode='completed',temperature=24.0):
 if mode=='completed':
  return {'status':'completed','source':'open_meteo','weather':{'air_temperature_c':temperature,
   'air_temperature':temperature,'relative_humidity_pct':62.0,'air_humidity':62.0,
   'precipitation_mm':0.0,'wind_speed_kmh':11.0},'hourly_forecast':[],
   'weather_scored':False,'cache_hit':False}
 return {'status':mode,'source':'open_meteo','weather':None,'hourly_forecast':[],
         'weather_scored':False,'reason':'DETERMINISTIC_TEST_PROVIDER_'+mode}


def journey(env,scenario,crop=None,soil=None,gh=None,lat=True,climate=False,s=None):
 if s is None:s=scope('discovery' if scenario=='recommend_crop' else crop)
 w={'environment':env,'scenario':scenario,'crop':crop}
 if lat:w.update({'latitude':30.0444,'longitude':31.2357})
 if soil is not None:w.update({'soil':soil,'soil_type':'sandy'})
 if gh is not None:w['greenhouse_observations']=gh
 return {'scope':s,'workflow':w,'include_scoped_climate':climate}


def soil(ph=6.2,ec=1200):
 return {'timestamp':datetime.now(timezone.utc).isoformat(),'measurements':({'ec':ec} if ph is None else {'ph':ph,'ec':ec}),
         'npk_mode':'device_reported_unverified'}


def summary_body(body):
 if not isinstance(body,dict):return {'type':type(body).__name__}
 result={'status':body.get('status'),'weather_status':body.get('weather_status'),
         'missing':body.get('missing'),'scope':body.get('scope')}
 if isinstance(body.get('rules'),dict):
  result['rules']={k:(v.get('status') if isinstance(v,dict) else 'not_run') for k,v in body['rules'].items()}
 if isinstance(body.get('sensor_research_screening'),dict):
  sr=body['sensor_research_screening']
  result['screening']={'status':sr.get('status'),'research_candidate_count':sr.get('research_candidate_count'),
   'actual_crop_recommendations':sr.get('actual_crop_recommendations'),
   'overlap':{r['crop_id']:r['matched_generic_bands'] for r in sr.get('research_candidates_by_overlap_for_review_only',[])}}
 if 'readings_collected' in body:result['readings_collected']=body.get('readings_collected')
 if 'records' in body:result['history_returned']=body.get('returned')
 if 'detail' in body:result['error']=body['detail']
 if 'ack' in body:
  result['ack_state']=(body.get('ack') or {}).get('state')
 return {k:v for k,v in result.items() if v is not None}


def security_ok(body):
 if not isinstance(body,dict):return True
 keys=('physical_command_sent','simulation_command_sent','hardware_used','actuator_execution_performed',
       'pump_command_sent','irrigation_authorized','planting_authorized','automatic_treatment',
       'physical_command_authorized','simulation_command_authorized','pesticide_use_authorized')
 # Check only explicit safety/ack fields, not arbitrary client-submitted request echoes.
 for item in (body,body.get('safety'),body.get('ack'),body.get('source_coordination')):
  if isinstance(item,dict) and any(item.get(k) is True for k in keys):return False
 return True


class Recorder:
 def __init__(self,out):
  self.root=out
  self.folder=out/'CASES';self.folder.mkdir(parents=True)
  self.rows=[]
 def case(self,case_id,description,requests,responses,checks,source='synthetic_fixture_not_live',notes=None):
  assert len(requests)==len(responses) and len(requests)>0
  status='PASS' if all(checks.values()) else 'NEEDS_REVIEW'
  inp={'case_id':case_id,'description_ar':description,'source':source,
       'calls':[dict(step=i+1,**request) for i,request in enumerate(requests)]}
  out={'case_id':case_id,'calls':[{'step':i+1,'http_status':int(code),'response':body} for i,(code,body) in enumerate(responses)]}
  review={'case_id':case_id,'status':status,'checks':checks,'notes':notes or [],
          'response_summaries':[dict(step=i+1,http_status=code,**summary_body(body)) for i,(code,body) in enumerate(responses)]}
  write(self.folder/(case_id+'_INPUT.json'),inp)
  write(self.folder/(case_id+'_OUTPUT.json'),out)
  write(self.folder/(case_id+'_REVIEW.json'),review)
  self.rows.append(review)
  print('G5C',case_id,status,'HTTP',','.join(str(code) for code,_ in responses),flush=True)
 def finish(self):
  write(self.root/'G5C_ALL_CASES_REVIEW.json',self.rows)
  counts={'case_count':len(self.rows),'passed':sum(x['status']=='PASS' for x in self.rows),
          'needs_review':sum(x['status']!='PASS' for x in self.rows)}
  write(self.root/'G5C_CASE_COUNTS.json',counts)
  report=['# AgriSense Gate05 G5C — Failure, Integration & Safety I/O','',
   'كل المدخلات هنا **Synthetic أو Deterministic**؛ لا يوجد Weather Live ولا حساسات ميدانية أو تحكم ESP32.',
   'Weather هنا تم عزله/استبداله فقط للاختبار؛ P1B هي دليل الاتصال الحقيقي السابق.',
   'G5B الخاصة بصور المستخدم وموديلات المناخ الحقيقية محفوظة كمرجع مستقل، والـ Trace Audit لا يعيد تشغيل الموديلات.',
   'الـ PASS يعني صحة عقد الاختبار المحدد، وليس صلاحية زراعية.','',
   '| Case | الحالة | HTTP response(s) | Acceptance |','|---|---|---|---|']
  for x in self.rows:
   report.append(f"| `{x['case_id']}` | {x.get('status')} | {', '.join(str(c['http_status']) for c in x['response_summaries'])} | {'PASS' if x['status']=='PASS' else 'REVIEW'} |")
  report+=['','## القراءة التفصيلية','',
           'افتح `G5C_VIEW_CASES.html` لاستعراض كل request/response كاملاً؛ أو ملفات `CASES/*_INPUT.json` و`*_OUTPUT.json`.','',
           '## قواعد القبول','',
           'مسموح وجود HTTP 4xx عندما يكون رفض البيانات غير الصالحة **هو النتيجة المتوقعة**.',
           'لا يتم احتساب أي actuator/planting/irrigation authorization كنتيجة ناجحة.',
           'الإخفاقات البنيوية الموجودة في G5B موثقة كملاحظات وليست إصلاحات داخل G5C.',
           'لا Gate06/07 قبل عرض كافة النواتج والحصول على موافقة المستخدم.']
  (self.root/'G5C_REPORT_AR.md').write_text('\n'.join(report)+'\n',encoding='utf-8')
  details=[]
  for x in self.rows:
   n=x['case_id'];inp=(self.folder/(n+'_INPUT.json')).read_text(encoding='utf-8')
   outs=(self.folder/(n+'_OUTPUT.json')).read_text(encoding='utf-8')
   review=(self.folder/(n+'_REVIEW.json')).read_text(encoding='utf-8')
   details.append(f'<details><summary>{html.escape(n)} — {html.escape(x["status"])}</summary><h3>Input</h3><pre>{html.escape(inp)}</pre><h3>Output</h3><pre>{html.escape(outs)}</pre><h3>Checks & interpretation</h3><pre>{html.escape(review)}</pre></details>')
  styles='''body{font:15px/1.7 system-ui,Segoe UI,Tahoma;background:#f6f8fa;color:#16293e;max-width:1150px;margin:25px auto;padding:16px}details{background:white;border:1px solid #d8e0e8;border-radius:10px;padding:15px;margin:13px 0}summary{font-weight:700;cursor:pointer}pre{direction:ltr;text-align:left;background:#152232;color:#e7f0ff;padding:16px;white-space:pre-wrap;word-break:break-word;max-height:650px;overflow:auto;border-radius:8px}h1{font-size:24px}small{color:#506275}'''
  (self.root/'G5C_VIEW_CASES.html').write_text('<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><title>AgriSense G5C</title><style>'+styles+'</style><h1>Gate05 G5C — كل مدخلات ومخرجات اختبارات الفشل والعزل</h1><small>Synthetic fixtures · software-only · no hardware · no field recommendation</small>'+''.join(details)+'</html>',encoding='utf-8')
  return counts


def main():
 a=argparse.ArgumentParser();a.add_argument('--project',type=Path,required=True);a.add_argument('--out',type=Path,required=True)
 a.add_argument('--g5b-archive',type=Path,required=True);args=a.parse_args()
 root=args.project.resolve();out=args.out
 if out.exists():raise RuntimeError('Output already exists; refusing overwrite')
 out.mkdir(parents=True);rec=Recorder(out)
 sys.path.insert(0,str(root));os.chdir(root)
 from fastapi.testclient import TestClient
 from api.app import app
 from api.scoped_v2 import scoped_store
 from api.scoped_simulation_ack_m10b import ack_registry
 from services.weather_context import weather_service
 for name in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE',
    'AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE','AGRISENSE_ENABLE_M11C_DECISION_HISTORY',
    'AGRISENSE_ENABLE_P2B_SENSOR_SCREEN','AGRISENSE_ENABLE_M10B_SIM_ACK','AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE'):
  assert os.getenv(name)=='1',f'G5C safety harness flag missing: {name}'
 scoped_store.clear_for_tests();ack_registry.clear_for_tests()
 def invoke(client,endpoint,body,mode='completed',temp=24.):
  with patch.object(weather_service,'resolve',side_effect=lambda lat,lon,provided: weather(mode,temp)):
   r=client.post(endpoint,json=body)
  try:b=r.json()
  except Exception:b={'non_json':r.text[:300]}
  return r.status_code,b
 def call(client,endpoint,payload,mode='completed',temp=24.):
  return {'endpoint':endpoint,'json':payload,'provider_test_mode':mode,'weather_test_temperature_c':temp},invoke(client,endpoint,payload,mode,temp)
 with TestClient(app) as client:
  endpoint=BASE+'/workflow/scoped/decision-bundle'
  # 1: Weather unavailable must not invent weather or authorize planting.
  x=journey('open_field','plant_selected_crop','tomato',soil=soil())
  r,y=call(client,endpoint,x,'provider_unavailable')
  rec.case('01_weather_provider_down_openfield','Open Field selected tomato with external weather unavailable',[r],[y],
    {'http_200':y[0]==200,'weather_unavailable':y[1].get('weather_status')=='provider_unavailable',
     'missing_weather': 'verified_external_weather' in y[1].get('missing',[]),
     'no_weather_score':y[1].get('weather_evaluated_for_planting') is False,'safe':security_ok(y[1])})
  # 2: stale weather in greenhouse monitoring never greenlights irrigation.
  x=journey('greenhouse','monitor_existing_crop','cucumber')
  r,y=call(client,endpoint,x,'stale')
  rec.case('02_weather_stale_greenhouse','Greenhouse monitoring with stale external weather',[r],[y],
   {'http_200':y[0]==200,'stale_marked':y[1].get('weather_status')=='stale',
    'missing_weather':'verified_external_weather' in y[1].get('missing',[]),'safe':security_ok(y[1])})
  # 3: actual service without location: no network request.
  x=journey('open_field','monitor_existing_crop','tomato',lat=False)
  r={'endpoint':endpoint,'json':x,'provider_test_mode':'real_local_weather_service_no_location_no_network'}
  with patch.object(weather_service,'fetch',side_effect=AssertionError('network_must_not_call')):
   resp=client.post(endpoint,json=x)
  y=(resp.status_code,resp.json())
  rec.case('03_weather_location_missing','No supplied location or weather, fails closed without network',[r],[y],
   {'http_200':y[0]==200,'location_required':y[1].get('weather_status')=='location_required',
    'safe':security_ok(y[1])},source='real_service_local_guard_no_network')
  # 4,5: pH/temp changes visible in research-only overlap, not a planting rank.
  overlap={}
  for cid,p,t in [('04_crop_ph_temp_near_center',6.4,24.0),('05_crop_ph_temp_extreme',8.7,12.0)]:
   x=journey('open_field','recommend_crop',soil=soil(ph=p))
   r,y=call(client,endpoint,x,'completed',t)
   s=y[1].get('sensor_research_screening') or {};rows=s.get('research_candidates_by_overlap_for_review_only',[])
   overlap[cid]=[(v['crop_id'],v.get('matched_generic_bands')) for v in rows]
   rec.case(cid,'Research-only screening pH '+str(p)+' / outside current temp '+str(t),[r],[y],
    {'http_200':y[0]==200,'research_status':s.get('status')=='research_screening_available',
     'eight_candidates':len(rows)==8,'no_production_rank':s.get('actual_crop_recommendations')==[],
     'new_crops_not_enabled':all(v.get('can_recommend') is False for v in rows),
     'safe':security_ok(y[1])})
  # 6: greenhouse indoor temp used; outdoor weather only availability gate.
  x=journey('greenhouse','recommend_crop',soil=soil(ph=6.4),gh={'stage':'vegetative','period':'day','air_temperature':28.0,'air_humidity':70.0})
  r,y=call(client,endpoint,x,'completed',5.0)
  s=y[1].get('sensor_research_screening') or {}
  rec.case('06_gh_inside_temp_over_outside','Greenhouse screening uses indoor 28C, outdoor 5C as external context',[r],[y],
   {'http_200':y[0]==200,'3_candidates':s.get('research_candidate_count')==3,
    'indoor_temperature_source':s.get('inputs_used',{}).get('temperature_source')=='greenhouse_observations_unverified',
    'no_crop_approval':s.get('actual_crop_recommendations')==[],'safe':security_ok(y[1])})
  # 7: Screening missing pH + incomplete weather cannot create score.
  x=journey('open_field','recommend_crop',soil=soil(ph=None))
  r,y=call(client,endpoint,x,'provider_unavailable')
  s=y[1].get('sensor_research_screening') or {};rows=s.get('research_candidates_by_overlap_for_review_only',[])
  rec.case('07_research_missing_ph_weather','Missing pH and external weather disables screening',[r],[y],
   {'http_200':y[0]==200,'insufficient_screen':s.get('status')=='insufficient_sensor_or_weather_data',
    'no_rank':all(v.get('matched_generic_bands') is None for v in rows),
    'safe':security_ok(y[1])})
  # 8,9: rejected telemetry leaves state empty; never fake an accepted reading.
  stale_scope=scope('tomato',session='g5cStaleSession')
  old={'scope':stale_scope,'event_id':'stale0','sequence':0,
       'timestamp':(datetime.now(timezone.utc)-timedelta(days=2)).isoformat(),
       'source':'simulation','features':READINGS}
  requests=[];responses=[]
  for path,req in [(BASE+'/readings/scoped',old), (BASE+'/readings/scoped/status',stale_scope)]:
   r,y=call(client,path,req);requests.append(r);responses.append(y)
  rec.case('08_stale_reading_48h_rejected','48h-old telemetry rejected, scope stays empty',requests,responses,
   {'rejected':responses[0][0]==422,'scope_empty':responses[1][0]==200 and responses[1][1].get('readings_collected')==0,
    'safe':all(security_ok(b) for _,b in responses)})
  bad_scope=scope('tomato',session='g5cBadInputSession')
  bad={'scope':bad_scope,'event_id':'bad0','sequence':0,'timestamp':datetime.now(timezone.utc).isoformat(),
       'source':'simulation','features':{**READINGS,'Tair':'NOT_A_NUMBER'}}
  requests=[];responses=[]
  for path,req in [(BASE+'/readings/scoped',bad),(BASE+'/readings/scoped/status',bad_scope)]:
   r,y=call(client,path,req);requests.append(r);responses.append(y)
  rec.case('09_invalid_sensor_number_rejected','Invalid temperature text rejected, scope remains empty',requests,responses,
   {'rejected':responses[0][0]==422,'scope_empty':responses[1][1].get('readings_collected')==0,
    'safe':all(security_ok(b) for _,b in responses)})
  # 10: developer scoped model input is NOT unit-carrying. Reject extra units rather than claiming conversion.
  extra_scope=scope('tomato',session='g5cUnitsSession')
  bad={'scope':extra_scope,'event_id':'units0','sequence':0,'timestamp':datetime.now(timezone.utc).isoformat(),
       'source':'simulation','features':READINGS,'units':{'Tair':'fahrenheit'}}
  r,y=call(client,BASE+'/readings/scoped',bad)
  rec.case('10_unsupported_units_payload','Model-ready readings do not accept unverified separate unit mappings',[r],[y],
   {'422_rejected':y[0]==422,'safe':security_ok(y[1])},
   notes=['This is NOT a production unit-converting telemetry bridge.'])
  # 11: duplicate replay protected per exact scope, and other farm remains empty.
  ss=scope('tomato',session='g5cReplaySession')
  t=datetime.now(timezone.utc).isoformat();frame={'scope':ss,'event_id':'same0','sequence':0,'timestamp':t,'source':'simulation','features':READINGS}
  alt=scope('tomato',farm='g5cOtherFarm',session='g5cReplaySession')
  reqs=[];res=[]
  for path,req in [(BASE+'/readings/scoped',frame),(BASE+'/readings/scoped',frame),
                   (BASE+'/readings/scoped/status',alt), (BASE+'/readings/scoped/status',ss)]:
   r,y=call(client,path,req);reqs.append(r);res.append(y)
  rec.case('11_replay_and_scope_separation','Repeated event rejected; different farm has zero readings',reqs,res,
   {'first_ok':res[0][0]==200,'duplicate_409':res[1][0]==409,
    'other_farm_empty':res[2][1].get('readings_collected')==0,
    'original_has_one':res[3][1].get('readings_collected')==1,
    'safe':all(security_ok(b) for _,b in res)})
  # 12: irregular cadence causes documented restart, NOT an ordinary rejection.
  ss=scope('cucumber',session='g5cCadenceSession')
  now=datetime.now(timezone.utc);reqs=[];res=[]
  for i,mins in enumerate((22,5)):
   req={'scope':ss,'event_id':'cad'+str(i),'sequence':i,
       'timestamp':(now-timedelta(minutes=mins)).isoformat(), 'source':'simulation','features':READINGS}
   r,y=call(client,BASE+'/readings/scoped',req);reqs.append(r);res.append(y)
  rec.case('12_cadence_break_buffer_restart','17-minute interval restarts the six-reading buffer',reqs,res,
   {'first_collecting':res[0][1].get('status')=='collecting',
    'second_buffer_restarted':res[1][1].get('status')=='buffer_restarted',
    'one_reading_retained':res[1][1].get('readings_collected')==1,'safe':all(security_ok(b) for _,b in res)})
  # 13: partial greenhouse history must not infer climate with <6 readings.
  ss=scope('cucumber',session='g5cNoClimateSession')
  x=journey('greenhouse','monitor_existing_crop','cucumber',climate=True,s=ss)
  x['local_datetime']=datetime.now(timezone.utc).isoformat()
  r,y=call(client,endpoint,x)
  rec.case('13_climate_insufficient_history','Greenhouse climate explicitly requested without six valid readings',[r],[y],
   {'http_200':y[0]==200,
    'missing_history':y[1].get('scoped_climate_missing_code')=='insufficient_scoped_readings',
    'no_rule3_or_rule4':all(y[1].get('rules',{}).get(k) is None for k in ('rule3','rule4')),
    'safe':security_ok(y[1])})
  # 14: history checkpoint explicitly opt-in, persisted only allowlisted metadata and exact scope.
  ss=scope('tomato',session='g5cHistorySession');x=journey('open_field','monitor_existing_crop','tomato',s=ss)
  record={'event_id':'g5cDecisionA','journey':x}
  other=scope('tomato',farm='g5cOtherFarm',session='g5cHistorySession')
  reqs=[];res=[]
  for path,req,mode in [(BASE+'/history/scoped/decisions/record',record,'completed'),
                   (BASE+'/history/scoped/decisions/query',{'scope':ss,'limit':10},'completed'),
                   (BASE+'/history/scoped/decisions/query',{'scope':other,'limit':10},'completed'),
                   (BASE+'/history/scoped/decisions/record',record,'provider_unavailable'),
                   (BASE+'/history/scoped/decisions/query',{'scope':ss,'limit':10},'completed')]:
   r,y=call(client,path,req,mode);reqs.append(r);res.append(y)
  rec.case('14_decision_history_exact_scope','Server-computed metadata-only decision checkpoint and exact-scope query',reqs,res,
   {'record_200':res[0][0]==200 and res[0][1].get('status')=='recorded',
    'own_scope_one':res[1][0]==200 and res[1][1].get('returned')==1,
    'other_scope_zero':res[2][0]==200 and res[2][1].get('returned')==0,
    'no_raw_data':res[0][1].get('raw_evidence_persisted') is False,
    'conflicting_replay_409':res[3][0]==409 and 'm11c_conflicting_event_id' in str(res[3][1]),
    'record_still_once':res[4][1].get('returned')==1,
    'safe':all(security_ok(b) for _,b in res)})
  # 15: virtual no-op protocol from real six HTTP simulation readings (no live simulator).
  ss=scope('cucumber',session='g5cNoopSession');now=datetime.now(timezone.utc)
  reqs=[];res=[]
  for i in range(6):
   row={'scope':ss,'event_id':'noop'+str(i),'sequence':i,
        'timestamp':(now-timedelta(minutes=(5-i)*5)).isoformat(),
        'source':'simulation','features':READINGS}
   r,y=call(client,BASE+'/readings/scoped',row);reqs.append(r);res.append(y)
  noop={'scope':ss,'event_id':'g5cNoopEvent','mode':'deterministic_metadata_noop','intent':'verify_scoped_ack_protocol_only'}
  r,y=call(client,BASE+'/simulation/scoped/virtual-fixture/execute-noop',noop);reqs.append(r);res.append(y)
  query={'scope':ss,'event_id':'g5cNoopEvent'}
  r,y=call(client,BASE+'/simulation/scoped/query',query);reqs.append(r);res.append(y)
  ack=(res[6][1].get('ack') or {})
  rec.case('15_software_noop_ack','Six synthetic model-ready samples and local NO-OP ACK plus query',reqs,res,
   {'six_http_200':all(row[0]==200 for row in res[:6]),
    'ready_after_six':res[5][1].get('status')=='ready',
    'noop_ack_ok':res[6][0]==200 and ack.get('state')=='noop_acknowledged',
    'query_matches':res[7][0]==200 and res[7][1]==ack,
    'simulator_not_executed':ack.get('simulator_executed') is False,
    'safe':all(security_ok(b) for _,b in res)})
  # 16: actuator command must not pass the no-op schema.
  malicious={**noop,'event_id':'g5cActuatorAttempt','pump_on':True}
  r,y=call(client,BASE+'/simulation/scoped/virtual-fixture/execute-noop',malicious)
  rec.case('16_actuator_request_schema_block','No-op endpoint rejects user-sent pump_on command',[r],[y],
   {'http_422':y[0]==422,'safe':security_ok(y[1])},
   notes=['The pump_on flag appears in the rejected INPUT only; it is never executed.'])
  # 17: metadata-only audit of prior REAL G5B greenhouse image results. Not new inference.
  with zipfile.ZipFile(args.g5b_archive) as z:
   audit=[]
   for crop,label in [('tomato','tomato_02_leaf_closeup'),('cucumber','cucumber_04_leaf_necrotic')]:
    d=json.loads(z.read('CASES/'+label+'_OUTPUT.json'))
    body=d['response'];legacy=(body.get('disease_environment_advisory') or {}).get('environment_status')
    scoped=body.get('scoped_climate_status')
    audit.append({'case':label,'crop':crop,'legacy_advisory_environment_status':legacy,
                  'scoped_climate_status':scoped,'scoped_snapshot_sequence':body.get('scoped_snapshot_sequence'),
                  'rule3_status':((body.get('rules') or {}).get('rule3') or {}).get('status'),
                  'rule4_status':((body.get('rules') or {}).get('rule4') or {}).get('status'),
                  'legacy_trace_mismatch_observed':legacy=='climate_cycle_not_requested' and scoped!='not_requested',
                  'model_top3_available':isinstance((body.get('disease_monitoring') or {}).get('prediction',{}).get('top3'),list)})
  inp={'reference':'G5B_ACCEPTED_OUTPUT_ZIP','original_case_ids':['tomato_02_leaf_closeup','cucumber_04_leaf_necrotic'],
       'run_kind':'review_only_existing_real_model_results_no_rerun'}
  body={'status':'review_only','cases':audit,'source_zip_name':args.g5b_archive.name,
    'note':'Scoped climate results were run; legacy advisory string may misleadingly say cycle not requested. Never confuse two scopes.'}
  rec.case('17_g5b_climate_trace_consistency','Review source G5B actual climate/image result trace (no new model call)',
    [{'method':'local_snapshot_review','json':inp}],[(200,body)],
    {'two_cases_loaded':len(audit)==2,'both_scoped_climate_executed':all(a['scoped_snapshot_sequence'] is not None for a in audit),
     'review_not_hidden':True},source='accepted_G5B_real_model_evidence_read_only',
     notes=['Known user-facing trace inconsistency recorded as OPEN_REVIEW, NOT claimed corrected.',
            'Top-3 not exposed by existing route; cannot fabricate model probabilities.'])
  # Done
  scoped_store.clear_for_tests();ack_registry.clear_for_tests()
 counts=rec.finish()
 print('G5C_COUNTS',json.dumps(counts,ensure_ascii=False),flush=True)
 return 0 if counts['case_count']==17 and counts['needs_review']==0 else 1

if __name__=='__main__':raise SystemExit(main())
