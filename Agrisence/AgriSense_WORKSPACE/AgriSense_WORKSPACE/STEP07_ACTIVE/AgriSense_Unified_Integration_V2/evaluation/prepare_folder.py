"""Prepare a provenance-marked manifest for an existing local test-image folder.

Folder name must match an exact registered model class or its safe normalized form.
Never use an unknown group/Unhealthy as if it were one of model v1's classes.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from evaluation.common import IMAGE_EXTENSIONS, sha256_bytes, dhash_bytes, write_manifest
from agrisense.registry import select_model
from agrisense.adapters import normalize_rule_class


def build(root:Path, output:Path, crop:str, source:str, split:str) -> dict:
    if not root.is_dir():raise FileNotFoundError(root)
    _,entry=select_model(crop)
    unique={normalize_rule_class(crop,k):k for k in entry['classes']}
    images=[]
    for folder in root.iterdir():
        if not folder.is_dir(): continue
        label=unique.get(normalize_rule_class(crop,folder.name))
        if label is None: raise ValueError(f'Unknown {crop} class folder: {folder.name!r}; expected {entry["classes"]}')
        for path in sorted(folder.rglob('*')):
            if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS:
                raw=path.read_bytes()
                try:perceptual=format(dhash_bytes(raw),'016x')
                except Exception:perceptual=''
                images.append({'image_path':str(path.resolve()),'crop_type':crop,'expected_class':label,
                               'source_dataset':source,'source_split':split,
                               'source_id':path.relative_to(root).as_posix(),'source_url':'',
                               'source_folder':folder.name,'label_status':'unverified_external_or_dataset_label',
                               'label_reviewed_by_specialist':'false','eligibility':'eligible',
                               'hold_reason':'','sha256':sha256_bytes(raw),'dhash':perceptual,
                               'notes':'No automatic guarantee of unseen source or diagnosis quality'})
    if not images:raise ValueError('No JPG/PNG images under the class folders')
    write_manifest(output,images)
    return {'images':len(images),'classes':len(set(r['expected_class'] for r in images)),
            'manifest':str(output.resolve()),'warning':'Training overlap unknown. Labels have not been specialist-verified.'}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--images-dir',type=Path,required=True)
    ap.add_argument('--crop',choices=['cucumber','tomato'],required=True)
    ap.add_argument('--source',required=True,help='Actual dataset/source name, not just test')
    ap.add_argument('--split',default='external_unverified',help='Do not claim test unless you know the split')
    ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args()
    print(json.dumps(build(a.images_dir,a.output,a.crop,a.source,a.split),indent=2))

if __name__=='__main__':main()
