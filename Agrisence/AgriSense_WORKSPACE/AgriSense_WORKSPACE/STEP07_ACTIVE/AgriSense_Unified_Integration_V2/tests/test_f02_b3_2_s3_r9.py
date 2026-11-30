"""R9 independent probes; evidence never conveys physical authority."""
import ast
import copy
from pathlib import Path
import pytest


def _literal_guard_calls(root, consumer):
    """Independent source-level call sites, excluding test/audit probes."""
    matches=[]
    for path in root.rglob('*.py'):
        if any(part in ('tests','tests_disease','docs','__pycache__') for part in path.parts):continue
        text=path.read_text(encoding='utf-8')
        if 'guard_consumer_evidence(' not in text:continue
        tree=ast.parse(text,filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node,ast.Call) or not node.args:continue
            if not isinstance(node.func,ast.Name) or node.func.id!='guard_consumer_evidence':continue
            arg=node.args[0]
            if isinstance(arg,ast.Constant) and arg.value==consumer:matches.append((str(path.relative_to(root)),node))
    return matches


def test_simulation_legacy_positional_aliases_are_direct_guard_only(monkeypatch):
    from preprocessing import feature_compatibility as c
    from services.rule4_simulation import simulation_irrigation_decision
    from test_f02_b3_2_s2_r1 import all_wrappers
    from rules.common import Reading
    root=Path(__file__).resolve().parents[1]
    calls=_literal_guard_calls(root,'rule4_simulation')
    assert len(calls)==1 and calls[0][0]=='services/rule4_simulation.py'
    call=calls[0][1];assert len(call.args)==1 and all(k.arg is not None for k in call.keywords)
    assert {'moisture','water_level'} <= {k.arg for k in call.keywords}
    evidence=all_wrappers()['MeasurementResult']
    seen=[]
    class Stop(Exception):pass
    def intercept(consumer,*args,**kwargs):
        seen.append((consumer,args,kwargs));raise Stop
    monkeypatch.setattr(c,'guard_consumer_evidence',intercept)
    with pytest.raises(Stop):
        simulation_irrigation_decision('tomato','vegetative','soil',evidence,None,{}, {},method='m')
    assert seen[0][0]=='rule4_simulation' and seen[0][1]==() and seen[0][2]['moisture'] is evidence
    monkeypatch.undo()
    for index,feature in ((3,'rule4.soil_moisture'),(4,'rule4.water_level')):
        for nested in (False,True):
            args=[None]*5;args[index]=Reading(evidence,'%VWC') if nested else evidence
            with pytest.raises(c.EvidenceNotEligible) as exc:c.guard_consumer_evidence('rule4_simulation',*args)
            assert exc.value.path==f'args[{index}]'+('.value' if nested else '')
            assert exc.value.decision.evidence is evidence and exc.value.decision.consumer_feature==feature
            assert not exc.value.decision.actuator_authorized
    # Public positional invocation is normalized by the real entry point guard.
    with pytest.raises(c.EvidenceNotEligible) as exc:
        simulation_irrigation_decision('tomato','vegetative','soil',evidence,None,{}, {},method='m')
    assert exc.value.path=='moisture' and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='rule4.soil_moisture'
    assert c._consumer_feature('rule4_simulation','args[5].value')=='rule4_simulation.unmapped_input'


def test_simulation_legacy_alias_accounting_mutation_detection():
    import re
    from preprocessing.feature_compatibility import _feature_matrix
    def check(matrix):
        aliases=[a for a in matrix['path_aliases'] if a['consumer']=='rule4_simulation']
        rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='rule4_simulation']
        historical={(r['path_pattern'],r['feature']) for r in rows}
        extras=[a for a in aliases if (a['pattern'],a['feature']) not in historical]
        assert len(extras)==2
        for index,feature in ((3,'rule4.soil_moisture'),(4,'rule4.water_level')):
            expected={f'args[{index}]',f'args[{index}].value'}
            for path in expected:
                hits=[a for a in extras if re.fullmatch(a['pattern'],path)]
                assert len(hits)==1 and hits[0]['feature']==feature
        return True
    m=copy.deepcopy(_feature_matrix());assert check(m)
    extra=next(a for a in m['path_aliases'] if a['consumer']=='rule4_simulation' and re.fullmatch(a['pattern'],'args[3]'))
    for mutation in ('missing','duplicate','wrong'):
        altered=copy.deepcopy(m);target=next(a for a in altered['path_aliases'] if a==extra)
        if mutation=='missing':altered['path_aliases'].remove(target)
        if mutation=='duplicate':altered['path_aliases'].append(copy.deepcopy(target))
        if mutation=='wrong':target['feature']='rule4.water_level'
        with pytest.raises(AssertionError):check(altered)
