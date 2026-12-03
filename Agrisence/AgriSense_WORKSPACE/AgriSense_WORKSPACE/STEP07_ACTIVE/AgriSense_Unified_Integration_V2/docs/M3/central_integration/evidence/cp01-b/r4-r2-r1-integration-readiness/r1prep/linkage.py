"""Static ELF metadata only; live loader resolution is a separate runtime gate."""
from __future__ import annotations
import re,shutil,subprocess
from pathlib import Path
from .qualification import AttemptContract,NATIVE_PATHS,SONAME_PREFIX,native_measure,verify_native_identity,_walk_private,validate_attempt_contract


def validate_native_identity(identity:object, expected:dict[str,str]|None=None)->dict[str,str]:
 """Consumer-side native identity validation; same key/digest schema as F01."""
 return verify_native_identity(identity,expected)

def _run(readelf:str,*args:str)->str:
 return subprocess.check_output([readelf,*args],text=True,stderr=subprocess.STDOUT)
def _dynamic(text:str)->dict:
 out={'needed':[],'soname':None,'runpath':[],'rpath':[]}
 for line in text.splitlines():
  m=re.search(r'\(NEEDED\).*Shared library: \[(.*?)\]',line)
  if m:out['needed'].append(m.group(1))
  m=re.search(r'\(SONAME\).*Library soname: \[(.*?)\]',line)
  if m:out['soname']=m.group(1)
  m=re.search(r'\((RUNPATH|RPATH)\).*Library (?:runpath|rpath): \[(.*?)\]',line)
  if m:out[m.group(1).lower()]=m.group(2).split(':')
 return out

def inspect(attempt_root:Path, contract:AttemptContract, expected_identity:dict[str,str]|None=None)->dict:
 root=validate_attempt_contract(attempt_root,contract);observed=native_measure(root,contract);validate_native_identity(observed,expected_identity)
 readelf=shutil.which('readelf')
 if not readelf:raise ValueError('host readelf required for static ELF metadata inspection')
 files={};fail=[]
 for key,relative in NATIVE_PATHS.items():
  if key in ('pth','python'):continue
  path,_=_walk_private(root,relative);header=_run(readelf,'-h',str(path));dyn=_dynamic(_run(readelf,'-d',str(path)))
  if 'ELF64' not in header or 'Advanced Micro Devices X86-64' not in header:fail.append(key+': wrong ELF class or machine')
  soname=SONAME_PREFIX.get(key)
  if soname and dyn['soname']!=soname:fail.append(key+': ELF SONAME mismatch')
  files[key]={'sha256':observed[key],'resolved_relative_path':str(path.relative_to(root)),'soname':dyn['soname'],'needed':dyn['needed'],'runpath':dyn['runpath'],'rpath':dyn['rpath']}
 if fail:raise ValueError('; '.join(fail))
 return {'schema':'cp01b-r1-static-linkage-v1','status':'STATIC_ELF_METADATA_PASS','native_identity_schema':'cp01b-r1-native-logical-map-v1','native_identity':observed,'native_identity_sha256':__import__('hashlib').sha256(__import__('json').dumps({'schema':'cp01b-r1-native-logical-map-v1','artifacts':observed},sort_keys=True,separators=(',',':')).encode()).hexdigest(),'files':files,'loader_resolution':'NOT_MEASURED','future_live_loader_evidence_required':True}
