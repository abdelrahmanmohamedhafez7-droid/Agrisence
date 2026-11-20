# G5B scope / safety limits

- Real installed disease predictors for **four user-provided photos**: first two tomato, last two cucumber.
- Real installed climate predictors for tomato/cucumber via six synthetic 5-minute cadence 10-feature readings.
- Full HTTP request & response JSON preserved (excluding raw images; images fingerprinted SHA256). Recorded responses are not fabricated.
- For greenhouse image cases, same scope as climate windows so Rule3 and Rule4 may appear conditionally. Open-field images monitor with no Rule3/Rule4.
- Greenhouse irrigation preview is caller-supplied SIMULATION, no actuation, no state persistence.
- Input values are illustrative simulation, not hardware telemetry. Weather is supplied synthetic request, not live API in this run.
- Classifications from whole-plant and leaf photos are model predictions; no agricultural accuracy validation. Image validator may reject any photo; preserve rejection.
- Underlying climate temperature model may be documented as a persistence fallback: record exactly what the installed pipeline returns, not infer stronger model performance.
- Model/Rule5 results might be `insufficient_data` or blocked. Preserve all raw outputs and return NEEDS_REVIEW for structural/safety failures.
- Source SHA256 pinned to accepted P2B 292-file baseline, G5A success required. No Gate05 closure or Gate06/07 authorization.
