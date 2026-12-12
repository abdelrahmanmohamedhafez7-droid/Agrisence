# P3-04-R2-R1 — One effective sensor-state projection

`engineering_gui/src/domain/sensorState.js` is the single definition point for:

- `SENSOR_SCENARIOS` and `scenarioNoteFor()`;
- `readingsForScenario()`, which keeps all fifteen channel identities in every
  scenario and preserves `null` for absence;
- `applySensorOverrides()`, which renders a cleared override (`null` or
  `undefined`) as `missing` and never as good-quality null;
- `projectSensorState()`, which emits baseline value, baseline quality,
  effective value, effective quality, local-override status, provenance,
  synthetic marker, timestamp and freshness as separate fields.

`pages/sensors.js` imports the same functions for rendering. `viewState.js`
imports `projectSensorState()`; its former private projection was removed so
the snapshot and the page cannot diverge. `main.js` imports
`readingsForScenario()` and passes the result to `buildViewState()` inside the
real Download handler.

Quality and freshness follow the effective state: a cleared override is
`missing`, and its freshness is `unknown` rather than inherited from the
baseline reading. A numeric edit of a good baseline becomes `good`; an edit of
an `invalid` or `conflicting` baseline keeps that quality. `null`, `zero` and
`false` remain distinct because absence is tested with `=== null` /
`=== undefined`, never truthiness.

## Preserved channel semantics

| Scenario | Channel | Rendered and exported state |
| --- | --- | --- |
| nominal | `flow_pulses` | value `128`, quality `good` |
| missing | `flow_pulses` | value `null`, quality `missing`, timestamp `null` |
| stale | `float_high` | value retained, freshness `stale` |
| invalid | `soil_moisture` | value `148.0`, quality `invalid` |
| fault | `float_low` | value `null`, quality `unknown`, no usable value claimed |
| conflicting | `temperature` | value `25.4`, quality `conflict`, no winner chosen |
