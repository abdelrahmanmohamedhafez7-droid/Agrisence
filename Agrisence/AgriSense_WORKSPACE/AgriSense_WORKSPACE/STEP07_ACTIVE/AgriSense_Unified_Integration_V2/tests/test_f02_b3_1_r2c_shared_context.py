"""Shared in-process context: actual registry sources, not durable ingestion."""
from dataclasses import FrozenInstanceError, replace
from datetime import timedelta
import pytest
from iot import sensor_math_reference as m
from iot.f02_database import ProvisioningError
from iot.f02_managed_database import ManagedSimulation
from iot.f02_measurement_context import SimulationMeasurementContext
from iot.sensor_profile_catalog import ProfileAuthority, CurrentSourceBinding
from test_f02_b3_1_r1_math import T, source, result
from test_f02_b3_1_r2a_authority import PINS, PRINCIPAL, sessions, synthetic_registry_clock
from test_f02_b3_1_r2b_partial_dispatch import V3
from test_f02_b3_1_r2b_closure import V4, provision_v4
from test_f02_b3_1_r2c_partial_integration import V5, binding, config

V6=('f02-b3-1-r2c-authority-v6.json','08c45ddcaf9dddec7bcc5af192890438807218342e0355d51baba49a90d54d91')

def auth():return ProfileAuthority.from_packaged_history(PINS+(V3,V4,V5,V6))
def pins(a):
    names={'vpd':'r2c-sim-farm-plot-fao56_instantaneous_air_vpd','rule3':'r2c-sim-farm-plot-rule3_air_vpd_diagnostic','light':'r2bc-lux_ppfd_estimate','dli':'r2c-sim-bh1750-estimated-ppfd-dli','linear':'r2c-sim-linear-converted'}
    return tuple((alias,p.id,p.version,p.digest) for alias,id in names.items() for p in (a.historical_profile(id,'1'),))
def context(a,s,clock,**kw):
    bs=config(a)+(binding(a,'light','bh1750-high-mt69'),)
    return SimulationMeasurementContext(a,s,tenant='t',farm='farm',plot='plot',bindings=bs,policies=pins(a),policy_sources=(('light','light'),('linear','temperature')),clock=lambda:clock[0],**kw)

def sample(c,value=120):
    refs=c.capture({'light':(value,'good')});return c.estimate_light(refs['light'],policy='light')

def test_current_vpd_and_light_sources_are_registry_resolved(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim',require_b23=True) as lease:
        before=tuple(lease._conn.iterdump())
        with context(a,sessions(lease),clock) as c:
            r=c.evidence(c.current_vpd({'temperature':(68,'good'),'humidity':(60,'good')},policy='vpd'))
            assert r.calculation.value==pytest.approx(.935313,rel=1e-5)
            assert {v.role for v in r.sources}=={'temperature','humidity'} and len(r.calculation.inputs)==2
            light=c.evidence(sample(c));assert light.calculation.value==pytest.approx(2)
            assert light.sources[0].normalized.value==pytest.approx(100)
            assert light.sources[0].normalized.inputs[0].value==120
            assert [x.identity for x in light.calculation.transformations]==['bh1750_counts','lux_ppfd_estimate']
            assert light.calculation.transformations[0].profile.digest==light.sources[0].authority.profile.digest
            assert light.calculation.transformations[1].profile==light.policy
            assert light.classification=='experimental' and light.model_eligible is False and not light.scientifically_supported_physical_measurement
            with pytest.raises(FrozenInstanceError):light.classification='physical'
        assert tuple(lease._conn.iterdump())==before
    with ManagedSimulation(root,environment='sim',require_b23=True) as lease:
        with context(a,sessions(lease),clock) as c:assert c.evidence(sample(c)).calculation.value==pytest.approx(2)

def test_daily_full_partial_and_no_coverage_from_captured_light(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        before=tuple(lease._conn.iterdump())
        with context(a,sessions(lease),clock) as c:
            refs=[]
            for i in range(25):
                clock[0]=T+timedelta(hours=i);refs.append(sample(c))
            whole=c.evidence(c.daily_light(tuple(refs),policy='dli',local_date=T.date()))
            assert whole.calculation.result.value==pytest.approx(.1728) and whole.calculation.complete and whole.calculation.coverage==1
            assert len(whole.sources)==25 and len(whole.calculation.result.inputs)==25 and whole.classification=='experimental'
            partial=c.evidence(c.daily_light(tuple(refs[:12]),policy='dli',local_date=T.date()))
            assert not partial.calculation.complete and partial.calculation.coverage==pytest.approx(11/24)
            zero=c.evidence(c.daily_light((refs[0],refs[2]),policy='dli',local_date=T.date()))
            assert zero.calculation.result.value==0 and zero.calculation.coverage==0 and not zero.calculation.complete
        assert tuple(lease._conn.iterdump())==before

def test_foreign_forged_duplicate_and_closed_context(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        c=context(a,sessions(lease),clock);other=context(a,sessions(lease),clock)
        ref=sample(c);evidence=c.evidence(ref)
        for bad in (ref,evidence,evidence.calculation,object()):
            with pytest.raises(m.MeasurementRejected):other.estimate_light(bad,policy='light')
        with pytest.raises(m.MeasurementRejected,match='duplicate'):c.capture({'light':(120,'good')})
        with pytest.raises(m.MeasurementRejected):c.daily_light((ref,ref),policy='dli',local_date=T.date())
        c.close()
        with pytest.raises(m.MeasurementRejected,match='closed'):c.evidence(ref)
        other.close()

def test_exact_prior_fabricated_mq_history_cannot_enter_context(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    v=source('voltage',2.5,'V',sensor='MQ135',method='adc_calibrated')
    supply=source('voltage',5,'V',channel='supply',sensor='circuit',method='reference')
    load=source('resistance',10000,'ohm',channel='load',sensor='circuit',method='reference')
    fake=m.MeasurementResult('resistance',10000,'ohm','derived','supported',(v,supply,load),(m.TransformEvidence('mq135_load_divider','1',None,(),(0,1,2)),))
    with ManagedSimulation(root,environment='sim') as lease:
        with context(a,sessions(lease),clock) as c:
            with pytest.raises(m.MeasurementRejected):c.estimate_light(fake,policy='light')
            with pytest.raises(m.MeasurementRejected):c.daily_light((fake,object()),policy='dli',local_date=T.date())
        # MQ itself is not integrated; do not mistake lack of an entry point for closure.
        p=a.historical_profile('r2bc-mq135_gas_log_fit','1')
        with pytest.raises(m.MeasurementRejected,match='not integrated'):
            SimulationMeasurementContext(a,sessions(lease),tenant='t',farm='farm',plot='plot',bindings=(binding(a,'light','bh1750-high-mt69'),),policies=(('gas',p.id,p.version,p.digest),),clock=lambda:T)

@pytest.mark.parametrize('quality',['fault','stale','unknown'])
def test_bad_quality_never_captured(tmp_path,quality):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        with context(a,sessions(lease),clock) as c:
            with pytest.raises(m.MeasurementRejected):c.capture({'light':(120,quality)})
            assert c.evidence(sample(c)).calculation.value==2

def test_revoked_session_blocks_computation_but_not_historical_evidence(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        s=sessions(lease)
        with context(a,s,clock) as c:
            r1=sample(c);clock[0]+=timedelta(hours=1);r2=sample(c);old=c.evidence(r1)
            s.revoke_session(PRINCIPAL,'v4')
            assert c.evidence(r1)==old
            with pytest.raises((ProvisioningError,m.MeasurementRejected)):c.daily_light((r1,r2),policy='dli',local_date=T.date())
            with pytest.raises((ProvisioningError,m.MeasurementRejected)):c.capture({'light':(120,'good')})

def test_bounded_clock_and_history_rejects_foreign_and_reversal(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        with context(a,sessions(lease),clock,max_records=2,max_lifetime=timedelta(hours=1)) as c:
            sample(c)
            clock[0]=T+timedelta(minutes=1)
            with pytest.raises(m.MeasurementRejected,match='record limit'):c.capture({'light':(120,'good')})
            clock[0]=T-timedelta(seconds=1)
            with pytest.raises(m.MeasurementRejected,match='clock'):c.evidence(object())
            clock[0]=T+timedelta(hours=2)
            with pytest.raises(m.MeasurementRejected,match='lifetime'):c.evidence(object())

def test_role_swaps_scope_digest_and_saturation_rejected(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        with context(a,sessions(lease),clock) as c:
            with pytest.raises(m.MeasurementRejected):c.current_vpd({'temperature':(60,'good'),'humidity':(68,'stale')},policy='vpd')
            with pytest.raises(m.MeasurementRejected):c.capture({'light':(65535,'good')})
            assert c.evidence(sample(c)).calculation.value==2
        bad=replace(binding(a,'light','bh1750-high-mt69'),profile_digest='0'*64)
        with SimulationMeasurementContext(a,sessions(lease),tenant='t',farm='farm',plot='plot',bindings=(bad,),policies=pins(a),clock=lambda:T) as c:
            with pytest.raises(m.MeasurementRejected):c.capture({'light':(120,'good')})

def test_mixed_history_rejects_different_source_profile(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        b1=binding(a,'light','bh1750-high-mt69');b2=binding(a,'light2','bh1750-high2-mt69')
        with SimulationMeasurementContext(a,sessions(lease),tenant='t',farm='farm',plot='plot',bindings=(b1,b2),policies=pins(a),policy_sources=(('light','light'),('light','light2')),clock=lambda:clock[0]) as c:
            r1=c.estimate_light(c.capture({'light':(120,'good')})['light'],policy='light')
            clock[0]+=timedelta(hours=1)
            r2=c.estimate_light(c.capture({'light2':(120,'good')})['light2'],policy='light')
            with pytest.raises(m.MeasurementRejected,match='mixed captured authority'):c.daily_light((r1,r2),policy='dli',local_date=T.date())

def test_session_replacement_and_binding_supersession_do_not_relabel(tmp_path):
    from iot.f02_registry import Registry, SyntheticAdministrator, Binding
    from test_f02_b3_1_r2a_authority import channel
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        s=sessions(lease)
        with context(a,s,clock) as c:
            r1=sample(c);clock[0]+=timedelta(hours=1);r2=sample(c);old=c.evidence(r1)
            s.reconnect(PRINCIPAL,'boot','replacement')
            with pytest.raises((ProvisioningError,m.MeasurementRejected)):c.daily_light((r1,r2),policy='dli',local_date=T.date())
            assert c.evidence(r1)==old and old.sources[0].authority.session_id=='v4'
            reg=Registry(lease,administrator=SyntheticAdministrator())
            reg.activate_binding('n',Binding(channels=(channel('2'),)))
            with pytest.raises((ProvisioningError,m.MeasurementRejected)):c.capture({'light':(120,'good')})
            assert c.evidence(r1).sources[0].authority.binding_revision==4

def test_profile_retirement_new_authority_cannot_capture(tmp_path,monkeypatch):
    import json
    from pathlib import Path
    from test_f02_b3_1_r2a_authority import package
    root=provision_v4(tmp_path);a=auth();clock=[T]
    docs=[json.loads((Path('config/sensor_reference_profiles')/file).read_text()) for file,_ in PINS+(V3,V4,V5,V6)]
    for state in docs[-1]['profile_states']:
        if state['id']=='bh1750-high-mt69':state['state']='retired'
    docs[-1]['bindings']=[b for b in docs[-1]['bindings'] if b['profile_id']!='bh1750-high-mt69']
    retired=ProfileAuthority.from_packaged_history(package(tmp_path,monkeypatch,docs))
    with ManagedSimulation(root,environment='sim') as lease:
        # Retained immutable records do not become a current authorization.
        with SimulationMeasurementContext(retired,sessions(lease),tenant='t',farm='farm',plot='plot',bindings=(binding(a,'light','bh1750-high-mt69'),),policies=pins(a),clock=lambda:T) as c:
            with pytest.raises(m.MeasurementRejected):c.capture({'light':(120,'good')})

def test_vpd_capture_and_computation_use_one_read_transaction(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        calls=[];lease._conn.set_trace_callback(calls.append)
        with context(a,sessions(lease),clock) as c:
            assert c.evidence(c.current_vpd({'temperature':(68,'good'),'humidity':(60,'good')},policy='vpd')).calculation.value==pytest.approx(.935313,rel=1e-5)
        lease._conn.set_trace_callback(None)
        assert sum(x.strip().upper()=='BEGIN' for x in calls)==1
        assert sum(x.strip().upper()=='COMMIT' for x in calls)==1

def test_current_synthetic_linear_calibration_uses_captured_temperature(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        with context(a,sessions(lease),clock) as c:
            ref=c.capture({'temperature':(68,'good')})['temperature']
            evidence=c.evidence(c.calibrate_current(ref,policy='linear'))
            assert evidence.calculation.value==41
            assert evidence.calculation.inputs[0].value==68 and evidence.sources[0].normalized.value==20
            assert evidence.calculation.transformations[-1].profile==evidence.policy
            assert evidence.classification=='synthetic' and evidence.model_eligible is False
            fake=result('air_temperature',20,'°C')
            with pytest.raises(m.MeasurementRejected):c.calibrate_current(fake,policy='linear')
            with pytest.raises(m.MeasurementRejected):c.estimate_light(ref,policy='light')

def test_current_scope_and_foreign_context_history_rejected(tmp_path):
    from iot.f02_sessions import SyntheticPrincipal
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        s=sessions(lease);b=binding(a,'light','bh1750-high-mt69')
        for wrong in (replace(b,principal=SyntheticPrincipal('other','principal',1)),replace(b,node='other')):
            with SimulationMeasurementContext(a,s,tenant='t',farm='farm',plot='plot',bindings=(wrong,),policies=pins(a),policy_sources=(('light','light'),),clock=lambda:clock[0]) as bad:
                with pytest.raises((ProvisioningError,m.MeasurementRejected)):bad.capture({'light':(120,'good')})
        with context(a,s,clock) as c1,context(a,s,clock) as c2:
            one=sample(c1);two=sample(c2)
            clock[0]+=timedelta(hours=1);three=sample(c1)
            with pytest.raises(m.MeasurementRejected):c1.daily_light((two,three),policy='dli',local_date=T.date())
            assert c1.evidence(one).sources[0].authority.tenant=='t'

def test_capture_cannot_relabel_a_historical_time(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        with context(a,sessions(lease),clock) as c:
            r=sample(c);clock[0]+=timedelta(hours=1);new=sample(c)
            assert c.evidence(r).sources[0].normalized.inputs[0].observed_at==T
            assert c.evidence(new).sources[0].normalized.inputs[0].observed_at==clock[0]
            with pytest.raises(TypeError):c.capture({'light':(120,'good')},observed_at=T)
