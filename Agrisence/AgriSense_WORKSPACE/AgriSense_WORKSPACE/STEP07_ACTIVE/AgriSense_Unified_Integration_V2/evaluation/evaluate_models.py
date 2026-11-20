"""Run version-locked evaluation with real AgriSense inference; export auditable CSV/JSON.

Does NOT tune thresholds, modify weights, imply specialist-confirmed ground truth,
or certify absence of overlap with unknown model training data.
"""
from __future__ import annotations
import argparse
import csv
from collections import Counter,defaultdict
from datetime import datetime,timezone
import hashlib
import json
import math
from pathlib import Path
from time import perf_counter
from statistics import mean
from typing import Callable
from evaluation.common import read_manifest,sha256_bytes
from agrisense.registry import select_model
from agrisense.images import read_upload,InvalidImage


def ratio(a:int,b:int):return round(a/b,6) if b else None


def wilson(k:int,n:int,z:float=1.96):
    if not n:return None
    p=k/n
    denom=1+z*z/n
    center=(p+z*z/(2*n))/denom
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/denom
    return [round(max(0.,center-half),6),round(min(1.,center+half),6)]


def create_report(records:list[dict],crop:str,entry:dict,manifest_path:Path,out_dir:Path,
                  sample_limit:int|None, source_splits:set[str]) -> dict:
    classes=entry['classes']
    n=len(records)
    correct=sum(bool(r.get('correct')) for r in records)
    classified=[r for r in records if r['predicted_class'] in classes]
    actual_counts=Counter(r['expected_class'] for r in records)
    predicted_counts=Counter(r['predicted_class'] for r in records)
    supported_classes=[c for c in classes if actual_counts[c]>0]
    per_class=[]
    for c in classes:
        support=actual_counts[c]
        tp=sum(r['correct'] for r in records if r['expected_class']==c)
        fp=sum(1 for r in records if r['predicted_class']==c and r['expected_class']!=c)
        fn=support-tp
        precision=ratio(tp,tp+fp)
        recall=ratio(tp,support)
        f1=ratio(2*tp,2*tp+fp+fn)
        per_class.append({'class':c,'support':support,'tp':tp,'fp':fp,'fn':fn,
                          'precision':precision,'recall':recall,'f1':f1,
                          'evaluation_status':'tested' if support else 'no_samples'})
    macro=round(mean(x['f1'] for x in per_class if x['support'] and x['f1'] is not None),6) if supported_classes else None
    accepted=[r for r in classified if r['confidence'] is not None and r['confidence']>=0.60]
    invalid_or_error=Counter(r['status'] for r in records if r['status']!='classified')
    calibration=[]
    for bin_idx in range(10):
        items=[r for r in classified if r['confidence'] is not None and
               min(int(r['confidence']*10),9)==bin_idx]
        calibration.append({'confidence_bin':f'{bin_idx/10:.1f}-{(bin_idx+1)/10:.1f}',
                            'n':len(items),
                            'mean_confidence':round(mean(r['confidence'] for r in items),6) if items else '',
                            'observed_accuracy':round(mean(r['correct'] for r in items),6) if items else ''})
    ece=sum((b['n']/len(classified))*abs(b['mean_confidence']-b['observed_accuracy']) for b in calibration if b['n']) if classified else None
    summary={
        'created_utc':datetime.now(timezone.utc).isoformat(),
        'model_version':entry['version'],'crop':crop,
        'evaluation_kind':'external_candidate_unverified_train_overlap',
        'dataset_training_provenance_verified':False,
        'source_splits':sorted(source_splits),
        'source_manifest':str(manifest_path.resolve()),
        'source_manifest_sha256':hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        'model_weights_sha256':entry['weights_sha256'],
        'dataset_label_specialist_verified':False,
        'total_evaluated':n,'classified':len(classified),
        'abstentions_or_errors':dict(invalid_or_error),
        'classified_coverage':ratio(len(classified),n),
        'correct':correct,'accuracy_including_abstentions_as_incorrect':ratio(correct,n),
        'accuracy_95pct_wilson_interval':wilson(correct,n),
        'accuracy_among_classified_only':ratio(correct,len(classified)),
        'macro_f1_on_classes_with_test_examples':macro,
        'tested_classes':len(supported_classes),'model_total_classes':len(classes),
        'untested_classes':[c for c in classes if not actual_counts[c]],
        'confidence_0_60_descriptive':{
            'note':'Descriptive only. NOT a validated operating threshold. NEVER tune this cutoff on the test set.',
            'number_classified_above_threshold':len(accepted),
            'correct_above_threshold':sum(r['correct'] for r in accepted),
            'observed_accuracy_above_threshold':ratio(sum(r['correct'] for r in accepted),len(accepted))},
        'expected_calibration_error_classified_10_bins':round(ece,6) if ece is not None else None,
        'sample_limit_per_class':sample_limit,
        'warnings':[
            'This is a model benchmark, not a confirmed plant diagnosis or specialist approval.',
            'Unknown tomato training provenance: absence of overlap with tomato training images CANNOT be certified.',
            'PlantDoc test subset does not cover all ten tomato classes (e.g. Target Spot); missing classes are NOT scored.',
            'Small or imbalanced class counts cause unstable estimates; inspect per_class.csv.',
            'PlantDoc source labels may be wrong. Visually review errors; do not relabel test cases to improve scores.',
            'Confidence is not a probability of being correct; 0.60 is NOT calibrated.',
            'A limited sample run is a smoke test and must not be reported as representative accuracy.' if sample_limit else 'No inference-time resizing or thresholds were altered.'
        ]}
    out_dir.mkdir(parents=True,exist_ok=True)
    write_csv(out_dir/'predictions.csv',records)
    write_csv(out_dir/'per_class.csv',per_class)
    write_csv(out_dir/'calibration_bins.csv',calibration)
    confusion=[]
    pred_cols=classes+['__ABSTAIN_OR_ERROR__']
    for truth in classes:
        confusion.append({'expected_class':truth,**{c:sum(1 for r in records if r['expected_class']==truth and r['predicted_class']==c) for c in classes},
                          '__ABSTAIN_OR_ERROR__':sum(1 for r in records if r['expected_class']==truth and r['predicted_class'] not in classes)})
    write_csv(out_dir/'confusion_matrix.csv',confusion)
    (out_dir/'summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding='utf-8')
    def pct(k):return 'N/A' if k is None else f'{k*100:.2f}%'
    lines=[f'# AgriSense {crop.title()} validation — preliminary', '',
           f'- Model: `{entry["version"]}`',
           f'- Evaluated eligible images: **{n}**',
           f'- Accuracy (abstentions counted incorrect): **{pct(summary["accuracy_including_abstentions_as_incorrect"])}**',
           f'- Macro-F1 (only represented classes): **{macro if macro is not None else "N/A"}**',
           f'- Tested classes: **{len(supported_classes)}/{len(classes)}**',
           f'- Source splits: `{", ".join(sorted(source_splits))}`',
           f'- Inference coverage: **{pct(summary["classified_coverage"])}**',
           f'- 0.60 confidence cutoff: *descriptive only, not validated*', '',
           '## Critical limitations',
           '- Labels originate from dataset folders; independent agronomist verification is absent.',
           '- **Training provenance and cross-dataset overlap with the tomato model are unknown.**',
           '- This dataset does not test all 10 tomato classes, and must not be presented as a full 10-class evaluation.',
           '- If this was a limited sample run, it is NOT a representative accuracy estimate.',
           '- Never change deployed weights, classes, preprocessing or thresholds based on this test alone.',
           '', '## Per-class results', '',
           '| Class | N | Precision | Recall | F1 |', '|---|---:|---:|---:|---:|']
    for item in per_class:
        lines.append(f'| {item["class"]} | {item["support"]} | {pct(item["precision"])} | {pct(item["recall"])} | {pct(item["f1"])} |')
    lines+=['','## Outputs',
            '- `predictions.csv`: per-image auditable labels / confidence / runtime / image SHA',
            '- `per_class.csv`: per-class counts, precision/recall/F1',
            '- `confusion_matrix.csv`: includes an abstain/error column',
            '- `calibration_bins.csv`: descriptive confidence bins; NOT a calibration fit',
            '- `summary.json`: all counts and caveats',
            '','**Model training metadata was not provided: external validation status remains provisional.**']
    (out_dir/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return summary


def write_csv(path:Path,records:list[dict]):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        if not records:return
        writer=csv.DictWriter(f,fieldnames=list(records[0].keys()))
        writer.writeheader();writer.writerows(records)


def evaluate(manifest_path:Path,crop:str,out_dir:Path,per_class_limit:int|None=None,
             predictor:Callable|None=None) -> dict:
    if per_class_limit is not None and per_class_limit<1:
        raise ValueError('per_class_limit must be positive')
    _,entry=select_model(crop)
    rows=read_manifest(manifest_path)
    seen=set()
    selected=[]
    per_class_counter=Counter()
    source_splits=set()
    for row in sorted(rows,key=lambda v:(v['expected_class'],v.get('source_id',''))):
        if row['crop_type']!=crop or row['eligibility']!='eligible':continue
        if row['expected_class'] not in entry['classes']:
            raise ValueError(f'Unrecognized class in manifest: {row["expected_class"]!r}')
        if row['source_split'].lower() in ('train','training','val','validation'):
            raise ValueError('Training/validation split is not permitted for a held-out evaluation')
        if row.get('label_status')=='needs_label_review':
            raise ValueError('Unreviewed ambiguous ground-truth class is not eligible for scoring')
        image_path=Path(row['image_path'])
        if not image_path.is_absolute():image_path=manifest_path.parent/image_path
        if not image_path.is_file():raise FileNotFoundError(image_path)
        raw=image_path.read_bytes()
        hashval=sha256_bytes(raw)
        if row.get('sha256') and hashval != row['sha256']:
            raise ValueError(f'SHA mismatch for {image_path}')
        if hashval in seen:continue
        if per_class_limit is not None and per_class_counter[row['expected_class']]>=per_class_limit:continue
        seen.add(hashval)
        per_class_counter[row['expected_class']]+=1
        row=dict(row)
        row['_raw']=raw
        row['_path']=str(image_path)
        row['_hash']=hashval
        selected.append(row)
        source_splits.add(row['source_split'])
    if not selected:
        raise ValueError('No eligible images for this crop; check manifest eligibility and paths')
    if predictor is None:
        from agrisense.adapters import predict
        predictor=predict
    results=[]
    for i,row in enumerate(selected,1):
        t0=perf_counter()
        name=None;confidence=None;status='inference_error';error=''
        try:
            image,meta=read_upload(row['_raw'])
        except (InvalidImage,OSError,ValueError) as exc:
            status='invalid_image';error=f'{type(exc).__name__}: {exc}'
        else:
            try:
                pred=predictor(crop,image)
                name=pred.get('predicted_class')
                confidence=pred.get('confidence')
                status=pred.get('status','inference_error')
                if name not in entry['classes'] and name is not None:
                    raise ValueError(f'Model returned unregistered class: {name!r}')
            except Exception as exc:
                name=None;confidence=None;status='inference_error';error=f'{type(exc).__name__}: {exc}'
        results.append({'crop_type':crop,'image_path':row['_path'],'source_dataset':row['source_dataset'],
                        'source_split':row['source_split'],'source_id':row.get('source_id',''),
                        'source_folder':row.get('source_folder',''),'source_label_status':row.get('label_status',''),
                        'sha256':row['_hash'],'expected_class':row['expected_class'],
                        'predicted_class':name or '',
                        'confidence':round(float(confidence),6) if isinstance(confidence,(int,float)) and math.isfinite(confidence) else '',
                        'status':status,'correct':int(status=='classified' and name==row['expected_class']),
                        'elapsed_sec':round(perf_counter()-t0,3),'error':error})
        if i%20==0 or i==len(selected):
            print(f'{crop}: {i}/{len(selected)} evaluated',flush=True)
    return create_report(results,crop,entry,manifest_path,out_dir,per_class_limit,source_splits)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--manifest',type=Path,required=True)
    ap.add_argument('--crop',choices=['cucumber','tomato'],required=True)
    ap.add_argument('--output-dir',type=Path,required=True)
    ap.add_argument('--limit-per-class',type=int,default=None,
                    help='Optional fast smoke run ONLY, not a publishable accuracy estimate')
    a=ap.parse_args()
    summary=evaluate(a.manifest,a.crop,a.output_dir,a.limit_per_class)
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
