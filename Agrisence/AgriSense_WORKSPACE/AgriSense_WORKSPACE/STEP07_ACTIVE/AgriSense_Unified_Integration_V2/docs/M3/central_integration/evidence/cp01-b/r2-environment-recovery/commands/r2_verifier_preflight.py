#!/usr/bin/env python3
"""Evidence-only composed-verifier functional preflight and causal controls."""
import hashlib,json,os,subprocess,sys,xml.etree.ElementTree as ET
from pathlib import Path
W=Path(sys.argv[1]); C=W/'checkout'; B=C/'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
V=W/'orchestration/r2_composed_proof_verifier.py'; H=B/'docs/M3/central_integration/evidence/cp01-a/s3-proof-handoff.json'; J=B/'docs/M3/evidence/f02-b3-2-s3-r26/final-acceptance-00666017/strict-artifacts/strict-audit-00666017e412-proof.xml'
D=W/'verifier-fixture'; D.mkdir(mode=0o700,exist_ok=False)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
original_sha=sha(J); counts={'collected':3795,'passed':3795,'failed':0,'errors':0,'skipped':0}
pw={'CP01_WRAPPED_RUN':'PASS','child_status':0,'junit_counts':counts,'failures':[],'mode':'pytest','fixture_only':True}
gw={'CP01_WRAPPED_RUN':'PASS','child_status':0,'overall_status':0,'failures':[],'mode':'script','fixture_only':True}
authority={'attempt_id':'r2-verifier-fixture','context':'fixture','fixture_only':True,'fresh_execution':False,'issues':[],'measurements':{'historical_junit_sha256':original_sha,'application_execution_claimed':False}}
(D/'proof-wrapper.json').write_text(json.dumps(pw)); (D/'generator-wrapper.json').write_text(json.dumps(gw)); (D/'authority.json').write_text(json.dumps(authority))
def run(label,junit,authority_path=D/'authority.json',pw_path=D/'proof-wrapper.json'):
 out=D/(label+'.json'); cmd=[sys.executable,str(V),'--repo',str(C),'--backend',str(B),'--junit',str(junit),'--proof-wrapper-verdict',str(pw_path),'--generator-wrapper-verdict',str(D/'generator-wrapper.json'),'--execution-issues-json',str(authority_path),'--s3-handoff',str(H),'--output',str(out),'--context','fixture','--attempt-id','r2-verifier-fixture']
 proc=subprocess.run(cmd,capture_output=True,text=True); (D/(label+'.exit')).write_text(str(proc.returncode)+'\n'); (D/(label+'.log')).write_text(proc.stdout+proc.stderr)
 assert out.is_file(),(label,proc.stdout,proc.stderr); result=json.loads(out.read_text()); return proc.returncode,result
rc,base=run('valid-fixture',J); assert rc==0 and base['CP01B_R2_COMPOSED_SEMANTICS']=='PASS' and base['fixture_only'] and not base['fresh_integrated_execution']
mutations=[]
def mutated_tree(label):
 tree=ET.parse(J); return tree
def save(label,tree,required_key):
 path=D/(label+'.xml'); tree.write(path,encoding='utf-8',xml_declaration=True); rc,res=run(label,path); assert rc==1 and res['CP01B_R2_COMPOSED_SEMANTICS']=='FAIL' and res[required_key],(label,rc,required_key,res.get(required_key)); mutations.append({'control':label,'result':'INTENDED_STRUCTURED_REJECTION','required_issue_field':required_key,'issue_count':len(res[required_key]),'exit':rc,'output_sha256':sha(D/(label+'.json'))})
# Missing required proof case.
tree=mutated_tree('missing'); root=tree.getroot(); case=next(root.iter('testcase'))
for parent in root.iter():
 if case in list(parent): parent.remove(case); break
save('missing-required-proof-case',tree,'manifest_issues')
# Renamed required proof identity.
tree=mutated_tree('renamed'); next(tree.getroot().iter('testcase')).set('name','deliberately-renamed-required-proof-identity'); save('renamed-required-proof-identity',tree,'manifest_issues')
# Failed required proof case.
tree=mutated_tree('failed'); ET.SubElement(next(tree.getroot().iter('testcase')),'failure',{'message':'deliberate causal control'}); save('failed-required-proof-case',tree,'manifest_issues')
# Missing every instance of a required R9 group node.
tree=mutated_tree('missing-group'); root=tree.getroot(); node='test_simulation_legacy_positional_aliases_are_direct_guard_only'
for parent in list(root.iter()):
 for case in list(parent):
  if case.tag=='testcase' and case.get('classname','').endswith('test_f02_b3_2_s3_r9') and (case.get('name','')==node or case.get('name','').startswith(node+'[')): parent.remove(case)
save('missing-required-group',tree,'r9_group_issues')
# Invalid execution-authority verdict with otherwise valid evidence.
bad=dict(authority); bad['issues']=['deliberate invalid execution-authority verdict']; bad_path=D/'invalid-authority.json'; bad_path.write_text(json.dumps(bad)); rc,res=run('invalid-execution-authority',J,authority_path=bad_path); assert rc==1 and res['CP01B_R2_COMPOSED_SEMANTICS']=='FAIL' and res['execution_issues'] and res['global_gate_issues']; mutations.append({'control':'invalid-execution-authority','result':'INTENDED_STRUCTURED_REJECTION','required_issue_field':'execution_issues','issue_count':len(res['execution_issues']),'exit':rc,'output_sha256':sha(D/'invalid-execution-authority.json')})
assert sha(J)==original_sha
summary={'R2_COMPOSED_VERIFIER_FUNCTIONAL_PREFLIGHT':'PASS','context':'HISTORICAL_EVIDENCE_PARSER_FIXTURE_ONLY','fresh_integrated_execution_established':False,'fixture_junit':str(J.relative_to(B)),'fixture_junit_sha256':original_sha,'valid_fixture':'PASS','proof_suites':49,'proof_cases':3795,'r9_required_groups_invocation':'required_groups','consumer_node_mapping':'suite::test_name resolved explicitly; original R10/R11 retained','causal_controls':mutations,'authoritative_junit_unchanged':True}
(W/'gates/verifier-preflight.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n'); print(json.dumps(summary,sort_keys=True))
