# P3-04-R2-R1 — Defect and bounded scope

## Defect

`downloadExport()` in `engineering_gui/src/main.js` built a view state that
passed the snapshot, scenario, journey, overrides and operational selections,
but not `sensorScenario`. `buildViewState()` therefore fell back to
`input.readings ?? scenario?.readings ?? []`; the journey fixture carries no
readings, so the export serialised journey-fixture data instead of the readings
Sensor Studio was displaying.

Reproduced against the committed `MockSource`:

- all six scenarios (nominal, missing, stale, invalid, fault, conflicting)
  displayed fifteen records each, while the export contained six;
- `flow_pulses` was omitted entirely, including the nominal value of 128 and
  the missing scenario's explicit `null`;
- clearing a local override exported `value: null, quality: "good",
  status: "good"`, while the page rendered the channel as missing.

The defect is in the application invocation, not in the exporter. Unit tests
that injected readings directly into `buildExportPayload()` could pass while
the real Download control remained broken; that verification strategy is not
accepted as closure.

## Scope

- One shared, pure sensor-state projection used by Sensor Studio rendering,
  local-override application, the current-view snapshot, JSON export and CSV
  export.
- The Download handler supplies `readingsForScenario(snapshot, sensorScenario)`,
  so the selected scenario — not a journey fixture and not always the nominal
  set — drives the export.
- A cleared override renders and exports as `missing` with `value: null`;
  baseline value, baseline quality, effective value and effective quality stay
  separate.
- No change to the twenty-five-field canonical contract inventory, the six
  journey identifiers, the backend adapter, the HTTP server or the Playwright
  discovery configuration.

## Non-scope

No backend request, model execution, actuator command, calibration conversion,
fabricated measurement or real-device action is introduced. The export remains
a synthetic fixture view.
