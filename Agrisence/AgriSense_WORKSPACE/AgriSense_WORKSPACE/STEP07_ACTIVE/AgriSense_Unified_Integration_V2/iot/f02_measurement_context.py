"""Bounded, operator-trusted in-process simulation measurement context.

Not a device-authentication, ingestion, durable replay, or physical-truth
boundary. Public evidence objects are not capabilities. Only opaque references
owned by this live context are accepted for trusted intermediate calculations.
"""
from dataclasses import dataclass
from datetime import timedelta
from types import MappingProxyType

from iot import sensor_math_reference as m
from iot.f02_database import ProvisioningError
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.sensor_profile_catalog import CurrentSourceBinding, ProfileAuthority, ReferencePolicy


@dataclass(frozen=True)
class SourceContribution:
    role: str
    authority: object
    normalized: m.MeasurementResult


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


class SimulationMeasurementContext:
    """A bounded trusted harness working on one live managed simulation lease.

    ``bindings``, ``policies`` and ``clock`` are trusted operator configuration,
    never device inputs. Replacing the approved authority requires closing this
    context and constructing a new one; there is no global catalog watcher.
    Historical evidence can be inspected, but all computations recheck the
    current source authority. A caller-provided evidence object is never a ref.
    """
    def __init__(self, authority, sessions, *, tenant, farm, plot, bindings,
                 policies, clock, policy_sources=(), max_records=256, max_lifetime=timedelta(hours=30)):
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
            if p.formula not in ('fao56_instantaneous_air_vpd','rule3_air_vpd_diagnostic','lux_ppfd_estimate','lux_irradiance_estimate','dli_civil_day_trapezoid','linear_calibration'):
                raise MeasurementRejected('formula not integrated in this context')
            resolved[alias]=p
        self._authority=authority;self._sessions=sessions;self._tenant=tenant;self._farm=farm;self._plot=plot
        self._bindings=MappingProxyType({b.role:b for b in bindings});self._policies=MappingProxyType(resolved)
        if type(policy_sources) is not tuple or len(policy_sources)>64 or any(type(x) is not tuple or len(x)!=2 or x[0] not in resolved or x[1] not in self._bindings for x in policy_sources) or len(set(policy_sources))!=len(policy_sources):
            raise MeasurementRejected('explicit policy source assignments required')
        self._policy_sources=frozenset(policy_sources)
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
            if type(result) is not m.MeasurementResult or result.status!='supported' or result.model_eligible is not False or len(result.inputs)!=1 or result.inputs[0].quality not in ('ok','good'):
                raise MeasurementRejected('unsupported or inadmissible source')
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
            b=self._bindings.get(item.role)
            if b is None or self._resolve(b,now)!=item.authority:raise MeasurementRejected('captured source no longer current')

    def _execute(self, p, now, **inputs):
        out=self._authority.execute_reference(p.id,p.version,digest=p.digest,now=now,**inputs)
        r=out.result if type(out) is m.DailyIntegral else out
        if type(r) is not m.MeasurementResult or r.model_eligible is not False:raise MeasurementRejected('invalid calculation output')
        return out

    def capture(self, readings):
        """Capture configured current readings from the trusted simulation provider."""
        now=self._now();self._capacity(len(readings) if type(readings) is dict else 1)
        entries=self._transaction(lambda:self._prepare(readings,now))
        refs={}
        for item in entries:
            self._captures.add((item.role,now));refs[item.role]=self._store(self._source_evidence(item))
        return MappingProxyType(refs)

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
            self._live(record.sources,now);out=self._execute(p,now,input=record.calculation)
            if out.status!='supported' or out.inputs!=record.calculation.inputs:raise MeasurementRejected('calculation not supported')
            return out
        out=self._transaction(work)
        return self._store(SimulationEvidence('simulation',record.sources,out,m.ProfileIdentity(p.id,p.version,p.digest),self._authority._digest,classification,True,True))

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
        return self._store(SimulationEvidence('simulation',sources,out,m.ProfileIdentity(p.id,p.version,p.digest),self._authority._digest,'experimental',True,True))


MeasurementRejected=m.MeasurementRejected
