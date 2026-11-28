"""Bounded, operator-trusted in-process simulation measurement context.

Not a device-authentication, ingestion, durable replay, or physical-truth
boundary. Public evidence objects are not capabilities. Only opaque references
owned by this live context are accepted for trusted intermediate calculations.
"""
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path
from types import MappingProxyType

from iot import sensor_math_reference as m
from iot.f02_database import ProvisioningError
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.sensor_profile_catalog import CurrentSourceBinding, ProfileAuthority, ReferencePolicy, ReferenceFitResult, _freeze, _pairs, _time


_MQ_CONFIG_TOKEN=object()


class MQHarnessConfig:
    """Digest-pinned synthetic fixture configuration, not a registry or sensor."""
    __slots__=('data','digest','identity')
    def __setattr__(self,name,value):raise AttributeError('immutable harness configuration')
    def __init__(self, *, _token=None):
        if _token is not _MQ_CONFIG_TOKEN:raise m.MeasurementRejected('pinned harness configuration required')

    @classmethod
    def from_packaged(cls, name, *, expected_sha256):
        if type(name) is not str or Path(name).name!=name or not name.endswith('.json') or type(expected_sha256) is not str or len(expected_sha256)!=64 or any(x not in '0123456789abcdef' for x in expected_sha256):raise m.MeasurementRejected('explicit harness pin required')
        path=Path(__file__).resolve().parent.parent/'config'/'sensor_reference_profiles'/name
        if path.is_symlink() or not path.is_file():raise m.MeasurementRejected('missing harness configuration')
        raw=path.read_bytes()
        if len(raw)>65536 or sha256(raw).hexdigest()!=expected_sha256:raise m.MeasurementRejected('harness digest mismatch')
        try:d=json.loads(raw,object_pairs_hook=_pairs,parse_constant=lambda _: (_ for _ in ()).throw(m.MeasurementRejected('invalid number')))
        except (ValueError,UnicodeDecodeError) as exc:raise m.MeasurementRejected('invalid harness JSON') from exc
        if type(d) is not dict or set(d)!={'format','environment','tenant','farm','plot','source','circuit','policies','ambient_roles','classification'} or d['format']!='f02-synthetic-mq-harness/1' or d['classification']!='synthetic_not_calibrated' or d['ambient_roles']!=['temperature','humidity']:
            raise m.MeasurementRejected('invalid synthetic MQ harness')
        for key in ('environment','tenant','farm','plot'):m._text(d[key],key)
        from iot.f02_registry import _scope_key
        _scope_key(d['farm'],d['plot'])
        src=d['source'];c=d['circuit'];pol=d['policies']
        if type(src) is not dict or set(src)!={'profile_id','profile_version','role','node','channel','sensor','method','unit','stage','minimum','maximum'} or (src['role'],src['sensor'],src['method'],src['unit'],src['stage'])!=('mq_voltage','MQ135','adc_calibrated','V','decoded'):
            raise m.MeasurementRejected('invalid synthetic ADC source profile')
        for k in ('profile_id','profile_version','node','channel'):m._text(src[k],k)
        if type(c) is not dict or set(c)!={'identity','topology','supply_v','load_ohm','adc_reference_v','adc_context','attenuation','divider_ratio'} or c['topology']!='sensor_series_load_to_ground':raise m.MeasurementRejected('invalid circuit configuration')
        m._text(c['identity'],'circuit identity');m._text(c['adc_context'],'ADC context')
        for k in ('supply_v','load_ohm','adc_reference_v','attenuation','divider_ratio'):
            if m._number(c[k],k)<=0:raise m.MeasurementRejected('invalid circuit quantity')
        if c['divider_ratio']>1 or not 0<=m._number(src['minimum'],'minimum')<m._number(src['maximum'],'maximum')<=c['supply_v']:raise m.MeasurementRejected('invalid ADC range')
        if type(pol) is not dict or set(pol)!={'divider','gas'}:raise m.MeasurementRejected('exact MQ policy pins required')
        for pin in pol.values():
            if type(pin) is not dict or set(pin)!={'id','version','digest'}:raise m.MeasurementRejected('invalid MQ policy pin')
            m.ProfileIdentity(pin['id'],pin['version'],pin['digest'])
        obj=cls(_token=_MQ_CONFIG_TOKEN);object.__setattr__(obj,'data',_freeze(d));object.__setattr__(obj,'digest',expected_sha256);object.__setattr__(obj,'identity',m.ProfileIdentity(src['profile_id'],src['profile_version'],expected_sha256));return obj


@dataclass(frozen=True)
class MQCircuitEvidence:
    """Pinned static configuration and typed projections, not sensor readings."""
    config: MQHarnessConfig
    supply_projection: m.SourceEvidence
    load_projection: m.SourceEvidence


_COUNTER_CONFIG_TOKEN=object()


class CounterRunConfig:
    """Pinned simulated run, including independently specified wrap evidence."""
    __slots__=('data','digest','start','end')
    def __setattr__(self,name,value):raise AttributeError('immutable run configuration')
    def __init__(self, *, _token=None):
        if _token is not _COUNTER_CONFIG_TOKEN:raise m.MeasurementRejected('pinned run configuration required')
    @classmethod
    def from_packaged(cls,name,*,expected_sha256):
        if type(name) is not str or Path(name).name!=name or not name.endswith('.json') or type(expected_sha256) is not str or len(expected_sha256)!=64 or any(x not in '0123456789abcdef' for x in expected_sha256):raise m.MeasurementRejected('explicit run pin required')
        path=Path(__file__).resolve().parent.parent/'config'/'sensor_reference_profiles'/name
        if path.is_symlink() or not path.is_file():raise m.MeasurementRejected('missing run configuration')
        raw=path.read_bytes()
        if len(raw)>65536 or sha256(raw).hexdigest()!=expected_sha256:raise m.MeasurementRejected('run digest mismatch')
        try:d=json.loads(raw,object_pairs_hook=_pairs,parse_constant=lambda _: (_ for _ in ()).throw(m.MeasurementRejected('invalid number')))
        except (ValueError,UnicodeDecodeError) as exc:raise m.MeasurementRejected('invalid run JSON') from exc
        keys={'format','environment','tenant','farm','plot','role','node','channel','binding_revision','source_profile','run_id','boot_id','start','end','previous','current','encoding','modulus','classification','classification_reference','policies','classification_scope'}
        if type(d) is not dict or set(d)!=keys or d['format']!='f02-synthetic-counter-run/1' or d['classification_scope']!='trusted_fixture_not_physical' or d['encoding']!='unsigned_modulo' or d['role']!='counter':raise m.MeasurementRejected('invalid synthetic counter run')
        for key in ('environment','tenant','farm','plot','node','channel','run_id','boot_id','classification_reference'):m._text(d[key],key)
        from iot.f02_registry import _scope_key
        _scope_key(d['farm'],d['plot'])
        if type(d['binding_revision']) is not int or d['binding_revision']<1 or type(d['modulus']) is not int or not 2<=d['modulus']<=9007199254740991 or any(type(d[x]) is not int or not 0<=d[x]<d['modulus'] for x in ('previous','current')):raise m.MeasurementRejected('invalid counter configuration')
        start,end=_time(d['start']),_time(d['end'])
        if not timedelta(0)<end-start<=timedelta(hours=1):raise m.MeasurementRejected('invalid bounded run interval')
        if d['classification'] not in ('no_wrap','confirmed_single_wrap') or (d['classification']=='confirmed_single_wrap')!=(d['current']<d['previous']):raise m.MeasurementRejected('invalid fixture classification')
        if type(d['source_profile']) is not dict or set(d['source_profile'])!={'id','version','digest'}:raise m.MeasurementRejected('source profile pin required')
        m.ProfileIdentity(**d['source_profile'])
        if type(d['policies']) is not dict or set(d['policies'])!={'counter_delta','volume','flow'}:raise m.MeasurementRejected('counter policy pins required')
        for pin in d['policies'].values():
            if type(pin) is not dict or set(pin)!={'id','version','digest'}:raise m.MeasurementRejected('invalid counter policy pin')
            m.ProfileIdentity(**pin)
        obj=cls(_token=_COUNTER_CONFIG_TOKEN);object.__setattr__(obj,'data',_freeze(d));object.__setattr__(obj,'digest',expected_sha256);object.__setattr__(obj,'start',start);object.__setattr__(obj,'end',end);return obj


@dataclass(frozen=True)
class CounterRunEvidence:
    config: CounterRunConfig
    boot_id: str
    start: object
    end: object


_SWITCH_CONFIG_TOKEN=object()


class SwitchHarnessConfig:
    """Pinned synthetic discrete source identities, never commissioning."""
    __slots__=('data','digest','identity')
    def __setattr__(self,name,value):raise AttributeError('immutable switch configuration')
    def __init__(self, *, _token=None):
        if _token is not _SWITCH_CONFIG_TOKEN:raise m.MeasurementRejected('pinned switch configuration required')
    @classmethod
    def from_packaged(cls,name,*,expected_sha256):
        if type(name) is not str or Path(name).name!=name or not name.endswith('.json') or type(expected_sha256) is not str or len(expected_sha256)!=64 or any(x not in '0123456789abcdef' for x in expected_sha256):raise m.MeasurementRejected('explicit switch pin required')
        path=Path(__file__).resolve().parent.parent/'config'/'sensor_reference_profiles'/name
        if path.is_symlink() or not path.is_file():raise m.MeasurementRejected('missing switch configuration')
        raw=path.read_bytes()
        if len(raw)>65536 or sha256(raw).hexdigest()!=expected_sha256:raise m.MeasurementRejected('switch digest mismatch')
        try:d=json.loads(raw,object_pairs_hook=_pairs,parse_constant=lambda _: (_ for _ in ()).throw(m.MeasurementRejected('invalid number')))
        except (ValueError,UnicodeDecodeError) as exc:raise m.MeasurementRejected('invalid switch JSON') from exc
        keys={'format','environment','tenant','farm','plot','profile_id','profile_version','sensor','method','sources','policy','classification'}
        if type(d) is not dict or set(d)!=keys or d['format']!='f02-synthetic-switch-harness/1' or d['classification']!='uncommissioned_not_actuator_authority' or d['method']!='switch':raise m.MeasurementRejected('invalid switch fixture')
        for key in ('environment','tenant','farm','plot','profile_id','profile_version','sensor'):m._text(d[key],key)
        from iot.f02_registry import _scope_key
        _scope_key(d['farm'],d['plot'])
        if type(d['sources']) is not dict or set(d['sources'])!={'low','high'}:raise m.MeasurementRejected('two fixed switch roles required')
        for source in d['sources'].values():
            if type(source) is not dict or set(source)!={'node','channel'}:raise m.MeasurementRejected('invalid switch role')
            m._text(source['node'],'switch node');m._text(source['channel'],'switch channel')
        if d['sources']['low']==d['sources']['high']:raise m.MeasurementRejected('distinct switch sources required')
        pin=d['policy']
        if type(pin) is not dict or set(pin)!={'id','version','digest'}:raise m.MeasurementRejected('switch policy pin required')
        m.ProfileIdentity(**pin)
        obj=cls(_token=_SWITCH_CONFIG_TOKEN);object.__setattr__(obj,'data',_freeze(d));object.__setattr__(obj,'digest',expected_sha256);object.__setattr__(obj,'identity',m.ProfileIdentity(d['profile_id'],d['profile_version'],expected_sha256));return obj


@dataclass(frozen=True)
class SwitchDiagnostic:
    config: SwitchHarnessConfig
    logical_test_state: str
    physically_commissioned: bool = False
    pump_authorized: bool = False


_REFERENCE_CONFIG_TOKEN=object()


class ReferenceRunConfig:
    """Pinned, time-bounded synthetic instrument and calibration run."""
    __slots__=('data','digest','identity','start','end')
    def __setattr__(self,name,value):raise AttributeError('immutable reference run')
    def __init__(self, *, _token=None):
        if _token is not _REFERENCE_CONFIG_TOKEN:raise m.MeasurementRejected('pinned reference run required')
    @classmethod
    def from_packaged(cls,name,*,expected_sha256):
        if type(name) is not str or Path(name).name!=name or not name.endswith('.json') or type(expected_sha256) is not str or len(expected_sha256)!=64 or any(x not in '0123456789abcdef' for x in expected_sha256):raise m.MeasurementRejected('explicit reference pin required')
        path=Path(__file__).resolve().parent.parent/'config'/'sensor_reference_profiles'/name
        if path.is_symlink() or not path.is_file():raise m.MeasurementRejected('missing reference run')
        raw=path.read_bytes()
        if len(raw)>65536 or sha256(raw).hexdigest()!=expected_sha256:raise m.MeasurementRejected('reference digest mismatch')
        try:d=json.loads(raw,object_pairs_hook=_pairs,parse_constant=lambda _: (_ for _ in ()).throw(m.MeasurementRejected('invalid number')))
        except (ValueError,UnicodeDecodeError) as exc:raise m.MeasurementRejected('invalid reference JSON') from exc
        keys={'format','kind','environment','tenant','farm','plot','run_id','start','end','source','reference','points','policy','classification'}
        if type(d) is not dict or set(d)!=keys or d['format']!='f02-synthetic-reference-run/1' or d['kind'] not in ('linear','flow') or d['classification']!='synthetic_not_physical':raise m.MeasurementRejected('invalid reference run')
        for k in ('environment','tenant','farm','plot','run_id'):m._text(d[k],k)
        from iot.f02_registry import _scope_key
        _scope_key(d['farm'],d['plot'])
        start,end=_time(d['start']),_time(d['end'])
        if not timedelta(0)<end-start<=timedelta(hours=1):raise m.MeasurementRejected('invalid calibration interval')
        source=d['source'];ref=d['reference'];pin=d['policy']
        if type(source) is not dict or set(source)!={'role','node','channel','binding_revision','profile'} or source['role']!='cal_source' or type(source['binding_revision']) is not int or source['binding_revision']<1:raise m.MeasurementRejected('invalid run source')
        for k in ('node','channel'):m._text(source[k],k)
        if type(source['profile']) is not dict or set(source['profile'])!={'id','version','digest'}:raise m.MeasurementRejected('run source pin required')
        m.ProfileIdentity(**source['profile'])
        if type(ref) is not dict or set(ref)!={'role','node','channel','sensor','kind','unit','method','instrument'} or ref['role']!='cal_reference':raise m.MeasurementRejected('invalid reference instrument')
        for k in ('node','channel','sensor','kind','unit','method','instrument'):m._text(ref[k],k)
        if (source['node'],source['channel'])==(ref['node'],ref['channel']):raise m.MeasurementRejected('independent reference required')
        if type(pin) is not dict or set(pin)!={'id','version','digest'}:raise m.MeasurementRejected('reference policy pin required')
        m.ProfileIdentity(**pin)
        pts=d['points']
        if type(pts) is not list or not (3<=len(pts)<=64 if d['kind']=='linear' else len(pts)==1) or any(type(x) is not dict or set(x)!={'source','reference'} for x in pts):raise m.MeasurementRejected('invalid synthetic reference points')
        for point in pts:
            m._number(point['source'],'source point');m._number(point['reference'],'reference point')
            m._validate_unit_value(ref['kind'],ref['unit'],point['reference'])
            if d['kind']=='flow' and (type(point['source']) is not int or point['source']<=0 or point['reference']<=0):raise m.MeasurementRejected('invalid flow reference point')
        if d['kind']=='linear' and end-start!=timedelta(seconds=len(pts)-1):raise m.MeasurementRejected('linear fixture point schedule mismatch')
        obj=cls(_token=_REFERENCE_CONFIG_TOKEN);object.__setattr__(obj,'data',_freeze(d));object.__setattr__(obj,'digest',expected_sha256);object.__setattr__(obj,'identity',m.ProfileIdentity('synthetic-reference-'+d['kind'],'1',expected_sha256));object.__setattr__(obj,'start',start);object.__setattr__(obj,'end',end);return obj


@dataclass(frozen=True)
class ReferenceRunEvidence:
    config: ReferenceRunConfig
    start: object
    end: object


_CALIBRATION_ASSIGNMENTS=('f02-r2c-synthetic-calibration-associations-v1.json','e8d67071960f925eb456ec5602b1c968c65913808f2ddd9e79bc6549cdd770c0')


@dataclass(frozen=True)
class CalibrationAssignmentEvidence:
    document_sha256: str
    source_profile: m.ProfileIdentity
    policy_profile: m.ProfileIdentity


def _calibration_assignment(snapshot, policy):
    """Enforce reviewed binding-to-policy identity, not constructor choice."""
    name,digest=_CALIBRATION_ASSIGNMENTS;path=Path(__file__).resolve().parent.parent/'config'/'sensor_reference_profiles'/name
    if path.is_symlink() or not path.is_file():raise m.MeasurementRejected('missing calibration assignments')
    raw=path.read_bytes()
    if len(raw)>65536 or sha256(raw).hexdigest()!=digest:raise m.MeasurementRejected('calibration assignment digest mismatch')
    try:d=json.loads(raw,object_pairs_hook=_pairs,parse_constant=lambda _: (_ for _ in ()).throw(m.MeasurementRejected('invalid number')))
    except (ValueError,UnicodeDecodeError) as exc:raise m.MeasurementRejected('invalid calibration assignments') from exc
    if type(d) is not dict or set(d)!={'format','revision','associations'} or d['format']!='f02-synthetic-calibration-associations/1' or type(d['revision']) is not int or d['revision']!=1 or type(d['associations']) is not list or not 0<len(d['associations'])<=128:raise m.MeasurementRejected('invalid calibration association document')
    keys={'environment','tenant','farm','plot','node','binding_revision','channel','source_profile','calibration_policy'};seen=set();found=None
    for item in d['associations']:
        if type(item) is not dict or set(item)!=keys:raise m.MeasurementRejected('invalid calibration association')
        for field in ('environment','tenant','farm','plot','node','channel'):m._text(item[field],field)
        if type(item['binding_revision']) is not int or item['binding_revision']<1:raise m.MeasurementRejected('invalid association revision')
        for field in ('source_profile','calibration_policy'):
            if type(item[field]) is not dict or set(item[field])!={'id','version','digest'}:raise m.MeasurementRejected('invalid association pin')
            m.ProfileIdentity(**item[field])
        identity=(item['environment'],item['node'],item['binding_revision'],item['channel'])
        if identity in seen:raise m.MeasurementRejected('ambiguous calibration association')
        seen.add(identity)
        if identity==(snapshot.environment,snapshot.node,snapshot.binding_revision,snapshot.channel):found=item
    if found is None or (found['tenant'],found['farm'],found['plot'])!=(snapshot.tenant,snapshot.farm,snapshot.plot):raise m.MeasurementRejected('no approved calibration for binding')
    source=m.ProfileIdentity(**found['source_profile']);approved=m.ProfileIdentity(**found['calibration_policy'])
    if source!=m.ProfileIdentity(snapshot.profile.id,snapshot.profile.version,snapshot.profile.digest) or approved!=m.ProfileIdentity(policy.id,policy.version,policy.digest):raise m.MeasurementRejected('calibration assignment mismatch')
    return CalibrationAssignmentEvidence(digest,source,approved)


_DLI_ASSIGNMENTS=('f02-r2c-synthetic-dli-associations-v1.json','16b147165788c5cc83f31cb08f04543ae0cac0f7fc79415c6af223671b3247d6')


@dataclass(frozen=True)
class DailyEstimationAssignmentEvidence:
    document_sha256: str
    dli_profile: m.ProfileIdentity
    ppfd_estimation_profile: m.ProfileIdentity


def _dli_estimation_assignment(policy):
    name,digest=_DLI_ASSIGNMENTS;path=Path(__file__).resolve().parent.parent/'config'/'sensor_reference_profiles'/name
    if path.is_symlink() or not path.is_file():raise m.MeasurementRejected('missing DLI assignments')
    raw=path.read_bytes()
    if len(raw)>65536 or sha256(raw).hexdigest()!=digest:raise m.MeasurementRejected('DLI assignment digest mismatch')
    try:d=json.loads(raw,object_pairs_hook=_pairs,parse_constant=lambda _: (_ for _ in ()).throw(m.MeasurementRejected('invalid number')))
    except (ValueError,UnicodeDecodeError) as exc:raise m.MeasurementRejected('invalid DLI assignments') from exc
    if type(d) is not dict or set(d)!={'format','revision','associations'} or d['format']!='f02-synthetic-dli-associations/1' or type(d['revision']) is not int or d['revision']!=1 or type(d['associations']) is not list or not 0<len(d['associations'])<=128:raise m.MeasurementRejected('invalid DLI association document')
    seen=set();found=None;identity=m.ProfileIdentity(policy.id,policy.version,policy.digest)
    for entry in d['associations']:
        if type(entry) is not dict or set(entry)!={'dli','ppfd_estimate'}:raise m.MeasurementRejected('invalid DLI association')
        for pin in entry.values():
            if type(pin) is not dict or set(pin)!={'id','version','digest'}:raise m.MeasurementRejected('invalid DLI association pin')
        selected=m.ProfileIdentity(**entry['dli']);upstream=m.ProfileIdentity(**entry['ppfd_estimate'])
        if selected in seen:raise m.MeasurementRejected('ambiguous DLI association')
        seen.add(selected)
        if selected==identity:found=upstream
    if found is None:raise m.MeasurementRejected('DLI upstream policy not approved')
    return DailyEstimationAssignmentEvidence(digest,identity,found)


@dataclass(frozen=True)
class SourceContribution:
    role: str
    authority: object
    normalized: object


@dataclass(frozen=True)
class SimulationEvidence:
    """Immutable read-time evidence; constructing one does not grant authority."""
    deployment_mode: str
    sources: tuple[SourceContribution, ...]
    calculation: object
    policy: m.ProfileIdentity | None
    approval_document_sha256: str
    classification: str
    source_quality_admissible: bool
    profile_approved_at_execution: bool
    scientifically_supported_physical_measurement: bool = False
    model_eligible: bool = False
    context_details: tuple = ()


class SimulationMeasurementContext:
    """A bounded trusted harness working on one live managed simulation lease.

    ``bindings``, ``policies`` and ``clock`` are trusted operator configuration,
    never device inputs. Replacing the approved authority requires closing this
    context and constructing a new one; there is no global catalog watcher.
    Historical evidence can be inspected, but all computations recheck the
    current source authority. A caller-provided evidence object is never a ref.
    """
    def __init__(self, authority, sessions, *, tenant, farm, plot, bindings,
                 policies, clock, policy_sources=(), mq_config=None, counter_config=None, switch_config=None, reference_config=None, max_records=256, max_lifetime=timedelta(hours=30)):
        if type(authority) is not ProfileAuthority or type(sessions) is not Sessions:
            raise MeasurementRejected('managed authority and sessions required')
        if not callable(clock) or type(max_records) is not int or not 2 <= max_records <= 1024:
            raise MeasurementRejected('bounded context configuration required')
        if type(max_lifetime) is not timedelta or not timedelta(0) < max_lifetime <= timedelta(hours=48):
            raise MeasurementRejected('bounded context lifetime required')
        if type(bindings) is not tuple or not bindings or len(bindings)>32 or any(type(b) is not CurrentSourceBinding or type(b.principal) is not SyntheticPrincipal for b in bindings):
            raise MeasurementRejected('fixed synthetic role bindings required')
        if len({b.role for b in bindings})!=len(bindings) or len({(b.node,b.binding_revision,b.channel) for b in bindings})!=len(bindings):
            raise MeasurementRejected('unique roles and channels required')
        if type(policies) is not tuple or not policies or len(policies)>32:
            raise MeasurementRejected('explicit policy pins required')
        resolved={}
        for item in policies:
            if type(item) is not tuple or len(item)!=4 or not all(type(v) is str and v for v in item):raise MeasurementRejected('invalid policy pin')
            alias,pid,version,digest=item
            if alias in resolved:raise MeasurementRejected('duplicate policy alias')
            p=authority.historical_profile(pid,version)
            if type(p) is not ReferencePolicy or p.digest!=digest or authority.historical_state(pid,version)!='active':raise MeasurementRejected('active pinned policy required')
            allowed=('fao56_instantaneous_air_vpd','rule3_air_vpd_diagnostic','lux_ppfd_estimate','lux_irradiance_estimate','dli_civil_day_trapezoid','linear_calibration')
            if mq_config is not None:allowed+=('mq135_load_divider','mq135_gas_log_fit')
            if counter_config is not None:allowed+=('same_boot_counter_delta','pulse_volume','pulse_flow')
            if switch_config is not None:allowed+=('independent_float_switches',)
            if reference_config is not None:allowed+=('referenced_linear_fit','referenced_flow_fit')
            if p.formula not in allowed:
                raise MeasurementRejected('formula not integrated in this context')
            resolved[alias]=p
        self._authority=authority;self._sessions=sessions;self._tenant=tenant;self._farm=farm;self._plot=plot
        self._bindings=MappingProxyType({b.role:b for b in bindings});self._policies=MappingProxyType(resolved)
        if type(policy_sources) is not tuple or len(policy_sources)>64 or any(type(x) is not tuple or len(x)!=2 or x[0] not in resolved or x[1] not in self._bindings for x in policy_sources) or len(set(policy_sources))!=len(policy_sources):
            raise MeasurementRejected('explicit policy source assignments required')
        self._policy_sources=frozenset(policy_sources)
        self._mq_config=mq_config
        if mq_config is not None:
            if type(mq_config) is not MQHarnessConfig:raise MeasurementRejected('pinned MQ harness required')
            d=mq_config.data;circ=d['circuit']
            if (d['environment'],d['tenant'],d['farm'],d['plot'])!=(sessions._registry._lease._environment,tenant,farm,plot) or not {'temperature','humidity'}<=set(self._bindings) or d['source']['role'] in self._bindings:
                raise MeasurementRejected('MQ harness scope or roles mismatch')
            for alias,formula in (('divider','mq135_load_divider'),('gas','mq135_gas_log_fit')):
                p=resolved.get(alias);pin=d['policies'][alias]
                if p is None or p.formula!=formula or (p.id,p.version,p.digest)!=(pin['id'],pin['version'],pin['digest']):raise MeasurementRejected('MQ policy pin mismatch')
            q=resolved['divider'].parameters
            if (q['topology'],q['adc_reference']['value'],q['adc_context'],q['attenuation']['value'],q['divider_ratio']['value'],q['circuit_reference'])!=(circ['topology'],circ['adc_reference_v'],circ['adc_context'],circ['attenuation'],circ['divider_ratio'],circ['identity']):raise MeasurementRejected('MQ circuit/policy mismatch')
            from iot.f02_registry import _scope_key
            if resolved['gas'].parameters['location']!=_scope_key(farm,plot):raise MeasurementRejected('MQ ambient scope mismatch')
        self._counter_config=counter_config
        if counter_config is not None:
            if type(counter_config) is not CounterRunConfig:raise MeasurementRejected('pinned counter run required')
            d=counter_config.data;b=self._bindings.get('counter');src=d['source_profile']
            if (d['environment'],d['tenant'],d['farm'],d['plot'])!=(sessions._registry._lease._environment,tenant,farm,plot) or b is None or (b.node,b.channel,b.binding_revision,b.profile_id,b.profile_version,b.profile_digest)!=(d['node'],d['channel'],d['binding_revision'],src['id'],src['version'],src['digest']):raise MeasurementRejected('counter scope or source pin mismatch')
            for alias,formula in (('counter_delta','same_boot_counter_delta'),('volume','pulse_volume'),('flow','pulse_flow')):
                p=resolved.get(alias);pin=d['policies'][alias]
                if p is None or p.formula!=formula or (p.id,p.version,p.digest)!=(pin['id'],pin['version'],pin['digest']):raise MeasurementRejected('counter policy pin mismatch')
            q=resolved['counter_delta'].parameters
            if (q['encoding'],q['modulus']['value'],q['classification_reference'])!=(d['encoding'],d['modulus'],d['classification_reference']) or d['classification'] not in q['classifications']:raise MeasurementRejected('counter run policy mismatch')
        self._switch_config=switch_config
        if switch_config is not None:
            if type(switch_config) is not SwitchHarnessConfig:raise MeasurementRejected('pinned switch harness required')
            d=switch_config.data;pin=d['policy'];p=resolved.get('switches')
            if (d['environment'],d['tenant'],d['farm'],d['plot'])!=(sessions._registry._lease._environment,tenant,farm,plot) or {'low','high'}&set(self._bindings):raise MeasurementRejected('switch harness scope or roles mismatch')
            if p is None or p.formula!='independent_float_switches' or (p.id,p.version,p.digest)!=(pin['id'],pin['version'],pin['digest']):raise MeasurementRejected('switch policy pin mismatch')
            from iot.f02_registry import _scope_key
            if p.parameters['tank_scope']!=_scope_key(farm,plot) or p.parameters['commissioned'] is not False:raise MeasurementRejected('switch scope or commissioning mismatch')
        self._reference_config=reference_config
        if reference_config is not None:
            if type(reference_config) is not ReferenceRunConfig:raise MeasurementRejected('pinned reference run required')
            d=reference_config.data;b=self._bindings.get('cal_source');src=d['source'];pin=src['profile'];ref=d['reference'];p=resolved.get('fit');policy=d['policy']
            if (d['environment'],d['tenant'],d['farm'],d['plot'])!=(sessions._registry._lease._environment,tenant,farm,plot) or b is None or 'cal_reference' in self._bindings or (b.node,b.channel,b.binding_revision,b.profile_id,b.profile_version,b.profile_digest)!=(src['node'],src['channel'],src['binding_revision'],pin['id'],pin['version'],pin['digest']):raise MeasurementRejected('reference source or scope mismatch')
            formula='referenced_linear_fit' if d['kind']=='linear' else 'referenced_flow_fit'
            if p is None or p.formula!=formula or (p.id,p.version,p.digest)!=(policy['id'],policy['version'],policy['digest']):raise MeasurementRejected('reference policy pin mismatch')
            q=p.parameters
            from iot.f02_registry import _scope_key
            if q['location']!=_scope_key(farm,plot) or q['reference_instrument']!=ref['instrument']:raise MeasurementRejected('reference instrument or location mismatch')
            if d['kind']=='linear' and (q['input_kind'],q['reference_unit'],q['reference_method'])!=(ref['kind'],ref['unit'],ref['method']):raise MeasurementRejected('linear reference semantics mismatch')
            if d['kind']=='flow' and (q['run_id'],q['deployment'],q['pulse_node'],q['pulse_channel'],q['reference_node'],q['reference_channel'])!=(d['run_id'],d['environment'],src['node'],src['channel'],ref['node'],ref['channel']):raise MeasurementRejected('flow run identity mismatch')
        self._clock=clock;self._start=m._aware(clock());self._last=self._start;self._deadline=self._start+max_lifetime
        self._max_records=max_records;self._records={};self._captures=set();self._closed=False

    def __enter__(self):
        self._now();return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self._records.clear();self._captures.clear();self._closed=True

    def _now(self):
        if self._closed:raise MeasurementRejected('measurement context is closed')
        now=m._aware(self._clock())
        if now<self._last or now>self._deadline:raise MeasurementRejected('context clock moved backwards or lifetime expired')
        self._last=now
        return now

    def _capacity(self, count):
        if len(self._records)+count>self._max_records:raise MeasurementRejected('context record limit reached')

    def _policy(self, alias, formulas):
        p=self._policies.get(alias)
        if p is None or p.formula not in formulas:raise MeasurementRejected('configured policy role mismatch')
        return p

    def _transaction(self, function):
        lease=self._sessions._registry._lease;c=lease._owned_connection()
        if c.in_transaction:raise ProvisioningError('transaction ownership required')
        try:
            c.execute('BEGIN');result=function();lease._commit();return result
        except BaseException:
            if c.in_transaction:lease._rollback()
            raise

    def _resolve(self, b, now):
        s=self._authority._resolve_registry_in_transaction(self._sessions,b.principal,b.session_id,tenant=self._tenant,farm=self._farm,plot=self._plot,node=b.node,binding_revision=b.binding_revision,channel=b.channel,now=now)
        if (s.profile.id,s.profile.version,s.profile.digest)!=(b.profile_id,b.profile_version,b.profile_digest):raise MeasurementRejected('configured source profile mismatch')
        return s

    def _prepare(self, readings, now):
        if type(readings) is not dict or not readings or len(readings)>32 or any(role not in self._bindings for role in readings):raise MeasurementRejected('configured source roles required')
        if any(type(pair) is not tuple or len(pair)!=2 for pair in readings.values()):raise MeasurementRejected('value and quality required')
        if any((role,now) in self._captures for role in readings):raise MeasurementRejected('duplicate capture identity')
        entries=[]
        for role,(value,quality) in readings.items():
            b=self._bindings[role];snap=self._resolve(b,now)
            _,result=self._authority._normalize_snapshot(snap,now=now,observed_at=now,value=value,quality=quality)
            self._validate_internal_result(result,require_transform=False)
            if len(result.inputs)!=1:raise MeasurementRejected('single source normalization required')
            from iot.f02_registry import _scope_key
            source=result.inputs[0];profile=snap.profile;identity=m.ProfileIdentity(profile.id,profile.version,profile.digest)
            if (source.deployment,source.node,source.channel,source.location,source.sensor,source.kind,source.method,source.value,source.unit,source.stage,source.quality,source.observed_at,source.profile)!=(snap.environment,snap.node,snap.channel,_scope_key(snap.farm,snap.plot),profile.sensor_model,profile.measurement_type,profile.method,value,profile.input_unit,profile.input_stage,quality,now,identity) or (result.kind,result.unit)!=(profile.measurement_type,profile.output_unit):raise MeasurementRejected('normalization evidence mismatch')
            if profile.formula=='bh1750_counts':expected=('bh1750_counts',)
            elif profile.formula=='modbus_affine':expected=('modbus_affine',)+(('exact_units',) if profile.register_encoding['decoded_unit']!=profile.output_unit else ())
            elif profile.sensor_model=='BME280':expected=('bme280_driver_compensated_input','exact_units')
            else:expected=()  # explicitly pinned synthetic count input
            if tuple(step.identity for step in result.transformations)!=expected or any(step.profile!=identity for step in result.transformations):raise MeasurementRejected('normalization history mismatch')
            entries.append(SourceContribution(role,snap,result))
        return tuple(entries)

    def _store(self, evidence):
        ref=object();self._records[ref]=evidence;return ref

    def _get(self, ref):
        if type(ref) is not object:raise MeasurementRejected('foreign or fabricated context reference')
        try:return self._records[ref]
        except (KeyError,TypeError):raise MeasurementRejected('foreign or fabricated context reference') from None

    def evidence(self, ref):
        """Inspect immutable historical evidence; it cannot authorize execution."""
        self._now();return self._get(ref)

    def _source_evidence(self, contribution):
        return SimulationEvidence('simulation',(contribution,),contribution.normalized,None,self._authority._digest,'synthetic',True,True)

    def _live(self, contributions, now):
        for item in contributions:
            if type(item.authority) is MQHarnessConfig:
                if item.authority is not self._mq_config or item.role!='mq_voltage':raise MeasurementRejected('foreign synthetic source configuration')
                continue
            if type(item.authority) is SwitchHarnessConfig:
                if item.authority is not self._switch_config or item.role not in ('low','high'):raise MeasurementRejected('foreign switch configuration')
                continue
            if type(item.authority) is ReferenceRunConfig:
                if item.authority is not self._reference_config or item.role!='cal_reference':raise MeasurementRejected('foreign reference instrument')
                continue
            b=self._bindings.get(item.role)
            if b is None or self._resolve(b,now)!=item.authority:raise MeasurementRejected('captured source no longer current')

    @staticmethod
    def _validate_internal_result(result, *, require_transform):
        """Fail closed on malformed results generated inside the trusted slice."""
        if type(result) is not m.MeasurementResult or result.status!='supported' or result.model_eligible is not False:
            raise MeasurementRejected('unsupported or malformed internal result')
        if any(type(x) is not m.SourceEvidence or type(x.profile) is not m.ProfileIdentity or x.quality not in ('ok','good') for x in result.inputs) or len(set(result.inputs))!=len(result.inputs):
            raise MeasurementRejected('contradictory or inadmissible source evidence')
        if require_transform and not result.transformations:raise MeasurementRejected('transformation evidence required')
        for step in result.transformations:
            if type(step) is not m.TransformEvidence or step.version!='1' or type(step.profile) is not m.ProfileIdentity or not step.input_indexes or len(set(step.input_indexes))!=len(step.input_indexes):raise MeasurementRejected('invalid internal transformation history')

    def _execute(self, p, now, **inputs):
        out=self._authority.execute_reference(p.id,p.version,digest=p.digest,now=now,**inputs)
        if type(out) is ReferenceFitResult:
            if out.model_eligible is not False or out.profile!=m.ProfileIdentity(p.id,p.version,p.digest):raise MeasurementRejected('invalid fit output')
            return out
        r=out.result if type(out) is m.DailyIntegral else out
        self._validate_internal_result(r,require_transform=True)
        if r.transformations[-1].identity!=p.formula or r.transformations[-1].profile!=m.ProfileIdentity(p.id,p.version,p.digest):raise MeasurementRejected('unexpected calculation identity')
        return out

    def capture(self, readings):
        """Capture configured current readings from the trusted simulation provider."""
        now=self._now();self._capacity(len(readings) if type(readings) is dict else 1)
        entries=self._transaction(lambda:self._prepare(readings,now))
        refs={}
        for item in entries:
            self._captures.add((item.role,now));refs[item.role]=self._store(self._source_evidence(item))
        return MappingProxyType(refs)

    def capture_mq_voltage(self, value, quality):
        """Capture synthetic ADC voltage from the trusted fixture provider."""
        now=self._now();self._capacity(1);cfg=self._mq_config
        if cfg is None:raise MeasurementRejected('MQ harness not configured')
        src=cfg.data['source'];n=m._number(value,'ADC voltage')
        if quality not in ('ok','good') or not src['minimum']<=n<=src['maximum']:raise MeasurementRejected('inadmissible ADC value or quality')
        if (src['role'],now) in self._captures:raise MeasurementRejected('duplicate capture identity')
        from iot.f02_registry import _scope_key
        def work():
            evidence=m.SourceEvidence(cfg.data['environment'],src['node'],src['channel'],_scope_key(self._farm,self._plot),src['sensor'],'voltage',src['method'],value,src['unit'],src['stage'],quality,now,cfg.identity)
            return m.source_result(evidence)
        result=self._transaction(work)
        self._captures.add((src['role'],now));item=SourceContribution(src['role'],cfg,result)
        return self._store(self._source_evidence(item))

    def mq_resistance(self, voltage_ref):
        """Derive resistance only from this context's synthetic ADC capture."""
        now=self._now();self._capacity(1);cfg=self._mq_config
        if cfg is None:raise MeasurementRejected('MQ harness not configured')
        record=self._get(voltage_ref)
        if record.policy is not None or len(record.sources)!=1 or record.sources[0].role!='mq_voltage' or record.sources[0].authority is not cfg or record.calculation is not record.sources[0].normalized:raise MeasurementRejected('owned ADC capture required')
        p=self._policy('divider',('mq135_load_divider',));adc=record.calculation.inputs[0];c=cfg.data['circuit']
        # Typed projections are required by the existing reference math. They
        # are pinned static constants, not time-varying registry observations.
        supply=m.SourceEvidence(adc.deployment,adc.node,'static-supply',adc.location,'circuit','voltage','static_config',c['supply_v'],'V','decoded','good',adc.observed_at,cfg.identity)
        load=m.SourceEvidence(adc.deployment,adc.node,'static-load',adc.location,'circuit','resistance','static_config',c['load_ohm'],'ohm','decoded','good',adc.observed_at,cfg.identity)
        circuit=MQCircuitEvidence(cfg,supply,load)
        def work():
            self._live(record.sources,now);out=self._execute(p,now,voltage=record.calculation,supply=supply,load=load)
            if out.status!='supported' or out.inputs!=(adc,supply,load):raise MeasurementRejected('MQ divider evidence mismatch')
            return out
        out=self._transaction(work)
        return self._store(SimulationEvidence('simulation',record.sources,out,m.ProfileIdentity(p.id,p.version,p.digest),self._authority._digest,'synthetic_circuit',True,True,context_details=(circuit,)))

    def mq_experimental_gas(self, resistance_ref, temperature_ref, humidity_ref):
        """Consume only internally derived resistance and managed ambient captures."""
        now=self._now();self._capacity(1);cfg=self._mq_config
        if cfg is None:raise MeasurementRejected('MQ harness not configured')
        resistance=self._get(resistance_ref);temp=self._get(temperature_ref);humidity=self._get(humidity_ref)
        divider=self._policy('divider',('mq135_load_divider',));p=self._policy('gas',('mq135_gas_log_fit',))
        expected=m.ProfileIdentity(divider.id,divider.version,divider.digest)
        if resistance.policy!=expected or resistance.classification!='synthetic_circuit' or len(resistance.context_details)!=1 or type(resistance.context_details[0]) is not MQCircuitEvidence or resistance.context_details[0].config is not cfg or len(resistance.sources)!=1 or resistance.sources[0].authority is not cfg:raise MeasurementRejected('owned MQ divider required')
        for record,role in ((temp,'temperature'),(humidity,'humidity')):
            if len(record.sources)!=1 or record.sources[0].role!=role or record.policy is not None or record.calculation is not record.sources[0].normalized:raise MeasurementRejected('managed ambient capture required')
        sources=resistance.sources+temp.sources+humidity.sources
        def work():
            self._live(sources,now);out=self._execute(p,now,resistance=resistance.calculation,temperature=temp.calculation,humidity=humidity.calculation)
            if out.status!='supported' or out.inputs!=resistance.calculation.inputs+temp.calculation.inputs+humidity.calculation.inputs:raise MeasurementRejected('MQ gas evidence mismatch')
            return out
        out=self._transaction(work)
        return self._store(SimulationEvidence('simulation',sources,out,m.ProfileIdentity(p.id,p.version,p.digest),self._authority._digest,'experimental',True,True,context_details=(resistance.context_details[0],resistance.calculation)))

    def counter_delta(self, previous_ref, current_ref):
        """Use only the exact operator-pinned synthetic run/classification."""
        now=self._now();self._capacity(1);cfg=self._counter_config
        if cfg is None:raise MeasurementRejected('counter run not configured')
        old=self._get(previous_ref);new=self._get(current_ref);p=self._policy('counter_delta',('same_boot_counter_delta',));d=cfg.data
        for record in (old,new):
            if record.policy is not None or len(record.sources)!=1 or record.sources[0].role!='counter' or record.calculation is not record.sources[0].normalized:raise MeasurementRejected('owned counter capture required')
        a,b=old.sources[0],new.sources[0];sa,sb=old.calculation.inputs[0],new.calculation.inputs[0]
        if a.authority!=b.authority or a.authority.boot_id!=d['boot_id'] or (sa.observed_at,sb.observed_at,sa.value,sb.value)!=(cfg.start,cfg.end,d['previous'],d['current']):raise MeasurementRejected('counter run evidence mismatch')
        run=CounterRunEvidence(cfg,a.authority.boot_id,cfg.start,cfg.end)
        def work():
            self._live((a,b),now)
            out=self._execute(p,now,previous=m.CounterObservation(sa,run.boot_id),current=m.CounterObservation(sb,run.boot_id),classification=d['classification'],classification_evidence=d['classification_reference'])
            if out.status!='supported' or out.inputs!=(sa,sb):raise MeasurementRejected('counter output evidence mismatch')
            return out
        out=self._transaction(work)
        return self._store(SimulationEvidence('simulation',(a,b),out,m.ProfileIdentity(p.id,p.version,p.digest),self._authority._digest,'synthetic_counter',True,True,context_details=(run,)))

    def counter_flow(self, delta_ref, *, quantity):
        """Derive volume or flow from an internally produced counter delta."""
        now=self._now();self._capacity(1);cfg=self._counter_config
        if cfg is None or quantity not in ('volume','flow'):raise MeasurementRejected('configured counter output required')
        record=self._get(delta_ref);dp=self._policy('counter_delta',('same_boot_counter_delta',));p=self._policy(quantity,('pulse_volume',) if quantity=='volume' else ('pulse_flow',))
        if record.policy!=m.ProfileIdentity(dp.id,dp.version,dp.digest) or record.classification!='synthetic_counter' or len(record.context_details)!=1 or type(record.context_details[0]) is not CounterRunEvidence or record.context_details[0].config is not cfg or len(record.sources)!=2:raise MeasurementRejected('owned counter delta required')
        run=record.context_details[0]
        def work():
            self._live(record.sources,now);out=self._execute(p,now,pulses=record.calculation,interval_start=run.start,interval_end=run.end,boot_id=run.boot_id)
            if out.status!='supported' or out.inputs!=record.calculation.inputs:raise MeasurementRejected('flow output evidence mismatch')
            return out
        out=self._transaction(work)
        return self._store(SimulationEvidence('simulation',record.sources,out,m.ProfileIdentity(p.id,p.version,p.digest),self._authority._digest,'synthetic_counter',True,True,context_details=(run,record.calculation)))

    def capture_switches(self, readings):
        """Capture two distinct synthetic discrete roles, not F01 telemetry."""
        now=self._now();self._capacity(2);cfg=self._switch_config
        if cfg is None or type(readings) is not dict or set(readings)!={'low','high'}:raise MeasurementRejected('two configured switch roles required')
        if any(type(pair) is not tuple or len(pair)!=2 or type(pair[0]) is not bool or pair[1] not in ('ok','good') for pair in readings.values()):raise MeasurementRejected('missing or inadmissible switch input')
        if any((role,now) in self._captures for role in readings):raise MeasurementRejected('duplicate capture identity')
        from iot.f02_registry import _scope_key
        def work():
            out=[]
            for role,(value,quality) in readings.items():
                source=cfg.data['sources'][role]
                e=m.SourceEvidence(cfg.data['environment'],source['node'],source['channel'],_scope_key(self._farm,self._plot),cfg.data['sensor'],'float_switch',cfg.data['method'],value,'boolean','decoded',quality,now,cfg.identity)
                out.append(SourceContribution(role,cfg,e))
            return tuple(out)
        entries=self._transaction(work);refs={}
        for item in entries:self._captures.add((item.role,now));refs[item.role]=self._store(self._source_evidence(item))
        return MappingProxyType(refs)

    def interpret_switches(self, low_ref, high_ref):
        now=self._now();self._capacity(1);cfg=self._switch_config
        if cfg is None:raise MeasurementRejected('switch harness not configured')
        low=self._get(low_ref);high=self._get(high_ref);p=self._policy('switches',('independent_float_switches',))
        for record,role in ((low,'low'),(high,'high')):
            if record.policy is not None or len(record.sources)!=1 or record.sources[0].role!=role or record.sources[0].authority is not cfg or record.calculation is not record.sources[0].normalized or type(record.calculation) is not m.SourceEvidence:raise MeasurementRejected('owned switch role required')
        sources=low.sources+high.sources
        def work():
            self._live(sources,now);out=self._execute(p,now,low=low.calculation,high=high.calculation)
            if out.status!='supported' or out.value!='uncommissioned' or out.inputs!=(low.calculation,high.calculation):raise MeasurementRejected('switch result evidence mismatch')
            return out
        out=self._transaction(work);q=p.parameters
        logical=m.tank_float_state_independent(low.calculation.value,high.calculation.value,low_active_high=q['low_active_high'],high_active_high=q['high_active_high'],commissioned=True)
        diagnostic=SwitchDiagnostic(cfg,logical)
        return self._store(SimulationEvidence('simulation',sources,out,m.ProfileIdentity(p.id,p.version,p.digest),self._authority._digest,'uncommissioned',True,True,context_details=(diagnostic,)))

    def capture_reference(self, value, quality):
        """Capture a pinned synthetic reference instrument's fixture reading."""
        now=self._now();self._capacity(1);cfg=self._reference_config
        if cfg is None or quality not in ('ok','good'):raise MeasurementRejected('admissible reference fixture required')
        d=cfg.data;ref=d['reference'];points=d['points']
        if d['kind']=='linear':
            offset=(now-cfg.start).total_seconds()
            if offset!=int(offset) or not 0<=offset<len(points):raise MeasurementRejected('reference outside approved run schedule')
            index=int(offset)
        else:
            if now!=cfg.end:raise MeasurementRejected('reference outside approved flow interval')
            index=0
        if type(value) is bool or m._number(value,'reference value')!=points[index]['reference']:raise MeasurementRejected('reference fixture value mismatch')
        if ('cal_reference',now) in self._captures:raise MeasurementRejected('duplicate capture identity')
        from iot.f02_registry import _scope_key
        def work():
            e=m.SourceEvidence(d['environment'],ref['node'],ref['channel'],_scope_key(self._farm,self._plot),ref['sensor'],ref['kind'],ref['method'],value,ref['unit'],'decoded',quality,now,cfg.identity)
            return SourceContribution('cal_reference',cfg,e)
        item=self._transaction(work);self._captures.add(('cal_reference',now));return self._store(self._source_evidence(item))

    def _reference_pair(self, source_ref, reference_ref, cfg, index):
        source=self._get(source_ref);reference=self._get(reference_ref)
        if source.policy is not None or len(source.sources)!=1 or source.sources[0].role!='cal_source' or source.calculation is not source.sources[0].normalized:raise MeasurementRejected('managed calibration source required')
        if reference.policy is not None or len(reference.sources)!=1 or reference.sources[0].role!='cal_reference' or reference.sources[0].authority is not cfg or reference.calculation is not reference.sources[0].normalized or type(reference.calculation) is not m.SourceEvidence:raise MeasurementRejected('owned reference instrument required')
        a=source.calculation.inputs[0];b=reference.calculation;point=cfg.data['points'][index]
        at=cfg.start+timedelta(seconds=index) if cfg.data['kind']=='linear' else cfg.end
        if (a.observed_at,b.observed_at,a.value,b.value)!=(at,at,point['source'],point['reference']):raise MeasurementRejected('calibration pair/run mismatch')
        return source.sources[0],reference.sources[0],a,b

    def fit_linear_reference(self, pairs):
        now=self._now();self._capacity(1);cfg=self._reference_config
        if cfg is None or cfg.data['kind']!='linear' or type(pairs) is not tuple or len(pairs)!=len(cfg.data['points']) or any(type(pair) is not tuple or len(pair)!=2 for pair in pairs):raise MeasurementRejected('approved linear run pairs required')
        p=self._policy('fit',('referenced_linear_fit',));items=tuple(self._reference_pair(*pair,cfg,i) for i,pair in enumerate(pairs));sources=tuple(x for item in items for x in item[:2])
        points=tuple(m.CalibrationPoint(item[2],item[3]) for item in items);run=ReferenceRunEvidence(cfg,cfg.start,cfg.end)
        def work():
            self._live(sources,now);out=self._execute(p,now,points=points)
            if type(out.result) is not m.ReferencedLinearFit or out.result.points!=points:raise MeasurementRejected('linear fit evidence mismatch')
            return out
        out=self._transaction(work)
        return self._store(SimulationEvidence('simulation',sources,out,m.ProfileIdentity(p.id,p.version,p.digest),self._authority._digest,'synthetic_reference_fit',True,True,context_details=(run,)))

    def fit_flow_reference(self, source_ref, reference_ref):
        now=self._now();self._capacity(1);cfg=self._reference_config
        if cfg is None or cfg.data['kind']!='flow':raise MeasurementRejected('approved flow reference run required')
        p=self._policy('fit',('referenced_flow_fit',));a,b,pulses,volume=self._reference_pair(source_ref,reference_ref,cfg,0);run=ReferenceRunEvidence(cfg,cfg.start,cfg.end)
        if a.authority.binding_created_at>cfg.start or a.authority.session_created_at>cfg.start or a.authority.boot_created_at>cfg.start:raise MeasurementRejected('run predates source authority')
        def work():
            self._live((a,b),now);out=self._execute(p,now,pulse_reference=pulses,volume_reference=volume,interval_start=cfg.start,interval_end=cfg.end)
            if type(out.result) is not m.ReferencedFlowCalibration or (out.result.pulse_reference,out.result.volume_reference)!=(pulses,volume):raise MeasurementRejected('flow fit evidence mismatch')
            return out
        out=self._transaction(work)
        return self._store(SimulationEvidence('simulation',(a,b),out,m.ProfileIdentity(p.id,p.version,p.digest),self._authority._digest,'synthetic_reference_fit',True,True,context_details=(run,)))

    def current_vpd(self, readings, *, policy):
        """Acquire both sources and calculate before the same read transaction ends."""
        now=self._now();self._capacity(3)
        p=self._policy(policy,('fao56_instantaneous_air_vpd','rule3_air_vpd_diagnostic'))
        if type(readings) is not dict or set(readings)!={'temperature','humidity'}:raise MeasurementRejected('two VPD readings required')
        def work():
            entries=self._prepare(readings,now);roles={item.role:item for item in entries}
            out=self._execute(p,now,temperature=roles['temperature'].normalized,humidity=roles['humidity'].normalized)
            if out.inputs!=(roles['temperature'].normalized.inputs[0],roles['humidity'].normalized.inputs[0]) or out.status!='supported':raise MeasurementRejected('VPD evidence mismatch')
            return entries,out
        entries,out=self._transaction(work)
        for item in entries:self._captures.add((item.role,now))
        # Keep one reference for the computation; its evidence retains each source.
        return self._store(SimulationEvidence('simulation',entries,out,m.ProfileIdentity(p.id,p.version,p.digest),self._authority._digest,'synthetic',True,True))

    def _single_source(self, ref, *, policy, formulas, classification):
        now=self._now();self._capacity(1);record=self._get(ref)
        p=self._policy(policy,formulas)
        if len(record.sources)!=1 or record.policy is not None or record.sources[0].normalized is not record.calculation:raise MeasurementRejected('captured source required')
        item=record.sources[0]
        if (policy,item.role) not in self._policy_sources:raise MeasurementRejected('policy not assigned to source role')
        if m._aware(item.normalized.inputs[0].observed_at)!=now:raise MeasurementRejected('calculation requires current capture')
        def work():
            self._live(record.sources,now)
            assignment=_calibration_assignment(item.authority,p) if p.formula=='linear_calibration' else None
            out=self._execute(p,now,input=record.calculation)
            if out.status!='supported' or out.inputs!=record.calculation.inputs:raise MeasurementRejected('calculation not supported')
            return out,assignment
        out,assignment=self._transaction(work)
        return self._store(SimulationEvidence('simulation',record.sources,out,m.ProfileIdentity(p.id,p.version,p.digest),self._authority._digest,classification,True,True,context_details=() if assignment is None else (assignment,)))

    def estimate_light(self, ref, *, policy):
        return self._single_source(ref,policy=policy,formulas=('lux_ppfd_estimate','lux_irradiance_estimate'),classification='experimental')

    def calibrate_current(self, ref, *, policy):
        """Synthetic reference only; policy/source mapping is trusted harness setup."""
        return self._single_source(ref,policy=policy,formulas=('linear_calibration',),classification='synthetic')

    def daily_light(self, refs, *, policy, local_date):
        now=self._now();self._capacity(1);p=self._policy(policy,('dli_civil_day_trapezoid',))
        if type(refs) is not tuple or not 2<=len(refs)<=256 or any(type(ref) is not object for ref in refs) or len(set(refs))!=len(refs):raise MeasurementRejected('distinct bounded history references required')
        records=tuple(self._get(ref) for ref in refs)
        if any(len(r.sources)!=1 or r.policy is None or r.classification!='experimental' for r in records):raise MeasurementRejected('context light estimates required')
        assignment=_dli_estimation_assignment(p)
        if any(r.policy!=assignment.ppfd_estimation_profile or type(r.calculation) is not m.MeasurementResult or not r.calculation.transformations or r.calculation.transformations[-1].identity!='lux_ppfd_estimate' or r.calculation.transformations[-1].profile!=assignment.ppfd_estimation_profile for r in records):raise MeasurementRejected('DLI estimation policy mismatch')
        sources=tuple(r.sources[0] for r in records)
        samples=tuple((r.calculation.inputs[0].observed_at,r.calculation) for r in records)
        def work():
            self._live((sources[0],),now)
            # Never reattach today's authority to earlier samples: require the
            # complete original snapshot to match for the entire series.
            if any(s.role!=sources[0].role or s.authority!=sources[0].authority for s in sources):raise MeasurementRejected('mixed captured authority history')
            out=self._execute(p,now,samples=samples,local_date=local_date)
            if type(out) is not m.DailyIntegral or out.result.inputs!=tuple(s.normalized.inputs[0] for s in sources):raise MeasurementRejected('daily evidence mismatch')
            return out
        out=self._transaction(work)
        return self._store(SimulationEvidence('simulation',sources,out,m.ProfileIdentity(p.id,p.version,p.digest),self._authority._digest,'experimental',True,True,context_details=(assignment,)))


MeasurementRejected=m.MeasurementRejected
