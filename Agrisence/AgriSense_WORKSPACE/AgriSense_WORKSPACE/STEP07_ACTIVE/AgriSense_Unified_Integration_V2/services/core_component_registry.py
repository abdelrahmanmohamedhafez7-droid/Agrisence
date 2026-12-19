"""Signed-local-file version registry for the canonical TEAM Rules 1-4.

Separate from agrisense.component_lifecycle (legacy Rule 5 + archived rules).
Trusted locally reviewed Python modules only; this is not a sandbox.
"""
from __future__ import annotations

import copy
import hashlib
import importlib
import importlib.util
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock

#: GC-G06-S01 CP01: every operational mutation of this registry is authorized. There is no
#: unguarded path: a missing actor is a refusal, and the only other door is the explicitly isolated
#: offline maintenance grant.
from services.g01.operational_authority import (offline_maintenance, require_operational)
from services.g01.operational_authority import stamp as authority_stamp

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / 'config' / 'core_component_registry.json'
NAMES = ('rule1','rule2','rule3','rule4')
BUILTIN = {
    'rule1': ('rules/rule1_soil_analysis.py','rules.rule1_soil_analysis','analyze_soil'),
    'rule2': ('rules/rule2_crop_suitability.py','rules.rule2_crop_suitability','evaluate_crops'),
    'rule3': ('rules/rule3_dynamic.py','rules.rule3_dynamic','assess_greenhouse'),
    'rule4': ('rules/rule4_dynamic.py','rules.rule4_dynamic','greenhouse_irrigation_decision'),
}
LOCK = RLock()

class CoreComponentError(ValueError):
    pass


def digest(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def artifact_path(rel: str) -> Path:
    if not isinstance(rel,str) or not rel or '\\' in rel or '\x00' in rel:
        raise CoreComponentError('Artifact must be a nonempty POSIX relative path')
    p=Path(rel)
    if p.is_absolute() or '..' in p.parts:
        raise CoreComponentError('Unsafe artifact path')
    resolved=(ROOT/p).resolve()
    if not resolved.is_relative_to(ROOT.resolve()):
        raise CoreComponentError('Artifact path escapes project root')
    return resolved


def read_registry():
    try:reg=json.loads(REGISTRY_PATH.read_text(encoding='utf-8'))
    except (ValueError,OSError) as exc:
        raise CoreComponentError('Core component registry missing or malformed') from exc
    for name in NAMES:
        if name not in reg.get('components',{}) or reg.get('active',{}).get(name) not in reg['components'][name]:
            raise CoreComponentError('Invalid active core component '+name)
    return reg


def selected(name: str, key: str|None=None):
    if name not in NAMES:raise CoreComponentError('Unknown team component')
    data=read_registry()
    version=key or data['active'][name]
    try:return version,data['components'][name][version]
    except KeyError as exc:raise CoreComponentError('Unregistered team component version') from exc


def verified(name: str, entry: dict):
    p=artifact_path(entry.get('artifact'))
    if not p.is_file() or digest(p)!=entry.get('artifact_sha256'):
        raise CoreComponentError(f'Core artifact is missing or changed: {name}')
    t=entry.get('type')
    if t=='team_builtin_v1':
        expect=BUILTIN[name]
        if entry.get('artifact')!=expect[0] or entry.get('entrypoint')!=f'{expect[1]}:{expect[2]}':
            raise CoreComponentError('Builtin module mapping changed')
    elif t=='reviewed_rule_plugin_v1':
        if entry.get('trusted_code_reviewed') is not True or not entry['artifact'].startswith(f'components/team_{name}/'):
            raise CoreComponentError('Unreviewed or misplaced team rule plugin')
        if p.suffix!='.py':raise CoreComponentError('Rule plugin must be .py')
    else:raise CoreComponentError('Unsupported team core component type')
    return p


def _load_callable(name: str, key: str, entry: dict):
    p=verified(name,entry)
    if entry['type']=='team_builtin_v1':
        _,module,fn=BUILTIN[name]
        return getattr(importlib.import_module(module),fn)
    # Local human-reviewed Python, never user-uploaded HTTP code.
    modname='agrisense_core_'+name+'_'+key+'_'+entry['artifact_sha256'][:12]
    spec=importlib.util.spec_from_file_location(modname,p)
    if spec is None or spec.loader is None:raise CoreComponentError('Cannot load team rule candidate')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    fn=getattr(module,'evaluate',None)
    if not callable(fn):raise CoreComponentError('Team rule plugin requires evaluate(*args, **kwargs)')
    return fn


def active_module(name: str):
    """The loaded module of the *active* version of ``name``.

    Used by callers that need an auxiliary function of the same reviewed, active rule version rather
    than a module-global import — the routing correction in ``api/unified_workflow.py``.
    """
    key,entry=selected(name)
    p=verified(name,entry)
    if entry['type']=='team_builtin_v1':
        _,module,_fn=BUILTIN[name]
        return key,importlib.import_module(module)
    modname='agrisense_core_'+name+'_'+key+'_'+entry['artifact_sha256'][:12]
    spec=importlib.util.spec_from_file_location(modname,p)
    if spec is None or spec.loader is None:
        raise CoreComponentError('Cannot load team rule candidate')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return key,module


def _validate_result(name: str, output):
    from rules.common import Result
    if name in ('rule3','rule4'):
        if not isinstance(output,Result):
            raise CoreComponentError(f'{name} must return the team Result object')
        out=output.to_dict()
        if name=='rule3' and out.get('rule') not in ('3_greenhouse','rule3_greenhouse'):
            raise CoreComponentError('Incorrect Rule 3 identity')
        if name=='rule4' and out.get('rule') not in ('4_irrigation_greenhouse','4_irrigation','rule4_irrigation'):
            raise CoreComponentError('Incorrect Rule 4 identity')
    else:
        if not isinstance(output,dict) or output.get('rule') != ('rule1_soil_analysis' if name=='rule1' else 'rule2_crop_suitability'):
            raise CoreComponentError('Incorrect team rule JSON contract')
        out=output
    if out.get('device_actions_executed') is True or out.get('pump_on') is True:
        raise CoreComponentError('Rule must not execute devices')
    details=out.get('details')
    if isinstance(details,dict) and any(details.get(x) is True for x in ('pump_on','device_actions_executed','automatic_treatment')):
        raise CoreComponentError('Rule claims forbidden actuation')
    if name=='rule4' and isinstance(details,dict) and details.get('pump_on') is not False:
        raise CoreComponentError('Rule 4 cannot enable pump')
    try:json.dumps(out,allow_nan=False,default=str)
    except (TypeError,ValueError) as exc:raise CoreComponentError('Rule output cannot be JSON serialized') from exc
    return output


def invoke(name: str, *args, **kwargs):
    key,entry=selected(name)
    fn=_load_callable(name,key,entry)
    return _validate_result(name,fn(*args,**kwargs))


def _preflight_smoke(name: str, fn):
    from datetime import datetime, timezone
    from rules.rule1_soil_analysis import analyze_soil
    from rules.backend_adapter import _load_profile_data
    from config.settings import BASE_DIR
    now=datetime.now(timezone.utc)
    p=BASE_DIR/'config'/'profiles_dynamic_draft.json'
    if name=='rule1':
        output=fn({'measurements':{'ph':6.2,'ec':1200},'growing_medium':'mineral_soil'},now=now)
    elif name=='rule2':
        output=fn(_load_profile_data(p),environment='open_field',
                  soil_result=analyze_soil({'measurements':{'ph':6.2}},now=now),target_crop='tomato')
    elif name=='rule3':
        output=fn('tomato','vegetative',now,None,None,now=now,profile_file=str(p))
    else:
        output=fn('tomato','vegetative','mineral_soil',None,None,{}, {},
                  method='capacitance_vwc',now=now,profile_file=str(p))
    _validate_result(name,output)
    return output['status'] if isinstance(output,dict) else output.status


def preflight(name:str,key:str):
    _,entry=selected(name,key)
    fn=_load_callable(name,key,entry)
    sample_status=_preflight_smoke(name,fn)
    return {'component':name,'key':key,'status':'technical_preflight_passed',
            'sample_status':sample_status, 'sha256':entry['artifact_sha256'],
            'agronomically_approved':False}


def _commit(reg:dict, operation:str,name:str,key:str, *, authority:dict|None=None):
    bdir=ROOT/'core_component_release_backups';bdir.mkdir(exist_ok=True)
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'-'+uuid.uuid4().hex[:7]
    backup=bdir/(stamp+'.json');backup.write_bytes(REGISTRY_PATH.read_bytes())
    tmp=REGISTRY_PATH.with_name(REGISTRY_PATH.name+'.tmp.'+stamp)
    try:
        tmp.write_text(json.dumps(reg,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        os.replace(tmp,REGISTRY_PATH)
    finally:tmp.unlink(missing_ok=True)
    with (ROOT/'CORE_COMPONENT_RELEASE_HISTORY.jsonl').open('a',encoding='utf-8') as f:
        f.write(json.dumps({'timestamp':stamp,'operation':operation,'component':name,
                            'version':key,'backup':str(backup.relative_to(ROOT)),
                            **authority_stamp(authority or {})})+'\n')


def register(name:str,key:str,spec_path:Path, *, actor=None, maintenance=None):
    authority=require_operational(operation='rule.register', target=f'{name}/{key}',
                                  actor=actor, maintenance=maintenance)
    if name not in NAMES or not re.fullmatch(r'[A-Za-z0-9_-]{1,48}',key):
        raise CoreComponentError('Invalid rule/key')
    spec=json.loads(spec_path.read_text(encoding='utf-8'))
    if spec.get('type')!='reviewed_rule_plugin_v1' or spec.get('trusted_code_reviewed') is not True:
        raise CoreComponentError('Only human-reviewed local Python rule plugins are accepted')
    spec=dict(spec)
    if not spec.get('version') or not spec.get('artifact','').startswith(f'components/team_{name}/{key}/'):
        raise CoreComponentError('Missing version or artifact path')
    path=artifact_path(spec['artifact'])
    if not path.is_file():raise CoreComponentError('Plugin artifact not found')
    spec['artifact_sha256']=digest(path)
    verified(name,spec)
    with LOCK:
        reg=read_registry()
        if key in reg['components'][name]:raise CoreComponentError('Version key is immutable and already registered')
        new=copy.deepcopy(reg)
        new['components'][name][key]=spec
        _commit(new,'register',name,key,authority=authority)
    return {'status':'registered_not_active','component':name,'key':key}


def activate(name:str,key:str, *, actor=None, maintenance=None):
    authority=require_operational(operation='rule.activate', target=f'{name}/{key}',
                                  actor=actor, maintenance=maintenance)
    status=preflight(name,key)
    with LOCK:
        old=read_registry()
        if old['active'][name]==key:return {**status,'status':'already_active'}
        if selected(name,key)[1]['artifact_sha256']!=status['sha256']:
            raise CoreComponentError('Candidate changed during preflight')
        new=copy.deepcopy(old)
        new['previous_active'][name]=old['active'][name]
        new['active'][name]=key
        _commit(new,'activate',name,key,authority=authority)
    return {**status,'status':'activated_requires_restart','restart_required':True}


def rollback(name:str, *, actor=None, maintenance=None):
    reg=read_registry()
    if name not in NAMES:raise CoreComponentError('Unknown rule')
    key=reg['previous_active'].get(name)
    authority=require_operational(operation='rule.rollback', target=f'{name}/{key or ""}',
                                  actor=actor, maintenance=maintenance)
    if not key:raise CoreComponentError('No previous core rule version')
    status=preflight(name,key)
    with LOCK:
        newer=read_registry()
        if newer['active'][name]!=reg['active'][name]:raise CoreComponentError('Registry changed concurrently')
        out=copy.deepcopy(newer)
        out['previous_active'][name]=newer['active'][name]
        out['active'][name]=key
        _commit(out,'rollback',name,key,authority=authority)
    return {**status,'status':'rolled_back_requires_restart','restart_required':True}


def remove(name:str,key:str, *, actor=None, maintenance=None):
    authority=require_operational(operation='rule.remove', target=f'{name}/{key}',
                                  actor=actor, maintenance=maintenance)
    # Never delete actual code or an active/previous version. This is a safe
    # deregistration only: dependencies and prior releases are preserved.
    if name not in NAMES:raise CoreComponentError('Unknown rule')
    with LOCK:
        reg=read_registry()
        if key in (reg['active'][name],reg['previous_active'].get(name)):
            raise CoreComponentError('Cannot delete active/rollback dependency; activate a replacement first')
        if key not in reg['components'][name]:raise CoreComponentError('Unknown version')
        new=copy.deepcopy(reg);del new['components'][name][key]
        _commit(new,'deregister',name,key,authority=authority)
    return {'status':'deregistered','files_deleted':False}


def status():
    reg=read_registry()
    return {'active':reg['active'],'previous_active':reg['previous_active'],
            'components':{name:{key:{'version':s['version'],'type':s['type']} for key,s in versions.items()}
                          for name,versions in reg['components'].items()},
            'source':'team_v1.2.4_rules_1_4',
            'note':'Only reviewed replacement code is eligible; all actions require validation.'}


def main(argv=None):
    import argparse
    p=argparse.ArgumentParser(description='Team Rules 1-4 core lifecycle (local only)')
    sub=p.add_subparsers(dest='action',required=True)
    sub.add_parser('status')
    a=sub.add_parser('register');a.add_argument('--component',choices=NAMES,required=True)
    a.add_argument('--key',required=True);a.add_argument('--spec',type=Path,required=True)
    for name in ('preflight','activate'):
        a=sub.add_parser(name);a.add_argument('--component',choices=NAMES,required=True);a.add_argument('--key',required=True)
    for name in ('rollback','remove'):
        a=sub.add_parser(name);a.add_argument('--component',choices=NAMES,required=True)
        if name=='remove':a.add_argument('--key',required=True)
    for name in ('register','activate','rollback','remove'):
        sub._name_parser_map[name].add_argument('--reason',default=None,
            help='declared reason; the CLI is the offline maintenance capability')
    args=p.parse_args(argv)
    def _target():
        if args.action=='rollback':
            return f"{args.component}/{read_registry()['previous_active'].get(args.component) or ''}"
        return f"{args.component}/{getattr(args,'key','') or ''}"
    offline = {'register':'register','activate':'activate','rollback':'rollback','remove':'remove'}
    try:
        if args.action=='status':res=status()
        elif args.action=='preflight':res=preflight(args.component,args.key)
        else:
            with offline_maintenance(operation='rule.'+offline[args.action], target=_target(),
                                     reason=args.reason or '') as grant:
                if args.action=='register':res=register(args.component,args.key,args.spec,maintenance=grant)
                elif args.action=='activate':res=activate(args.component,args.key,maintenance=grant)
                elif args.action=='rollback':res=rollback(args.component,maintenance=grant)
                else:res=remove(args.component,args.key,maintenance=grant)
        print(json.dumps(res,indent=2))
    except (CoreComponentError,ValueError) as exc:
        p.exit(2,'FAILED (no activation): '+str(exc)+'\n')

if __name__=='__main__':main()
