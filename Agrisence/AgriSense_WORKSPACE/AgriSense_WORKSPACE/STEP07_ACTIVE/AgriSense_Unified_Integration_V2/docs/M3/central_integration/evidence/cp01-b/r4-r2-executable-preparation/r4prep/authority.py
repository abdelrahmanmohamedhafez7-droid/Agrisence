"""Fresh authority envelopes with recomputed measurements, HMAC and replay ledger.

Application authority verification is implemented; issuance/dispatch is intentionally
locked off in this preparation revision. Control tokens can authorize synthetic code only.
"""
from __future__ import annotations
import hashlib,hmac,json,os,re,stat,subprocess,time
from pathlib import Path
from .qualification import git_id,sha,NATIVE_PATHS,HEX64
APPLICATION_AUTHORITY_ISSUANCE_ENABLED=False

def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def actual_files(root:Path, items:dict[str,str])->dict[str,str]:
 out={}
 for rel,want in sorted(items.items()):
  p=root/rel
  if p.is_symlink() or not p.is_file():raise ValueError(f'measured file absent/symlink: {rel}')
  got=sha(p)
  if got!=want:raise ValueError(f'measured digest mismatch: {rel}')
  out[rel]=got
 return out
def actual_refs(repo:Path, expected:dict[str,str], remote='origin')->dict[str,str]:
 refs=list(expected)
 out=subprocess.check_output(['git','-C',str(repo),'ls-remote',remote,*refs],text=True)
 got={line.split('\t',1)[1]:line.split('\t',1)[0] for line in out.splitlines() if '\t' in line}
 if got!=expected:raise ValueError('frozen remote refs differ from exact pins')
 return got
def measure(repo:Path, runtime:Path, protected:dict, frozen:dict, driver:Path, protocol:Path, command_spec:dict)->dict:
 head,tree=git_id(repo)
 if subprocess.check_output(['git','-C',str(repo),'status','--porcelain'],text=True):raise ValueError('candidate checkout dirty')
 native={k:sha(runtime/v) for k,v in NATIVE_PATHS.items()}
 if protected.get('root') is None:raise ValueError('protected measurement root missing')
 prot=actual_files(Path(protected['root']),protected['files'])
 refs=actual_refs(repo,frozen)
 return {'candidate_head':head,'candidate_tree':tree,'protected_files':prot,'frozen_refs':refs,'runtime_native':native,'driver_sha256':sha(driver),'protocol_sha256':sha(protocol),'command_spec_sha256':hashlib.sha256(canonical(command_spec)).hexdigest()}
def sign(payload:dict,key_path:Path)->dict:
 s=key_path.stat()
 if key_path.is_symlink() or s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)&0o077:raise ValueError('HMAC key file must be private and owned')
 out=dict(payload);out['hmac_sha256']=hmac.new(key_path.read_bytes(),canonical(payload),hashlib.sha256).hexdigest();return out
def verify(authority:dict,key_path:Path,*,scope:str,measured:dict,now_ns:int|None=None)->None:
 sig=authority.get('hmac_sha256');payload={k:v for k,v in authority.items() if k!='hmac_sha256'}
 if not isinstance(sig,str) or not hmac.compare_digest(sig,hmac.new(key_path.read_bytes(),canonical(payload),hashlib.sha256).hexdigest()):raise ValueError('authority signature invalid')
 if payload.get('schema')!='cp01b-r4-measured-authority-v1' or payload.get('scope')!=scope:raise ValueError('authority schema/scope mismatch')
 if scope not in ('NON_APPLICATION_CONTROL','APPLICATION_STAGE'):raise ValueError('unsupported execution scope')
 if payload.get('measurements')!=measured:raise ValueError('authority measurements do not match independently remeasured records')
 created=payload.get('created_ns'); expiry=payload.get('expires_ns'); now=now_ns or time.time_ns()
 if type(created)is not int or type(expiry)is not int or created>now or expiry<=now:raise ValueError('stale/future authority')
 for k in ('attempt_id','assignment_id','nonce'):
  if not isinstance(payload.get(k),str) or not payload[k]:raise ValueError('fresh attempt/assignment/nonce identity absent')
def consume_once(authority:dict,ledger:Path)->None:
 ledger.mkdir(mode=0o700,parents=True,exist_ok=True)
 if ledger.is_symlink() or ledger.stat().st_uid!=os.getuid() or stat.S_IMODE(ledger.stat().st_mode)&0o077:raise ValueError('replay ledger not private')
 ident=hashlib.sha256(canonical({k:authority.get(k) for k in ('attempt_id','assignment_id','nonce')})).hexdigest()
 fd=os.open(ledger/ident,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'wb') as f:f.write(canonical({'consumed_ns':time.time_ns(),'authority_sha256':hashlib.sha256(canonical(authority)).hexdigest()}));f.flush();os.fsync(f.fileno())
def issue_application_from_central_permit(permit_path:Path,central_key:Path,authority_key:Path,measurements:dict)->dict:
 """Issue only from an independently signed, fresh Central permit; no permit is created here."""
 permit=json.loads(permit_path.read_text());sig=permit.pop('hmac_sha256',None)
 if central_key.is_symlink() or central_key.stat().st_uid!=os.getuid() or stat.S_IMODE(central_key.stat().st_mode)&0o077:raise ValueError('Central verification key must be private')
 expected=hmac.new(central_key.read_bytes(),canonical(permit),hashlib.sha256).hexdigest()
 if not isinstance(sig,str) or not hmac.compare_digest(sig,expected):raise ValueError('Central application authorization signature invalid')
 now=time.time_ns()
 if permit.get('scope')!='APPLICATION_STAGE' or permit.get('status')!='AUTHORIZED' or permit.get('measurements')!=measurements:raise ValueError('Central permit scope/status/measured identities mismatch')
 if type(permit.get('expires_ns')) is not int or permit['expires_ns']<=now or type(permit.get('created_ns')) is not int or permit['created_ns']>now:raise ValueError('Central permit stale/future')
 for name in ('attempt_id','assignment_id','nonce'):
  if not isinstance(permit.get(name),str) or not permit[name]:raise ValueError('Central permit lacks fresh '+name)
 payload={'schema':'cp01b-r4-measured-authority-v1','scope':'APPLICATION_STAGE','status':'PASS','attempt_id':permit['attempt_id'],'assignment_id':permit['assignment_id'],'nonce':permit['nonce'],'created_ns':now,'expires_ns':permit['expires_ns'],'measurements':measurements,'central_permit_sha256':hashlib.sha256(canonical({**permit,'hmac_sha256':sig})).hexdigest()}
 return sign(payload,authority_key)
def issue_control(attempt_id:str,assignment_id:str,nonce:str,measurements:dict,key:Path)->dict:
 p={'schema':'cp01b-r4-measured-authority-v1','scope':'NON_APPLICATION_CONTROL','attempt_id':attempt_id,'assignment_id':assignment_id,'nonce':nonce,'created_ns':time.time_ns(),'expires_ns':time.time_ns()+60_000_000_000,'measurements':measurements,'permitted_commands':['r4prep.synthetic_child']}
 return sign(p,key)
