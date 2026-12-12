"""R1A semantic validation. Does not execute backend or accept production exposure."""
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OPENAPI_SHA = '8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8'

class FieldError(ValueError):
    pass

def require(condition, message):
    if not condition:
        raise FieldError(message)

def read(root, path):
    return json.loads((root/path).read_text())

def validate(root=ROOT, matrix=None, screens=None):
    root = Path(root)
    screens = screens or read(root, 'design/screen-contracts.json')
    matrix = matrix or read(root, 'contracts/SCREEN_FIELD_BINDING_MATRIX.json')
    inventory = read(root, 'contracts/endpoint-inventory.json')
    fixture_dir = root/'fixtures/current'
    fixtures = {x['endpoint_id']:x for f in fixture_dir.glob('*.json') if (x:=json.loads(f.read_text())).get('response') is not None}
    endpoint_ids = {x['endpoint_id'] for x in inventory['operations']+inventory['source_only_routes']}
    contracts = set(screens['proposed_future_contracts'])
    require(len(screens['screens'])==40 and len({s['screen_id'] for s in screens['screens']})==40, 'screen coverage not 40')
    expected={(s['screen_id'],k) for s in screens['screens'] for k in s['data_to_ui_mapping']}
    actual=[(r['screen_id'],r['mapping_key']) for r in matrix['bindings']]
    require(len(actual)==len(set(actual)), 'duplicate mapping')
    require(set(actual)==expected, 'missing or extra mapping')
    require(len(contracts)==27, 'proposed contract count changed')
    require(all(not s['production_exposure_approved'] for s in screens['screens']), 'unapproved production exposure screen')
    routes=inventory['operations']+inventory['source_only_routes']
    require(len(routes)==57, 'route count not 57')
    require(inventory['production_exposure_policy']['production_eligible_route_count']==0 and all(x.get('verification',{}).get('ui_exposure_eligible_for_production') is False for x in routes), 'unapproved production exposure route')
    require(hashlib.sha256((root/'contracts/openapi-current.json').read_bytes()).hexdigest()==OPENAPI_SHA,'original OpenAPI changed')
    original=read(root,'fixtures/current/fixture-manifest.json')
    # Historical artifact manifest verifies immutable fixture bytes, including the manifest itself.
    artifact=read(root,'manifests/artifact-manifest.json')
    hashes={a['path']:a['sha256'] for a in artifact['artifacts']}
    files={f.relative_to(root).as_posix() for f in root.rglob('*') if f.is_file() and '__pycache__' not in f.parts and f.name != 'artifact-manifest.json'}
    require(set(hashes)==files, 'current artifact manifest paths mismatch')
    for entry in artifact['artifacts']:
        file=root/entry['path']
        require(file.stat().st_size==entry['bytes'] and hashlib.sha256(file.read_bytes()).hexdigest()==entry['sha256'], 'current artifact manifest hash mismatch: '+entry['path'])
    for f in fixture_dir.glob('*.json'):
        rel=f.relative_to(root).as_posix()
        require(rel in hashes and hashlib.sha256(f.read_bytes()).hexdigest()==hashes[rel], 'original fixture changed: '+rel)
    for r in matrix['bindings']:
        cat=r['source_kind']
        require(cat in {'CURRENT_OBSERVED','CURRENT_SOURCE_DERIVED','PRESENTATION_DERIVED','LOCAL_UI_STATE_PROPOSED','FUTURE_PROPOSED','UNRESOLVED_FAIL_CLOSED'},'unknown category')
        if cat=='CURRENT_OBSERVED':
            eid=r['endpoint_id'];require(eid in endpoint_ids and eid in fixtures,'unknown current endpoint or missing fixture')
            pointer=r['response_json_pointer'];require(isinstance(pointer,str) and (pointer == "" or pointer.startswith("/")),'nonexistent observed JSON pointer')
            obj=fixtures[eid]['response']
            try:
                for seg in pointer.split("/")[1:]:
                    obj=obj[int(seg)] if isinstance(obj,list) else obj[seg.replace('~1','/').replace('~0','~')]
            except (KeyError,IndexError,TypeError,ValueError):
                raise FieldError('nonexistent observed JSON pointer') from None
            require(r.get('evidence') and r.get('source_provenance'),'observed evidence missing')
        elif cat=='CURRENT_SOURCE_DERIVED':
            require(r.get('endpoint_id') in endpoint_ids and r.get('source_provenance',{}).get('git_blob_sha1') and r.get('response_json_pointer'),'source-derived provenance missing')
        elif cat=='PRESENTATION_DERIVED':
            require(bool(r.get('input_mappings')) and bool(r.get('transformation')) and bool(r.get('missing_input')),'undocumented derived alias')
            require(r.get('response_json_pointer') is None,'presentation alias mislabeled as wire')
        elif cat=='LOCAL_UI_STATE_PROPOSED':
            require(r.get('endpoint_id') is None and r.get('response_json_pointer') is None,'local preference mislabeled as backend response')
            require(r.get('local_type') and r.get('allowed_values') and 'default_behavior' in r,'incomplete local state')
        elif cat=='FUTURE_PROPOSED':
            require(r.get('status')=='PROPOSED_MOCK_ONLY' and r.get('production_approved') is False and r.get('actual_backend_implementation_claim') is False and r.get('endpoint_id') is None,'proposed field mislabeled as current')
            ids=r.get('proposed_contract_ids',[]);require(ids and set(ids)<=contracts and (r.get('proposed_contract_id') is None or r['proposed_contract_id'] in ids),'unknown proposed contract ID')
            require(r.get('missing_field_handling') and r.get('approval_dependency'),'proposed fail-closed behavior missing')
        else:
            require(r.get('unavailable_ui') and r.get('dependency') and r.get('endpoint_id') is None and r.get('response_json_pointer') is None,'unresolved field presented as available')
    requirements=read(root,'contracts/proposed/FIELD_REQUIREMENTS.json')['fields']
    require(len(requirements)==sum(r['source_kind']=='FUTURE_PROPOSED' for r in matrix['bindings']), 'proposed requirements count mismatch')
    return Counter(r['source_kind'] for r in matrix['bindings'])

if __name__=='__main__':
    print(dict(validate()))
