# A3 — Clean-Host Runtime Candidate Report

**Lane:** A3 (independent clean-host runtime reproducibility and QA)
**Approved execution branch:** `arena/eb780cb6-agrisence`
**Base commit (immutable R12 baseline):** `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (tree `cf71d1ce232ab7dec89c947be0c9bf8dddb3f1d6`)
**Immutable source branch:** `parallel/s4-disease-compatibility` — read-only, unmodified
**Originally proposed branch `parallel/runtime-reproducibility`:** remained **uncreated** (verified absent locally and at `origin`)

This report records what was actually executed. No expected result is presented as
observed, and no A1/A2 environment, compiled library, wheel cache or database was
reused.

---

## 1. Verdict summary

| Gate | Result |
|---|---|
| Environment is a fresh, independent sandbox with exclusive writable roots | **PASS** — `INDEPENDENT_FRESH_HOST_OR_CONTAINER` |
| All 11 approved source archives | **PASS** — 11/11 digests exact, cold-network acquisition |
| Native build (CPython/OpenSSL/SQLite/zlib/bzip2/lzma/libffi/GLVND) | **PASS** — build exit 0 |
| Runtime identity (3.12.12 / 3.50.4 / 3.0.20 / 1.3.1 / GLVND 1.6.0) | **PASS** |
| Package inventory byte-identical to the recorded freeze (123 entries) | **PASS** — same SHA-256 `75d305cf…` |
| `pip check` | **PASS** — exit 0 |
| Native linkage for `_ssl`/`_sqlite3`/`zlib`/GLVND | **PASS** — all resolve inside the A3 root |
| Guarded execution boundary (Q1/Q2/Q3) | **PASS** — 39/39 controls |
| Real backend startup / health / OpenAPI / restart | **PASS** — 48 OpenAPI paths, 13 tables persisted |
| Real model inference (both crops, climate + disease + Rule 5) | **PASS** — 14/14 artifact digests match |
| Full backend regression `tests tests_disease` | **PASS** — 6196 passed, 1 skipped, 1 warning, exit 0 |
| Protected integrity before/after | **PASS** — 26/26 artifacts, 6/6 components, freeze identical, default DB absent |

Proposed status: **`CLEAN_HOST_REPRODUCIBILITY=ESTABLISHED_PENDING_REVIEW`** — subject to
central engineering and independent review (§9 limitations are explicitly carried).

---

## 2. Environment (A3-01)

| Property | Observed |
|---|---|
| Provisioning | Arena/E2B sandbox (`E2B_SANDBOX=true`, id `ixirxl42i678vca8i3unx`, template `jalyrq61z6ksrcytlqtk`) |
| OS / kernel / ABI | Debian 12 (bookworm), Linux 6.1.158+ x86_64, glibc 2.36 |
| Compiler | gcc 12.2.0 (Debian 12.2.0-14+deb12u1) |
| CPU / RAM | 2 vCPU (Xeon @2.60 GHz) / 4,131,278,848 bytes (~3.85 GiB), no swap |
| Disk / inodes at preflight | 19,445,334,016 B free (18.1 GiB) / 5,682,791 free |
| Root filesystem | `/dev/vda` ext4 `rw,relatime,discard` |
| Image digest | **not exposed to the guest** — recorded as a provenance limitation |
| Prior project state | none: no `~/.cache`, no project venv, stock `python3` 3.11.2 with pip/setuptools/wheel only, no `meson`/`ninja`/`pkg-config` |
| Historical lane paths | all seven named destinations **absent** |

Exclusive A3 root `/home/user/agrisence-a3` (owner `user:user`, mode `0700`, every child a
real directory — no symlink/alias), containing `runtime/`, `build-tools/`, `home/`,
`cache/`, `tmp/`, `db-assignments/`, `checkout/`, `evidence/`, `logs/`.

Measured after the complete build and all execution: **12 GiB used / 8.4 GiB free** on
the 21 GiB root, runtime tree **9.7 GiB** (63,078 files in the venv), build tools 36 MiB.

---

## 3. Clean runtime build (A3-02)

```bash
export A3_ROOT=/home/user/agrisence-a3
export AGRISENCE_RUNTIME_ROOT="$A3_ROOT/runtime"
export AGRISENCE_BUILD_TOOLS="$A3_ROOT/build-tools/bin"
export PATH="$AGRISENCE_BUILD_TOOLS:$PATH"
cd <backend>
bash scripts/f02_b3_2_runtime/runtime.sh --build      # exit 0
```

The immutable R12 recipe was used unmodified (no shared script was edited). Build tools
were bootstrapped first with the verified pins
(`meson==1.9.2`, `ninja==1.13.0`, `pkgconfig==1.5.5`, `pkgconf==3.0.7.post0`).

Observed identity:

```
python           3.12.12 (main, Dec  1 2026, 18:49:20) [GCC 12.2.0]
openssl          OpenSSL 3.0.20 7 Apr 2026
sqlite           3.50.4
sqlite_source_id 2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3
zlib             1.3.1 / 1.3.1 (compile/runtime)
torch            2.11.0+cu130        (CPU only: cuda_available = False)
torchvision      0.26.0+cu130
tensorflow       2.20.0     keras 3.13.2
opencv           5.1.0      numpy 2.1.3   pandas 2.2.3
yolo_autoinstall False
LOCAL_RUNTIME_PREFLIGHT=PASS
```

Archive and wheel detail: `archive-and-wheel-verification.md`.

**Preserved failure:** the first capture of the version probe failed closed with
`ImportError: libGL.so.1` because that subshell lacked `LD_LIBRARY_PATH`; the runtime was
correct and unchanged. Preserved in
`evidence/cp01-p2/runtime-verification-first-attempt.txt`.

---

## 4. Guarded backend execution (A3-03)

Launched through the trusted wrapper on a unique loopback port with a private
disposable database (`a3_serve.py`):

| Phase | Observed |
|---|---|
| Start #1 (guarded child: gate → `api.app` → uvicorn) | ready in **1.02 s**, `GET /api/v1/health` → 200 |
| `GET /openapi.json` | 200, **48 paths** |
| `/api/v1/models/registry`, `/api/v1/models/crops`, `/api/v1/integration/status` | 200 / 200 / 200 |
| Six `POST /api/v1/readings` | 200 × 6 |
| `POST /api/v1/workflow/evaluate` (greenhouse tomato, monitoring) | 200, `monitoring_partial_without_image` |
| Shutdown #1 | terminated cleanly (exit −15 after SIGTERM) |
| Controlled restart #2 (same disposable DB, token-bound) | ready in 1.02 s, `same_file_identity = true` |
| Restart probes | health 200, `/api/v1/integration/status` 200 |
| Storage schema after restart | **13 tables present** |

Actual health payload: `{"status":"ok","service":"AgriSense AI","version":"1.2.4","models_loaded":false,"actuation_enabled":false,"esp32_connected":false}`.
No public binding, no credentials, no hardware, no actuation.

### 4.1 Real-model inference (no mocks)

| Path | Execution | Input | Observed |
|---|---|---|---|
| Tomato climate | real GRU + CatBoost diagnostics | synthetic 6-reading fixture | `Predicted_Rhair = 79.3428` (≠ current 78.9 → the GRU actually ran), `Predicted_Tair = 23.6` via `persistence_fallback`, CatBoost diagnostic `23.6327` |
| Cucumber climate | real native LightGBM + XGBoost + ExtraTrees ensemble | synthetic 6-reading fixture | `Predicted_Tair = 19.9173`, `Predicted_Rhair = 83.9168` (delta semantics) |
| Tomato disease | real EfficientNet-B0 weights | synthetic uniform image | `Tomato___Leaf_Mold`, confidence 0.464331, `tomato-model-v1.0.0-integration`, release status `validation_blocked_development_only` |
| Cucumber disease | real classifier + YOLO11n detector/hybrid | synthetic uniform image | `Powdery_Mildew`, confidence 0.2145, `cucumber-model-v1.0.0`, release status `development_only_external_validation_pending` |
| Rule 5 guidance | real `agrisense.rules_bridge.evaluate_rule(5, …)` | real prediction above | guidance returned (`guidance_only_no_actuation: true`, `automatic_treatment: false`, `agronomist_approved: false`) |
| Import order, fresh processes | `import api.app`; torch→TF; TF→torch | — | all three exit 0 (`STARTUP_OK`, `DISEASE_OK→CLIMATE_OK`, `CLIMATE_OK→DISEASE_OK`) |

All inputs are **clearly labelled synthetic fixtures**. Real model execution is
distinguished from synthetic input in the evidence file; nothing here is a diagnostic
result, an external validation or a physical measurement.

---

## 5. Regression (A3-03)

```bash
<A3 python> scripts/f02_b3_2_runtime/parallel_a3/a3_run.py --mode pytest \
  --label full-regression-final -- -q tests tests_disease -ra --tb=short \
  --junitxml=<A3_ROOT>/evidence/junit-full-regression.xml
```

`6196 passed, 1 skipped, 1 warning in 195.61s` — child status 0, post-state `PASS`,
overall 0. Full detail and the preserved 328-failure intermediate attempt:
`regression-summary.md`.

---

## 6. Guarded execution boundary (A3-03 Q1/Q2/Q3)

39/39 controls pass, including the mandatory qualifications:

* **Q1** — a child that exits 0 while writing no post-state yields overall **5**; malformed
  → 5; incomplete → 5; failing app/store/PRAGMA attestation → 5; a child that fails is
  **never** converted to success (exit 7 preserved with a valid post-state).
* **Q2** — the boundary really is the first A3 statement; `sitecustomize`, executable
  `.pth`, `PYTHONSTARTUP`, user-site and pre-gate application imports are all rejected,
  and the rejected pre-gate import provably created no database.
* **Q3** — the trusted parent-root is validated before its children (permissions,
  ownership, symlink, canonical identity, absence), and each child is validated again.

Detail: `database-isolation-evidence.md`. Evidence: `evidence/execution/control-suite.json`.

---

## 7. Protected integrity before/after

| Item | Before | After |
|---|---|---|
| 26 protected scientific artifacts | 26 OK | 26 OK |
| Six registered active components (`rule1…rule5_guidance`) | all `match=True` | all `match=True` |
| Active / previous-active selections | unchanged | unchanged |
| Frozen V3 / V4 | `46d4a1d4…` / `61d2ec02…` | identical |
| Requirements / constraints / freezes | unchanged | identical |
| Shared runtime scripts (4 blobs) | `08cb0a79…`, `aa39cf30…`, `5d01047b…`, `0a6c4b64…` | identical |
| Package freeze | `75d305cf…` | identical, `pip check` 0 |
| `data/agrisense_state.sqlite3` + 3 sidecars | ABSENT | ABSENT |
| Tracked files | 2146 | 2146 |

Full snapshots: `evidence/integrity-before.txt`, `evidence/integrity-after.txt`.
The only difference between them is the A3 documentation file created by this lane.

---

## 8. Failed / interrupted attempts and dispositions

| # | Attempt | Outcome | Disposition |
|---|---|---|---|
| 1 | Version probe without `LD_LIBRARY_PATH` | `ImportError: libGL.so.1` | re-captured with the mandated library path; failure preserved |
| 2 | First full regression (`TMPDIR` inside A3 root) | 328 failed / 5868 passed, exit 1 | baseline `/tmp` sandbox prerequisite violated by the harness; `TMPDIR=/tmp/a3-tmp`; focused re-run 105 passed; full regression re-run on the fixed commit → 6196 passed |
| 3 | Inference driver importing `agrisense.rule5_guidance` directly | `ModuleNotFoundError: common` | switched to the application's own entry point `agrisense.rules_bridge.evaluate_rule(5, …)` |
| 4 | Backend restart before the allowance existed | guard exit 3 (target exists) | guard was right; added the single-use, token-bound controlled-restart allowance |
| 5 | Serve polling on a closed port | `ConnectionRefusedError` crash | polling now treats `URLError` as "not listening yet" |
| 6 | Guard rejecting the stock `distutils-precedence.pth` | every legitimate run failed closed | venv-baseline `.pth` allow-listed by exact name; app-reference check retained |

---

## 8A. A3-CP01-R1 correction and re-verification (current)

Central engineering accepted five findings from the CP01 independent review and
authorised one finite corrective revision (F01–F05). Details and per-finding evidence:
`r1-findings-resolution.md`. Summary of what changed and what was re-proved:

| Item | Result |
|---|---|
| F01 evidence publication | two unanchored `.gitignore` rules (`logs/`, `*.log`) had silently excluded five manifest members; all five recovered **5/5 digest-verified**, plus 17 surviving originals published for the first time. Historical manifest preserved verbatim (`evidence-manifest.cp01-historical.sha256`). |
| F02 mandatory post-state | now a schema with predicates (gate, tripwire, startup boundary, `.pth` bytes, suppressed launch, explicit `mandatory_safety`); 8 new causal controls, all yield exit 5 where a failure is required and 0 only when every predicate holds. |
| F03 startup boundary | every application-capable process now starts as `python -E -s -S -B a3_launch.py …`; the wrapper refuses to run unsuppressed; `.pth` approval is by pinned **bytes**, never by filename; the backend root is added to `sys.path` only after the gate. 13 prevention/causality controls. |
| F04 path safety | literal component validation before any resolution/creation, symlink/alias/`..`/`//`/relative refused, unsafe `TMPDIR` refused and **never repaired**; 10 controls. |
| F05 identity binding | historical tree corrected to `f8cce4e5…` with the true snapshot identities recorded; the corrected executable was committed before verification and before/after integrity were captured at that same SHA. |
| Runtime | **reused, not rebuilt**: 3.12.12 / SQLite 3.50.4 / OpenSSL 3.0.20 / zlib 1.3.1 / GLVND 1.6.0, freeze byte-identical (123 entries, `75d305cf…`), `pip check` 0, preflight PASS. |
| Controls | **71/71 PASS** (was 39). |
| Full regression | **6196 passed, 1 skipped, 1 warning in 184.87 s**, exit 0, on `30eba22`. |
| Backend / inference | unchanged behaviour: 48 OpenAPI paths, restart `same_file_identity=true`, 13 tables; tomato 79.342809 / 23.6, cucumber 19.917275 / 83.916804, `Leaf_Mold` 0.464331, `Powdery_Mildew` 0.2145, Rule 5 `inconclusive`/`guidance_only_no_actuation=true`, 14/14 artifact digests. |
| Generator `--check` | **MATCH** (byte-identical regeneration), exit 0 through the guarded boundary. |
| Integrity | before/after snapshots at `30eba22` are identical; 26/26 artifacts, 6/6 components, freeze identical, default DB absent. |
| Status | still **`CLEAN_HOST_REPRODUCIBILITY=ESTABLISHED_PENDING_REVIEW`**; `FINAL_COMBINED_RELEASE_RETEST=PENDING`. |

The R1 revision is a boundary/post-state/path correction only: no application, test,
requirement, dependency, registry, scientific artifact or shared runtime script changed,
and the runtime was not rebuilt.

## 9. Limitations (carried, not resolved)

* The guest cannot observe its own image digest or physical host identity. "Independent
  host" is established to the level of *separate sandbox instance, no shared writable
  state, cold acquisition of every input* — not by hardware attestation.
* The base OS matches the distribution family A1/A2 used (Debian 12, glibc 2.36,
  gcc 12.2.0). This run demonstrates reproducibility on a freshly provisioned
  Debian-12-class x86_64 environment, **not** portability to another distribution/ABI.
* The runtime root lives outside the repository and is ephemeral (not committed);
  recovery relies on the committed runbook and the verified identities.
* CPU-only execution. The CUDA wheel stack is installed because the freeze requires it,
  but no GPU claim is made and `CUDA_VISIBLE_DEVICES=-1`.
* The R12 strict completion audit's known incomplete global S3 obligations are
  untouched and not closed. No audit file was modified.
* Windows execution / cross-platform byte-integrity and LFS obligations are **not**
  verified here (Linux-only run); no line-ending policy was changed.
* RT02 and `M3-B-RUNTIME-EXCEPTION-001` remain **open**; A3 does not self-close them.
