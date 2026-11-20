"""Safe Gate04 M06 installer: exactly accepted M05 -> read-only scoped Rule3.

No extra dependencies, internet, database migrations, or device operations.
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
CHANGED=('api/scoped_v2.py','services/scoped_climate.py')
CREATED=('services/scoped_rule3.py','tests/test_gate04_scoped_rule3_m06.py')
FILES=(*CHANGED,*CREATED)

def digest(path:Path)->str:return sha256(path.read_bytes()).hexdigest()

def manifest_read(path:Path)->dict[str,str]:
    rows={}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():continue
        parts=line.split(None,1)
        if len(parts)!=2 or len(parts[0])!=64 or parts[1].strip() in rows:
            raise ValueError('Invalid or duplicate SHA256SUMS.txt row')
        rows[parts[1].strip()]=parts[0].lower()
    return rows

def atomic_write(dst:Path,data:bytes):
    dst.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dst.parent,prefix='._gate04_m06_',delete=False) as f:
        temp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
    try:os.replace(temp,dst)
    finally:
        if temp.exists():temp.unlink()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--prior-evidence',type=Path,required=True)
    ap.add_argument('--real-model-evidence',type=Path,required=True)
    ap.add_argument('--dry-run',action='store_true')
    args=ap.parse_args()
    project=args.project.expanduser().resolve()
    if project.name!='AgriSense_Unified_Integration_V2' or project.parent.name!='STEP07_ACTIVE':
        raise SystemExit('BLOCKED: Only STEP07_ACTIVE/AgriSense_Unified_Integration_V2 allowed')
    if not all(p.is_file() for p in [args.prior_evidence,args.real_model_evidence]):
        raise SystemExit('BLOCKED: M05 Windows regression and real-model evidence both required')
    prior=json.loads(args.prior_evidence.read_text(encoding='utf-8-sig'))
    smoke=json.loads(args.real_model_evidence.read_text(encoding='utf-8-sig'))
    if not (prior.get('gate')=='GATE04_IMPLEMENTATION' and
            prior.get('slice')=='M05_SCOPED_CLIMATE_READ_ONLY' and
            prior.get('result')=='PASS' and prior.get('static_passed') is True and
            prior.get('full_test_exit_code')==0 and
            prior.get('scoped_climate_prediction_implemented') is True and
            Path(prior.get('project_root','')).resolve()==project):
        raise SystemExit('BLOCKED: M05 regression evidence invalid for this project')
    results=smoke.get('results') or {}
    if not (smoke.get('slice')=='M05_REAL_CLIMATE_SCOPED_SMOKE' and
            smoke.get('result')=='PASS' and smoke.get('hardware_used') is False and
            smoke.get('synthetic_input') is True and
            all(results.get(crop,{}).get('status')=='PASS' and
                results.get(crop,{}).get('readings_used')==6 for crop in ('cucumber','tomato'))):
        raise SystemExit('BLOCKED: M05 cucumber+tomato real-artifact evidence missing')
    sums=project/'SHA256SUMS.txt'
    if not sums.is_file():raise SystemExit('BLOCKED: release manifest missing')
    entries=manifest_read(sums)
    previous=json.loads((HERE/'PREVIOUS_M05_SHA256.json').read_text(encoding='utf-8'))
    for rel, expected in previous.items():
        path=project/rel
        if not path.is_file() or digest(path)!=expected or entries.get(rel)!=expected:
            raise SystemExit('BLOCKED: M05 file hash/manifest mismatch: '+rel)
    for rel in CREATED:
        if (project/rel).exists():
            raise SystemExit('BLOCKED: M06 file already exists: '+rel)
    payload=json.loads((HERE/'PAYLOAD_SHA256.json').read_text(encoding='utf-8'))
    if set(payload)!=set(FILES):raise SystemExit('BLOCKED: unexpected M06 payload files')
    for rel in FILES:
        path=HERE/'payload'/rel
        if not path.is_file() or digest(path)!=payload[rel]:
            raise SystemExit('BLOCKED: M06 payload hash mismatch: '+rel)
    if args.dry_run:
        print('M06 PRE-INSTALL CHECK: PASS (project untouched)')
        return 0
    backup=HERE/('BACKUP_BEFORE_M06_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    for rel in CHANGED:
        saved=backup/rel;saved.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(project/rel,saved)
    shutil.copy2(sums,backup/'SHA256SUMS.txt')
    try:
        for rel in FILES:
            atomic_write(project/rel,(HERE/'payload'/rel).read_bytes())
        revised=[];replaced=set()
        for line in sums.read_text(encoding='utf-8').splitlines():
            if line.strip():
                parts=line.split(None,1)
                if len(parts)==2 and parts[1].strip() in CHANGED:
                    rel=parts[1].strip();line=f'{payload[rel]}  {rel}';replaced.add(rel)
            revised.append(line)
        if replaced!=set(CHANGED):raise RuntimeError('M06 manifest missing existing entries')
        for rel in CREATED:revised.append(f'{payload[rel]}  {rel}')
        atomic_write(sums, ('\n'.join(revised)+'\n').encode('utf-8'))
        written=manifest_read(sums)
        for rel in FILES:
            if digest(project/rel)!=payload[rel] or written.get(rel)!=payload[rel]:
                raise RuntimeError('M06 post-install digest mismatch: '+rel)
    except Exception:
        for rel in CREATED:
            dest=project/rel
            if dest.exists():dest.unlink()
        for rel in CHANGED:
            atomic_write(project/rel,(backup/rel).read_bytes())
        atomic_write(sums,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M06 SCOPED RULE3 REVIEW: INSTALLED')
    print('CHANGED:',', '.join(CHANGED))
    print('CREATED:',', '.join(CREATED))
    print('ROUTE: POST /api/v2/readings/scoped/environment-review')
    print('SAFETY: Default OFF, loopback-only, no Rule4, no hardware, no simulation commands')
    print('BACKUP:',backup)
    return 0

if __name__=='__main__':raise SystemExit(main())
