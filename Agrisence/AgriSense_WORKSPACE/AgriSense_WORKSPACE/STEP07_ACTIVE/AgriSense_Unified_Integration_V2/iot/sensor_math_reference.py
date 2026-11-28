"""Offline-only sensor arithmetic; never authorizes ingestion or model input.

No physical profiles, device I/O or calibration are supplied here. Sensor
stage and profile identity are explicit to guard against double transforms.
"""
from __future__ import annotations
from dataclasses import dataclass, replace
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
    samples,_ = convert_lux_series_to_ppfd([{'timestamp':_aware(now),'unit':q.unit,'value':q.value,'quality':q.source_quality,'source':q.provenance}],
      {'enabled':True,'lux_to_ppfd_factor':p.factor,'spectrum_profile':p.provenance,'status':'estimated'})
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
