"""M05 verified installer: accepted M04 -> scoped climate prediction opt-in.

No dependency changes, hardware calls, old API modifications or live network calls.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import tempfile

HERE=Path(__file__).resolve().parent
CHANGED=('api/scoped_v2.py','services/scoped_readings.py')
CREATED=('services/scoped_climate.py','tests/test_gate04_scoped_inference_m05.py')
FILES=(*CHANGED,*CREATED)

def digest(p:Path)->str:
    return sha256(p.read_bytes()).hexdigest()

def manifest_read(p:Path)->dict[str,str]:
    rows={}
    for line in p.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():continue
        parts=line.split(None,1)
        if len(parts)!=2 or parts[1].strip() in rows:
            raise ValueError('Invalid or duplicate manifest row')
        rows[parts[1].strip()]=parts[0].lower()
    return rows

def atomic_write(dst:Path,data:bytes)->None:
    dst.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dst.parent,prefix='._gate04_m05_',delete=False) as stream:
        temp=Path(stream.name)
        stream.write(data);stream.flush();os.fsync(stream.fileno())
    try:os.replace(temp,dst)
    finally:
        if temp.exists():temp.unlink()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--prior-evidence',type=Path,required=True)
    args=ap.parse_args()
    project=args.project.expanduser().resolve()
    if project.name!='AgriSense_Unified_Integration_V2' or project.parent.name!='STEP07_ACTIVE':
        raise SystemExit('BLOCKED: use STEP07_ACTIVE/AgriSense_Unified_Integration_V2 only')
    if not args.prior_evidence.is_file():
        raise SystemExit('BLOCKED: M04 evidence missing')
    evidence=json.loads(args.prior_evidence.read_text(encoding='utf-8-sig'))
    if not (evidence.get('gate')=='GATE04_IMPLEMENTATION' and
        evidence.get('slice')=='M04_READ_ONLY_DECISION_TRACE' and
        evidence.get('result')=='PASS' and
        evidence.get('static_passed') is True and
        evidence.get('full_test_exit_code')==0 and
        evidence.get('decision_trace_implemented') is True and
        Path(evidence.get('project_root','')).resolve()==project):
        raise SystemExit('BLOCKED: M04 evidence not accepted for this project')
    sums=project/'SHA256SUMS.txt'
    if not sums.is_file():raise SystemExit('BLOCKED: SHA256SUMS.txt missing')
    entries=manifest_read(sums)
    previous=json.loads((HERE/'PREVIOUS_M04_SHA256.json').read_text(encoding='utf-8'))
    for rel,expected in previous.items():
        p=project/rel
        if not p.is_file() or digest(p)!=expected or entries.get(rel)!=expected:
            raise SystemExit('BLOCKED: expected accepted M04 bytes or manifest mismatch: '+rel)
    for rel in CREATED:
        if (project/rel).exists():
            raise SystemExit('BLOCKED: M05 file exists already: '+rel)
    payload=json.loads((HERE/'PAYLOAD_SHA256.json').read_text(encoding='utf-8'))
    if set(payload)!=set(FILES):raise SystemExit('BLOCKED: invalid patch file set')
    for rel in FILES:
        p=HERE/'payload'/rel
        if not p.is_file() or digest(p)!=payload[rel]:
            raise SystemExit('BLOCKED: patch payload corrupted: '+rel)
    backup=HERE/('BACKUP_BEFORE_M05_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    for rel in CHANGED:
        p=backup/rel;p.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(project/rel,p)
    shutil.copy2(sums,backup/'SHA256SUMS.txt')
    try:
        for rel in FILES:
            atomic_write(project/rel,(HERE/'payload'/rel).read_bytes())
        manifest_lines=[]
        rewritten=set()
        for line in sums.read_text(encoding='utf-8').splitlines():
            if line.strip():
                parts=line.split(None,1)
                if len(parts)==2 and parts[1].strip() in CHANGED:
                    rel=parts[1].strip()
                    line=f'{payload[rel]}  {rel}'
                    rewritten.add(rel)
            manifest_lines.append(line)
        if rewritten!=set(CHANGED):
            raise RuntimeError('Required changed-file manifest entries missing')
        for rel in CREATED:
            manifest_lines.append(f'{payload[rel]}  {rel}')
        atomic_write(sums,('\n'.join(manifest_lines)+'\n').encode('utf-8'))
        installed=manifest_read(sums)
        for rel in FILES:
            if digest(project/rel)!=payload[rel] or installed.get(rel)!=payload[rel]:
                raise RuntimeError('Post-install digest failed: '+rel)
    except Exception:
        for rel in CREATED:
            p=project/rel
            if p.exists():p.unlink()
        for rel in CHANGED:
            atomic_write(project/rel,(backup/rel).read_bytes())
        atomic_write(sums,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M05 SCOPED CLIMATE PATCH: INSTALLED')
    print('CHANGED: api/scoped_v2.py, services/scoped_readings.py')
    print('CREATED: services/scoped_climate.py, tests/test_gate04_scoped_inference_m05.py')
    print('NEW ROUTE: POST /api/v2/readings/scoped/inference (loopback-only, disabled by default)')
    print('RULES 3/4 AND PHYSICAL ACTUATORS: not invoked')
    print('BACKUP:',backup)
    return 0

if __name__=='__main__':raise SystemExit(main())
