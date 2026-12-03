"""Static ELF architecture/SONAME/NEEDED/RUNPATH validation using host readelf only."""
from __future__ import annotations
import argparse,json,re,shutil,subprocess,os
from pathlib import Path
from .qualification import sha,NATIVE_PATHS

def output(argv):return subprocess.check_output(argv,text=True,stderr=subprocess.STDOUT)
def parse_dynamic(text):
 out={'needed':[],'soname':None,'runpath':[],'rpath':[]}
 for line in text.splitlines():
  m=re.search(r'\(NEEDED\).*Shared library: \[(.*?)\]',line)
  if m:out['needed'].append(m.group(1))
  m=re.search(r'\(SONAME\).*Library soname: \[(.*?)\]',line)
  if m:out['soname']=m.group(1)
  m=re.search(r'\((RUNPATH|RPATH)\).*Library (?:runpath|rpath): \[(.*?)\]',line)
  if m:out[m.group(1).lower()]=m.group(2).split(':')
 return out
def inspect(root:Path)->dict:
 readelf=shutil.which('readelf')
 if not readelf:raise ValueError('host readelf unavailable')
 native={k:root/v for k,v in NATIVE_PATHS.items() if k!='pth'}
 expected_soname={'libssl':'libssl.so.3','libcrypto':'libcrypto.so.3','sqlite':'libsqlite3.so.0','zlib':'libz.so.1','libGL':'libGL.so.1','libGLX':'libGLX.so.0'}
 records={};fail=[]
 for key,p in native.items():
  if p.is_symlink():
   target=p.resolve(strict=True)
   if not target.is_relative_to(root.resolve(strict=True)):fail.append(f'{key}: symlink escapes private runtime')
  hdr=output([readelf,'-h',str(p)])
  if 'Class:                             ELF64' not in hdr or 'Machine:                           Advanced Micro Devices X86-64' not in hdr:fail.append(f'{key}: not ELF64 x86-64')
  dyn=parse_dynamic(output([readelf,'-d',str(p)]))
  if key in expected_soname and dyn['soname']!=expected_soname[key]:fail.append(f'{key}: SONAME mismatch')
  records[key]={'path':str(p),'sha256':sha(p),'soname':dyn['soname'],'needed':dyn['needed'],'runpath':dyn['runpath'],'rpath':dyn['rpath'],'elf64_x86_64':True}
 # Python extension dependency edges and exact private identities.
 ext={
  'ssl': list((root/'runtime/python312/lib/python3.12/lib-dynload').glob('_ssl*.so')),
  'sqlite':list((root/'runtime/python312/lib/python3.12/lib-dynload').glob('_sqlite3*.so')),
  'zlib':list((root/'runtime/python312/lib/python3.12/lib-dynload').glob('zlib*.so')),
 }
 expected={'ssl':{'libssl.so.3','libcrypto.so.3'},'sqlite':{'libsqlite3.so.0'},'zlib':{'libz.so.1'}}
 for name,files in ext.items():
  if len(files)!=1:fail.append(f'{name}: expected exactly one extension module, found {len(files)}');continue
  dyn=parse_dynamic(output([readelf,'-d',str(files[0])]))
  if not expected[name].issubset(set(dyn['needed'])):fail.append(f'{name}: expected native NEEDED entries absent')
  runpaths=dyn['runpath']+dyn['rpath']
  if not runpaths or not any(str((root/'runtime/deps/lib').resolve()) in x or str((root/'runtime/deps/lib64').resolve()) in x for x in runpaths):fail.append(f'{name}: private runtime RUNPATH absent')
  records[name+'_extension']={'path':str(files[0]),'sha256':sha(files[0]),'needed':dyn['needed'],'runpath':runpaths}
 if not {'libGLX.so.0'}.issubset(set(records['libGL']['needed'])):fail.append('GLVND libGL does not depend on libGLX')
 # Assert each required dependency resolves to the exact private file, not system/global.
 for lib,path in [('libssl.so.3','runtime/deps/lib64/libssl.so.3'),('libcrypto.so.3','runtime/deps/lib64/libcrypto.so.3'),('libsqlite3.so.0','runtime/deps/lib/libsqlite3.so.0'),('libz.so.1','runtime/deps/lib/libz.so.1'),('libGLX.so.0','runtime/deps/lib/libGLX.so.0')]:
  p=root/path
  if not p.exists():fail.append('required private dependency missing: '+path)
  elif p.is_symlink() and not p.resolve(strict=True).is_relative_to(root.resolve(strict=True)):fail.append('required dependency symlink escapes runtime: '+path)
 if fail:raise ValueError('; '.join(fail))
 return {'schema':'cp01b-r4-elf-linkage-v1','status':'PASS','architecture':'ELF64 x86-64','sonames_pass':True,'private_dependencies_pass':True,'files':records,'actual_private_dependency_sha256':{k:sha(root/v) for k,v in [('libssl','runtime/deps/lib64/libssl.so.3'),('libcrypto','runtime/deps/lib64/libcrypto.so.3'),('sqlite','runtime/deps/lib/libsqlite3.so.0'),('zlib','runtime/deps/lib/libz.so.1'),('libGLX','runtime/deps/lib/libGLX.so.0')]}}
def main(argv=None):
 p=argparse.ArgumentParser();p.add_argument('--runtime',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args(argv)
 try:
  if a.out.exists() or a.out.is_symlink() or not a.out.parent.is_dir():raise ValueError('new output under existing evidence directory required')
  st=a.out.parent.stat()
  if st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError('linkage evidence directory not private')
  r=inspect(a.runtime.resolve(strict=True));fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
  with os.fdopen(fd,'w') as f:json.dump(r,f,sort_keys=True,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
  print('ELF_LINKAGE_PASS');return 0
 except Exception as e:print(json.dumps({'status':'BLOCKED','error':str(e)}));return 1
if __name__=='__main__':raise SystemExit(main())
