#!/usr/bin/env python3
"""Strict stdlib decoder for authenticated CP07 provenance transport; no Git execution."""
import argparse,base64,hashlib,json,re,tempfile,shutil
from pathlib import Path
SIZE=799709
SHA='82129bd14a2b2d5620faef1005aebda1d165908e49f4990bb4a6825c9c4da9a2'
BASE='ad0ee98dfd76346f7e0e341b0558d8a023cf08d3'
OBJECTS=['02b357f066d7eaf0fe49b4f5da11033a8f035391','76012aebc853ca05cfb214b81419173082c93cff']
def require(ok,message):
    if not ok:raise ValueError(message)
def decode(transport):
    transport=Path(transport).resolve();m=json.loads((transport/'BUNDLE_TRANSPORT_MANIFEST.json').read_text())
    require(m['format']=='BASE64_CHUNKS_V1' and m['decoded_bytes']==SIZE and m['decoded_sha256']==SHA,'bundle metadata mismatch')
    require(m['base_prerequisite']==BASE and m['required_objects']==OBJECTS and m['export_tip']==OBJECTS[1],'object metadata mismatch')
    names=[e['path']for e in m['chunks']]
    require(names==[f'bundle.part{i:03d}.b64'for i in range(len(names))] and bool(names),'chunk order/inventory mismatch')
    require(not any(p.is_symlink()for p in transport.rglob('*')),'transport symlink')
    require({p.name for p in transport.iterdir()}==set(names)|{'BUNDLE_TRANSPORT_MANIFEST.json'},'missing or unexpected transport chunk')
    encoded=[]
    for e in m['chunks']:
        raw=(transport/e['path']).read_bytes()
        require(len(raw)==e['bytes'] and hashlib.sha256(raw).hexdigest()==e['sha256'],'encoded chunk hash mismatch: '+e['path'])
        require(raw.endswith(b'\n') and all(re.fullmatch(rb'[A-Za-z0-9+/=]{1,76}',line)for line in raw.splitlines()),'invalid Base64 line')
        encoded.append(b''.join(raw.splitlines()))
    data=base64.b64decode(b''.join(encoded),validate=True)
    require(len(data)==SIZE and hashlib.sha256(data).hexdigest()==SHA,'decoded bundle identity mismatch')
    return data

def restore(transport,output):
    transport=Path(transport).resolve();output=Path(output).resolve()
    # Never overwrite source files or an existing destination. No partial output on validation failure.
    require(not output.exists(),'output already exists')
    source=Path(__file__).resolve().parents[2]
    require(source!=output and source not in output.parents,'output must be external to source')
    data=decode(transport);output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('xb')as f:f.write(data)
    return {'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'status':'PASS'}

def controls(transport):
    results=[]
    for name in ['missing_chunk','changed_chunk']:
        with tempfile.TemporaryDirectory(prefix='cp07-r2-transport-control-')as td:
            root=Path(td)/'transport';shutil.copytree(transport,root);decode(root)
            p=root/'bundle.part000.b64'
            if name=='missing_chunk':p.unlink();expected='missing or unexpected transport chunk'
            else:p.write_bytes(b'A'+p.read_bytes()[1:]);expected='encoded chunk hash mismatch'
            try:decode(root)
            except ValueError as e:
                require(expected in str(e),'unrelated failure: '+str(e));results.append({'test_id':'CP07-R2-TRANSPORT-'+name,'outcome':'passed','observed_failure':str(e)})
            else:raise AssertionError('mutation survived '+name)
    return {'executed':len(results),'passed':len(results),'failed':0,'checks':results}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--transport',type=Path,default=Path(__file__).resolve().parents[1]/'provenance_transport');p.add_argument('--output',type=Path);p.add_argument('--negative-controls',action='store_true');a=p.parse_args()
    if a.negative_controls:r=controls(a.transport)
    else:
        if a.output is None:p.error('--output is required')
        r=restore(a.transport,a.output)
    print(json.dumps(r,indent=2))
