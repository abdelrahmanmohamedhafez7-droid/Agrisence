# G3 — Main ESP32 Node Simulator

**Gate:** G3 of F04 CP03 — continuous device lifecycle
**Status:** `GATE_PASSED_WITH_ONE_MEASURED_CORRECTION`
**Scope:** one simulated ESP32-WROOM-32 main node emitting real F01 v3 telemetry
into the real broker → plugin → verifier → `Gateway.ingest` → F02 path.

> Development gate. `PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`,
> `FULL_RUNTIME_QUALIFICATION_PENDING=true`, `G4_G8_REMAINING=true`.

---

## 1. What was built

| Artifact | Purpose |
|---|---|
| `iot/f04_main_node.py` | `MainNodeSimulator`, `HardwareState`, `SUPPORTED_CHANNELS`, `NOMINAL`, `states_from` |
| `tests/test_f04_main_node.py` | 9 controls: `G3_a`–`G3_i` (7 isolated, 2 real-broker) |

The node models the board that actually exists in
`docs/M3/OWNER_HARDWARE_INVENTORY_V2.json` — ESP32-WROOM-32 (HW-620) with BME280
(HW-611), ZTS-3002 7-in-1 soil probe (HW-615), BH1750 (HW-616), MQ-135 (HW-614),
YF-S401 flow meter (HW-612) and the float-switch pair (HW-613).

### Channel vocabulary — 15 channels, fixed units

```
temperature  humidity  pressure        <- HW-611 BME280
soil_moisture soil_temperature soil_ph soil_ec
soil_nitrogen soil_phosphorus soil_potassium   <- HW-615 ZTS-3002 (one probe, 7 values)
illuminance                            <- HW-616 BH1750
raw_adc                                <- HW-614 MQ-135
flow_pulses                            <- HW-612 YF-S401
float_low  float_high                  <- HW-613 float pair
```

The unit for each channel is a constant in `_FIXED_UNITS`; the *value* is the only
caller-supplied part. Float switches serialize as `0`/`1` with unit `bool`, never as
a percentage.

## 2. The four forbidden conversions are refused, not approximated

Each is a `@staticmethod` that raises `NodeRefused` with the specific reason it
cannot be honest here. They exist so no future caller can quietly add a conversion
and have it look supported.

| Refusal | Reason recorded in code |
|---|---|
| `co2_ppm_from_raw` | needs a calibration curve + T/RH compensation + stated accuracy bound |
| `ppfd_from_lux` | needs a spectrum-weighted factor for *this* light source |
| `litres_from_pulses` | needs the YF-S401 coefficient + a claim every pulse crossed the sensor |
| `tank_percentage` | two floats are discrete at two heights; interpolating invents a level |

## 3. Results

```
tests/test_f04_main_node.py ......... 9 passed in 38.04s     (broker environment)
tests/test_f04_main_node.py .......   7 passed, 2 skipped     (no broker: skips, never passes)
```

The two real-broker controls **skip** when `F04_MOSQUITTO` is absent, and say so in
the skip reason (`broker-dependent control not executed (recorded as a skip, never
as a pass)`). They are not silently reported as green.

### Population accounting at the G3 candidate

Measurements, each with its exact selection recorded — carried evidence is **not**
relabelled as fresh.

| Set | Selection | Result |
|---|---|---|
| F04 isolated, historical | the 11 pre-existing F04 modules, no broker | **153 passed**, 18 skipped — byte-identical to the published 153 |
| F04 isolated, + G2 + G3 | the above + `_continuous_runtime` + `_main_node` | 162 passed, 24 skipped |
| G2 module | `test_f04_continuous_runtime.py` (broker) | 6 passed — published figure preserved |
| G3 module | `test_f04_main_node.py` (broker) | 9 passed |
| All F04 modules | whole `tests/` filtered to F04, broker environment | 231 passed |

Default repository database **absent** after every run; **0** surviving mosquitto
processes.

| Control | Claims | Result |
|---|---|---|
| `G3_a` | MQ-135 raw ADC is never reported as CO2 ppm | PASS |
| `G3_b` | lux is never reported as PPFD | PASS |
| `G3_c` | flow pulses are never reported as delivered water | PASS |
| `G3_d` | two float switches are never a tank percentage | PASS |
| `G3_e` | reconnect continues the stream sequence; boot replacement resets it | PASS |
| `G3_f` | every emitted channel has a fixed unit; caller units discarded | PASS |
| `G3_g` | the emitted frame validates against the frozen F01 v3 contract | PASS |
| `G3_h` | a nominal 15-channel observation is **admitted into real F02** | PASS |
| `G3_i` | a node claiming another node's identity is refused | PASS |

`G3_h` is the load-bearing one: it publishes real node bytes to
`agrisense/up/n` over mutually authenticated TLS, and requires
`counters.ingress_admitted >= 1` — i.e. the frame passed F01 structure, F02
authority, the **15-channel grant**, and produced a durable `iot_ingest_attempt`.

## 4. Corrections found by running, not by assuming

Three defects were caught only because the controls were executed. All are recorded
because a claimed-but-unverified simulator would have carried them into G4.

**(1) Wrong envelope — `measurement` at the top level.** The first draft emitted
measurements at the frame root. F01 requires them nested under
`body.readings`, inside a `{session_id, content, sha256}` wrapper. Measured
refusal: `ContractRejected measurement: missing or unknown fields`.

**(2) Missing required measurement fields.** F01 requires exactly
`channel_id, value, unit, quality, observed_at, provenance` and rejects both
missing *and* unknown fields. `observed_at` and `provenance` were absent.

**(3) The binding granted one channel but the node reported fifteen.** Ingest
refuses a reading whose channel is not currently granted — measured sub-reason
`not_authorized / channel not currently granted`. The provisional fix bound only
`temp`, which would have made G3_h pass while never exercising the grant for the
other fourteen channels. It now binds all 15 using the **real** inventory refs.

> Inventory refs are validated by the registry against
> `docs/M3/OWNER_HARDWARE_INVENTORY_V2.json` **and its sha256**
> (`8c6f3c2c…adbf`). Invented refs such as `HW-611-BME280` are rejected with
> `ProvisioningError`. The control therefore uses real component ids, and the
> grant cannot be widened with a fabricated inventory.

## 5. Mutation matrix

Every guard was mutated and the mutation killed by a control. The matrix is the
evidence that the controls constrain the code rather than merely passing it.

| # | Mutation | Killed by | Result |
|---|---|---|---|
| M1 | `co2_ppm_from_raw` returns `float(raw)` | `G3_a` | KILLED |
| M2 | `ppfd_from_lux` returns `lux * 0.0185` | `G3_b` | KILLED |
| M3 | `litres_from_pulses` returns `pulses / 450.0` | `G3_c` | KILLED |
| M4 | `tank_percentage` returns `0.0 / 100.0` from the floats | `G3_d` | KILLED |
| M5 | session-preserving reconnect resets the sequences | `G3_e` | KILLED |
| M6 | boot replacement preserves the sequences | `G3_e` | KILLED |
| M7 | caller-supplied unit is carried through `states_from` to the wire | `G3_f` | KILLED |

### A survivor, and what it taught

An unreachable mutation was tried first — a `unit_override` attribute honoured at
emit time, which nothing sets. It **survived**, correctly: an unreachable mutation
proves nothing about a reachable attack. G3_f was then strengthened to attack the
*real* relabel surface, the scenario harness, and M7 (a coherent 4-edit mutation
that both carries the caller unit and honours it) was **KILLED**.

Two further properties were added to G3_f while doing this:

- the nominal frame must cover **every** supported channel (`seen ==
  set(SUPPORTED_CHANNELS)`), so a channel cannot be omitted and thereby keep its
  unit lock unexercised;
- an unknown channel is **dropped** by `states_from` rather than given a slot, so
  `co2_ppm` can never reach the wire. Note this is a drop, not an exception — the
  original assertion expected `pytest.raises` and failed, and the assertion was
  corrected to the property that actually holds rather than the code being bent to
  match the test.

### Mutation-hygiene incident (recorded, not hidden)

During M7's first attempt the restore step copied back an **already-mutated** file,
leaving `states_from` returning `None`. The next full run failed
(`AttributeError: 'NoneType' object has no attribute 'readings'`) rather than
silently passing, which is what caught it. The source was reverted, a residual
`_smuggled` line was found and removed by trace scan, and a pristine copy was
preserved at `/home/user/recovery/f04_main_node.PRISTINE.py`. The final module
sha256 equals the pristine sha256:

```
8a4452f376a819f2f439fd7e65e28d27dc07df26774e7155ece0ca88e2972a7d
```

Lesson applied for the remaining gates: snapshot the pristine file *before*
mutating, and verify restoration by sha256 rather than by assuming `cp` ran.

## 6. Non-claims

- The node is a **simulator**. No physical sensor was read; no ESP32 was flashed.
- `raw_adc`, `float_low`/`float_high` and `flow_pulses` are **raw or discrete
  hardware facts**. No CO2 ppm, PPFD, litre or tank-percentage claim is made.
- Values are synthetic constants. Agreement with a real sensor's behaviour is not
  claimed and was not measured.
- `G3_h` proves a *durable ingest attempt* exists after admission. It does not
  by itself prove the two-window independence required at G4, nor reconnect
  durability (G6).
