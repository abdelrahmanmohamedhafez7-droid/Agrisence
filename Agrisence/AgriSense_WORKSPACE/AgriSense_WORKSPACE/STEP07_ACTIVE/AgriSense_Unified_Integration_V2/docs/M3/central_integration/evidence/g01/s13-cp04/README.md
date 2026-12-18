# GC-S13 CP04 — native qualification of the affected populations

Qualified runtime only (`/home/user/p1s10-runtime/venv`, interpreter **3.12.12**),
`-B`, `PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`. No reinstall, no rebuild, no
new fingerprint, no P1 work.

## Runtime survival

| item | value |
| --- | --- |
| `RUNTIME_FINGERPRINT_BEFORE` | `53f551c5b8673a3fa3c2aea95e6089912c1af8853985277fa2f3f12b467bba35` (73,340 entries) |
| `RUNTIME_FINGERPRINT_AFTER` | `53f551c5b8673a3fa3c2aea95e6089912c1af8853985277fa2f3f12b467bba35` (73,340 entries) |
| `RUNTIME_SURVIVAL` | `CONFIRMED` |
| `RUNTIME_UNMODIFIED` | `TRUE` (byte-identical manifest, no `__pycache__` added under the roots) |

## Populations executed natively

| population | result | evidence |
| --- | --- | --- |
| A06 guard (runtime identity + F04 D40 A06 binding) | **10 passed**, 0 failed, 0 skipped | `junit-a06-native.xml` |
| affected G01 (`tests/g01/`) | **320 passed**, 0 failed, 0 skipped, 63.2 s | `junit-g01-native.xml` |
| connected device (accepted 24) | **24 passed**, 0 failed, 0 skipped | `junit-connected-device-native.xml` |

`tests/g01/` grew from 302 (S12 native) to 320 because this checkpoint adds 7 cross-process
exclusion controls, 6 representation controls, 1 historical-record control and 4 A6
controls; nothing was removed and no nonpass is hidden. The same 320 also pass on the host
in both collection orders (CP01/CP02 records).

Not re-run (conserved, per the do-not-repeat rules): the 302 G01 native baseline, 24
broker/connected controls beyond the accepted set, crop-routing 3, the export manifest,
the 10/10 A06 baseline as a fresh population. Their S12 results stand unchanged; this
checkpoint's native runs are the incremental populations above.

## Acceptance candidate

`G01_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW` — this is a candidate for Central review, not
an acceptance. `TERM1_ACCEPTED=FALSE`, `GATE_SW_ACCEPTED=FALSE`,
`GATE_FULL_ACCEPTED=FALSE`, `PHYSICAL_ENABLEMENT=FALSE`. No deployment, no merge, no
protected-ref advancement, no G02 work.
