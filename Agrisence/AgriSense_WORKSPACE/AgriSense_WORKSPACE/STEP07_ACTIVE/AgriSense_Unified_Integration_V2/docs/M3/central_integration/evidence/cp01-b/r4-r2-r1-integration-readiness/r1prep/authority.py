"""Measured execution context with explicit, non-cryptographic trust boundary.

No signing key/service exists in Arena for this checkpoint. These records are
correlation and replay controls only. Actual authorization must be supplied by a
trusted, reviewed outer execution boundary after explicit Central approval; a
caller-created dict or locally chosen key is never represented as Central proof.
"""
from __future__ import annotations
import hashlib,json,os,subprocess,time
from pathlib import Path
from .qualification import AttemptContract,git_identity,native_measure,verify_native_identity,verify_attempt_runtime_pins,validate_venv_interpreter,sha256_file
APPLICATION_AUTHORITY_ISSUANCE_ENABLED=False
APPLICATION_DISPATCH_ENABLED=False


def actual_files(root:Path,expected:dict[str,str])->dict[str,str]:
 result={}
 for rel,want in sorted(expected.items()):
  p=root/rel
  if p.is_symlink() or not p.is_file():raise ValueError('protected measured file missing or symlink: '+rel)
  got=sha256_file(p)
  if got!=want:raise ValueError('protected file identity mismatch: '+rel)
  result[rel]=got
 return result

def actual_refs(repo:Path,expected:dict[str,str],remote='origin')->dict[str,str]:
 if not expected:raise ValueError('frozen reference pins required')
 out=subprocess.check_output(['git','-C',str(repo),'ls-remote',remote,*expected],text=True)
 got={row.split('\t',1)[1]:row.split('\t',1)[0] for row in out.splitlines() if '\t' in row}
 if got!=expected:raise ValueError('frozen refs differ from immutable pins')
 return got

def measure(repo:Path,attempt_root:Path,attempt_contract:AttemptContract,protected:dict,frozen:dict,driver:Path,protocol:Path,command_spec:dict)->dict:
 head,tree=git_identity(repo)
 if (head,tree)!=(attempt_contract.candidate_head,attempt_contract.candidate_tree):raise ValueError('attempt candidate differs from observed repository identity')
 if subprocess.check_output(['git','-C',str(repo),'status','--porcelain'],text=True):raise ValueError('candidate checkout must be clean')
 native=verify_native_identity(native_measure(attempt_root,attempt_contract))
 runtime_pins=verify_attempt_runtime_pins(attempt_root,attempt_contract)
 venv_interpreter=validate_venv_interpreter(attempt_root,attempt_contract)
 if not protected.get('root') or not isinstance(protected.get('files'),dict):raise ValueError('protected file set missing')
 protected_observed=actual_files(Path(protected['root']),protected['files'])
 refs=actual_refs(repo,frozen.get('expected',{}),frozen.get('remote','origin'))
 for p in (driver,protocol):
  if not p.is_absolute() or p.is_symlink() or p.resolve(strict=True)!=p or not p.is_file():raise ValueError('command protocol/driver path not canonical regular file')
 if not isinstance(command_spec,dict) or command_spec.get('schema')!='cp01b-r1-command-spec-v1':raise ValueError('reviewed command spec schema missing')
 return {'schema':'cp01b-r1-measured-execution-context-v1','candidate_head':head,'candidate_tree':tree,'protected_files':protected_observed,'frozen_refs':refs,'native_identity_schema':'cp01b-r1-native-logical-map-v1','runtime_native':native,'runtime_native_sha256':hashlib.sha256(json.dumps({'schema':'cp01b-r1-native-logical-map-v1','artifacts':native},sort_keys=True,separators=(',',':')).encode()).hexdigest(),'runtime_pinned_files':runtime_pins,'venv_interpreter':venv_interpreter,'driver_sha256':sha256_file(driver),'protocol_sha256':sha256_file(protocol),'command_spec_sha256':hashlib.sha256(json.dumps(command_spec,sort_keys=True,separators=(',',':')).encode()).hexdigest()}

def correlation_record(context:dict,attempt_id:str,assignment_id:str,nonce:str,commands:list[list[str]])->dict:
 """Build a replay-resistant correlation record; not cryptographic approval."""
 if not all(isinstance(x,str) and x for x in (attempt_id,assignment_id,nonce)):raise ValueError('fresh attempt/assignment/nonce required')
 if not isinstance(commands,list) or not commands or any(not isinstance(c,list) or not c or any(not isinstance(x,str) for x in c) for c in commands):raise ValueError('exact argv allowlist required')
 return {'schema':'cp01b-r1-correlation-only-v1','scope':'CORRELATION_NOT_AUTHORIZATION','attempt_id':attempt_id,'assignment_id':assignment_id,'nonce':nonce,'created_ns':time.time_ns(),'context_sha256':hashlib.sha256(json.dumps(context,sort_keys=True,separators=(',',':')).encode()).hexdigest(),'commands':commands}

def require_trusted_outer_approval(boundary,context:dict,record:dict)->None:
 """Call only an object held by the trusted outer orchestrator; never a local HMAC."""
 if not callable(getattr(boundary,'authorize',None)):raise PermissionError('trusted outer Central-approval boundary is absent')
 if record.get('scope')!='CORRELATION_NOT_AUTHORIZATION':raise PermissionError('correlation data cannot authorize execution')
 if not APPLICATION_DISPATCH_ENABLED:raise PermissionError('application dispatch is compile-time disabled pending Central source adoption')
 boundary.authorize(context,record)
