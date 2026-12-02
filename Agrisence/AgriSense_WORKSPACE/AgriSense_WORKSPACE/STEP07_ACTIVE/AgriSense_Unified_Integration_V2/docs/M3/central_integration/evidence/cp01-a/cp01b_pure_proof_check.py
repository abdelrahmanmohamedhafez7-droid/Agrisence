#!/usr/bin/env python3
"""CP01-B handoff only: reuse exact pinned pure proof functions; not run in CP01-A.

This loader AST-selects constants and named function definitions from the immutable
strict audit. It never selects/executes audit main, subprocess launches, imports of
application or isolation modules, branch/runtime preflight, or marker emission.
"""
import argparse,ast,hashlib,json
from pathlib import Path

FUNCTIONS={'ledger_issues','proof_report','r10_consumer_group_issues','_nonempty_string_list','g01_g02_condition_manifest_issues','g01_g02_source_inventory_issues','g01_g02_condition_source_binding_issues','g01_g02_global_gate_issues','package_a_group_issues','package_a_numerical_issues'}
def load_pinned(backend):
 audit=backend/'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'
 assert hashlib.sha256(audit.read_bytes()).hexdigest()=='22cffbbb9656731504b047cef5447aba4d7272bd536864e65c063fb5dd240261'
 tree=ast.parse(audit.read_text(),filename=str(audit)); body=[]
 for node in tree.body:
  if isinstance(node,ast.ImportFrom) and node.module=='__future__': body.append(node)
  elif isinstance(node,ast.Import) and any(a.name in {'hashlib','json','os','xml.etree.ElementTree'} for a in node.names): body.append(node)
  elif isinstance(node,ast.ImportFrom) and node.module=='pathlib': body.append(node)
  elif isinstance(node,(ast.Assign,ast.AugAssign)):
   targets=node.targets if isinstance(node,ast.Assign) else [node.target]
   if all(isinstance(t,ast.Name) for t in targets) and not any(t.id=='ROOT' for t in targets): body.append(node)
  elif isinstance(node,ast.FunctionDef) and node.name in FUNCTIONS: body.append(node)
 namespace={'ROOT':backend,'__file__':str(audit)}
 exec(compile(ast.fix_missing_locations(ast.Module(body=body,type_ignores=[])),str(audit),'exec'),namespace)
 return namespace

def main():
 p=argparse.ArgumentParser(); p.add_argument('--backend',required=True,type=Path); p.add_argument('--junit',required=True,type=Path); p.add_argument('--proof-wrapper-verdict',required=True,type=Path); p.add_argument('--generator-wrapper-verdict',required=True,type=Path); p.add_argument('--execution-issues-json',required=True,type=Path); p.add_argument('--output',required=True,type=Path); a=p.parse_args()
 backend=a.backend.resolve(strict=True); ns=load_pinned(backend)
 proof_wrapper=json.loads(a.proof_wrapper_verdict.read_text()); generator_wrapper=json.loads(a.generator_wrapper_verdict.read_text()); execution_issues=json.loads(a.execution_issues_json.read_text()); assert isinstance(execution_issues,list)
 isolation_issues=list(proof_wrapper.get('failures') or [])
 generator_issues=list(generator_wrapper.get('failures') or [])
 if proof_wrapper.get('CP01_WRAPPED_RUN')!='PASS': isolation_issues.append('proof wrapped-run verdict is not PASS')
 if generator_wrapper.get('CP01_WRAPPED_RUN')!='PASS': generator_issues.append('generator wrapped-run verdict is not PASS')
 child_exit=proof_wrapper.get('child_status')
 condition_path=backend/'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-global-condition-manifest.json'; inventory_path=backend/'docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-independent-source-inventory.json'
 condition_bytes=condition_path.read_bytes(); inventory_bytes=inventory_path.read_bytes(); condition=json.loads(condition_bytes); inventory=json.loads(inventory_bytes)
 proof_issues=ns['proof_report'](a.junit,ns['PROOF_MANIFEST'])
 g01=ns['r10_consumer_group_issues'](a.junit,ns['G01_PROOF_GROUPS'],required=tuple(ns['G01_PROOF_GROUPS']))
 g02=ns['r10_consumer_group_issues'](a.junit,ns['G02_PROOF_GROUPS'],required=tuple(ns['G02_PROOF_GROUPS']))
 global_issues=ns['g01_g02_global_gate_issues'](condition,hashlib.sha256(condition_bytes).hexdigest(),inventory,hashlib.sha256(inventory_bytes).hexdigest(),child_exit,proof_issues,g01,g02,isolation_issues,generator_issues,execution_issues)
 matrix=json.loads((backend/'config/f02_b3_2_feature_contracts.json').read_text()); ledger_issues=ns['ledger_issues'](matrix)
 numerical_issues=ns['package_a_numerical_issues'](a.junit,child_exit,isolation_issues,proof_issues)
 issues=ledger_issues+global_issues+numerical_issues
 result={'CP01B_ORIGINAL_S3_PROOF_SEMANTICS':'PASS' if not issues else 'FAIL','historical_results_reused_as_execution':False,'fresh_strict_marker_emitted':False,'proof_suite_count':len(ns['PROOF_MANIFEST']),'proof_case_count':sum(x[0] for x in ns['PROOF_MANIFEST'].values()),'ledger_issues':ledger_issues,'proof_issues':proof_issues,'g01_group_issues':g01,'g02_group_issues':g02,'global_gate_issues':global_issues,'numerical_issues':numerical_issues,'generator_issues':generator_issues,'isolation_issues':isolation_issues,'execution_issues':execution_issues}
 a.output.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n'); print(json.dumps({k:v for k,v in result.items() if not k.endswith('issues')},sort_keys=True)); return 0 if not issues else 1
if __name__=='__main__': raise SystemExit(main())
