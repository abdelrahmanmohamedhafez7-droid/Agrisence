#!/usr/bin/env python3
"""R3 finite actual-Git/actual-CLI classification controls; scratch repositories only."""
import sys
sys.dont_write_bytecode=True
import contextlib,importlib.util,io,json,runpy,subprocess
from pathlib import Path
from unittest.mock import patch
P=Path(__file__).resolve().parent
ENTRY='ace3699447c407981b04b54a3f88ece5f962dd09'
def load(path,name):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def run():
    # Retain eight original prerequisite controls; their actual CLI runs remain separate.
    original=load(P/'verify_cp06_r2_prerequisite_controls.py','r3_retained_prereq').run()
    helper=load(P/'integration_reference/r3_cases.py','r3_git_fixture')
    td,root=helper.git_fixture();controls=[];real=subprocess.check_output
    try:
        # These prerequisites and outputs come from actual Git, not mocked return codes.
        repo=real(['git','-C',str(root),'rev-parse','--show-toplevel']).decode().strip()
        head=real(['git','-C',str(root),'rev-parse','HEAD']).decode().strip()
        real(['git','-C',str(root),'cat-file','-e',head+'^{commit}'])
        for kind in ('clean_whitespace','actual_trailing_whitespace','missing_whitespace_entry'):
            (root/'fixture.txt').write_text('baseline  \n'if kind=='actual_trailing_whitespace'else'baseline\n')
            actual=subprocess.run(['git','-C',str(root),'diff','--check','HEAD'],capture_output=True,text=True)
            def route(argv,*args,**kwargs):
                tail=argv[3:]if len(argv)>3 and argv[0]=='git'else[]
                if tail==['diff','--check',ENTRY]:
                    return real(['git','-C',str(root),'diff','--check','HEAD'],*args,**kwargs)
                if kind=='missing_whitespace_entry'and tail==['cat-file','-e',ENTRY+'^{commit}']:
                    return real(['git','-C',str(root),'cat-file','-e','0'*40],*args,**kwargs)
                return real(argv,*args,**kwargs)
            stream=io.StringIO()
            with patch.object(subprocess,'check_output',side_effect=route),patch.object(sys,'argv',[str(P/'verify_p4_development_package.py')]),contextlib.redirect_stdout(stream):
                try:runpy.run_path(str(P/'verify_p4_development_package.py'),run_name='__main__')
                except SystemExit as e:code=e.code
                else:code=0
            r=json.loads(stream.getvalue());finding=next(c for c in r['checks']if c['test_id']=='PACKAGE-WHITESPACE')
            expected,expected_exit={'clean_whitespace':('passed',0),'actual_trailing_whitespace':('failed',1),'missing_whitespace_entry':('blocked',2)}[kind]
            passed=finding['outcome']==expected and code==expected_exit
            if kind=='actual_trailing_whitespace':passed=passed and actual.returncode==2 and 'trailing whitespace'in actual.stdout and 'trailing whitespace'in finding['error']
            controls.append({'control':kind,'outcome':'passed'if passed else'failed','actual_cli_exit_code':code,'package_whitespace_result':finding,'real_Git_prerequisites':{'repository_available':bool(repo),'commit_available':len(head)==40},'real_Git_exit_code':actual.returncode,'real_Git_stdout':actual.stdout,'real_Git_stderr':actual.stderr,'unified_passed':r['passed'],'unified_failed':r['failed'],'unified_blocked':r['blocked'],'qualification':'Only whitespace subprocess is routed to actual scratch repository; required probes precede check; no mocked nonzero return codes; all other package checks run normally'})
    finally:td.cleanup()
    return {'retained_R2_prerequisite_controls':original,'R3_actual_Git_CLI_controls':controls,'passed':original['passed']+sum(c['outcome']=='passed'for c in controls),'failed':original['failed']+sum(c['outcome']=='failed'for c in controls),'qualification':'Supplementary actual CLI invocations excluded from unified unique counts. Scratch Git repos only; no production/source/model changes.'}
if __name__=='__main__':
    r=run();print(json.dumps(r,indent=2));sys.exit(1 if r['failed']else 0)
