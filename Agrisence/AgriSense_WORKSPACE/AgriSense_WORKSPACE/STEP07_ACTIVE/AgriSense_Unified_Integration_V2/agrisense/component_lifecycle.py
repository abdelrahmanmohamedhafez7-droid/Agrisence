"""Register, preflight, activate and rollback TRUSTED local rule/guidance versions.

Operates independently of the existing disease-model lifecycle. No activation
can approve agricultural guidance or scientific model accuracy. Command-line
operations only; public HTTP API remains read-only for registry state.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import component_registry as cr
from .adapters import normalize_rule_class


def _load_spec(spec_path: Path) -> dict:
    try:
        data = json.loads(spec_path.read_text(encoding='utf-8-sig'))
    except (ValueError, OSError) as exc:
        raise cr.ComponentError('Invalid spec JSON') from exc
    if not isinstance(data,dict):
        raise cr.ComponentError('Spec must be a JSON object')
    return data


def _valid_key(key: str) -> bool:
    return isinstance(key,str) and bool(re.fullmatch(r'[a-zA-Z0-9_-]{1,48}', key))


def _validate_entry(component: str, key: str, spec: dict, *, registration: bool=False) -> dict:
    if component not in cr.COMPONENTS or not _valid_key(key):
        raise cr.ComponentError('Invalid component/version key')
    if not isinstance(spec,dict) or not isinstance(spec.get('version'),str) or not spec['version'].strip():
        raise cr.ComponentError('Version name required')
    kind = spec.get('type')
    expected = 'guidance_json_v1' if component=='rule5_guidance' else 'rule_plugin_v1'
    if registration and kind != expected:
        raise cr.ComponentError(f'New {component} versions must use type={expected}')
    if kind not in ('builtin_rule_v1','rule_plugin_v1','guidance_json_v1'):
        raise cr.ComponentError('Unknown component type')
    if component == 'rule5_guidance' and kind != 'guidance_json_v1':
        raise cr.ComponentError('Rule 5 accepts only data-only guidance JSON')
    if component != 'rule5_guidance' and kind == 'guidance_json_v1':
        raise cr.ComponentError('Rule plugin cannot use guidance JSON')
    artifact = spec.get('artifact')
    if not isinstance(artifact,str):
        raise cr.ComponentError('Component artifact path required')
    if registration and not artifact.startswith(f'components/{component}/{key}/'):
        raise cr.ComponentError(f'New versions must live under components/{component}/{key}/')
    if kind == 'guidance_json_v1' and not artifact.endswith('.json'):
        raise cr.ComponentError('Guidance artifact must be JSON')
    if kind == 'rule_plugin_v1':
        if not artifact.endswith('.py'):
            raise cr.ComponentError('Rule plugin artifact must be Python')
        if spec.get('trusted_code_reviewed') is not True:
            raise cr.ComponentError('Python plugin requires trusted_code_reviewed=true after human source review')
    path = cr.artifact_path(artifact)
    if not path.is_file():
        raise cr.ComponentError('Component artifact does not exist: '+artifact)
    actual = cr.sha256(path)
    if spec.get('artifact_sha256') and spec['artifact_sha256'] != actual:
        raise cr.ComponentError('Component artifact checksum mismatch')
    result = dict(spec)
    result['artifact_sha256'] = actual
    if registration:
        result['release_status'] = 'development_only_unvalidated'
    return result


def _validate_guidance(data: dict, *, required_labels: list[str] | None = None) -> dict:
    if not isinstance(data,dict) or not isinstance(data.get('guidance_version'),str):
        raise cr.ComponentError('Guidance requires guidance_version')
    if data.get('specialist_signoff') is not False:
        raise cr.ComponentError('Local specialist signoff cannot be set by this technical lifecycle')
    if not isinstance(data.get('ref'),dict) or not isinstance(data.get('classes'),dict):
        raise cr.ComponentError('Guidance must provide ref and classes objects')
    if not all(isinstance(data['ref'].get(c),str) and data['ref'][c].strip() for c in ('tomato','cucumber')):
        raise cr.ComponentError('Guidance references required for both crops')
    for name, item in data['classes'].items():
        if not isinstance(name,str) or ':' not in name or not isinstance(item,dict):
            raise cr.ComponentError('Invalid guidance class mapping')
        if item.get('kind') not in ('disease','healthy','pest','deficiency'):
            raise cr.ComponentError(f'Invalid guidance kind: {name}')
        if item.get('reviewed') is not False or item.get('provisional_only') is not True:
            raise cr.ComponentError(f'New guidance cannot assert agricultural approval: {name}')
        if not isinstance(item.get('humidity_linked'),bool):
            raise cr.ComponentError(f'Invalid humidity flag: {name}')
        for fld in ('actions','source_urls','verification_checks'):
            xs=item.get(fld)
            if not isinstance(xs,list) or not xs or not all(isinstance(v,str) and v.strip() for v in xs):
                raise cr.ComponentError(f'{name} missing {fld}')
        if not all(url.startswith('https://') for url in item['source_urls']):
            raise cr.ComponentError(f'{name} requires HTTPS reference URLs')
        if not isinstance(item.get('when_to_escalate'),str):
            raise cr.ComponentError(f'{name} requires escalation guidance')
        combined=' '.join(item['actions']).lower()
        banned=('apply pesticide','spray fungicide','turn on pump','turn on fan',
                'apply fertilizer','destroy infected plant','remove entire plant',
                ' mg/',' ml/',' kg/',' g/')
        if any(word in combined for word in banned):
            raise cr.ComponentError(f'{name} contains an unsafe automated/treatment instruction')
    # Default: validate against active disease models. A coordinated release
    # may provide the candidate model class contract instead, so renamed
    # classes and guidance can switch together without requiring old labels.
    if required_labels is None:
        model_path = cr.ROOT/'model_registry.json'
        try:
            models=json.loads(model_path.read_text(encoding='utf-8'))
        except (OSError,ValueError) as exc:
            raise cr.ComponentError('Cannot validate guidance against active model manifest') from exc
        required=[]
        for crop in ('cucumber','tomato'):
            entry=models['models'][crop][models['active'][crop]]
            required += [f'{crop}:{normalize_rule_class(crop,cls)}' for cls in entry['classes']]
    else:
        required=required_labels
        if not isinstance(required,list) or not required or not all(isinstance(x,str) and ':' in x for x in required):
            raise cr.ComponentError('Invalid selected-model class coverage contract')
    missing=sorted(set(required)-set(data['classes']))
    if missing:
        raise cr.ComponentError('Guidance lacks active model classes: '+', '.join(missing))
    return {'mapped_active_classes':len(required),'specialist_approved':False}


def preflight(component: str, key: str, *, required_labels: list[str] | None = None) -> dict:
    _, stored = cr.select_component(component,key)
    entry=_validate_entry(component,key,stored)
    if entry['artifact_sha256'] != stored.get('artifact_sha256'):
        raise cr.ComponentError('Component artifact digest is not pinned')
    if component=='rule5_guidance':
        g=json.loads(cr.verified_artifact(stored).read_text(encoding='utf-8-sig'))
        if g.get('guidance_version') != stored['version']:
            raise cr.ComponentError('Guidance version inconsistent with registry')
        detail=_validate_guidance(g,required_labels=required_labels)
        # Smoke every mapped Rule 5 class without activating the candidate.
        from .rules_bridge import evaluate_disease_prediction  # sets up vendor rule imports
        from .rule5_guidance import disease_guidance
        for mapped_name in g['classes']:
            crop,label=mapped_name.split(':',1)
            good=disease_guidance(crop,label,.98,model_classes=[label],guidance_data=g).to_dict()
            low=disease_guidance(crop,label,.10,model_classes=[label],guidance_data=g).to_dict()
            if (good['status']!='suitable_per_available'
                    or not good['details'].get('actions')
                    or low['details'].get('actions')
                    or low['details'].get('result_type')!='inconclusive'):
                raise cr.ComponentError('Guidance smoke failed for '+mapped_name)
    else:
        cr.verified_artifact(stored)
        if entry['type']=='rule_plugin_v1':
            from .component_runtime import run_rule_plugin
            if component == 'rule5':
                sample={'prediction':{'crop_type':'tomato',
                                     'predicted_class':'Tomato___Early_blight',
                                     'rule_label':'early_blight','confidence':.98,
                                     'status':'classified','model_version':'test'},
                        'stage':'vegetative','setting':'greenhouse'}
                good=run_rule_plugin(5,sample,key=key)
                low=copy.deepcopy(sample)
                low['prediction']['confidence']=0.10
                abstained=run_rule_plugin(5,low,key=key)
                bad=copy.deepcopy(sample)
                bad['prediction']['status']='inconclusive'
                invalid=run_rule_plugin(5,bad,key=key)
                detail={'sample_status':good['status'],
                        'abstention_status':abstained['status'],
                        'invalid_image_status':invalid['status']}
            else:
                detail={'sample_status':run_rule_plugin(int(component[-1]),
                           {'crop_type':'tomato','setting':'greenhouse','stage':'vegetative',
                            'readings':{},'context':{}},key=key)['status']}
        else:
            detail={'builtin_source_integrity':'verified'}
    return {'component':component,'version_key':key,'version':stored['version'],
            'status':'technical_preflight_passed','source_sha256':stored['artifact_sha256'],
            'scientific_approval_checked':False,**detail}


@contextmanager
def _locked_registry():
    lock=cr.REGISTRY_PATH.with_suffix('.lock')
    try:
        fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    except FileExistsError as exc:
        raise cr.ComponentError('Component registry is locked by another operation') from exc
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            f.write(f'pid={os.getpid()}\n')
        yield
    finally:
        lock.unlink(missing_ok=True)


def _commit(updated: dict, operation: str, component: str, key: str) -> None:
    path=cr.REGISTRY_PATH
    root=cr.ROOT
    backup_dir=root/'component_release_backups'
    backup_dir.mkdir(exist_ok=True)
    unique=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'-'+uuid.uuid4().hex[:8]
    old=path.read_bytes()
    backup=backup_dir/(unique+'.json')
    backup.write_bytes(old)
    tmp=path.with_name(path.name+'.tmp.'+unique)
    try:
        tmp.write_text(json.dumps(updated,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)
    record={'timestamp_utc':datetime.now(timezone.utc).isoformat(),
            'operation':operation,'component':component,'version_key':key,
            'new_active':updated['active'][component],
            'backup':str(backup.relative_to(root)),
            'registry_sha256':cr.sha256(path)}
    try:
        with (root/'COMPONENT_RELEASE_HISTORY.jsonl').open('a',encoding='utf-8') as out:
            out.write(json.dumps(record,ensure_ascii=False)+'\n')
    except OSError as exc:
        # Registry is already atomically committed: never incorrectly claim no switch.
        import warnings
        warnings.warn('Component registry COMMITTED, but history append failed: '+str(exc),RuntimeWarning)


def register(component: str, key: str, spec_file: Path) -> dict:
    spec=_validate_entry(component,key,_load_spec(spec_file),registration=True)
    # Technical preflight is required later; mere registration is not activation.
    with _locked_registry():
        data=cr.read_registry()
        if key in data['components'][component]:
            raise cr.ComponentError('Version already registered; immutable entries cannot be overwritten')
        if any(x['version']==spec['version'] for x in data['components'][component].values()):
            raise cr.ComponentError('Public version must be unique within a component')
        updated=copy.deepcopy(data)
        updated['components'][component][key]=spec
        _commit(updated,'register',component,key)
    return {'component':component,'version_key':key,'status':'registered_not_active',
            'release_status':spec['release_status'],'artifact_sha256':spec['artifact_sha256']}


def activate(component: str, key: str) -> dict:
    check=preflight(component,key)
    with _locked_registry():
        data=cr.read_registry()
        if data['active'][component] == key:
            return {**check,'status':'already_active','restart_required':False}
        # Never permit an artifact to be replaced after preflight.
        if data['components'][component][key]['artifact_sha256']!=check['source_sha256']:
            raise cr.ComponentError('Component changed during activation')
        cr.verified_artifact(data['components'][component][key])
        updated=copy.deepcopy(data)
        updated.setdefault('previous_active',{})[component]=data['active'][component]
        updated['active'][component]=key
        _commit(updated,'activate',component,key)
    return {**check,'active_after':key,'status':'activated_development_only',
            'restart_required':True}


def rollback(component: str) -> dict:
    current=cr.read_registry()
    if component not in cr.COMPONENTS:
        raise cr.ComponentError('Unsupported component')
    target=current.get('previous_active',{}).get(component)
    if not target or target==current['active'][component]:
        raise cr.ComponentError('No previous active version to roll back to')
    check=preflight(component,target)
    with _locked_registry():
        data=cr.read_registry()
        if data['active'][component]!=current['active'][component] or data.get('previous_active',{}).get(component)!=target:
            raise cr.ComponentError('Registry changed during rollback; no action')
        cr.verified_artifact(data['components'][component][target])
        updated=copy.deepcopy(data)
        updated['active'][component]=target
        updated['previous_active'][component]=data['active'][component]
        _commit(updated,'rollback',component,target)
    return {**check,'active_after':target,'status':'rolled_back_development_only',
            'restart_required':True}


def status() -> dict:
    data=cr.read_registry()
    return {'active':data['active'], 'previous_active':data.get('previous_active',{}),
            'components':{name:{key:{'version':item['version'],'type':item['type'],
                          'release_status':item.get('release_status','development_only')}
                          for key,item in versions.items()}
                          for name,versions in data['components'].items()},
            'note':'Technical component state only; not an agronomic or model-accuracy approval.'}


def main(argv=None):
    p=argparse.ArgumentParser(description='AgriSense trusted rule/guidance lifecycle (local CLI only)')
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('status')
    reg=sub.add_parser('register')
    reg.add_argument('--component',choices=cr.COMPONENTS,required=True)
    reg.add_argument('--key',required=True)
    reg.add_argument('--spec',type=Path,required=True)
    for action in ('preflight','activate'):
        x=sub.add_parser(action)
        x.add_argument('--component',choices=cr.COMPONENTS,required=True)
        x.add_argument('--key',required=True)
    rb=sub.add_parser('rollback')
    rb.add_argument('--component',choices=cr.COMPONENTS,required=True)
    args=p.parse_args(argv)
    try:
        if args.command=='status':res=status()
        elif args.command=='register':res=register(args.component,args.key,args.spec)
        elif args.command=='preflight':res=preflight(args.component,args.key)
        elif args.command=='activate':res=activate(args.component,args.key)
        else:res=rollback(args.component)
    except Exception as exc:
        p.exit(2,'FAILED (no component switch committed): '+str(exc)+'\n')
    print(json.dumps(res,indent=2,ensure_ascii=False))


if __name__=='__main__':
    main()
