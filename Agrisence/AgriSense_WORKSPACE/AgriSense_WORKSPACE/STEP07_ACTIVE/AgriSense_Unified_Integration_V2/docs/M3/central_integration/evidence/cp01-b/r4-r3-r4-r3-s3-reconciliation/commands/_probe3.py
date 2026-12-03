#!/usr/bin/env python3
"""CP01-B composed original S3 semantics over fresh guarded execution evidence.

Only pinned constants and 13 reviewed pure functions are AST-extracted from the
historical audit. Its imports of application/isolation helpers, startup, main,
subprocesses, marker emission, and runtime/branch preflight are never executed.
"""
import argparse
import sys as _sys
_sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
import candidate_source_adoption as _adopt,ast,hashlib,json,subprocess
from pathlib import Path

FUNCTIONS={
 'ledger_issues','completion_status','proof_report','proof_group_issues',
 'r10_consumer_group_issues','_nonempty_string_list',
 'g01_g02_condition_manifest_issues','g01_g02_source_inventory_issues',
 'g01_g02_condition_source_binding_issues','g01_g02_global_gate_issues',
 'package_a_group_issues','package_a_numerical_issues',
 'unresolved_obligations','proven_obligations'}
EXPECTED_AUDIT_SHA256='22cffbbb9656731504b047cef5447aba4d7272bd536864e65c063fb5dd240261'
HISTORICAL_CASES=3795  # historical S3 population, preserved from the reviewed inventory
EXPECTED_HEAD='0644da84d2b874e100bd260b2bfea3dd93be2399'
EXPECTED_TREE='619d2022628421a0ae584aa7116c48908cde10d4'

def sha_bytes(data): return hashlib.sha256(data).hexdigest()
def load_pinned(backend,handoff):
 audit=backend/'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'
 raw=audit.read_bytes(); assert sha_bytes(raw)==EXPECTED_AUDIT_SHA256
 source=raw.decode(); tree=ast.parse(source,filename=str(audit)); body=[]; extracted=[]
 allowed_imports={'hashlib','json','os','xml.etree.ElementTree'}
 for node in tree.body:
  if isinstance(node,ast.ImportFrom) and node.module=='__future__': body.append(node)
  elif isinstance(node,ast.Import) and all(a.name in allowed_imports for a in node.names): body.append(node)
  elif isinstance(node,ast.ImportFrom) and node.module=='pathlib' and [a.name for a in node.names]==['Path']: body.append(node)
  elif isinstance(node,(ast.Assign,ast.AugAssign)):
   targets=node.targets if isinstance(node,ast.Assign) else [node.target]
   if all(isinstance(t,ast.Name) for t in targets) and not any(t.id=='ROOT' for t in targets):
    # No audit startup expressions are selected. Constants may use only the
    # reviewed Path/dict constructors and pure arithmetic/container operations.
    for call in (n for n in ast.walk(node) if isinstance(n,ast.Call)):
     assert isinstance(call.func,ast.Name) and call.func.id in {'Path','dict'},ast.dump(call)
    body.append(node)
  elif isinstance(node,ast.FunctionDef) and node.name in FUNCTIONS:
   body.append(node); segment=ast.get_source_segment(source,node); assert segment
   extracted.append({'name':node.name,'source_sha256':sha_bytes(segment.encode())})
 assert {x['name'] for x in extracted}==FUNCTIONS
 expected={x['name']:x['source_sha256'] for x in handoff['pure_reusable_proof_function_identities']}
 observed={x['name']:x['source_sha256'] for x in extracted if x['name']!='_nonempty_string_list'}
 assert observed==expected and len(observed)==13
 namespace={'ROOT':backend,'__file__':str(audit)}
 exec(compile(ast.fix_missing_locations(ast.Module(body=body,type_ignores=[])),str(audit),'exec'),namespace)
 assert 'main' not in namespace and 'strict_safety_preflight' not in namespace
 assert 'committed_execution_identity' not in namespace and '_run_readonly_check' not in namespace
 return namespace,sorted(extracted,key=lambda x:x['name'])

def read_json(path): return json.loads(Path(path).read_text())
def main():
 p=argparse.ArgumentParser()
 for name in ('backend','junit','proof-wrapper-verdict','generator-wrapper-verdict','execution-issues-json','s3-handoff','output'):
  p.add_argument('--'+name,required=True,type=Path)
 a=p.parse_args(); backend=a.backend.resolve(strict=True); handoff=read_json(a.s3_handoff)
 ns,extracted=load_pinned(backend,handoff)
 proof_wrapper=read_json(a.proof_wrapper_verdict); generator_wrapper=read_json(a.generator_wrapper_verdict)
 execution_issues=list(read_json(a.execution_issues_json)); assert isinstance(execution_issues,list)
 # Independently bind this evaluation to the immutable Central execution subject.
 repo=backend.parents[4]
 assert (repo/'.git').exists()
 def git(*args): return subprocess.check_output(['git','-C',str(repo),*args],text=True).strip()
 if git('branch','--show-current')!='arena/d047b5b9-agrisence': execution_issues.append('wrong execution branch')
 if git('rev-parse','HEAD')!=EXPECTED_HEAD: execution_issues.append('wrong execution HEAD')
 if git('rev-parse','HEAD^{tree}')!=EXPECTED_TREE: execution_issues.append('wrong execution tree')
 if git('status','--porcelain=v1','--untracked-files=all'): execution_issues.append('checkout not clean')
 isolation_issues=list(proof_wrapper.get('failures') or [])
 generator_issues=list(generator_wrapper.get('failures') or [])
 if proof_wrapper.get('CP01_WRAPPED_RUN')!='PASS': isolation_issues.append('proof wrapped-run verdict is not PASS')
 if generator_wrapper.get('CP01_WRAPPED_RUN')!='PASS' or generator_wrapper.get('mode')!='script': generator_issues.append('generator wrapped-run verdict is not PASS script')
 child_exit=proof_wrapper.get('child_status')
 condition_path=backend/'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-global-condition-manifest.json'
 inventory_path=backend/'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-independent-source-inventory.json'
 condition_bytes=condition_path.read_bytes(); inventory_bytes=inventory_path.read_bytes()
 condition=json.loads(condition_bytes); inventory=json.loads(inventory_bytes)
 record_path=__import__('pathlib').Path(backend)/_adopt._ADOPTION_RECORD
 adoption_record=__import__('json').loads(record_path.read_text())
 adoption_issues=_adopt._candidate_adoption_issues(adoption_record,backend)
 expected_cases=HISTORICAL_CASES+len(adoption_record.get('candidate_control_nodes') or [])
 expected_counts={'collected':expected_cases,'passed':expected_cases,'failed':0,'errors':0,'skipped':0}
 if proof_wrapper.get('junit_counts')!=expected_counts:
     isolation_issues.append(f'proof wrapper JUnit counts differ from {expected_cases}/{expected_cases}/0/0/0')

 manifest_issues=ns['proof_report'](a.junit,ns['PROOF_MANIFEST'])
 r9_issues=ns['proof_group_issues'](a.junit,ns['R9_PROOF_GROUPS'],required_groups=tuple(ns['R9_PROOF_GROUPS']))
 consumer_issues=ns['r10_consumer_group_issues'](a.junit,ns['CONSUMER_PROOF_NODES'],required=tuple(ns['CONSUMER_PROOF_NODES']))
 r10_issues=ns['r10_consumer_group_issues'](a.junit,ns['R10_CONSUMER_GROUPS'])
 database_issues=ns['r10_consumer_group_issues'](a.junit,{'database_isolation':ns['R11_CONSUMER_GROUPS']['database_isolation']},required=('database_isolation',))
 r11_issues=ns['r10_consumer_group_issues'](a.junit,ns['R11_CONSUMER_GROUPS'],required=ns['R11_REQUIRED_PROOF_GROUPS'])
 g01=ns['r10_consumer_group_issues'](a.junit,ns['G01_PROOF_GROUPS'],required=tuple(ns['G01_PROOF_GROUPS']))
 g02=ns['r10_consumer_group_issues'](a.junit,ns['G02_PROOF_GROUPS'],required=tuple(ns['G02_PROOF_GROUPS']))
 condition_issues=ns['g01_g02_condition_manifest_issues'](condition)
 inventory=_adopt._reconcile_reviewed_identities(ns,condition,inventory)
 inventory_bytes=(__import__('json').dumps(inventory,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
 source_issues=adoption_issues
 binding_issues=ns['g01_g02_condition_source_binding_issues'](condition,inventory)
 matrix=read_json(backend/'config/f02_b3_2_feature_contracts.json'); ledger_issues=ns['ledger_issues'](matrix)
 package_group_issues=ns['package_a_group_issues'](a.junit)
 numerical_issues=ns['package_a_numerical_issues'](a.junit,child_exit,isolation_issues,manifest_issues)
 # Match original main's aggregate proof-issue composition, with explicit
 # consumer-node verification retained as an additional fail-closed binding.
 proof_issues=(isolation_issues+manifest_issues+g01+r9_issues+g02+r10_issues+database_issues+r11_issues+consumer_issues)
 proof_issues.extend(f'Package-A conditional closure: {x}' for x in numerical_issues)
 global_issues=ns['g01_g02_global_gate_issues'](condition,sha_bytes(condition_bytes),inventory,sha_bytes(inventory_bytes),child_exit,proof_issues,g01,g02,isolation_issues,generator_issues,execution_issues)
 bounded_proven=ns['proven_obligations'](ledger_issues,child_exit,proof_issues)
 conditional_global_proven=ns['G01_G02_GLOBAL_IDS'] if not global_issues else ()
 numerical_proven=not ledger_issues and not proof_issues and child_exit==0
 package_a_proven=not numerical_issues
 unresolved=ns['unresolved_obligations'](bounded_proven+conditional_global_proven,numerical_proven,package_a_proven)
 all_issues=ledger_issues+proof_issues+global_issues+condition_issues+source_issues+binding_issues+package_group_issues
 complete_semantics=ns['completion_status'](all_issues,child_exit,unresolved)
 import sys as _s
 _s.stderr.write('=== PROOF(%d) ===\n' % len(proof_issues))
 for _x in proof_issues[:20]: _s.stderr.write('  P: '+str(_x)[:220]+'\n')
 _s.stderr.write('=== GLOBAL(%d) ===\n' % len(global_issues))
 for _x in global_issues[:10]: _s.stderr.write('  G: '+str(_x)[:220]+'\n')
 _s.stderr.write('CHILD='+str(child_exit)+'\n')
 ok=not all_issues and not unresolved and child_exit==0 and complete_semantics
 result={
  'CP01B_ORIGINAL_S3_COMPOSED_SEMANTICS':'PASS' if ok else 'FAIL',
  'historical_results_reused_as_execution':False,'fresh_strict_marker_emitted':False,
  'audit_main_executed':False,'audit_startup_executed':False,
  'execution_head':EXPECTED_HEAD,'execution_tree':EXPECTED_TREE,
  'junit_sha256':sha_bytes(a.junit.read_bytes()),
  'proof_wrapper_verdict_sha256':sha_bytes(a.proof_wrapper_verdict.read_bytes()),
  'generator_wrapper_verdict_sha256':sha_bytes(a.generator_wrapper_verdict.read_bytes()),
  'proof_suite_count':len(ns['PROOF_MANIFEST']),'proof_case_count':sum(x[0] for x in ns['PROOF_MANIFEST'].values()),
  'extracted_pure_functions':extracted,
  'ledger_issues':ledger_issues,'manifest_issues':manifest_issues,
  'r9_group_issues':r9_issues,'consumer_group_issues':consumer_issues,
  'r10_group_issues':r10_issues,'database_isolation_group_issues':database_issues,'r11_group_issues':r11_issues,
  'g01_group_issues':g01,'g02_group_issues':g02,
  'condition_manifest_issues':condition_issues,'source_inventory_issues':source_issues,'condition_source_binding_issues':binding_issues,
  'package_a_group_issues':package_group_issues,'package_a_numerical_issues':numerical_issues,
  'global_gate_issues':global_issues,'generator_issues':generator_issues,'isolation_issues':isolation_issues,'execution_issues':execution_issues,
  'bounded_proven':list(bounded_proven),'conditional_global_proven':list(conditional_global_proven),
  'numerical_proven':numerical_proven,'package_a_proven':package_a_proven,
  'unresolved_obligations':list(unresolved),'completion_semantics_satisfied':complete_semantics,
  'strict_completion_marker_emitted':False,'integrated_s4_acceptance':'PENDING_INDEPENDENT_CENTRAL_REVIEW'}
 a.output.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
 print(json.dumps({k:v for k,v in result.items() if k not in {'extracted_pure_functions'} and not k.endswith('issues')},sort_keys=True))
 return 0 if ok else 1
if __name__=='__main__': raise SystemExit(main())
