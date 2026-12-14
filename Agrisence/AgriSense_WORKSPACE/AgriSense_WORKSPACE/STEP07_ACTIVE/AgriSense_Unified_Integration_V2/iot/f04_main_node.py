"""F04 CP03 — main ESP32 node simulator.

A simulated main node that speaks the real F01 v3 wire format over the real broker. It
is a *device*, not a second gateway: it holds no authority, mints no command, and
decides nothing about whether its own data is acceptable.

Hardware model, from `docs/M3/OWNER_HARDWARE_INVENTORY_V2.json`:

    ESP32-WROOM-32 DevKit V1 38-pin
      BME280      temperature / humidity / pressure   (I2C)
      ZTS-3002    seven-parameter soil probe          (RS485)
      BH1750      illuminance in lux                  (I2C)
      MQ-135      RAW air-quality ADC                 (analog)
      YF-S401     flow pulses
      float x2    low / high tank switches            (discrete)
      R385 pump + relay, 2x SG90 windows, 3 LEDs, buzzer

Honesty rules this module enforces in code, not just in a comment
------------------------------------------------------------------
These are the four conversions the assignment forbids. Each is refused at construction
of the reading rather than left to the caller's discipline:

* **MQ-135 raw is not CO2 ppm.** The part is a raw sensor whose response depends on
  calibration, temperature, humidity and ageing. It is reported as `raw_adc` and nothing
  else. There is no code path here that emits a ppm figure.
* **Lux is not PPFD.** BH1750 measures illuminance. Converting to photosynthetic photon
  flux density needs a spectrum-weighted factor this device does not have. Reported as
  `illuminance` in lux only.
* **Flow pulses are not delivered water.** Pulses accumulate; converting to litres
  requires the YF-S401 calibration coefficient *and* a claim that every pulse crossed the
  real sensor. Reported as `flow_pulses` (count) only. Water accounting belongs to the
  accepted pump simulation, not to the node.
* **Two float switches are not a tank percentage.** They are discrete at two heights.
  Reported as `float_low` / `float_high` booleans. A percentage would be an invention
  between the two points.
"""

from __future__ import annotations

import hashlib
import json
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable, Optional

from iot import f01_contracts as F01


#: The exact channel vocabulary this node is allowed to emit. Anything else is a
#: programming error, not a runtime condition, so it raises.
SUPPORTED_CHANNELS = {
    'temperature':        '°C',      # BME280
    'humidity':           '%',       # BME280
    'pressure':           'hPa',     # BME280
    'soil_moisture':      '%VWC',    # ZTS-3002
    'soil_temperature':   '°C',      # ZTS-3002
    'soil_ph':            'pH',      # ZTS-3002
    'soil_ec':            'mS/cm',   # ZTS-3002
    'soil_nitrogen':      'mg/kg',   # ZTS-3002
    'soil_phosphorus':    'mg/kg',   # ZTS-3002
    'soil_potassium':     'mg/kg',   # ZTS-3002
    'illuminance':        'lux',     # BH1750
    'raw_adc':            'count',   # MQ-135, raw only
    'flow_pulses':        'count',   # YF-S401, raw only
    'float_low':          'bool',    # discrete switch
    'float_high':         'bool',    # discrete switch
}

#: Channels whose unit is fixed by the hardware. A caller cannot relabel them.
_FIXED_UNITS = dict(SUPPORTED_CHANNELS)

#: Emission order, kept stable so a frame diff is meaningful.
_CHANNEL_ORDER = (
    'temperature', 'humidity', 'pressure',
    'soil_moisture', 'soil_temperature', 'soil_ph', 'soil_ec',
    'soil_nitrogen', 'soil_phosphorus', 'soil_potassium',
    'illuminance', 'raw_adc', 'flow_pulses', 'float_low', 'float_high',
)


class NodeRefused(Exception):
    """The node was asked to emit something it cannot honestly represent."""


@dataclass(frozen=True)
class HardwareState:
    """One observation set from the main node.

    Deliberately not a bag of arbitrary keys: the constructor validates every channel
    against the supported vocabulary and rejects an unsupported unit, so an invented
    conversion cannot sneak in by passing a differently-named channel.
    """

    temperature: float
    humidity: float
    pressure: float
    soil_moisture: float
    soil_temperature: float
    soil_ph: float
    soil_ec: float
    soil_nitrogen: float
    soil_phosphorus: float
    soil_potassium: float
    illuminance: float
    raw_adc: int
    flow_pulses: int
    float_low: bool
    float_high: bool
    quality: str = 'ok'
    #: When the node sampled these values. Distinct from ``sent_at`` on the frame:
    #: a reading taken earlier and buffered is a different claim from one taken now,
    #: and the accepted staleness rules key off this field.
    observed_at: str = '2026-12-04T00:00:00.000Z'

    def readings(self) -> tuple[dict, ...]:
        """The readings as wire-ready dicts, in a stable order.

        Boolean switches serialize as 0/1 rather than true/false: F01 readings carry a
        numeric value and the accepted adapter path expects one. The *meaning* is still
        discrete, which is the point -- two points do not make a percentage.
        """
        ordered = [
            ('temperature', float(self.temperature)),
            ('humidity', float(self.humidity)),
            ('pressure', float(self.pressure)),
            ('soil_moisture', float(self.soil_moisture)),
            ('soil_temperature', float(self.soil_temperature)),
            ('soil_ph', float(self.soil_ph)),
            ('soil_ec', float(self.soil_ec)),
            ('soil_nitrogen', float(self.soil_nitrogen)),
            ('soil_phosphorus', float(self.soil_phosphorus)),
            ('soil_potassium', float(self.soil_potassium)),
            ('illuminance', float(self.illuminance)),
            ('raw_adc', int(self.raw_adc)),
            ('flow_pulses', int(self.flow_pulses)),
            ('float_low', int(self.float_low)),
            ('float_high', int(self.float_high)),
        ]
        # F01 requires six fields per measurement and rejects both missing and
        # unknown ones, so the shape is spelled out rather than assembled loosely.
        observed_at = self.observed_at
        return tuple({'channel_id': name, 'value': value,
                      'unit': _FIXED_UNITS[name], 'quality': self.quality,
                      'observed_at': observed_at,
                      'provenance': 'synthetic'}
                     for name, value in ordered)


#: The complete F01 quality vocabulary. A reading carries one of these and nothing
#: else; F01 rejects any other string, so a degraded channel cannot be spelled with
#: an invented adjective.
QUALITY_VOCABULARY = ('ok', 'good', 'fault', 'stale', 'unknown')

#: Qualities that assert the channel is currently healthy. Only these may carry a
#: freshly measured number.
_HEALTHY_QUALITIES = ('ok', 'good')


class DegradedObservationRefused(NodeRefused):
    """A degraded observation was constructed in a way that would fabricate health."""


@dataclass(frozen=True)
class DegradedObservation:
    """An observation where at least one channel is NOT healthy.

    C5 exists because ``states_from`` fills every absent channel with a nominal
    default. That is legitimate for an explicitly *nominal* scenario constructor, and
    illegitimate as a representation of a sensor that is missing, stale, invalid or
    self-contradictory: silently substituting 21.5 degrees for a dead BME280 turns a
    fault into a healthy-looking fact, and no downstream control can recover the truth.

    This type therefore cannot carry a healthy quality for a channel whose value it
    does not actually know:

    * a channel named in ``unavailable`` is OMITTED from the frame entirely (F01 allows
      1..64 readings, so omission is a representable, honest absence);
    * a channel in ``degraded`` is emitted with a non-healthy quality and must not
      claim a fresh ``observed_at``;
    * a channel that would carry a healthy quality must carry a real value.

    Nothing here invents a fresh healthy value for a channel it does not have.
    """

    readings_by_channel: dict
    unavailable: frozenset = frozenset()
    degraded: tuple = ()           # (channel, quality, reason)
    observed_at: str = '2026-12-04T00:00:00.000Z'
    #: Whether a channel that is neither supplied, unavailable nor degraded may take
    #: the nominal value. ``False`` (the default) refuses: a degraded observation must
    #: not quietly borrow health for a channel it did not measure. A scenario that
    #: deliberately perturbs ONE channel passes ``True`` and says so at the call site,
    #: so the decision is visible rather than a default nobody chose.
    nominal_for_unspecified: bool = False

    def __post_init__(self):
        degraded_names = {name for name, _q, _r in self.degraded}
        for name, quality, _reason in self.degraded:
            if quality not in QUALITY_VOCABULARY:
                raise DegradedObservationRefused(
                    f'{name}: {quality!r} is not in the F01 quality vocabulary; a '
                    f'degraded channel cannot be spelled with an invented quality')
            if quality in _HEALTHY_QUALITIES:
                raise DegradedObservationRefused(
                    f'{name}: marking a channel {quality!r} in a degraded observation '
                    f'would assert health; use a healthy HardwareState for that claim')
            # ``stale`` and ``unknown`` describe a value we still have but cannot treat
            # as current or trustworthy, so carrying it is the honest thing to do. A
            # ``fault`` is different: the sensor reported something it cannot stand
            # behind, so a value alongside it would be a fact wearing a fault label.
            if name in self.readings_by_channel and quality == 'fault':
                raise DegradedObservationRefused(
                    f'{name}: a faulted channel cannot also carry a value; a number '
                    f'reported as a fact while labelled fault is exactly the '
                    f'fabrication this type exists to prevent')
        overlap = set(self.unavailable) & degraded_names
        if overlap:
            raise DegradedObservationRefused(
                f'{sorted(overlap)}: a channel cannot be both unavailable and degraded')
        unknown = (set(self.readings_by_channel) | set(self.unavailable)
                   | degraded_names) - set(_FIXED_UNITS)
        if unknown:
            raise DegradedObservationRefused(
                f'{sorted(unknown)} are not channels on this board')

    def readings(self) -> tuple[dict, ...]:
        """Wire readings for the channels this observation can actually speak for."""
        out = []
        for name in _CHANNEL_ORDER:
            if name in self.unavailable:
                continue                      # honest absence, not a substituted value
            quality = 'ok'
            for dname, dquality, _reason in self.degraded:
                if dname == name:
                    quality = dquality
                    break
            if name in self.readings_by_channel:
                value = self.readings_by_channel[name]
            elif quality not in _HEALTHY_QUALITIES:
                # Reached only for a degraded channel: F01 needs *a* value field, and
                # the quality is what tells the truth about it. We still refuse to
                # supply a plausible-looking number, so the value is zero and the
                # quality is non-healthy. A consumer that drops the quality would see
                # zero, not a comfortable room temperature.
                value = 0
            elif self.nominal_for_unspecified:
                value = getattr(NOMINAL, name)
            else:
                raise DegradedObservationRefused(
                    f'{name}: no value was supplied, the channel is not marked '
                    f'unavailable or degraded, and this observation does not permit '
                    f'nominal substitution; say what happened to the channel instead '
                    f'of letting a plausible value stand in for it')
            if name in ('float_low', 'float_high'):
                value = int(bool(value))
            elif name in ('raw_adc', 'flow_pulses'):
                value = int(value)
            else:
                value = float(value)
            out.append({'channel_id': name, 'value': value,
                        'unit': _FIXED_UNITS[name], 'quality': quality,
                        'observed_at': self.observed_at,
                        'provenance': 'synthetic'})
        if not out:
            raise DegradedObservationRefused(
                'an observation with no reportable channel is not a telemetry frame; '
                'F01 requires at least one reading')
        return tuple(out)


def missing(*channels, observed_at='2026-12-04T00:00:00.000Z',
            nominal_for_unspecified=False, **values) -> DegradedObservation:
    """A sensor that is absent: its channel is omitted, never defaulted."""
    for name in channels:
        if name in values:
            raise DegradedObservationRefused(
                f'{name}: a channel that is missing cannot also be reported')
    return DegradedObservation(readings_by_channel=dict(values),
                               unavailable=frozenset(channels),
                               observed_at=observed_at,
                               nominal_for_unspecified=nominal_for_unspecified)


def stale(channel, *, observed_at, nominal_for_unspecified=False,
          **values) -> DegradedObservation:
    """A value that was measured once and is now too old to treat as current."""
    if channel not in values:
        raise DegradedObservationRefused(
            f'{channel}: a stale observation must carry the last known value; '
            f'omitting it would be *missing*, which is a different claim')
    return DegradedObservation(readings_by_channel=dict(values),
                               degraded=((channel, 'stale',
                                          f'last observed at {observed_at}'),),
                               observed_at=observed_at,
                               nominal_for_unspecified=nominal_for_unspecified)


def invalid(channel, *, reason, nominal_for_unspecified=False,
            **values) -> DegradedObservation:
    """A sensor reporting a value it cannot honestly stand behind."""
    return DegradedObservation(readings_by_channel=dict(values),
                               degraded=((channel, 'fault', reason),),
                               nominal_for_unspecified=nominal_for_unspecified)


def conflicting(channel_a, channel_b, *, reason, nominal_for_unspecified=False,
                **values) -> DegradedObservation:
    """Two channels that cannot both be true at once.

    Both are marked ``unknown`` rather than one being chosen: picking the more
    convenient of two contradictory readings is how a contradiction becomes a fact.
    """
    for name in (channel_a, channel_b):
        if name not in values:
            raise DegradedObservationRefused(
                f'{name}: a conflicting pair must report both observed values so the '
                f'contradiction is visible rather than hidden by omission')
    return DegradedObservation(readings_by_channel=dict(values),
                               degraded=((channel_a, 'unknown', reason),
                                         (channel_b, 'unknown', reason)),
                               nominal_for_unspecified=nominal_for_unspecified)


def _canonical_sha256(content: dict) -> str:
    """The same canonical digest F01 uses, so the frame validates."""
    import rfc8785
    return hashlib.sha256(rfc8785.dumps(content)).hexdigest()


@dataclass
class MainNodeSimulator:
    """Emit genuine F01 frames for the main node.

    The device owns boot/session/binding identity and its stream sequences, which is
    what lets a reconnect be distinguished from a boot replacement downstream.
    """

    node_id: str
    boot_id: str
    session_id: str
    binding_revision: int = 1
    firmware_version: str = '1.4.0'
    environment: str = 'broker'
    mode: str = 'simulation'
    _sequences: dict = field(default_factory=dict)

    def __post_init__(self):
        if not self.node_id or not self.boot_id or not self.session_id:
            raise NodeRefused(
                'a node needs node_id, boot_id and session_id; without them a reconnect '
                'is indistinguishable from a reboot, which is exactly what G6 must tell '
                'apart')
        self._sequences = {}

    # -- identity transitions ---------------------------------------------- #
    def new_session(self, *, session_id: str) -> None:
        """A session-preserving reconnect: same boot, new session, sequence continues.

        Deliberately does NOT reset the sequences. The accepted F02 contract derives
        gap semantics from the sequence within a stream; resetting it here would
        manufacture a gap and then let a test "discover" it.
        """
        if not session_id:
            raise NodeRefused('a session id is required')
        self.session_id = session_id

    def replace_boot(self, *, boot_id: str, session_id: str) -> None:
        """A boot replacement: new boot, new session, sequences restart from zero.

        This is the only transition that legitimately resets sequences, because the
        device's own counter reset with it.
        """
        if not boot_id or not session_id:
            raise NodeRefused('boot replacement requires a new boot and session id')
        self.boot_id = boot_id
        self.session_id = session_id
        self._sequences = {}

    def next_sequence(self, stream: str) -> int:
        value = self._sequences.get(stream, 0)
        self._sequences[stream] = value + 1
        return value

    # -- frame construction ------------------------------------------------ #
    def _frame(self, *, kind: str, stream: str, body: dict, sequence: Optional[int],
               sent_at: Optional[str], session_override: Optional[str],
               boot_override: Optional[str], revision_override: Optional[int]) -> bytes:
        if stream not in ('telemetry', 'heartbeat', 'receipt', 'result'):
            raise NodeRefused(f'unsupported stream {stream!r}')
        seq = self.next_sequence(stream) if sequence is None else sequence
        if sent_at is None:
            sent_at = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        content = {
            'protocol_version': F01.PROTOCOL_VERSION_V3,
            'mode': self.mode,
            'environment': self.environment,
            'node_id': self.node_id,
            'boot_id': boot_override or self.boot_id,
            'direction': 'up',
            'stream': stream,
            'sequence': seq,
            'event_id': f'{self.boot_id}-{stream}-{seq}',
            'kind': kind,
            'binding_revision': (revision_override if revision_override is not None
                                 else self.binding_revision),
            'sent_at': sent_at,
            'body': body,
        }
        wrapper = {
            'session_id': session_override or self.session_id,
            'content': content,
            'sha256': _canonical_sha256(content),
        }
        return json.dumps(wrapper, separators=(',', ':')).encode('utf-8')

    def telemetry(self, state: HardwareState, *, sequence: Optional[int] = None,
                  sent_at: Optional[str] = None,
                  session_override: Optional[str] = None,
                  boot_override: Optional[str] = None,
                  revision_override: Optional[int] = None) -> bytes:
        body = {'readings': list(state.readings())}
        return self._frame(kind='telemetry', stream='telemetry', body=body,
                           sequence=sequence, sent_at=sent_at,
                           session_override=session_override,
                           boot_override=boot_override,
                           revision_override=revision_override)

    def heartbeat(self, *, status: str = 'online', sequence: Optional[int] = None,
                  sent_at: Optional[str] = None,
                  session_override: Optional[str] = None,
                  boot_override: Optional[str] = None) -> bytes:
        body = {'status': status, 'firmware_version': self.firmware_version}
        return self._frame(kind='heartbeat', stream='heartbeat', body=body,
                           sequence=sequence, sent_at=sent_at,
                           session_override=session_override,
                           boot_override=boot_override,
                           revision_override=None)

    def fault(self, *, message: str, sequence: Optional[int] = None) -> bytes:
        """A local fault report, carried as a heartbeat with a non-online status.

        Kept as a heartbeat rather than a new kind: inventing a wire kind would need an
        F01 change, which is out of scope for CP03.
        """
        return self.heartbeat(status=f'fault:{message}'[:64], sequence=sequence)

    def receive_pump_command(self, receiver, raw, *, now):
        """Apply a simulated command through its durable receiver.

        This local seam is not an authenticated network subscription; integration
        with the existing broker path remains required before enabling F04 stops.
        """
        return receiver.receive(self, raw, now=now)

    # -- honest non-claims ------------------------------------------------- #
    @staticmethod
    def co2_ppm_from_raw(_raw: int) -> float:
        raise NodeRefused(
            'MQ-135 raw ADC cannot be converted to CO2 ppm here: the conversion needs '
            'a calibration curve, temperature and humidity compensation, and a stated '
            'accuracy bound. CP03 has none of those, so it reports raw_adc only')

    @staticmethod
    def ppfd_from_lux(_lux: float) -> float:
        raise NodeRefused(
            'lux cannot be converted to PPFD without a spectrum-weighted factor for '
            'this specific light source; BH1750 reports illuminance only')

    @staticmethod
    def litres_from_pulses(_pulses: int) -> float:
        raise NodeRefused(
            'flow pulses are not delivered water: converting needs the YF-S401 '
            'calibration coefficient and a claim that every pulse crossed the sensor. '
            'Water accounting belongs to the accepted pump simulation')

    @staticmethod
    def tank_percentage(_low: bool, _high: bool) -> float:
        raise NodeRefused(
            'two float switches are discrete at two heights; interpolating between '
            'them into a continuous percentage would invent a level the hardware '
            'cannot report')


def states_from(readings: Iterable[dict]) -> HardwareState:
    """Build a HardwareState from a reading dict, for scenario wiring.

    Missing fields fall back to a benign default so a control can perturb one sensor at
    a time. This is a harness convenience and is never used on the ingest path.
    """
    by_channel = {r['channel_id']: r for r in readings}
    def get(name, default):
        return by_channel.get(name, {}).get('value', default)
    return HardwareState(
        temperature=get('temperature', 21.5),
        humidity=get('humidity', 55.0),
        pressure=get('pressure', 1013.0),
        soil_moisture=get('soil_moisture', 32.0),
        soil_temperature=get('soil_temperature', 19.0),
        soil_ph=get('soil_ph', 6.4),
        soil_ec=get('soil_ec', 1.2),
        soil_nitrogen=get('soil_nitrogen', 45.0),
        soil_phosphorus=get('soil_phosphorus', 22.0),
        soil_potassium=get('soil_potassium', 180.0),
        illuminance=get('illuminance', 12000.0),
        raw_adc=get('raw_adc', 410),
        flow_pulses=get('flow_pulses', 0),
        float_low=bool(get('float_low', 0)),
        float_high=bool(get('float_high', 0)),
    )


#: A nominal healthy observation, used by scenario wiring and by the controls.
NOMINAL = HardwareState(
    temperature=21.5, humidity=55.0, pressure=1013.0,
    soil_moisture=32.0, soil_temperature=19.0, soil_ph=6.4, soil_ec=1.2,
    soil_nitrogen=45.0, soil_phosphorus=22.0, soil_potassium=180.0,
    illuminance=12000.0, raw_adc=410, flow_pulses=0,
    float_low=False, float_high=False)


class PumpReceiverRefused(NodeRefused):
    """A simulated device command failed an identity or safety predicate."""


class SyntheticMeasurementSource:
    """Server-provisioned reader for one local simulation sensor journal.

    This is not F02 authority or a physical sensor. The broker enrollment must
    explicitly bind this reader; a wire claim cannot configure or choose it.
    """
    def __init__(self, *, receiver, node):
        if type(receiver) is not DurablePumpReceiver or type(node) is not MainNodeSimulator:
            raise PumpReceiverRefused('a provisioned simulation receiver is required')
        self._receiver=receiver
        self._node=node
        with receiver._connect() as c:
            receiver._check(c,node)
            try:
                row=c.execute('SELECT rate FROM synthetic_flow_config WHERE singleton=1').fetchone()
            except Exception as exc:
                raise PumpReceiverRefused('synthetic source is not provisioned') from exc
            if row is None: raise PumpReceiverRefused('synthetic source is not provisioned')
            self._identity=hashlib.sha256(json.dumps([*receiver.identity,row['rate']],separators=(',',':')).encode()).hexdigest()

    def verify(self, *, node_id, environment, resource_key, operation_id, run_command_id, stop_command_id, version, raw):
        r=self._receiver; node=self._node
        if (node_id,environment,resource_key)!=(node.node_id,node.environment,r.identity[-1]):
            raise PumpReceiverRefused('enrolled synthetic source identity mismatch')
        with r._connect() as c:
            r._check(c,node)
            record=c.execute('SELECT * FROM synthetic_flow_frames WHERE operation_id=?',(operation_id,)).fetchone()
            config=c.execute('SELECT rate FROM synthetic_flow_config WHERE singleton=1').fetchone()
            if record is None or config is None or (record['run_command_id'],record['stop_command_id'],record['owner_version']) != (run_command_id,stop_command_id,version):
                raise PumpReceiverRefused('synthetic source frame or lineage unavailable')
            identity=hashlib.sha256(json.dumps([*r.identity,config['rate']],separators=(',',':')).encode()).hexdigest()
            if identity!=self._identity or bytes(record['frame'])!=raw:
                raise PumpReceiverRefused('synthetic source frame or configuration mismatch')
        exact=r.synthetic_operation_evidence(node,run_command_id=run_command_id,stop_command_id=stop_command_id,operation_version=version)
        if exact!=raw:
            raise PumpReceiverRefused('synthetic source history does not match frame')
        return self._identity


class DurablePumpReceiver:
    """SQLite-backed, simulation-only command executor for ONE configured pump.

    `create=True` is a trusted explicit provisioning action, never an automatic
    recovery fallback. Reopen requires the same node/boot/session/binding and
    resource; a replacement identity fails closed pending reviewed recovery. This
    class has no network subscription and does not authenticate the sender. The
    caller must establish transport origin before using it; F04 stop gates stay closed.
    No real relay or actuator is accessed.
    """

    _DDL = (
        "CREATE TABLE device_meta (singleton INTEGER PRIMARY KEY CHECK(singleton=1), node TEXT NOT NULL, boot TEXT NOT NULL, session TEXT NOT NULL, binding INTEGER NOT NULL, environment TEXT NOT NULL, resource TEXT NOT NULL, highwater TEXT, last_sequence INTEGER NOT NULL, ack_sequence INTEGER NOT NULL, result_sequence INTEGER NOT NULL)",
        "CREATE TABLE device_pump (singleton INTEGER PRIMARY KEY CHECK(singleton=1), operation_id TEXT, run_version INTEGER, state TEXT NOT NULL CHECK(state IN ('idle','running','stopped','failed')), started_at TEXT, deadline TEXT)",
        "CREATE TABLE device_operations (operation_id TEXT PRIMARY KEY NOT NULL, run_version INTEGER NOT NULL, state TEXT NOT NULL, started_at TEXT NOT NULL, ended_at TEXT)",
        "CREATE TABLE device_commands (command_id TEXT PRIMARY KEY NOT NULL, digest TEXT NOT NULL, operation_id TEXT NOT NULL, intent TEXT NOT NULL, executed_at TEXT NOT NULL, ack BLOB NOT NULL, result BLOB NOT NULL)",
    )

    def __init__(self, *, path, node, resource_key, create=False, synthetic_flow_ml_per_min=None):
        import os
        import sqlite3
        from pathlib import Path
        if node.mode != 'simulation' or not isinstance(resource_key, str) or not resource_key:
            raise PumpReceiverRefused('a simulation node and exact pump resource are required')
        if type(node.binding_revision) is not int or node.binding_revision < 1:
            raise PumpReceiverRefused('binding revision must be a positive integer')
        if synthetic_flow_ml_per_min is not None:
            import math
            if (not create or type(synthetic_flow_ml_per_min) not in (int,float) or
                    not math.isfinite(synthetic_flow_ml_per_min) or not 0 < synthetic_flow_ml_per_min <= 1000000):
                raise PumpReceiverRefused('synthetic flow must be finite, positive and provisioned at creation')
        self.path = Path(path)
        self.identity = (node.node_id, node.boot_id, node.session_id, node.binding_revision,
                         node.environment, resource_key)
        if create:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except OSError as exc:
                raise PumpReceiverRefused('device store must be newly provisioned') from exc
            os.close(fd)
            with closing(sqlite3.connect(self.path)) as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                for ddl in self._DDL:
                    conn.execute(ddl)
                conn.execute('INSERT INTO device_meta VALUES (1,?,?,?,?,?,?,NULL,-1,0,0)', self.identity)
                conn.execute("INSERT INTO device_pump VALUES (1,NULL,NULL,'idle',NULL,NULL)")
                if synthetic_flow_ml_per_min is not None:
                    rate=synthetic_flow_ml_per_min
                    conn.execute('CREATE TABLE synthetic_flow_config (singleton INTEGER PRIMARY KEY CHECK(singleton=1), rate REAL NOT NULL)')
                    conn.execute('CREATE TABLE synthetic_flow_samples (command_id TEXT PRIMARY KEY, operation_id TEXT NOT NULL, boundary TEXT NOT NULL, observed_at TEXT NOT NULL, rate REAL NOT NULL)')
                    conn.execute('CREATE TABLE synthetic_flow_frames (operation_id TEXT PRIMARY KEY, run_command_id TEXT NOT NULL, stop_command_id TEXT NOT NULL, owner_version INTEGER NOT NULL, frame BLOB NOT NULL)')
                    conn.execute('INSERT INTO synthetic_flow_config VALUES (1,?)',(float(rate),))
                    for table in ('synthetic_flow_config','synthetic_flow_samples','synthetic_flow_frames'):
                        for action in ('UPDATE','DELETE'):
                            conn.execute(f"CREATE TRIGGER {table}_no_{action.lower()} BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT,'synthetic flow history immutable'); END")
        elif synthetic_flow_ml_per_min is not None:
            raise PumpReceiverRefused('synthetic flow configuration is fixed at provisioning')
        elif not self.path.is_file():
            raise PumpReceiverRefused('device store absent; recovery is not automatic')
        with self._connect() as conn:
            self._check(conn, node)

    @contextmanager
    def _connect(self):
        import sqlite3
        try:
            # Never manufacture a fresh empty store during restart/recovery.
            conn = sqlite3.connect(self.path.absolute().as_uri() + '?mode=rw', uri=True, timeout=10)
        except sqlite3.Error as exc:
            raise PumpReceiverRefused('device store unavailable; recovery required') from exc
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA synchronous=FULL')
        conn.execute('PRAGMA busy_timeout=10000')
        with closing(conn), conn:
            yield conn

    def _check(self, conn, node):
        import sqlite3
        if (node.mode != 'simulation' or
                (node.node_id, node.boot_id, node.session_id, node.binding_revision,
                 node.environment, self.identity[-1]) != self.identity):
            raise PumpReceiverRefused('node identity changed; explicit recovery required')
        try:
            schema = {r['name']: r['sql'] for r in conn.execute(
                "SELECT name,sql FROM sqlite_master WHERE type='table' AND name LIKE 'device_%'")}
            expected = {ddl.split()[2]: ddl for ddl in self._DDL}
            if schema != expected:
                raise PumpReceiverRefused('device store schema is missing or incompatible')
            meta = conn.execute('SELECT * FROM device_meta WHERE singleton=1').fetchone()
            state = conn.execute('SELECT * FROM device_pump WHERE singleton=1').fetchone()
            if meta is None or state is None or tuple(meta[k] for k in
                    ('node','boot','session','binding','environment','resource')) != self.identity:
                raise PumpReceiverRefused('device store identity or state is missing')
            return meta, state
        except sqlite3.DatabaseError as exc:
            raise PumpReceiverRefused('device store is unreadable') from exc

    @staticmethod
    def _instant(now):
        if not isinstance(now, datetime) or now.utcoffset() is None:
            raise PumpReceiverRefused('trusted aware clock is required')
        try:
            return now.astimezone(timezone.utc)
        except (ValueError, OverflowError) as exc:
            raise PumpReceiverRefused('clock is not representable') from exc

    @staticmethod
    def _iso(instant):
        return instant.isoformat().replace('+00:00', 'Z')

    def _observe(self, conn, meta, state, now):
        now = self._instant(now)
        high = meta['highwater']
        if high and now < datetime.fromisoformat(high.replace('Z', '+00:00')):
            raise PumpReceiverRefused('device clock regressed')
        ts = self._iso(now)
        conn.execute('UPDATE device_meta SET highwater=? WHERE singleton=1', (ts,))
        if state['state'] == 'running' and now >= datetime.fromisoformat(state['deadline'].replace('Z', '+00:00')):
            conn.execute("UPDATE device_pump SET state='failed' WHERE singleton=1")
            conn.execute("UPDATE device_operations SET state='failed', ended_at=? WHERE operation_id=?",
                         (ts, state['operation_id']))
            state = conn.execute('SELECT * FROM device_pump WHERE singleton=1').fetchone()
        return now, ts, state

    def _result_frame(self, node, command, *, kind, seq, at):
        import rfc8785
        body = {'command_id': command.body.command_id, 'command_sha256': command.content_sha256}
        if kind == 'ack':
            body['status'] = 'received'
        else:
            running = command.body.intent == 'run'
            body.update({'resource_type':'pump', 'resource_key':command.body.resource.resource_key,
                'outcome':'completed', 'observed_at':at, 'result_kind':'pump_run' if running else 'pump_stop',
                'evidence':{'source':'f04-main-simulator', 'quality':'good',
                    'reported_state':'running' if running else 'stopped', 'evidence_timestamp':at,
                    'provenance':'synthetic_fixture', 'synthetic':True}})
        content = {'protocol_version':F01.PROTOCOL_VERSION_V3, 'mode':'simulation',
            'environment':node.environment, 'node_id':node.node_id, 'boot_id':node.boot_id,
            'direction':'up', 'stream':kind, 'sequence':seq,
            'event_id':f'device-{kind}-{seq}', 'kind':kind, 'binding_revision':node.binding_revision,
            'sent_at':at, 'body':body}
        wrapper = {'session_id':node.session_id, 'content':content, 'sha256':_canonical_sha256(content)}
        raw = rfc8785.dumps(wrapper)
        validated = F01.validate_message(raw, expected_deployment=F01.Deployment('simulation', node.environment),
                                         expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        F01.correlate_command_claims(command, validated)
        return raw

    def receive(self, node, raw, *, now):
        from datetime import timedelta
        import sqlite3
        try:
            command = F01.validate_message(raw, expected_deployment=F01.Deployment('simulation', node.environment),
                                           expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        except (F01.ContractRejected, ValueError, TypeError) as exc:
            raise PumpReceiverRefused('invalid simulation command frame') from exc
        body = command.body
        if (command.kind != 'command' or command.direction != 'down' or
                not isinstance(body, F01.CommandV2) or body.resource.resource_type != 'pump' or
                body.resource.resource_key != self.identity[-1] or
                (command.node_id, command.boot_id, command.session_id, command.binding_revision) !=
                (node.node_id, node.boot_id, node.session_id, node.binding_revision)):
            raise PumpReceiverRefused('command target, session, binding or resource mismatch')
        with self._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            meta, state = self._check(conn, node)
            now, ts, state = self._observe(conn, meta, state, now)
            def refuse(message):
                # Persist the trusted time high-water and any protective timeout.
                conn.commit()
                raise PumpReceiverRefused(message)
            expiry = datetime.fromisoformat(body.expires_at.replace('Z', '+00:00')).astimezone(timezone.utc)
            if now >= expiry:
                refuse('command expired')
            previous = conn.execute('SELECT * FROM device_commands WHERE command_id=?', (body.command_id,)).fetchone()
            if previous is not None:
                if previous['digest'] != command.content_sha256:
                    refuse('command identity conflicts with prior content')
                if previous['operation_id'] != body.operation_id or previous['intent'] != body.intent:
                    refuse('stored replay identity is inconsistent')
                try:
                    stored_ack = F01.validate_message(bytes(previous['ack']),
                        expected_deployment=F01.Deployment('simulation', node.environment),
                        expected_protocol_version=F01.PROTOCOL_VERSION_V3)
                    stored_result = F01.validate_message(bytes(previous['result']),
                        expected_deployment=F01.Deployment('simulation', node.environment),
                        expected_protocol_version=F01.PROTOCOL_VERSION_V3)
                    F01.correlate_command_claims(command, stored_ack)
                    F01.correlate_command_claims(command, stored_result)
                    if (stored_ack.kind != 'ack' or stored_result.kind != 'result' or
                            stored_result.body.observed_at != previous['executed_at'] or
                            stored_result.body.evidence.reported_state != ('running' if body.intent == 'run' else 'stopped')):
                        refuse('stored replay evidence is inconsistent')
                except (F01.ContractRejected, ValueError, TypeError, AttributeError) as exc:
                    raise PumpReceiverRefused('stored replay evidence is invalid') from exc
                return {'duplicate':True, 'ack':bytes(previous['ack']), 'result':bytes(previous['result']),
                        'executed_at':previous['executed_at']}
            if command.sequence <= meta['last_sequence']:
                refuse('command sequence is stale or reordered')
            if body.intent == 'run':
                if state['state'] == 'running':
                    refuse('a pump operation is already active')
                if conn.execute('SELECT 1 FROM device_operations WHERE operation_id=?', (body.operation_id,)).fetchone():
                    refuse('a prior operation identity cannot be reused')
                try:
                    deadline = self._iso(now + timedelta(seconds=body.parameters.authorized_runtime_s))
                except (OverflowError, ValueError, TypeError) as exc:
                    raise PumpReceiverRefused('run deadline is not representable') from exc
                conn.execute("UPDATE device_pump SET operation_id=?,run_version=?,state='running',started_at=?,deadline=? WHERE singleton=1",
                             (body.operation_id, body.operation_version, ts, deadline))
                conn.execute("INSERT INTO device_operations VALUES (?,?, 'running',?,NULL)",
                             (body.operation_id, body.operation_version, ts))
            elif body.intent == 'stop':
                # This comparison and effect share the same IMMEDIATE transaction.
                # Device run version and later stop version are different facts.
                if (state['state'] != 'running' or state['operation_id'] != body.operation_id or
                        body.operation_version <= state['run_version']):
                    refuse('stop does not match the active original operation and newer version')
                conn.execute("UPDATE device_pump SET state='stopped' WHERE singleton=1")
                conn.execute("UPDATE device_operations SET state='stopped',ended_at=? WHERE operation_id=?",
                             (ts, body.operation_id))
            else:
                refuse('unsupported simulated pump intent')
            # A separate optional synthetic sensor observes the execution boundary.
            # Sensor faults cannot prevent an otherwise-authorized STOP; incomplete
            # samples make subsequent measurement unavailable instead.
            conn.execute('SAVEPOINT synthetic_sensor')
            try:
                present=conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='synthetic_flow_config'").fetchone()
                if present:
                    configured=conn.execute('SELECT rate FROM synthetic_flow_config WHERE singleton=1').fetchone()
                    if configured is not None:
                        conn.execute('INSERT INTO synthetic_flow_samples VALUES (?,?,?,?,?)',
                            (body.command_id,body.operation_id,body.intent,ts,configured['rate']))
                conn.execute('RELEASE synthetic_sensor')
            except sqlite3.Error:
                conn.execute('ROLLBACK TO synthetic_sensor')
                conn.execute('RELEASE synthetic_sensor')
            ack = self._result_frame(node, command, kind='ack', seq=meta['ack_sequence'], at=ts)
            result = self._result_frame(node, command, kind='result', seq=meta['result_sequence'], at=ts)
            conn.execute('INSERT INTO device_commands VALUES (?,?,?,?,?,?,?)',
                         (body.command_id, command.content_sha256, body.operation_id, body.intent, ts, ack, result))
            conn.execute('UPDATE device_meta SET last_sequence=?,ack_sequence=ack_sequence+1,result_sequence=result_sequence+1 WHERE singleton=1',
                         (command.sequence,))
            return {'duplicate':False, 'ack':ack, 'result':result, 'executed_at':ts}

    def synthetic_operation_evidence(self, node, *, run_command_id, stop_command_id, operation_version):
        """Return a durable F01 measurement from the separately configured synthetic sensor.

        Samples are committed with actual receiver execution boundaries. They are a
        simulated constant-rate model, not physical sensor or calibration evidence.
        This producer does not authorize or perform any owner accounting.
        """
        import math
        import rfc8785
        if type(operation_version) is not int or operation_version < 1:
            raise PumpReceiverRefused('operation version required')
        with self._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            self._check(conn,node)
            try:
                run=conn.execute('SELECT * FROM device_commands WHERE command_id=?',(run_command_id,)).fetchone()
                stop=conn.execute('SELECT * FROM device_commands WHERE command_id=?',(stop_command_id,)).fetchone()
                samples=conn.execute('SELECT * FROM synthetic_flow_samples WHERE command_id IN (?,?)',
                                     (run_command_id,stop_command_id)).fetchall()
                config=conn.execute('SELECT rate FROM synthetic_flow_config WHERE singleton=1').fetchone()
            except Exception as exc:
                raise PumpReceiverRefused('synthetic measurement history unavailable') from exc
            if run is None or stop is None or config is None or len(samples)!=2:
                raise PumpReceiverRefused('synthetic measurement history incomplete')
            by_command={r['command_id']:r for r in samples}
            a,b=by_command.get(run_command_id),by_command.get(stop_command_id)
            op=conn.execute('SELECT * FROM device_operations WHERE operation_id=?',(run['operation_id'],)).fetchone()
            if (a is None or b is None or op is None or run['intent']!='run' or stop['intent']!='stop' or
                run['operation_id']!=stop['operation_id'] or op['state']!='stopped' or
                (a['boundary'],b['boundary'])!=('run','stop') or
                (a['operation_id'],b['operation_id'])!=(run['operation_id'],run['operation_id']) or
                (a['observed_at'],b['observed_at'])!=(run['executed_at'],stop['executed_at']) or
                (op['started_at'],op['ended_at'])!=(run['executed_at'],stop['executed_at']) or
                a['rate']!=config['rate'] or b['rate']!=config['rate'] or
                not math.isfinite(config['rate']) or config['rate']<=0):
                raise PumpReceiverRefused('synthetic measurement history contradicts execution')
            # Revalidate the exact committed evidence, not only mutable metadata.
            for row in (run,stop):
                msg=F01.validate_message(bytes(row['result']),expected_deployment=F01.Deployment('simulation',node.environment),
                                         expected_protocol_version=F01.PROTOCOL_VERSION_V3)
                if (msg.body.command_id,msg.body.command_sha256,msg.body.observed_at,msg.body.evidence.reported_state)!=                   (row['command_id'],row['digest'],row['executed_at'],'running' if row['intent']=='run' else 'stopped'):
                    raise PumpReceiverRefused('receiver evidence inconsistent')
            start=datetime.fromisoformat(run['executed_at'].replace('Z','+00:00'))
            end=datetime.fromisoformat(stop['executed_at'].replace('Z','+00:00'))
            duration=(end-start).total_seconds()
            if duration<=0: raise PumpReceiverRefused('synthetic measurement interval is empty')
            existing=conn.execute('SELECT * FROM synthetic_flow_frames WHERE operation_id=?',(run['operation_id'],)).fetchone()
            if existing is not None:
                if (existing['run_command_id'],existing['stop_command_id'],existing['owner_version']) != (run_command_id,stop_command_id,operation_version):
                    raise PumpReceiverRefused('synthetic measurement identity conflicts')
                saved=bytes(existing['frame'])
                previous=F01.validate_message(saved,expected_deployment=F01.Deployment('simulation',node.environment),
                                              expected_protocol_version=F01.PROTOCOL_VERSION_V3)
                measured=previous.body.evidence
                if (previous.kind!='operation_evidence' or previous.body.operation_id!=run['operation_id'] or
                    previous.body.operation_version!=operation_version or previous.body.observed_at!=stop['executed_at'] or
                    measured.delivered_ml!=config['rate']*duration/60.0 or measured.flow_ml_per_min!=config['rate'] or
                    measured.execution_duration_s!=duration or measured.synthetic is not True):
                    raise PumpReceiverRefused('stored synthetic measurement conflicts with history')
                return saved
            # Constant configured flow is integrated over the two observed
            # boundaries; no dose, reservation, ACK, or network time is read.
            volume=config['rate'] * duration / 60.0
            event='synthetic-flow-'+hashlib.sha256((run_command_id+':'+stop_command_id).encode()).hexdigest()[:32]
            content={'protocol_version':F01.PROTOCOL_VERSION_V3,'mode':'simulation','environment':node.environment,
                'node_id':node.node_id,'boot_id':node.boot_id,'direction':'up','stream':'operation_evidence',
                'sequence':conn.execute('SELECT count(*) FROM synthetic_flow_frames').fetchone()[0],'event_id':event,'kind':'operation_evidence','binding_revision':node.binding_revision,
                'sent_at':stop['executed_at'],'body':{'operation_id':run['operation_id'],
                'operation_version':operation_version,'resource_type':'pump','resource_key':self.identity[-1],
                'observed_at':stop['executed_at'],'evidence':{'source':'synthetic-flow-'+node.node_id,
                'quality':'ok','delivered_ml':volume,'flow_ml_per_min':config['rate'],
                'execution_duration_s':duration,'evidence_timestamp':stop['executed_at'],
                'calibration_provenance':'synthetic_fixture','synthetic':True}}}
            raw=json.dumps({'session_id':node.session_id,'content':content,
                'sha256':hashlib.sha256(rfc8785.dumps(content)).hexdigest()},separators=(',',':')).encode()
            F01.validate_message(raw,expected_deployment=F01.Deployment('simulation',node.environment),
                                 expected_protocol_version=F01.PROTOCOL_VERSION_V3)
            conn.execute('INSERT INTO synthetic_flow_frames VALUES (?,?,?,?,?)',
                         (run['operation_id'],run_command_id,stop_command_id,operation_version,raw))
            return raw

    def historical_evidence(self, node, *, command_id):
        """Read committed evidence without accepting or replaying a command.

        This does not authorize publication or establish current owner authority.
        It permits inspection after expiry; no command effect or clock is advanced.
        """
        with self._connect() as conn:
            self._check(conn, node)
            row = conn.execute('SELECT * FROM device_commands WHERE command_id=?', (command_id,)).fetchone()
            if row is None:
                raise PumpReceiverRefused('no committed evidence for command')
            try:
                ack = F01.validate_message(bytes(row['ack']),
                    expected_deployment=F01.Deployment('simulation', node.environment),
                    expected_protocol_version=F01.PROTOCOL_VERSION_V3)
                result = F01.validate_message(bytes(row['result']),
                    expected_deployment=F01.Deployment('simulation', node.environment),
                    expected_protocol_version=F01.PROTOCOL_VERSION_V3)
                if (ack.kind != 'ack' or result.kind != 'result' or
                        any((m.node_id, m.boot_id, m.session_id, m.binding_revision) !=
                            (node.node_id, node.boot_id, node.session_id, node.binding_revision)
                            for m in (ack, result)) or
                        any((m.body.command_id, m.body.command_sha256) != (command_id, row['digest'])
                            for m in (ack, result)) or
                        result.body.observed_at != row['executed_at'] or
                        result.body.evidence.reported_state != ('running' if row['intent'] == 'run' else 'stopped')):
                    raise PumpReceiverRefused('stored historical evidence is inconsistent')
            except (F01.ContractRejected, ValueError, TypeError, AttributeError) as exc:
                raise PumpReceiverRefused('stored historical evidence is invalid') from exc
            return {'historical':True, 'executed_at':row['executed_at'],
                    'ack':bytes(row['ack']), 'result':bytes(row['result'])}

    def snapshot(self, node, *, now):
        with self._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            meta, state = self._check(conn, node)
            _, _, state = self._observe(conn, meta, state, now)
            return dict(state)

    def protection_tick(self, node, *, now):
        """Apply any due persisted deadline, without command or snapshot traffic."""
        with self._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            meta, state = self._check(conn, node)
            _, _, state = self._observe(conn, meta, state, now)
            return state['state']

    def protective_fail(self, node, *, now):
        with self._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            meta, state = self._check(conn, node)
            _, ts, state = self._observe(conn, meta, state, now)
            if state['state'] == 'running':
                conn.execute("UPDATE device_pump SET state='failed' WHERE singleton=1")
                conn.execute("UPDATE device_operations SET state='failed',ended_at=? WHERE operation_id=?",
                             (ts, state['operation_id']))
            return {'state':'failed' if state['state'] == 'running' else state['state']}
