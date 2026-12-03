# Original R2 runtime evidence — recovery attempt and disposition

Status: `ORIGINAL_R2_RUNTIME_RECORDS=NOT_RECOVERABLE_IN_THIS_SESSION`.
Classification of the loss: ordinary ephemeral-storage expiry between Arena sessions, not a
repository event. Nothing in the repository was damaged and no published artifact was affected.

## 1. Exact locations inspected

These are the literal paths assigned and used during the R2 task. Each was probed by direct
existence test (`test -e`) and by directory listing of its parent, not by a guessed name pattern.

| # | Location | Role in R2 | Result |
|---|---|---|---|
| 1 | `/tmp/a7cp01-r2rt.e8J3eTqZ` | the single authorized runtime reconstruction root (toolchain, plugin, pylib, `src/`, `logs/01_provision.log`) | **ABSENT** |
| 2 | `/tmp/a7cp01-r2rt.e8J3eTqZ/logs/01_provision.log` | complete provisioning/build transcript, `PROVISION_EXIT=0`, `PROVISION_OK 2026-12-03T15:33:09Z` | **ABSENT** (parent absent) |
| 3 | `/tmp/a7cp01-r2rt.e8J3eTqZ/runtime_identity.json` | Domain A freeze record | **ABSENT** |
| 4 | `/tmp/a7cp01-r2rt.e8J3eTqZ/toolchain/manifest.json` | toolchain manifest written by the provisioner | **ABSENT** |
| 5 | `/tmp/a7cp01-r2rt.e8J3eTqZ/src/{openssl-openssl-3.0.22,mosquitto-v2.0.23}.tar.gz` | verified source archives | **ABSENT** |
| 6 | `/tmp/a7cp01-r2rt.e8J3eTqZ/plugin/a7_identity_forward.so` | built adapter | **ABSENT** |
| 7 | `/tmp/a7cp01-r2rt.e8J3eTqZ/pylib/` | pinned wheel install (paho 2.1.0, pytest 8.3.4, jsonschema 4.23.0, rfc8785 0.1.4) | **ABSENT** |
| 8 | `/tmp/r2rt_path`, `/tmp/a7cp01_root_path` | path copies | **ABSENT** |
| 9 | `/tmp/a7r2.e7GpSyBJ/repo` | the private R2 clone at `27b8ab86` | **ABSENT** |
| 10 | `/tmp/a7r2.e7GpSyBJ/r2_exec.sh` | the literal focused execution wrapper | **ABSENT** |
| 11 | `/tmp/a7cp01-run.tt3efbkF` | attempt 01 run root | **ABSENT** |
| 12 | `/tmp/a7cp01-run.vIaFtAH4` | attempt 02 run root | **ABSENT** |
| 13 | `/tmp/a7cp01-run.xNseBYlT` | attempt 03 run root | **ABSENT** |
| 14 | `/tmp/a7cp01-run.uHJtA7hC` | attempt 04 run root | **ABSENT** |
| 15 | `/tmp/a7cp01-run.U3EbChEF` | attempt 05 run root | **ABSENT** |
| 16 | `/tmp/a7cp01-run.togXNZL9` | attempt 06 run root | **ABSENT** |
| 17 | `/tmp/a7cp01-run.610SQ18Y` | attempt 07 run root | **ABSENT** |
| 18 | `/tmp/a7cp01-run.DNLOWLne` | attempt 08 run root | **ABSENT** |
| 19 | `/tmp/a7cp01-run.JNAxu5CT` | attempt 09 (the 20-pass) run root | **ABSENT** |

Inspection outcome for all nineteen: `test -e` returned non-zero (no such file or directory).
A listing of `/tmp` in the corrective session shows only `arena-workspace` plus system socket
directories — no A7 artifact of any kind survives. Consequently **no** per-root secondary listing
was possible; the table above is the complete inspection record, not a sample.

## 2. What was preserved BEFORE the loss (and is therefore still available)

The R2 task published its screened evidence promptly, which is why the loss is bounded rather than
total. Still durable in the repository at the accepted executed candidate `a5e26bba`:

* `development/r2_end_to_end_residual_policy/candidate_a5e26bba_execution/`
  — `controls.json` (20 controls, 20 PASS), `pytest.txt`, `pytest_exit.txt`, `pytest_session.json`,
  `repo_pre.txt`/`repo_post.txt`, `runtime_pre.txt`/`runtime_post.txt`,
  `isolation_pre.txt`/`isolation_post.txt`, `brokers.json`, `boundaries.json`,
  all boundary journals with per-message decisions, `r2a_vector_applicability_matrix.csv`,
  `R2A_RECONCILIATION.md`, `R2C_VERSION_EVIDENCE.json`, `SANITIZATION_LEDGER.json`,
  `MANIFEST.json`.
* `development/r2_end_to_end_residual_policy/attempt_01_failed … attempt_08_failed/`
  — the eight failed attempts with their transcripts, control summaries and the relevant journals.
* `R2_END_TO_END_RESIDUAL_POLICY.md` — the narrative record including the attempt table.

Manifest re-verification performed in **this** session against the committed blobs:

```
MANIFEST_SHA256          36ca8fd1e517b9a847fb0039cee204d1b0c0a150ef8a2dbdfa9821771fd20796  (matches Central)
MANIFEST_LISTED_FILES    42
RECOMPUTED_MISMATCHES    0
```

## 3. What is unrecoverable

See `unavailable_artifacts.json` for the machine-readable inventory. In summary: the provisioning
transcript, archive download/checksum observations **as originally emitted**, the native build
command log, the ELF/SONAME/linkage probe outputs, `runtime_identity.json` itself, the Domain B
content-list aggregation input, the `pip`/package inventory as originally listed, and the literal
`r2_exec.sh` wrapper.

The *values* of Domains A, B and C from the R2 execution are still published
(`candidate_a5e26bba_execution/runtime_pre.txt` and `runtime_post.txt`, identical pre/post):

```
DOMAIN_A  6430c9facc54b2a78304b5bc9d9c749a6d395fe3e5ad54b46e774ff44b3b9d0c
DOMAIN_B  8f6b6187e3c4ca2c9e6be01d6913702d2033afae1bbe256b37d0fab192cc0bf8
DOMAIN_C  openssl   3ece7b957a36cdbbe4dde080d96efe099dc46287bdb586687f277e4f20444c52
DOMAIN_C  mosquitto 8edc7c2a7e71637795bb697367de08e9d7d00e21f7550adb983859428dafdf42
```

**Important limitation, stated precisely:** these fingerprints are preserved as *observations*.
Their preimages are no longer available, so Domain A and Domain B are **not independently
recomputable** until their original inputs are recovered. This note does not claim otherwise, and
the corrective session does not recompute them from a fresh build and present the result as the
historical record. A fresh build produces a *new*, separately attributed identity.

## 4. What was NOT done, and why

* No reconstruction was performed to regenerate the missing historical transcripts. Recreating a
  build log and labelling it as the historical log would be fabrication.
* No historical measurement was reconstructed, re-derived or back-filled.
* No published R2 value was recomputed and then presented as originally measured.
* No old test was re-run solely to produce a historical-looking transcript.

## 5. Consequence for this assignment

The corrective candidate's own runtime evidence is captured prospectively and completely
(`runtime_qualification/`), under a runtime identity that is established and attributable to
*this* candidate. The historical R2 identity remains a preserved-but-not-recomputable observation,
which is the honest disposition and is recorded in the coordination packet as
`UNAVAILABLE_ORIGINAL_ARTIFACTS`.
