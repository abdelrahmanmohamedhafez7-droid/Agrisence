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
_FORMULAS={('exact_units','1'),('bh1750_counts','1'),('modbus_affine','1')}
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
    schema_version: str | None = None
    register_encoding: object | None = None


def _profile(d):
    if not isinstance(d,dict):raise MeasurementRejected('profile object required')
    if d.get('schema_version')=='3':return _reference_policy(d)
    extension=frozenset(d)==_PROFILE_KEYS|{'schema_version','register_encoding'}
    if frozenset(d)!=_PROFILE_KEYS and not extension:raise MeasurementRejected('incomplete or unknown profile fields')
    if extension and (d['schema_version']!='2' or d['formula']!='modbus_affine'):raise MeasurementRejected('unsupported profile extension')
    if not extension and d['formula']=='modbus_affine':raise MeasurementRejected('Modbus profile extension required')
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
    if d['formula']=='modbus_affine':
        from iot.sensor_math_reference import RegisterSpec, ProfileIdentity, CANONICAL_UNITS
        e=d['register_encoding']
        fields={'reference','width','signed','byte_order','word_order','raw_min','raw_max','decoded_min','decoded_max','decoded_unit'}
        if not isinstance(e,dict) or set(e)!=fields or set(d['coefficients'])!={'scale','offset'}:
            raise MeasurementRejected('invalid Modbus schema')
        if (d['input_stage'],d['input_unit'])!=('raw','register') or d['measurement_type'] not in ('soil_temperature','soil_vwc','soil_ec','soil_ph','device_nitrogen','device_phosphorus','device_potassium'):
            raise MeasurementRejected('unsupported Modbus input')
        if d['verification_status'] not in ('synthetic','documented_uncommissioned') or d['commissioning_status'] not in ('synthetic','uncommissioned'):
            raise MeasurementRejected('uncommissioned Modbus profile required')
        if d['output_unit']!=CANONICAL_UNITS[d['measurement_type']]:raise MeasurementRejected('canonical Modbus output required')
        decoded=e['decoded_unit'];output=d['output_unit']
        conversions={('soil_temperature','°F','°C'),('soil_temperature','K','°C'),('soil_vwc','fraction','%VWC'),('soil_ec','µS/cm','dS/m')}
        if decoded!=output and (d['measurement_type'],decoded,output) not in conversions:raise MeasurementRejected('unsupported Modbus conversion chain')
        scale=d['coefficients']['scale'];offset=d['coefficients']['offset']
        RegisterSpec(e['reference'],e['width'],e['signed'],e['byte_order'],e['word_order'],scale['value'],offset['value'],scale['unit'],offset['unit'],e['raw_min'],e['raw_max'],e['decoded_min'],e['decoded_max'],d['measurement_type'],decoded,d['sensor_model'],d['method'],ProfileIdentity(d['id'],d['version'],d['digest']))
        if (a['minimum'],a['maximum'])!=(e['raw_min'],e['raw_max']):raise MeasurementRejected('Modbus raw range mismatch')
    start,end=_time(d['valid_from']),_time(d['valid_until'])
    if start>=end:raise MeasurementRejected('invalid profile validity')
    values=dict(d);values['valid_from']=start;values['valid_until']=end
    values['coefficients']=_freeze(d['coefficients']);values['applicability']=_freeze(a)
    if extension:values['register_encoding']=_freeze(d['register_encoding'])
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
            if type(p) is not Profile:raise MeasurementRejected('reference policies require ProfileAuthority')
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
    binding_created_at: datetime
    session_created_at: datetime
    boot_created_at: datetime
    profile: Profile
    configured_sensor_model: str
    configured_input_stage: str
    configured_profile_digest: str
    configured_execution_context: str
    approval_document_sha256: str


@dataclass(frozen=True)
class CurrentSourceBinding:
    """Operator-trusted harness role assignment, never device-supplied authority."""
    role: str
    principal: object
    session_id: str
    node: str
    binding_revision: int
    channel: str
    profile_id: str
    profile_version: str
    profile_digest: str


@dataclass(frozen=True)
class CurrentIntegrationResult:
    """Read-time evidence, not a capability or a durable ingestion token.

    Construction of this public record does not authorize reuse. Only the
    managed transaction entry point resolves current registry state.
    """
    deployment_mode: str
    roles: tuple[str, ...]
    sources: tuple[RegistryProfileSnapshot, ...]
    source_results: tuple[object, ...]
    calculation: object
    approval_document_sha256: str
    model_eligible: bool = False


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
                # B2's immutable channel identity is independent of scope and inventory.
                logical=(b['environment'],b['node'],b['binding_revision'],b['channel'])
                if key in bindings or any((v['environment'],v['node'],v['binding_revision'],v['channel'])==logical for v in bindings.values()):raise MeasurementRejected('ambiguous configured binding')
                p=profiles.get((b['profile_id'],b['profile_version']))
                if type(p) is not Profile or p.digest!=b['profile_digest'] or states[(p.id,p.version)]!='active' or (p.sensor_model,p.input_stage)!=(b['sensor_model'],b['input_stage']) or p.verification_status=='raw_only':raise MeasurementRejected('configuration/profile mismatch or inactive')
                if logical in prior_bindings and prior_bindings[logical]!=b:raise MeasurementRejected('configured binding history rewritten')
                bindings[key]=dict(b)
            prior_bindings.update({(v['environment'],v['node'],v['binding_revision'],v['channel']):v for v in bindings.values()})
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

    def execute_reference(self, profile_id, version, *, digest, now, **inputs):
        """Operator-selected offline policy; input records are not authenticated."""
        p=self._profiles.get((profile_id,version))
        if type(p) is not ReferencePolicy or self._states.get((profile_id,version))!='active' or p.digest!=digest:
            raise MeasurementRejected('active approved reference policy required')
        if not p.valid_from<=_aware(now)<p.valid_until:raise MeasurementRejected('reference policy outside validity')
        return _execute_reference_policy(p, inputs, _aware(now))

    def resolve_registry(self, sessions, principal, session_id, *, tenant, farm, plot, node, binding_revision, channel, now):
        """Resolve from one owned B2 read transaction; no device profile override."""
        from iot.f02_database import ProvisioningError
        from iot.f02_sessions import Sessions
        if type(sessions) is not Sessions:raise ProvisioningError('managed sessions required')
        lease=sessions._registry._lease;c=lease._owned_connection()
        if c.in_transaction:raise ProvisioningError('transaction ownership required')
        try:
            c.execute('BEGIN')
            snapshot=self._resolve_registry_in_transaction(sessions,principal,session_id,tenant=tenant,farm=farm,plot=plot,node=node,binding_revision=binding_revision,channel=channel,now=now)
            lease._commit()
            return snapshot
        except BaseException:
            if c.in_transaction:lease._rollback()
            raise

    def _resolve_registry_in_transaction(self, sessions, principal, session_id, *, tenant, farm, plot, node, binding_revision, channel, now):
        """Internal only: caller owns one already-open read transaction."""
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
        if not c.in_transaction:raise ProvisioningError('owned read transaction required')
        validate_schema(c,expected_environment=lease._environment)
        validate_boundary(c,required=True);validate_replay(c,environment=lease._environment)
        actual_node,actual_revision=sessions._authority(c,principal,node)
        if (actual_node,actual_revision)!=(node,binding_revision):raise ProvisioningError('current binding unavailable')
        row=c.execute("""SELECT s.boot_id,s.created_at_utc,b.created_at_utc FROM iot_session s JOIN iot_boot b
            ON (s.mode,s.environment,s.node_id,s.boot_id)=(b.mode,b.environment,b.node_id,b.boot_id)
            WHERE s.mode='simulation' AND s.environment=? AND s.node_id=? AND s.session_id=? AND s.state='active'
            AND s.credential_version=? AND s.binding_revision=? AND b.state='active'""",(lease._environment,node,session_id,principal.credential_version,binding_revision)).fetchone()
        if row is None:raise ProvisioningError('session unavailable')
        rows=c.execute("""SELECT m.hardware_inventory_ref,r.measurement_type,r.method,r.declared_unit,m.canonical_unit,
            r.calibration_ref,m.profile_id,m.profile_version,r.verification_status,br.created_at_utc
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
        inventory,kind,method,native,canonical,base,pid,version,verification,binding_created=rows[0]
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
            binding_created_at=_time(binding_created),session_created_at=_time(row[1]),boot_created_at=_time(row[2]),
            profile=p,configured_sensor_model=b['sensor_model'],configured_input_stage=b['input_stage'],
            configured_profile_digest=b['profile_digest'],configured_execution_context=b['execution_context'],approval_document_sha256=self._digest)
        return snapshot

    def normalize_registry(self, sessions, principal, session_id, *, tenant, farm, plot, node, binding_revision, channel, now, observed_at, value, quality):
        """Narrow BME/BH/Modbus reference normalization, never event ingestion.

        ``now`` is a trusted harness clock, not device time. In this bounded
        simulation policy observations must equal that clock exactly: no
        historical replay, future observations, or freshness inference.
        """
        snapshot=self.resolve_registry(sessions,principal,session_id,tenant=tenant,farm=farm,plot=plot,node=node,binding_revision=binding_revision,channel=channel,now=now)
        return self._normalize_snapshot(snapshot,now=now,observed_at=observed_at,value=value,quality=quality)

    def _normalize_snapshot(self, snapshot, *, now, observed_at, value, quality):
        from iot.sensor_math_reference import SourceEvidence, ProfileIdentity, bme280_compensated, convert_measurement, decode_bh1750, decode_modbus, RegisterSpec
        from iot.f02_registry import _scope_key
        node,channel,farm,plot=snapshot.node,snapshot.channel,snapshot.farm,snapshot.plot
        p=snapshot.profile;at=_aware(now);observed=_aware(observed_at)
        if snapshot.session_created_at<snapshot.binding_created_at or snapshot.session_created_at<snapshot.boot_created_at:
            raise MeasurementRejected('inconsistent binding, boot or session time')
        if observed!=at or observed<max(snapshot.binding_created_at,snapshot.session_created_at,snapshot.boot_created_at):raise MeasurementRejected('observation must be at current trusted fixture time after binding and session')
        if not p.valid_from<=observed<p.valid_until:raise MeasurementRejected('observation outside profile validity')
        if quality not in ('ok','good'):raise MeasurementRejected('inadmissible source quality')
        if p.formula!='modbus_affine':
            n=_number(value,'reading')
            if not p.applicability['minimum']<=n<=p.applicability['maximum']:raise MeasurementRejected('profile input outside range')
        identity=ProfileIdentity(p.id,p.version,p.digest)
        source=SourceEvidence(snapshot.environment,node,channel,_scope_key(farm,plot),p.sensor_model,p.measurement_type,p.method,value,p.input_unit,p.input_stage,quality,observed_at,identity)
        if (p.formula,p.formula_version,p.sensor_model,p.method)==('exact_units','1','BME280','driver_compensated') and p.measurement_type in ('air_temperature','relative_humidity','pressure'):
            result=convert_measurement(bme280_compensated(source),p.output_unit)
        elif (p.formula,p.formula_version)==('bh1750_counts','1'):
            mode={1:'high',2:'high2',3:'low'}[p.coefficients['mode']['value']]
            result=decode_bh1750(source,mode=mode,mtreg=p.coefficients['mtreg']['value'],profile=identity)
        elif (p.formula,p.formula_version)==('modbus_affine','1'):
            e=p.register_encoding;c=p.coefficients
            if not isinstance(value,tuple) or len(value)!=e['width']//16:raise MeasurementRejected('register width mismatch')
            spec=RegisterSpec(e['reference'],e['width'],e['signed'],e['byte_order'],e['word_order'],c['scale']['value'],c['offset']['value'],c['scale']['unit'],c['offset']['unit'],e['raw_min'],e['raw_max'],e['decoded_min'],e['decoded_max'],p.measurement_type,e['decoded_unit'],p.sensor_model,p.method,identity)
            result=decode_modbus(source,spec)
            if result.unit!=p.output_unit:result=convert_measurement(result,p.output_unit)
        else:raise MeasurementRejected('profile formula not implemented for registry normalization')
        # The selected sensor profile authorizes the complete normalization
        # chain, including exact conversion following BME/Modbus decoding.
        from dataclasses import replace
        if result.transformations:
            last=replace(result.transformations[-1],profile=identity)
            result=replace(result,transformations=result.transformations[:-1]+(last,))
        return snapshot,result

    def execute_current_vpd(self, sessions, *, tenant, farm, plot, now, policy_id,
                            policy_version, policy_digest, role_bindings, readings):
        """Narrow trusted-harness current VPD slice, not ingestion.

        Role assignments, policy pin, clock and readings are supplied by the
        trusted simulation operator/provider, not authenticated device input.
        Both registry resolutions and computation share one owned read
        transaction; no preconstructed result or envelope is accepted.
        """
        from iot.f02_database import ProvisioningError
        from iot.f02_sessions import Sessions, SyntheticPrincipal
        from iot.f02_registry import _scope_key
        from iot.sensor_math_reference import MeasurementResult
        if type(sessions) is not Sessions:raise ProvisioningError('managed sessions required')
        if type(role_bindings) is not tuple or len(role_bindings)!=2 or any(type(x) is not CurrentSourceBinding for x in role_bindings):raise MeasurementRejected('two fixed source roles required')
        if {b.role for b in role_bindings}!={'temperature','humidity'}:raise MeasurementRejected('exact VPD roles required')
        if len({(b.node,b.binding_revision,b.channel) for b in role_bindings})!=2:raise MeasurementRejected('distinct source channels required')
        if type(readings) is not dict or set(readings)!={'temperature','humidity'} or any(type(v) is not tuple or len(v)!=2 for v in readings.values()):raise MeasurementRejected('role readings must be value and quality')
        policy=self._profiles.get((policy_id,policy_version))
        if type(policy) is not ReferencePolicy or policy.formula not in ('fao56_instantaneous_air_vpd','rule3_air_vpd_diagnostic') or self._states.get((policy_id,policy_version))!='active' or policy.digest!=policy_digest:raise MeasurementRejected('approved VPD policy required')
        if policy.parameters['location']!=_scope_key(farm,plot):raise MeasurementRejected('policy location does not match registry scope')
        lease=sessions._registry._lease;c=lease._owned_connection()
        if c.in_transaction:raise ProvisioningError('transaction ownership required')
        try:
            c.execute('BEGIN')
            snapshots=[];normalized=[];inputs={}
            for b in role_bindings:
                if type(b.principal) is not SyntheticPrincipal:raise MeasurementRejected('synthetic principal required')
                snap=self._resolve_registry_in_transaction(sessions,b.principal,b.session_id,tenant=tenant,farm=farm,plot=plot,node=b.node,binding_revision=b.binding_revision,channel=b.channel,now=now)
                if (snap.profile.id,snap.profile.version,snap.profile.digest)!=(b.profile_id,b.profile_version,b.profile_digest):raise MeasurementRejected('configured source profile mismatch')
                value,quality=readings[b.role]
                _,result=self._normalize_snapshot(snap,now=now,observed_at=now,value=value,quality=quality)
                if type(result) is not MeasurementResult or result.status!='supported':raise MeasurementRejected('unsupported source normalization')
                snapshots.append(snap);normalized.append(result);inputs[b.role]=result
            result=self.execute_reference(policy_id,policy_version,digest=policy_digest,now=now,**inputs)
            if type(result) is not MeasurementResult or result.model_eligible is not False:raise MeasurementRejected('unexpected integrated output')
            out=CurrentIntegrationResult('simulation',tuple(b.role for b in role_bindings),tuple(snapshots),tuple(normalized),result,self._digest)
            lease._commit()
            return out
        except BaseException:
            if c.in_transaction:lease._rollback()
            raise

    def bme280_temperature(self, sessions, principal, session_id, *, tenant, farm, plot, node, binding_revision, channel, now, observed_at, value, quality):
        """Compatibility name for the now-current strict BME temperature slice."""
        snapshot,result=self.normalize_registry(sessions,principal,session_id,tenant=tenant,farm=farm,plot=plot,node=node,binding_revision=binding_revision,channel=channel,now=now,observed_at=observed_at,value=value,quality=quality)
        if (snapshot.profile.sensor_model,snapshot.profile.measurement_type)!=('BME280','air_temperature'):
            raise MeasurementRejected('not approved BME temperature conversion')
        return snapshot,result


# Offline-only dispatchers. These do NOT perform registry resolution and no
# argument here represents authorization, profile approval, or authentication.
# R2-C must resolve and authenticate all sources and histories transactionally.
def _offline_args(version, arguments, expected):
    if version != '1' or frozenset(arguments) != frozenset(expected):
        raise MeasurementRejected('unsupported formula version or argument schema')


def offline_single_source(formula, version, source, **arguments):
    """Closed R1 single-source arithmetic; caller records are untrusted evidence."""
    from iot import sensor_math_reference as m
    if formula=='exact_units':
        _offline_args(version,arguments,('target_unit',))
        return m.convert_measurement(source,arguments['target_unit'])
    if formula=='bme280_driver_compensated_input':
        _offline_args(version,arguments,())
        return m.bme280_compensated(source)
    if formula=='modbus_affine':
        _offline_args(version,arguments,('spec',))
        return m.decode_modbus(source,arguments['spec'])
    if formula=='bh1750_counts':
        _offline_args(version,arguments,('mode','mtreg','profile'))
        return m.decode_bh1750(source,mode=arguments['mode'],mtreg=arguments['mtreg'],profile=arguments['profile'])
    if formula=='linear_calibration':
        _offline_args(version,arguments,('spec',))
        return m.calibrate_measurement(source,arguments['spec'])
    if formula in ('lux_ppfd_estimate','lux_irradiance_estimate'):
        _offline_args(version,arguments,('spec',))
        spec=arguments['spec'];expected='ppfd' if formula=='lux_ppfd_estimate' else 'irradiance'
        if type(spec) is not m.LightEstimateSpec or spec.quantity!=expected:raise MeasurementRejected('light estimate formula/spec mismatch')
        return m.estimate_light(source,spec)
    raise MeasurementRejected('unsupported single-source formula')


def offline_multi_source(formula, version, **arguments):
    """Closed offline R1 derivations; all source and policy assertions are untrusted."""
    from iot import sensor_math_reference as m
    if formula in ('fao56_instantaneous_air_vpd','rule3_air_vpd_diagnostic'):
        _offline_args(version,arguments,('temperature','humidity','policy'))
        if formula=='fao56_instantaneous_air_vpd':return m.derive_air_vpd(arguments['temperature'],arguments['humidity'],arguments['policy'])
        return m.derive_rule3_air_diagnostic(arguments['temperature'],arguments['humidity'],arguments['policy'])
    if formula=='mq135_load_divider':
        _offline_args(version,arguments,('voltage','context'))
        return m.mq135_resistance(arguments['voltage'],arguments['context'])
    if formula=='mq135_gas_log_fit':
        _offline_args(version,arguments,('resistance','temperature','humidity','fit','policy'))
        return m.mq135_experimental_gas(arguments['resistance'],arguments['temperature'],arguments['humidity'],fit=arguments['fit'],policy=arguments['policy'])
    if formula=='same_boot_counter_delta':
        _offline_args(version,arguments,('previous','current','modulus','classification','classification_evidence'))
        return m.counter_delta(arguments['previous'],arguments['current'],modulus=arguments['modulus'],classification=arguments['classification'],classification_evidence=arguments['classification_evidence'])
    if formula in ('pulse_volume','pulse_flow'):
        _offline_args(version,arguments,('pulses','interval_start','interval_end','boot_id','calibration'))
        out=m.flow_measurement(arguments['pulses'],interval_start=arguments['interval_start'],interval_end=arguments['interval_end'],boot_id=arguments['boot_id'],calibration=arguments['calibration'])
        return out[0 if formula=='pulse_volume' else 1]
    if formula=='independent_float_switches':
        _offline_args(version,arguments,('low','high','configuration'))
        return m.interpret_tank(arguments['low'],arguments['high'],arguments['configuration'])
    raise MeasurementRejected('unsupported multi-source formula')


def offline_time_series(formula, version, **arguments):
    """Integrate an explicitly specified civil day; no profile authorization."""
    from iot import sensor_math_reference as m
    if formula!='dli_civil_day_trapezoid':raise MeasurementRejected('unsupported time-series formula')
    _offline_args(version,arguments,('samples','local_date','timezone_info','max_gap_seconds','min_coverage'))
    return m.integrate_daily_ppfd(arguments['samples'],local_date=arguments['local_date'],timezone_info=arguments['timezone_info'],max_gap_seconds=arguments['max_gap_seconds'],min_coverage=arguments['min_coverage'])


def offline_reference_fit(operation, version, **arguments):
    """Referenced fitting preserves arithmetic evidence, never physical approval."""
    from iot import sensor_math_reference as m
    if operation=='referenced_linear_fit':
        _offline_args(version,arguments,('points','profile','instrument_reference','max_pair_skew_seconds'))
        return m.fit_referenced_linear(arguments['points'],profile=arguments['profile'],instrument_reference=arguments['instrument_reference'],max_pair_skew_seconds=arguments['max_pair_skew_seconds'])
    if operation=='referenced_flow_fit':
        _offline_args(version,arguments,('pulse_reference','volume_reference','profile','reference_instrument','run'))
        return m.fit_flow_reference(arguments['pulse_reference'],arguments['volume_reference'],profile=arguments['profile'],reference_instrument=arguments['reference_instrument'],run=arguments['run'])
    raise MeasurementRejected('unsupported reference fit')


@dataclass(frozen=True)
class ReferenceFitResult:
    """Offline fitting evidence, not model or instrument authorization."""
    profile: object
    result: object
    model_eligible: bool = False


@dataclass(frozen=True)
class ReferencePolicy:
    """Schema 3 offline policy. Its input assertions are not authority."""
    id: str
    version: str
    schema_version: str
    formula: str
    formula_version: str
    execution_context: str
    classification: str
    valid_from: datetime
    valid_until: datetime
    evidence: str
    roles: object
    output: object
    parameters: object
    digest: str


_POLICY_KEYS={'id','version','schema_version','formula','formula_version','execution_context','classification','valid_from','valid_until','evidence','roles','output','parameters','digest'}
_POLICY_OUTPUTS={
 'linear_calibration':('air_temperature','°C','calibrated'),
 'lux_ppfd_estimate':('ppfd','µmol/m²/s','estimated'),
 'lux_irradiance_estimate':('irradiance','W/m²','estimated'),
 'fao56_instantaneous_air_vpd':('air_vpd','kPa','derived'),
 'rule3_air_vpd_diagnostic':('air_vpd','kPa','derived'),
 'dli_civil_day_trapezoid':('dli','mol/m²','derived'),
 'mq135_load_divider':('resistance','ohm','derived'),
 'mq135_gas_log_fit':('experimental_gas_concentration','ppm','estimated'),
 'same_boot_counter_delta':('flow_pulses','count','derived'),
 'pulse_volume':('water_volume','mL','derived'),
 'pulse_flow':('water_flow','mL/min','derived'),
 'independent_float_switches':('tank_state','discrete_state','derived'),
 'referenced_linear_fit':('reference_linear_fit','fit','derived'),
 'referenced_flow_fit':('reference_flow_fit','pulses/L','derived'),
}
_POLICY_ROLES={
 'linear_calibration':{'input':('air_temperature','°C','decoded')},
 'lux_ppfd_estimate':{'input':('illuminance','lux','decoded')},
 'lux_irradiance_estimate':{'input':('illuminance','lux','decoded')},
 'fao56_instantaneous_air_vpd':{'temperature':('air_temperature','°C','decoded'),'humidity':('relative_humidity','%RH','decoded')},
 'rule3_air_vpd_diagnostic':{'temperature':('air_temperature','°C','decoded'),'humidity':('relative_humidity','%RH','decoded')},
 'dli_civil_day_trapezoid':{'samples':('ppfd','µmol/m²/s','decoded')},
 'mq135_load_divider':{'voltage':('voltage','V','decoded'),'supply':('voltage','V','decoded'),'load':('resistance','ohm','decoded')},
 'mq135_gas_log_fit':{'resistance':('resistance','ohm','derived'),'temperature':('air_temperature','°C','decoded'),'humidity':('relative_humidity','%RH','decoded')},
 'same_boot_counter_delta':{'previous':('flow_pulses','count','decoded'),'current':('flow_pulses','count','decoded')},
 'pulse_volume':{'pulses':('flow_pulses','count','derived')},
 'pulse_flow':{'pulses':('flow_pulses','count','derived')},
 'independent_float_switches':{'low':('float_switch','boolean','decoded'),'high':('float_switch','boolean','decoded')},
 'referenced_linear_fit':{'points':('calibration_points','pairs','decoded')},
 'referenced_flow_fit':{'pulse_reference':('flow_pulses','count','decoded'),'volume_reference':('water_volume','mL','decoded')},
}


def _measure(params,name,unit,*,integer=False):
    v=params.get(name)
    if not isinstance(v,dict) or set(v)!={'value','unit'} or v['unit']!=unit:raise MeasurementRejected('invalid parameter dimensions: '+name)
    if integer and type(v['value']) is not int:raise MeasurementRejected('integer parameter required: '+name)
    _number(v['value'],name)
    return v['value']


def _reference_policy(d):
    from iot import sensor_math_reference as m
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    if set(d)!=_POLICY_KEYS:raise MeasurementRejected('invalid reference policy fields')
    for key in ('id','version','evidence','formula','formula_version','execution_context','classification','digest'):_text(d[key],key)
    f=d['formula'];params=d['parameters']
    if d['schema_version']!='3' or f not in _POLICY_OUTPUTS or d['formula_version']!='1' or d['execution_context']!='offline_reference':raise MeasurementRejected('unsupported policy formula/version/context')
    if d['digest']!=canonical_digest(d):raise MeasurementRejected('reference policy digest mismatch')
    if not d['evidence'].startswith('internal:'):raise MeasurementRejected('synthetic policy evidence must be internal')
    allowed_classes=('experimental',) if f in ('lux_ppfd_estimate','lux_irradiance_estimate','mq135_gas_log_fit') else ('synthetic','uncommissioned')
    if d['classification'] not in allowed_classes:raise MeasurementRejected('invalid offline classification')
    if not isinstance(params,dict) or not isinstance(d['roles'],dict) or not isinstance(d['output'],dict):raise MeasurementRejected('typed policy objects required')
    expected_roles={name:{'kind':v[0],'unit':v[1],'stage':v[2]} for name,v in _POLICY_ROLES[f].items()}
    if f=='linear_calibration':
        role=d['roles'].get('input')
        if set(d['roles'])!={'input'} or not isinstance(role,dict) or set(role)!={'kind','unit','stage'} or set(d['output'])!={'kind','unit','stage'}:raise MeasurementRejected('unsupported linear roles or output')
        for v in tuple(role.values())+tuple(d['output'].values()):_text(v,'linear role or output')
        if role['stage'] not in ('decoded','converted') or d['output']['stage']!='calibrated' or role['kind']!=d['output']['kind'] or role['kind'] not in m.MEASUREMENT_UNITS or role['unit'] not in m.MEASUREMENT_UNITS[role['kind']] or d['output']['unit'] not in m.MEASUREMENT_UNITS[role['kind']]:raise MeasurementRejected('unsupported linear roles or output')
    else:
        if set(d['roles'])!=set(expected_roles) or d['output']!=dict(zip(('kind','unit','stage'),_POLICY_OUTPUTS[f])):raise MeasurementRejected('unsupported role or output semantics')
        for name,expected in expected_roles.items():
            actual=d['roles'][name]
            if not isinstance(actual,dict) or set(actual)!={'kind','unit','stage'} or (actual['kind'],actual['unit'])!=(expected['kind'],expected['unit']):raise MeasurementRejected('unsupported role semantics')
            stages={'input':('decoded','converted','calibrated'), 'temperature':('decoded','converted','calibrated'), 'humidity':('decoded','converted','calibrated'), 'samples':('decoded','converted','calibrated','estimated'), 'voltage':('decoded','converted','calibrated'), 'pulses':('decoded','derived')}.get(name,(expected['stage'],))
            if actual['stage'] not in stages:raise MeasurementRejected('unsupported input stage')
    identity=m.ProfileIdentity(d['id'],d['version'],d['digest'])
    def schema(fields):
        if set(params)!=set(fields):raise MeasurementRejected('missing or extra policy parameters')
    def text(name):return _text(params.get(name),name)
    def num(name,unit,integer=False):return _measure(params,name,unit,integer=integer)
    def pairing():
        if not isinstance(params['temperature_methods'],list) or not isinstance(params['humidity_methods'],list):raise MeasurementRejected('method lists required')
        return m.PairingPolicy(num('max_skew','s'),text('location'),tuple(params['temperature_methods']),tuple(params['humidity_methods']))
    if f=='linear_calibration':
        schema(('factor','offset','minimum','maximum','reference'))
        r=d['roles']['input'];output=d['output']['unit'];factor_unit=f"{output}/{r['unit']}"
        m.LinearCalibration(identity,r['kind'],r['unit'],output,num('factor',factor_unit),num('offset',output),factor_unit,output,num('minimum',r['unit']),num('maximum',r['unit']),d['classification'],text('reference'))
    elif f in ('lux_ppfd_estimate','lux_irradiance_estimate'):
        schema(('coefficient','minimum','maximum','spectrum_reference'))
        quantity='ppfd' if f=='lux_ppfd_estimate' else 'irradiance';unit='µmol/m²/s/lux' if quantity=='ppfd' else 'lm/W'
        m.LightEstimateSpec(identity,quantity,num('coefficient',unit),unit,num('minimum','lux'),num('maximum','lux'),text('spectrum_reference'),'experimental')
    elif f in ('fao56_instantaneous_air_vpd','rule3_air_vpd_diagnostic'):
        schema(('max_skew','location','temperature_methods','humidity_methods'));pairing()
    elif f=='dli_civil_day_trapezoid':
        schema(('timezone','max_gap','min_coverage','source_profile_id','source_profile_version','source_profile_digest','source_method'))
        try:ZoneInfo(text('timezone'))
        except (ZoneInfoNotFoundError,ValueError) as exc:raise MeasurementRejected('unknown time zone') from exc
        if not 0<num('max_gap','s')<=86400 or not 0<num('min_coverage','fraction')<=1:raise MeasurementRejected('invalid DLI policy')
        m.ProfileIdentity(text('source_profile_id'),text('source_profile_version'),text('source_profile_digest'));text('source_method')
    elif f=='mq135_load_divider':
        schema(('topology','adc_reference','adc_context','attenuation','divider_ratio','circuit_reference'))
        if text('topology')!='sensor_series_load_to_ground' or num('adc_reference','V')<=0 or num('attenuation','ratio')<=0 or not 0<num('divider_ratio','ratio')<=1:raise MeasurementRejected('invalid circuit policy')
        text('adc_context');text('circuit_reference')
    elif f=='mq135_gas_log_fit':
        schema(('gas','r0','slope','intercept','ratio_min','ratio_max','concentration_min','concentration_max','temperature_min','temperature_max','humidity_min','humidity_max','fit_evidence','max_skew','location','temperature_methods','humidity_methods'))
        m.GasFit(identity,text('gas'),num('r0','ohm'),num('slope','log_ratio/log_ppm'),num('intercept','log_ratio'),num('ratio_min','ratio'),num('ratio_max','ratio'),num('concentration_min','ppm'),num('concentration_max','ppm'),num('temperature_min','°C'),num('temperature_max','°C'),num('humidity_min','%RH'),num('humidity_max','%RH'),text('fit_evidence'),'experimental');pairing()
    elif f=='same_boot_counter_delta':
        schema(('encoding','modulus','classifications','classification_reference'))
        if text('encoding')!='unsigned_modulo' or not 2<=num('modulus','count',True)<=9007199254740991:raise MeasurementRejected('invalid counter encoding')
        if not isinstance(params['classifications'],list) or not params['classifications'] or any(type(x) is not str or x not in ('no_wrap','confirmed_single_wrap') for x in params['classifications']) or len(set(params['classifications']))!=len(params['classifications']):raise MeasurementRejected('invalid classifications')
        text('classification_reference')
    elif f in ('pulse_volume','pulse_flow'):
        schema(('pulses_per_litre','minimum','maximum','reference','interval_semantics'))
        if text('interval_semantics')!='bounded_same_boot':raise MeasurementRejected('unsupported interval semantics')
        m.FlowCalibration(identity,num('pulses_per_litre','pulses/L'),num('minimum','count',True),num('maximum','count',True),text('reference'),d['classification'])
    elif f=='referenced_linear_fit':
        schema(('reference_instrument','max_skew','input_kind','input_unit','reference_unit','input_method','reference_method','location'))
        for name in ('reference_instrument','input_kind','input_unit','reference_unit','input_method','reference_method','location'):text(name)
        if params['input_kind'] not in m.MEASUREMENT_UNITS or params['input_unit'] not in m.MEASUREMENT_UNITS[params['input_kind']] or params['reference_unit'] not in m.MEASUREMENT_UNITS[params['input_kind']] or num('max_skew','s')<0:raise MeasurementRejected('invalid reference quantity or skew')
    elif f=='referenced_flow_fit':
        schema(('run_id','deployment','location','pulse_node','pulse_channel','reference_node','reference_channel','max_skew','reference_instrument','interval_semantics'))
        if text('interval_semantics')!='bounded_run':raise MeasurementRejected('unsupported reference interval')
        for name in ('run_id','deployment','location','pulse_node','pulse_channel','reference_node','reference_channel','reference_instrument'):text(name)
        if (params['pulse_node'],params['pulse_channel'])==(params['reference_node'],params['reference_channel']) or num('max_skew','s')<0:raise MeasurementRejected('invalid reference roles or skew')
    elif f=='independent_float_switches':
        schema(('low_active_high','high_active_high','commissioned','tank_scope','max_skew','configuration_reference'))
        if params['commissioned'] is not False:raise MeasurementRejected('physical commissioning not permitted')
        m.SwitchConfiguration(params['low_active_high'],params['high_active_high'],False,text('tank_scope'),num('max_skew','s'),text('configuration_reference'))
    start,end=_time(d['valid_from']),_time(d['valid_until'])
    if start>=end:raise MeasurementRejected('invalid reference policy validity')
    fields=dict(d,valid_from=start,valid_until=end,roles=_freeze(d['roles']),output=_freeze(d['output']),parameters=_freeze(params))
    return ReferencePolicy(**fields)


def _execute_reference_policy(p, inputs, now):
    """Execute only the pinned policy; never accept caller-provided specs."""
    from dataclasses import replace
    from zoneinfo import ZoneInfo
    from iot import sensor_math_reference as m
    f=p.formula;q=p.parameters;identity=m.ProfileIdentity(p.id,p.version,p.digest)
    extra={'dli_civil_day_trapezoid':('local_date',),'same_boot_counter_delta':('classification','classification_evidence'),
           'pulse_volume':('interval_start','interval_end','boot_id'),'pulse_flow':('interval_start','interval_end','boot_id'),
           'referenced_flow_fit':('interval_start','interval_end')}.get(f,())
    if set(inputs)!=set(p.roles)|set(extra):raise MeasurementRejected('unexpected or missing input roles')
    if 'interval_start' in inputs:
        start,end=_aware(inputs['interval_start']),_aware(inputs['interval_end'])
        if not p.valid_from<=start<end<=now or end>=p.valid_until:raise MeasurementRejected('reference interval outside policy time')
    def read(n):return q[n]['value']
    def pairing():return m.PairingPolicy(read('max_skew'),q['location'],tuple(q['temperature_methods']),tuple(q['humidity_methods']))
    def role_check(name,item):
        role=p.roles[name]
        # Record classes are part of the execution contract, not merely shape.
        # In particular, downstream branches access result.inputs or source.value.
        source_roles = {'mq135_load_divider': ('supply','load'),
                        'independent_float_switches': ('low','high'),
                        'referenced_flow_fit': ('pulse_reference','volume_reference')}
        if f == 'same_boot_counter_delta':
            if type(item) is not m.CounterObservation:raise MeasurementRejected('counter observation required: '+name)
            item=item.source
        elif name in source_roles.get(f,()):
            if type(item) is not m.SourceEvidence:raise MeasurementRejected('source evidence required: '+name)
        elif type(item) is not m.MeasurementResult:
            raise MeasurementRejected('measurement result required: '+name)
        if (item.kind,item.unit,item.stage)!=(role['kind'],role['unit'],role['stage']):raise MeasurementRejected('reference input role mismatch: '+name)
        if type(item) is m.MeasurementResult and item.status!='supported':raise MeasurementRejected('unsupported policy input')
        sources=(item,) if type(item) is m.SourceEvidence else item.inputs
        for source in sources:
            at=_aware(source.observed_at)
            if not p.valid_from<=at<p.valid_until or at>now:raise MeasurementRejected('reference observation outside policy time')
    for name in p.roles:
        if name=='points':
            if not isinstance(inputs[name],tuple) or not inputs[name] or any(not isinstance(x,m.CalibrationPoint) for x in inputs[name]):raise MeasurementRejected('reference points required')
            for point in inputs[name]:
                if (point.input.kind,point.input.unit,point.input.method,point.input.location,point.reference.kind,point.reference.unit,point.reference.method,point.reference.location)!=(q['input_kind'],q['input_unit'],q['input_method'],q['location'],q['input_kind'],q['reference_unit'],q['reference_method'],q['location']):raise MeasurementRejected('reference point outside approved context')
                for evidence in (point.input,point.reference):
                    at=_aware(evidence.observed_at)
                    if not p.valid_from<=at<p.valid_until or at>now:raise MeasurementRejected('reference point outside policy time')
        elif name=='samples':
            if not isinstance(inputs[name],(tuple,list)):raise MeasurementRejected('time-series inputs required')
            for item in inputs[name]:
                if not isinstance(item,(tuple,list)) or len(item)!=2:raise MeasurementRejected('timestamp/result pair required')
                role_check(name,item[1]);r=item[1]
                if len(r.inputs)!=1 or r.inputs[0].profile!=m.ProfileIdentity(q['source_profile_id'],q['source_profile_version'],q['source_profile_digest']) or r.inputs[0].method!=q['source_method']:
                    raise MeasurementRejected('DLI source profile history mismatch')
        else:role_check(name,inputs[name])
    if f=='linear_calibration':
        r=inputs['input']
        if any(e.quality not in ('ok','good') for e in r.inputs):raise MeasurementRejected('adverse calibration source quality')
        role=p.roles['input'];output=p.output['unit']
        spec=m.LinearCalibration(identity,role['kind'],role['unit'],output,read('factor'),read('offset'),f"{output}/{role['unit']}",output,read('minimum'),read('maximum'),p.classification,q['reference'])
        out=m.calibrate_measurement(r,spec)
    elif f in ('lux_ppfd_estimate','lux_irradiance_estimate'):
        quantity='ppfd' if f=='lux_ppfd_estimate' else 'irradiance';unit='µmol/m²/s/lux' if quantity=='ppfd' else 'lm/W'
        spec=m.LightEstimateSpec(identity,quantity,read('coefficient'),unit,read('minimum'),read('maximum'),q['spectrum_reference'],'experimental')
        out=m.estimate_light(inputs['input'],spec)
    elif f in ('fao56_instantaneous_air_vpd','rule3_air_vpd_diagnostic'):
        if f=='fao56_instantaneous_air_vpd':out=m.derive_air_vpd(inputs['temperature'],inputs['humidity'],pairing())
        else:out=m.derive_rule3_air_diagnostic(inputs['temperature'],inputs['humidity'],pairing())
    elif f=='dli_civil_day_trapezoid':
        out=m.integrate_daily_ppfd(inputs['samples'],local_date=inputs['local_date'],timezone_info=ZoneInfo(q['timezone']),max_gap_seconds=read('max_gap'),min_coverage=read('min_coverage'))
    elif f=='mq135_load_divider':
        if any(e.quality not in ('ok','good') for e in inputs['voltage'].inputs+(inputs['supply'],inputs['load'])):raise MeasurementRejected('inadmissible circuit quality')
        context=m.DividerContext(q['topology'],inputs['supply'],inputs['load'],read('adc_reference'),q['adc_context'],read('attenuation'),read('divider_ratio'),q['circuit_reference'])
        out=m.mq135_resistance(inputs['voltage'],context)
    elif f=='mq135_gas_log_fit':
        spec=m.GasFit(identity,q['gas'],read('r0'),read('slope'),read('intercept'),read('ratio_min'),read('ratio_max'),read('concentration_min'),read('concentration_max'),read('temperature_min'),read('temperature_max'),read('humidity_min'),read('humidity_max'),q['fit_evidence'],'experimental')
        out=m.mq135_experimental_gas(inputs['resistance'],inputs['temperature'],inputs['humidity'],fit=spec,policy=pairing())
    elif f=='same_boot_counter_delta':
        if inputs['classification'] not in q['classifications']:raise MeasurementRejected('classification outside approved policy')
        out=m.counter_delta(inputs['previous'],inputs['current'],modulus=read('modulus'),classification=inputs['classification'],classification_evidence=inputs['classification_evidence'])
    elif f in ('pulse_volume','pulse_flow'):
        cal=m.FlowCalibration(identity,read('pulses_per_litre'),read('minimum'),read('maximum'),q['reference'],p.classification)
        volume,flow=m.flow_measurement(inputs['pulses'],interval_start=inputs['interval_start'],interval_end=inputs['interval_end'],boot_id=inputs['boot_id'],calibration=cal)
        out=volume if f=='pulse_volume' else flow
    elif f=='referenced_linear_fit':
        fitted=m.fit_referenced_linear(inputs['points'],profile=identity,instrument_reference=q['reference_instrument'],max_pair_skew_seconds=read('max_skew'))
        return ReferenceFitResult(identity,fitted)
    elif f=='referenced_flow_fit':
        run=m.FlowCalibrationRun(q['run_id'],q['deployment'],q['location'],q['pulse_node'],q['pulse_channel'],q['reference_node'],q['reference_channel'],inputs['interval_start'],inputs['interval_end'],read('max_skew'))
        fitted=m.fit_flow_reference(inputs['pulse_reference'],inputs['volume_reference'],profile=identity,reference_instrument=q['reference_instrument'],run=run)
        return ReferenceFitResult(identity,fitted)
    elif f=='independent_float_switches':
        cfg=m.SwitchConfiguration(q['low_active_high'],q['high_active_high'],False,q['tank_scope'],read('max_skew'),q['configuration_reference'])
        out=m.interpret_tank(inputs['low'],inputs['high'],cfg)
    else:raise MeasurementRejected('unsupported policy')
    # Preserve all upstream evidence; attach exact approved policy to its own
    # last transformation even where the R1 function had no profile argument.
    result=out.result if isinstance(out,m.DailyIntegral) else out
    if (result.kind,result.unit,result.stage)!=(p.output['kind'],p.output['unit'],p.output['stage']) or not result.transformations or result.transformations[-1].identity!=f or result.model_eligible is not False:
        raise MeasurementRejected('unexpected reference output')
    step=replace(result.transformations[-1],profile=identity)
    result=replace(result,transformations=result.transformations[:-1]+(step,))
    return replace(out,result=result) if isinstance(out,m.DailyIntegral) else result
