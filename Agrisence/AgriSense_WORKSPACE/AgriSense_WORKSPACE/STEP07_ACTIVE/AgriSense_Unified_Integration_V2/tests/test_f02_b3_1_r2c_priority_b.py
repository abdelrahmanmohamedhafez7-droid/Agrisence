"""Priority B bounded integration: synthetic MQ and managed ambient evidence."""
from dataclasses import FrozenInstanceError
import pytest
from iot import sensor_math_reference as m
from iot.f02_database import ProvisioningError
from iot.f02_managed_database import ManagedSimulation
from iot.f02_measurement_context import SimulationMeasurementContext, MQHarnessConfig, MQCircuitEvidence
from iot.sensor_profile_catalog import ProfileAuthority
from test_f02_b3_1_r1_math import T, source
from test_f02_b3_1_r2a_authority import PINS, PRINCIPAL, sessions, synthetic_registry_clock
from test_f02_b3_1_r2b_partial_dispatch import V3
from test_f02_b3_1_r2b_closure import V4, provision_v4
from test_f02_b3_1_r2c_partial_integration import V5, config
from test_f02_b3_1_r2c_shared_context import V6, pins

V7=('f02-b3-1-r2c-authority-v7.json','ba9e17a4cd897d233435d591e32283bec3ddf8e6031e88b06fed8cd79c00c6bb')
MQ=('f02-r2c-synthetic-mq-harness-v1.json','028c56e04df790c936e5735c001f1692fa4f89c1cb9113806e40ecf6198baa02')

def auth():return ProfileAuthority.from_packaged_history(PINS+(V3,V4,V5,V6,V7))
def mq_config():return MQHarnessConfig.from_packaged(MQ[0],expected_sha256=MQ[1])
def context(a,s,clock,**kw):
    values=[]
    for alias,pid in (('divider','r2bc-mq135_load_divider'),('gas','r2c-sim-mq135-gas-converted')):
        p=a.historical_profile(pid,'1');values.append((alias,p.id,p.version,p.digest))
    return SimulationMeasurementContext(a,s,tenant='t',farm='farm',plot='plot',bindings=config(a),policies=pins(a)+tuple(values),mq_config=mq_config(),clock=lambda:clock[0],**kw)

def test_mq_valid_circuit_and_gas_with_managed_ambient(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim',require_b23=True) as lease:
        before=tuple(lease._conn.iterdump())
        with context(a,sessions(lease),clock) as c:
            ambient=c.capture({'temperature':(68,'good'),'humidity':(50,'good')})
            adc=c.capture_mq_voltage(2.5,'good')
            rs=c.mq_resistance(adc);resistance=c.evidence(rs)
            assert resistance.calculation.value==10000
            circ=resistance.context_details[0];assert type(circ) is MQCircuitEvidence
            assert circ.supply_projection.value==5 and circ.load_projection.value==10000
            assert circ.config.data['circuit']['identity']=='internal:synthetic-circuit'
            assert resistance.sources[0].authority is circ.config
            assert resistance.sources[0].normalized.inputs[0].profile.digest==MQ[1]
            gas=c.evidence(c.mq_experimental_gas(rs,ambient['temperature'],ambient['humidity']))
            assert gas.calculation.value==pytest.approx(100) and gas.classification=='experimental'
            assert gas.calculation.model_eligible is False and not gas.scientifically_supported_physical_measurement
            assert [x.role for x in gas.sources]==['mq_voltage','temperature','humidity']
            assert gas.calculation.inputs==(resistance.calculation.inputs+gas.sources[1].normalized.inputs+gas.sources[2].normalized.inputs)
            assert gas.context_details[0] is circ and gas.context_details[1] is resistance.calculation
            assert gas.calculation.transformations[0].identity=='mq135_load_divider'
            assert gas.calculation.transformations[0].profile==resistance.policy
            assert gas.calculation.transformations[-1].identity=='mq135_gas_log_fit' and gas.calculation.transformations[-1].profile==gas.policy
            assert gas.sources[1].authority.channel=='bme280-air_temperature-f' and gas.sources[2].authority.channel=='bme280-relative_humidity-percent'
            with pytest.raises(FrozenInstanceError):circ.load_projection=None
        assert tuple(lease._conn.iterdump())==before

def fake_prior_history():
    v=source('voltage',2.5,'V',sensor='MQ135',method='adc_calibrated')
    supply=source('voltage',5,'V',channel='supply',sensor='circuit',method='reference')
    load=source('resistance',10000,'ohm',channel='load',sensor='circuit',method='reference')
    return m.MeasurementResult('resistance',10000,'ohm','derived','supported',(v,supply,load),(m.TransformEvidence('mq135_load_divider','1',None,(),(0,1,2)),))

def test_fabricated_divider_rejected_by_actual_gas_entry_point(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        with context(a,sessions(lease),clock) as c,context(a,sessions(lease),clock) as other:
            ambient=c.capture({'temperature':(68,'good'),'humidity':(50,'good')})
            foreign=other.mq_resistance(other.capture_mq_voltage(2.5,'good'))
            for fake in (fake_prior_history(),foreign,object()):
                with pytest.raises(m.MeasurementRejected,match='foreign or fabricated'):c.mq_experimental_gas(fake,ambient['temperature'],ambient['humidity'])
            with pytest.raises(m.MeasurementRejected):c.mq_resistance(fake_prior_history())
            good=c.mq_resistance(c.capture_mq_voltage(2.5,'good'))
            with pytest.raises(m.MeasurementRejected,match='ambient'):c.mq_experimental_gas(good,ambient['humidity'],ambient['temperature'])
            assert c.evidence(c.mq_experimental_gas(good,ambient['temperature'],ambient['humidity'])).calculation.value==pytest.approx(100)

@pytest.mark.parametrize('value,quality',[(2.5,'stale'),(2.5,'fault'),(2.5,'unknown'),(-1,'good'),(6,'good'),(True,'good'),(float('nan'),'good')])
def test_mq_bad_voltage_quality_or_domain_rejected(tmp_path,value,quality):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        with context(a,sessions(lease),clock) as c:
            with pytest.raises(m.MeasurementRejected):c.capture_mq_voltage(value,quality)
            assert c.evidence(c.mq_resistance(c.capture_mq_voltage(2.5,'good'))).calculation.value==10000

def test_mq_outside_divider_or_ambient_and_revocation(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        s=sessions(lease)
        with context(a,s,clock) as c:
            adc=c.capture_mq_voltage(0,'good')
            with pytest.raises(m.MeasurementRejected):c.mq_resistance(adc)
        with context(a,s,clock) as c:
            ambient=c.capture({'temperature':(68,'good'),'humidity':(50,'good')})
            rs=c.mq_resistance(c.capture_mq_voltage(2.5,'good'))
            s.revoke_session(PRINCIPAL,'v4')
            with pytest.raises((m.MeasurementRejected,ProvisioningError)):c.mq_experimental_gas(rs,ambient['temperature'],ambient['humidity'])
            assert c.evidence(rs).calculation.value==10000

def test_mq_config_digest_and_scope_enforced(tmp_path):
    with pytest.raises(m.MeasurementRejected,match='digest'):MQHarnessConfig.from_packaged(MQ[0],expected_sha256='0'*64)
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        ps=[]
        for alias,pid in (('divider','r2bc-mq135_load_divider'),('gas','r2c-sim-mq135-gas-converted')):
            p=a.historical_profile(pid,'1');ps.append((alias,p.id,p.version,p.digest))
        with pytest.raises(m.MeasurementRejected,match='scope'):SimulationMeasurementContext(a,sessions(lease),tenant='other',farm='farm',plot='plot',bindings=config(a),policies=pins(a)+tuple(ps),mq_config=mq_config(),clock=lambda:T)

from datetime import timedelta
from iot.f02_measurement_context import CounterRunConfig, CounterRunEvidence
from iot.f02_registry import Registry, SyntheticAdministrator, Binding, ChannelBinding
from iot.sensor_profile_catalog import CurrentSourceBinding

COUNTER=('f02-r2c-synthetic-counter-run-v1.json','dd0930d20b9a4ef6f152ba3ae3836081a85d48cd927a6ccbe0956c76861ca740')

def counter_config():return CounterRunConfig.from_packaged(COUNTER[0],expected_sha256=COUNTER[1])
def provision_counter(tmp_path):
    root=provision_v4(tmp_path)
    with ManagedSimulation(root,environment='sim') as lease:
        r=Registry(lease,administrator=SyntheticAdministrator())
        ch=ChannelBinding('synthetic-counter','farm','plot',hardware_inventory_ref='synthetic-counter-1',measurement_type='flow_pulses',native_unit='count',canonical_unit='count',method='counter',profile_id='r2c-synthetic-counter',profile_version='1',verification_status='synthetic',telemetry=True)
        assert r.activate_binding('n',Binding(channels=(ch,)))==5
        sessions(lease).reconnect(PRINCIPAL,'boot','counter-session')
    return root

def counter_context(a,s,clock):
    p=a.historical_profile('r2c-synthetic-counter','1')
    binding=CurrentSourceBinding('counter',PRINCIPAL,'counter-session','n',5,'synthetic-counter',p.id,p.version,p.digest)
    ps=[]
    for alias,pid in (('counter_delta','r2bc-same_boot_counter_delta'),('volume','r2bc-pulse_volume'),('flow','r2bc-pulse_flow')):
        p=a.historical_profile(pid,'1');ps.append((alias,p.id,p.version,p.digest))
    return SimulationMeasurementContext(a,s,tenant='t',farm='farm',plot='plot',bindings=(binding,),policies=tuple(ps),counter_config=counter_config(),clock=lambda:clock[0])

def test_managed_counter_wrap_volume_flow_exact_run(tmp_path):
    root=provision_counter(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim',require_b23=True) as lease:
        before=tuple(lease._conn.iterdump())
        with counter_context(a,sessions(lease),clock) as c:
            previous=c.capture({'counter':(98,'good')})['counter'];clock[0]+=timedelta(seconds=60)
            current=c.capture({'counter':(2,'good')})['counter'];delta=c.counter_delta(previous,current)
            d=c.evidence(delta);assert d.calculation.value==4
            assert isinstance(d.context_details[0],CounterRunEvidence) and d.context_details[0].boot_id=='boot'
            assert d.sources[0].authority.binding_revision==5 and d.sources[0].authority.channel=='synthetic-counter'
            assert d.calculation.inputs==tuple(x.normalized.inputs[0] for x in d.sources)
            volume=c.evidence(c.counter_flow(delta,quantity='volume'));flow=c.evidence(c.counter_flow(delta,quantity='flow'))
            assert volume.calculation.value==20 and volume.calculation.unit=='mL'
            assert flow.calculation.value==20 and flow.calculation.unit=='mL/min'
            assert volume.calculation.transformations[-1].profile==volume.policy and flow.calculation.transformations[-1].profile==flow.policy
            assert volume.context_details[0] is d.context_details[0] and volume.context_details[1] is d.calculation
            assert not volume.model_eligible and not flow.model_eligible
        assert tuple(lease._conn.iterdump())==before

@pytest.mark.parametrize('before,after,seconds',[(98,3,60),(98,2,61),(50,2,60),(2,98,60),(98,98,60)])
def test_counter_rejects_unapproved_wrap_reset_and_interval(tmp_path,before,after,seconds):
    root=provision_counter(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        with counter_context(a,sessions(lease),clock) as c:
            p=c.capture({'counter':(before,'good')})['counter'];clock[0]+=timedelta(seconds=seconds)
            q=c.capture({'counter':(after,'good')})['counter']
            with pytest.raises(m.MeasurementRejected,match='run evidence'):c.counter_delta(p,q)
            with pytest.raises(TypeError):c.counter_delta(p,q,classification='confirmed_single_wrap')

def test_counter_fault_duplicate_foreign_and_session_replacement(tmp_path):
    root=provision_counter(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        s=sessions(lease)
        with counter_context(a,s,clock) as c,counter_context(a,s,clock) as other:
            with pytest.raises(m.MeasurementRejected):c.capture({'counter':(98,'fault')})
            p=c.capture({'counter':(98,'good')})['counter']
            with pytest.raises(m.MeasurementRejected,match='duplicate'):c.capture({'counter':(98,'good')})
            foreign=other.capture({'counter':(98,'good')})['counter']
            clock[0]+=timedelta(seconds=60);q=c.capture({'counter':(2,'good')})['counter']
            with pytest.raises(m.MeasurementRejected,match='foreign'):c.counter_delta(foreign,q)
            old=c.evidence(p);s.reconnect(PRINCIPAL,'boot','other-session')
            with pytest.raises((m.MeasurementRejected,ProvisioningError)):c.counter_delta(p,q)
            assert c.evidence(p)==old

def test_counter_config_digest_pin_enforced():
    with pytest.raises(m.MeasurementRejected,match='digest'):CounterRunConfig.from_packaged(COUNTER[0],expected_sha256='0'*64)

from iot.f02_measurement_context import SwitchHarnessConfig, SwitchDiagnostic
SWITCH=('f02-r2c-synthetic-switch-harness-v1.json','57ee3a5b5f2168d831be89fe0f00838cb527c94d06298cb1e293810f9b131c76')
def switches_config():return SwitchHarnessConfig.from_packaged(SWITCH[0],expected_sha256=SWITCH[1])
def switch_context(a,s,clock):
    p=a.historical_profile('r2c-sim-independent-switches','1')
    return SimulationMeasurementContext(a,s,tenant='t',farm='farm',plot='plot',bindings=config(a),policies=(('switches',p.id,p.version,p.digest),),switch_config=switches_config(),clock=lambda:clock[0])

@pytest.mark.parametrize('low,high,logical',[(False,True,'below_low'),(True,True,'between_levels'),(True,False,'above_high'),(False,False,'contradiction')])
def test_uncommissioned_switch_combinations_are_diagnostic_only(tmp_path,low,high,logical):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        before=tuple(lease._conn.iterdump())
        with switch_context(a,sessions(lease),clock) as c:
            inputs=c.capture_switches({'low':(low,'good'),'high':(high,'ok')})
            out=c.evidence(c.interpret_switches(inputs['low'],inputs['high']))
            assert out.calculation.value=='uncommissioned' and out.classification=='uncommissioned'
            diag=out.context_details[0];assert type(diag) is SwitchDiagnostic and diag.logical_test_state==logical
            assert diag.physically_commissioned is False and diag.pump_authorized is False
            assert out.calculation.inputs==tuple(x.normalized for x in out.sources) and not out.model_eligible
            assert out.sources[0].authority is diag.config and out.sources[0].normalized.quality=='good'
            with pytest.raises(m.MeasurementRejected):c.interpret_switches(inputs['high'],inputs['low'])
        assert tuple(lease._conn.iterdump())==before

@pytest.mark.parametrize('low,high',[(None,True),(False,None),(1,True),(False,'true')])
def test_missing_or_invalid_switch_readings_rejected(tmp_path,low,high):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        with switch_context(a,sessions(lease),clock) as c:
            with pytest.raises(m.MeasurementRejected):c.capture_switches({'low':(low,'good'),'high':(high,'good')})
            with pytest.raises(m.MeasurementRejected):c.capture_switches({'low':(True,'fault'),'high':(False,'good')})
            with pytest.raises(m.MeasurementRejected):c.capture_switches({'low':(True,'good')})

def test_switch_config_scope_and_reference_rejection(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T];p=a.historical_profile('r2c-sim-independent-switches','1')
    with pytest.raises(m.MeasurementRejected,match='digest'):SwitchHarnessConfig.from_packaged(SWITCH[0],expected_sha256='0'*64)
    with ManagedSimulation(root,environment='sim') as lease:
        with pytest.raises(m.MeasurementRejected,match='scope'):SimulationMeasurementContext(a,sessions(lease),tenant='other',farm='farm',plot='plot',bindings=config(a),policies=(('switches',p.id,p.version,p.digest),),switch_config=switches_config(),clock=lambda:T)
        with switch_context(a,sessions(lease),clock) as c,switch_context(a,sessions(lease),clock) as other:
            refs=c.capture_switches({'low':(True,'good'),'high':(True,'good')})
            foreign=other.capture_switches({'low':(True,'good'),'high':(True,'good')})
            with pytest.raises(m.MeasurementRejected):c.interpret_switches(foreign['low'],refs['high'])
            with pytest.raises(m.MeasurementRejected):c.interpret_switches(source('float_switch',True,'boolean'),refs['high'])

from iot.f02_measurement_context import ReferenceRunConfig, ReferenceRunEvidence
from test_f02_b3_1_r2c_partial_integration import binding
LINEAR_RUN=('f02-r2c-synthetic-linear-reference-run-v1.json','3bf89305c97a12b4f5bfedf7022eeeaaff095c0b2a8810c04343c7c6f24a67c1')
FLOW_RUN=('f02-r2c-synthetic-flow-reference-run-v1.json','b6868240a9f6c38865151db40fc19544536d103731416399224be895bc8d1626')

def reference_context(a,s,clock,run):
    cfg=ReferenceRunConfig.from_packaged(run[0],expected_sha256=run[1]);d=cfg.data;src=d['source'];p=a.historical_profile(d['policy']['id'],'1')
    session='v4' if d['kind']=='linear' else 'flow-session'
    b=CurrentSourceBinding('cal_source',PRINCIPAL,session,src['node'],src['binding_revision'],src['channel'],src['profile']['id'],src['profile']['version'],src['profile']['digest'])
    return SimulationMeasurementContext(a,s,tenant='t',farm='farm',plot='plot',bindings=(b,),policies=(('fit',p.id,p.version,p.digest),),reference_config=cfg,clock=lambda:clock[0])

def test_trusted_linear_reference_fit_with_paired_instrument(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        before=tuple(lease._conn.iterdump())
        with reference_context(a,sessions(lease),clock,LINEAR_RUN) as c:
            pairs=[]
            for i in range(3):
                clock[0]=T+timedelta(seconds=i)
                source_ref=c.capture({'cal_source':(i+1,'good')})['cal_source']
                reference_ref=c.capture_reference(2*(i+1)+1,'good')
                pairs.append((source_ref,reference_ref))
            out=c.evidence(c.fit_linear_reference(tuple(pairs)))
            f=out.calculation.result
            assert f.fit.slope==pytest.approx(2) and f.fit.intercept==pytest.approx(1)
            assert f.fit.rmse==pytest.approx(0) and f.fit.residuals==pytest.approx((0,0,0))
            assert len(f.points)==3 and len(out.sources)==6 and type(out.context_details[0]) is ReferenceRunEvidence
            assert f.instrument_reference=='internal:synthetic-thermometer' and out.policy==out.calculation.profile
            assert not out.model_eligible and not out.scientifically_supported_physical_measurement
            with pytest.raises(m.MeasurementRejected):c.fit_linear_reference(tuple((b,a) for a,b in pairs))
            with pytest.raises(m.MeasurementRejected):c.fit_linear_reference(((m.CalibrationPoint(f.points[0].input,f.points[0].reference),pairs[0][1]),)+tuple(pairs[1:]))
        assert tuple(lease._conn.iterdump())==before

def provision_flow_fit(tmp_path):
    root=provision_counter(tmp_path)
    with ManagedSimulation(root,environment='sim') as lease:
        r=Registry(lease,administrator=SyntheticAdministrator())
        ch=ChannelBinding('synthetic-ref-pulse','farm','plot',hardware_inventory_ref='synthetic-flow-run-1',measurement_type='flow_pulses',native_unit='count',canonical_unit='count',method='reference_run',profile_id='r2c-synthetic-flow-run-pulse',profile_version='1',verification_status='synthetic',telemetry=True)
        assert r.activate_binding('n',Binding(channels=(ch,)))==6
        sessions(lease).reconnect(PRINCIPAL,'boot','flow-session')
    return root

def test_trusted_flow_reference_run_fit(tmp_path):
    root=provision_flow_fit(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        before=tuple(lease._conn.iterdump())
        with reference_context(a,sessions(lease),clock,FLOW_RUN) as c:
            clock[0]+=timedelta(seconds=60)
            pulse=c.capture({'cal_source':(100,'good')})['cal_source'];volume=c.capture_reference(500,'good')
            out=c.evidence(c.fit_flow_reference(pulse,volume));f=out.calculation.result
            assert f.pulses_per_litre==200 and f.pulse_reference.value==100 and f.volume_reference.value==500
            assert f.run.start==T and f.run.end==clock[0] and f.run.run_id=='internal:synthetic-volume-run'
            assert out.context_details[0].config.digest==FLOW_RUN[1] and not out.model_eligible
            with pytest.raises(m.MeasurementRejected):c.fit_flow_reference(volume,pulse)
            with pytest.raises(TypeError):c.fit_flow_reference(pulse,volume,run=f.run)
        assert tuple(lease._conn.iterdump())==before

def test_reference_fixture_substitution_and_run_timing_rejected(tmp_path):
    root=provision_flow_fit(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        with reference_context(a,sessions(lease),clock,FLOW_RUN) as c,reference_context(a,sessions(lease),clock,FLOW_RUN) as other:
            with pytest.raises(m.MeasurementRejected):c.capture_reference(500,'good')
            clock[0]+=timedelta(seconds=60)
            with pytest.raises(m.MeasurementRejected):c.capture_reference(999,'good')
            with pytest.raises(m.MeasurementRejected):c.capture_reference(500,'stale')
            pulse=c.capture({'cal_source':(101,'good')})['cal_source'];reference=c.capture_reference(500,'good')
            foreign=other.capture_reference(500,'good')
            with pytest.raises(m.MeasurementRejected):c.fit_flow_reference(pulse,foreign)
            with pytest.raises(m.MeasurementRejected,match='pair/run'):c.fit_flow_reference(pulse,reference)

def test_reference_config_pin_rejected():
    with pytest.raises(m.MeasurementRejected,match='digest'):ReferenceRunConfig.from_packaged(FLOW_RUN[0],expected_sha256='0'*64)

def replacement_channels():
    return (
        ChannelBinding('bme280-air_temperature-c','farm','plot',hardware_inventory_ref='synthetic-BME280-1',measurement_type='air_temperature',native_unit='°C',canonical_unit='°C',method='driver_compensated',profile_id='bme280-air_temperature-c',profile_version='1',verification_status='synthetic',telemetry=True),
        ChannelBinding('bh1750-high-mt69','farm','plot',hardware_inventory_ref='synthetic-BH1750-1',measurement_type='illuminance',native_unit='count',canonical_unit='lux',method='raw_register',profile_id='bh1750-high-mt69',profile_version='1',verification_status='synthetic',telemetry=True))

def replacement_context(a,s,clock,rev,session):
    t=a.historical_profile('bme280-air_temperature-c','1');l=a.historical_profile('bh1750-high-mt69','1')
    bs=(CurrentSourceBinding('temperature',PRINCIPAL,session,'n',rev,'bme280-air_temperature-c',t.id,t.version,t.digest),CurrentSourceBinding('light',PRINCIPAL,session,'n',rev,'bh1750-high-mt69',l.id,l.version,l.digest))
    p1=a.historical_profile('r2c-sim-linear-converted','1');p2=a.historical_profile('r2c-sim-linear-converted','2')
    return SimulationMeasurementContext(a,s,tenant='t',farm='farm',plot='plot',bindings=bs,policies=(('v1',p1.id,p1.version,p1.digest),('v2',p2.id,p2.version,p2.digest)),policy_sources=(('v1','temperature'),('v2','temperature')),clock=lambda:clock[0])

def test_changed_coefficient_binding_replacement_and_optional_removal(tmp_path):
    from test_f02_b3_1_r2c_shared_context import auth as auth_v6
    root=provision_flow_fit(tmp_path);a=auth();clock=[T];old_v1=auth_v6().historical_profile('r2c-sim-linear-converted','1')
    v1=a.historical_profile(old_v1.id,'1');v2=a.historical_profile(old_v1.id,'2')
    assert old_v1.digest==v1.digest and v1.digest!=v2.digest and v1.parameters['factor']['value']==2 and v2.parameters['factor']['value']==3
    with ManagedSimulation(root,environment='sim') as lease:
        r=Registry(lease,administrator=SyntheticAdministrator());s=sessions(lease)
        assert r.activate_binding('n',Binding(channels=replacement_channels()))==7;s.reconnect(PRINCIPAL,'boot','replacement-v1')
        with replacement_context(a,s,clock,7,'replacement-v1') as old:
            raw=old.capture({'temperature':(20,'good')})['temperature']
            with pytest.raises(m.MeasurementRejected,match='assignment'):old.calibrate_current(raw,policy='v2')
            previous=old.evidence(old.calibrate_current(raw,policy='v1'))
            assert previous.calculation.value==41 and previous.policy.version=='1' and previous.policy.digest==v1.digest
            assert previous.sources[0].authority.binding_revision==7
            assert r.activate_binding('n',Binding(channels=replacement_channels()))==8
            clock[0]+=timedelta(seconds=1)
            with pytest.raises((ProvisioningError,m.MeasurementRejected)):old.capture({'temperature':(20,'good')})
            assert previous.calculation.value==41 and previous.policy.digest==v1.digest
        s.reconnect(PRINCIPAL,'boot','replacement-v2')
        with replacement_context(a,s,clock,8,'replacement-v2') as new:
            raw=new.capture({'temperature':(20,'good')})['temperature']
            with pytest.raises(m.MeasurementRejected,match='assignment'):new.calibrate_current(raw,policy='v1')
            after=new.evidence(new.calibrate_current(raw,policy='v2'))
            assert after.calculation.value==61 and after.policy.version=='2' and after.policy.digest==v2.digest
            assert after.sources[0].authority.binding_revision==8 and previous.calculation.value==41
            r.transition_capability('n',8,kind='channel',target='suspended',channel_id='bh1750-high-mt69')
            clock[0]+=timedelta(seconds=1)
            with pytest.raises((ProvisioningError,m.MeasurementRejected)):new.capture({'temperature':(20,'good')})
        s.reconnect(PRINCIPAL,'boot','after-light-suspend')
        with replacement_context(a,s,clock,8,'after-light-suspend') as surviving:
            with pytest.raises((ProvisioningError,m.MeasurementRejected)):surviving.capture({'light':(120,'good')})
            raw=surviving.capture({'temperature':(20,'good')})['temperature']
            assert surviving.evidence(surviving.calibrate_current(raw,policy='v2')).calculation.value==61
        assert previous.calculation.value==41 and previous.sources[0].authority.session_id=='replacement-v1'

def test_dli_rejects_consistent_wrong_estimation_policy_and_mixed_history(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    b=binding(a,'light','bh1750-high-mt69');dli=a.historical_profile('r2c-sim-bh1750-estimated-ppfd-dli','1');good=a.historical_profile('r2bc-lux_ppfd_estimate','1');other=a.historical_profile('r2c-sim-alternate-ppfd','1')
    ps=tuple((alias,p.id,p.version,p.digest) for alias,p in (('dli',dli),('good',good),('wrong',other)))
    with ManagedSimulation(root,environment='sim') as lease:
        with SimulationMeasurementContext(a,sessions(lease),tenant='t',farm='farm',plot='plot',bindings=(b,),policies=ps,policy_sources=(('good','light'),('wrong','light')),clock=lambda:clock[0]) as c:
            source1=c.capture({'light':(120,'good')})['light'];good1=c.estimate_light(source1,policy='good');wrong1=c.estimate_light(source1,policy='wrong')
            clock[0]+=timedelta(hours=1)
            source2=c.capture({'light':(120,'good')})['light'];good2=c.estimate_light(source2,policy='good');wrong2=c.estimate_light(source2,policy='wrong')
            assert c.evidence(wrong1).calculation.value==pytest.approx(3)
            with pytest.raises(m.MeasurementRejected,match='estimation policy mismatch'):c.daily_light((wrong1,wrong2),policy='dli',local_date=T.date())
            with pytest.raises(m.MeasurementRejected,match='estimation policy mismatch'):c.daily_light((good1,wrong2),policy='dli',local_date=T.date())
            out=c.evidence(c.daily_light((good1,good2),policy='dli',local_date=T.date()))
            assert out.calculation.coverage==pytest.approx(1/24) and not out.calculation.complete
            assert out.context_details[0].ppfd_estimation_profile.digest==good.digest

def test_counter_new_boot_and_superseded_binding_cannot_reuse_capture(tmp_path):
    root=provision_counter(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        s=sessions(lease)
        with counter_context(a,s,clock) as c:
            previous=c.capture({'counter':(98,'good')})['counter'];clock[0]+=timedelta(seconds=60)
            current=c.capture({'counter':(2,'good')})['counter'];old=c.evidence(previous)
            s.start_boot(PRINCIPAL,'other-boot','boot-session',authorization=SyntheticAdministrator(),new_boot=True)
            with pytest.raises((ProvisioningError,m.MeasurementRejected)):c.counter_delta(previous,current)
            assert c.evidence(previous)==old and old.sources[0].authority.boot_id=='boot'
        r=Registry(lease,administrator=SyntheticAdministrator());r.activate_binding('n',Binding(channels=()))
        with counter_context(a,s,clock) as c:
            with pytest.raises((ProvisioningError,m.MeasurementRejected)):c.capture({'counter':(2,'good')})

def test_flow_reference_old_session_and_run_substitution_fail(tmp_path):
    root=provision_flow_fit(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        s=sessions(lease)
        with reference_context(a,s,clock,FLOW_RUN) as c:
            clock[0]+=timedelta(seconds=60)
            pulse=c.capture({'cal_source':(100,'good')})['cal_source'];volume=c.capture_reference(500,'good')
            with pytest.raises(m.MeasurementRejected):c.fit_flow_reference(pulse,m.FlowCalibrationRun('x','sim','x','n','a','lab','b',T,clock[0],1))
            old=c.evidence(pulse);s.revoke_session(PRINCIPAL,'flow-session')
            with pytest.raises((ProvisioningError,m.MeasurementRejected)):c.fit_flow_reference(pulse,volume)
            assert c.evidence(pulse)==old

def test_managed_pressure_soil_and_irradiance_in_context(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    bs=(binding(a,'pressure','bme280-pressure-pa'),binding(a,'soil','synthetic-zts-soil_ec'),binding(a,'light','bh1750-high-mt69'))
    p=a.historical_profile('r2bc-lux_irradiance_estimate','1')
    with ManagedSimulation(root,environment='sim') as lease:
        with SimulationMeasurementContext(a,sessions(lease),tenant='t',farm='farm',plot='plot',bindings=bs,policies=(('irradiance',p.id,p.version,p.digest),),policy_sources=(('irradiance','light'),),clock=lambda:clock[0]) as c:
            refs=c.capture({'pressure':(100000,'good'),'soil':((1000,),'good'),'light':(120,'good')})
            assert c.evidence(refs['pressure']).calculation.value==100
            assert c.evidence(refs['soil']).calculation.value==1
            assert c.evidence(refs['soil']).calculation.inputs[0].value==(1000,)
            irradiance=c.evidence(c.estimate_light(refs['light'],policy='irradiance'))
            assert irradiance.calculation.value==1 and irradiance.calculation.unit=='W/m²' and irradiance.classification=='experimental'

@pytest.mark.parametrize('mutation',['quantity','method','instrument','scope'])
def test_linear_run_rejects_incompatible_reference_configuration(tmp_path,monkeypatch,mutation):
    import copy,json,hashlib
    from pathlib import Path
    import iot.f02_measurement_context as module
    root=provision_v4(tmp_path);a=auth();clock=[T]
    cfg=json.loads((Path('config/sensor_reference_profiles')/LINEAR_RUN[0]).read_text())
    if mutation=='quantity':cfg['reference'].update(kind='resistance',unit='ohm')
    elif mutation=='method':cfg['reference']['method']='wrong_method'
    elif mutation=='instrument':cfg['reference']['instrument']='internal:other-instrument'
    else:cfg['plot']='other'
    fake=tmp_path/'fake';dest=fake/'config'/'sensor_reference_profiles';dest.mkdir(parents=True)
    data=(json.dumps(cfg)+'\n').encode();(dest/'run.json').write_bytes(data);(fake/'iot').mkdir();monkeypatch.setattr(module,'__file__',str(fake/'iot'/'f02_measurement_context.py'))
    ref=ReferenceRunConfig.from_packaged('run.json',expected_sha256=hashlib.sha256(data).hexdigest());src=ref.data['source'];p=a.historical_profile(ref.data['policy']['id'],'1')
    b=CurrentSourceBinding('cal_source',PRINCIPAL,'v4',src['node'],src['binding_revision'],src['channel'],src['profile']['id'],src['profile']['version'],src['profile']['digest'])
    with ManagedSimulation(root,environment='sim') as lease:
        with pytest.raises(m.MeasurementRejected):SimulationMeasurementContext(a,sessions(lease),tenant='t',farm='farm',plot='plot',bindings=(b,),policies=(('fit',p.id,p.version,p.digest),),reference_config=ref,clock=lambda:clock[0])

def test_mq_ambient_observations_must_be_time_aligned(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    with ManagedSimulation(root,environment='sim') as lease:
        with context(a,sessions(lease),clock) as c:
            ambient=c.capture({'temperature':(68,'good'),'humidity':(50,'good')})
            clock[0]+=timedelta(seconds=6)
            resistance=c.mq_resistance(c.capture_mq_voltage(2.5,'good'))
            with pytest.raises(m.MeasurementRejected,match='misaligned'):c.mq_experimental_gas(resistance,ambient['temperature'],ambient['humidity'])

def test_internal_result_history_invariants_reject_duplicate_indexes(tmp_path,monkeypatch):
    from dataclasses import replace
    root=provision_v4(tmp_path);a=auth();clock=[T]
    from test_f02_b3_1_r2c_shared_context import context as light_context
    with ManagedSimulation(root,environment='sim') as lease:
        with light_context(a,sessions(lease),clock) as c:
            ref=c.capture({'light':(120,'good')})['light']
            legitimate=c.evidence(c.estimate_light(ref,policy='light')).calculation
            step=replace(legitimate.transformations[-1],input_indexes=(0,0))
            forged=replace(legitimate,transformations=legitimate.transformations[:-1]+(step,))
            monkeypatch.setattr(ProfileAuthority,'execute_reference',lambda *args,**kwargs:forged)
            with pytest.raises(m.MeasurementRejected,match='transformation history'):c.estimate_light(ref,policy='light')

@pytest.mark.parametrize('field,value',[('sensor_model','physical-counter'),('method','other'),('verification_status','documented_uncommissioned'),('input_stage','raw'),('input_unit','V')])
def test_synthetic_counter_profile_rejects_wrong_source_semantics(field,value):
    import copy,json
    from pathlib import Path
    from iot.sensor_profile_catalog import _profile,canonical_digest
    doc=json.loads((Path('config/sensor_reference_profiles')/V7[0]).read_text())
    p=copy.deepcopy(next(x for x in doc['profiles'] if x['id']=='r2c-synthetic-counter'))
    p[field]=value;p['digest']=canonical_digest(p)
    with pytest.raises(m.MeasurementRejected):_profile(p)

def test_mq_policy_override_is_rejected(tmp_path):
    root=provision_v4(tmp_path);a=auth();clock=[T]
    div=a.historical_profile('r2bc-mq135_load_divider','1');wrong=a.historical_profile('r2bc-mq135_gas_log_fit','1')
    with ManagedSimulation(root,environment='sim') as lease:
        with pytest.raises(m.MeasurementRejected,match='policy pin mismatch'):
            SimulationMeasurementContext(a,sessions(lease),tenant='t',farm='farm',plot='plot',bindings=config(a),policies=(('divider',div.id,div.version,div.digest),('gas',wrong.id,wrong.version,wrong.digest)),mq_config=mq_config(),clock=lambda:clock[0])
