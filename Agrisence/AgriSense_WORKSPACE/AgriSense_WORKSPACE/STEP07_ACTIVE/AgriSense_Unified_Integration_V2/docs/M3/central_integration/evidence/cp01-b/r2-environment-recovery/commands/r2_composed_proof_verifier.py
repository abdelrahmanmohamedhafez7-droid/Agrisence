#!/usr/bin/env python3
"""R2 complete original S3 semantics over fixture-only or fresh guarded evidence."""
import argparse,ast,hashlib,json,subprocess
from pathlib import Path
FUNCTIONS={'ledger_issues','completion_status','proof_report','proof_group_issues','r10_consumer_group_issues','_nonempty_string_list','g01_g02_condition_manifest_issues','g01_g02_source_inventory_issues','g01_g02_condition_source_binding_issues','g01_g02_global_gate_issues','package_a_group_issues','package_a_numerical_issues','unresolved_obligations','proven_obligations'}
AUDIT_SHA='22cffbbb9656731504b047cef5447aba4d7272bd536864e65c063fb5dd240261'
HEAD='80e7a6c85685583ece050ed5701a2aa54cbda322'; TREE='20a83d6b404374242953db439b82f231c8b619df'
def sha(b): return hashlib.sha256(b).hexdigest()
def load_pinned(backend,handoff):
 audit=backend/'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'; raw=audit.read_bytes(); assert sha(raw)==AUDIT_SHA
 source=raw.decode(); tree=ast.parse(source); body=[]; extracted=[]
 for node in tree.body:
  if isinstance(node,ast.ImportFrom) and node.module=='__future__': body.append(node)
  elif isinstance(node,ast.Import) and all(a.name in {'hashlib','json','os','xml.etree.ElementTree'} for a in node.names): body.append(node)
  elif isinstance(node,ast.ImportFrom) and node.module=='pathlib' and [a.name for a in node.names]==['Path']: body.append(node)
  elif isinstance(node,(ast.Assign,ast.AugAssign)):
   targets=node.targets if isinstance(node,ast.Assign) else [node.target]
   if all(isinstance(t,ast.Name) for t in targets) and not any(t.id=='ROOT' for t in targets):
    for call in (n for n in ast.walk(node) if isinstance(n,ast.Call)): assert isinstance(call.func,ast.Name) and call.func.id in {'Path','dict'}
    body.append(node)
  elif isinstance(node,ast.FunctionDef) and node.name in FUNCTIONS:
   body.append(node); extracted.append({'name':node.name,'source_sha256':sha(ast.get_source_segment(source,node).encode())})
 assert {x['name'] for x in extracted}==FUNCTIONS
 expected={x['name']:x['source_sha256'] for x in handoff['pure_reusable_proof_function_identities']}
 assert {x['name']:x['source_sha256'] for x in extracted if x['name']!='_nonempty_string_list'}==expected
 ns={'ROOT':backend,'__file__':str(audit)}; exec(compile(ast.fix_missing_locations(ast.Module(body=body,type_ignores=[])),str(audit),'exec'),ns)
 assert not {'main','strict_safety_preflight','committed_execution_identity','_run_readonly_check'}&set(ns)
 return ns,sorted(extracted,key=lambda x:x['name'])
def read(path): return json.loads(Path(path).read_text())
def consumer_node_issues(junit,groups):
 import xml.etree.ElementTree as ET
 issues=[]
 try: cases=list(ET.parse(junit).getroot().iter('testcase'))
 except (OSError,ET.ParseError,TypeError,ValueError) as exc: return [f'consumer nodes unavailable: {type(exc).__name__}']
 for consumer,nodes in groups.items():
  for identity in nodes:
   if not isinstance(identity,str) or '::' not in identity: issues.append(f'{consumer}: invalid identity {identity!r}'); continue
   suite,node=identity.split('::',1)
   found=[c for c in cases if c.get('classname','').rsplit('.',1)[-1]==suite and (c.get('name','')==node or c.get('name','').startswith(node+'['))]
   if not found: issues.append(f'{consumer}: missing {identity}')
   for case in found:
    for tag in ('failure','error','skipped'):
     if case.find(tag) is not None: issues.append(f'{consumer}: {identity} {tag}')
 return issues
def main():
 p=argparse.ArgumentParser()
 for name in ('repo','backend','junit','proof-wrapper-verdict','generator-wrapper-verdict','execution-issues-json','s3-handoff','output'): p.add_argument('--'+name,required=True,type=Path)
 p.add_argument('--context',required=True,choices=('fixture','authoritative')); p.add_argument('--attempt-id',required=True); a=p.parse_args()
 backend=a.backend.resolve(strict=True); handoff=read(a.s3_handoff); ns,extracted=load_pinned(backend,handoff)
 pw=read(a.proof_wrapper_verdict); gw=read(a.generator_wrapper_verdict); measured=read(a.execution_issues_json)
 execution_issues=list(measured.get('issues',[])) if isinstance(measured,dict) else ['execution issue document is not an object']
 if measured.get('attempt_id')!=a.attempt_id: execution_issues.append('execution authority attempt identity mismatch')
 if a.context=='fixture':
  if measured.get('context')!='fixture' or measured.get('fixture_only') is not True: execution_issues.append('fixture authority is not explicitly fixture-only')
 else:
  if measured.get('context')!='authoritative' or measured.get('fresh_execution') is not True: execution_issues.append('authoritative execution authority is not fresh')
  def git(*args): return subprocess.check_output(['git','-C',str(a.repo),*args],text=True).strip()
  try:
   if git('branch','--show-current')!='arena/d047b5b9-agrisence': execution_issues.append('wrong execution branch')
   if git('rev-parse','HEAD')!=HEAD or git('rev-parse','HEAD^{tree}')!=TREE: execution_issues.append('wrong execution subject')
   if git('status','--porcelain=v1','--untracked-files=all'): execution_issues.append('execution checkout not clean')
  except (OSError,subprocess.SubprocessError) as exc: execution_issues.append(f'repository verification failed: {type(exc).__name__}')
 isolation=list(pw.get('failures') or []); generator=list(gw.get('failures') or [])
 if pw.get('CP01_WRAPPED_RUN')!='PASS': isolation.append('proof wrapped-run verdict is not PASS')
 if gw.get('CP01_WRAPPED_RUN')!='PASS' or gw.get('mode')!='script': generator.append('generator wrapped-run verdict is not PASS script')
 child=pw.get('child_status'); expected={'collected':3795,'passed':3795,'failed':0,'errors':0,'skipped':0}
 if pw.get('junit_counts')!=expected: isolation.append('proof wrapper JUnit counts differ from required totals')
 condition_path=backend/'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-global-condition-manifest.json'; inventory_path=backend/'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-independent-source-inventory.json'
 cb=condition_path.read_bytes(); ib=inventory_path.read_bytes(); condition=json.loads(cb); inventory=json.loads(ib)
 manifest=ns['proof_report'](a.junit,ns['PROOF_MANIFEST'])
 r9=ns['proof_group_issues'](a.junit,ns['R9_PROOF_GROUPS'],required_groups=tuple(ns['R9_PROOF_GROUPS']))
 consumers=consumer_node_issues(a.junit,ns['CONSUMER_PROOF_NODES'])
 r10=ns['r10_consumer_group_issues'](a.junit,ns['R10_CONSUMER_GROUPS'])
 db=ns['r10_consumer_group_issues'](a.junit,{'database_isolation':ns['R11_CONSUMER_GROUPS']['database_isolation']},required=('database_isolation',))
 r11=ns['r10_consumer_group_issues'](a.junit,ns['R11_CONSUMER_GROUPS'],required=ns['R11_REQUIRED_PROOF_GROUPS'])
 g01=ns['r10_consumer_group_issues'](a.junit,ns['G01_PROOF_GROUPS'],required=tuple(ns['G01_PROOF_GROUPS'])); g02=ns['r10_consumer_group_issues'](a.junit,ns['G02_PROOF_GROUPS'],required=tuple(ns['G02_PROOF_GROUPS']))
 condition_issues=ns['g01_g02_condition_manifest_issues'](condition); source_issues=ns['g01_g02_source_inventory_issues'](inventory,backend); binding_issues=ns['g01_g02_condition_source_binding_issues'](condition,inventory)
 ledger=ns['ledger_issues'](read(backend/'config/f02_b3_2_feature_contracts.json')); package_groups=ns['package_a_group_issues'](a.junit); numerical=ns['package_a_numerical_issues'](a.junit,child,isolation,manifest)
 proof_issues=isolation+manifest+g01+r9+g02+r10+db+r11+consumers; proof_issues.extend(f'Package-A conditional closure: {x}' for x in numerical)
 global_issues=ns['g01_g02_global_gate_issues'](condition,sha(cb),inventory,sha(ib),child,proof_issues,g01,g02,isolation,generator,execution_issues)
 bounded=ns['proven_obligations'](ledger,child,proof_issues); conditional=ns['G01_G02_GLOBAL_IDS'] if not global_issues else (); numerical_proven=not ledger and not proof_issues and child==0; package_proven=not numerical
 unresolved=ns['unresolved_obligations'](bounded+conditional,numerical_proven,package_proven); all_issues=ledger+proof_issues+global_issues+condition_issues+source_issues+binding_issues+package_groups; complete=ns['completion_status'](all_issues,child,unresolved); ok=not all_issues and not unresolved and child==0 and complete
 result={'CP01B_R2_COMPOSED_SEMANTICS':'PASS' if ok else 'FAIL','context':a.context,'fixture_only':a.context=='fixture','fresh_integrated_execution':a.context=='authoritative' and ok,'attempt_id':a.attempt_id,'execution_head':HEAD if a.context=='authoritative' else 'HISTORICAL_FIXTURE_ONLY','execution_tree':TREE if a.context=='authoritative' else 'HISTORICAL_FIXTURE_ONLY','junit_sha256':sha(a.junit.read_bytes()),'proof_suite_count':len(ns['PROOF_MANIFEST']),'proof_case_count':sum(x[0] for x in ns['PROOF_MANIFEST'].values()),'extracted_pure_functions':extracted,'ledger_issues':ledger,'manifest_issues':manifest,'r9_group_issues':r9,'consumer_node_issues':consumers,'r10_group_issues':r10,'database_isolation_group_issues':db,'r11_group_issues':r11,'g01_group_issues':g01,'g02_group_issues':g02,'condition_manifest_issues':condition_issues,'source_inventory_issues':source_issues,'condition_source_binding_issues':binding_issues,'package_a_group_issues':package_groups,'package_a_numerical_issues':numerical,'global_gate_issues':global_issues,'generator_issues':generator,'isolation_issues':isolation,'execution_issues':execution_issues,'bounded_proven':list(bounded),'conditional_global_proven':list(conditional),'numerical_proven':numerical_proven,'package_a_proven':package_proven,'unresolved_obligations':list(unresolved),'completion_semantics_satisfied':complete,'audit_main_executed':False,'audit_startup_executed':False,'strict_completion_marker_emitted':False,'integrated_s4_acceptance':'PENDING_INDEPENDENT_CENTRAL_REVIEW'}
 a.output.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n'); print(json.dumps({'verdict':result['CP01B_R2_COMPOSED_SEMANTICS'],'context':a.context,'issue_counts':{k:len(v) for k,v in result.items() if k.endswith('issues') and isinstance(v,list)},'unresolved':unresolved},sort_keys=True)); return 0 if ok else 1
if __name__=='__main__': raise SystemExit(main())
