# F02-B4 CP01-R4 — bounded closeout packet

**Entry head:** `00e443186c1f5a9f372e725d9a42924ae572cc58` (tree
`b1535967d48ca3f766ab993911063fcb2667d485`, parent `33c02f2d`) — verified equal
to the actual remote head, worktree clean.

**Disposition requested:** review of the four open blockers C01–C04.

## Verdict summary

| Blocker | R4 result | Confidence |
| --- | --- | --- |
| C01 process-bound attestation | **Qualified, with a disclosed residual gap** | high — gap measured directly, not inferred |
| C02 exit propagation | **Qualified** | high — four real statuses propagated, one per cause |
| C03 profile exception boundary | **Fixed and causally verified** | high — pre-fix body extracted from Git, same fault, opposite outcomes |
| C04 incident nonconformance | **Recorded, additive; one new nonconformance found** | high |

## What changed in the source

One file, one defect:

`iot/f02_ingest.py::_normalization()` wrapped both authority lookups in
`except Exception` and downgraded every failure to
`normalization_status='unsupported'`. The authority's only data-level signal is
`MeasurementRejected('unknown historical profile')`; everything else is an
internal fault that must reach the caller's rollback guard.

`+7 / −1` lines: the handler class, one import, an expanded comment. No
equation, calibration, schema, F01 contract or model artifact is touched.
`iot/f02_b23_executor.py` is unmodified.

Four executable controls were added to the already-owned
`tests/test_f02_b4_r3_verification.py` (+93 lines), including an end-to-end
control asserting that a faulty authority leaves `iot_event` and
`iot_observation` byte-identical.

## Evidence in this directory

| File | Contents |
| --- | --- |
| `C01-PROCESS-BOUND-ATTESTATION.md` | attestation chain, and the measured recreate-at-same-inode gap |
| `C02-EXIT-PROPAGATION.md` | four propagated statuses, including a corrected probe expectation |
| `C03-PROFILE-EXCEPTION-BOUNDARY.md` | the defect, the minimum fix, the two-boundary discriminator |
| `C04-INCIDENT-NONCONFORMANCE.md` | additive incident view, retained R3 root cause, new residual |
| `RUNTIME-BINDING.md` | the actual working procedure for binding the qualified runtime |
| `V03-AFFECTED-POPULATION.md` | derived population, executions, and the v04 over-collection disclosure |
| `executions/` | per-population wrapper logs and JUnit XML |
| `controls/` | C02 and C03 control artefacts |

## Executions

| Population | Cases | Failed | Errors | child / overall / post |
| --- | --- | --- | --- | --- |
| b4 | 110 | 0 | 0 | 0 / 0 / PASS |
| b12 | 288 | 0 | 0 | 0 / 0 / PASS |
| b3 | 146 | 0 | 0 | 0 / 0 / PASS |
| v04 | 7 | 0 | 0 | 0 / 0 / PASS |

All through the accepted Central launcher; every run attested
`env == app == store == pragma_main` on an assigned `0o600` database.

## Two disclosures Central should weigh

1. **The attestation is path-identity, not content-identity.** A child that
   deletes the assigned database mid-run gets exit 0: the exit-time attestation
   recreates the file at the same inode at size 0, and `validate_post_state`
   only checks that `state.sqlite3` is present. The defect is inside accepted
   authority (`a3_db_guard.py`, `a3_pytest_plugin.py`, `a3_run.py`), which this
   checkpoint may not modify, and a lane-local substitute would be the
   competing guard V01 prohibits. Reported, not fixed. Remedy sketched in
   `C01`.

2. **A live-freeze deviation was found and removed.** The live runtime held 124
   entries (`64c21009…`), differing from the R3 canonical freeze by exactly
   `pytest-timeout==2.4.0`. Removing it restored the canonical 123-entry
   `75d305cf…`, byte-identical to `runtime-preflight-freeze.txt`. The frozen
   population was never rebuilt.

## Not claimed

- `AUTHORITATIVE_EXECUTION_ACCEPTANCE` and `B4_FINAL_ACCEPTANCE` are Central's
  to grant; nothing here asserts them.
- No F02-C, F03, MQTT, deployment or physical operation is performed.
- No crash or power-loss durability guarantee.
- R3's 288 passes are not transferred; every R4 number is a fresh execution.
- The C01 gap is not fixed, and is not claimed to be harmless.

## Stop condition

Work stops here for Central review, as instructed. The residual C01 gap is the
only item in this packet that would change a verdict if Central disagrees with
the boundary drawn around it.
