#!/usr/bin/env python3
"""Static-only CP01-A extraction of pinned S3 proof semantics; executes no lane code."""
import ast,hashlib,json
from pathlib import Path
B=Path('/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
CP00=B/'docs/M3/central_integration/evidence/cp00-r1'
OUT=Path('/home/user/central-integration-cp01-a-arena-d047b5b9')
AUDIT=B/'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'
PROPOSAL=B/'docs/M3/evidence/f02-b3-2-s3-r26/final-inventory-identity-proposal.json'
CONDITION=B/'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-global-condition-manifest.json'
INVENTORY=B/'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-independent-source-inventory.json'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def norm(x): return json.loads(json.dumps(x))
source=AUDIT.read_text(); tree=ast.parse(source,filename=str(AUDIT)); values={}
def ev(node):
 if isinstance(node,ast.Constant): return node.value
 if isinstance(node,ast.Name): return values[node.id]
 if isinstance(node,ast.Tuple): return tuple(ev(x) for x in node.elts)
 if isinstance(node,ast.List): return [ev(x) for x in node.elts]
 if isinstance(node,ast.Set): return set(ev(x) for x in node.elts)
 if isinstance(node,ast.Dict):
  out={}
  for k,v in zip(node.keys,node.values):
   if k is None: out.update(ev(v))
   else: out[ev(k)]=ev(v)
  return out
 if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Add): return ev(node.left)+ev(node.right)
 if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='dict' and not node.args:
  return {k.arg:ev(k.value) for k in node.keywords}
 raise ValueError(type(node).__name__)
for node in tree.body:
 try:
  if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name): values[node.targets[0].id]=ev(node.value)
  elif isinstance(node,ast.AugAssign) and isinstance(node.target,ast.Name) and isinstance(node.op,ast.Add): values[node.target.id]=values[node.target.id]+ev(node.value)
 except (ValueError,KeyError,TypeError): pass
proposal=json.loads(PROPOSAL.read_text()); condition=json.loads(CONDITION.read_text()); inventory=json.loads(INVENTORY.read_text())
protected=json.loads((CP00/'cp01_protected_identities.json').read_text())
by_path={r['path']:r for r in protected['records']}
assert norm(values['PROOF_MANIFEST'])==proposal['required_collected_proof_manifest']
assert norm(values['G01_PROOF_GROUPS'])==proposal['mandatory_proof_groups']['G01']
assert norm(values['G02_PROOF_GROUPS'])==proposal['mandatory_proof_groups']['G02']
assert norm(values['G01_CONDITION_GROUPS'])==proposal['mandatory_condition_group_bindings']['G01']
assert norm(values['G02_CONDITION_GROUPS'])==proposal['mandatory_condition_group_bindings']['G02']
assert len(values['PROOF_TESTS']+values['EXTRA_PROOF_TESTS'])==49
assert len(values['PROOF_MANIFEST'])==49 and sum(x[0] for x in values['PROOF_MANIFEST'].values())==3795
assert list(values['G01_G02_SOURCE_FILES'])==list(proposal['source_identity_manifest'])
assert set(values['G01_G02_SOURCE_FILES'])==set(inventory['source_files'])
for path in values['G01_G02_SOURCE_FILES']:
 assert by_path[path]['sha256']==inventory['source_files'][path]==sha(B/path),(path,by_path[path]['sha256'],inventory['source_files'][path],sha(B/path))
proof_paths=['tests/'+x+'.py' for x in values['PROOF_MANIFEST']]
for path in proof_paths: assert by_path[path]['sha256']==sha(B/path)
expected_conditions=[]
for obligation,groups,groupmap in ((values['G01_G02_GLOBAL_IDS'][0],values['G01_CONDITION_GROUPS'],values['G01_PROOF_GROUPS']),(values['G01_G02_GLOBAL_IDS'][1],values['G02_CONDITION_GROUPS'],values['G02_PROOF_GROUPS'])):
 for cid,group in groups:
  suite,nodes=groupmap[group]; expected_conditions.append((cid,obligation,group,[suite+'::'+n for n in nodes]))
assert len(expected_conditions)==22 and len(condition['conditions'])==22
for actual,(cid,obligation,group,nodes) in zip(condition['conditions'],expected_conditions):
 assert actual['condition_id']==cid and actual['global_obligation_id']==obligation and actual['proof_group']==group and actual['required_proof_nodes']==nodes
mapping=json.dumps(values['PACKAGE_A_REQUIRED_GROUPS'],sort_keys=True,separators=(',',':')).encode()
assert hashlib.sha256(mapping).hexdigest()==values['PACKAGE_A_MAPPING_SHA256']=='278124884fd4d76ab58d0b585917ab0600253960970bac736bb11f6c3f4f9eb5'
function_names=['ledger_issues','completion_status','proof_report','proof_group_issues','r10_consumer_group_issues','g01_g02_condition_manifest_issues','g01_g02_source_inventory_issues','g01_g02_condition_source_binding_issues','g01_g02_global_gate_issues','package_a_group_issues','package_a_numerical_issues','unresolved_obligations','proven_obligations']
functions=[]
for name in function_names:
 nodes=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name]
 assert len(nodes)==1,name
 n=nodes[0]; segment=ast.get_source_segment(source,n); assert segment
 functions.append({'name':name,'first_line':n.lineno,'last_line':n.end_lineno,'source_sha256':hashlib.sha256(segment.encode()).hexdigest(),'reuse':'extract this exact function definition by AST from the pinned audit; do not reimplement or invoke audit main'})
result={
 'CP01B_S3_STATIC_HANDOFF':'PREPARED_NOT_EXECUTED',
 'source_candidate':'7652f0c27e9624880f5c7b53d196f9df7a8a876c',
 'historical_results_are_not_integrated_execution':True,
 'strict_completion_marker_emitted':False,
 'immutable_artifacts':{str(p.relative_to(B)):sha(p) for p in (AUDIT,PROPOSAL,CONDITION,INVENTORY,B/'config/f02_b3_2_feature_contracts.json',B/'scripts/generate_f02_b3_2_partial_matrix.py')},
 'proof_files':list(values['PROOF_TESTS']+values['EXTRA_PROOF_TESTS']),
 'proof_manifest':norm(values['PROOF_MANIFEST']),
 'proof_suite_count':49,'proof_case_count_sum':3795,
 'mandatory_proof_groups':norm({'G01':values['G01_PROOF_GROUPS'],'G02':values['G02_PROOF_GROUPS']}),
 'mandatory_condition_group_bindings':norm({'G01':values['G01_CONDITION_GROUPS'],'G02':values['G02_CONDITION_GROUPS']}),
 'global_obligation_ids':norm(values['G01_G02_GLOBAL_IDS']),
 'condition_manifest':condition,
 'source_identity_manifest':{p:inventory['source_files'][p] for p in values['G01_G02_SOURCE_FILES']},
 'protected_source_sha256':proposal['protected_source_sha256'],
 'source_consumers':norm(values['G01_G02_CONSUMERS']),
 'coverage_dimensions':norm(values['G01_G02_COVERAGE_DIMENSIONS']),
 'numerical_conditions':{
  'R11_REQUIRED_PROOF_GROUPS':norm(values['R11_REQUIRED_PROOF_GROUPS']),
  'R11_CONSUMER_GROUPS':norm(values['R11_CONSUMER_GROUPS']),
  'PACKAGE_A_REQUIRED_GROUPS':norm(values['PACKAGE_A_REQUIRED_GROUPS']),
  'PACKAGE_A_EXPECTED_PARENT_IDS':norm(values['PACKAGE_A_EXPECTED_PARENT_IDS']),
  'PACKAGE_A_EXPECTED_SUBCONDITION_IDS':norm(values['PACKAGE_A_EXPECTED_SUBCONDITION_IDS']),
  'PACKAGE_A_EXPECTED_AUXILIARY_IDS':norm(values['PACKAGE_A_EXPECTED_AUXILIARY_IDS']),
  'PACKAGE_A_MAPPING_SHA256':values['PACKAGE_A_MAPPING_SHA256'],
  'UNESTABLISHED':norm(values['UNESTABLISHED']),
  'R14_UNRESOLVED':norm(values['R14_UNRESOLVED']),
  'R16_UNRESOLVED':norm(values['R16_UNRESOLVED'])},
 'pure_reusable_proof_function_identities':functions,
 'non_test_conditions':['exact condition and source-inventory SHA-256','all 73 source identities and 7 protected identities','nine consumers and all coverage dimensions','exact 22-condition/source/path/invariant/oracle bindings','G01 and G02 mandatory groups and every parameterized instance','Package-A A01-A06/N1-N7/auxiliary groups and mapping digest','process-specific DB isolation verdict','canonical generator --check','committed executable/runtime/package identity','child exit and all failure/error/skip outcomes'],
 'reuse_boundary':'Pure verification functions only; never import the pinned audit to run main, never emit a fresh strict marker, and pass the recovered Central executable/runtime identity as separate proposed authority inputs for CP01-B review.'}
(OUT/'s3-proof-handoff.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
print(json.dumps({'CP01A_S3_STATIC_HANDOFF':'PASS','proof_suites':49,'proof_cases':3795,'source_identities':73,'protected_identities':len(proposal['protected_source_sha256']),'conditions':22,'pure_function_identities':len(functions),'audit_executed':False,'strict_marker_emitted':False},sort_keys=True))
