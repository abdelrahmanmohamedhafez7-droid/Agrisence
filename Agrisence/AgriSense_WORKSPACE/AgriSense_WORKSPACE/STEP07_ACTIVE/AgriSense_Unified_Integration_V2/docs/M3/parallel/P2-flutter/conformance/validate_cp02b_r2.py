"""Partial R2 static checks; does not assert R2 completion. HTTP checks are in pytest."""
import json
from collections import Counter
from pathlib import Path
import validate_cp02b_r1a as r1a
import validate_cp02b_r1b as r1b
ROOT=Path(__file__).resolve().parent.parent

def validate():
    ctx=r1b.Context(ROOT)
    result={}
    for name in ('check_schema_package','check_contract_index','check_safety_boundaries','check_current_immutability','check_fixtures','check_field_ownership'):
        result[name]=getattr(r1b,name)(ctx)
    counts=r1a.validate(root=ROOT)
    matrix=ctx.read('contracts/SCREEN_FIELD_BINDING_MATRIX.json')['bindings']
    report=ctx.read('evidence/cp02b-r2/field-correction-report.json')
    historical=ctx.read('evidence/cp02b-r1b/field-resolution-report.json')['fields']
    keys={(x['screen_id'],x['mapping_key']) for x in historical}
    assert keys=={(x['screen_id'],x['mapping_key']) for x in report['fields']},'field report coverage differs'
    assert dict(counts)==report['counts'],'field report counts differ'
    for b in matrix:
        if b['source_kind']=='CURRENT_OBSERVED':
            fixture=ctx.read(b['evidence']); assert fixture['endpoint_id']==b['endpoint_id'] and fixture['method']==b['http_method'] and fixture['path']==b['mounted_path'],'observed endpoint mismatch'
            value=fixture['response']
            for seg in b['response_json_pointer'].split('/')[1:]:
                seg=seg.replace('~1','/').replace('~0','~');value=value[int(seg)] if isinstance(value,list) else value[seg]
            t={str:'string',dict:'object',list:'array',bool:'boolean',int:'integer',float:'number',type(None):'null'}[type(value)]
            assert t==b['observed_type'],'observed type mismatch'
            if 'http_status' in b: assert fixture['http_status']==b['http_status'],'observed status mismatch'
        if b['source_kind']=='CURRENT_SOURCE_DERIVED': assert b['verification']=='PINNED_SOURCE_ONLY_NOT_RUNTIME','source derived presented as observed'
    result['field_coverage']={'bindings':len(matrix),'counts':dict(counts),'correction_report_fields':len(keys)}
    result['verdict']='PARTIAL_NOT_QUALIFIED'
    return result

if __name__=='__main__': print(json.dumps(validate(),indent=2))
