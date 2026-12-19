"""Explicit local model-version registration, preflight, activation, and rollback.

No training or scientific model approval is performed by this tool. Active changes
require a technical inference smoke check and an atomic registry update.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from . import registry
from .adapters import normalize_rule_class

#: GC-G06-S01 CP01: operational mutations are authorized through the accepted G01 authority, or
#: through the explicitly isolated offline capability. There is no unguarded mutation path.
from services.g01.operational_authority import (offline_maintenance, require_operational,
                                                stamp)

SUPPORTED_TYPES={
    'cucumber': {'cucumber_hybrid_v1', 'python_plugin_v1'},
    'tomato': {'tomato_efficientnet_b0', 'python_plugin_v1'},
}
ARTIFACT_KEYS=('weights', 'detector', 'class_names', 'implementation')

class ReleaseError(ValueError):
    pass


def _json(path:Path) -> dict:
    obj=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(obj,dict):
        raise ReleaseError('Expected a JSON object')
    return obj


def _sha(path:Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''):
            h.update(chunk)
    return h.hexdigest()


def _validate_entry(crop:str, key:str, entry:dict, *, registration:bool=False) -> dict:
    if crop not in SUPPORTED_TYPES or not key or not key.replace('_','').replace('-','').isalnum():
        raise ReleaseError('Invalid crop/key')
    required=('architecture','version','classes','preprocessing','confidence_unit','weights','adapter_type')
    if any(not entry.get(name) for name in required):
        raise ReleaseError('Missing required model fields: '+', '.join(n for n in required if not entry.get(n)))
    kind=entry['adapter_type']
    if kind not in SUPPORTED_TYPES[crop]:
        raise ReleaseError(f'Unsupported {crop} adapter_type: {kind}')
    if entry['confidence_unit'] not in ('probability','percent'):
        raise ReleaseError('confidence_unit must be probability or percent')
    classes=entry['classes']
    if not isinstance(classes,list) or not classes or len(classes)>100 or not all(isinstance(s,str) and s.strip() for s in classes):
        raise ReleaseError('classes must be an ordered list of 1..100 nonempty strings')
    if len(set(classes))!=len(classes):
        raise ReleaseError('Duplicate class names')
    norm=[normalize_rule_class(crop,c) for c in classes]
    if len(set(norm))!=len(norm) or any(not c for c in norm):
        raise ReleaseError('Rule 5 class labels collide or are empty after normalization')
    if not isinstance(entry['preprocessing'],dict):
        raise ReleaseError('preprocessing must be an object')
    if kind=='python_plugin_v1' and not entry.get('implementation'):
        raise ReleaseError('python_plugin_v1 requires implementation')
    if kind=='tomato_efficientnet_b0' and not entry.get('class_names'):
        raise ReleaseError('tomato_efficientnet_b0 requires class_names JSON')
    if kind=='cucumber_hybrid_v1' and (not entry.get('detector') or not entry.get('implementation')):
        raise ReleaseError('cucumber_hybrid_v1 requires detector and implementation')
    result=dict(entry)
    for name in ARTIFACT_KEYS:
        if name not in result: continue
        rel=result[name]
        if not isinstance(rel,str):raise ReleaseError(name+' must be a path string')
        # Every newly registered model owns immutable artifacts in its own version directory.
        if registration and not rel.replace('\\','/').startswith(f'models/{crop}/{key}/'):
            raise ReleaseError(f'{name} must be under models/{crop}/{key}/')
        path=registry.artifact_path(rel)
        if not path.is_file():raise ReleaseError('Missing artifact: '+rel)
        actual=_sha(path)
        digest_key=name+'_sha256'
        if result.get(digest_key) and result[digest_key]!=actual:
            raise ReleaseError('Checksum mismatch for '+name)
        result[digest_key]=actual
    if 'class_names' in result:
        names=json.loads(registry.artifact_path(result['class_names']).read_text(encoding='utf-8-sig'))
        if names!=classes:raise ReleaseError('class_names.json does not match declared ordered classes')
    # This CLI cannot grant specialist approval or validated diagnostic status.
    if registration:
        result['release_status']='development_only_unvalidated'
    return result


def _atomic_registry_write(data:dict, *, operation:str, crop:str, key:str,
                           authority:dict|None=None):
    path=registry.REGISTRY_PATH
    current=json.loads(path.read_text(encoding='utf-8'))
    expected_current=_sha(path)
    if operation in ('activate','rollback'):
        data.setdefault('previous_active',{})[crop]=current['active'][crop]
        data['active'][crop]=key
    # Save last-known registry before replacing, supporting explicit manual recovery.
    if _sha(path)!=expected_current:
        raise ReleaseError('Concurrent registry modification; no change made')
    bak=path.with_suffix('.json.before_last_release.bak')
    bak.write_text(json.dumps(current,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    temp=path.with_name(path.name+'.tmp.'+str(os.getpid()))
    try:
        temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        os.replace(temp,path)
    finally:
        if temp.exists():temp.unlink()
    # Append audit after commit; never log image pixels or patient data.
    with (registry.ROOT/'MODEL_RELEASE_HISTORY.jsonl').open('a',encoding='utf-8') as f:
        f.write(json.dumps({'timestamp_utc':datetime.now(timezone.utc).isoformat(),
                            'operation':operation,'crop':crop,'version_key':key,
                            'new_active':data['active'][crop], 'registry_sha256':_sha(path),
                            **stamp(authority or {})})+'\n')


def register(crop:str,key:str,spec_file:Path, *, actor=None, maintenance=None) -> dict:
    # Authorized before anything is read: an unauthenticated caller learns nothing about the
    # registry, and cannot reach validation, preflight or the atomic write at all.
    authority=require_operational(operation='model.register', target=f'{crop}/{key}',
                                  actor=actor, maintenance=maintenance)
    data=registry.read_registry()
    if key in data['models'][crop]:
        raise ReleaseError(f'{crop}/{key} already registered; never overwrite versions in place')
    spec=_validate_entry(crop,key,_json(spec_file),registration=True)
    if any(item['version']==spec['version'] for item in data['models'][crop].values()):
        raise ReleaseError('Public model version name must be unique within each crop')
    data['models'][crop][key]=spec
    _atomic_registry_write(data,operation='register',crop=crop,key=key,authority=authority)
    return spec


def preflight(crop:str,key:str,smoke_image:Path|None=None) -> dict:
    data=registry.read_registry()
    if key not in data['models'][crop]:
        raise ReleaseError(f'Unknown version {crop}/{key}')
    entry=_validate_entry(crop,key,data['models'][crop][key])
    # For registered plugins, require a pinned implementation digest even if it was
    # manually added to the registry without using `register`.
    if entry['adapter_type']=='python_plugin_v1' and 'implementation_sha256' not in data['models'][crop][key]:
        raise ReleaseError('Unpinned plugin implementation')
    for name in ARTIFACT_KEYS:
        if name in entry:
            digest=data['models'][crop][key].get(name+'_sha256')
            if digest:
                registry.ensure_artifact(entry[name],digest)
            elif name not in ('class_names','implementation'):
                raise ReleaseError('Missing pinned checksum for '+name)
            # V1 legacy manifest does not hash class_names/source here; it is
            # covered by class-order checks and verify_source_integrity.py.

    # A fast, synthetic technical smoke only; NOT a disease correctness or accuracy test.
    from PIL import Image
    from .adapters import predict
    if smoke_image:
        from .images import read_upload
        image,_=read_upload(smoke_image.read_bytes())
    else:
        image=Image.new('RGB',(1200,1000),(91,142,86))
    result=predict(crop,image,version=key)
    if result['model_registry_key']!=key or result['status'] not in ('classified','inconclusive'):
        raise ReleaseError('Inference smoke returned an unexpected registry key/status')
    return {'crop':crop,'version_key':key,'model_version':entry['version'],
            'status':'technical_smoke_passed','sample_prediction_status':result['status'],
            'scientific_accuracy_checked':False,'release_status':entry.get('release_status','development_only')}


def activate(crop:str,key:str,smoke_image:Path|None=None, *, actor=None, maintenance=None) -> dict:
    authority=require_operational(operation='model.activate', target=f'{crop}/{key}',
                                  actor=actor, maintenance=maintenance)
    outcome=preflight(crop,key,smoke_image)
    data=registry.read_registry()
    _atomic_registry_write(data,operation='activate',crop=crop,key=key,authority=authority)
    return {**outcome,'active_after':key,'restart_required':True,
            'authority':stamp(authority),
            'note':'Development routing only. Stop and restart FastAPI; no scientific sign-off.'}


def rollback(crop:str, *, actor=None, maintenance=None) -> dict:
    """Restore the version that was active before the last activation.

    Rollback is an activation of an immutable version, so it requires exactly the same operational
    authority, and it writes the same history row (``operation='rollback'``). History is append-only:
    the version being replaced stays registered.
    """
    data=registry.read_registry()
    previous=(data.get('previous_active') or {}).get(crop)
    authority=require_operational(operation='model.rollback', target=f'{crop}/{previous or ""}',
                                  actor=actor, maintenance=maintenance)
    if not previous:
        raise ReleaseError(f'No previous model version recorded for {crop}; nothing to roll back to')
    if previous not in data['models'][crop]:
        raise ReleaseError(f'Previous model version {crop}/{previous} is no longer registered')
    outcome=preflight(crop,previous)
    current=registry.read_registry()
    _atomic_registry_write(current,operation='rollback',crop=crop,key=previous,authority=authority)
    return {**outcome,'active_after':previous,'restart_required':True,'authority':stamp(authority),
            'note':'Rollback re-activates an immutable version; history and the replaced version '
                   'are preserved.'}


def status() -> dict:
    data=registry.read_registry()
    return {'active':data['active'],
            'models':{crop:{k:{'model_version':v['version'],'adapter_type':v.get('adapter_type','legacy'),
                                'release_status':v.get('release_status','development_only')}
                             for k,v in data['models'][crop].items()} for crop in SUPPORTED_TYPES}}


def main(argv=None):
    parser=argparse.ArgumentParser(description='AgriSense local model versions; no model is automatically approved')
    sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('status')
    reg=sub.add_parser('register',help='add immutable model entry from a local spec JSON')
    reg.add_argument('--crop',choices=SUPPORTED_TYPES.keys(),required=True)
    reg.add_argument('--key',required=True)
    reg.add_argument('--spec',type=Path,required=True)
    for cmd in ('preflight','activate'):
        sp=sub.add_parser(cmd)
        sp.add_argument('--crop',choices=SUPPORTED_TYPES.keys(),required=True)
        sp.add_argument('--key',required=True)
        sp.add_argument('--smoke-image',type=Path,help='optional local leaf photo for technical smoke')
    rb=sub.add_parser('rollback',help='re-activate the version recorded as previous_active')
    rb.add_argument('--crop',choices=SUPPORTED_TYPES.keys(),required=True)
    for cmd in ('register','activate','rollback'):
        sp=sub._name_parser_map[cmd]
        sp.add_argument('--reason',default=None,
                        help='declared reason; the CLI is the offline maintenance capability')
    args=parser.parse_args(argv)
    try:
        if args.command=='status': result=status()
        elif args.command=='preflight':result=preflight(args.crop,args.key,args.smoke_image)
        elif args.command=='register':
            with offline_maintenance(operation='model.register', target=f'{args.crop}/{args.key}',
                                     reason=args.reason or '') as grant:
                result=register(args.crop,args.key,args.spec,maintenance=grant)
        elif args.command=='activate':
            with offline_maintenance(operation='model.activate', target=f'{args.crop}/{args.key}',
                                     reason=args.reason or '') as grant:
                result=activate(args.crop,args.key,args.smoke_image,maintenance=grant)
        else:
            data=registry.read_registry()
            previous=(data.get('previous_active') or {}).get(args.crop)
            with offline_maintenance(operation='model.rollback',
                                     target=f'{args.crop}/{previous or ""}',
                                     reason=args.reason or '') as grant:
                result=rollback(args.crop,maintenance=grant)
    except Exception as exc:
        parser.exit(2,'FAILED (no activation committed): '+str(exc)+'\n')
    print(json.dumps(result,indent=2,ensure_ascii=False))

if __name__=='__main__':main()
