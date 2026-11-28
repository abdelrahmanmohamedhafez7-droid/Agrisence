"""Offline-only sensor arithmetic; never authorizes ingestion or model input.

No physical profiles, device I/O or calibration are supplied here. Sensor
stage and profile identity are explicit to guard against double transforms.
"""
from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import math
from typing import Literal
from types import MappingProxyType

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
    source_quality: str = 'ok'
    source_unit: str | None = None
    source_stage: str | None = None
    method: str = 'unspecified'
    observed_at: datetime | None = None
    input_provenance: tuple[str, ...] = ()
    raw_evidence: tuple[float | int, ...] = ()
    transformations: tuple[str, ...] = ()
    derivation_status: str = 'observed'

    def __post_init__(self):
        for value, name in ((self.kind, 'kind'), (self.unit, 'unit'), (self.provenance, 'provenance')):
            _text(value, name)
        _number(self.value, 'value')
        if self.stage not in ('raw', 'decoded', 'converted', 'calibrated', 'derived', 'estimated'):
            raise MeasurementRejected('unsupported stage')
        if self.source_quality not in ('ok','stale','fault','unknown','unsupported'):
            raise MeasurementRejected('invalid source quality')
        _text(self.method,'method')
        if self.observed_at is not None: _aware(self.observed_at)
        if not isinstance(self.raw_evidence,tuple):raise MeasurementRejected('immutable raw evidence required')
        for item in self.raw_evidence: _number(item,'raw evidence')
        if self.stage=='raw' and not self.raw_evidence:object.__setattr__(self,'raw_evidence',(self.value,))
        if not isinstance(self.input_provenance,tuple) or not isinstance(self.transformations,tuple):
            raise MeasurementRejected('immutable provenance tuples required')
        for item in self.input_provenance+self.transformations: _text(item,'provenance item')
        if self.source_unit is None: object.__setattr__(self,'source_unit',self.unit)
        if self.source_stage is None: object.__setattr__(self,'source_stage',self.stage)
        _text(self.source_unit,'source unit'); _text(self.source_stage,'source stage')
        _text(self.derivation_status,'derivation status')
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
    elif key == ('air_temperature','°C','°C'): out = v
    elif key == ('air_temperature','°C','°F'): out = v*9/5+32
    elif key == ('air_temperature','°C','K'): out = v+273.15
    elif key == ('soil_temperature','°C','°C'): out = v
    elif key == ('soil_temperature','°F','°C'): out = (v-32)*5/9
    elif key == ('soil_temperature','K','°C'): out = v-273.15
    elif key == ('pressure','Pa','kPa'): out = convert_unit(v,'Pa','kPa')
    elif key == ('pressure','hPa','kPa'): out = v/10
    elif key == ('pressure','kPa','kPa'): out = v
    elif key == ('pressure','kPa','Pa'): out = v*1000
    elif key == ('pressure','kPa','hPa'): out = v*10
    elif key == ('relative_humidity','fraction','%RH'): out = 100*v
    elif key == ('relative_humidity','%RH','%RH'): out = v
    elif key == ('relative_humidity','%RH','fraction'): out = v/100
    elif key == ('soil_ec','µS/cm','dS/m'): out = v/1000
    elif key == ('soil_vwc','fraction','%VWC'): out = to_vwc_pct(v,'m3/m3')
    elif key == ('soil_vwc','%VWC','%VWC'): out = v
    elif key == ('soil_ec','dS/m','dS/m'): out = v
    elif key == ('illuminance','lux','lux'): out = v
    elif key == ('soil_ph','pH','pH'): out = v
    elif key in ((k,'mg/kg','mg/kg') for k in ('device_nitrogen','device_phosphorus','device_potassium')): out = v
    else: raise MeasurementRejected('unsupported exact quantity/unit conversion')
    if q.kind == 'pressure' and v < 0: raise MeasurementRejected('negative absolute pressure')
    if q.kind in ('relative_humidity','soil_vwc') and not 0 <= (out*100 if target_unit=='fraction' else out) <= 100:
        raise MeasurementRejected('fraction/percentage outside 0..100')
    if q.kind == 'soil_ec' and v < 0: raise MeasurementRejected('negative conductivity')
    if q.kind in ('air_temperature','soil_temperature'):
        c = (v-32)*5/9 if q.unit=='°F' else v-273.15 if q.unit=='K' else v
        if c < -273.15: raise MeasurementRejected('below absolute zero')
    if q.kind == 'soil_ph' and not 0<=v<=14: raise MeasurementRejected('pH out of range')
    if q.kind in ('illuminance','device_nitrogen','device_phosphorus','device_potassium') and v<0: raise MeasurementRejected('negative measurement')
    return replace(q,value=_number(out,'conversion result'),unit=target_unit,stage='converted',transformations=q.transformations+('exact_units:1',),derivation_status='exact_conversion')


def air_vpd_kpa(temp_c, rh_pct):
    t = _number(temp_c,'temperature'); h = _number(rh_pct,'relative humidity')
    # Deliberately narrow engineering domain, not a claim of sensor accuracy.
    if not -40 <= t <= 85 or not 0 <= h <= 100:
        raise MeasurementRejected('outside supported VPD domain')
    return 0.6108 * math.exp(17.27*t/(t+237.3)) * (1-h/100)


def decode_register(raw, *, signed: bool, profile: Coefficients, now) -> Quantity:
    if not isinstance(profile,Coefficients):raise MeasurementRejected('coefficient profile required')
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
    return replace(q,value=_number(q.value*p.factor+p.offset,'calibrated value'),unit=p.output_unit,stage='calibrated',profile_id=p.profile_id,profile_version=p.version,input_provenance=q.input_provenance+(p.provenance,),transformations=q.transformations+('linear_calibration:1',),derivation_status=p.status)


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
    if count == 65535: raise MeasurementRejected('saturated BH1750 count')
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
    try:
        samples,_ = convert_lux_series_to_ppfd([{'timestamp':_aware(now),'unit':q.unit,'value':q.value,'quality':q.source_quality,'source':q.provenance}],
          {'enabled':True,'lux_to_ppfd_factor':p.factor,'spectrum_profile':p.provenance,'status':'estimated'})
    except (ValueError,TypeError,OverflowError,ZeroDivisionError) as exc:
        raise MeasurementRejected('inadmissible PPFD estimate') from exc
    if not samples:raise MeasurementRejected('no admissible PPFD sample')
    return replace(q,kind='ppfd',value=samples[0][1].value,unit=p.output_unit,stage='estimated',profile_id=p.profile_id,profile_version=p.version,input_provenance=q.input_provenance+(p.provenance,),transformations=q.transformations+('lux_ppfd_estimate:1',),derivation_status='experimental_estimate')


def estimate_irradiance(q: Quantity, *, efficacy_lm_w, profile_id, version, provenance) -> Quantity:
    if not isinstance(q,Quantity) or q.kind!='illuminance' or q.stage!='decoded' or q.unit!='lux' or q.value<0:
        raise MeasurementRejected('decoded lux required')
    efficacy=_number(efficacy_lm_w,'luminous efficacy')
    if efficacy<=0: raise MeasurementRejected('positive efficacy required')
    return replace(q,kind='irradiance',value=_number(q.value/efficacy,'irradiance'),unit='W/m²',stage='estimated',profile_id=_text(profile_id,'profile_id'),profile_version=_text(version,'version'),input_provenance=q.input_provenance+(_text(provenance,'provenance'),),transformations=q.transformations+('lux_irradiance_estimate:1',),derivation_status='experimental_estimate')


def dli_reference(samples, *, expected_seconds, max_gap_seconds, min_coverage=0.9):
    # Delegate to accepted Rule 3 integration; no missing intervals are filled.
    pairs=[]; days=set()
    for t, q in samples:
        t=_aware(t); days.add(t.date())
        if not isinstance(q,Quantity) or q.kind!='ppfd' or q.unit!='µmol/m²/s' or q.value < 0:
            raise MeasurementRejected('PPFD samples required')
        pairs.append((t,Reading(value=q.value,unit=q.unit,quality=q.source_quality,source=q.provenance)))
    if len(days)!=1: raise MeasurementRejected('one explicit UTC day required')
    return compute_dli(pairs,expected_s=expected_seconds,max_gap_s=max_gap_seconds,min_coverage=min_coverage)


def mq_resistance(vc, vout, rl):
    vc=_number(vc,'vc'); vout=_number(vout,'vout'); rl=_number(rl,'rl')
    if vc<=0 or rl<=0 or not 0<vout<vc: raise MeasurementRejected('invalid circuit voltages/resistance')
    try: result=_number(rl*(vc/vout-1),'sensor resistance')
    except (OverflowError,ZeroDivisionError) as exc: raise MeasurementRejected('invalid sensor resistance') from exc
    if result <= 0: raise MeasurementRejected('invalid or underflowed resistance')
    return result


def mq_estimate(rs, r0, m, b, *, experimental=False):
    if experimental is not True: raise MeasurementRejected('experimental fitting is disabled by default')
    rs=_number(rs,'rs');r0=_number(r0,'r0');m=_number(m,'m');b=_number(b,'b')
    if rs<=0 or r0<=0 or m==0: raise MeasurementRejected('positive resistances and nonzero slope required')
    try: value=10**((math.log10(rs)-math.log10(r0)-b)/m)
    except (OverflowError, ValueError) as exc: raise MeasurementRejected('invalid concentration') from exc
    if not math.isfinite(value) or value<=0: raise MeasurementRejected('invalid concentration')
    return value  # experimental arithmetic only; never a CO2 measurement


def flow_from_pulses(count, calibration_pulses_per_l, elapsed_s):
    if isinstance(count,bool) or not isinstance(count,int) or count<0: raise MeasurementRejected('nonnegative integer pulse count required')
    k=_number(calibration_pulses_per_l,'pulses per litre');dt=_number(elapsed_s,'duration')
    if k<=0 or dt<=0: raise MeasurementRejected('positive calibration and duration required')
    if count>9007199254740991: raise MeasurementRejected('counter exceeds safe integer range')
    try:
        volume=_number((count/k)*1000,'volume'); flow=_number((volume/dt)*60,'flow')
    except (OverflowError,ZeroDivisionError) as exc: raise MeasurementRejected('invalid flow arithmetic') from exc
    if count and (volume==0 or flow==0): raise MeasurementRejected('underflowed flow')
    return volume,flow


def pulse_counter_delta(previous,current,*,same_boot: bool,confirmed_wrap: bool=False,modulus=None):
    if not isinstance(same_boot,bool) or not isinstance(confirmed_wrap,bool) or not same_boot:
        raise MeasurementRejected('counter reset or unknown boot; reconcile')
    for n in (previous,current):
        if isinstance(n,bool) or not isinstance(n,int) or n<0: raise MeasurementRejected('nonnegative counter required')
    if previous>9007199254740991 or current>9007199254740991: raise MeasurementRejected('counter exceeds safe integer range')
    if modulus is not None and (type(modulus) is not int or not 2<=modulus<=9007199254740991 or previous>=modulus or current>=modulus): raise MeasurementRejected('invalid counter modulus')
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


def air_vpd_measurement(temperature: Quantity, humidity: Quantity) -> Quantity:
    """Instantaneous air VPD; quality/evidence from both inputs is retained."""
    if not isinstance(temperature, Quantity) or not isinstance(humidity, Quantity):
        raise MeasurementRejected('two quantities required')
    if (temperature.kind,temperature.unit,humidity.kind,humidity.unit) != ('air_temperature','°C','relative_humidity','%RH'):
        raise MeasurementRejected('canonical air temperature and relative humidity required')
    if temperature.stage not in ('decoded','converted','calibrated') or humidity.stage not in ('decoded','converted','calibrated'):
        raise MeasurementRejected('normalized inputs required')
    # Both individual qualities remain in immutable input evidence; the aggregate
    # is conservative and never upgrades an adverse input.
    severity={'ok':0,'unknown':1,'stale':2,'unsupported':3,'fault':4}
    quality=max((temperature.source_quality,humidity.source_quality),key=severity.get)
    evidence=(f'temperature:{temperature.provenance}:{temperature.source_quality}:{temperature.source_unit}:{temperature.source_stage}',
              f'humidity:{humidity.provenance}:{humidity.source_quality}:{humidity.source_unit}:{humidity.source_stage}')
    for q in (temperature,humidity):
        evidence+=q.input_provenance+q.transformations
        if q.profile_id:evidence+=(f'profile:{q.profile_id}:{q.profile_version}',)
        if q.observed_at:evidence+=(f'observed_at:{q.observed_at.isoformat()}',)
        evidence+=(f'method:{q.method}', f'raw_evidence:{q.raw_evidence!r}')
    return Quantity('air_vpd',air_vpd_kpa(temperature.value,humidity.value),'kPa','derived',temperature.provenance,
                    source_quality=quality,source_unit=temperature.source_unit,source_stage=temperature.source_stage,
                    method='instantaneous_air_fao56',observed_at=temperature.observed_at,
                    input_provenance=evidence,transformations=('fao56_air_vpd:1',),derivation_status='derived')


def tank_float_state_independent(low, high, *, low_active_high, high_active_high, commissioned):
    """Interpret two discrete switches, never a pump authorization or percentage."""
    if type(commissioned) is not bool or type(low_active_high) is not bool or type(high_active_high) is not bool:
        raise MeasurementRejected('explicit independent configuration required')
    if not commissioned:return 'uncommissioned'
    if low is None or high is None:return 'missing'
    if type(low) is not bool or type(high) is not bool:raise MeasurementRejected('boolean inputs required')
    l=low if low_active_high else not low
    h=high if high_active_high else not high
    return {(False,False):'below_low',(True,False):'between_levels',(True,True):'above_high',(False,True):'contradiction'}[(l,h)]


def integrate_ppfd_day(samples, *, local_date, timezone_info, max_gap_seconds, min_coverage=0.9):
    """Integrate one local civil day with actual DST-aware duration and no extrapolation.

    The whole-day denominator cannot be supplied by the caller. Endpoints are
    required within the closed day interval. Duplicate instants are rejected.
    """
    from datetime import date, time, timedelta
    if not isinstance(local_date,date) or isinstance(local_date,datetime):raise MeasurementRejected('local calendar date required')
    if timezone_info is None:raise MeasurementRejected('timezone required')
    try:
        start=datetime.combine(local_date,time.min,tzinfo=timezone_info).astimezone(timezone.utc)
        end=datetime.combine(local_date+timedelta(days=1),time.min,tzinfo=timezone_info).astimezone(timezone.utc)
    except (TypeError,ValueError,OverflowError) as exc:raise MeasurementRejected('invalid day/timezone') from exc
    if start>=end:raise MeasurementRejected('invalid civil day')
    gap=_number(max_gap_seconds,'max gap'); coverage=_number(min_coverage,'coverage')
    if gap<=0 or not 0<coverage<=1:raise MeasurementRejected('invalid integration options')
    pairs=[];seen=set()
    for t,q in samples:
        t=_aware(t)
        if t in seen:raise MeasurementRejected('duplicate timestamp')
        seen.add(t)
        if not start<=t<=end:raise MeasurementRejected('timestamp outside day')
        if not isinstance(q,Quantity) or q.kind!='ppfd' or q.unit!='µmol/m²/s' or q.value<0:
            raise MeasurementRejected('PPFD quantities required')
        pairs.append((t,Reading(value=q.value,unit=q.unit,quality=q.source_quality,source=q.provenance)))
    period=(end-start).total_seconds()
    try:
        if period<=86400:
            result=compute_dli(pairs,expected_s=period,max_gap_s=gap,min_coverage=coverage)
        else:
            # Rule 3 bounds each series to 24h. Apply its same trapezoid and
            # quality checks to each adjacent interval on a longer DST day.
            if len(pairs)<2:raise MeasurementRejected('at least two readings required')
            pairs.sort(key=lambda pair:pair[0]); covered=0.0; energy=0.0; rejected=0
            for left,right in zip(pairs,pairs[1:]):
                if (right[0]-left[0]).total_seconds()>86400:
                    rejected+=1;continue
                part=compute_dli([left,right],expected_s=period,max_gap_s=gap,min_coverage=coverage)
                covered+=part['covered_seconds'];energy+=part['dli_mol'];rejected+=part['rejected_intervals']
            result={'dli_mol':energy,'coverage':covered/period,'covered_seconds':covered,
                    'rejected_intervals':rejected,'complete':covered/period>=coverage and rejected==0,'integration':'trapezoidal'}
    except (ValueError, OverflowError) as exc:raise MeasurementRejected('invalid daily integration') from exc
    if not math.isfinite(result['dli_mol']):raise MeasurementRejected('nonrepresentable integral')
    result.update(period_start=start,period_end=end,period_seconds=(end-start).total_seconds(),model_eligible=False)
    return result


def decode_modbus_registers(registers, *, width, signed, byte_order, word_order, scale, offset, raw_min, raw_max, decoded_min, decoded_max, kind, unit, source, quality, method, observed_at=None):
    """Uncommissioned parameterized arithmetic; not an exact ZTS register map."""
    if width not in (16,32) or type(width) is not int or type(signed) is not bool:
        raise MeasurementRejected('16 or 32 bits and explicit signedness required')
    if byte_order not in ('big','little') or word_order not in ('big','little'):
        raise MeasurementRejected('explicit byte and word ordering required')
    if not isinstance(registers,tuple) or len(registers)!=width//16 or any(type(x) is not int or not 0<=x<=65535 for x in registers):
        raise MeasurementRejected('invalid register words')
    words=registers if word_order=='big' else registers[::-1]
    data=b''.join(x.to_bytes(2,byte_order) for x in words)
    raw=int.from_bytes(data,'big',signed=signed)
    a=_number(scale,'scale');b=_number(offset,'offset');lo=_number(raw_min,'raw min');hi=_number(raw_max,'raw max');dlo=_number(decoded_min,'decoded min');dhi=_number(decoded_max,'decoded max')
    if a==0 or lo>hi or dlo>dhi or not lo<=raw<=hi:raise MeasurementRejected('invalid scale or raw range')
    out=_number(raw*a+b,'decoded value')
    if raw and a and raw*a==0:raise MeasurementRejected('underflowed decoding')
    if not dlo<=out<=dhi:raise MeasurementRejected('decoded value outside range')
    return Quantity(kind,out,unit,'decoded',source,source_quality=quality,source_unit='register',source_stage='raw',method=method,observed_at=observed_at,raw_evidence=registers,transformations=('modbus_affine:1',),derivation_status='uncommissioned')


@dataclass(frozen=True)
class LinearFitEvidence:
    slope: float
    intercept: float
    residuals: tuple[float, ...]
    rmse: float
    input_min: float
    input_max: float
    reference_id: str
    profile_id: str
    profile_version: str
    status: str = 'synthetic_or_unverified'


def fit_linear_evidence(pairs, *, reference_id, profile_id, profile_version):
    """Fit affine reference points; fit quality is not physical commissioning."""
    _text(reference_id,'reference id');_text(profile_id,'profile id');_text(profile_version,'profile version')
    try: points=tuple((_number(x,'input'),_number(y,'reference')) for x,y in pairs)
    except (TypeError,ValueError) as exc:raise MeasurementRejected('invalid calibration pairs') from exc
    if len(points)<3 or len({x for x,_ in points})<3:raise MeasurementRejected('three distinct reference inputs required')
    lo=min(x for x,_ in points);hi=max(x for x,_ in points)
    if hi-lo <= max(abs(lo),abs(hi),1)*1e-12:raise MeasurementRejected('ill-conditioned input variation')
    try:
        a,b,rmse=fit_linear(points)
        residuals=tuple(_number(y-(a*x+b),'residual') for x,y in points)
    except (OverflowError,ZeroDivisionError,ValueError) as exc:raise MeasurementRejected('ill-conditioned linear fit') from exc
    if a==0:raise MeasurementRejected('constant fit is not a calibration')
    return LinearFitEvidence(a,b,residuals,rmse,lo,hi,reference_id,profile_id,profile_version)


@dataclass(frozen=True)
class SwitchReading:
    value: bool | None
    source: str
    quality: str
    active_high: bool
    commissioned: bool
    observed_at: datetime
    def __post_init__(self):
        _text(self.source,'source');_aware(self.observed_at)
        if self.value is not None and type(self.value) is not bool:raise MeasurementRejected('boolean switch reading required')
        if self.quality not in ('ok','stale','fault','unknown','unsupported'):raise MeasurementRejected('invalid switch quality')
        if type(self.active_high) is not bool or type(self.commissioned) is not bool:raise MeasurementRejected('switch configuration required')

@dataclass(frozen=True)
class TankState:
    state: str
    low: SwitchReading
    high: SwitchReading
    formula: str = 'independent_float_switches:1'
    pump_authorized: bool = False


def interpret_switches(low: SwitchReading, high: SwitchReading) -> TankState:
    if not isinstance(low,SwitchReading) or not isinstance(high,SwitchReading):raise MeasurementRejected('two switch readings required')
    if not low.commissioned or not high.commissioned:state='uncommissioned'
    elif low.quality!='ok' or high.quality!='ok':state='fault_or_unknown'
    else:state=tank_float_state_independent(low.value,high.value,low_active_high=low.active_high,high_active_high=high.active_high,commissioned=True)
    return TankState(state,low,high)

# R1 strict reference interface. Legacy Quantity/primitive functions above are
# retained for old callers, never an ingestion or quality authority boundary.
# All source and profile references below are immutable structured records.

@dataclass(frozen=True)
class ProfileIdentity:
    id: str
    version: str
    digest: str
    def __post_init__(self):
        _text(self.id,'profile id');_text(self.version,'profile version')
        if not isinstance(self.digest,str) or len(self.digest)!=64 or any(c not in '0123456789abcdef' for c in self.digest):
            raise MeasurementRejected('profile SHA-256 required')


@dataclass(frozen=True)
class SourceEvidence:
    deployment: str
    node: str
    channel: str
    location: str
    sensor: str
    kind: str
    method: str
    value: float | int | bool | None | tuple[int, ...]
    unit: str
    stage: str
    quality: str
    observed_at: datetime
    profile: ProfileIdentity | None = None
    def __post_init__(self):
        if self.profile is not None and not isinstance(self.profile,ProfileIdentity):raise MeasurementRejected('invalid source profile')
        for name in ('deployment','node','channel','location','sensor','kind','method','unit'):_text(getattr(self,name),name)
        if self.quality not in ('ok','good','fault','stale','unknown'):raise MeasurementRejected('quality not in F01 contract')
        if self.stage not in ('raw','decoded'):raise MeasurementRejected('invalid source stage')
        _aware(self.observed_at)
        if self.kind=='float_switch':
            if self.unit!='boolean' or (self.value is not None and type(self.value) is not bool):raise MeasurementRejected('invalid discrete observation')
        elif self.unit=='register':
            if self.stage!='raw' or not isinstance(self.value,tuple) or not self.value or any(type(v) is not int or not 0<=v<=65535 for v in self.value):raise MeasurementRejected('invalid raw registers')
        else:
            _number(self.value,'source value')
            if self.unit=='count' and (type(self.value) is not int or not 0<=self.value<=9007199254740991):raise MeasurementRejected('invalid count')
            if self.stage=='decoded':_validate_unit_value(self.kind,self.unit,self.value)
            elif (self.kind,self.unit) not in (('illuminance','count'),('flow_pulses','count')):raise MeasurementRejected('unsupported raw value')


@dataclass(frozen=True)
class TransformEvidence:
    identity: str
    version: str
    profile: ProfileIdentity | None
    parameters: tuple[tuple[str, str], ...] = ()
    input_indexes: tuple[int, ...] = ()
    def __post_init__(self):
        _text(self.identity,'transformation');_text(self.version,'version')
        allowed=('exact_units','bme280_driver_compensated_input','modbus_affine','bh1750_counts','linear_calibration','fao56_instantaneous_air_vpd','rule3_air_vpd_diagnostic','lux_ppfd_estimate','lux_irradiance_estimate','dli_civil_day_trapezoid','mq135_load_divider','mq135_gas_log_fit','same_boot_counter_delta','pulse_volume','pulse_flow','independent_float_switches','calibration')
        if self.identity not in allowed or self.version!='1':raise MeasurementRejected('unsupported transformation identity/version')
        if self.profile is not None and not isinstance(self.profile,ProfileIdentity):raise MeasurementRejected('invalid profile identity')
        if not isinstance(self.parameters,tuple) or any(not isinstance(x,tuple) or len(x)!=2 or not all(isinstance(a,str) and a for a in x) for x in self.parameters):raise MeasurementRejected('immutable transformation parameters required')
        if not isinstance(self.input_indexes,tuple) or any(type(i) is not int or i<0 for i in self.input_indexes):raise MeasurementRejected('invalid input references')


@dataclass(frozen=True)
class MeasurementResult:
    kind: str
    value: float | int | str | None
    unit: str
    stage: str
    status: str
    inputs: tuple[SourceEvidence, ...]
    transformations: tuple[TransformEvidence, ...]
    reason: str | None = None
    model_eligible: bool = False
    def __post_init__(self):
        for name in ('kind','unit','stage','status'):_text(getattr(self,name),name)
        if self.status not in ('supported','unsupported','rejected'):raise MeasurementRejected('invalid outcome')
        if self.kind not in MEASUREMENT_UNITS or self.unit not in MEASUREMENT_UNITS[self.kind]:raise MeasurementRejected('invalid result kind or unit')
        if self.stage not in ('decoded','converted','calibrated','derived','estimated'):raise MeasurementRejected('invalid result stage')
        if not isinstance(self.inputs,tuple) or not self.inputs or any(not isinstance(v,SourceEvidence) for v in self.inputs):raise MeasurementRejected('structured input evidence required')
        if not isinstance(self.transformations,tuple) or any(not isinstance(t,TransformEvidence) for t in self.transformations):raise MeasurementRejected('structured transformations required')
        if any(any(i>=len(self.inputs) for i in step.input_indexes) for step in self.transformations):raise MeasurementRejected('transformation input reference out of range')
        if self.model_eligible is not False:raise MeasurementRejected('model eligibility not established')
        if self.status=='supported' and self.value is None:raise MeasurementRejected('supported result requires value')
        if self.status!='supported' and (self.value is not None or not self.reason):raise MeasurementRejected('non-success requires reason and no value')
        if self.status=='supported':
            if self.kind=='tank_state':
                if self.stage!='derived' or self.value not in ('below_low','between_levels','above_high','contradiction','missing','uncommissioned','fault_or_unknown'):raise MeasurementRejected('invalid tank state result')
            else:
                _validate_unit_value(self.kind,self.unit,self.value)
                if self.kind=='experimental_gas_concentration' and self.stage!='estimated':raise MeasurementRejected('gas estimate stage required')
        elif not isinstance(self.reason,str) or not self.reason.strip():raise MeasurementRejected('explicit failure reason required')


# Canonical units are listed once here; measurement method remains separate.
MEASUREMENT_UNITS = MappingProxyType({
 'air_temperature':('°C','°F','K'),'soil_temperature':('°C','°F','K'),
 'relative_humidity':('%RH','fraction'),'pressure':('kPa','hPa','Pa'),
 'soil_vwc':('%VWC','fraction'),'soil_ec':('dS/m','µS/cm'),
 'soil_ph':('pH',),'device_nitrogen':('mg/kg',),'device_phosphorus':('mg/kg',),'device_potassium':('mg/kg',),
 'illuminance':('lux',),'ppfd':('µmol/m²/s',),'irradiance':('W/m²',),'dli':('mol/m²',),
 'voltage':('V','mV'),'resistance':('ohm','kohm'),'flow_pulses':('count',),
 'water_volume':('mL','L'),'water_flow':('mL/min','L/min'), 'air_vpd':('kPa',),
 'float_switch':('boolean',),'tank_state':('discrete_state',), 'experimental_gas_concentration':('ppm',)})
CANONICAL_UNITS=MappingProxyType({k:v[0] for k,v in MEASUREMENT_UNITS.items()})


def _validate_unit_value(kind,unit,value):
    if kind not in MEASUREMENT_UNITS or unit not in MEASUREMENT_UNITS[kind] or kind in ('float_switch','tank_state'):raise MeasurementRejected('measurement kind/unit mismatch')
    v=_number(value,'measurement')
    if 0<abs(v)<__import__('sys').float_info.min:raise MeasurementRejected('subnormal measurement outside supported numeric domain')
    if kind in ('air_temperature','soil_temperature'):
        c=(v-32)*5/9 if unit=='°F' else v-273.15 if unit=='K' else v
        if not math.isfinite(c) or c < -273.15:raise MeasurementRejected('invalid absolute temperature')
    elif kind in ('relative_humidity','soil_vwc'):
        if not 0<=v<=(1 if unit=='fraction' else 100):raise MeasurementRejected('invalid fraction or percentage')
    elif kind=='soil_ph':
        if not 0<=v<=14:raise MeasurementRejected('invalid pH')
    elif v<0:raise MeasurementRejected('negative measurement')
    if kind=='flow_pulses' and (type(value) is not int or value>9007199254740991):raise MeasurementRejected('invalid pulse count')
    return v


def _safe_output(value, name, *, nonzero=False):
    n=_number(value,name)
    if nonzero and (n==0 or (0<abs(n)<__import__('sys').float_info.min)):raise MeasurementRejected(name+': underflow')
    return n


def source_result(source: SourceEvidence) -> MeasurementResult:
    if not isinstance(source,SourceEvidence):raise MeasurementRejected('source evidence required')
    if source.stage!='decoded' or source.kind=='float_switch':raise MeasurementRejected('decoded numeric source required')
    return MeasurementResult(source.kind,source.value,source.unit,'decoded','supported',(source,),())


def _step(result, *, identity, value, kind, unit, stage, profile=None, parameters=()):
    if not isinstance(result,MeasurementResult) or result.status!='supported':raise MeasurementRejected('supported result required')
    _validate_unit_value(kind,unit,value)
    return MeasurementResult(kind,value,unit,stage,'supported',result.inputs,result.transformations+(TransformEvidence(identity,'1',profile,parameters,tuple(range(len(result.inputs)))),))


def convert_measurement(result: MeasurementResult, target_unit: str) -> MeasurementResult:
    if not isinstance(result,MeasurementResult) or result.status!='supported' or result.stage!='decoded':raise MeasurementRejected('decoded input required; no double conversion')
    v=_validate_unit_value(result.kind,result.unit,result.value);kind=result.kind;src=result.unit
    if target_unit not in MEASUREMENT_UNITS[kind]:raise MeasurementRejected('wrong target unit')
    if kind in ('air_temperature','soil_temperature'):
        c=(v-32)*5/9 if src=='°F' else v-273.15 if src=='K' else v
        out=c*9/5+32 if target_unit=='°F' else c+273.15 if target_unit=='K' else c
    else:
        factors={'Pa':.001,'hPa':.1,'kPa':1,'%RH':1,'fraction':100,'%VWC':1,'µS/cm':.001,'dS/m':1,
                 'mV':.001,'V':1,'kohm':1000,'ohm':1,'L':1000,'mL':1,'L/min':1000,'mL/min':1}
        a=factors.get(src,1);b=factors.get(target_unit,1)
        out=_safe_output(v*a/b,'conversion',nonzero=v!=0)
    return _step(result,identity='exact_units',value=_safe_output(out,'conversion'),kind=kind,unit=target_unit,stage='converted',parameters=(('from',src),('to',target_unit)))


@dataclass(frozen=True)
class RegisterSpec:
    register_ref: str
    width: int
    signed: bool
    byte_order: str
    word_order: str
    scale: float
    offset: float
    scale_unit: str
    offset_unit: str
    raw_min: int
    raw_max: int
    decoded_min: float
    decoded_max: float
    kind: str
    unit: str
    sensor_variant: str
    method: str
    profile: ProfileIdentity
    def __post_init__(self):
        for n in ('register_ref','kind','unit','sensor_variant','method'):_text(getattr(self,n),n)
        if type(self.width) is not int or self.width not in (16,32) or type(self.signed) is not bool or self.byte_order not in ('big','little') or self.word_order not in ('big','little'):raise MeasurementRejected('invalid register encoding')
        if not isinstance(self.profile,ProfileIdentity):raise MeasurementRejected('profile identity required')
        if self.scale_unit!=f'{self.unit}/count' or self.offset_unit!=self.unit:raise MeasurementRejected('invalid coefficient units')
        a=_safe_output(self.scale,'scale',nonzero=True);_number(self.offset,'offset')
        low=-(2**(self.width-1)) if self.signed else 0;high=2**(self.width-1)-1 if self.signed else 2**self.width-1
        if type(self.raw_min) is not int or type(self.raw_max) is not int or not low<=self.raw_min<=self.raw_max<=high:raise MeasurementRejected('invalid raw limits')
        if a==0 or _number(self.decoded_min,'decoded min')>_number(self.decoded_max,'decoded max'):raise MeasurementRejected('invalid scale or decoded limits')
        _validate_unit_value(self.kind,self.unit,self.decoded_min);_validate_unit_value(self.kind,self.unit,self.decoded_max)


def decode_modbus(source: SourceEvidence, spec: RegisterSpec) -> MeasurementResult:
    if not isinstance(source,SourceEvidence) or not isinstance(spec,RegisterSpec) or source.stage!='raw' or source.unit!='register' or source.kind!=spec.kind or source.method!=spec.method or source.sensor!=spec.sensor_variant:
        raise MeasurementRejected('register source/spec mismatch')
    words=source.value if spec.word_order=='big' else source.value[::-1]
    raw=int.from_bytes(b''.join(x.to_bytes(2,spec.byte_order) for x in words),'big',signed=spec.signed)
    _safe_output(raw*spec.scale,'decoded scaling',nonzero=raw!=0)
    q=decode_modbus_registers(source.value,width=spec.width,signed=spec.signed,byte_order=spec.byte_order,word_order=spec.word_order,scale=spec.scale,offset=spec.offset,raw_min=spec.raw_min,raw_max=spec.raw_max,decoded_min=spec.decoded_min,decoded_max=spec.decoded_max,kind=spec.kind,unit=spec.unit,source=source.channel,quality='ok',method=spec.method,observed_at=source.observed_at)
    step=TransformEvidence('modbus_affine','1',spec.profile,(('register',spec.register_ref),('width',str(spec.width)),('signed',str(spec.signed)),('byte_order',spec.byte_order),('word_order',spec.word_order),('scale',repr(spec.scale)),('offset',repr(spec.offset)),('scale_unit',spec.scale_unit),('offset_unit',spec.offset_unit),('raw_min',str(spec.raw_min)),('raw_max',str(spec.raw_max)),('decoded_min',repr(spec.decoded_min)),('decoded_max',repr(spec.decoded_max))),(0,))
    _validate_unit_value(spec.kind,spec.unit,q.value)
    return MeasurementResult(spec.kind,q.value,spec.unit,'decoded','supported',(source,),(step,))


def decode_bh1750(source: SourceEvidence, *, mode: str, mtreg: int, profile: ProfileIdentity) -> MeasurementResult:
    if not isinstance(source,SourceEvidence) or source.kind!='illuminance' or source.unit!='count' or source.stage!='raw' or source.sensor!='BH1750FVI' or source.method!='raw_register' or not isinstance(profile,ProfileIdentity):raise MeasurementRejected('BH1750 raw evidence and profile required')
    if type(source.value) is not int or not 0<=source.value<=65535:raise MeasurementRejected('invalid BH1750 count')
    if type(mtreg) is not int or not 31<=mtreg<=254 or mode not in ('high','high2','low'):raise MeasurementRejected('invalid BH1750 configuration')
    step=TransformEvidence('bh1750_counts','1',profile,(('mode',mode),('mtreg',str(mtreg))),(0,))
    if source.value==65535:return MeasurementResult('illuminance',None,'lux','decoded','unsupported',(source,),(step,),reason='saturated raw count')
    value=bh1750_lux(source.value,mode=mode,mtreg=mtreg,driver_state='raw_counts').value
    return MeasurementResult('illuminance',value,'lux','decoded','supported',(source,),(step,))


@dataclass(frozen=True)
class LinearCalibration:
    profile: ProfileIdentity
    input_kind: str
    input_unit: str
    output_unit: str
    factor: float
    offset: float
    factor_unit: str
    offset_unit: str
    minimum: float
    maximum: float
    status: str
    reference: str
    def __post_init__(self):
        if not isinstance(self.profile,ProfileIdentity):raise MeasurementRejected('profile identity required')
        for name in ('input_kind','input_unit','output_unit'):_text(getattr(self,name),name)
        if self.input_kind not in MEASUREMENT_UNITS or self.input_unit not in MEASUREMENT_UNITS[self.input_kind] or self.output_unit not in MEASUREMENT_UNITS[self.input_kind]:raise MeasurementRejected('calibration kind/unit mismatch')
        if self.factor_unit!=f'{self.output_unit}/{self.input_unit}' or self.offset_unit!=self.output_unit:raise MeasurementRejected('invalid coefficient dimensions')
        if _safe_output(self.factor,'factor',nonzero=True)==0 or _number(self.minimum,'minimum')>_number(self.maximum,'maximum'):raise MeasurementRejected('invalid linear calibration')
        _number(self.offset,'offset');_text(self.reference,'reference')
        if self.status not in ('synthetic','experimental','uncommissioned'):raise MeasurementRejected('only offline reference calibration supported')


def calibrate_measurement(result: MeasurementResult, spec: LinearCalibration) -> MeasurementResult:
    if not isinstance(result,MeasurementResult) or result.status!='supported' or result.stage not in ('decoded','converted') or not isinstance(spec,LinearCalibration) or (result.kind,result.unit)!=(spec.input_kind,spec.input_unit):raise MeasurementRejected('calibration input mismatch')
    if not spec.minimum<=result.value<=spec.maximum:raise MeasurementRejected('outside calibration range')
    product=_safe_output(result.value*spec.factor,'calibration product',nonzero=result.value!=0)
    value=_safe_output(product+spec.offset,'calibration result')
    return _step(result,identity='linear_calibration',value=value,kind=result.kind,unit=spec.output_unit,stage='calibrated',profile=spec.profile,parameters=(('status',spec.status),('reference',spec.reference),('factor',repr(spec.factor)),('offset',repr(spec.offset)),('factor_unit',spec.factor_unit),('offset_unit',spec.offset_unit),('minimum',repr(spec.minimum)),('maximum',repr(spec.maximum))))


@dataclass(frozen=True)
class PairingPolicy:
    max_skew_seconds: float
    location: str
    temperature_methods: tuple[str,...]
    humidity_methods: tuple[str,...]
    def __post_init__(self):
        if _number(self.max_skew_seconds,'max skew')<0:raise MeasurementRejected('invalid max skew')
        _text(self.location,'location')
        for methods in (self.temperature_methods,self.humidity_methods):
            if not isinstance(methods,tuple) or not methods:raise MeasurementRejected('explicit allowed methods required')
            for m in methods:_text(m,'method')


def derive_air_vpd(temperature: MeasurementResult, humidity: MeasurementResult, policy: PairingPolicy) -> MeasurementResult:
    if not isinstance(policy,PairingPolicy) or not isinstance(temperature,MeasurementResult) or not isinstance(humidity,MeasurementResult):raise MeasurementRejected('temperature, humidity and pairing policy required')
    if (temperature.kind,temperature.unit,humidity.kind,humidity.unit)!=('air_temperature','°C','relative_humidity','%RH') or temperature.status!='supported' or humidity.status!='supported' or temperature.stage not in ('decoded','converted','calibrated') or humidity.stage not in ('decoded','converted','calibrated') or len(temperature.inputs)!=1 or len(humidity.inputs)!=1:raise MeasurementRejected('canonical single-source inputs required')
    t,h=temperature.inputs[0],humidity.inputs[0]
    if (t.node,t.channel)==(h.node,h.channel) or t.deployment!=h.deployment or t.location!=policy.location or h.location!=policy.location or t.method not in policy.temperature_methods or h.method not in policy.humidity_methods or abs((_aware(t.observed_at)-_aware(h.observed_at)).total_seconds())>policy.max_skew_seconds:
        raise MeasurementRejected('incompatible location, method or timestamps')
    step=TransformEvidence('fao56_instantaneous_air_vpd','1',None,(('max_skew_seconds',repr(policy.max_skew_seconds)),('location',policy.location)),(0,1))
    steps=tuple(replace(x,input_indexes=(0,)) for x in temperature.transformations)+tuple(replace(x,input_indexes=(1,)) for x in humidity.transformations)+(step,);inputs=(t,h)
    if any(x.quality not in ('ok','good') for x in inputs):return MeasurementResult('air_vpd',None,'kPa','derived','unsupported',inputs,steps,reason='inadmissible source quality')
    return MeasurementResult('air_vpd',air_vpd_kpa(temperature.value,humidity.value),'kPa','derived','supported',inputs,steps)


@dataclass(frozen=True)
class LightEstimateSpec:
    profile: ProfileIdentity
    quantity: str
    coefficient: float
    coefficient_unit: str
    minimum_lux: float
    maximum_lux: float
    spectrum_reference: str
    status: str
    def __post_init__(self):
        if not isinstance(self.profile,ProfileIdentity):raise MeasurementRejected('profile identity required')
        if self.quantity not in ('ppfd','irradiance'):raise MeasurementRejected('unsupported light estimate')
        expected='µmol/m²/s/lux' if self.quantity=='ppfd' else 'lm/W'
        if self.coefficient_unit!=expected or _safe_output(self.coefficient,'coefficient',nonzero=True)<=0:raise MeasurementRejected('invalid light coefficient')
        if not 0<=_number(self.minimum_lux,'min lux')<=_number(self.maximum_lux,'max lux'):raise MeasurementRejected('invalid light range')
        _text(self.spectrum_reference,'spectrum reference')
        if self.status!='experimental':raise MeasurementRejected('light estimate must be experimental')


def estimate_light(result: MeasurementResult, spec: LightEstimateSpec) -> MeasurementResult:
    if not isinstance(result,MeasurementResult) or result.status!='supported' or result.kind!='illuminance' or result.unit!='lux' or result.stage not in ('decoded','converted','calibrated') or not isinstance(spec,LightEstimateSpec):raise MeasurementRejected('normalized lux and explicit estimate profile required')
    if not spec.minimum_lux<=result.value<=spec.maximum_lux:raise MeasurementRejected('outside estimate range')
    params=(('coefficient',repr(spec.coefficient)),('coefficient_unit',spec.coefficient_unit),('spectrum_reference',spec.spectrum_reference),('minimum_lux',repr(spec.minimum_lux)),('maximum_lux',repr(spec.maximum_lux)))
    identity='lux_ppfd_estimate' if spec.quantity=='ppfd' else 'lux_irradiance_estimate'
    unit='µmol/m²/s' if spec.quantity=='ppfd' else 'W/m²'
    step=TransformEvidence(identity,'1',spec.profile,params,tuple(range(len(result.inputs))))
    if any(e.quality not in ('ok','good') for e in result.inputs):
        return MeasurementResult(spec.quantity,None,unit,'estimated','unsupported',result.inputs,result.transformations+(step,),reason='inadmissible source quality')
    value=result.value*spec.coefficient if spec.quantity=='ppfd' else result.value/spec.coefficient
    return _step(result,identity=identity,value=_safe_output(value,'light estimate',nonzero=result.value!=0),kind=spec.quantity,unit=unit,stage='estimated',profile=spec.profile,parameters=params)


@dataclass(frozen=True)
class DailyIntegral:
    result: MeasurementResult
    period_start: datetime
    period_end: datetime
    covered_seconds: float
    expected_seconds: float
    coverage: float
    excluded_intervals: int
    coverage_acceptable: bool
    complete: bool


def integrate_daily_ppfd(samples, *, local_date, timezone_info, max_gap_seconds, min_coverage=0.9) -> DailyIntegral:
    if not isinstance(samples,(tuple,list)) or len(samples)<2 or len(samples)>10000:raise MeasurementRejected('bounded PPFD series required')
    pairs=[];sources=[];reference=None;steps=None;last=None
    for item in samples:
        if not isinstance(item,(tuple,list)) or len(item)!=2:raise MeasurementRejected('timestamp/result pair required')
        ts,r=item;ts=_aware(ts)
        if not isinstance(r,MeasurementResult) or r.status!='supported' or r.kind!='ppfd' or r.unit!='µmol/m²/s' or r.stage not in ('decoded','converted','calibrated','estimated') or len(r.inputs)!=1:raise MeasurementRejected('single-source PPFD result required')
        e=r.inputs[0]
        if _aware(e.observed_at)!=ts:raise MeasurementRejected('timestamp/evidence mismatch')
        ident=(e.deployment,e.node,e.channel,e.location,e.sensor,e.method,e.profile,r.stage)
        if reference is None:reference=ident;steps=r.transformations
        if ident!=reference or r.transformations!=steps:raise MeasurementRejected('incompatible PPFD history or profile')
        if last is not None and ts<=last:raise MeasurementRejected('duplicate or out-of-order timestamp')
        last=ts;sources.append(e)
        quality='ok' if e.quality in ('ok','good') else e.quality
        q=Quantity('ppfd',r.value,'µmol/m²/s','decoded',e.channel,source_quality=quality,observed_at=e.observed_at,method=e.method)
        pairs.append((ts,q))
    data=integrate_ppfd_day(pairs,local_date=local_date,timezone_info=timezone_info,max_gap_seconds=max_gap_seconds,min_coverage=min_coverage)
    params=(('start',data['period_start'].isoformat()),('end',data['period_end'].isoformat()),('max_gap_s',repr(max_gap_seconds)),('min_coverage',repr(min_coverage)))
    step=TransformEvidence('dli_civil_day_trapezoid','1',None,params,tuple(range(len(sources))))
    value=_safe_output(data['dli_mol'],'DLI')
    history=tuple(replace(x,input_indexes=tuple(range(len(sources)))) for x in steps)
    result=MeasurementResult('dli',value,'mol/m²','derived','supported',tuple(sources),history+(step,))
    return DailyIntegral(result,data['period_start'],data['period_end'],data['covered_seconds'],data['period_seconds'],data['coverage'],data['rejected_intervals'],data['coverage']>=min_coverage,data['covered_seconds']==data['period_seconds'] and data['rejected_intervals']==0)


@dataclass(frozen=True)
class DividerContext:
    topology: str
    supply: SourceEvidence
    load: SourceEvidence
    adc_reference_v: float
    adc_context: str
    attenuation: float
    divider_ratio: float
    circuit_reference: str
    def __post_init__(self):
        if self.topology!='sensor_series_load_to_ground':raise MeasurementRejected('unsupported divider topology')
        if not isinstance(self.supply,SourceEvidence) or not isinstance(self.load,SourceEvidence) or (self.supply.kind,self.supply.unit,self.supply.stage)!=('voltage','V','decoded') or (self.load.kind,self.load.unit,self.load.stage)!=('resistance','ohm','decoded') or self.supply.value<=0 or self.load.value<=0:raise MeasurementRejected('supply and load source evidence required')
        for n in ('adc_reference_v','attenuation','divider_ratio'):
            if _safe_output(getattr(self,n),n,nonzero=True)<=0:raise MeasurementRejected('positive circuit quantities required')
        if self.divider_ratio>1:raise MeasurementRejected('divider ratio must be <= 1')
        _text(self.adc_context,'ADC context');_text(self.circuit_reference,'circuit reference')


def mq135_resistance(voltage: MeasurementResult, context: DividerContext) -> MeasurementResult:
    if not isinstance(voltage,MeasurementResult) or voltage.status!='supported' or (voltage.kind,voltage.unit)!=('voltage','V') or voltage.stage not in ('decoded','converted','calibrated') or not isinstance(context,DividerContext):raise MeasurementRejected('voltage measurement and circuit context required')
    if len(voltage.inputs)!=1 or voltage.inputs[0].sensor!='MQ135' or voltage.inputs[0].method!='adc_calibrated':raise MeasurementRejected('MQ135 calibrated ADC source required')
    # voltage is the load voltage BEFORE attenuation/divider; context records
    # the electronics and confirms it can be represented at the ADC input.
    if voltage.value*context.divider_ratio/context.attenuation>context.adc_reference_v:raise MeasurementRejected('ADC input beyond reference')
    if len(voltage.inputs)!=1 or voltage.inputs[0].deployment!=context.supply.deployment or voltage.inputs[0].deployment!=context.load.deployment:raise MeasurementRejected('circuit evidence deployment mismatch')
    value=mq_resistance(context.supply.value,voltage.value,context.load.value)
    params=tuple((name,str(getattr(context,name))) for name in ('topology','adc_reference_v','adc_context','attenuation','divider_ratio','circuit_reference'))
    inputs=voltage.inputs+(context.supply,context.load)
    return MeasurementResult('resistance',value,'ohm','derived','supported',inputs,voltage.transformations+(TransformEvidence('mq135_load_divider','1',None,params,(0,1,2)),))


@dataclass(frozen=True)
class GasFit:
    profile: ProfileIdentity
    gas: str
    r0_ohm: float
    slope: float
    intercept: float
    ratio_min: float
    ratio_max: float
    concentration_min: float
    concentration_max: float
    temperature_min: float
    temperature_max: float
    humidity_min: float
    humidity_max: float
    fit_evidence: str
    status: str
    def __post_init__(self):
        if not isinstance(self.profile,ProfileIdentity) or self.status!='experimental':raise MeasurementRejected('experimental profile required')
        _text(self.gas,'target gas');_text(self.fit_evidence,'fit evidence')
        if _safe_output(self.r0_ohm,'r0',nonzero=True)<=0 or _safe_output(self.slope,'slope',nonzero=True)==0:raise MeasurementRejected('invalid gas fit')
        _number(self.intercept,'intercept')
        for lo,hi in ((self.ratio_min,self.ratio_max),(self.concentration_min,self.concentration_max)):
            if not 0<_number(lo,'minimum')<=_number(hi,'maximum'):raise MeasurementRejected('invalid fit range')
        if not -40<=_number(self.temperature_min,'temperature min')<=_number(self.temperature_max,'temperature max')<=85 or not 0<=_number(self.humidity_min,'humidity min')<=_number(self.humidity_max,'humidity max')<=100:raise MeasurementRejected('invalid environmental applicability')


def mq135_experimental_gas(resistance: MeasurementResult, temperature: MeasurementResult, humidity: MeasurementResult, *, fit: GasFit, policy: PairingPolicy) -> MeasurementResult:
    if not isinstance(fit,GasFit) or not isinstance(resistance,MeasurementResult) or resistance.status!='supported' or (resistance.kind,resistance.unit)!=('resistance','ohm') or resistance.value<=0:raise MeasurementRejected('resistance and experimental fit required')
    if resistance.stage!='derived' or len(resistance.inputs)!=3 or resistance.inputs[0].sensor!='MQ135' or resistance.inputs[0].method!='adc_calibrated' or not resistance.transformations or resistance.transformations[-1].identity!='mq135_load_divider' or resistance.transformations[-1].version!='1':raise MeasurementRejected('MQ135 divider result required')
    paired=derive_air_vpd(temperature,humidity,policy)
    if paired.status!='supported' or any(e.quality not in ('ok','good') for e in resistance.inputs):
        raise MeasurementRejected('inadmissible gas reference quality')
    if resistance.inputs[0].deployment!=temperature.inputs[0].deployment or resistance.inputs[0].location!=policy.location or any(abs((_aware(resistance.inputs[0].observed_at)-_aware(ambient.inputs[0].observed_at)).total_seconds())>policy.max_skew_seconds for ambient in (temperature,humidity)):raise MeasurementRejected('gas and ambient evidence misaligned')
    if not fit.temperature_min<=temperature.value<=fit.temperature_max or not fit.humidity_min<=humidity.value<=fit.humidity_max:raise MeasurementRejected('outside environmental applicability')
    ratio=_safe_output(resistance.value/fit.r0_ohm,'gas ratio',nonzero=True)
    if not fit.ratio_min<=ratio<=fit.ratio_max:raise MeasurementRejected('outside ratio range')
    value=mq_estimate(resistance.value,fit.r0_ohm,fit.slope,fit.intercept,experimental=True)
    if not fit.concentration_min<=value<=fit.concentration_max:raise MeasurementRejected('outside fitted concentration range')
    params=tuple((n,str(getattr(fit,n))) for n in ('gas','r0_ohm','slope','intercept','ratio_min','ratio_max','concentration_min','concentration_max','temperature_min','temperature_max','humidity_min','humidity_max','fit_evidence','status'))
    n=len(resistance.inputs)
    steps=resistance.transformations+tuple(replace(x,input_indexes=(n,)) for x in temperature.transformations)+tuple(replace(x,input_indexes=(n+1,)) for x in humidity.transformations)+(TransformEvidence('mq135_gas_log_fit','1',fit.profile,params,tuple(range(n+2))),)
    return MeasurementResult('experimental_gas_concentration',value,'ppm','estimated','supported',resistance.inputs+temperature.inputs+humidity.inputs,steps)


@dataclass(frozen=True)
class FlowCalibration:
    profile: ProfileIdentity
    pulses_per_litre: float
    min_pulses: int
    max_pulses: int
    reference: str
    status: str
    def __post_init__(self):
        if not isinstance(self.profile,ProfileIdentity) or _safe_output(self.pulses_per_litre,'K',nonzero=True)<=0:raise MeasurementRejected('positive K and profile required')
        if type(self.min_pulses) is not int or type(self.max_pulses) is not int or not 0<=self.min_pulses<=self.max_pulses<=9007199254740991:raise MeasurementRejected('invalid pulse range')
        _text(self.reference,'calibration reference')
        if self.status not in ('synthetic','uncommissioned'):raise MeasurementRejected('offline calibration status required')


def reference_pulses_per_litre(pulses, volume_litres):
    if type(pulses) is not int or not 0<pulses<=9007199254740991:raise MeasurementRejected('positive safe integer reference pulses required')
    volume=_number(volume_litres,'reference volume')
    if volume<=0:raise MeasurementRejected('positive reference volume required')
    return _safe_output(pulses/volume,'K',nonzero=True)


def flow_measurement(pulses: MeasurementResult, *, interval_start, interval_end, boot_id, calibration: FlowCalibration):
    if not isinstance(pulses,MeasurementResult) or pulses.status!='supported' or pulses.kind!='flow_pulses' or pulses.unit!='count' or type(pulses.value) is not int or not isinstance(calibration,FlowCalibration):raise MeasurementRejected('pulse measurement and calibration required')
    if not calibration.min_pulses<=pulses.value<=calibration.max_pulses:raise MeasurementRejected('outside flow applicability')
    _text(boot_id,'boot id');start=_aware(interval_start);end=_aware(interval_end)
    elapsed_seconds=(end-start).total_seconds()
    if elapsed_seconds<=0 or _aware(pulses.inputs[-1].observed_at)!=end:raise MeasurementRejected('invalid pulse interval or end timestamp')
    if len(pulses.inputs)==2 and (_aware(pulses.inputs[0].observed_at)!=start or not any(('boot_id',boot_id) in step.parameters for step in pulses.transformations)):
        raise MeasurementRejected('counter interval or boot mismatch')
    volume,flow=flow_from_pulses(pulses.value,calibration.pulses_per_litre,elapsed_seconds)
    params=(('K',repr(calibration.pulses_per_litre)),('K_unit','pulses/L'),('elapsed_seconds',repr(elapsed_seconds)),('interval_start',start.isoformat()),('interval_end',end.isoformat()),('boot_id',boot_id),('reference',calibration.reference),('status',calibration.status))
    return (_step(pulses,identity='pulse_volume',value=volume,kind='water_volume',unit='mL',stage='derived',profile=calibration.profile,parameters=params),
            _step(pulses,identity='pulse_flow',value=flow,kind='water_flow',unit='mL/min',stage='derived',profile=calibration.profile,parameters=params))


@dataclass(frozen=True)
class CounterObservation:
    source: SourceEvidence
    boot_id: str
    def __post_init__(self):
        if not isinstance(self.source,SourceEvidence) or self.source.kind!='flow_pulses' or self.source.unit!='count' or type(self.source.value) is not int:raise MeasurementRejected('counter source required')
        _text(self.boot_id,'boot id')


def counter_delta(previous: CounterObservation, current: CounterObservation, *, modulus: int, classification: str, classification_evidence: str) -> MeasurementResult:
    if not isinstance(previous,CounterObservation) or not isinstance(current,CounterObservation):raise MeasurementRejected('counter observations required')
    a,b=previous.source,current.source
    if (a.deployment,a.node,a.channel,a.location,a.sensor,a.method,a.profile,a.stage,a.unit,previous.boot_id)!=(b.deployment,b.node,b.channel,b.location,b.sensor,b.method,b.profile,b.stage,b.unit,current.boot_id) or _aware(a.observed_at)>=_aware(b.observed_at):raise MeasurementRejected('counter source/boot/time mismatch')
    if type(modulus) is not int or not 2<=modulus<=9007199254740991:raise MeasurementRejected('explicit supported modulus required')
    if classification not in ('no_wrap','confirmed_single_wrap'):raise MeasurementRejected('reset or ambiguous wrap')
    _text(classification_evidence,'trusted classification evidence')
    delta=pulse_counter_delta(a.value,b.value,same_boot=True,confirmed_wrap=classification=='confirmed_single_wrap',modulus=modulus)
    step=TransformEvidence('same_boot_counter_delta','1',None,(('boot_id',previous.boot_id),('modulus',str(modulus)),('classification',classification),('classification_evidence',classification_evidence)),(0,1))
    return MeasurementResult('flow_pulses',delta,'count','derived','supported',(a,b),(step,))


@dataclass(frozen=True)
class SwitchConfiguration:
    low_active_high: bool
    high_active_high: bool
    commissioned: bool
    tank_scope: str
    max_skew_seconds: float
    configuration_reference: str
    def __post_init__(self):
        if any(type(v) is not bool for v in (self.low_active_high,self.high_active_high,self.commissioned)):raise MeasurementRejected('explicit switch polarities and commissioning required')
        _text(self.tank_scope,'tank scope');_text(self.configuration_reference,'configuration reference')
        if _number(self.max_skew_seconds,'max skew')<0:raise MeasurementRejected('invalid skew')


def interpret_tank(low: SourceEvidence, high: SourceEvidence, configuration: SwitchConfiguration) -> MeasurementResult:
    if not isinstance(low,SourceEvidence) or not isinstance(high,SourceEvidence) or not isinstance(configuration,SwitchConfiguration) or low.kind!='float_switch' or high.kind!='float_switch':raise MeasurementRejected('two float observations and configuration required')
    if low.deployment!=high.deployment or low.location!=configuration.tank_scope or high.location!=configuration.tank_scope or (low.node,low.channel)==(high.node,high.channel):raise MeasurementRejected('incompatible tank scope or duplicate switch')
    if abs((_aware(low.observed_at)-_aware(high.observed_at)).total_seconds())>configuration.max_skew_seconds:raise MeasurementRejected('switch observations misaligned')
    if not configuration.commissioned:state='uncommissioned'
    elif low.value is None or high.value is None:state='missing'
    elif low.quality not in ('ok','good') or high.quality not in ('ok','good'):state='fault_or_unknown'
    else:state=tank_float_state_independent(low.value,high.value,low_active_high=configuration.low_active_high,high_active_high=configuration.high_active_high,commissioned=True)
    step=TransformEvidence('independent_float_switches','1',None,(('low_active_high',str(configuration.low_active_high)),('high_active_high',str(configuration.high_active_high)),('commissioned',str(configuration.commissioned)),('tank_scope',configuration.tank_scope),('max_skew_seconds',repr(configuration.max_skew_seconds)),('configuration_reference',configuration.configuration_reference)),(0,1))
    return MeasurementResult('tank_state',state,'discrete_state','derived','supported',(low,high),(step,))


@dataclass(frozen=True)
class CalibrationPoint:
    input: SourceEvidence
    reference: SourceEvidence
    def __post_init__(self):
        if not isinstance(self.input,SourceEvidence) or not isinstance(self.reference,SourceEvidence) or self.input.stage!='decoded' or self.reference.stage!='decoded':raise MeasurementRejected('decoded input and reference evidence required')
        if self.input.quality not in ('ok','good') or self.reference.quality not in ('ok','good'):raise MeasurementRejected('calibration quality unsuitable')
        if (self.input.deployment,self.input.node,self.input.channel)==(self.reference.deployment,self.reference.node,self.reference.channel):raise MeasurementRejected('independent reference instrument required')


@dataclass(frozen=True)
class ReferencedLinearFit:
    fit: LinearFitEvidence
    profile: ProfileIdentity
    points: tuple[CalibrationPoint,...]
    input_unit: str
    reference_unit: str
    instrument_reference: str
    max_pair_skew_seconds: float


def fit_referenced_linear(points, *, profile: ProfileIdentity, instrument_reference: str, max_pair_skew_seconds: float) -> ReferencedLinearFit:
    if not isinstance(points,tuple) or len(points)<3 or len(points)>10000 or any(not isinstance(p,CalibrationPoint) for p in points):raise MeasurementRejected('at least three immutable reference points required')
    if not isinstance(profile,ProfileIdentity):raise MeasurementRejected('profile identity required')
    _text(instrument_reference,'reference instrument')
    skew=_number(max_pair_skew_seconds,'max pair skew')
    if skew<0:raise MeasurementRejected('invalid fit pair skew')
    if len({_aware(p.input.observed_at) for p in points})!=len(points) or len({_aware(p.reference.observed_at) for p in points})!=len(points):raise MeasurementRejected('distinct reference observations required')
    first=points[0]
    if first.input.kind!=first.reference.kind or first.input.deployment!=first.reference.deployment or first.input.location!=first.reference.location:raise MeasurementRejected('incompatible calibration quantity or context')
    for p in points:
        if abs((_aware(p.input.observed_at)-_aware(p.reference.observed_at)).total_seconds())>skew:raise MeasurementRejected('reference pair timestamps misaligned')
        if (p.input.deployment,p.input.node,p.input.channel,p.input.kind,p.input.unit,p.input.method,p.input.location,p.input.sensor,p.input.profile)!=(first.input.deployment,first.input.node,first.input.channel,first.input.kind,first.input.unit,first.input.method,first.input.location,first.input.sensor,first.input.profile) or (p.reference.deployment,p.reference.node,p.reference.channel,p.reference.kind,p.reference.unit,p.reference.method,p.reference.location,p.reference.sensor,p.reference.profile)!=(first.reference.deployment,first.reference.node,first.reference.channel,first.reference.kind,first.reference.unit,first.reference.method,first.reference.location,first.reference.sensor,first.reference.profile):raise MeasurementRejected('incompatible fit measurements')
    fit=fit_linear_evidence(tuple((p.input.value,p.reference.value) for p in points),reference_id=instrument_reference,profile_id=profile.id,profile_version=profile.version)
    return ReferencedLinearFit(fit,profile,points,first.input.unit,first.reference.unit,instrument_reference,skew)


def derive_rule3_air_diagnostic(temperature: MeasurementResult, humidity: MeasurementResult, policy: PairingPolicy) -> MeasurementResult:
    """Reference the frozen Rule 3 formula without changing its behavior."""
    from rules.rule3_dynamic import _vpd_kpa_air_estimate
    validated=derive_air_vpd(temperature,humidity,policy)
    old=validated.transformations[-1]
    step=TransformEvidence('rule3_air_vpd_diagnostic','1',None,old.parameters,old.input_indexes)
    if validated.status!='supported':return replace(validated,transformations=validated.transformations[:-1]+(step,))
    value=_safe_output(_vpd_kpa_air_estimate(temperature.value,humidity.value),'Rule 3 VPD')
    return replace(validated,value=value,transformations=validated.transformations[:-1]+(step,))


@dataclass(frozen=True)
class FlowCalibrationRun:
    """Offline pairing description, not a trusted or approved run."""
    run_id: str
    deployment: str
    location: str
    pulse_node: str
    pulse_channel: str
    reference_node: str
    reference_channel: str
    start: datetime
    end: datetime
    max_skew_seconds: float
    def __post_init__(self):
        for n in ('run_id','deployment','location','pulse_node','pulse_channel','reference_node','reference_channel'):_text(getattr(self,n),n)
        if (self.pulse_node,self.pulse_channel)==(self.reference_node,self.reference_channel) or _aware(self.start)>=_aware(self.end) or _number(self.max_skew_seconds,'max skew')<0:raise MeasurementRejected('invalid flow calibration run')


@dataclass(frozen=True)
class ReferencedFlowCalibration:
    pulses_per_litre: float
    pulse_reference: SourceEvidence
    volume_reference: SourceEvidence
    profile: ProfileIdentity
    reference_instrument: str
    run: FlowCalibrationRun
    status: str = 'synthetic_or_unverified'


def fit_flow_reference(pulse_reference: SourceEvidence, volume_reference: SourceEvidence, *, profile: ProfileIdentity, reference_instrument: str, run: FlowCalibrationRun) -> ReferencedFlowCalibration:
    if not isinstance(pulse_reference,SourceEvidence) or not isinstance(volume_reference,SourceEvidence) or not isinstance(profile,ProfileIdentity):raise MeasurementRejected('reference observations and profile required')
    if pulse_reference.kind!='flow_pulses' or pulse_reference.unit!='count' or type(pulse_reference.value) is not int or volume_reference.kind!='water_volume' or volume_reference.unit not in ('L','mL') or pulse_reference.stage!='decoded' or volume_reference.stage!='decoded':raise MeasurementRejected('reference pulse and volume required')
    if pulse_reference.quality not in ('ok','good') or volume_reference.quality not in ('ok','good') or (pulse_reference.node,pulse_reference.channel)==(volume_reference.node,volume_reference.channel):raise MeasurementRejected('independent good reference required')
    _text(reference_instrument,'reference instrument')
    if not isinstance(run,FlowCalibrationRun):raise MeasurementRejected('calibration run description required')
    a,b=pulse_reference,volume_reference
    if (a.deployment,b.deployment,a.location,b.location,a.node,a.channel,b.node,b.channel)!=(run.deployment,run.deployment,run.location,run.location,run.pulse_node,run.pulse_channel,run.reference_node,run.reference_channel):raise MeasurementRejected('reference measurements outside calibration scope')
    if not (_aware(run.start)<=_aware(a.observed_at)<=_aware(run.end) and _aware(run.start)<=_aware(b.observed_at)<=_aware(run.end)) or abs((_aware(a.observed_at)-_aware(b.observed_at)).total_seconds())>run.max_skew_seconds:raise MeasurementRejected('flow reference interval or timing mismatch')
    volume=volume_reference.value if volume_reference.unit=='L' else _safe_output(volume_reference.value/1000,'reference volume',nonzero=volume_reference.value!=0)
    return ReferencedFlowCalibration(reference_pulses_per_litre(pulse_reference.value,volume),pulse_reference,volume_reference,profile,reference_instrument,run)


def bme280_compensated(source: SourceEvidence) -> MeasurementResult:
    """Accept only explicitly compensated driver output, not raw Bosch ADC."""
    if not isinstance(source,SourceEvidence) or source.sensor!='BME280' or source.method!='driver_compensated' or source.stage!='decoded' or source.kind not in ('air_temperature','relative_humidity','pressure'):
        raise MeasurementRejected('BME280 compensated driver output required')
    value=_validate_unit_value(source.kind,source.unit,source.value)
    if source.kind=='air_temperature':
        canonical=(value-32)*5/9 if source.unit=='°F' else value-273.15 if source.unit=='K' else value
        if not -40<=canonical<=85:raise MeasurementRejected('outside BME280 operating temperature')
    elif source.kind=='relative_humidity':
        percent=value*100 if source.unit=='fraction' else value
        if not 0<=percent<=100:raise MeasurementRejected('outside humidity range')
    else:
        kpa=value/1000 if source.unit=='Pa' else value/10 if source.unit=='hPa' else value
        if not 30<=kpa<=110:raise MeasurementRejected('outside BME280 pressure range')
    result=source_result(source)
    return replace(result,transformations=(TransformEvidence('bme280_driver_compensated_input','1',source.profile,(),(0,)),))


# Compatibility-only entry points normalize malformed-input/math exceptions.
# They do not become trusted evidence interfaces as a result of this wrapper.
def _legacy_rejection_boundary(function):
    from functools import wraps
    @wraps(function)
    def wrapped(*args, **kwargs):
        try:return function(*args, **kwargs)
        except MeasurementRejected:raise
        except (IndexError,TypeError,OverflowError,ZeroDivisionError,ValueError) as exc:
            raise MeasurementRejected(f'{function.__name__}: invalid measurement input or arithmetic') from exc
    return wrapped

for _legacy_name in ('exact_convert','air_vpd_kpa','decode_register','apply_linear','fit_linear','bh1750_lux',
                     'estimate_ppfd','estimate_irradiance','dli_reference','mq_resistance','mq_estimate',
                     'flow_from_pulses','pulse_counter_delta','tank_float_state','air_vpd_measurement',
                     'tank_float_state_independent','integrate_ppfd_day','decode_modbus_registers',
                     'fit_linear_evidence','interpret_switches'):
    globals()[_legacy_name]=_legacy_rejection_boundary(globals()[_legacy_name])
del _legacy_name
