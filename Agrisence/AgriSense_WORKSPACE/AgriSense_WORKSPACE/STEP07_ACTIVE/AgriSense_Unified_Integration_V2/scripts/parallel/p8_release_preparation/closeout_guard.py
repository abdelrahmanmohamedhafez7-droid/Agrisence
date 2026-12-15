"""Small fail-closed guards used by the Directive 10 closeout validator/tests."""
from __future__ import annotations
import hashlib, os, re, stat, subprocess
from pathlib import Path, PurePosixPath

class CloseoutValidationError(ValueError):
    pass

REQUIRED_DOCS=("FINAL_CENTRAL_HANDOFF.md","FINAL_INTEGRATED_QUALIFICATION_TEMPLATE.md","FINAL_QUALIFICATION_MATRIX.json","SOURCE_INVENTORY.json","HANDOFF_MANIFEST.json","ARCHITECTURE_SOURCE_REGISTER.json","RELEASE_MANIFEST_SCHEMA.json","J1-J6_QUALIFICATION_TEMPLATES.md","MODULARITY_MOD01-MOD12_QUALIFICATION_TEMPLATE.md","FINAL_CLAIM_TRACEABILITY.json")

def require_documents(root: str|Path, required=REQUIRED_DOCS):
    root=Path(root)
    missing=[x for x in required if not (root/x).is_file()]
    if missing: raise CloseoutValidationError("missing required document(s): "+", ".join(missing))
    return len(required)

def validate_links(root: str|Path):
    import re
    root=Path(root);bad=[]
    for md in root.rglob('*.md'):
        text=md.read_text(encoding='utf-8')
        for target in re.findall(r'\[[^]]+\]\(([^)]+)\)',text):
            if target.startswith(('http://','https://','#','mailto:')): continue
            rel=target.split('#',1)[0]
            if rel and not (md.parent/rel).resolve().is_file():bad.append(f'{md.relative_to(root)} -> {target}')
    if bad:raise CloseoutValidationError('broken internal link(s): '+'; '.join(bad[:10]))
    return True

def validate_source_identity(record: dict, repo_root: str|Path):
    root=Path(repo_root);path=record.get('path');commit=record.get('commit') or record.get('baseline_commit')
    if not isinstance(path,str) or not isinstance(commit,str):raise CloseoutValidationError('pinned source path/commit missing')
    try:
        raw=subprocess.check_output(['git','-C',str(root),'show',f'{commit}:{path}'],stderr=subprocess.PIPE)
        blob=subprocess.check_output(['git','-C',str(root),'rev-parse',f'{commit}:{path}'],text=True,stderr=subprocess.PIPE).strip()
    except subprocess.CalledProcessError as exc:raise CloseoutValidationError('pinned source Git object unavailable') from exc
    if record.get('blob')!=blob or record.get('bytes')!=len(raw) or record.get('sha256')!=hashlib.sha256(raw).hexdigest():
        raise CloseoutValidationError('pinned source identity mismatch')
    return True

def validate_requirement_ids(rows, required_ids):
    ids=[row.get('id') for row in rows if isinstance(row,dict)]
    if len(ids)!=len(rows) or len(ids)!=len(set(ids)):raise CloseoutValidationError('duplicate or malformed requirement ID')
    missing=set(required_ids)-set(ids)
    if missing:raise CloseoutValidationError('missing requirement ID(s): '+', '.join(sorted(missing)))
    return True

def validate_dependency_rows(rows):
    missing=[r.get('id','?') for r in rows if not isinstance(r.get('dependencies'),list) or not r['dependencies']]
    if missing:raise CloseoutValidationError('mandatory integration dependency missing for: '+', '.join(missing))
    return True

def validate_future_states(rows):
    bad=[r.get('id','?') for r in rows if r.get('current_acceptance_state') in {'PASS','ACCEPTED'} and r.get('execution_status')!='EXECUTED']
    if bad:raise CloseoutValidationError('unexecuted future qualification incorrectly marked PASS: '+', '.join(bad))
    return True

def validate_claim_sources(rows, known_source_ids):
    bad=[r.get('id','?') for r in rows if r.get('classification')=='SOURCE_IMPLEMENTED' and (not r.get('source_refs') or any(x not in known_source_ids for x in r.get('source_refs',[])))]
    if bad:raise CloseoutValidationError('unsupported SOURCE_IMPLEMENTED claim(s): '+', '.join(bad))
    return True

def validate_exact_manifest_membership(listed_paths, actual_paths):
    listed=list(listed_paths);actual=list(actual_paths)
    if len(listed)!=len(set(listed)):raise CloseoutValidationError('duplicate path in manifest')
    if set(listed)!=set(actual):raise CloseoutValidationError('manifest file set mismatch')
    return True

def validate_manifest_entry(root: str|Path, row: dict):
    p=Path(root)/row.get('path','')
    try:st=p.lstat()
    except OSError as exc:raise CloseoutValidationError('manifest file missing') from exc
    if not stat.S_ISREG(st.st_mode):raise CloseoutValidationError('manifest member is not a regular file')
    if f'{stat.S_IMODE(st.st_mode):04o}'!=row.get('mode'):raise CloseoutValidationError('manifest mode mismatch')
    data=p.read_bytes()
    if len(data)!=row.get('bytes'):raise CloseoutValidationError('manifest byte length mismatch')
    if hashlib.sha256(data).hexdigest()!=row.get('sha256'):raise CloseoutValidationError('manifest SHA256 mismatch')
    return True

def validate_artifact_identity(manifest: dict, trusted: dict):
    for field in ('schema_version','release_id','release_version','repository','executable','contract_sha256','registry_sha256'):
        if field not in manifest:raise CloseoutValidationError('artifact identity missing '+field)
        if manifest[field]!=trusted.get(field):raise CloseoutValidationError('artifact identity/version mismatch: '+field)
    if not isinstance(manifest.get('release_version'),str) or not re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-[A-Za-z0-9.-]+)?',manifest['release_version']):
        raise CloseoutValidationError('artifact version malformed')
    return True
