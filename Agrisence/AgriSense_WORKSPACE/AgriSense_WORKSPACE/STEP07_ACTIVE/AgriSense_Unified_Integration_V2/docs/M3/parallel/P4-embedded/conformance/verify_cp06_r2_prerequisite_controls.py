#!/usr/bin/env python3
"""Finite process-level prerequisite injection. Never modifies Git or worktree sources.
Supplementary executions are reported separately, never added to unified unique IDs.
"""
import sys
sys.dont_write_bytecode=True
import builtins,contextlib,importlib.util,importlib.metadata,json,subprocess,runpy,io
from pathlib import Path
from unittest.mock import patch
P=Path(__file__).resolve().parent

def run():
    s=importlib.util.spec_from_file_location('cp06_r2_unified',P/'verify_p4_development_package.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
    original_git=subprocess.check_output;original_import=builtins.__import__;original_read=Path.read_bytes
    def missing_rfc(name,*a,**k):
        if name=='rfc8785':raise ModuleNotFoundError('finite missing rfc8785 control')
        return original_import(name,*a,**k)
    def git_fault(kind):
        def call(argv,*a,**k):
            if kind=='missing_git':raise FileNotFoundError('finite missing git')
            match=(kind=='invalid_repo'and '--show-toplevel'in argv)or(kind=='missing_base'and any(s.startswith('ad0ee98dfd76346f7e0e341b0558d8a023cf08d3:')for s in argv))or(kind=='missing_entry'and any(s.startswith('ace3699447c407981b04b54a3f88ece5f962dd09:')for s in argv))
            if match:raise subprocess.CalledProcessError(128,argv,stderr=b'finite missing object/context')
            return original_git(argv,*a,**k)
        return call
    def source_fault(kind):
        def call(p):
            if str(p).endswith('/iot/f01_contracts.py'):
                if kind=='missing_source':raise FileNotFoundError('finite missing worktree source')
                return original_read(p)+b'\n# in-memory tamper control\n'
            return original_read(p)
        return call
    controls=[('missing_rfc',lambda:patch('builtins.__import__',side_effect=missing_rfc),'blocked'),('wrong_rfc_version',lambda:patch.object(importlib.metadata,'version',return_value='finite-unsupported-version'),'blocked')]
    controls += [(kind,lambda kind=kind:patch.object(subprocess,'check_output',side_effect=git_fault(kind)),'blocked')for kind in ('missing_git','invalid_repo','missing_base','missing_entry')]
    controls += [(kind,lambda kind=kind:patch.object(Path,'read_bytes',source_fault(kind)),'blocked'if kind=='missing_source'else'failed')for kind in ('missing_source','source_mismatch')]
    out=[]
    for kind,inject,expected in controls:
        stream=io.StringIO()
        with inject(),patch.object(sys,'argv',[str(P/'verify_p4_development_package.py')]),contextlib.redirect_stdout(stream):
            try:runpy.run_path(str(P/'verify_p4_development_package.py'),run_name='__main__')
            except SystemExit as e:exit_code=e.code
            else:exit_code=0
        r=json.loads(stream.getvalue())
        boundary=next(c for c in r['checks']if c['test_id']=='BRIDGE-MAIN-FIELDS')
        passed=boundary['outcome']==expected and (exit_code==2 and r['failed']==0 if expected=='blocked'else exit_code==1)
        out.append({'control':kind,'outcome':'passed'if passed else'failed','simulated_condition':'finite in-memory injection; no source/Git edits','actual_cli_exit_code':exit_code,'boundary':boundary,'unique_check_ids':r['unique_check_ids'],'executed':r['executed'],'passed':r['passed'],'failed':r['failed'],'blocked':r['blocked'],'independent_package_checks_passed':[c['test_id']for c in r['checks']if c['test_id'].startswith('PACKAGE-')and c['outcome']=='passed']})
    return {'qualification':'Supplementary process-boundary controls; excluded from unified unique counts. Actual CLI SystemExit captured with machine-readable stdout; CLI missing RFC also separately invoked under system Python.','controls':out,'passed':sum(c['outcome']=='passed'for c in out),'failed':sum(c['outcome']=='failed'for c in out)}
if __name__=='__main__':
    r=run();print(json.dumps(r,indent=2));sys.exit(1 if r['failed']else 0)
