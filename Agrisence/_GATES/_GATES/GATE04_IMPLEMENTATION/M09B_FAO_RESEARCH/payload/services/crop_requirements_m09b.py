"""M09B read-only direct FAO EcoCrop source extract, NOT crop suitability.

No numeric data from this module may be passed to Rule2 as thresholds.
"""
from __future__ import annotations
from pathlib import Path
import json, math, re
from hashlib import sha256
from typing import Any
from services.crop_catalog_m09 import CATALOG as M09A_PATH, PROFILES as ACTIVE_PROFILES, _registry as m09a_registry

BASE=Path(__file__).resolve().parents[1]
RESEARCH_FILE=BASE/'config'/'crop_requirements_m09b_research.json'
_URL=re.compile(r'^https://ecocrop\.apps\.fao\.org/ecocrop/srv/en/dataSheet\?id=([1-9][0-9]*)$')
_MIN_FIELDS={'temperature','soil_ph','rainfall','crop_cycle'}
_EXPECTED_SOURCE_SHA='e67e56fd74d567d0ff8e4bfd4e28f245010c972f39d96eedcc3f9698ffd510c8'
_EXPECTED_TAXA={
  'wheat': ('Triticum aestivum',2114), 'maize': ('Zea mays',2175),
  'potato': ('Solanum tuberosum',1971), 'pepper': ('Capsicum annuum',618),
  'eggplant': ('Solanum melongena',1965),
  'lettuce': ('Lactuca sativa var. capitata',1313),
  'onion': ('Allium cepa',364), 'faba_bean': ('Vicia faba',2146),
}

class EvidenceUnavailable(ValueError):
    pass

def _range(x, *, low=None, high=None):
    if not isinstance(x,list) or len(x)!=2 or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in x):
        raise EvidenceUnavailable('invalid_numeric_range')
    if x[0]>x[1] or (low is not None and x[0]<low) or (high is not None and x[1]>high):
        raise EvidenceUnavailable('out_of_bounds_range')

def _validate(path:Path, candidates_path:Path) -> dict:
    try:
        source_bytes=path.read_bytes()
        if sha256(source_bytes).hexdigest()!=_EXPECTED_SOURCE_SHA:
            raise EvidenceUnavailable('research_payload_hash_changed')
        raw=json.loads(source_bytes.decode('utf-8-sig'))
        research=m09a_registry(candidates_path)
    except (OSError,UnicodeError,json.JSONDecodeError,ValueError) as exc:
        raise EvidenceUnavailable('research_sources_unavailable') from exc
    if not isinstance(raw,dict) or raw.get('schema_version')!='m09b-ecocrop-source-extract-v1' or raw.get('status')!='source_extracted_research_only_not_approved_for_scoring':
        raise EvidenceUnavailable('invalid_schema_or_status')
    if raw.get('source_page')!='https://www.fao.org/land-water/resources/tools/databases/ecocrop/en':
        raise EvidenceUnavailable('source_provenance_changed')
    if not isinstance(raw.get('common_limitations'),list) or len(raw['common_limitations'])<5:
        raise EvidenceUnavailable('missing_limitations')
    rows=raw.get('crops')
    expected={x['crop_id'] for x in research['candidates']}
    if not isinstance(rows,dict) or set(rows)!=expected:
        raise EvidenceUnavailable('candidate_set_mismatch')
    ids=set()
    for crop_id,r in rows.items():
        if not isinstance(r,dict) or not isinstance(r.get('scientific_name'),str) or len(r['scientific_name'])<5:
            raise EvidenceUnavailable('invalid_taxon')
        if (r['scientific_name'],r.get('ecocrop_id'))!=_EXPECTED_TAXA.get(crop_id):
            raise EvidenceUnavailable('taxon_or_id_changed')
        ecid=r.get('ecocrop_id')
        if isinstance(ecid,bool) or not isinstance(ecid,int) or ecid<=0 or ecid in ids:
            raise EvidenceUnavailable('invalid_ecocrop_id')
        ids.add(ecid)
        m=_URL.fullmatch(str(r.get('datasheet_url','')))
        if not m or int(m.group(1))!=ecid:
            raise EvidenceUnavailable('invalid_source_url')
        if r.get('can_recommend') is not False or r.get('can_select') is not False or r.get('rule2_scoring_enabled') is not False or r.get('crop_specific_approval') is not False or r.get('review_status')!='needs_egypt_context_and_method_validation':
            raise EvidenceUnavailable('unauthorized_capability_promotion')
        if not isinstance(r.get('missing_for_egypt_activation'),list) or len(r['missing_for_egypt_activation'])<6:
            raise EvidenceUnavailable('missing_requirements_not_recorded')
        taxon_scope=r.get('taxonomy_scope')
        if taxon_scope not in ('species_name','cultivar_group_limited'):
            raise EvidenceUnavailable('invalid_taxonomic_scope')
        if crop_id=='lettuce' and (taxon_scope!='cultivar_group_limited' or r['scientific_name']!='Lactuca sativa var. capitata' or not r.get('taxonomy_caveat')):
            raise EvidenceUnavailable('lettuce_scope_broadened')
        q=r.get('requirements')
        if not isinstance(q,dict) or set(q)!=_MIN_FIELDS:
            raise EvidenceUnavailable('invalid_measurement_categories')
        for name,unit,low,high in (('temperature','degC',-100,100),('soil_ph','pH',0,14),('rainfall','mm',0,100000)):
            obj=q[name]
            if not isinstance(obj,dict) or obj.get('unit')!=unit:
                raise EvidenceUnavailable('invalid_units')
            _range(obj.get('optimal'),low=low,high=high)
            _range(obj.get('absolute'),low=low,high=high)
            if obj['absolute'][0]>obj['optimal'][0] or obj['optimal'][1]>obj['absolute'][1]:
                raise EvidenceUnavailable('optimal_outside_absolute')
        if q['rainfall'].get('time_basis')!='annual' or q['temperature'].get('time_basis')!='not_specified' or q['soil_ph'].get('measurement_method')!='not_specified':
            raise EvidenceUnavailable('measurement_context_changed')
        if q['crop_cycle'].get('unit')!='days':
            raise EvidenceUnavailable('invalid_cycle_unit')
        _range(q['crop_cycle'].get('range'),low=1,high=2000)
        forbidden={'score','score_pct','score_percent','verified_suitability','approved','suitability'}
        if forbidden.intersection(r) or forbidden.intersection(q):
            raise EvidenceUnavailable('unsafe_fields')
    return raw

def get_requirements(crop_id:str|None=None, *, evidence_path:Path|None=None, catalog_path:Path|None=None)->dict[str,Any]:
    raw=_validate(evidence_path or RESEARCH_FILE,catalog_path or M09A_PATH)
    if crop_id is not None and crop_id not in raw['crops']:
        raise KeyError('unknown_crop')
    rows=raw['crops'] if crop_id is None else {crop_id:raw['crops'][crop_id]}
    # Return deep copies to avoid mutation of cached file data. No scoring, inference or device access.
    return {'interface':'m09b_source_backed_crop_requirements_v2',
            'status':'research_only_not_validated_for_egypt',
            'crops':rows, 'source':raw['source_page'],
            'limitations':raw['common_limitations'],
            'candidate_count':len(rows),
            'new_recommendable_crops_activated':False,
            'score':None,'physical_command_sent':False,'simulation_command_sent':False,
            'model_inference_performed':False}
