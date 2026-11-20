import sys
import shutil
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
import io
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parent))
import GATE04_M11D_VERIFY_DISEASE_WEIGHTS as M

ROOT=Path(__file__).resolve().parents[1]

def test_png():
    v=M.synthetic_leaf_bytes()
    assert Image.open(io.BytesIO(v)).size==(512,512)
    assert len(v)>200

def test_manifest_normalize_and_reject_dupe():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'mf';p.write_text('a'*64+'  foo\\bar.py\n')
        assert M.manifest_entries(p)=={'foo/bar.py':'a'*64}
        p.write_text('a'*64+'  q.py\n'+'a'*64+'  q.py\n')
        try:M.manifest_entries(p);assert False
        except ValueError:pass

def test_baseline_m11c_with_manifest_copy():
    with tempfile.TemporaryDirectory() as d:
        t=Path(d)
        expected=M.load_json(M.SOURCE_HASHES)
        for rel in expected:
            dst=t/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/'m11c_work'/rel,dst)
        (t/'SHA256SUMS.txt').write_text(''.join(f'{hash}  {rel}\n' for rel,hash in expected.items()))
        checks=M.verify_read_only_baseline(t,ROOT/'GATE04_M11C_WINDOWS_EVIDENCE.json',ROOT/'GATE04_M11C_REAL_MODELS_WINDOWS_EVIDENCE.json')
        assert len(checks)==len(expected) and all(checks.values())
        (t/'api/app.py').write_text('tampered')
        try:M.verify_read_only_baseline(t,ROOT/'GATE04_M11C_WINDOWS_EVIDENCE.json',ROOT/'GATE04_M11C_REAL_MODELS_WINDOWS_EVIDENCE.json');assert False
        except RuntimeError as e:assert 'SHA mismatch' in str(e)

def test_compact_safety_and_scope():
    flags=('planting_authorized','irrigation_authorized','physical_command_sent',
           'simulation_command_sent','hardware_used','decision_persisted',
           'real_simulator_executed','disease_treatment_authorized')
    data={'scope':{'crop_id':'cucumber'},'disease_model_inference_reused':True,
          'disease_monitoring':{'prediction':{'crop_type':'cucumber','status':'classified'}},
          'rules':{'rule5':{'status':'insufficient_data','details':{'automatic_treatment':False}}},
          'safety':{k:False for k in flags}}
    assert M.compact_model_result(data,'cucumber','synthetic')['result']=='PASS'
    data['safety']['hardware_used']=True
    assert M.compact_model_result(data,'cucumber','synthetic')['result']=='FAIL'
    data['safety']['hardware_used']=False
    data['disease_monitoring']['prediction']['crop_type']='tomato'
    assert M.compact_model_result(data,'cucumber','synthetic')['result']=='FAIL'

if __name__=='__main__':
    for fn in (test_png,test_manifest_normalize_and_reject_dupe,test_baseline_m11c_with_manifest_copy,test_compact_safety_and_scope):
        fn();print(fn.__name__,'PASS')
