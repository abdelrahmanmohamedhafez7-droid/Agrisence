# GC-G02 S02 CP08 — the frozen native campaign, as measured

Control: `tests/g02/test_g02_s02_campaign.py::test_the_frozen_campaign_runs_natively_and_holds_its_invariants`
Gate: `G02_CAMPAIGN_SECONDS=60` (a skip is never a pass; the gated run has its own JUnit and
its own report file).
Raw artifacts: `junit-g02-campaign.xml`, `g02_s02_campaign_report.json`.

## The frozen definition

Declared before execution, printed by the run (`G02_CAMPAIGN_FROZEN …`), asserted unchanged
afterwards:

| element | value |
| --- | --- |
| worker | `campaign-runner`, lease 3.0 s, interval 0.25 s, 4 jobs/cycle |
| doomed worker | `campaign-doomed`, lease 1.0 s (dies holding a claim) |
| schedules | `camp-monitor-a` monitoring.projection @2 s (farm-a/plot-1); `camp-irrigation-a` soil.irrigation.advisory @2 s (farm-a/plot-1); `camp-camera-b` camera.capture.request @3 s (farm-b/plot-2) |
| API sampling | every 4 cycles, real `GET /api/v1/g02/scheduler/status` with a real bearer token |
| expected families | monitoring.projection, soil.irrigation.advisory, camera.capture.request |
| expected farms | farm-a, farm-b |
| expected completed families | monitoring.projection, soil.irrigation.advisory |
| expected blocked families | camera.capture.request |
| expected contract | `g02-scheduler-http/1` |

Everything runs on the real components in one process: the real `SimulationExecutor` owner
thread, the real F02-C projection through the typed submission, the real scheduler store,
the real G01 authority with real sessions, the real FastAPI application over the real HTTP
layer.

## Measured result (60 s budget)

```
elapsed_s     = 60.141     (monotonic clock)
cycles        = 217
jobs          = 80
completed     = 60
blocked       = 20
occurrences   = 80
families      = [camera.capture.request, monitoring.projection, soil.irrigation.advisory]
farms         = [farm-a, farm-b]
completed     = [monitoring.projection, soil.irrigation.advisory]
blocked       = [camera.capture.request]   codes = [CAMERA_CONSUMER_UNAVAILABLE]
monitoring cycles asked for             = 30
monitoring cycles found durable         = 30   (every completed occurrence has its row)
receipts      = 60     camera receipts = 0
reconciliation events                  = 1
http          = {owner: 200, contract: g02-scheduler-http/1, operator: 200, anonymous: 401}
owner scope filter    = {global: true,  scopes: [[*, '']]}
operator scope filter = {global: false, scopes: [[farm-b, '']]}
api samples           = 54, all 200, all `execution_independent_of_api=true`
```

The doomed claim landed on a camera occurrence and was recovered honestly: the declared
probe (`CAMERA_CONSUMER_UNAVAILABLE`, no receipt, no image) proved `NO_EFFECT`, and the
occurrence is `blocked` rather than retried forever or reported as a success.

## Invariants asserted by the control (each would fail on a regression)

* elapsed time is at least 90 % of the declared budget and more than 2 cycles ran;
* the observed family set and farm set are exactly the frozen ones;
* at least 4 recurring occurrences were materialized by the scheduler itself;
* the blocked family is exactly `camera.capture.request`, with codes only from the honest
  set, and **zero** camera receipts;
* every completed occurrence has a receipt, and its `effect_state` is `EFFECT_COMMITTED` or
  `EFFECT_RECONCILED` — a completion without a receipt is impossible;
* every monitoring occurrence's cycle identity resolves to a durable
  `f02c_evaluation_cycle` row with `outcome='completed'` (30 of 30);
* the interrupted lease produced at least one reconciliation event and a truthful terminal
  state;
* the interface answered 200 with `g02-scheduler-http/1`, scoped the operator to `farm-b`,
  refused an anonymous request with 401, and reported `execution_independent_of_api=true`
  on every sample;
* nothing was written outside the allocation.

## What the campaign does not claim

The climate family is not in this campaign: its operational reader requires a live F02-C
channel set that the synthetic sandbox does not contain, and the dedicated CP05 controls
(`test_g02_s02_climate.py`, 7 controls) prove the accepted-controller path against a real
vent state store instead. The campaign therefore demonstrates three families end to end,
not five. A campaign that quietly widened its own definition to cover a family it cannot
feed would be the kind of evidence Central has already rejected.
