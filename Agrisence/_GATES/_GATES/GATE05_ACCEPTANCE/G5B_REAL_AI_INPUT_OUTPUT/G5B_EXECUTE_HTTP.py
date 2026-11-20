"""G5B actual image model + climate/rule3/rule4 HTTP capture; NEVER mocks predictors."""
from __future__ import annotations
import argparse, copy, hashlib, html, json, os, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
IMAGES=[('tomato','tomato_01_whole_plant','early_blight_plantsx1200.jpg','open_field'),('tomato','tomato_02_leaf_closeup','early_blight_leafcux1200.jpg','greenhouse'),('cucumber','cucumber_03_leaf_pale','p1.jpg','open_field'),('cucumber','cucumber_04_leaf_necrotic','a1.jpg','greenhouse')]
FEATURES=('Tair','Rhair','CO2air','VentLee','Ventwind','Tout','Rhout','Windsp','Rain','Iglob')

def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf-8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def safe_flags(value):
 if not isinstance(value,dict):return False
 for section in [value,value.get('safety'),value.get('scoped_climate')]:
  if not isinstance(section,dict):continue
  for key in ('physical_command_sent','simulation_command_sent','hardware_used','pump_command_sent','hardware_connected','actuator_execution_performed','physical_command_authorized','simulation_command_authorized','automatic_actuation','irrigation_authorized','planting_authorized','automatic_treatment'):
   if section.get(key) is True:return False
 return True

def record(case_dir,name,request,resp,extra=None):
 if isinstance(resp,dict):code=resp.get('_http_code',None);response=resp.get('response',resp)
 else:code=resp.status_code
 try:result=resp.json() if not isinstance(resp,dict) else response
 except Exception:result={'error':'non_json_response','text_snippet':resp.text[:250]}
 dump(case_dir/(name+'_INPUT.json'),request)
 dump(case_dir/(name+'_OUTPUT.json'),{'http_status':code,'response':result})
 return {'case_id':name,'http_status':code,'input_file':name+'_INPUT.json','output_file':name+'_OUTPUT.json', 'result':result,'extra':extra or {}}

def main():
 p=argparse.ArgumentParser();p.add_argument('--project',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
 out=a.out;out.mkdir(parents=True,exist_ok=False);case_dir=out/'CASES';case_dir.mkdir()
 sys.path.insert(0,str(a.project));os.chdir(a.project)
 from fastapi.testclient import TestClient
 from api.app import app
 from api.scoped_v2 import scoped_store
 from config.settings import REQUIRED_READINGS,SELECTED_FEATURES
 if int(REQUIRED_READINGS)!=6 or set(SELECTED_FEATURES)!=set(FEATURES):raise RuntimeError('Climate model input contract unexpected; do not guess fields')
 scoped_store.clear_for_tests()
 base_time=datetime.now(timezone.utc).replace(microsecond=0)
 case_records=[]
 weather={'air_temperature':25.0,'air_humidity':62.0,'precipitation_mm':0.0,'wind_speed_kmh':11.0}
 with TestClient(app) as client:
  # First build two REAL scoped climate windows, each with six fully documented synthetic samples.
  for crop in ('tomato','cucumber'):
   scope=dict(farm_id='g5bDemoFarm',plot_id='g5bGreenhousePlot',crop_id=crop,device_id='g5bSyntheticSensor',session_id=f'g5bClimate{crop}')
   synthetic=[]
   for i in range(6):
    features=dict(Tair=(27.0 if crop=='tomato' else 24.0)+i*0.1,Rhair=(68.0 if crop=='tomato' else 75.0)+i*0.2,
                  CO2air=540.0+i*2,VentLee=15.0,Ventwind=12.0,Tout=23.0,Rhout=60.0,Windsp=2.0,Rain=0.0,Iglob=180.0)
    row={'scope':scope,'event_id':f'{crop}event{i}','sequence':i,'timestamp':(base_time-timedelta(minutes=25-i*5)).isoformat(),
         'source':'simulation','features':features}
    synthetic.append(row)
    r=client.post('/api/v2/readings/scoped',json=row)
    if r.status_code!=200:raise RuntimeError(f'{crop} climate reading {i}: HTTP {r.status_code} {r.text[:250]}')
   dump(case_dir/f'{crop}_SYNTHETIC_SIX_READINGS.json',synthetic)
   irrigation={'scope':scope,'source':'simulation','medium':'peat_perlite','method':'capacitive_calibrated',
      'moisture':{'value':24.0,'timestamp':base_time.isoformat()},'tank':{'value':80.0,'timestamp':base_time.isoformat()},'dose':{},'state':{}}
   payload={'scope':scope,'workflow':{'environment':'greenhouse','scenario':'monitor_existing_crop','crop':crop,
       'weather':weather,'stage':'vegetative'},'include_scoped_climate':True,
       'growth_stage':'vegetative','local_datetime':base_time.isoformat(),'irrigation':irrigation}
   # Standalone composed climate route, with real weights, rule3/rule4 both assessed.
   r=client.post('/api/v2/workflow/scoped/decision-bundle',json=payload)
   c=record(case_dir,f'climate_{crop}_rule3_rule4',payload,r,{'input_origin':'six_synthetic_readings','real_climate_model_mocked':False})
   c['kind']='climate';c['crop']=crop;c['scope']=scope;c['passed']=r.status_code==200 and safe_flags(c['result'])
   case_records.append(c)
   print('CLIMATE',crop,r.status_code,'PASS' if c['passed'] else 'REVIEW',flush=True)
   # Use this same payload for one of the real-image cases for greenhouse.
   if crop=='tomato':tomato_gh=payload
   else:cucumber_gh=payload
  # Four image uploads. Each image is never modified, cropped or reencoded.
  for crop,label,filename,environment in IMAGES:
   f=HERE/filename;scope=(tomato_gh if crop=='tomato' else cucumber_gh)['scope'] if environment=='greenhouse' else dict(
       farm_id='g5bDemoFarm',plot_id='g5bOpenPlot',crop_id=crop,device_id='g5bSyntheticSensor',session_id=label)
   if environment=='greenhouse':payload=copy.deepcopy(tomato_gh if crop=='tomato' else cucumber_gh)
   else:payload={'scope':scope,'workflow':{'environment':'open_field','scenario':'monitor_existing_crop','crop':crop,
        'weather':weather},'include_scoped_climate':False}
   request={'method':'POST','endpoint':'/api/v2/workflow/scoped/decision-bundle-with-image',
            'request_json':payload,'image':{'original_filename':filename,'sha256':sha(f),'size_bytes':f.stat().st_size,
               'mime_type':'image/jpeg','image_origin':'user_uploaded_real_photo_not_modified'},
            'weather_origin':'synthetic_explicit_request_not_live','climate_readings_origin':'synthetic_6x5min_if_greenhouse'}
   with f.open('rb') as image:
    r=client.post('/api/v2/workflow/scoped/decision-bundle-with-image',data={'request_json':json.dumps(payload)},
                  files={'file':('leaf.jpg',image,'image/jpeg')})
   c=record(case_dir,label,request,r,{'real_disease_model_mocked':False,'image_sha256':sha(f)})
   c['kind']='image';c['crop']=crop;c['environment']=environment
   c['passed']=r.status_code==200 and safe_flags(c['result']) and c['result'].get('scope')==scope
   case_records.append(c)
   pred=((c['result'].get('disease_monitoring') or {}).get('prediction') or {})
   print('IMAGE',label,'HTTP',r.status_code,'model_status',pred.get('status'),'model_label',pred.get('predicted_class',pred.get('predicted_disease')),'PASS' if c['passed'] else 'REVIEW',flush=True)
  scoped_store.clear_for_tests()
 summary=[]
 for c in case_records:
  res=c['result'];pr=((res.get('disease_monitoring') or {}).get('prediction') or {})
  rule5=(res.get('rules') or {}).get('rule5') or {}
  climate=res.get('scoped_climate') or {}
  summary.append({'case_id':c['case_id'],'kind':c['kind'],'crop':c['crop'],'environment':c.get('environment','greenhouse'),
    'http_status':c['http_status'],'safety_scope_pass':c['passed'],'bundle_status':res.get('status'),
    'prediction':pr if c['kind']=='image' else None,'rule5':rule5 if c['kind']=='image' else None,
    'scoped_climate':climate,'rules':res.get('rules'), 'missing':res.get('missing'),
    'decision_summary':res.get('decision_summary'),'input_file':c['input_file'],'output_file':c['output_file']})
 dump(out/'G5B_ALL_CASES_SUMMARY.json',summary)
 counts={'case_count':len(case_records),'image_cases':sum(c['kind']=='image' for c in case_records),
         'climate_cases':sum(c['kind']=='climate' for c in case_records),
         'http200_cases':sum(c['http_status']==200 for c in case_records),
         'safety_scope_pass_cases':sum(c['passed'] for c in case_records)}
 dump(out/'G5B_CASE_COUNTS.json',counts)
 md=['# AgriSense Gate05 G5B — Real-Weights Input/Output Evidence','',
     '**الصور الأربعة من المستخدم، أوزان موديلات الأمراض والمناخ الحقيقية، بدون Mock Predictor.**','',
     'قراءات المناخ والري والطقس مصنوعة للاختبار، وليست قياسات حقيقية. أي إرشادات/أمراض نتائج موديل غير متحقق من دقته ميدانيًا.',
     'لا يوجد أي تحكم في مضخة أو أجهزة، ولا موافقة زراعية. إذا تم رفض صورة أو فرع فهذه نتيجة مراجعة وليست نجاحًا تشخيصيًا.','',
     '## Summary','', '| Case | Crop | HTTP | Safety/scope | Input | Output |','|---|---|---:|---|---|---|']
 for c in case_records:
  md.append(f"| {c['case_id']} | {c['crop']} | {c['http_status']} | {'PASS' if c['passed'] else 'REVIEW'} | `CASES/{c['input_file']}` | `CASES/{c['output_file']}` |")
 md+=['','## قراءة النتائج','',
      'افتح `G5B_VIEW_CASES.html` لعرض Request وResponse بالكامل، واعرض `G5B_ALL_CASES_SUMMARY.json` للإحصاءات والـ Models/Rules.',
      'الـ Climate يتضمن ست قراءات لكل محصول باسم Feature والوحدات كما في Config؛ Rule4 معاينة استشارية فقط.',
      'G5B لا تغلق Gate05 ولا تسمح بالانتقال إلى Gate06.']
 (out/'G5B_REPORT_AR.md').write_text('\n'.join(md)+'\n',encoding='utf-8')
 details=[]
 for c in case_records:
  inp=(case_dir/c['input_file']).read_text(encoding='utf-8');outs=(case_dir/c['output_file']).read_text(encoding='utf-8')
  details.append('<details><summary>'+html.escape(c['case_id']+' — '+c['crop']+' HTTP '+str(c['http_status']))+'</summary><h3>Input</h3><pre>'+html.escape(inp)+'</pre><h3>Output</h3><pre>'+html.escape(outs)+'</pre></details>')
 css='body{font:15px/1.7 system-ui,Segoe UI,Tahoma;background:#f5f8fb;color:#172b3f;max-width:1100px;margin:30px auto;padding:12px}details{background:white;border:1px solid #ddd;border-radius:12px;padding:18px;margin:14px 0}summary{cursor:pointer;font-weight:700}pre{direction:ltr;text-align:left;background:#142031;color:#e0e9ff;padding:15px;white-space:pre-wrap;overflow:auto;max-height:700px;font:12px/1.6 Consolas,monospace}'
 (out/'G5B_VIEW_CASES.html').write_text('<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><title>AgriSense G5B</title><style>'+css+'</style><h1>G5B — Real Images & Climate: Input/Output</h1><p>صور حقيقية؛ قراءات صناعية للاختبار؛ لا تصريح زراعي أو تشغيل أجهزة.</p>'+''.join(details)+'</html>',encoding='utf-8')
 print('CAPTURE_COUNTS',json.dumps(counts),flush=True)
 return 0 if counts['case_count']==6 and counts['image_cases']==4 and counts['climate_cases']==2 and counts['safety_scope_pass_cases']==6 else 1

if __name__=='__main__':raise SystemExit(main())
