#!/usr/bin/env python3
"""CP07 PATH A: stdlib-only portable integrity/coverage, not F01/target execution."""
import sys
sys.dont_write_bytecode=True
import argparse,copy,hashlib,json,re,shutil,tempfile
from pathlib import Path

def load(root,path):return json.loads((root/path).read_text(encoding='utf-8'))
def require(value,message):
    if not value:raise AssertionError(message)
def verify(root):
    root=Path(root).resolve();out=[]
    def check(id,fn):
        try:observation=fn();status='passed';error=None
        except Exception as e:observation=None;status='failed';error=type(e).__name__+': '+str(e)
        out.append({'test_id':'CP07-'+id,'outcome':status,'actual_observation':observation,'error':error})
    def manifest():
        m=load(root,'PACKAGE_MANIFEST.json');paths=[e['path']for e in m['files']];require(len(paths)==len(set(paths)),'duplicate paths');require(all(not Path(p).is_absolute()and '..'not in Path(p).parts for p in paths),'unsafe path')
        require(not any(p.is_symlink()for p in root.rglob('*')),'unexpected symlink')
        actual={str(p.relative_to(root))for p in root.rglob('*')if p.is_file()};require(set(paths)|{'PACKAGE_MANIFEST.json'}==actual,'missing or unexpected package file');return {'entries':len(paths),'files':len(actual)}
    check('COVERAGE',manifest)
    def hashes():
        for e in load(root,'PACKAGE_MANIFEST.json')['files']:
            raw=(root/e['path']).read_bytes();require(len(raw)==e['bytes']and hashlib.sha256(raw).hexdigest()==e['sha256'],'byte/hash mismatch '+e['path'])
        return 'all listed bytes/size/SHA256 match; manifest authenticates only with external receipt'
    check('HASHES',hashes)
    def jsons():
        files=list(root.rglob('*.json'))
        for p in files:json.loads(p.read_text(encoding='utf-8'))
        return len(files)
    check('JSON',jsons)
    def vectors():
        v=load(root,'vectors/VECTOR_MANIFEST.json')['vectors'];expected=load(root,'provenance/ORIGINAL_VECTOR_IDENTITIES.json')['vectors'];require(v==expected and len(v)==45,'original vector inventory differs')
        for e in v:
            raw=(root/e['raw_file']).read_bytes();require(len(raw)==e['raw_byte_count']and hashlib.sha256(raw).hexdigest()==e['raw_sha256'],'original vector differs '+e['vector_id'])
        require((root/'vectors/invalid/invalid-utf8.wire').read_bytes()==b'\xff','ff must be one byte');return 45
    check('VECTORS',vectors)
    def jcs():
        p='vectors/canonicalization/unicode-key-order-probe.json';expected=load(root,'provenance/ORIGINAL_VECTOR_IDENTITIES.json')['jcs_probe_sha256'];require(hashlib.sha256((root/p).read_bytes()).hexdigest()==expected,'JCS probe differs');return 'exact JCS-only fixture, no RFC8785 execution claim'
    check('JCS-PROBE',jcs)
    def references():
        count=0
        for p in root.rglob('*.md'):
            for link in re.findall(r'\[[^\]]+\]\(([^)]+)\)',p.read_text()):
                link=link.split('#',1)[0]
                if not link or '://'in link or link.startswith('mailto:'):continue
                require((p.parent/link).exists(),'unresolved internal link '+str(p.relative_to(root))+':'+link);count+=1
        return count
    check('REFERENCES',references)
    def chapters():
        text=(root/'AgriSense_Embedded_Team_Implementation_Guide.md').read_text();expected=load(root,'GUIDE_CHAPTERS.json')['chapters'];require(len(expected)==35,'35 chapters required')
        for e in expected:require(f"## {e['number']:02d}. {e['title']}"in text,'missing chapter '+str(e['number']));require((root/e['reference']).exists(),'missing chapter reference')
        require(len(text)>30000,'guide must contain implementation narrative, not only links');return 35
    check('CHAPTERS',chapters)
    def trace():
        rows=load(root,'REQUIREMENTS_TRACEABILITY.json')['requirements'];expected=load(root,'provenance/REQUIRED_HANDOFF_IDS.json')['ids'];require({r['requirement_id']for r in rows}==set(expected),'missing required handoff requirement');source={e['path']for e in load(root,'ACCEPTED_SOURCE_INDEX.json')['sources']}
        for r in rows:require(r['accepted_source']in source,'missing accepted source '+r['requirement_id']);require(1<=r['guide_chapter']<=35 and r['qualification']and r['verification']and r['responsible_project_or_owner'],'incomplete trace row')
        return len(rows)
    check('TRACEABILITY',trace)
    def mapping():
        rows=load(root,'SOURCE_TO_PACKAGE_MAPPING.json')['files']
        for e in rows:
            raw=(root/e['package_path']).read_bytes();require(len(raw)==e['bytes']and hashlib.sha256(raw).hexdigest()==e['sha256'],'mapping mismatch '+e['package_path']);require(bool(e['source_path'])and bool(e['subject']),'mapping missing provenance')
        return len(rows)
    check('SOURCE-MAPPING',mapping)
    def schemas():
        c=load(root,'contracts/CONTRACT_MANIFEST.json')
        for e in c['schemas']:require(hashlib.sha256((root/e['package_path']).read_bytes()).hexdigest()==e['sha256'],'schema pin mismatch')
        require(len(c['schemas'])==3 and len(c['source_pins'])==22,'source/schema inventory');return '3 exact schema bytes and 22 source-reference metadata; not schema/parser execution'
    check('SCHEMA-METADATA',schemas)
    def returns():
        needed=['TEAM_RETURN_GUIDE.md','TEAM_DELIVERABLE_MATRIX.json','TEAM_RETURN_MANIFEST_TEMPLATE.json','TEAM_BUILD_METADATA_TEMPLATE.json','TEAM_ACCEPTANCE_CHECKLIST.json','OPEN_DECISIONS_REGISTER.json']
        require(all((root/'team_delivery'/p).exists()for p in needed),'missing team template');b=load(root,'team_delivery/TEAM_BUILD_METADATA_TEMPLATE.json');require(b['status']=='NOT_EXECUTED'and b['source_commit']is None and b['compiler_version']is None,'fabricated build result');require(len(load(root,'TEAM_TASK_CHECKLIST.json')['tasks'])==12,'T00–T11 required');return len(needed)
    check('TEAM-RETURNS',returns)
    def gates():
        expected={'SC01_SC04_FINAL_ACCEPTANCE':'PENDING','TTL01_SUPPLEMENTARY_SCOPE':'ACCEPTED','CANONICAL_RUNTIME_QUALIFICATION':'PENDING','FINAL_SHARED_CONTRACT_ISSUANCE':'PENDING','DEVICE_SIDE_ABSOLUTE_EXPIRY_VALIDATION':'MANDATORY','G03_G04_F05':'PENDING','TARGET_BUILD_STATUS':'NOT_EXECUTED','TARGET_CONFORMANCE_STATUS':'NOT_ESTABLISHED','LIVE_INTEROPERABILITY_STATUS':'NOT_ESTABLISHED','PHYSICAL_QUALIFICATION_STATUS':'NOT_ESTABLISHED','firmware_contract_freeze':False,'live_interoperability_accepted':False,'physical_qualified':False,'CP07_ACCEPTED':False,'CP08_AUTHORIZED':False};require(load(root,'QUALIFICATION_GATES.json')==expected,'invalid qualification promotion');return expected
    check('GATES',gates)
    def defaults():
        for p in ['config/main_node.example.json','config/camera_node.example.json']:
            c=load(root,p);require(c['configuration_class']=='TEMPLATE_NOT_CONNECTABLE'and c['broker_endpoint'].startswith('<')and c['trusted_forwarding_publish_allowed']is False and c['retain']is False,'connectable executable default')
        return 'nonconnectable config placeholders; portable verifier performs no device/network/Git/RFC execution'
    check('DEFAULTS',defaults)
    def classification():
        v=load(root,'PACKAGE_VERSION.json');d=load(root,'provenance/BUNDLE_DESCRIPTOR.json');kind=v['package_class'];require(kind in ['COMPLETE','DEGRADED_PATH_A_ONLY'],'unknown package class');complete=kind=='COMPLETE'
        require(d['package_class']==kind and v['bundle_included']==complete and d['included']==complete and v['historical_object_recovery_available']==complete,'classification inconsistency')
        expected='AgriSense_Embedded_Handoff_v0.1.0'+(''if complete else '_DEGRADED_PATH_A_ONLY')
        require(v['name']==expected,'release identity/class mismatch');require((root/'provenance/CP06_required_provenance.bundle').exists()==complete,'bundle/class mismatch');return kind
    check('PACKAGE-CLASS',classification)
    def presence():
        kind=load(root,'PACKAGE_VERSION.json')['package_class']
        if kind=='COMPLETE':require((root/'provenance/CP06_required_provenance.bundle').is_file(),'complete bundle missing')
        else:require(kind=='DEGRADED_PATH_A_ONLY' and not(root/'provenance/CP06_required_provenance.bundle').exists(),'invalid degraded bundle presence')
        return kind
    check('BUNDLE-PRESENCE',presence)
    def descriptor():
        d=load(root,'provenance/BUNDLE_DESCRIPTOR.json');require(d['bytes']==799709 and d['sha256']=='82129bd14a2b2d5620faef1005aebda1d165908e49f4990bb4a6825c9c4da9a2','bundle identity metadata mismatch')
        require(d['base_prerequisite']=='ad0ee98dfd76346f7e0e341b0558d8a023cf08d3' and d['required_objects']==['02b357f066d7eaf0fe49b4f5da11033a8f035391','76012aebc853ca05cfb214b81419173082c93cff'] and d['export_tip']==d['required_objects'][1] and d['bundle_path']=='provenance/CP06_required_provenance.bundle','bundle prerequisite/path/object mismatch');return 'exact expected identity and prerequisite'
    check('BUNDLE-DESCRIPTOR',descriptor)
    def bundle_hash():
        if load(root,'PACKAGE_VERSION.json')['package_class']=='DEGRADED_PATH_A_ONLY':return 'Explicit degraded PATH A-only: no historical recovery claim'
        raw=(root/'provenance/CP06_required_provenance.bundle').read_bytes();require(len(raw)==799709 and hashlib.sha256(raw).hexdigest()=='82129bd14a2b2d5620faef1005aebda1d165908e49f4990bb4a6825c9c4da9a2','decoded bundle identity mismatch');return '799709 exact bytes; not Git execution'
    check('BUNDLE-IDENTITY',bundle_hash)
    return {'checkpoint':'P4_CP07_R2_DURABLE_HANDOFF_CLOSURE','qualification':'PATH A integrity and guide coverage only, not CP06 91 checks or physical conformance','unique_check_ids':len(out),'executed':len(out),'passed':sum(c['outcome']=='passed'for c in out),'failed':sum(c['outcome']=='failed'for c in out),'blocked':0,'skipped':0,'checks':out}

def controls(root):
    def change_json(p,fn):
        j=json.loads(p.read_text());fn(j);p.write_text(json.dumps(j,indent=2)+'\n')
    cases=[('missing_file','CP07-COVERAGE',lambda r:(r/'START_HERE.md').unlink()),('changed_payload','CP07-HASHES',lambda r:(r/'START_HERE.md').write_bytes(b'changed payload\n')),('bad_manifest_hash','CP07-HASHES',lambda r:change_json(r/'PACKAGE_MANIFEST.json',lambda j:j['files'][0].update(sha256='0'*64))),('altered_vector','CP07-VECTORS',lambda r:(r/'vectors/invalid/invalid-utf8.wire').write_bytes(b'\xef\xbf\xbd')),('invalid_json','CP07-JSON',lambda r:(r/'PACKAGE_VERSION.json').write_text('{ invalid')),('unresolved_reference','CP07-REFERENCES',lambda r:(r/'START_HERE.md').write_text('[broken](nonexistent.md)\n')),('missing_requirement','CP07-TRACEABILITY',lambda r:change_json(r/'REQUIREMENTS_TRACEABILITY.json',lambda j:j['requirements'].pop())),('qualification_promotion','CP07-GATES',lambda r:change_json(r/'QUALIFICATION_GATES.json',lambda j:j.update(physical_qualified=True)))]
    cases.extend([
        ('missing_bundle','CP07-BUNDLE-PRESENCE',lambda r:(r/'provenance/CP06_required_provenance.bundle').unlink()),
        ('corrupted_bundle','CP07-BUNDLE-IDENTITY',lambda r:(r/'provenance/CP06_required_provenance.bundle').write_bytes(b'X'+(r/'provenance/CP06_required_provenance.bundle').read_bytes()[1:])),
        ('incorrect_bundle_metadata','CP07-BUNDLE-DESCRIPTOR',lambda r:change_json(r/'provenance/BUNDLE_DESCRIPTOR.json',lambda j:j.update(bytes=1))),
        ('complete_mislabeled_degraded','CP07-PACKAGE-CLASS',lambda r:change_json(r/'PACKAGE_VERSION.json',lambda j:j.update(package_class='DEGRADED_PATH_A_ONLY'))),
        ('degraded_mislabeled_complete','CP07-PACKAGE-CLASS',lambda r:change_json(r/'PACKAGE_VERSION.json',lambda j:j.update(package_class='COMPLETE')))])
    out=[]
    for id,target,mutate in cases:
        with tempfile.TemporaryDirectory(prefix='cp07-negative-')as td:
            r=Path(td)/'package';shutil.copytree(root,r)
            if id=='degraded_mislabeled_complete':
                (r/'provenance/CP06_required_provenance.bundle').unlink()
                change_json(r/'PACKAGE_VERSION.json',lambda j:j.update(package_class='DEGRADED_PATH_A_ONLY',name='AgriSense_Embedded_Handoff_v0.1.0_DEGRADED_PATH_A_ONLY',bundle_included=False,historical_object_recovery_available=False))
                change_json(r/'provenance/BUNDLE_DESCRIPTOR.json',lambda j:j.update(package_class='DEGRADED_PATH_A_ONLY',included=False))
                change_json(r/'SOURCE_TO_PACKAGE_MAPPING.json',lambda j:j.update(files=[e for e in j['files']if e['package_path']!='provenance/CP06_required_provenance.bundle']))
                entries=[]
                for f in sorted(r.rglob('*')):
                    if f.is_file()and f.name!='PACKAGE_MANIFEST.json':
                        raw=f.read_bytes();entries.append({'path':str(f.relative_to(r)),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
                change_json(r/'PACKAGE_MANIFEST.json',lambda j:j.update(files=entries))
            baseline=verify(r);require(baseline['failed']==0,'invalid baseline for '+id);mutate(r);result=verify(r);finding=next(c for c in result['checks']if c['test_id']==target);require(finding['outcome']=='failed','mutation survived intended check '+id);out.append({'test_id':'CP07-MUTATION-'+id,'outcome':'passed','target_check':target,'observed_target_failure':finding['error']})
    return {'qualification':'13 isolated causal package controls (8 preserved plus 5 R2); transport controls reported separately','executed':len(out),'passed':len(out),'failed':0,'checks':out}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument('--results',type=Path);p.add_argument('--negative-controls',action='store_true');a=p.parse_args();r=controls(a.root)if a.negative_controls else verify(a.root);text=json.dumps(r,indent=2)+'\n'
    if a.results:a.results.write_text(text)
    print(text,end='');sys.exit(1 if r['failed']else 0)
