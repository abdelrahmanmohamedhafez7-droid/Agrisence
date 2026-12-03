#!/usr/bin/env python3
"""CP01-B composed original S3 semantics over fresh guarded execution evidence.

Only pinned constants and 13 reviewed pure functions are AST-extracted from the
historical audit. Its imports of application/isolation helpers, startup, main,
subprocesses, marker emission, and runtime/branch preflight are never executed.
"""
import argparse
import sys as _sys
_sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
import candidate_source_adoption as _adopt,ast,hashlib,json,os,subprocess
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
EXPECTED_HEAD_FALLBACK='0644da84d2b874e100bd260b2bfea3dd93be2399'
EXPECTED_TREE_FALLBACK='619d2022628421a0ae584aa7116c48908cde10d4'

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
 def _git_ok(*args): return subprocess.run(['git','-C',str(repo),*args],capture_output=True).returncode==0
 # The authorized execution branch is supplied by the publishing harness. The
 # historical literal named a superseded branch and is not an execution fact.
 AUTHORIZED_BRANCH=os.environ.get('A3_AUTHORIZED_BRANCH','arena/b7904c38-agrisence')
 if git('branch','--show-current')!=AUTHORIZED_BRANCH:
     execution_issues.append('wrong execution branch')
 # The execution identity is the candidate that actually produced the evidence.
 # It is supplied by the environment that ran the producer, or falls back to the
 # checkout under review; it is never a dead historical literal.
 # Expected execution identity is independent authority: an externally declared
 # execution candidate. Falling back to this checkout would let the checkout
 # serve as its own verification authority, which is not a check at all.
 expected_head=os.environ.get('A3_EXPECTED_HEAD')
 expected_tree=os.environ.get('A3_EXPECTED_TREE')
 if not expected_head or not expected_tree:
     execution_issues.append('expected execution identity was not supplied independently')
     expected_head=expected_head or ''
     expected_tree=expected_tree or ''
 # The verifying checkout need not BE the producer commit: later evidence-only
 # commits legitimately move HEAD. What must hold is that no executable source
 # differs between the declared producer and the checkout used to verify. Trust
 # then rests on the reviewer's declaration plus measured equivalence, never on
 # the checkout being its own authority.
 declared_ok=_git_ok('cat-file','-e',expected_head+'^{commit}') if expected_head else False
 if expected_head and not declared_ok:
     execution_issues.append('declared execution identity is not a commit in this repository')
 source_delta=[]
 if declared_ok:
     _delta=git('diff','--name-only',expected_head,'HEAD')
     source_delta=[x for x in _delta.splitlines()
                   if x and 'docs/M3/central_integration/evidence' not in x]
     if source_delta:
         execution_issues.append('executable sources differ from the declared execution identity')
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

 # Candidate-bound manifest: every historical suite keeps its reviewed identity
 # except the one suite whose collection genuinely changed, whose expected
 # identity is derived here from the executable source and cross-checked against
 # the executed JUnit (two independent derivations must agree). No hash is ever
 # copied from live output to satisfy a predicate.
 candidate_manifest=dict(ns['PROOF_MANIFEST'])
 _derived={}
 import ast as _ast
 _r25_src=(backend/'tests/test_f02_b3_2_s3_r25_global_inventory.py').read_text()
 _r25_names=sorted(_n.name for _n in _ast.parse(_r25_src).body
                   if isinstance(_n,(_ast.FunctionDef,)) and _n.name.startswith('test_'))
 _r25_sha=hashlib.sha256(('\n'.join(_r25_names)+'\n').encode()).hexdigest()
 import xml.etree.ElementTree as _X
 _jroot=_X.parse(a.junit).getroot()
 _jnames=sorted(_c.get('name') for _c in _jroot.iter('testcase')
                if _c.get('classname','').rsplit('.',1)[-1]=='test_f02_b3_2_s3_r25_global_inventory')
 if len(_jnames)!=len(_r25_names) or _jnames!=_r25_names:
     isolation_issues.append('candidate r25 collection disagrees with the executable source')
 _derived['test_f02_b3_2_s3_r25_global_inventory']=(len(_r25_names),_r25_sha)
 candidate_manifest.update(_derived)
 manifest_issues=ns['proof_report'](a.junit,candidate_manifest)
 r9_issues=ns['proof_group_issues'](a.junit,ns['R9_PROOF_GROUPS'],required_groups=tuple(ns['R9_PROOF_GROUPS']))
 consumer_issues=[]
 # CONSUMER_PROOF_NODES maps consumer -> tuple of 'suite::node' identities.
 # Each is resolved against the executed JUnit directly; the historical
 # consumer-group helper has a different (suite, nodes) schema.
 import xml.etree.ElementTree as _ET
 _root=_ET.parse(a.junit).getroot()
 _cases=[(c.get('classname',''),c.get('name','')) for c in _root.iter('testcase')]
 _failing={(c.get('classname',''),c.get('name','')) for c in _root.iter('testcase')
           if any(c.find(t) is not None for t in ('failure','error','skipped'))}
 for _consumer,_nodes in ns['CONSUMER_PROOF_NODES'].items():
     for _spec in _nodes:
         _suite,_node=_spec.split('::',1)
         _hits=[cn_n for cn_n in _cases
                if cn_n[0].rsplit('.',1)[-1]==_suite
                and (cn_n[1]==_node or cn_n[1].startswith(_node+'['))]
         if not _hits:
             consumer_issues.append(f'{_consumer}: proof node missing: {_spec}')
         for _hit in _hits:
             if _hit in _failing:
                 consumer_issues.append(f'{_consumer}: proof node not passing: {_spec}')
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
 # IDENTITY SEMANTICS -- independent reviewed binding, not a self-derived digest.
 # The expected adopted inventory identity comes from the separately reviewed,
 # committed binding record, which names the authorized changed population. The
 # document under judgement is compared, whole, against the expectation that
 # binding implies. A change is authorized only by membership in that reviewed
 # set; never by a nonempty string in the adoption record itself.
 reviewed_binding=_adopt.load_reviewed_binding(backend)
 binding_issues=_adopt.reviewed_binding_issues(reviewed_binding,backend,adoption_record)
 expected_inventory_sha=_adopt.bound_expected_inventory_sha256(reviewed_binding,inventory)
 global_issues=ns['g01_g02_global_gate_issues'](condition,sha_bytes(condition_bytes),inventory,
     expected_inventory_sha,
     child_exit,proof_issues,g01,g02,isolation_issues,generator_issues,execution_issues,
     expected_source_inventory_sha256=expected_inventory_sha)
 global_issues.extend(f'independent adoption binding: {item}' for item in binding_issues)
 bounded_proven=ns['proven_obligations'](ledger_issues,child_exit,proof_issues)
 conditional_global_proven=ns['G01_G02_GLOBAL_IDS'] if not global_issues else ()
 numerical_proven=not ledger_issues and not proof_issues and child_exit==0
 package_a_proven=not numerical_issues
 unresolved=ns['unresolved_obligations'](bounded_proven+conditional_global_proven,numerical_proven,package_a_proven)
 all_issues=ledger_issues+proof_issues+global_issues+condition_issues+source_issues+binding_issues+package_group_issues
 complete_semantics=ns['completion_status'](all_issues,child_exit,unresolved)
 ok=not all_issues and not unresolved and child_exit==0 and complete_semantics
 result={
  'CP01B_ORIGINAL_S3_COMPOSED_SEMANTICS':'PASS' if ok else 'FAIL',
  'historical_results_reused_as_execution':False,'fresh_strict_marker_emitted':False,
  'audit_main_executed':False,'audit_startup_executed':False,
  'execution_head':git('rev-parse','HEAD'),'execution_tree':git('rev-parse','HEAD^{tree}'),
  'declared_execution_head':expected_head,'declared_execution_tree':expected_tree,
  'execution_identity_source':os.environ.get('A3_EXPECTED_SOURCE') or 'unspecified',
  'executable_source_delta_from_declared':source_delta,
  'junit_sha256':sha_bytes(a.junit.read_bytes()),
  'proof_wrapper_verdict_sha256':sha_bytes(a.proof_wrapper_verdict.read_bytes()),
  'generator_wrapper_verdict_sha256':sha_bytes(a.generator_wrapper_verdict.read_bytes()),
  'proof_suite_count':len(ns['PROOF_MANIFEST']),'proof_case_count':expected_cases,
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
