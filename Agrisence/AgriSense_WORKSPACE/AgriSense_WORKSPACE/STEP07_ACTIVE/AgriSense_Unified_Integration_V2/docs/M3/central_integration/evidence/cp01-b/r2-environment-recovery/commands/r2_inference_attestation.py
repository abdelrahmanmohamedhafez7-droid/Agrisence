#!/usr/bin/env python3
import hashlib,json,sys,xml.etree.ElementTree as ET
from pathlib import Path
W=Path(sys.argv[1]); OUT=W/'a3-runtime/evidence/cp01-b-r2'; B=W/'checkout/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'; xml=OUT/'focused-s4.xml'
cases=list(ET.parse(xml).getroot().iter('testcase')); required={'tomato':['test_real_direct_prediction_contract','test_real_route_prediction_envelope'],'cucumber':['test_real_direct_prediction_percent_to_probability','test_real_route_prediction_envelope','test_real_hybrid_execution_with_debug_fusion_fields']}; result={}
for crop,names in required.items():
 module='test_parallel_s4_tomato_model' if crop=='tomato' else 'test_parallel_s4_cucumber_hybrid'; rows=[]
 for name in names:
  found=[c for c in cases if c.get('classname','').endswith(module) and c.get('name')==name]; assert len(found)==1,(crop,name,len(found)); case=found[0]; assert all(case.find(tag) is None for tag in ('failure','error','skipped')),(crop,name)
  rows.append({'classname':case.get('classname'),'name':name,'time_seconds':float(case.get('time','0')),'outcome':'PASSED'})
 source=B/'tests_disease'/(module+'.py'); result[crop]={'evidence':'REAL_FROZEN_MODEL_INFERENCE_TEST_NODES_PASSED','test_source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'nodes':rows,'mock_substitute_accepted':False}
result['R2_ACTUAL_MODEL_INFERENCE']='PASS'; result['focused_s4_junit_sha256']=hashlib.sha256(xml.read_bytes()).hexdigest(); result['note']='These specific source-declared real inference nodes exercise the registered frozen models; fault-injection/mock cases are not used as this attestation.'
(OUT/'actual-model-inference.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n'); print(json.dumps(result,sort_keys=True))
