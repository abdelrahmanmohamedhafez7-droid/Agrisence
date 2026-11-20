"""Staged, fail-closed multi-component release for AgriSense (trusted local CLI).

All candidates must FIRST be registered with existing version registries. The
release plan only selects immutable version keys; it cannot upload/execute code.
Never run activation while the API server is live: different registry files
cannot be switched as a single filesystem operation. A restart is mandatory.
Crash recovery is explicit and restores exact pre-release registry bytes.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock

from agrisense import component_registry as guidance_registry
from agrisense import component_lifecycle as guidance_lifecycle
from agrisense import model_lifecycle
from agrisense import registry as disease_registry
from agrisense.adapters import normalize_rule_class
from services import core_component_registry as core
from services.workflow_graph import load_graph, validate_graph

ROOT = Path(__file__).resolve().parents[1]
TRANSACTIONS_DIR = ROOT / 'unified_release_transactions'
LOCK = RLock()
COMPONENTS = ('rule1', 'rule2', 'rule3', 'rule4', 'rule5', 'rule5_guidance',
              'cucumber_disease_model', 'tomato_disease_model')
PLAN_SCHEMA = '1.0'

class UnifiedReleaseError(ValueError):
    pass


def _paths():
    return {'core':core.REGISTRY_PATH, 'guidance':guidance_registry.REGISTRY_PATH,
            'disease':disease_registry.REGISTRY_PATH}


def _hash(data:bytes):
    return hashlib.sha256(data).hexdigest()


def _load_plan(path:Path):
    try:plan=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError) as exc:raise UnifiedReleaseError('Invalid release plan JSON') from exc
    if not isinstance(plan,dict) or set(plan)!= {'schema_version','activate'} or plan['schema_version']!=PLAN_SCHEMA:
        raise UnifiedReleaseError('Release plan must contain only schema_version=1.0 and activate')
    updates=plan['activate']
    if not isinstance(updates,dict) or not updates:
        raise UnifiedReleaseError('Release plan must select at least one component')
    if set(updates)-set(COMPONENTS):raise UnifiedReleaseError('Unknown component in release plan')
    if not all(isinstance(v,str) and re.fullmatch('[a-zA-Z0-9_-]{1,48}',v) for v in updates.values()):
        raise UnifiedReleaseError('Invalid version key')
    return updates


def _read_configs():
    out={}
    for k,p in _paths().items():
        try:out[k]=json.loads(p.read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc:raise UnifiedReleaseError('Cannot read registry: '+k) from exc
    return out


def _target_active(configs,updates):
    active={**configs['core']['active'],
            'rule5':configs['guidance']['active']['rule5'],
            'rule5_guidance':configs['guidance']['active']['rule5_guidance'],
            'cucumber_disease_model':configs['disease']['active']['cucumber'],
            'tomato_disease_model':configs['disease']['active']['tomato']}
    return {**active,**updates},active


def _validate_candidate(configs,updates,*,smoke=True):
    target,current=_target_active(configs,updates)
    for comp,key in target.items():
        if comp.startswith('rule') and comp[-1:].isdigit() and comp in core.NAMES:
            versions=configs['core']['components'][comp]
        elif comp in ('rule5','rule5_guidance'):
            versions=configs['guidance']['components'][comp]
        else:
            crop=comp.split('_')[0]
            versions=configs['disease']['models'][crop]
        if key not in versions:raise UnifiedReleaseError(f'Unregistered version: {comp}/{key}')
    graph=load_graph()
    validate_graph(graph)
    # Climate pipelines remain owned by the team CropModelRouter; guard the
    # two enabled V1 crops and their profile dependencies without activating
    # or reimplementing either climate model.
    from services.profile_service import ProfileService
    from models.crop_model_router import CropModelRouter
    climate=CropModelRouter()._registry['crops']
    profiles={entry['id']:entry for entry in ProfileService().list_crops()}
    for crop in ('tomato','cucumber'):
        if not climate.get(crop,{}).get('enabled',False) or not profiles.get(crop,{}).get('enabled',False):
            raise UnifiedReleaseError('Active workflow crop missing enabled climate/profile: '+crop)
        if not isinstance(climate[crop].get('pipeline'),str) or ':' not in climate[crop]['pipeline']:
            raise UnifiedReleaseError('Invalid climate pipeline contract: '+crop)
    # Verify content pinning even when the existing component is not switching.
    for name in core.NAMES:
        core.verified(name,configs['core']['components'][name][target[name]])
    for name in ('rule5','rule5_guidance'):
        guidance_registry.verified_artifact(configs['guidance']['components'][name][target[name]])
    gentry=configs['guidance']['components']['rule5_guidance'][target['rule5_guidance']]
    gpath=guidance_registry.verified_artifact(gentry)
    guidance=json.loads(gpath.read_text(encoding='utf-8-sig'))
    if guidance.get('guidance_version')!=gentry['version']:
        raise UnifiedReleaseError('Guidance version does not match selected registry version')
    if guidance.get('specialist_signoff') is not False:
        raise UnifiedReleaseError('Technical release cannot grant agronomic signoff')
    # A multi-component candidate must never activate an image model whose class
    # list cannot be mapped into the concurrently selected Rule 5 guidance.
    missing=[]
    target_labels=[]
    for crop in ('cucumber','tomato'):
        entry=configs['disease']['models'][crop][target[f'{crop}_disease_model']]
        if not isinstance(entry.get('classes'),list) or not entry['classes']:
            raise UnifiedReleaseError(f'Missing ordered class list for {crop}')
        for label in entry['classes']:
            name=f'{crop}:{normalize_rule_class(crop,label)}'
            target_labels.append(name)
            if name not in guidance.get('classes',{}):missing.append(name)
    if missing:
        raise UnifiedReleaseError('Selected disease model classes missing from selected guidance: '+', '.join(sorted(set(missing))))
    from agrisense.component_lifecycle import _validate_guidance
    _validate_guidance(guidance,required_labels=target_labels) # Candidate release class contract.
    if smoke:
        for comp,key in updates.items():
            if current[comp]==key:continue
            if comp in core.NAMES:
                core.preflight(comp,key)
            elif comp in ('rule5','rule5_guidance'):
                guidance_lifecycle.preflight(comp,key,required_labels=target_labels)
            else:
                model_lifecycle.preflight(comp.split('_')[0],key)
    changed={name:{'from':current[name],'to':key} for name,key in updates.items() if current[name]!=key}
    return {'status':'technical_preflight_passed','changed':changed,
            'selected_versions':target,'workflow_plans_validated':len(graph['plans']),'climate_crop_dependencies_checked':2,
            'mapped_classes':sum(len(configs['disease']['models'][c][target[f'{c}_disease_model']]['classes']) for c in ('cucumber','tomato')),
            'hardware_actuation_enabled':False,'scientific_accuracy_checked':False,
            'agronomist_approved':False,'restart_required_if_activated':bool(changed)}


def preflight(plan_path:Path):
    _assert_no_pending()
    return _validate_candidate(_read_configs(),_load_plan(plan_path))


def _pending_path():
    return TRANSACTIONS_DIR/'PENDING.json'


def _assert_no_pending():
    if _pending_path().exists():
        raise UnifiedReleaseError('Pending multi-component release requires explicit recovery before another operation')


def _write_json_atomic(path:Path,data:dict):
    temp=path.with_name('.'+path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        with temp.open('w',encoding='utf-8') as fp:
            json.dump(data,fp,indent=2,ensure_ascii=False)
            fp.write('\n');fp.flush();os.fsync(fp.fileno())
        os.replace(temp,path)
    finally:temp.unlink(missing_ok=True)


def _restore(pending):
    errors=[]
    for name,record in pending['files'].items():
        path=_paths()[name]
        source=TRANSACTIONS_DIR/pending['transaction_id']/f'{name}.json.before'
        if not source.is_file() or _hash(source.read_bytes())!=record['before_sha256']:
            errors.append('Missing/corrupt backup for '+name);continue
        temp=path.with_name('.'+path.name+'.restore.'+uuid.uuid4().hex)
        try:shutil.copyfile(source,temp);os.replace(temp,path)
        except OSError as exc:errors.append(f'Restore {name}: {exc}')
        finally:temp.unlink(missing_ok=True)
    if errors:raise UnifiedReleaseError('Recovery incomplete: '+'; '.join(errors))


def recover(*,confirm:bool=False):
    if not confirm:raise UnifiedReleaseError('Use --confirm-recovery to restore snapshots')
    with LOCK:
        if not _pending_path().exists():
            return {'status':'no_pending_transaction'}
        pending=json.loads(_pending_path().read_text(encoding='utf-8'))
        _restore(pending)
        _pending_path().unlink()
        return {'status':'restored_pre_release_registries','transaction_id':pending['transaction_id'],
                'restart_required':True}


def activate(plan_path:Path,*,confirm:bool=False):
    if not confirm:raise UnifiedReleaseError('Explicit --confirm activation required; stop FastAPI first')
    with LOCK:
        _assert_no_pending()
        updates=_load_plan(plan_path)
        # Complete full preflight BEFORE writing any active selection.
        original=_read_configs()
        checked=_validate_candidate(original,updates)
        if not checked['changed']:
            return {**checked,'status':'already_active'}
        new=copy.deepcopy(original)
        for name,values in checked['changed'].items():
            if name in core.NAMES:
                field='core';component=name
            elif name in ('rule5','rule5_guidance'):
                field='guidance';component=name
            else:
                field='disease';component=name.split('_')[0]
            new[field].setdefault('previous_active',{})[component]=values['from']
            new[field]['active'][component]=values['to']
        changed_files={}
        for name,path in _paths().items():
            if new[name]!=original[name]:changed_files[name]=path
        TRANSACTIONS_DIR.mkdir(parents=True,exist_ok=True)
        txid=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'-'+uuid.uuid4().hex[:8]
        d=TRANSACTIONS_DIR/txid;d.mkdir()
        originals={}
        for name,p in changed_files.items():
            raw=p.read_bytes();originals[name]=raw
            (d/f'{name}.json.before').write_bytes(raw)
        pending={'transaction_id':txid,'files':{name:{'before_sha256':_hash(raw)} for name,raw in originals.items()},
                 'changes':checked['changed'],'state':'committing'}
        _write_json_atomic(_pending_path(),pending)
        try:
            for name,p in changed_files.items():
                if _hash(p.read_bytes())!=_hash(originals[name]):
                    raise UnifiedReleaseError('Registry modified concurrently before commit: '+name)
                _write_json_atomic(p,new[name])
            # Preserve recorded release state and restart requirement.
            (d/'COMMITTED.json').write_text(json.dumps({'transaction_id':txid,'changes':checked['changed'],
                    'status':'committed_requires_restart'},indent=2),encoding='utf-8')
            _pending_path().unlink()
        except Exception as exc:
            try:_restore(pending);_pending_path().unlink()
            except Exception as restore_exc:
                raise UnifiedReleaseError('Commit failed; recovery required before restarting API') from restore_exc
            raise UnifiedReleaseError('Release failed; all registry snapshots restored') from exc
        return {**checked,'status':'activated_requires_restart','transaction_id':txid,'restart_required':True,
                'note':'Stop/restart API required. Not atomic across files while processes run.'}


def status():
    configs=_read_configs()
    active,_=_target_active(configs,{})
    return {'active_versions':active,'pending_recovery':_pending_path().exists(),
            'technical_only':True,'live_actuation_enabled':False,
            'note':'Local CLI release management; API restart required after activation.'}


def rollback_committed(transaction_id:str,*,confirm:bool=False):
    """Return to the exact previous component *versions*, not old registry bytes.

    New registrations remain recorded. A later activation must not be silently
    overwritten by a stale rollback request.
    """
    if not confirm:raise UnifiedReleaseError('Explicit --confirm rollback required; stop FastAPI first')
    if not re.fullmatch(r'[0-9]{8}T[0-9]{12}Z-[a-f0-9]{8}',transaction_id):
        raise UnifiedReleaseError('Invalid committed transaction ID')
    _assert_no_pending()
    manifest=TRANSACTIONS_DIR/transaction_id/'COMMITTED.json'
    try:record=json.loads(manifest.read_text(encoding='utf-8'))
    except (OSError,ValueError) as exc:raise UnifiedReleaseError('Unknown committed release') from exc
    if record.get('transaction_id')!=transaction_id or not isinstance(record.get('changes'),dict):
        raise UnifiedReleaseError('Invalid committed release record')
    current=status()['active_versions']
    if any(current.get(name)!=item.get('to') for name,item in record['changes'].items()):
        raise UnifiedReleaseError('A component changed after this release; stale rollback blocked')
    updates={name:item['from'] for name,item in record['changes'].items()}
    rollback_plan=manifest.parent/'rollback_plan.json'
    try:
        _write_json_atomic(rollback_plan,{'schema_version':'1.0','activate':updates})
        result=activate(rollback_plan,confirm=True)
    finally:rollback_plan.unlink(missing_ok=True)
    return {**result,'status':'rolled_back_requires_restart',
            'rolled_back_transaction':transaction_id}


def main(argv=None):
    p=argparse.ArgumentParser(description='AgriSense unified trusted local release (never public HTTP)')
    sub=p.add_subparsers(dest='command',required=True)
    for cmd in ('preflight','activate'):
        x=sub.add_parser(cmd);x.add_argument('--plan',required=True,type=Path)
        if cmd=='activate':x.add_argument('--confirm',action='store_true')
    x=sub.add_parser('recover');x.add_argument('--confirm-recovery',action='store_true')
    x=sub.add_parser('rollback');x.add_argument('--transaction-id',required=True);x.add_argument('--confirm',action='store_true')
    sub.add_parser('status')
    args=p.parse_args(argv)
    try:
        if args.command=='recover':output=recover(confirm=args.confirm_recovery)
        elif args.command=='rollback':output=rollback_committed(args.transaction_id,confirm=args.confirm)
        elif args.command=='status':output=status()
        elif args.command=='preflight':output=preflight(args.plan)
        else:output=activate(args.plan,confirm=args.confirm)
        print(json.dumps(output,ensure_ascii=False,indent=2))
    except (UnifiedReleaseError,core.CoreComponentError, guidance_registry.ComponentError,
            model_lifecycle.ReleaseError,ValueError) as exc:
        p.exit(2,'FAILED (no new activation confirmed): '+str(exc)+'\n')

if __name__=='__main__':main()
