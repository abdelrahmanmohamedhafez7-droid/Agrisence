import copy
import importlib.util
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location('field_validator',Path(__file__).with_name('validate_cp02b_r1a.py'))
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)

def data():
    return v.read(v.ROOT,'contracts/SCREEN_FIELD_BINDING_MATRIX.json'),v.read(v.ROOT,'design/screen-contracts.json')

def test_positive():
    assert sum(v.validate().values())==112

@pytest.mark.parametrize('name,category,edit,reason',[
 ('pointer','CURRENT_OBSERVED',lambda r:r.update(response_json_pointer='/not_a_real_field'),'nonexistent observed JSON pointer'),
 ('proposed_current','FUTURE_PROPOSED',lambda r:r.update(endpoint_id='ep_v1_health_get'),'proposed field mislabeled as current'),
 ('alias','PRESENTATION_DERIVED',lambda r:r.pop('transformation'),'undocumented derived alias'),
 ('local_wire','LOCAL_UI_STATE_PROPOSED',lambda r:r.update(response_json_pointer='/locale'),'local preference mislabeled as backend response'),
 ('unknown_id','FUTURE_PROPOSED',lambda r:r.update(proposed_contract_ids=['G99-UNKNOWN']),'unknown proposed contract ID'),
 ('unresolved','UNRESOLVED_FAIL_CLOSED',lambda r:r.pop('unavailable_ui'),'unresolved field presented as available'),
])
def test_semantic_negative(name,category,edit,reason):
    m,s=data();r=next(r for r in m['bindings'] if r['source_kind']==category);edit(r)
    with pytest.raises(v.FieldError,match=reason):v.validate(matrix=m,screens=s)

def test_missing_mapping():
    m,s=data();m['bindings'].pop()
    with pytest.raises(v.FieldError,match='missing or extra mapping'):v.validate(matrix=m,screens=s)

def test_duplicate_mapping():
    m,s=data();m['bindings'].append(copy.deepcopy(m['bindings'][0]))
    with pytest.raises(v.FieldError,match='duplicate mapping'):v.validate(matrix=m,screens=s)

def test_unapproved_screen():
    m,s=data();s['screens'][0]['production_exposure_approved']=True
    with pytest.raises(v.FieldError,match='unapproved production exposure screen'):v.validate(matrix=m,screens=s)
