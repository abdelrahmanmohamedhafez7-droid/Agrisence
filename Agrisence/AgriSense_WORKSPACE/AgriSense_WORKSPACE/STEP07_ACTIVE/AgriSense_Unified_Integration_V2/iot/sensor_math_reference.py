"""Offline-only sensor arithmetic; never authorizes ingestion or model input.

No physical profiles, device I/O or calibration are supplied here. Sensor
stage and profile identity are explicit to guard against double transforms.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Literal

from rules.common import Reading, convert_unit, to_vwc_pct
from rules.rule3_dynamic import compute_dli
from rules.light_conversion import convert_lux_series_to_ppfd


class MeasurementRejected(ValueError):
    pass


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise MeasurementRejected(f'{name}: finite number required')
    try:
        n = float(value)
    except OverflowError as exc:
        raise MeasurementRejected(f'{name}: finite number required') from exc
    if not math.isfinite(n):
        raise MeasurementRejected(f'{name}: finite number required')
    return n


def _text(s, name):
    if not isinstance(s, str) or not s.strip():
        raise MeasurementRejected(f'{name}: nonempty text required')
    return s


def _aware(t):
    if not isinstance(t, datetime) or t.tzinfo is None or t.utcoffset() is None:
        raise MeasurementRejected('aware timestamp required')
    try:
        return t.astimezone(timezone.utc)
    except (OverflowError, ValueError) as exc:
        raise MeasurementRejected('UTC-unrepresentable timestamp') from exc


@dataclass(frozen=True)
class Quantity:
    kind: str
    value: float
    unit: str
    stage: Literal['raw', 'decoded', 'calibrated', 'estimated']
    provenance: str
    profile_id: str | None = None
    profile_version: str | None = None
    model_eligible: bool = False

    def __post_init__(self):
        for value, name in ((self.kind, 'kind'), (self.unit, 'unit'), (self.provenance, 'provenance')):
            _text(value, name)
        _number(self.value, 'value')
        if self.stage not in ('raw', 'decoded', 'calibrated', 'estimated'):
            raise MeasurementRejected('unsupported stage')
        if self.model_eligible is not False:
            raise MeasurementRejected('model eligibility is not established')
        if (self.profile_id is None) != (self.profile_version is None):
            raise MeasurementRejected('profile ID and version required together')
        if self.profile_id is not None:
            _text(self.profile_id, 'profile_id'); _text(self.profile_version, 'profile_version')
        if self.stage in ('calibrated', 'estimated') and self.profile_id is None:
            raise MeasurementRejected('derived quantity requires profile identity')


@dataclass(frozen=True)
class Coefficients:
    profile_id: str
    version: str
    quantity: str
    input_unit: str
    output_unit: str
    factor: float
    offset: float
    factor_unit: str
    offset_unit: str
    valid_min: float
    valid_max: float
    provenance: str
    status: Literal['synthetic', 'experimental']
    valid_from: datetime
    valid_until: datetime

    def __post_init__(self):
        for name in ('profile_id','version','quantity','input_unit','output_unit','factor_unit','offset_unit','provenance'):
            _text(getattr(self, name), name)
        factor = _number(self.factor, 'factor'); _number(self.offset, 'offset')
        lo = _number(self.valid_min, 'valid_min'); hi = _number(self.valid_max, 'valid_max')
        if factor == 0 or lo > hi or self.offset_unit != self.output_unit or self.factor_unit != f'{self.output_unit}/{self.input_unit}':
            raise MeasurementRejected('invalid coefficient or range/units')
        if self.status not in ('synthetic', 'experimental'):
            raise MeasurementRejected('only synthetic or experimental profiles supported')
        if _aware(self.valid_from) >= _aware(self.valid_until):
            raise MeasurementRejected('invalid profile validity interval')


def _check_profile(q, p, now):
    if not isinstance(q, Quantity) or not isinstance(p, Coefficients):
        raise MeasurementRejected('quantity and coefficient profile required')
    if q.kind != p.quantity or q.unit != p.input_unit:
        raise MeasurementRejected('profile quantity or unit mismatch')
    if not p.valid_min <= q.value <= p.valid_max:
        raise MeasurementRejected('outside profile range')
    if not _aware(p.valid_from) <= _aware(now) < _aware(p.valid_until):
        raise MeasurementRejected('profile not applicable at requested time')


def exact_convert(q: Quantity, target_unit: str) -> Quantity:
    if not isinstance(q, Quantity) or q.stage != 'decoded':
        raise MeasurementRejected('decoded quantity required; no double scaling')
    v = _number(q.value, 'value'); key = (q.kind, q.unit, target_unit)
    if key == ('air_temperature','°F','°C'): out = convert_unit(v,'°F','°C')
    elif key == ('air_temperature','K','°C'):
        if v < 0: raise MeasurementRejected('Kelvin below absolute zero')
        out = v-273.15
    elif key == ('pressure','Pa','kPa'): out = convert_unit(v,'Pa','kPa')
    elif key == ('pressure','hPa','kPa'): out = v/10
    elif key == ('pressure','kPa','kPa'): out = v
    elif key == ('relative_humidity','fraction','%RH'): out = 100*v
    elif key == ('relative_humidity','%RH','%RH'): out = v
    elif key == ('soil_ec','µS/cm','dS/m'): out = v/1000
    elif key == ('soil_vwc','fraction','%VWC'): out = to_vwc_pct(v,'m3/m3')
    else: raise MeasurementRejected('unsupported exact quantity/unit conversion')
    if q.kind == 'pressure' and v < 0: raise MeasurementRejected('negative absolute pressure')
    if q.kind in ('relative_humidity','soil_vwc') and not 0 <= out <= 100:
        raise MeasurementRejected('fraction/percentage outside 0..100')
    if q.kind == 'soil_ec' and v < 0: raise MeasurementRejected('negative conductivity')
    if q.kind == 'air_temperature' and out < -273.15: raise MeasurementRejected('below absolute zero')
    return Quantity(q.kind,out,target_unit,'decoded',q.provenance,q.profile_id,q.profile_version)


def air_vpd_kpa(temp_c, rh_pct):
    t = _number(temp_c,'temperature'); h = _number(rh_pct,'relative humidity')
    # Deliberately narrow engineering domain, not a claim of sensor accuracy.
    if not -40 <= t <= 85 or not 0 <= h <= 100:
        raise MeasurementRejected('outside supported VPD domain')
    return 0.6108 * math.exp(17.27*t/(t+237.3)) * (1-h/100)


def decode_register(raw, *, signed: bool, profile: Coefficients, now) -> Quantity:
    if isinstance(raw,bool) or not isinstance(raw,int) or not 0 <= raw <= 65535 or not isinstance(signed,bool):
        raise MeasurementRejected('16-bit integer and explicit signedness required')
    n = raw-65536 if signed and raw >= 32768 else raw
    q = Quantity(profile.quantity, n, profile.input_unit, 'raw', 'unverified_register')
    _check_profile(q,profile,now)
    out = _number(n*profile.factor+profile.offset,'decoded value')
    return Quantity(profile.quantity,out,profile.output_unit,'decoded',profile.provenance,profile.profile_id,profile.version)


def apply_linear(q: Quantity, p: Coefficients, now) -> Quantity:
    if not isinstance(q,Quantity) or q.stage != 'decoded':
        raise MeasurementRejected('decoded quantity required; no double calibration')
    _check_profile(q,p,now)
    return Quantity(q.kind,_number(q.value*p.factor+p.offset,'calibrated value'),p.output_unit,'calibrated',p.provenance,p.profile_id,p.version)


def fit_linear(pairs):
    points = [(_number(x,'input'),_number(y,'reference')) for x,y in pairs]
    if len(points)<2: raise MeasurementRejected('at least two reference pairs required')
    mx=sum(x for x,_ in points)/len(points); my=sum(y for _,y in points)/len(points)
    denom=sum((x-mx)**2 for x,_ in points)
    if not math.isfinite(denom) or denom<=0: raise MeasurementRejected('reference inputs need variation')
    a=_number(sum((x-mx)*(y-my) for x,y in points)/denom,'slope')
    b=_number(my-a*mx,'offset')
    rmse=_number(math.sqrt(sum((a*x+b-y)**2 for x,y in points)/len(points)),'rmse')
    return a,b,rmse


def bh1750_lux(count, *, mode: str, mtreg: int, driver_state: str) -> Quantity:
    if driver_state != 'raw_counts': raise MeasurementRejected('raw counts required; no double scaling')
    if isinstance(count,bool) or not isinstance(count,int) or not 0 <= count <= 65535:
        raise MeasurementRejected('16-bit count required')
    if isinstance(mtreg,bool) or not isinstance(mtreg,int) or not 31 <= mtreg <= 254:
        raise MeasurementRejected('MTreg outside documented range')
    if mode not in ('high','high2','low'): raise MeasurementRejected('explicit BH1750 mode required')
    lux = count / 1.2 * 69 / mtreg / (2 if mode == 'high2' else 1)
    return Quantity('illuminance',lux,'lux','decoded','BH1750FVI_documented_uncommissioned')


def estimate_ppfd(q: Quantity, p: Coefficients, now) -> Quantity:
    if not isinstance(q,Quantity) or q.stage != 'decoded' or q.kind != 'illuminance':
        raise MeasurementRejected('decoded illuminance required')
    _check_profile(q,p,now)
    if p.output_unit != 'µmol/m²/s' or p.offset != 0 or q.value < 0 or p.factor <= 0:
        raise MeasurementRejected('invalid PPFD estimate profile')
    samples,_ = convert_lux_series_to_ppfd([{'timestamp':_aware(now),'unit':q.unit,'value':q.value,'quality':'ok','source':q.provenance}],
      {'enabled':True,'lux_to_ppfd_factor':p.factor,'spectrum_profile':p.provenance,'status':'estimated'})
    return Quantity('ppfd',samples[0][1].value,p.output_unit,'estimated',p.provenance,p.profile_id,p.version)


def estimate_irradiance(q: Quantity, *, efficacy_lm_w, profile_id, version, provenance) -> Quantity:
    if not isinstance(q,Quantity) or q.kind!='illuminance' or q.stage!='decoded' or q.unit!='lux' or q.value<0:
        raise MeasurementRejected('decoded lux required')
    efficacy=_number(efficacy_lm_w,'luminous efficacy')
    if efficacy<=0: raise MeasurementRejected('positive efficacy required')
    return Quantity('irradiance',q.value/efficacy,'W/m²','estimated',_text(provenance,'provenance'),_text(profile_id,'profile_id'),_text(version,'version'))


def dli_reference(samples, *, expected_seconds, max_gap_seconds, min_coverage=0.9):
    # Delegate to accepted Rule 3 integration; no missing intervals are filled.
    pairs=[]; days=set()
    for t, q in samples:
        t=_aware(t); days.add(t.date())
        if not isinstance(q,Quantity) or q.kind!='ppfd' or q.unit!='µmol/m²/s' or q.value < 0:
            raise MeasurementRejected('PPFD samples required')
        pairs.append((t,Reading(value=q.value,unit=q.unit,quality='ok',source=q.provenance)))
    if len(days)!=1: raise MeasurementRejected('one explicit UTC day required')
    return compute_dli(pairs,expected_s=expected_seconds,max_gap_s=max_gap_seconds,min_coverage=min_coverage)


def mq_resistance(vc, vout, rl):
    vc=_number(vc,'vc'); vout=_number(vout,'vout'); rl=_number(rl,'rl')
    if vc<=0 or rl<=0 or not 0<vout<vc: raise MeasurementRejected('invalid circuit voltages/resistance')
    return _number(rl*(vc/vout-1),'sensor resistance')


def mq_estimate(rs, r0, m, b, *, experimental=False):
    if experimental is not True: raise MeasurementRejected('experimental fitting is disabled by default')
    rs=_number(rs,'rs');r0=_number(r0,'r0');m=_number(m,'m');b=_number(b,'b')
    if rs<=0 or r0<=0 or m==0: raise MeasurementRejected('positive resistances and nonzero slope required')
    try: value=10**((math.log10(rs/r0)-b)/m)
    except (OverflowError, ValueError) as exc: raise MeasurementRejected('invalid concentration') from exc
    if not math.isfinite(value) or value<=0: raise MeasurementRejected('invalid concentration')
    return value  # experimental arithmetic only; never a CO2 measurement


def flow_from_pulses(count, calibration_pulses_per_l, elapsed_s):
    if isinstance(count,bool) or not isinstance(count,int) or count<0: raise MeasurementRejected('nonnegative integer pulse count required')
    k=_number(calibration_pulses_per_l,'pulses per litre');dt=_number(elapsed_s,'duration')
    if k<=0 or dt<=0: raise MeasurementRejected('positive calibration and duration required')
    return _number(1000*count/k,'volume'),_number(60000*count/(k*dt),'flow')


def pulse_counter_delta(previous,current,*,same_boot: bool,confirmed_wrap: bool=False,modulus=None):
    if not isinstance(same_boot,bool) or not isinstance(confirmed_wrap,bool) or not same_boot:
        raise MeasurementRejected('counter reset or unknown boot; reconcile')
    for n in (previous,current):
        if isinstance(n,bool) or not isinstance(n,int) or n<0: raise MeasurementRejected('nonnegative counter required')
    if current>=previous:
        if confirmed_wrap: raise MeasurementRejected('inconsistent wrap claim')
        return current-previous
    if not confirmed_wrap or isinstance(modulus,bool) or not isinstance(modulus,int) or modulus<=previous or current>=modulus:
        raise MeasurementRejected('counter decreased; reconcile')
    return modulus-previous+current


def tank_float_state(low,high,*,active_high: bool):
    if not isinstance(active_high,bool): raise MeasurementRejected('explicit polarity required')
    if low is None or high is None: return 'missing_or_faulty'
    if not isinstance(low,bool) or not isinstance(high,bool): raise MeasurementRejected('boolean float inputs required')
    l=low if active_high else not low; h=high if active_high else not high
    return {(False,False):'below_low',(True,False):'between_levels',(True,True):'above_high',(False,True):'contradictory_unknown'}[(l,h)]
