"""Explicit, pinned, in-process reference profiles; no persistence or device selection.

A digest is a content identity, not a signature or proof of physical calibration.
Caller configuration is trusted; never pass profile documents from a device.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from types import MappingProxyType

from iot.sensor_math_reference import MeasurementRejected, _aware, _number, _text

_CATALOG_TOKEN=object()
_PROFILE_KEYS=frozenset(('id','version','sensor_model','measurement_type','method','input_stage','input_unit','output_unit','formula','formula_version','coefficients','applicability','valid_from','valid_until','source_reference','verification_status','commissioning_status','uncertainty','calibration_evidence','permitted_transformation','digest'))
# Closed identities: data cannot name a Python function or expression.
_FORMULAS={('exact_units','1'),('bh1750_counts','1')}
_STATUSES={'exact_conversion','documented_decoding','documented_uncommissioned','synthetic','experimental','raw_only','physical_calibration'}

def canonical_digest(obj):
    try: data=json.dumps({k:v for k,v in obj.items() if k!='digest'},sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')
    except (TypeError,ValueError) as exc:raise MeasurementRejected('invalid profile content') from exc
    return sha256(data).hexdigest()

def _time(v):
    if not isinstance(v,str):raise MeasurementRejected('profile time required')
    try:return _aware(datetime.fromisoformat(v.replace('Z','+00:00')))
    except ValueError as exc:raise MeasurementRejected('invalid profile time') from exc

def _freeze(value):
    if isinstance(value,dict):return MappingProxyType({k:_freeze(v) for k,v in value.items()})
    if isinstance(value,list):return tuple(_freeze(v) for v in value)
    return value

def _pairs(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise MeasurementRejected('duplicate JSON key')
        d[k]=v
    return d

@dataclass(frozen=True)
class Profile:
    id: str
    version: str
    sensor_model: str
    measurement_type: str
    method: str
    input_stage: str
    input_unit: str
    output_unit: str
    formula: str
    formula_version: str
    coefficients: object
    applicability: object
    valid_from: datetime
    valid_until: datetime
    source_reference: str
    verification_status: str
    commissioning_status: str
    uncertainty: str
    calibration_evidence: str | None
    permitted_transformation: str
    digest: str


def _profile(d):
    if not isinstance(d,dict) or frozenset(d)!=_PROFILE_KEYS:raise MeasurementRejected('incomplete or unknown profile fields')
    for k in ('id','version','sensor_model','measurement_type','method','input_stage','input_unit','output_unit','formula','formula_version','source_reference','verification_status','commissioning_status','uncertainty','permitted_transformation','digest'):_text(d[k],k)
    if d['digest']!=canonical_digest(d):raise MeasurementRejected('profile digest mismatch')
    if (d['formula'],d['formula_version']) not in _FORMULAS or d['permitted_transformation']!=d['formula']:
        raise MeasurementRejected('unsupported formula')
    if d['verification_status'] not in _STATUSES or d['commissioning_status'] not in ('uncommissioned','synthetic','experimental','physically_commissioned'):
        raise MeasurementRejected('invalid status')
    # No physical commissioning is authorized by this offline reference catalog.
    status_matrix={
        'exact_conversion':'uncommissioned',
        'documented_decoding':'uncommissioned',
        'documented_uncommissioned':'uncommissioned',
        'synthetic':'synthetic',
        'experimental':'experimental',
        'raw_only':'uncommissioned',
    }
    if status_matrix.get(d['verification_status'])!=d['commissioning_status']:
        raise MeasurementRejected('unauthorized or inconsistent commissioning status')
    if d['calibration_evidence'] is not None:_text(d['calibration_evidence'],'calibration evidence')
    if not d['source_reference'].startswith(('https://','internal:')):raise MeasurementRejected('invalid source reference')
    a=d['applicability']
    if not isinstance(a,dict) or set(a)!={'minimum','maximum','unit'} or a['unit']!=d['input_unit'] or _number(a['minimum'],'minimum')>_number(a['maximum'],'maximum'):
        raise MeasurementRejected('invalid profile range')
    if not isinstance(d['coefficients'],dict):raise MeasurementRejected('coefficients object required')
    for name,c in d['coefficients'].items():
        _text(name,'coefficient name')
        if not isinstance(c,dict) or set(c)!={'value','unit'}:raise MeasurementRejected('coefficient value and dimensional unit required')
        _number(c['value'],'coefficient');_text(c['unit'],'coefficient unit')
    if d['formula']=='exact_units':
        supported={('air_temperature','°F','°C'),('air_temperature','°C','°C'),('air_temperature','K','°C'),
                   ('relative_humidity','fraction','%RH'),('relative_humidity','%RH','%RH'),
                   ('pressure','Pa','kPa'),('pressure','hPa','kPa'),('pressure','kPa','kPa'),
                   ('soil_ec','µS/cm','dS/m'),('soil_vwc','fraction','%VWC')}
        if (d['measurement_type'],d['input_unit'],d['output_unit']) not in supported or d['input_stage']!='decoded' or d['coefficients']:
            raise MeasurementRejected('invalid exact conversion profile')
    if d['formula']=='bh1750_counts':
        if (d['sensor_model'],d['measurement_type'],d['input_stage'],d['input_unit'],d['output_unit'])!=('BH1750FVI','illuminance','raw','count','lux') or set(d['coefficients'])!={'mtreg','mode'}:
            raise MeasurementRejected('invalid BH1750 profile')
        mt=d['coefficients']['mtreg'];mode=d['coefficients']['mode']
        if mt['unit']!='register' or type(mt['value']) is not int or not 31<=mt['value']<=254 or mode['unit']!='mode_code' or type(mode['value']) is not int or mode['value'] not in (1,2,3):
            raise MeasurementRejected('invalid BH1750 mode or MTreg')
    start,end=_time(d['valid_from']),_time(d['valid_until'])
    if start>=end:raise MeasurementRejected('invalid profile validity')
    values=dict(d);values['valid_from']=start;values['valid_until']=end
    values['coefficients']=_freeze(d['coefficients']);values['applicability']=_freeze(a)
    return Profile(**values)


class ProfileCatalog:
    """Immutable selected document set, created only by pinned configuration."""
    __slots__=('_profiles',)
    def __setattr__(self, name, value):
        raise AttributeError('immutable catalog')

    def __init__(self, profiles, *, _token=None):
        if _token is not _CATALOG_TOKEN:raise MeasurementRejected('use explicit pinned packaged configuration')
        records={}
        for raw in profiles:
            p=_profile(raw)
            key=(p.id,p.version)
            if key in records and records[key].digest!=p.digest:raise MeasurementRejected('conflicting profile identity')
            records[key]=p
        object.__setattr__(self,'_profiles',MappingProxyType(records))

    @classmethod
    def from_packaged(cls, relative_path, *, expected_sha256):
        # Restrict to the packaged reviewed profile directory, not arbitrary user paths.
        root=Path(__file__).resolve().parent.parent / 'config' / 'sensor_reference_profiles'
        if not isinstance(relative_path,str) or Path(relative_path).name!=relative_path or not relative_path.endswith('.json'):
            raise MeasurementRejected('packaged profile filename required')
        path=root / relative_path
        if path.is_symlink() or not path.is_file():raise MeasurementRejected('missing packaged profile')
        data=path.read_bytes()
        if len(data)>1_000_000 or sha256(data).hexdigest()!=expected_sha256:raise MeasurementRejected('catalog digest mismatch')
        try:parsed=json.loads(data,object_pairs_hook=_pairs,parse_constant=lambda _: (_ for _ in ()).throw(MeasurementRejected('invalid number')))
        except (ValueError,UnicodeDecodeError) as exc:raise MeasurementRejected('invalid catalog JSON') from exc
        if not isinstance(parsed,dict) or set(parsed)!={'catalog_version','profiles'} or parsed['catalog_version']!=1 or not isinstance(parsed['profiles'],list):raise MeasurementRejected('invalid catalog format')
        return cls(parsed['profiles'],_token=_CATALOG_TOKEN)

    def resolve(self, profile_id, version, *, now, sensor_model, measurement_type, method, input_stage, input_unit, output_unit):
        p=self._profiles.get((profile_id,version))
        if p is None:raise MeasurementRejected('unknown profile reference')
        if not p.valid_from<=_aware(now)<p.valid_until:raise MeasurementRejected('profile expired or not yet valid')
        if (p.sensor_model,p.measurement_type,p.method,p.input_stage,p.input_unit,p.output_unit)!=(sensor_model,measurement_type,method,input_stage,input_unit,output_unit):
            raise MeasurementRejected('profile and binding mismatch')
        if p.verification_status=='raw_only':raise MeasurementRejected('raw-only profile cannot normalize')
        return p

    def resolve_binding(self, binding, *, now, sensor_model, input_stage):
        """Offline lookup only; caller-constructed binding is not authority.

        Do not use for ingestion or trusted dispatch. Registry resolution and
        configured approval have not yet been implemented.
        """
        from iot.f02_registry import ChannelBinding
        if not isinstance(binding,ChannelBinding):raise MeasurementRejected('B2 channel binding required')
        if not binding.profile_id or not binding.profile_version:raise MeasurementRejected('binding has no profile reference')
        return self.resolve(binding.profile_id,binding.profile_version,now=now,sensor_model=sensor_model,
                            measurement_type=binding.measurement_type,method=binding.method,input_stage=input_stage,
                            input_unit=binding.native_unit,output_unit=binding.canonical_unit)

    def normalize(self, q, *, profile_id, version, now, sensor_model):
        from dataclasses import replace
        from iot.sensor_math_reference import Quantity, exact_convert, bh1750_lux
        if not isinstance(q,Quantity):raise MeasurementRejected('quantity required')
        p=self.resolve(profile_id,version,now=now,sensor_model=sensor_model,measurement_type=q.kind,method=q.method,input_stage=q.stage,input_unit=q.unit,output_unit=('lux' if q.kind=='illuminance' and q.stage=='raw' else {'air_temperature':'°C','relative_humidity':'%RH','pressure':'kPa','soil_ec':'dS/m','soil_vwc':'%VWC'}.get(q.kind,'')))
        if not p.applicability['minimum']<=q.value<=p.applicability['maximum']:
            raise MeasurementRejected('profile input range exceeded')
        if p.formula=='exact_units': out=exact_convert(q,p.output_unit)
        elif p.formula=='bh1750_counts':
            mode={1:'high',2:'high2',3:'low'}[p.coefficients['mode']['value']]
            out=bh1750_lux(q.value,mode=mode,mtreg=p.coefficients['mtreg']['value'],driver_state='raw_counts')
            out=replace(q,value=out.value,unit='lux',stage='decoded',transformations=q.transformations+('bh1750_counts:1',),derivation_status='documented_uncommissioned')
        else:raise MeasurementRejected('unsupported formula')
        return replace(out,profile_id=p.id,profile_version=p.version,input_provenance=out.input_provenance+(p.source_reference, 'sha256:'+p.digest),derivation_status=p.verification_status)


# R2-A: operator-pinned simulation approval history. This is a configuration
# boundary within this catalog, not a second persistent registry.
_AUTHORITY_TOKEN = object()
_BINDING_KEYS = frozenset(('environment','tenant','farm','plot','node','binding_revision',
                           'channel','hardware_inventory_ref','sensor_model','input_stage',
                           'profile_id','profile_version','profile_digest','execution_context',
                           'registry_verification_status'))
_BINDING_ID = ('environment','tenant','farm','plot','node','binding_revision','channel','hardware_inventory_ref')


@dataclass(frozen=True)
class RegistryProfileSnapshot:
    """Read-time evidence only; never a reusable transaction/ingestion token."""
    environment: str
    tenant: str
    farm: str
    plot: str
    node: str
    binding_revision: int
    channel: str
    hardware_inventory_ref: str
    measurement_type: str
    method: str
    native_unit: str
    canonical_unit: str
    registry_verification_status: str
    registry_calibration_ref: str
    registry_profile_id: str
    registry_profile_version: str
    deployment_status: str
    tenant_status: str
    plot_status: str
    node_role: str
    node_lifecycle: str
    binding_status: str
    channel_status: str
    telemetry_grant_status: str
    session_id: str
    boot_id: str
    credential_version: int
    profile: Profile
    configured_sensor_model: str
    configured_input_stage: str
    configured_profile_digest: str
    configured_execution_context: str
    approval_document_sha256: str


class ProfileAuthority:
    """Pinned operator configuration, not device data and not a signature.

    The supplied filenames and hashes are a trusted deployment configuration;
    an untrusted device must never choose or supply them. History is complete
    from revision 1 and internally chained. This cannot prevent an operator or
    older binary from deliberately selecting an older pinned chain.
    """
    __slots__=('_profiles','_states','_bindings','_digest','_revision')
    def __setattr__(self,name,value):raise AttributeError('immutable authority')
    def __init__(self, *, _token=None):
        if _token is not _AUTHORITY_TOKEN:raise MeasurementRejected('pinned reviewed history required')

    @classmethod
    def from_packaged_history(cls, documents):
        """Load explicit ordered (filename, SHA-256) pins from trusted config."""
        if not isinstance(documents,tuple) or not documents or len(documents)>100:
            raise MeasurementRejected('explicit complete history required')
        root=Path(__file__).resolve().parent.parent/'config'/'sensor_reference_profiles'
        prior_profiles={}; prior_states={}; prior_bindings={}; previous=None
        for revision,entry in enumerate(documents,1):
            if not isinstance(entry,tuple) or len(entry)!=2:raise MeasurementRejected('document pin required')
            name,pin=entry
            if not isinstance(name,str) or Path(name).name!=name or not name.endswith('.json') or not isinstance(pin,str) or len(pin)!=64 or any(c not in '0123456789abcdef' for c in pin):raise MeasurementRejected('invalid document pin')
            path=root/name
            if path.is_symlink() or not path.is_file():raise MeasurementRejected('missing authority document')
            data=path.read_bytes()
            if len(data)>1_000_000 or sha256(data).hexdigest()!=pin:raise MeasurementRejected('authority document digest mismatch')
            try: doc=json.loads(data,object_pairs_hook=_pairs,parse_constant=lambda _: (_ for _ in ()).throw(MeasurementRejected('invalid number')))
            except (ValueError,UnicodeDecodeError) as exc:raise MeasurementRejected('invalid authority document') from exc
            if not isinstance(doc,dict) or set(doc)!={'format','revision','previous_document_sha256','profiles','profile_states','bindings'} or doc['format']!='f02-profile-authority/1' or type(doc['revision']) is not int or doc['revision']!=revision or doc['previous_document_sha256']!=previous:
                raise MeasurementRejected('invalid authority history chain')
            if not all(isinstance(doc[k],list) for k in ('profiles','profile_states','bindings')):raise MeasurementRejected('invalid authority lists')
            profiles={}
            for raw in doc['profiles']:
                p=_profile(raw);key=(p.id,p.version)
                if key in profiles:raise MeasurementRejected('duplicate profile identity')
                profiles[key]=p
            if any(k not in profiles or profiles[k].digest!=v.digest for k,v in prior_profiles.items()):raise MeasurementRejected('profile history rewritten or removed')
            states={}
            for state in doc['profile_states']:
                if not isinstance(state,dict) or set(state)!={'id','version','state'} or state['state'] not in ('active','retired'):raise MeasurementRejected('invalid profile state')
                _text(state['id'],'profile id');_text(state['version'],'profile version')
                key=(state['id'],state['version'])
                if key in states or key not in profiles:raise MeasurementRejected('duplicate or unknown profile state')
                states[key]=state['state']
            if set(states)!=set(profiles) or any(v=='retired' and states.get(k)!='retired' for k,v in prior_states.items()):raise MeasurementRejected('missing or reactivated profile history')
            bindings={}
            for b in doc['bindings']:
                if not isinstance(b,dict) or set(b)!=_BINDING_KEYS:raise MeasurementRejected('invalid configured binding')
                for k in _BINDING_KEYS-{'binding_revision'}:_text(b[k],k)
                if type(b['binding_revision']) is not int or b['binding_revision']<1:raise MeasurementRejected('invalid binding revision')
                if b['execution_context']!='simulation_reference' or b['registry_verification_status'] not in ('synthetic','unverified'):
                    raise MeasurementRejected('unauthorized execution context or verification')
                from iot.f02_registry import _scope_key
                _scope_key(b['farm'],b['plot'])
                key=tuple(b[k] for k in _BINDING_ID)
                logical=key[:-1]
                if key in bindings or any(k[:-1]==logical for k in bindings):raise MeasurementRejected('ambiguous configured binding')
                p=profiles.get((b['profile_id'],b['profile_version']))
                if p is None or p.digest!=b['profile_digest'] or states[(p.id,p.version)]!='active' or (p.sensor_model,p.input_stage)!=(b['sensor_model'],b['input_stage']) or p.verification_status=='raw_only':raise MeasurementRejected('configuration/profile mismatch or inactive')
                if logical in prior_bindings and prior_bindings[logical]!=b:raise MeasurementRejected('configured binding history rewritten')
                bindings[key]=dict(b)
            prior_bindings.update({k[:-1]:v for k,v in bindings.items()})
            prior_profiles=profiles;prior_states=states;previous=pin
        obj=cls(_token=_AUTHORITY_TOKEN)
        object.__setattr__(obj,'_profiles',MappingProxyType(profiles))
        object.__setattr__(obj,'_states',MappingProxyType(states))
        object.__setattr__(obj,'_bindings',MappingProxyType({k:_freeze(v) for k,v in bindings.items()}))
        object.__setattr__(obj,'_digest',previous);object.__setattr__(obj,'_revision',revision)
        return obj

    def historical_profile(self, profile_id, version):
        """Lookup retained immutable content, with no present authorization."""
        p=self._profiles.get((profile_id,version))
        if p is None:raise MeasurementRejected('unknown historical profile')
        return p

    def historical_state(self, profile_id, version):
        """Current catalog state for a retained identity, not authorization."""
        self.historical_profile(profile_id,version)
        return self._states[(profile_id,version)]

    def resolve_registry(self, sessions, principal, session_id, *, tenant, farm, plot, node, binding_revision, channel, now):
        """Resolve from one owned B2 read transaction; no device profile override."""
        from iot.f02_sessions import Sessions, validate_replay
        from iot.f02_b23_validation import validate_boundary
        from iot.f02_schema import validate_schema
        from iot.f02_database import ProvisioningError
        from iot.f01_contracts import _identifier
        from iot.f02_registry import _scope_key
        if type(sessions) is not Sessions:raise ProvisioningError('managed sessions required')
        for val,name in ((tenant,'tenant'),(node,'node'),(channel,'channel'),(session_id,'session')):_identifier(val,name)
        _scope_key(farm,plot)
        if type(binding_revision) is not int or binding_revision<1:raise ProvisioningError('binding revision required')
        at=_aware(now);lease=sessions._registry._lease;c=lease._owned_connection()
        if c.in_transaction:raise ProvisioningError('transaction ownership required')
        try:
            c.execute('BEGIN')
            validate_schema(c,expected_environment=lease._environment)
            validate_boundary(c,required=True);validate_replay(c,environment=lease._environment)
            actual_node,actual_revision=sessions._authority(c,principal,node)
            if (actual_node,actual_revision)!=(node,binding_revision):raise ProvisioningError('current binding unavailable')
            row=c.execute("""SELECT s.boot_id FROM iot_session s JOIN iot_boot b
                ON (s.mode,s.environment,s.node_id,s.boot_id)=(b.mode,b.environment,b.node_id,b.boot_id)
                WHERE s.mode='simulation' AND s.environment=? AND s.node_id=? AND s.session_id=? AND s.state='active'
                AND s.credential_version=? AND s.binding_revision=? AND b.state='active'""",(lease._environment,node,session_id,principal.credential_version,binding_revision)).fetchone()
            if row is None:raise ProvisioningError('session unavailable')
            rows=c.execute("""SELECT m.hardware_inventory_ref,r.measurement_type,r.method,r.declared_unit,m.canonical_unit,
                r.calibration_ref,m.profile_id,m.profile_version,r.verification_status
                FROM iot_channel_revision r
                JOIN iot_node n ON (n.mode,n.environment,n.node_id,n.tenant_id)=(r.mode,r.environment,r.node_id,r.tenant_id)
                JOIN iot_plot p ON (p.mode,p.environment,p.tenant_id,p.farm_key,p.plot_key)=(r.mode,r.environment,r.tenant_id,r.farm_key,r.plot_key)
                JOIN iot_tenant t ON (t.mode,t.environment,t.tenant_id)=(r.mode,r.environment,r.tenant_id)
                JOIN iot_deployment d ON (d.mode,d.environment)=(r.mode,r.environment)
                JOIN iot_binding_revision br ON (br.mode,br.environment,br.node_id,br.binding_revision,br.tenant_id)=(r.mode,r.environment,r.node_id,r.binding_revision,r.tenant_id)
                JOIN iot_channel_grant g ON (g.mode,g.environment,g.node_id,g.binding_revision,g.channel_id)=(r.mode,r.environment,r.node_id,r.binding_revision,r.channel_id)
                JOIN f02_registry_channel_metadata m ON (m.mode,m.environment,m.node_id,m.binding_revision,m.channel_id)=(r.mode,r.environment,r.node_id,r.binding_revision,r.channel_id)
                WHERE r.mode='simulation' AND r.environment=? AND r.tenant_id=? AND r.farm_key=? AND r.plot_key=? AND r.node_id=? AND r.binding_revision=? AND r.channel_id=?
                AND n.lifecycle='active' AND n.node_role='main' AND p.status='active' AND t.status='active' AND d.status='active' AND br.status='active'
                AND r.status='enabled' AND g.grant_kind='telemetry_channel' AND g.status='active'""",(lease._environment,tenant,farm,plot,node,binding_revision,channel)).fetchall()
            if len(rows)!=1:raise ProvisioningError('channel authority unavailable')
            inventory,kind,method,native,canonical,base,pid,version,verification=rows[0]
            key=(lease._environment,tenant,farm,plot,node,binding_revision,channel,inventory)
            b=self._bindings.get(key)
            if b is None or not inventory or not pid or not version or base!=pid:raise MeasurementRejected('missing or conflicting approved registry metadata')
            p=self._profiles.get((pid,version))
            if p is None or self._states.get((pid,version))!='active' or (pid,version,p.digest,verification)!=(b['profile_id'],b['profile_version'],b['profile_digest'],b['registry_verification_status']):raise MeasurementRejected('registry profile approval mismatch')
            if (p.sensor_model,p.input_stage,p.measurement_type,p.method,p.input_unit,p.output_unit)!=(b['sensor_model'],b['input_stage'],kind,method,native,canonical):raise MeasurementRejected('profile and registry mismatch')
            if not p.valid_from<=at<p.valid_until:raise MeasurementRejected('profile outside validity')
            snapshot=RegistryProfileSnapshot(
                environment=lease._environment,tenant=tenant,farm=farm,plot=plot,node=node,
                binding_revision=binding_revision,channel=channel,hardware_inventory_ref=inventory,
                measurement_type=kind,method=method,native_unit=native,canonical_unit=canonical,
                registry_verification_status=verification,registry_calibration_ref=base,
                registry_profile_id=pid,registry_profile_version=version,
                deployment_status='active',tenant_status='active',plot_status='active',node_role='main',
                node_lifecycle='active',binding_status='active',channel_status='enabled',telemetry_grant_status='active',
                session_id=session_id,boot_id=row[0],credential_version=principal.credential_version,
                profile=p,configured_sensor_model=b['sensor_model'],configured_input_stage=b['input_stage'],
                configured_profile_digest=b['profile_digest'],configured_execution_context=b['execution_context'],approval_document_sha256=self._digest)
            lease._commit()
            return snapshot
        except BaseException:
            if c.in_transaction:lease._rollback()
            raise

    def bme280_temperature(self, sessions, principal, session_id, *, tenant, farm, plot, node, binding_revision, channel, now, observed_at, value, quality):
        """Minimal offline vertical slice, resolving authority on every call."""
        from iot.sensor_math_reference import SourceEvidence, ProfileIdentity, bme280_compensated, convert_measurement
        from iot.f02_registry import _scope_key
        snapshot=self.resolve_registry(sessions,principal,session_id,tenant=tenant,farm=farm,plot=plot,node=node,binding_revision=binding_revision,channel=channel,now=now)
        p=snapshot.profile
        if (p.sensor_model,p.measurement_type,p.method,p.input_stage,p.formula,p.formula_version,p.output_unit)!=( 'BME280','air_temperature','driver_compensated','decoded','exact_units','1','°C'):
            raise MeasurementRejected('not approved BME temperature conversion')
        if quality not in ('ok','good'):raise MeasurementRejected('inadmissible source quality')
        if not p.valid_from<=_aware(observed_at)<p.valid_until:raise MeasurementRejected('observation outside profile validity')
        n=_number(value,'reading')
        if not p.applicability['minimum']<=n<=p.applicability['maximum']:raise MeasurementRejected('profile input outside range')
        identity=ProfileIdentity(p.id,p.version,p.digest)
        source=SourceEvidence(snapshot.environment,node,channel,_scope_key(farm,plot),'BME280',p.measurement_type,p.method,value,p.input_unit,'decoded',quality,observed_at,identity)
        result=convert_measurement(bme280_compensated(source),p.output_unit)
        return snapshot,result
