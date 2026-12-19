# G01–G06 bounded acceptance ledger

**Status of this document:** consolidated ledger of record for the GC-G06 bounded closeout. It summarises and
points at evidence; it does not replace it, and it accepts nothing on Central's behalf.

**Entry:** `arena/92fe256e-agrisence` @ `343092b2` (canonical twin `arena/92fe256e-agrisense`), 2026-12-19 (UTC).
**Produced by:** GC-G06 final bounded closeout (General Central Decision, this date).

```
GATE_SW_ACCEPTED=FALSE   GATE_FULL_ACCEPTED=FALSE   TERM1_ACCEPTED=FALSE   PHYSICAL_ENABLEMENT=FALSE
```

---

## 1. Exact qualified identities — measured, never carried over

Every value below was re-measured in this allocation. The fingerprint is the identity of **this** runtime
instance; it is never an expectation for a future reconstruction.

| Identity | Value |
| --- | --- |
| runtime prefix | `/tmp/p1-runtime2.BQRYcsVB` |
| broker prefix | `/tmp/p1-broker2.3Y2A5ydz` |
| entry commit | `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` |
| contract | `52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a` |
| **A06 fingerprint** | `655e58005867282d77ee33927606e4fc2a85535b28417d4bceb20704ef309ba8` |
| interpreter | CPython **3.12.12**, `sys.prefix`=`<runtime>/venv`, `sys.base_prefix`=`<runtime>/python312` |
| interpreter binary | `<runtime>/python312/bin/python3.12`, SHA-256 `5de12a02b66360d328d2b954f27214513b5b5a0a519d943aad15ad9aa71d7c59`, 31,457,240 B |
| broker binary | `c8f14b562bc4122753d38fc3d1c8e87db2229b07e56b9c8901311170205e826f` |
| `libmosquitto.so.1` | `29b7abfea773e7c9496043b6f68ed025c52208e38abbcff165a092ffe03da907` |
| broker identity plugin | `d5eb0f8c260a7b198f7c9385684a099733130e5aecd6a575b60491a552774bcc` |
| Paho (`paho-mqtt` 2.1.0) | `5a3f0f73b344541828586a90f79a6beecb8e4396d8b81064bc2920c1a853618a` |
| live libraries | SQLite 3.50.4, OpenSSL 3.0.20, zlib 1.3.1 (native: `deps/lib/libsqlite3.so.0`, `deps/lib/libz.so.1.3.1`, `deps/lib64/libssl.so.3`, `deps/lib64/libcrypto.so.3`) |
| export run id | `r7-export-20261219T160110Z-9b46ab10` |
| `export-manifest.json` | 273,597 B, `8d8f007d374e349fdb18cbb75af9ca8739b466b19d2495b834ae2c7098b22958`, 800 payload files |
| `export-verification.json` | `76df309b79c04ff96f6b51c96540b08f7ae3bece6c029649785fe9caffba6519` |
| `target.json` | `713bac774e8fc8ec8b4ab89c3cedb494c6dc34479a8f74d83033b19674e12a64` |
| `campaign-summary.json` | `ea85a5f6115fd1cc39fe3227e9c0301baa604e7bd7d15d80a4b6bf7830276ab7` |
| `stages/C09.json` | `e82d84dce895abe195d45397e9adc30465bb4e8306ac82f98d0adf66b7213ccf` (`PASS`) |
| `stages/C13.json` | `0337563d287a406de596349ef0d7be2da5121ab2d15968662f6c19b022deb7eb` (`COLD_RUNTIME_QUALIFIED`) |

Export set installed at `evidence/g06/s02-cp01/p1-runtime-export/` (802 files). Runtime binaries are **not**
in Git; the prefixes above are ephemeral.

## 2. Gate ledger

| Gate | Qualification status | Acceptance status | Record |
| --- | --- | --- | --- |
| **G01** | qualified; S17 runtime evidence preserved intact | **ACCEPTED** (`GC_G01_FINAL_ACCEPTANCE_01`) | `evidence/g01/central_acceptance/README.md` |
| **G02** | qualified; campaign + soak campaigns delivered, four wall-clock gates open (see §4) | **ACCEPTED** at its bounded closeout | `evidence/g02/central_acceptance/G02_FINAL_ACCEPTANCE.md` |
| **G03** | canonical A06 qualified on the measured runtime; rebinding evidence published | **ACCEPTED for the measured runtime and tested candidate** (this decision) | `evidence/g03/G03_S02R1_LEDGER.md`, `evidence/g06/s02-cp01/**` |
| **G04** | controls + qualification published | pending Central (`GATE_FULL_ACCEPTED=FALSE`) | `evidence/g04/G04_PUBLICATION_RECEIPT.json`, `G04_QUALIFICATION.json` |
| **G05** | requirement record + transport/identity closure published | pending Central (`GATE_FULL_ACCEPTED=FALSE`) | `evidence/g05/G05_CLOSURE_REGISTER.md`, `G05_PUBLICATION_RECEIPT.json` |
| **G06** | consolidated packet + R1 corrections + this closeout published | pending Central (`GATE_FULL_ACCEPTED=FALSE`) | `evidence/g06/G06_S02_CP05_CONSOLIDATED_PACKET.md`, `.../s02-cp01/S02_R1_CP05_FINAL_QUALIFICATION.md`, `closeout/G06_BOUNDED_CLOSEOUT_RECORD.md` |

### Software qualification evidence carried by this ledger

| Measurement | Result | Record |
| --- | --- | --- |
| mandatory set (g01–g06 + core/phase3/m3_c/api_smoke/m3_b_real_models/rule3/m3_d_e2e) | **1028 passed, 4 skipped, 0 failed** | `junit/junit-cp05-mandatory.xml` |
| canonical A06 selectors (F03 entry + F04 binding) | **10 passed, 0 failed, 0 errors, 0 skipped** | `junit/junit-s02-cp01-a06-rebind.xml` |
| S02-R1 reconciliation of the 43 affected-suite failures | 38 at R1 + 5 at closeout = **43 reconciled, 0 outstanding** | `junit/junit-cp05-reconciliation.xml`, `junit/junit-g06-closeout-corrected-controls.xml` |
| corrected controls + directly affected regressions | **10 passed**, **806 passed** | `junit/junit-g06-closeout-corrected-controls.xml` |
| trusted-adapter credential controls | 5 passed | `S02_R1_CP05_FINAL_QUALIFICATION.md` §4 |
| boundary input-safety controls | 7 passed | `S02_R1_CP05_FINAL_QUALIFICATION.md` §5 |
| environment-premise controls (corrected) | 38 passed | `S02_R1_CP05_FINAL_QUALIFICATION.md` §3 |

The four skips in the mandatory set are the wall-clock soak gates below; nothing else was skipped.

## 3. Remaining external dependencies

Neither qualified nor claimed here; each requires something this allocation does not have.

| ID | Dependency | Consequence for release |
| --- | --- | --- |
| `DEP-CAM` | physical camera hardware + commissioning | capture paths are qualified with provenance-recorded artifacts only; no live-device claim |
| `DEP-ACT` | actuator / hardware enablement | `PHYSICAL_ENABLEMENT=FALSE`; no actuation authorised or performed |
| `DEP-FLT` | Flutter target integration + device | out of scope for G01–G06; no build or device evidence exists |
| `DEP-PUSH` | APNs / FCM provider credentials | alert construction and correspondence may be claimed; **delivery may not** |
| `DEP-RT` | runtime durability | the qualified runtime is `/tmp`-resident and does not survive the allocation; reconstitution is the documented 13.5-minute cold recovery plus a **fresh** rebinding with its own fingerprint |

## 4. Final-release obligations (open)

| ID | Obligation | Basis |
| --- | --- | --- |
| `FRQ-SOAK-1` | full frozen campaign over `G02_CAMPAIGN_SECONDS` | `G02_CAMPAIGN_SECONDS` gate — **not** a pass |
| `FRQ-SOAK-2` | sustained operation over `G02_SOAK_SECONDS` | `G02_SOAK_SECONDS` gate — **not** a pass |
| `FRQ-SOAK-3` | operational-path soak over `G02_S03_R1_SOAK_SECONDS` | gate — **not** a pass |
| `FRQ-SOAK-4` | integrated soak incl. supervised `SIGKILL` over `G02_S03_SOAK_SECONDS` | gate — **not** a pass |
| `FRQ-RT-1` | reconstitute the runtime on the release host and rebind with measured values | `DEP-RT` |
| `FRQ-EXT-1` | if delivery is claimed, prove it against a real provider | `DEP-PUSH` |
| `FRQ-HW-1` | if physical capability is claimed, commission and re-qualify | `DEP-CAM`, `DEP-ACT` |
| `FRQ-REV-1` | Central's consolidated software/full acceptance review | standing flags |

## 5. What this ledger does not say

- It does not claim any test passed that skipped.
- It does not claim general unknown-disease detection, any accuracy target, or any physical capability.
- It does not reuse the A06 fingerprint as an expectation for any future reconstruction.
- It does not assert that the ephemeral runtime survives; only that its evidence does.

## 6. Standing flags

```
GATE_SW_ACCEPTED=FALSE
GATE_FULL_ACCEPTED=FALSE
TERM1_ACCEPTED=FALSE
PHYSICAL_ENABLEMENT=FALSE
```
