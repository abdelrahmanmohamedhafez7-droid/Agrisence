# G06-S02-R1 — corrected qualification runbook (additive to `G06_S02_QUALIFICATION_RUNBOOK.md`)

**Directive:** GC-G06-S02, checkpoint CP01.
**Document class:** procedure + execution record. It qualifies only what §5 measured.
**Status of the published S01 runbook:** preserved unchanged as historical evidence
(`G06_S02_QUALIFICATION_RUNBOOK.md`). This file does not edit it; it corrects it, states which of its
claims were wrong, and records what was actually executed.

---

## 1. Two errors in the published runbook that had to be corrected before anything could be executed

### C1. "The recovery machinery is absent from the candidate checkout"

The S01 runbook concluded that because the cold-recovery driver is not in the candidate tree, there is no
sanctioned recovery to run — so nothing beyond the sandbox was attempted. **That inference was wrong.** The
machinery exists, reviewed and pinned, on its own ref:

| Artifact | Value |
| --- | --- |
| ref | `refs/remotes/origin/parallel/p1-runtime-recovery` |
| source commit | `ad830a793ad56cad5f70dbb5585f406704bf2a18` |
| entry commit to recover | `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` |
| runtime transfer contract | `52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a` |
| driver | `scripts/parallel/p1-runtime/recover_runtime.py` + `cold_recovery.py` + `intake.py` |
| inputs | `docs/M3/parallel/P1-runtime/RECOVERY_INPUT_LOCK.json` (166 pinned URLs) |

"Absent from this checkout" is not "does not exist". The transfer unit is *source commits + the input lock +
the canonical identity document* — never a copied virtualenv.

### C2. "15 GiB passes, so space is no longer the binding constraint"

The S01 runbook read a passing C02/C03 gate as if it implied the rest. It does not. The driver carries
thirteen independent gates, and the one that binds a rebuild is **C09's 11 GiB pre-install headroom**
(plus a 768 MiB per-wheel floor), not the initial 15 GiB. Measured here (§3): the initial gate passed with
16.9 GiB free and C09 still had only ~13 GiB to start from, i.e. it passed by ~1.2 GiB, not comfortably.
Every gate must be measured, not inferred from a neighbouring gate that passed.

---

## 2. Route A and Route B are different claims

| | Route A — surviving qualified runtime | Route B — sanctioned cold recovery |
| --- | --- | --- |
| What it is | the original accepted A06 runtime still exists at its canonical prefix with its original binaries | the pinned driver rebuilds a runtime from locked inputs and *measures a new identity* |
| What it proves | the canonical A06 identity, unchanged | that the platform can be reconstituted from locked inputs, and a new measured identity exists |
| What it cannot prove | nothing about reconstitutability | **never** the old A06 fingerprint; compiler-produced binaries differ |
| Canonical A06 selectors | can pass | cannot pass until an authorized rebinding records the new identity |

Route A is not available in this allocation: `/home/user/agrisence-a3/runtime` (the A06 test's pinned
runtime prefix) and `/home/user/p1s17-broker` do not exist. Route B **was** executed.

---

## 3. Measured host packet (this allocation, 2026-12-19)

| Quantity | Measured | Gate | Verdict |
| --- | --- | --- | --- |
| CPU / ABI | x86-64, 2 vCPU, glibc 2.36 (Debian 12) | C02 ABI probe | pass |
| RAM | MemAvailable 3.66 GB / MemTotal 4.03 GB | ≥ 2.5 GB | pass |
| Free space (start) | 18,128,154,624 B = **16.88 GiB** of a 20.34 GiB volume | 15 GiB | pass |
| Free inodes | 5,622,432 | archive population | pass |
| Native toolchain | gcc, make, ld, perl, git, curl, tar, sha256sum, objdump, bash present | C04–C06 | pass |
| `python3.12` on the host | absent (3.11.2 only) | not required — the runtime *builds* 3.12 | pass |
| `pkg-config` on the host | absent | not required — meson/ninja/pkg-config come from the six locked build-tool wheels (4.62 MB) | pass |
| GL / X libraries | `libGL.so.1` absent from the host, present in the runtime's own `deps/lib` (C07 builds glvnd) | `LD_LIBRARY_PATH=$R/deps/lib:$R/deps/lib64` | pass |
| Authorized artifacts | 11 archives = **499.3 MB** (chromium-net 323.1, sqlite-header 123.0, cpython 27.7, openssl 15.4, sqlite 4.5, rest < 2 MB); 123 scientific wheels; broker = Mosquitto 2.0.23 + Paho 2.1.0 | C03/C08 | pass |
| Free space trajectory | 16.9 GiB at C01 → 13.0 GiB at C08 → 6.9 GiB at C09 → **6.4 GiB** at C13 | C09 needs 11 GiB, `recover_runtime.FLOOR` 12 GiB cold | **pass, margin ≈ 1.2 GiB** |

The volume is the binding resource, not the CPU and not the toolchain. On this allocation the whole pipeline
fits with ~1 GiB of slack; an allocation with less than 20 GiB total free is not safe to schedule against.

---

## 4. The executed procedure (reproducible, with the one operational correction that was needed)

```bash
# 1. the entry commit, as a discrete checkout (never inside the candidate working tree)
git worktree add /tmp/p1-entry f2b79f4580686f2c9b71614b335bb06bd35d9e1f
E=/tmp/p1-entry/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
cd "$E"

# 2. three isolated private roots, 0700, owner-only, outside the repository, same filesystem
umask 077; R=$(mktemp -d /tmp/p1-runtime.XXXXXXXX); Q=$(mktemp -d /tmp/p1-broker.XXXXXXXX); X=$(mktemp -d /tmp/p1-evidence.XXXXXXXX)

# 3. cold recovery
/usr/bin/python3 -B scripts/parallel/p1-runtime/recover_runtime.py recover "$R" \
  --cold --broker "$Q" --evidence "$X" --entry f2b79f4580686f2c9b71614b335bb06bd35d9e1f
```

### 4.1 The one correction: verified-byte intake, not clock-bounded intake

The first run reached **C03** and stopped:

```
"disposition": "BLOCKED", "stage": "C03", "completed_stages": ["C01","C02"],
"first_failure": "native input unavailable: src/sqlite-header.tar.gz;
                  expected 122998606 bytes SHA-256 6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d"
```

`intake.py` acquires each archive with `curl -fLsS --max-time 90 --max-filesize <cap>`; the pinned
`nodejs/node@d795edb5…` archive is 123 MB and did not finish inside that clock in that run. The archive
itself is intact and immutable — re-fetched independently:

```
http=200 bytes=122998606 sha256=6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d   ✔ exact
```

The sanctioned remedy is the driver's own `--input-cache`: a private directory with the *same*
`cache_relative` layout, whose entries are verified against the lock's `expected_sha256` **and**
`actual_bytes` before use. With the seven archives the first attempt had already verified plus this
byte-exact copy (eight of eleven seeded), a fresh `recover --cold --input-cache /tmp/p1-cache` completed
all thirteen stages. **`resume` is not the recovery path for this state** — it correctly refuses
(`nonempty target roots without recovery identity`) when C01 never wrote the target identity.

Timing: C01 15:24 → C13 15:38, ≈ 13.5 minutes wall clock; no stage approached its own timeout.

### 4.2 Stage outcome

```
"disposition": "COLD_RUNTIME_QUALIFIED"
"stages": ["C01"…"C13"], "scratch_removed": true, "subject": "f2b79f45…", "contract": "52ac9491…"
```

Receipts preserved in the candidate: `docs/M3/central_integration/evidence/g06/s02-runtime/receipts/`
(thirteen `Cnn.json` + attempt journals + `target.json`).

---

## 5. What the qualified runtime actually measured

| Quantity | Measured value |
| --- | --- |
| interpreter | `python312/bin/python3.12` → **Python 3.12.12**, binary SHA-256 `5de12a02b663…7c59`, 31,457,240 B |
| canonical package set | `pip freeze --all` → **123 lines**, SHA-256 `75d305cf99f9…9597` (= the lock's canonical freeze) |
| torch / numpy / ultralytics | 2.11.0+cu130 / 2.1.3 / 8.4.192 (CUDA masked: `CUDA_VISIBLE_DEVICES=-1`, `cuda.is_available() == False`) |
| scientific stack | lightgbm 4.6.0, xgboost 3.1.3, scipy 1.18.1, pandas 2.2.3, pillow 13.0.0, opencv-python 5.1.0.95, torchvision 0.26.0 |
| native libs | 25 recorded in `runtime-identity.json` (libffi, liblzma, libGL/GLX/GLdispatch, libsqlite3, libz, libssl/libcrypto) |
| broker | Mosquitto 2.0.23 rebuilt; `src/mosquitto` `c8f14b56…826f`, `libmosquitto.so.1` `29b7abfe…a907`, `f04_identity_forward.so` `d5eb0f8c…4bcc` |
| cool-down | `scratch_removed: true`; C10–C13 live broker/plugin/identity gates passed on the rebuild |

**Important, and not to be smoothed over:** the three broker digests do **not** equal the constants pinned in
`tests/f04_a06_binding.py` (`27162c7b…`, `1698538b…`, `f77c6cd8…`). A rebuild produces different
compiler output; the contract explicitly forbids requiring identical binary hashes across prefixes and asks
for independent semantic and linkage qualification instead — which C10–C13 performed. But it means:

> **Route B produced a new, measured identity. It did not and cannot reproduce the accepted A06 fingerprint.**

---

## 6. CP02 consequence: the canonical A06 selectors do not pass, and must not be made to pass

Executed on the recovered interpreter (`tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one`,
`tests/test_f04_d40_a06_binding.py` — 10 collected):

```
5 failed, 5 passed      (the five failures are the positive identity paths)
  AssertionError: mandatory runtime absent          tests/f04_a06_binding.py:57
  (require_target pins RUNTIME=/home/user/agrisence-a3/runtime, BROKER=/home/user/p1s17-broker;
   the negative controls N01/N05/N06 pass, because they only require a refusal)
```

The five positive controls cannot pass here for two independent reasons, both measured:

1. the accepted prefixes do not exist in this allocation, and
2. even staged at those paths, the rebuilt binaries carry different digests (§5).

Making them green would require either copying the historical digests over the new ones or re-baselining
the A06 export — both forbidden. **The required result of CP02 (10 passed) is therefore not met, and CP02 is
reported as environment-blocked, not as passed.** The one thing CP02 needed from the environment — a
runtime whose identity can be recorded — has been delivered; what it needs next is an *authorized
rebinding*, which this checkpoint may not perform.

---

## 7. Finite remaining prerequisites (the host requirement packet)

Nothing below is a request for another engineering cycle. Each row is a property of the *allocation*, and
every engineering item that can be closed without it has been closed.

| # | Requirement | Measured now | Why it is needed |
| --- | --- | --- | --- |
| H1 | The accepted A06 prefixes must exist: `/home/user/agrisence-a3/runtime` and `/home/user/p1s17-broker`, **persisted across turns** | absent; the sandbox exposes only the Git workspace, and the contract forbids storing a runtime in Git | CP02's five positive A06 controls address exactly these paths |
| H2 | An authorized A06 **rebinding** decision for a Route B identity (new prefix + new native/broker digests recorded as the new baseline) | not authorized; not performed | without it, a rebuilt runtime can never satisfy a fingerprint bound to the old one |
| H3 | ≥ 20 GiB free on one filesystem for the recovery, with C09's 11 GiB headroom | 16.88 GiB at start, 6.4 GiB at the end (passes, ~1 GiB slack) | repeatability margin for a durable rebuild |
| H4 | Trusted adapter credential `AGRISENCE_TRUSTED_ADAPTER_TOKEN` for `POST /api/v1/readings` | absent | the six-reading climate cycle |
| H5 | An authorized push provider (APNs/FCM) for the recipient set | absent | notification delivery, not notification construction |
| H6 | A camera capture source, or an authorized capture artifact with recorded provenance | no camera; a provenance-recorded still image was used instead (§8) | camera/alert correspondence |
| H7 | Physical enablement authorization | `PHYSICAL_ENABLEMENT=FALSE` stays | physical actuation is out of scope by standing boundary |

---

## 8. What *was* possible, and therefore was done

The recovered runtime executes the real product models. Measured on CPU, weights digest-verified by the
package's own guard, `models/cucumber/v1` frozen policy `hybrid-selective-fusion-v1`:

| Artifact (provenance) | SHA-256 | Result |
| --- | --- | --- |
| `cucumber-leaf-closeup-…-1.jpg` (image search; WSU Mount Vernon extension pathology gallery) | `cd7df4ce…afef` | `Anthracnose`, 97.92, `accepted`, `cucumber-model-v1.0.0`, 0.44 s |
| `cucumber-leaf-closeup-…-2.jpg` (image search; stock photo, downy-mildew caption) | `e1338c02…1a23` | `Downy_Mildew`, 88.37, `accepted`, 0.11 s |
| synthetic uniform grey 640×480 (**not** a capture, unusable-input probe) | `d7a63f76…6858` | `Downy_Mildew`, **32.78, `accepted`** |

Evidence: `docs/M3/central_integration/evidence/g06/s02-runtime/real-inference.json`.

Three honest observations, none of them a MOD closure:

1. The first artifact is captioned *downy mildew* by its source and the model returned *Anthracnose* at
   97.92. That is reported as measured output; the policy itself declares
   `clinical_or_agronomic_diagnosis_certified: false`, so no correctness claim follows either way.
2. The unusable-input probe returned a confident *class* rather than an abstention, while the policy fields
   `knn_gate` and `automatic_leaf_miner_abstention` are both `false` and
   `general_unknown_detection_certified: false`. This is a **residual**: `not_supported_for_unusable_input`
   must not be read as "the package abstains". It does not.
3. These are software-path executions on provenance-recorded artifacts. They are not a camera capture, not a
   commissioned sensor, and not a physical-path verification.

---

## 9. Documents this checkpoint leaves behind

- `s02-runtime/receipts/` — C01–C13 receipts and `target.json` (runtime prefix, broker prefix, entry, contract).
- `s02-runtime/runtime-identity.json` + `freeze-all.txt` — the new measured identity, recorded independently.
- `s02-runtime/real-inference.json` — the three real model executions above.
- `s02-runtime/artifacts/` — the two provenance-recorded still images (`cd7df4ce…`, `e1338c02…`), kept
  with the evidence they belong to.
- `G06_S02_CP00_EVALUATION_ROUTE_AUTHORIZATION.md` — the B6 correction.
