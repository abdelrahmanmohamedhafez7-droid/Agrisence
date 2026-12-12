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
