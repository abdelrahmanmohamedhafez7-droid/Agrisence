#!/usr/bin/env python3
"""Deterministic team package assembler. Source repository only; output outside source."""
import sys
sys.dont_write_bytecode=True
import argparse,hashlib,json,shutil,zipfile,tempfile
from restore_provenance_bundle import decode, SIZE, SHA, BASE, OBJECTS
from pathlib import Path
P=Path(__file__).resolve().parents[2];H=P/'handoff'
ENTRY='f403a7cc9792388277b1a115dd1da71939e3a851'
def write(root,p,j):
    f=root/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(json.dumps(j,indent=2,ensure_ascii=False)+'\n')
def build(out,archive,bundle=None,degraded=False):
    if degraded and bundle is not None:raise ValueError("degraded mode cannot include bundle")
    data=None if degraded else (bundle.read_bytes()if bundle is not None else decode(H/"provenance_transport"))
    if not degraded and (len(data)!=SIZE or hashlib.sha256(data).hexdigest()!=SHA):raise ValueError("required bundle identity mismatch")
    classification="DEGRADED_PATH_A_ONLY"if degraded else"COMPLETE"
    release="AgriSense_Embedded_Handoff_v0.1.0"+("_DEGRADED_PATH_A_ONLY"if degraded else "")
    out=out.resolve();archive=archive.resolve()
    if P.resolve()in out.parents or out==P.resolve():raise ValueError('generated package must be outside repository source')
    if out.exists()and any(out.iterdir()):raise ValueError('output must be empty')
    out.mkdir(parents=True,exist_ok=True);mapping=[]
    def copy(source,dest,subject):
        raw=source.read_bytes();f=out/dest;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(raw);mapping.append({'source_path':str(source.relative_to(P))if source.is_relative_to(P)else'EXPORTED_REQUIRED_PROVENANCE_BUNDLE','package_path':dest,'subject':subject,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
    rootfiles=['CONTRACT_MANIFEST.json','WIRE_MESSAGE_CONTRACT_REFERENCE.md','TOPIC_IDENTITY_AND_MESSAGE_MATRIX.json','IDENTITY_ENROLLMENT_AND_SESSION_CONTRACT.md','MQTT_TLS_AND_TRANSPORT_PROFILE.md','COMMAND_AND_RECEIPT_CONTRACTS.md','HARDWARE_MEASUREMENT_AND_BINDING_MATRIX.md','FIRMWARE_ARCHITECTURE_AND_SOURCE_LAYOUT.md','AS_BUILT_AND_CALIBRATION_TEMPLATE.md','COMMAND_AND_SAFETY_STATE_MACHINES.md','FUTURE_CAMERA_ALERT_CONTRACTS.md']
    for name in rootfiles:copy(P/name,'contracts/'+name,ENTRY)
    for folder in ['architecture','hardware','safety','camera','indicators','config','schemas','vectors']:
        for f in sorted((P/folder).rglob('*')):
            if not f.is_file()or '__pycache__'in f.parts or 'SCENARIO_MANIFEST'in f.name or 'SOURCE_TRACEABILITY'in f.name or f.name=='ARCHITECTURE_TRACEABILITY.json':continue
            copy(f,str(f.relative_to(P)),ENTRY)
    for f in sorted((P/'conformance').rglob('*')):
        if not f.is_file()or '__pycache__'in f.parts:continue
        rel=f.relative_to(P/'conformance')
        include=f.name.startswith('CP06_')or str(rel).startswith('integration_reference/')or str(rel)in ['actuation_reference/model.py','camera_indicator_reference/model.py']or f.name in ['verify_p4_development_package.py','verify_integrated_embedded_package.py','verify_wire_to_reference_bridge.py','verify_cp06_r3_prerequisite_controls.py','verify_cp06_r2_prerequisite_controls.py','README_CP06.md']
        if include:copy(f,str(f.relative_to(P)),ENTRY)
    for i in range(1,7):copy(P/f'evidence/CP0{i}_INDEPENDENT_CENTRAL_ACCEPTANCE.json',f'provenance/CP0{i}_INDEPENDENT_CENTRAL_ACCEPTANCE.json',ENTRY)
    for f in sorted((P/'evidence').glob('GENERAL_CENTRAL*')):copy(f,'provenance/'+f.name,ENTRY)
    copy(P/'evidence/CP01_R3_JOURNEY_ROUTING_MATRIX.json','provenance/CP01_R3_JOURNEY_ROUTING_MATRIX.json',ENTRY)
    for f in sorted(H.rglob('*')):
        if not f.is_file()or '__pycache__'in f.parts or 'provenance_transport'in f.parts or f.name=='build_team_package.py':continue
        rel=str(f.relative_to(H))
        dest='AgriSense_Embedded_Team_Implementation_Guide.md'if f.name=='AgriSense_Embedded_Team_Implementation_Guide_v0.1.0.md'else rel
        copy(f,dest,'CP07_NEW_DEVELOPMENT_HANDOFF')
    copy(H/'team_delivery/OPEN_DECISIONS_REGISTER.json','OPEN_DECISIONS_REGISTER.json','CP07_NEW_DEVELOPMENT_HANDOFF')
    if not degraded:
        dest='provenance/CP06_required_provenance.bundle';(out/dest).write_bytes(data)
        mapping.append({'source_path':'handoff/provenance_transport/BUNDLE_TRANSPORT_MANIFEST.json','package_path':dest,'subject':'ORIGINAL_LOCAL_R2_ANCESTRY_CLOSURE_SINCE_BASE','bytes':SIZE,'sha256':SHA})
    write(out,'provenance/BUNDLE_DESCRIPTOR.json',{'package_class':classification,'bundle_path':'provenance/CP06_required_provenance.bundle','included':not degraded,'bytes':SIZE,'sha256':SHA,'base_prerequisite':BASE,'required_objects':OBJECTS,'export_tip':OBJECTS[1],'qualification':'Git object recovery requires actual Git and BASE; PATH A hashes alone are not PATH B execution'})
    original=json.loads((P/'vectors/VECTOR_MANIFEST.json').read_text());write(out,'provenance/ORIGINAL_VECTOR_IDENTITIES.json',{'vectors':original['vectors'],'jcs_probe_sha256':hashlib.sha256((P/'vectors/canonicalization/unicode-key-order-probe.json').read_bytes()).hexdigest()})
    trace=json.loads((H/'REQUIREMENTS_TRACEABILITY.json').read_text());write(out,'provenance/REQUIRED_HANDOFF_IDS.json',{'ids':[r['requirement_id']for r in trace['requirements']]})
    write(out,'PACKAGE_VERSION.json',{'name':release,'version':'0.1.0','release_class':'DEVELOPMENT_HANDOFF_CANDIDATE','official_entry':ENTRY,'target_qualified':False,'physical_qualified':False,'bundle_included':not degraded,'package_class':classification,'historical_object_recovery_available':not degraded})
    write(out,'SOURCE_TO_PACKAGE_MAPPING.json',{'files':mapping,'generated_files':{'PACKAGE_MANIFEST.json':'Complete file inventory excluding self; external receipt authenticates it','provenance/BUNDLE_DESCRIPTOR.json':'Exact required bundle identity, BASE prerequisite and package classification','PACKAGE_VERSION.json':'Static CP07 version/qualification metadata','SOURCE_TO_PACKAGE_MAPPING.json':'This mapping, excluding recursive self hash','provenance/REQUIRED_HANDOFF_IDS.json':'CP07 requirement identity list','provenance/ORIGINAL_VECTOR_IDENTITIES.json':'Exact accepted vector metadata and probe hash'}})
    files=[]
    for f in sorted(out.rglob('*')):
        if f.is_file():raw=f.read_bytes();files.append({'path':str(f.relative_to(out)),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
    write(out,'PACKAGE_MANIFEST.json',{'self_hash_excluded':True,'qualification':'PATH A integrity only, not parser/target/physical proof','files':files})
    archive.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=9)as z:
        for f in sorted(out.rglob('*')):
            if f.is_file():
                info=zipfile.ZipInfo(release+'/'+str(f.relative_to(out)),(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16;z.writestr(info,f.read_bytes(),compresslevel=9)
    return {'files':len(files)+1,'manifest_entries':len(files),'archive_bytes':archive.stat().st_size,'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest()}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--zip',type=Path,required=True);p.add_argument('--bundle',type=Path);p.add_argument('--degraded-path-a-only',action='store_true');a=p.parse_args();print(json.dumps(build(a.output,a.zip,a.bundle,a.degraded_path_a_only),indent=2))
