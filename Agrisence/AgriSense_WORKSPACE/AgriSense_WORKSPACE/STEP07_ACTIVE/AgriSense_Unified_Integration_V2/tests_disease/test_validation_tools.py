from pathlib import Path
import csv
import json
from PIL import Image
import pytest
from evaluation.common import PLANTDOC_TOMATO_MAPPING, sha256_bytes, write_manifest
from evaluation.prepare_plantdoc import identify
from evaluation.evaluate_models import evaluate, wilson


def make_manifest(tmp_path,labels):
    ims=tmp_path/'imgs'
    ims.mkdir()
    rows=[]
    for i,truth in enumerate(labels):
        path=ims/f'{i}.jpg'
        Image.new('RGB',(128,128),(30+5*i,40+i,60+i)).save(path)
        rows.append({'image_path':str(path),'crop_type':'tomato','expected_class':truth,
                     'source_dataset':'fixture_not_real_dataset','source_split':'test',
                     'source_id':f'fixture-{i}','label_status':'dataset_label','eligibility':'eligible',
                     'sha256':sha256_bytes(path.read_bytes())})
    output=tmp_path/'manifest.csv'
    write_manifest(output,rows)
    return output


def test_original_plantdoc_split_names():
    assert identify('PlantDoc-Dataset-abc/test/Tomato Early blight leaf/foo.jpg')==('test','Tomato Early blight leaf')
    assert identify('PlantDoc-Dataset-abc/train/Tomato leaf/bar.PNG')==('train','Tomato leaf')
    assert identify('PlantDoc-Dataset-abc/not_test/Tomato leaf/foo.jpg') is None
    assert PLANTDOC_TOMATO_MAPPING['Tomato leaf yellow virus'][1]=='needs_label_review'
    assert len(PLANTDOC_TOMATO_MAPPING)==9


def test_evaluator_metrics_and_missing_classes(tmp_path):
    manifest=make_manifest(tmp_path,['Tomato___Early_blight','Tomato___healthy','Tomato___Early_blight'])
    calls=iter(['Tomato___Early_blight','Tomato___Early_blight','Tomato___Early_blight'])
    def fake_predict(crop,image):
        assert crop=='tomato'
        return {'predicted_class':next(calls),'confidence':0.7,'status':'classified'}
    summary=evaluate(manifest,'tomato',tmp_path/'reports',predictor=fake_predict)
    assert summary['total_evaluated']==3
    assert summary['correct']==2
    assert summary['accuracy_including_abstentions_as_incorrect']==round(2/3,6)
    assert summary['tested_classes']==2 and summary['model_total_classes']==10
    assert 'Tomato___Target_Spot' in summary['untested_classes']
    assert (tmp_path/'reports'/'REPORT.md').exists()
    assert (tmp_path/'reports'/'confusion_matrix.csv').exists()
    assert summary['dataset_training_provenance_verified'] is False


def test_evaluator_never_scores_training_split(tmp_path):
    manifest=make_manifest(tmp_path,['Tomato___healthy'])
    content=manifest.read_text(encoding='utf-8-sig').replace(',test,',',train,')
    manifest.write_text(content,encoding='utf-8-sig')
    with pytest.raises(ValueError,match='Training/validation split'):
        evaluate(manifest,'tomato',tmp_path/'reports',predictor=lambda *x:None)


def test_evaluator_detects_sha_change(tmp_path):
    manifest=make_manifest(tmp_path,['Tomato___healthy'])
    (tmp_path/'imgs'/'0.jpg').write_bytes(b'changed')
    with pytest.raises(ValueError,match='SHA mismatch'):
        evaluate(manifest,'tomato',tmp_path/'reports',predictor=lambda *x:None)


def test_empty_evaluation_rejected(tmp_path):
    manifest=make_manifest(tmp_path,['Tomato___healthy'])
    content=manifest.read_text(encoding='utf-8-sig').replace(',eligible,',',hold,')
    manifest.write_text(content,encoding='utf-8-sig')
    with pytest.raises(ValueError,match='No eligible'):
        evaluate(manifest,'tomato',tmp_path/'reports',predictor=lambda *x:None)


def test_wilson_no_samples():
    assert wilson(0,0) is None
    assert wilson(0,10)[0]>=0
