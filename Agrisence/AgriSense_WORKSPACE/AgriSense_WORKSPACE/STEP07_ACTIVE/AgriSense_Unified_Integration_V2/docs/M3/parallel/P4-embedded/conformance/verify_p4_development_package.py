#!/usr/bin/env python3
"""Safe, finite CP06 development verifier. Never starts external or target services."""
import sys
sys.dont_write_bytecode=True
import argparse,hashlib,importlib.util,json,subprocess
from pathlib import Path
P=Path(__file__).resolve().parents[1]
ENTRY='ace3699447c407981b04b54a3f88ece5f962dd09'
ALLOWED={'README.md','STATUS.md','STATUS.json','RECOVERY.md','CHANGELOG.md','CENTRAL_REVIEW_PACKET.md','HANDOFF_MANIFEST.json'}
def verify():
    s=importlib.util.spec_from_file_location('cp06_suite',P/'conformance/integration_reference/suite.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
    r=m.run();checks=r['checks'];bridge=sys.modules['cp06_bridge']
    # Package reads remain meaningful if Git prerequisite is absent.
    relative=Path('Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P4-embedded')
    root=P.parents[len(relative.parts)-1]
    def git(*args):return bridge.checked_git(root,*args)
    def check(id,fn):
        try:observation=fn();status='passed';error=None
        except bridge.PrerequisiteUnavailable as e:observation=None;status='blocked';error=type(e).__name__+': '+str(e)
        except Exception as e:observation=None;status='failed';error=type(e).__name__+': '+str(e)
        checks.append({'test_id':'PACKAGE-'+id,'verification_layer':'L1_SOURCE_AND_PACKAGE_INTEGRITY','outcome':status,'actual_observation':observation,'error':error})
    def require(x):
        if not x:raise AssertionError('required invariant failed')
    def manifest():
        v=json.loads((P/'HANDOFF_MANIFEST.json').read_text());seen=set()
        for e in v['files']:
            require(e['path']not in seen);seen.add(e['path']);raw=(root/e['path']).read_bytes();require(len(raw)==e['bytes']and hashlib.sha256(raw).hexdigest()==e['sha256'])
        actual={str(f.relative_to(root))for f in P.rglob('*')if f.is_file()and '__pycache__'not in f.parts and f.name!='HANDOFF_MANIFEST.json'}
        require(seen==actual);return {'entries':len(seen),'self_hash_excluded':True}
    check('MANIFEST',manifest)
    def jsons():
        paths=list(P.rglob('*.json'))
        for p in paths:json.loads(p.read_text())
        return {'parsed':len(paths)}
    check('JSON',jsons)
    def pins():
        manifest=json.loads((P/'CONTRACT_MANIFEST.json').read_text());source=manifest['source_pins']+manifest['schemas']
        for e in source:
            subject=e.get('subject',e.get('source_subject'));raw=git('show',subject+':'+e['path']);require(hashlib.sha256(raw).hexdigest()==e['sha256']);require(git('rev-parse',subject+':'+e['path']).decode().strip()==e['blob'])
        return {'verified_source_pins':len(source)}
    check('SOURCE-PINS',pins)
    def preserved():
        prefix=str(P.relative_to(root));count=0
        for path in git('ls-tree','-r','--name-only',ENTRY,'--',prefix).decode().splitlines():
            if str(Path(path).relative_to(prefix))in ALLOWED:continue
            require((root/path).read_bytes()==git('show',ENTRY+':'+path));count+=1
        return {'immutable_entry_files':count,'entry':ENTRY}
    check('HISTORY',preserved)
    def r1_evidence():
        prefix=str(P.relative_to(root));paths=git('ls-tree','-r','--name-only','02b357f066d7eaf0fe49b4f5da11033a8f035391','--',prefix+'/evidence').decode().splitlines()
        r1=[p for p in paths if Path(p).name.startswith('CP06_')]
        for p in r1:require((root/p).read_bytes()==git('show','02b357f066d7eaf0fe49b4f5da11033a8f035391:'+p))
        r2_paths=git('ls-tree','-r','--name-only','76012aebc853ca05cfb214b81419173082c93cff','--',prefix+'/evidence').decode().splitlines()
        r2=[p for p in r2_paths if Path(p).name.startswith('CP06_R2_')]
        for p in r2:require((root/p).read_bytes()==git('show','76012aebc853ca05cfb214b81419173082c93cff:'+p))
        return {'original_R1_CP06_evidence_preserved':len(r1),'original_R2_CP06_evidence_preserved':len(r2),'R1_accepted':False,'R2_accepted':False}
    check('R1-EVIDENCE',r1_evidence)
    def portable():
        v=json.loads((P/'vectors/VECTOR_MANIFEST.json').read_text());kit=json.loads((P/'conformance/CP06_PORTABLE_VECTOR_INDEX.json').read_text());require(len(kit['originals'])==len(v['vectors'])==45)
        for original,index in zip(v['vectors'],kit['originals']):
            require(all(index[k]==val for k,val in original.items()));raw=(P/original['raw_file']).read_bytes();require(len(raw)==index['actual_wire_byte_count']and hashlib.sha256(raw).hexdigest()==index['actual_wire_sha256'])
            if original.get('canonical_content_file'):require((P/original['canonical_content_file']).read_bytes().hex()==index['canonical_content_hex'])
        require(kit['canonicalization_only_probes']==v['canonicalization_only_probes']);require((P/'vectors/invalid/invalid-utf8.wire').read_bytes()==b'\xff');return {'original_vectors':45,'binary_ff':'ff','jcs_probe':'separate'}
    check('PORTABLE-KIT',portable)
    def matrix():
        data=json.loads((P/'conformance/CP06_CONFORMANCE_MASTER_MATRIX.json').read_text());fields={'test_id','requirement','responsible_team','verification_layer','applicable_firmware_project','source_or_design_reference','input_fixture','preconditions','execution_method','expected_observation','actual_observation','status','evidence_required','qualification','blocked_dependency'}
        require(len({e['test_id']for e in data['rows']})==len(data['rows']))
        for e in data['rows']:require(fields<=e.keys());require(e['verification_layer']in data['layers'])
        gates=json.loads((P/'architecture/HARDWARE_AND_FIRMWARE_GATE_REGISTER.json').read_text())['plan_gates'];require({e['gate_id']for e in gates}=={e['test_id'][5:]for e in data['rows']if e['test_id'].startswith('GATE-')});return {'rows':len(data['rows']),'layers':len(data['layers']),'plan_gates':len(gates)}
    check('MATRIX',matrix)
    def scope():
        changed=git('diff','--name-only',ENTRY).decode().splitlines()+git('ls-files','--others','--exclude-standard').decode().splitlines();require(all(p.startswith(str(P.relative_to(root))+'/')for p in changed));return {'P4_only':True}
    check('SCOPE',scope)
    def whitespace():git('diff','--check',ENTRY);return 'PASS'
    check('WHITESPACE',whitespace)
    def gates():
        data=json.loads((P/'conformance/CP06_FINAL_SHARED_DEPENDENCY_STATUS.json').read_text());require(not any(data[k]for k in ['production_contract_freeze','live_interoperability_accepted','target_qualified','physical_qualified']));d={e['gate_id']:e['current_status']for e in data['dependencies']};require(d['TTL-01']=='ACCEPTED_SUPPLEMENTARY_ONLY');require(all(d[id]=='PENDING'for id in ['SC01','SC02','SC03','SC04','G03','G04','F05','FINAL_SHARED_SOURCE','CANONICAL_RUNTIME']));return d
    check('GATES',gates)
    assert len({c['test_id']for c in checks})==len(checks)
    r.update(selection='unified',unique_check_ids=len(checks),executed=sum(c['outcome']!='blocked'for c in checks),passed=sum(c['outcome']=='passed'for c in checks),failed=sum(c['outcome']=='failed'for c in checks),blocked=sum(c['outcome']=='blocked'for c in checks),historical_campaigns='REUSED_NOT_RERUN',optional_prior_campaigns='NOT_REQUESTED_NOT_EXECUTED',target_execution='NOT_EXECUTED_BLOCKED',external_execution='NOT_EXECUTED_PENDING',physical_execution='NOT_ESTABLISHED')
    return r
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--results',type=Path);args=p.parse_args();r=verify();text=json.dumps(r,indent=2)+'\n'
    if args.results:args.results.write_text(text)
    print(text,end='');sys.exit(1 if r['failed']else 2 if r['blocked']else 0)
