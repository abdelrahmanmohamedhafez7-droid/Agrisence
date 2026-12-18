# GC-S12 CP04 — verified C13, exact A06 rebind and native qualification

`CHECKPOINT`: `S12-CP04`
`DATE`: 2026-12-18
`STATUS`: native qualification executed on the recovery's colocated memory; final review candidate
is `S12-CP05`. Nothing here is a Central acceptance.

## 1. The recovery completed: C01–C13, verified by recomputation

The single authorized replacement target finished every stage in the existing process (it was
inspected, never duplicated, interrupted or restarted). Receipts in `/home/user/p1s10-evidence`:

| Stage | Status |
| --- | --- |
| C01, C02, C03, C04 | PASS |
| C05, C06, C07, C08 | PASS |
| C09, C10, C11, C12 | PASS |
| **C13** | **PASS** — `disposition=COLD_RUNTIME_QUALIFIED`, `subject=f2b79f4580686f2c9b71614b335bb06bd35d9e1f` |

* `REPLACEMENT_TARGETS_STARTED=1`, `ADDITIONAL_REPLACEMENTS_AUTHORIZED=0`,
  `SAME_TARGET_RESUME=AUTHORIZED`, `REPLACEMENT_LAST_COMPLETED_STAGE=C13`.
* **C13 fingerprint**: `53f551c5b8673a3fa3c2aea95e6089912c1af8853985277fa2f3f12b467bba35`.
* **Live identity recomputed, not trusted**: the A06 payload (73,340 entries over the venv
  site-packages, the base interpreter tree, `deps/`, the broker client tree and the three
  broker binaries) hashed to exactly `53f551c5…` **before** the native runs and again
  **after** them. `C13_LIVE_IDENTITY_VERIFIED=TRUE`,
  `RUNTIME_UNMODIFIED_BY_QUALIFICATION=TRUE`.

## 2. Complete export through the accepted P1 exporter

```
/home/user/p1s10-runtime/venv/bin/python -B export_cold_evidence.py \
  --evidence /home/user/p1s10-evidence \
  --dest  …/evidence/g01/s12-cp04/p1-runtime-export \
  --entry f2b79f4580686f2c9b71614b335bb06bd35d9e1f \
  --exec-repo /home/user/p1s11-exec --pub-repo /home/user/Agrisence \
  --run-id r12-export-20261218T163000Z-p1s10
```

Exporter result: `status=EXPORTED`, `verification.status=PASS`,
`exact_byte_identity_verified=true`, `manifest_coverage_exact=true`,
**815 verified files**, schema `p1-cold-export-manifest-v1`,
`campaign_disposition=FULL_COLD_RUNTIME_QUALIFIED`, `evidence_origin=ACTUAL_RUNTIME_EVIDENCE`.
Manifest: `279606` bytes, sha256
`e1ae5b22a1aacc5983a1b28234116d8da8f5ec87c2a030b860d851d9c8d9e99d`.

815 is 15 fewer than the S07 export's 830 because this campaign produced a different set of
auxiliary qualification/history files; the exporter verified exact byte identity and exact
manifest coverage for the files that exist. The difference is reported, not smoothed over.

## 3. `GC_S10_CONDITIONAL_REPLACEMENT_A06_REBIND_01` applied with measured literals

Old → new identity tuple (the old values remain historical evidence; nothing is rewritten):

| field | historical (S07 / p1s04) | current (S12 / p1s10) |
| --- | --- | --- |
| runtime | `/home/user/p1s04-runtime` | `/home/user/p1s10-runtime` |
| broker | `/home/user/p1s04-broker` | `/home/user/p1s10-broker` |
| evidence | `…/g01/s07-cp01/p1-runtime-export` | `…/g01/s12-cp04/p1-runtime-export` |
| manifest | `c12774eb…` (285616 B, 830 files) | `e1ae5b22…` (279606 B, 815 files) |
| run id | `r7-export-20261218T005000Z-p1s04` | `r12-export-20261218T163000Z-p1s10` |
| fingerprint | `c4405921…` | `53f551c5b8673a3fa3c2aea95e6089912c1af8853985277fa2f3f12b467bba35` |
| broker binary | `7903e530…` | `7659ed68678405d1089602d015971a0a5b59aee57d2532cb9be5dd7cb753addf` |
| plugin | `3647494f…` | `74da3de1ca42bc1e30268f44563696641b49cdf8bd9ec69d6284d62fd5caa0aa` |
| paho client | `5a3f0f73…` | `5a3f0f73…` (unchanged) |
| entry / contract | `f2b79f45…` / `52ac9491…` | unchanged |

Artifact hashes bound into the harness: export verification `281a71b5…`, campaign summary
`780b974b…`, target record `f79e548f…`, C09 receipt `166508bc…`, C13 receipt `8a667076…`.

`tests/f04_a06_binding.py` now pins these literals; the historical hashes and the S07 evidence
remain untouched in their own namespaces.

## 4. Native qualification results (qualified interpreter, `-B`, `PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`)

Interpreter: `/home/user/p1s10-runtime/venv/bin/python` (3.12.12, sqlite 3.50.4,
OpenSSL 3.0.20, zlib 1.3.1); approved broker-client path supplied separately as
`PYTHONPATH=/home/user/p1s10-broker/client/lib/python3.12/site-packages` (paho-mqtt 2.1.0);
broker binary and mosquitto 2.0.23 on `PATH`, `OPENSSL_CONF=/etc/ssl/openssl.cnf` supplied
from **outside** the runtime so the runtime's own bytes stay untouched.

| Population | Command | Result |
| --- | --- | --- |
| A06 rebind (the §9 gate) | `test_A06_runtime_identity_is_the_qualified_one` + `test_f04_d40_a06_binding.py` | **10 passed**, 0 failures/errors/skips (`junit-a06-rebind-native.xml`) |
| Native G01 | `tests/g01/` | **302 passed**, 0 failures/errors/skips (`junit-g01-native.xml`) |
| Connected device (MQTT + mTLS) | `tests/test_f04_broker_integration.py` + `tests/test_f04_connected_authority.py` | **24 passed**, 0 failures/errors (`junit-connected-device-native.xml`) |
| Crop routing with the real scientific deps | `tests/test_api_crop_routing.py` | **3 passed** (`junit-crop-routing-native.xml`) |

* `DEVICE_ACTUAL_CONNECTED_POSITIVE=EXECUTED` — `test_P1_a_valid_enrolled_device_is_authenticated`
  passed against the real broker with real certificates, alongside the negatives (unauthenticated,
  unenrolled, spoofed client id, payload identity claims, namespace injection, revocation,
  unreachable broker) and the session/dedup/TTL controls.
* The host **302** vs **301** difference is measured, not asserted away: the native runtime
  collects one extra case because the broker-client path is present.
* S06 class E is now **resolved natively**: the host nonpass ("inference requires
  lightgbm/tensorflow/catboost, absent from this host") does not reproduce, because the
  qualified runtime has all three. Recorded as a native upgrade, not as a reclassification of
  the historical record.

## 5. Still open after CP04

| Obligation | State |
| --- | --- |
| `A5_R1_Q02` wrapper/containment controls + applicability evidence | **NOT_QUALIFIED** |
| A6 interrupted-recovery observation coverage | **NOT_COVERED** (coordinator verification is still file-level) |
| `A6_G01_G17_LEDGER` | **UNCHANGED_FROM_S08** |
| `R25_G02_RESIDUAL` | **OPEN** (G02 lane closed until the G01 review boundary) |
| S06 class C / class F | unchanged; no failure list fabricated |
| `A06 success` | **does not close** `A6_INT_01` |

## 6. Non-claims

`G01_ACCEPTED=FALSE`, `TERM1_ACCEPTED=FALSE`, `GATE_SW=FALSE`, `GATE_FULL=FALSE`,
`PHYSICAL_ENABLEMENT=FALSE`, `MERGE=NOT_AUTHORIZED`, `DEPLOYMENT=NOT_AUTHORIZED`. Native
qualification here is host-colocated execution on the qualified runtime; it is not Central
acceptance and does not authorize physical effects.
