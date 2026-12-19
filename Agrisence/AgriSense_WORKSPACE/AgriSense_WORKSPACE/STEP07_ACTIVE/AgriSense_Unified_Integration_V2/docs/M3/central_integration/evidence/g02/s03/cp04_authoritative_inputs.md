# GC-G02-S03 / CP04 — authoritative sensor inputs, dual-window climate, soil evidence adapter

Status: **CP04 complete, controls green.** Additive on CP01–CP03.

## Central's S02 findings and the answer to each

| S02 finding | Answer | Control |
| --- | --- | --- |
| Rule 4 accepted caller-supplied readings, an arbitrary `profile_file` and the safety tunables in the payload | each is refused **by name** (`RULE4_CALLER_READING_REFUSED`, `RULE4_PROFILE_PATH_REFUSED`, `RULE4_SAFETY_TUNABLE_REFUSED`), the policy is a named selector only, and readings come from the accepted scoped reader | `test_rule4_refuses_caller_readings_profile_paths_and_safety_tunables` |
| no proof that Rule 4 reads an authorized source | the operational reader path (no seam, no F02 sandbox) refuses with a named sensor code and writes no receipt | `test_rule4_refuses_when_there_is_no_authorized_sensor_authority` |
| Rule 4 advisory not shown to carry its evidence provenance | the durable advice records the reading's channel, freshness and provenance plus `method_source` (`reading` vs `declared_by_schedule`) | `test_rule4_uses_the_authorized_sensor_reader_and_records_its_provenance` |
| climate lanes not shown to be independently scheduled and independently decided | Window A and Window B are separate occurrences with separate decisions and separate receipts | `test_two_windows_are_independently_scheduled_and_decided` |
| a stale window could disturb a fresh one | the stale window is refused (`SENSOR_STALE`) while the other completes; no receipt is invented | `test_a_stale_window_is_refused_without_moving_the_other` |
| an authoritative reading was labelled `synthetic_fixture` | provenance now travels with the reading: a declared source is never overwritten, an attributable projection reading is `station_observation`, and only an unattributed measurement is a fixture | `test_authoritative_readings_are_never_relabelled_and_the_refusal_is_named` |
| soil/nutrition had no headless path at all | `services/g02/soil_evidence.py` + family `soil.nutrition.assessment` feed the accepted `guard_consumer_evidence`, `separate_optional_rule1_nutrients`, `analyze_soil` and `assess_nutrition`; no API import | `test_a_qualified_document_produces_a_durable_assessment_that_preserves_evidence`, `test_the_adapter_never_imports_the_api` |
| refusals had to be named and durable | absent / incomplete / stale / cross-scope / unsupported / symlinked / non-private evidence each produce a distinct durable code, and no receipt | `test_absent_incomplete_stale_and_cross_scope_evidence_are_refused_by_name`, `test_a_symlinked_or_world_readable_document_is_refused` |
| N/P/K must never be inferred | absent analytes are disclosed in `nutrient_capability.absent`, `nutrients` stays empty, `inferred_nutrients` is empty | `test_absent_nutrients_are_disclosed_and_never_inferred` |

## Implementation

* `services/g02/handlers.py`
  * `RULE4_CALLER_INPUTS` / `RULE4_PROFILE_INPUTS` / `RULE4_TUNABLES` and `_rule4_refusals()`.
  * `_authoritative_reader()` — one reader path for scheduled readings. Freshness is enforced
    *in the handler* (a seam returning a stale value is refused, not used), the node identity
    is required for the operational reader, and a composed seam is the only alternative.
  * `_sensor_reading()` — provenance resolution: declared source wins; an attributable
    projection reading is `station_observation`; an unattributed measurement is a fixture.
  * `irrigation_advisory()` rewritten to read `soil_moisture` (and optional `water_level`)
    from that reader, to derive `tank_unit` from the reservoir reading's own unit rather than
    a caller declaration, and to record the advisory's inputs.
  * `climate_vent_advisory()` reads optional outside evidence (`outside_temperature`,
    `outside_humidity`) from the same reader; absence is recorded in `outside_absent` and never
    substituted.
  * new family `soil.nutrition.assessment` + handler + `probe_receipt_only` (the receipt is the
    only durable effect, so "no receipt" provably means "no assessment").
* `services/g02/soil_evidence.py` — bounded adapter: one identity-named document per
  occurrence under `<allocation>/soil_evidence/`, regular file, mode 0600, no symlink;
  structure, scope, environment and freshness validated before any consumer runs; every
  refusal is a named `EvidenceRefused` code; the assessment preserves identity, scope, method,
  unit, timestamp, quality and provenance, and reports `inferred_nutrients: []`.
* `services/g02/authz.py` — `soil.nutrition.assessment` joins `FAMILY_PERMISSION`
  (`crops:read` monitor/advisory, `crops:write` automate).
* `api/app.py` — the same family in `G02_FAMILY_MODES`.

## S02 controls that changed, and exactly why

The Rule 4 input contract changed *because Central required it*. Three S02 controls therefore
changed minimally, and nothing else in S02 was touched:

| file | change | why |
| --- | --- | --- |
| `tests/g02/test_g02_worker.py` | `IRRIGATION` no longer carries `moisture`/`water_level`/`tank_unit`; `_worker()` composes `_support.sensor_reader(now=NOW)` | readings and the reservoir unit are no longer caller input |
| `tests/g02/test_g02_s02_authority.py` | `IRRIGATION` no longer carries `moisture`; `_worker()` composes the same reader | same |
| `tests/g02/test_g02_s03_effects.py` | the long-running control's payload no longer carries a reading; the worker composes the reader | same |
| `tests/g02/_support.py` | new `sensor_reader()` helper: an explicitly *unattributed* fixture reader for controls | fixtures live in a labelled test-only path, never in production code |

## Observed

```
python -B -m pytest -p no:cacheprovider tests/g02 -q   -> 110 passed, 2 skipped
python -B -m pytest -p no:cacheprovider tests/g01 -q   -> 373 passed
```

(`junit-g02-cp04.xml`, `junit-g01-cp04.xml`.) The two skips are the broker-harness controls
that require `F04_REQUIRE_BROKER=1`; CP01's supervised-gateway control (which needs no such
flag) ran against the real Mosquitto/mTLS harness in this same run.

## Honest residuals for CP07 / Central

1. **Climate movement recommendations need weather-safety evidence.** With authoritative
   (`station_observation`) readings and outside evidence, the accepted controller still refuses
   a *movement* recommendation because the deployment supplies no weather-safety context; the
   refusal is recorded verbatim (`weather safety is not eligible: weather safety evidence was not
   provided`). The dual-window advisory controls therefore run in the accepted controller's
   simulation lane, whose vent state is itself explicitly simulated. No synthetic weather is
   fabricated and `PHYSICAL_ENABLEMENT=FALSE` is unchanged.
2. **Rule 4's `method`** is taken from the reading when the reading reports one, otherwise from
   the schedule's declared method, and the durable advice states which (`method_source`).
3. **Soil evidence documents are supplied out of band** (a laboratory result placed in the
   allocation by the operator). No transport/ingest for them exists in this milestone; the
   adapter validates what is there and refuses what is not.
