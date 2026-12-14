#!/usr/bin/env python3
"""Reproduce reviewed R1 defects using pinned inert model, never overwrite R1 evidence."""
import sys,importlib.util,json,subprocess,argparse
from pathlib import Path
D=Path(__file__).resolve().parents[1]
E="67b32389b53a577a3d1f2d350692594b322e8d4c"
root=Path(subprocess.check_output(["git","-C",str(D),"rev-parse","--show-toplevel"],text=True).strip())
def git(*args):return subprocess.check_output(["git","-C",str(root),*args])
def put(path,value):
    if args.results:args.results.write_text(json.dumps(value,indent=2)+"\n")
parser=argparse.ArgumentParser();parser.add_argument("--results",type=Path);args=parser.parse_args()
sys.dont_write_bytecode=True
def mod(path,name):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
p=D/'conformance/actuation_reference/model.py'
relative=str(p.relative_to(root));raw=git('show',E+':'+relative)
assert git('rev-parse',E+':'+relative).decode().strip()=='0850cce4e46f06a1ddd8f4fef4a05a2dd28f9e25'
import types
m=types.ModuleType('baseline_model');sys.modules[m.__name__]=m;exec(compile(raw,'<exact-R1-model>','exec'),m.__dict__)
f=mod(D/'conformance/actuation_reference/synthetic_fixtures.py','baseline_fixtures');from dataclasses import replace
out=[]
def setup():
 r,c=f.fixture(m);c=replace(c,parameters=(('authorized_runtime_s',20),));assert r.admit(c)=='MOCK_HANDOFF_ONLY';return r,c
def snap(r):return {'cutoff_required':sorted(r.cutoff_required),'state':r.state,'current_intent':{k:v.intent for k,v in r.current.items()},'abstract_requests':r.hal.requests}
r,c=setup();r.clock.advance(19);s=replace(c,command_id='stop-baseline',intent='stop',parameters=());a=r.admit(s);z=r.result(s.command_id,s.digest,s.resource,'failed');r.clock.advance(1);r.monitor();out.append({'finding':'P4-SAF-01','admission':a,'result':z,'observed':snap(r),'defect_reproduced':m.PUMP not in r.cutoff_required})
for outcome in ['failed','unknown']:
 r,c=setup();r.result(c.command_id,c.digest,c.resource,outcome);r.monitor();out.append({'finding':'P4-SAF-02','input':outcome,'observed':snap(r),'defect_reproduced':m.PUMP not in r.cutoff_required})
r,c=setup();s=replace(c,command_id='stop-crash',intent='stop',parameters=());r.crash_at='after_handoff';r.admit(s);q=m.Reference(context=r.context,journal=r.journal);b=q.boot();q.monitor();out.append({'finding':'P4-SAF-03','boot':b,'observed':snap(q),'defect_reproduced':m.PUMP not in q.cutoff_required})
r,c=setup();r.result(c.command_id,c.digest,c.resource,'completed','running');s=replace(c,command_id='stop-reported',intent='stop',parameters=());a=r.admit(s);out.append({'finding':'P4-SAF-04','admission':a,'observed':snap(r),'defect_reproduced':a=='UNRESOLVED'})
assert all(x['defect_reproduced']for x in out)
put('evidence/CP04_R2_BASELINE_DEFECT_REPRODUCTION.json',{'model_blob':'0850cce4e46f06a1ddd8f4fef4a05a2dd28f9e25','exact_R1_source_loaded_from_pinned_publication':True,'runtime':sys.version,'observations':out,'scope':'inert synthetic fixture only'})
print(json.dumps(out,indent=2))
