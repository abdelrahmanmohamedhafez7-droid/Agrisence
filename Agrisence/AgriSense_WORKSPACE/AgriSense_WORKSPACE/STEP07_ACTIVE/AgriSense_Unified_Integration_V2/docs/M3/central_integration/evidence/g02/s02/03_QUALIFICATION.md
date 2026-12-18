# GC-G02 S02 CP07 — qualification lanes, measured

One collection per lane, on the reused qualified runtime, with JUnit written into this
directory. Commands are exactly the ones below; nothing was re-run until it passed.

```
cd <AgriSense_Unified_Integration_V2>
export PYTHONPATH=/home/user/p1s17-broker/client/lib/python3.12/site-packages:$PWD/tests \
       PYTHONDONTWRITEBYTECODE=1 \
       F04_MOSQUITTO=/home/user/p1s17-broker/mosquitto-2.0.23/src/mosquitto \
       F04_PLUGIN_DIR=/home/user/p1s17-broker
P=/home/user/p1s17-runtime/venv/bin/python

$P -B -m pytest -p no:cacheprovider tests/g02 -q --junitxml=…/junit-g02.xml
$P -B -m pytest -p no:cacheprovider tests/g01 -q --junitxml=…/junit-g01.xml
$P -B -m pytest -p no:cacheprovider tests/test_f02c_closeout.py tests/test_f02c_projection.py \
     tests/test_f02c_r3_boundary.py tests/test_f02c_r4_acceptance.py \
     -q --junitxml=…/junit-f02c.xml
G02_SOAK_SECONDS=30 $P -B -m pytest -p no:cacheprovider tests/g02/test_g02_s02_soak.py \
     -q -s --junitxml=…/junit-g02-soak.xml
G02_CAMPAIGN_SECONDS=60 G02_CAMPAIGN_REPORT=…/g02_s02_campaign_report.json \
     $P -B -m pytest -p no:cacheprovider tests/g02/test_g02_s02_campaign.py \
     -q -s --junitxml=…/junit-g02-campaign.xml
```

## Results

| lane | selection | artifact | tests | failures | errors | skips | wall time |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A — G02 | `tests/g02` | `junit-g02.xml` | 83 | 0 | 0 | 2 | 15.74 s |
| B — G01 regression (includes A6 campaigns) | `tests/g01` | `junit-g01.xml` | 373 | 0 | 0 | 0 | 161.18 s |
| C — F02-C regression | 4 accepted modules | `junit-f02c.xml` | 192 | 0 | 0 | 0 | 49.19 s |
| D — soak, gated and executed | `G02_SOAK_SECONDS=30` | `junit-g02-soak.xml` | 1 | 0 | 0 | 0 | 30.65 s |
| E — campaign, gated and executed | `G02_CAMPAIGN_SECONDS=60` | `junit-g02-campaign.xml` | 1 | 0 | 0 | 0 | 62.24 s |

The two skips in lane A are exactly lanes D and E, which are gated on an explicit time
budget. They are excluded from lane A's pass count *and* executed on their own above; a
gated skip is not evidence, so it is not counted as a pass anywhere in this packet.

## Test population of the G02 lane

| module | controls | what it covers |
| --- | --- | --- |
| `test_g02_store.py` | 17 | schema, claims, fencing, receipts, reconciliation, clock regression |
| `test_g02_worker.py` | 11 | cycle translation, handler dispatch, health, deferral |
| `test_g02_s02_authority.py` | 14 | six-dimension authority, fail-closed, revocation, scope, device binding |
| `test_g02_a6.py` | 5 | A6 population, additive/disjoint, undeclared refusal, S02 seams |
| `test_g02_s02_climate.py` | 7 | accepted vent controller, dual windows, refusal codes |
| `test_g02_concurrency.py` | 8 | races, fences, duplicate occurrences |
| `test_g02_s02_api.py` | 7 | versioned scoped interface, census, independence from the worker |
| `test_g02_client_independence.py` | 5 | headless execution without the API or a client |
| `test_g02_s02_storage.py` | 4 | additive migration, restore, allocation-only writes |
| `test_g02_s02_owner_thread.py` | 3 | typed owner-thread projection, deferral honesty |
| `test_g02_s02_soak.py` | 1 (gated) | sustained operation over measured time |
| `test_g02_s02_campaign.py` | 1 (gated) | frozen native campaign |

## Totals

* un-gated executed controls: 83 + 373 + 192 = **648**, 0 failures, 0 errors;
* gated controls executed with a real budget: **2**, 0 failures;
* nothing was skipped to obtain a green result.

## S01 → S02 lane movement

| lane | S01 | S02 | delta |
| --- | --- | --- | --- |
| G02 | 42 | 83 | +41 |
| G01 | 373 | 373 | 0 (unchanged; A6 population unchanged at 11 / 13) |
| F02-C | 192 | 192 | 0 (unchanged; the executor gained a typed operation, no F02-C semantics moved) |
