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
    if d['verification_status']=='physical_calibration':
        if d['commissioning_status']!='physically_commissioned' or not isinstance(d['calibration_evidence'],str) or not d['calibration_evidence'].strip():raise MeasurementRejected('physical evidence required')
    elif d['commissioning_status']=='physically_commissioned':raise MeasurementRejected('inconsistent commissioning')
    if d['verification_status']=='synthetic' and d['commissioning_status']!='synthetic':raise MeasurementRejected('synthetic commissioning mismatch')
    if d['verification_status']=='experimental' and d['commissioning_status']!='experimental':raise MeasurementRejected('experimental commissioning mismatch')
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
        """Resolve exact immutable B2 channel reference, not device-supplied selection."""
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
