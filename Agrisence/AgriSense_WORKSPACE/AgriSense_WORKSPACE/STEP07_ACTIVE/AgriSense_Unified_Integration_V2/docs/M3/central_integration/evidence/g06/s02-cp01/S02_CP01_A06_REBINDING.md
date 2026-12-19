# GC-G06-S02-R1 CP01 — authorized A06 rebinding (measurement-based)

**Authority:** Central disposition on GC-G06-S02-R1: the official Route B recovery is accepted
(`COLD_RUNTIME_QUALIFIED`) and the same measurement-based rebinding procedure previously used in G01-S17
is authorized for this recovery.
**Document class:** rebinding record. It changes identity data only. Verifier semantics, refusal controls and
every historical evidence set are preserved unchanged.

---

## 1. Preconditions verified live, before anything was edited

| # | Precondition | Measured |
| --- | --- | --- |
| 1 | workspace | `arena/92fe256e-agrisence` @ `c9ccaef6` (clean) |
| 2 | runtime survival | **SURVIVED** — `/tmp/p1-runtime2.BQRYcsVB`, `/tmp/p1-broker2.3Y2A5ydz`, `/tmp/p1-evidence3.qcKOJPHh` live, `0700`, owner-only, non-symlink |
| 3 | identity re-measured, not assumed | interpreter binary `5de12a02b663…7c59` (31,457,240 B) and canonical 123-line freeze `75d305cf99f9…9597` re-computed now and **equal** to the values recorded at recovery time; broker `c8f14b56…`, `libmosquitto.so.1` `29b7abfe…`, plugin `d5eb0f8c…` likewise re-measured equal |
| 4 | executing interpreter | `venv/bin/python` → `python312/bin/python3.12`, **Python 3.12.12**; `sys.prefix` = `<runtime>/venv`, `sys.base_prefix` = `<runtime>/python312` (asserted by the verifier itself) |
| 5 | live library versions | CPython 3.12.12, SQLite 3.50.4, OpenSSL 3.0.20, zlib 1.3.1 — identical to the pinned expectations, so **no version assertion was touched** |
| 6 | loaded native libraries | `deps/lib/libsqlite3.so.0`, `deps/lib/libz.so.1.3.1`, `deps/lib64/libssl.so.3`, `deps/lib64/libcrypto.so.3` present and mapped (via `/proc/self/maps`) |
| 7 | Paho | `paho-mqtt` 2.1.0 at `<broker>/client/lib/python3.12/site-packages/paho/mqtt/client.py`, SHA-256 `5a3f0f73…618a` — **unchanged** from the historical binding (a pure wheel) |
| 8 | C01–C13 | all `PASS`; C13 `disposition COLD_RUNTIME_QUALIFIED` |
| 9 | fingerprint | **`655e58005867282d77ee33927606e4fc2a85535b28417d4bceb20704ef309ba8`** — measured now, and identical to the value Central quoted. It is recorded as *this* recovery's identity and is never reused as an expectation for another reconstruction. |

## 2. The official full export (produced, not assembled by hand)

```
export_cold_evidence.py --evidence <evidence root> --dest <new dir> \
  --entry f2b79f4580686f2c9b71614b335bb06bd35d9e1f --exec-repo <pinned checkout>
→ status EXPORTED, campaign_disposition FULL_COLD_RUNTIME_QUALIFIED,
  evidence_origin ACTUAL_RUNTIME_EVIDENCE, full_qualification_claimed true
  verification PASS: exact_byte_identity_verified true, manifest_coverage_exact true
```

| Artifact | Value |
| --- | --- |
| run id | `r7-export-20261219T160110Z-9b46ab10` |
| `export-manifest.json` | 273,597 B, SHA-256 `8d8f007d374e349fdb18cbb75af9ca8739b466b19d2495b834ae2c7098b22958`, 800 payload files |
| export set | 802 files (800 payload + manifest + verification) |
| `export-verification.json` | `76df309b79c04ff96f6b51c96540b08f7ae3bece6c029649785fe9caffba6519` |
| `target.json` | `713bac774e8fc8ec8b4ab89c3cedb494c6dc34479a8f74d83033b19674e12a64` |
| `campaign-summary.json` | `ea85a5f6115fd1cc39fe3227e9c0301baa604e7bd7d15d80a4b6bf7830276ab7` |
| `stages/C09.json` | `e82d84dce895abe195d45397e9adc30465bb4e8306ac82f98d0adf66b7213ccf` |
| `stages/C13.json` | `0337563d287a406de596349ef0d7be2da5121ab2d15968662f6c19b022deb7eb` |

Installed at `docs/M3/central_integration/evidence/g06/s02-cp01/p1-runtime-export/`. The historical
S17 export (`evidence/g01/s17-cp00/p1-runtime-export`) is **untouched**.

## 3. Resolving the prefix discrepancy Central flagged

Central is right, and the earlier S02 report was wrong to cite `/home/user/agrisence-a3/runtime`. Inspection
of the exact imported module settles it:

| Fact | Evidence |
| --- | --- |
| the A06 selector imports the binding through `from f04_a06_binding import verify_live` | `tests/test_f03_cp03_entry.py:875` |
| the authorized binding module pins | `tests/f04_a06_binding.py:28-29` → `RUNTIME = /home/user/p1s17-runtime`, `BROKER = /home/user/p1s17-broker` |
| the runbook's E1 row agrees with the module | `G06_S02_QUALIFICATION_RUNBOOK.md` §0 |
| `/home/user/agrisence-a3/runtime` appears **once**, as a dead literal in a different module | `tests/test_f03_cp03_entry.py:52` — a leftover F03 lane constant, referenced nowhere (`grep -c RUNTIME` = 1) |
| the actually executing interpreter | `sys.executable` resolved to `<runtime>/python312/bin/python3.12`, which is what `require_execution` asserts |

So the discrepancy was a mis-citation in my S02 report, not a split binding. The dead literal is left in
place (it belongs to an accepted F03 module and removing it changes nothing), and its existence is recorded
here so it cannot mislead again.

## 4. The amendment — identity data only

| | |
| --- | --- |
| prior blob | `ab70c472deb5799310f5f178281d5ee727ce811f` |
| new blob | `fedef4afb87d831b416f50c8373ec0349d0d3840` |

Changed literals: `RUNTIME`, `BROKER`, `EVIDENCE_RELATIVE` (→ `evidence/g06/s02-cp01/p1-runtime-export`),
`MANIFEST_SHA`, `MANIFEST_BYTES`, `RUN_ID`, `FILE_COUNT`, `FINGERPRINT`, `TARGET`, `BROKER_SHA`,
`PLUGIN_SHA`, `EXPORT_VERIFICATION_SHA`, `CAMPAIGN_SUMMARY_SHA`, `TARGET_RECORD_SHA`, `C09_RECEIPT_SHA`,
`C13_RECEIPT_SHA`. `PAHO_SHA` was re-measured and is unchanged.

Unchanged, deliberately: every function (`require_target`, `require_execution`, `require_binding`,
`require_hash`, `require_fingerprint`, `verified_export`, `verify_live`), every assertion, every negative
discriminator (`N01`, `N05`, `N06`, …), the symlink boundaries, the version tuple, the `/proc/self/maps`
checks, the C09 native-hash loop, and the full payload fingerprint recomputation. No hash was bypassed, no
assertion weakened, no `--allow-findings`, no symlink substitution, no copied stale fingerprint, no
production-source edit.

## 5. Result

```
PYTHONPATH=<lane>:<tests>:<broker>/client/…/site-packages \
F04_MOSQUITTO=<broker>/mosquitto-2.0.23/src/mosquitto F04_PLUGIN_DIR=<broker> \
LD_LIBRARY_PATH=<runtime>/deps/lib:<runtime>/deps/lib64 CUDA_VISIBLE_DEVICES=-1 \
<runtime>/venv/bin/python -B -m pytest \
  tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one \
  tests/test_f04_d40_a06_binding.py --junitxml=…/junit-s02-cp01-a06-rebind.xml
→ 10 passed, 0 failed, 0 errors, 0 skipped   (56.45 s)
```

JUnit: `docs/M3/central_integration/evidence/g06/s02-cp01/junit/junit-s02-cp01-a06-rebind.xml`.

The verifier re-derived the fingerprint from the live trees (not from a receipt) and it matched
`655e5800…`, which is what makes this a *measurement* rather than a relabelling.

## 6. What this does and does not establish

- **Establishes:** the executing runtime, its packages, its native libraries, its broker, its plugin and its
  Paho client are exactly the ones the new binding names, and the export that describes them is
  byte-identical to the one verified.
- **Does not establish:** that this prefix survives the allocation. It does not: the sandbox persists only the
  Git workspace, and runtime binaries are not persisted in Git. A future allocation must re-run the recovery
  and re-derive its own binding — with its own fingerprint, never this one.
- No acceptance flag moves. `G03_CANONICAL_A06` becomes *evidenced in this allocation*; acceptance remains
  Central's.
