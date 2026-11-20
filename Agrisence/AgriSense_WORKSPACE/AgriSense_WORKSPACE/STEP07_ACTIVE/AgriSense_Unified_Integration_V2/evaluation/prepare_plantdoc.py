"""Build a cautious, reproducible tomato test manifest from original PlantDoc ZIP.

Nothing is downloaded automatically. Use the original upstream classification dataset,
not PlantDoc-Object-Detection-Dataset. Only the original `test/` split is eligible.
"""
from __future__ import annotations
import argparse
import csv
import json
from collections import Counter
from io import BytesIO
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, BadZipFile
from PIL import Image, ImageOps
from evaluation.common import (PLANTDOC_TOMATO_MAPPING, IMAGE_EXTENSIONS,
                               dhash_bytes, hamming, sha256_bytes, write_manifest)

SOURCE_URL = 'https://github.com/pratikkayal/PlantDoc-Dataset/archive/5467f6012d78d1c446145d5f582da6096f852ae8.zip'


def identify(member_name: str):
    """Return (split, folder), or None for unrelated ZIP members."""
    p=PurePosixPath(member_name)
    if p.suffix.lower() not in IMAGE_EXTENSIONS or '..' in p.parts:
        return None
    for i, piece in enumerate(p.parts):
        if piece in ('train', 'test') and i+2 < len(p.parts):
            return piece, p.parts[i+1]
    return None


def build(archive: Path, dest: Path, near_threshold: int=2) -> dict:
    if not 0<=near_threshold<=8:
        raise ValueError('near_threshold must be 0..8')
    if not archive.is_file():
        raise FileNotFoundError(archive)
    dest.mkdir(parents=True, exist_ok=True)
    training=[]
    test=[]
    with ZipFile(archive) as z:
        members=[(info,identify(info.filename)) for info in z.infolist() if not info.is_dir()]
        for info,pair in members:
            if not pair: continue
            split,folder=pair
            # Audit against ALL train classes. 2,300 images, small enough for local scan.
            if split == 'train' or (split=='test' and folder in PLANTDOC_TOMATO_MAPPING):
                if info.file_size>20*1024*1024:
                    continue
                try:
                    raw=z.read(info)
                    hashed=sha256_bytes(raw)
                    ph=dhash_bytes(raw)
                except Exception:
                    continue
                rec={'name':info.filename,'folder':folder,'sha256':hashed,'dhash':ph,
                     'raw':raw if split=='test' else None}
                (training if split=='train' else test).append(rec)
    train_hash={r['sha256'] for r in training}
    train_dhash={r['dhash'] for r in training}
    seen_hash=set()
    seen_dhash=set()
    rows=[]
    for rec in sorted(test,key=lambda r:r['name']):
        true_label,status=PLANTDOC_TOMATO_MAPPING[rec['folder']]
        why=[]
        if rec['sha256'] in train_hash: why.append('exact_duplicate_of_PlantDoc_train')
        if rec['sha256'] in seen_hash: why.append('duplicate_of_PlantDoc_test')
        if any(hamming(rec['dhash'], h)<=near_threshold for h in train_dhash):
            why.append('possible_near_duplicate_of_PlantDoc_train')
        if any(hamming(rec['dhash'], h)<=near_threshold for h in seen_dhash):
            why.append('possible_near_duplicate_of_PlantDoc_test')
        if status=='needs_label_review':why.append('ambiguous_upstream_class_label')
        seen_hash.add(rec['sha256']);seen_dhash.add(rec['dhash'])
        # All potential near duplicates are held out for review; never silently score.
        eligible=not bool(why)
        image_rel=''
        if eligible:
            filename=PurePosixPath(rec['name']).name
            clean_name=''.join(ch if ch.isalnum() or ch in '._-' else '_' for ch in filename)
            out=dest/'images'/true_label/(rec['sha256'][:16]+'_'+clean_name)
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_bytes(rec['raw'])
            image_rel=out.relative_to(dest).as_posix()
        rows.append({'image_path':image_rel,'crop_type':'tomato','expected_class':true_label,
                     'source_dataset':'PlantDoc-original-classification','source_split':'test',
                     'source_id':rec['name'],'source_url':SOURCE_URL,'source_folder':rec['folder'],
                     'label_status':status,'label_reviewed_by_specialist':'false',
                     'eligibility':'eligible' if eligible else 'hold',
                     'hold_reason':';'.join(why),'sha256':rec['sha256'],
                     'dhash':format(rec['dhash'],'016x'),
                     'notes':'Dataset-provided label; model training overlap remains UNKNOWN'})
    if not rows:
        raise ValueError('No original PlantDoc tomato test images found. Check this is the classification ZIP.')
    write_manifest(dest/'plantdoc_tomato_manifest.csv',rows)
    with (dest/'held_for_review.csv').open('w',newline='',encoding='utf-8-sig') as out:
        wr=csv.DictWriter(out,fieldnames=list(rows[0].keys()));wr.writeheader()
        wr.writerows(row for row in rows if row['eligibility']=='hold')
    eligible=[r for r in rows if r['eligibility']=='eligible']
    import hashlib
    archive_sha=hashlib.sha256(archive.read_bytes()).hexdigest()
    summary={'dataset':'PlantDoc original classification, source pin requested; archive source must be verified',
             'input_archive':str(archive.resolve()),'input_archive_sha256':archive_sha,'source_url':SOURCE_URL,
             'total_tomato_test':len(rows),'eligible':len(eligible),'held':len(rows)-len(eligible),
             'per_class_eligible':dict(Counter(r['expected_class'] for r in eligible)),
             'per_class_held':dict(Counter(r['expected_class'] for r in rows if r['eligibility']=='hold')),
             'notes':['PlantDoc test split is not guaranteed unseen by tomato model: original training provenance is missing.',
                      'PlantDoc itself has train/test duplicates; checked exact and simple perceptual near-duplicates.',
                      'Target Spot absent in PlantDoc; no overall 10-class accuracy can be claimed from this dataset.',
                      'Archive content hash is recorded but NOT independently matched to an official upstream checksum; verify the origin before trusting results.',
                      'PlantDoc yellow-virus folder mapping is held for review.',
                      'A PlantDoc test image failing the integration image rules will be scored as an abstention.']}
    (dest/'PREPARATION_REPORT.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    return summary


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',type=Path,required=True,help='Original PlantDoc classification ZIP')
    ap.add_argument('--output-dir',type=Path,required=True)
    ap.add_argument('--near-threshold',type=int,default=2,help='Hold potential visual near-duplicates at Hamming distance <= 2')
    args=ap.parse_args()
    result=build(args.archive,args.output_dir,args.near_threshold)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
