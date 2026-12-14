#!/usr/bin/env python3
"""P4 development verification. No networking, database or application imports."""
from pathlib import Path
import sys, json, hashlib, subprocess, importlib, importlib.metadata, argparse
import rfc8785
import jsonschema

P=Path(__file__).resolve().parents[1]
def sha(b): return hashlib.sha256(b).hexdigest()
def run():
    checks=[]
    def check(name, action):
        try:
            action();checks.append({'check':name,'outcome':'passed'})
        except Exception as e:
            checks.append({'check':name,'outcome':'failed','error':type(e).__name__+': '+str(e)})
    def require(value, message='assertion failed'):
        if not value: raise AssertionError(message)
    def load(p): return json.loads((P/p).read_text())
    root=Path(subprocess.check_output(['git','-C',str(P),'rev-parse','--show-toplevel'],text=True).strip())
    m=load('CONTRACT_MANIFEST.json');base=m['source_subject']
    # Bootstrap must fail rather than import unpinned/moving code.
    vp=next(p for p in m['source_pins'] if p['path'].endswith('/iot/f01_contracts.py'))
    raw=subprocess.check_output(['git','-C',str(root),'show',base+':'+vp['path']])
    require(sha(raw)==vp['sha256']);require((root/vp['path']).read_bytes()==raw)
    sys.path.insert(0,str((root/vp['path']).parents[1]))
    f=importlib.import_module('iot.f01_contracts')
    require(Path(f.__file__).resolve()==(root/vp['path']).resolve())
    for p in m['source_pins']+m['schemas']:
        def source(p=p):
            b=subprocess.check_output(['git','-C',str(root),'show',base+':'+p['path']])
            require(sha(b)==p['sha256'])
            blob=subprocess.check_output(['git','-C',str(root),'rev-parse',base+':'+p['path']],text=True).strip()
            require(blob==p['blob'])
            if 'package_path' in p:require((P/p['package_path']).read_bytes()==b)
        check('source-pin:'+p['path'],source)
    validators={}
    for v in (1,2,3):
        schema=load(f'schemas/f01/v{v}/message.schema.json')
        check(f'schema-dialect:v{v}',lambda s=schema:jsonschema.Draft202012Validator.check_schema(s))
        validators[f'f01-msg/{v}.0']=jsonschema.Draft202012Validator(schema)
    vm=load('vectors/VECTOR_MANIFEST.json');seen=set();raws=set();messages={};canon={}
    check('vector-manifest-hash',lambda:require(sha((P/m['vectors']['manifest']).read_bytes())==m['vectors']['sha256'] and (P/m['vectors']['manifest']).stat().st_size==m['vectors']['byte_count']))
    check('requirements-exact-copy',lambda:require((P/'conformance/requirements.txt').read_bytes()==subprocess.check_output(['git','-C',str(root),'show',base+':'+next(p['path'] for p in m['source_pins'] if p['path'].endswith('/requirements-contract-tests.txt'))])))
    for v in vm['vectors']:
        def vector(v=v):
            require(v['vector_id'] not in seen,'duplicate vector id');seen.add(v['vector_id'])
            raw=(P/v['raw_file']).read_bytes();raws.add(v['raw_file'])
            require(len(raw)==v['raw_byte_count'] and sha(raw)==v['raw_sha256'],'raw size/hash')
            require(v['source_subject']==base and v['expected_validation_layer']=='F01_STRUCTURE_AND_DIGEST')
            provenance=v['source_reference'];b=subprocess.check_output(['git','-C',str(root),'show',base+':'+provenance['path']]);require(sha(b)==provenance['sha256'])
            require(subprocess.check_output(['git','-C',str(root),'rev-parse',base+':'+provenance['path']],text=True).strip()==provenance['blob'])
            require(v['consumer_applicability']=='STRUCTURAL_ONLY_NO_CONSUMER_ACCEPTANCE')
            try:msg=f.validate_message(raw,expected_deployment=f.Deployment('simulation','lab-sim'),expected_protocol_version=v['protocol_version'])
            except f.ContractRejected as e:
                require(v['expected_outcome']=='reject','unexpected rejection '+str(e))
                require(str(e)==v['expected_rejection_category'],'rejection category differs')
            else:
                require(v['expected_outcome']=='accept','unexpected accept')
                require(msg.kind==v['message_kind']);messages[v['vector_id']]=msg
                validators[v['protocol_version']].validate(json.loads(raw))
            if v['canonical_content_file']:
                # Ordinary json parse is ONLY for already captured raw canonicalization
                # comparison, never used in place of actual strict validator boundary.
                b=rfc8785.dumps(f.parse_strict_json(raw)['content'])
                require((P/v['canonical_content_file']).read_bytes()==b,'canonical bytes')
                require(sha(b)==v['canonical_content_sha256'],'canonical hash');canon[v['vector_id']]=b
                if v['expected_outcome']=='accept':require(msg.content_sha256==sha(b))
        check('wire:'+v['vector_id'],vector)
    check('vector-file-coverage',lambda:require(raws=={str(p.relative_to(P)) for p in (P/'vectors').rglob('*.wire')},'unmanifested wire/missing file'))
    check('canonical-file-coverage',lambda:require({v['canonical_content_file'] for v in vm['vectors'] if v['canonical_content_file']}=={str(p.relative_to(P)) for p in (P/'vectors/canonicalization').glob('*.jcs')}))
    for i,group in enumerate(vm['canonicalization_equivalence_groups']):
        def equivalent(g=group):
            require(len({canon[k] for k in g})==1)
            require(len({(P/next(v['raw_file'] for v in vm['vectors'] if v['vector_id']==k)).read_bytes() for k in g})==len(g),'raw distinctions lost')
        check('canonical-equivalence:'+str(i),equivalent)
    for p in vm['canonicalization_only_probes']:
        def probe(p=p):
            q=load(p);b=rfc8785.dumps(q['input']);require(q['layer']=='JCS_ONLY_NOT_WIRE');require(b.decode()==q['expected_canonical_utf8'] and sha(b)==q['expected_sha256'])
        check('jcs-probe:'+p,probe)
    commands={msg.body.command_id:msg for msg in messages.values() if msg.kind=='command'}
    for i,msg in messages.items():
        if msg.kind in ('ack','result'):
            check('claim-correlation:'+i,lambda msg=msg:f.correlate_command_claims(commands[msg.body.command_id],msg))
    check('operation-claim-correlation',lambda:f.correlate_operation_evidence_with_run(messages['v3-command_pump'],messages['v3-operation_evidence']))
    check('non-v1-command-version',lambda:require(messages['v3-command_pump_stop'].body.operation_version==2))
    check('ten-structural-kinds',lambda:require({x.kind for x in messages.values()}==set(m['structural_kinds']['f01-msg/3.0'])))
    check('no-contract-promotion',lambda:require(m['production_contract_freeze'] is False and m['live_interoperability_accepted'] is False and {'SC01','SC02','SC03','SC04','G03','G04','F05'}<=set(m['pending']) and m['primary_protocol']=='f01-msg/3.0'))
    check('RFC8785-digest-probe',lambda:require(rfc8785.dumps({'z':1,'a':-0.0})==b'{"a":0,"z":1}'))
    return {'package_version':m['package_version'],'source_subject':base,'verification_layer':'SUPPLEMENTARY_HOST_CONTRACT_ENVIRONMENT_NOT_CANONICAL_RUNTIME','runtime':{'executable':sys.executable,'python':sys.version,'validator_import':f.__file__,'dependencies':{n:importlib.metadata.version(n) for n in ['rfc8785','jsonschema','pytest','openapi-spec-validator']}},'executed':len(checks),'passed':sum(c['outcome']=='passed' for c in checks),'failed':sum(c['outcome']=='failed' for c in checks),'skipped':0,'blocked':0,'target_toolchain_qualification':'NOT_QUALIFIED_NOT_EXECUTED','consumer_admission_tested':False,'physical_actuation':False,'checks':checks}
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--results',type=Path);args=parser.parse_args()
    result=run();out=json.dumps(result,indent=2)+'\n'
    if args.results:args.results.write_text(out)
    print(out,end='');sys.exit(1 if result['failed'] else 0)
