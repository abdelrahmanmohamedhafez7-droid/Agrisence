# CP01-B-R3 persistent-Linux-host handoff

DISPOSITION=`BLOCKED_PERSISTENT_HOST_REQUIRED`  
CAUSE=The exact R2 workspace, execution checkout and installed runtime are absent.  
ARENA_REBUILD=NOT_AUTHORIZED; reconstruction attempts in R3=`0`.  
APPLICATION_EXECUTION_IN_R3=NONE.

This is an implementation-ready handoff for a **separately authorized, bounded
persistent-host qualification**. It is not approval to install on the owner's
machine, create infrastructure, run another Arena build, or treat a new native
build as approved by the R2 reuse decision.

Paths below are relative to the active backend unless absolute. The companion
`persistent-host-materials.json` is the machine-readable inventory: all command
and source hashes, all 123 package pins, all 11 archive pins, all 49 proof paths,
native identities, test selections, dependency observations and resource records.

## 1. Authoritative source and evidence identities

- Origin: `https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git`
- Execution/publication branch: `arena/d047b5b9-agrisence`
- **Application execution subject:** `9055dcc85cfc237aa731f6503ed47337d3965b81`
- **Execution tree:** `0c1d851b5517dcd974e79872b1def0e6c497fcc6`
- Backend: `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/`
- Canonical source: `parallel/central-integration` at `41db190a46bd7427c0077035df8d13c0ceb34a22` (immutable).
- Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`, tree `cf71d1ce232ab7dec89c947be0c9bf8dddb3f1d6`.
- CP00: `93d6b52101409f22db39448eee9b2ef835fac833`.
- CP01-A source: `7652f0c27e9624880f5c7b53d196f9df7a8a876c`, tree `d005143f96c76f3785cff8ad16ec7ea3986aeb19`.
- CP01-A evidence: `0644da84d2b874e100bd260b2bfea3dd93be2399`.
- CP01-B/R1/R2 blocked: `32da624fc93fd4a7b45c517b94c57783e38ecaf1` → `80e7a6c85685583ece050ed5701a2aa54cbda322` → `9055dcc85cfc237aa731f6503ed47337d3965b81`.

Read-only R3 verification found 3,285 leaves, exact linear ancestry, 208
source-to-current additive evidence paths, 24/24 payload files, 126/126 protected
paths, 26/26 scientific artifacts, 73 S3 source identities and 22 conditions.
Later evidence commits may advance the publication branch; they do **not** change
this application execution subject.

Frozen A1–A6, respectively: `41db190a46bd7427c0077035df8d13c0ceb34a22`,
`73075c2952d1fc4d42a82735e09a883f5443d150`,
`2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4`,
`40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9`,
`40e6eb71f4ffa1e720a82bcff31dd6ed13ae07dd`,
`0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c`.
Do not adopt A5/A6 or consume moving A7.

## 2. Immutable build/package inputs

Set `R2=docs/M3/central_integration/evidence/cp01-b/r2-environment-recovery`.

| Input | Immutable path | SHA-256 / count |
|---|---|---|
| Original archive manifest | `$R2/runtime/source-archives-original.sha256` | `bf14438adab2705a6cd81ede13f9aff92cb5507883aab400e5b028106d5a583f`; 11 |
| R2 path-specific archive manifest | `$R2/runtime/source-archives.sha256` | `66c05ba536a1f40b0bf143157af4b6df263a78131a66d43d349c23d12e14390d`; same ordered relative paths/hashes |
| Approved package inventory | `$R2/runtime/runtime-preflight-freeze.txt` | `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`; 123 lines |
| Build-tool inventory | `$R2/runtime/build-tools-freeze.txt` | meson 1.9.2, ninja 1.13.0, pkgconf 3.0.7.post0, pkgconfig 1.5.5; complete hash in JSON |
| Build result/tail/log identity | `$R2/runtime/build.exit`, `build-tail.txt`, `build-log-identity.txt` | exit 0; private complete log 2,999,904 bytes, SHA `57bdb4c18fa42ac0456f98b703de882fe345b317cc37826b05adde9d50b2a82e` |

The package file is byte-equal to
`docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt`.
The original archive manifest contains old absolute paths. On a new root, compare
ordered runtime-relative names and hashes; do not edit the historical manifest.

Five verified preceding checksum manifests are CP00
`cp00-r1/PRESERVATION_SHA256SUMS` (147), CP01-A `cp01-a/PUBLISHED_SHA256SUMS`
(55), CP01-B `cp01-b/PUBLISHED_SHA256SUMS` (44), R1
`cp01-b/r1-runtime-reentry/PUBLISHED_SHA256SUMS` (23), and R2
`cp01-b/r2-environment-recovery/PUBLISHED_SHA256SUMS` (76). Their digest values
and every command/source digest are in `persistent-host-materials.json`.

## 3. Reviewed build commands — persistent host only

Use new private copies; never execute the published R2 paths blindly. Change only
`REPO`, `CROOT`, current attempt/output names and the separately approved native
candidate policy. Preserve tracked R2 scripts byte-identically.

| Order | Command source | SHA-256 |
|---|---|---|
| 1 | `$R2/commands/r2-fetch-verified-archives.sh` | `0ce7ebdd74cca8b6e78012506456a773fac7c10b28cf7d326a63b867a9c9e1bc` |
| 2 | `$R2/commands/r2-install-build-tools.sh` | `d2aea93b467e9215f1f128b0daf9174f7e9f079da23e197c4cc1d76340208821` |
| 3 | `$R2/commands/r2-run-runtime-build.sh` | `4aa31a284adb3c277b15b76b6b6778671561220b5726749d697f782dbf68af94` |

These call the immutable runtime implementation:

- `scripts/f02_b3_2_runtime/runtime.sh`: `fa6aa4f7c9b0fe81641cf4300f765d3b71eedf307dab1a0a294bd52092ece2bd`
- `build-native.sh`: `319ba07cea150feecd85129b1035649fd90eac4b16afd67f712f5ad12aa700b1`
- `build-python.sh`: `5bbbff615e948bc33c2f0136c1c5000cc873cb49f60277faa1724aea9b5d0543`
- `build-gl.sh`: `70e433da2cd1735835e385bb9afab96b2546c48494fb78101a62992a34aa799d`

After Central issues the separate host build decision, the reviewed order is:

```bash
# Adapt REPO and CROOT in new private copies first; require an absent CROOT runtime.
bash "$ORCH/r2-fetch-verified-archives.sh"   # exactly 11 pinned archives
bash "$ORCH/r2-install-build-tools.sh"       # Python 3.11.2 build tooling only
bash "$ORCH/r2-run-runtime-build.sh"         # one bounded build, complete log + exit
```

Do not repeat a failed build automatically, overwrite a partial installation, or
build GLVND merely to investigate byte variation.

## 4. Source-derived Linux dependencies and host capabilities

Required by the actual scripts on Linux x86_64:

- Bash, GCC and glibc development/link support (`-lm -ldl -lpthread`), `make`,
  `curl`, GNU `tar`, `sha256sum`, `sed`, `cp`, `ln`, `grep`, `find`, `awk`,
  `stat`, `readlink`, `ps`, `date`, Git and standard process/exit tools.
- Python **3.11.2** for the build-tool venv assertion; venv/pip support.
- Meson 1.9.2, Ninja 1.13.0, `pkg-config`/pkgconf 3.0.7.post0 and Python
  pkgconfig 1.5.5. Perl is required by OpenSSL configuration.
- Exact system runtime objects used by the scripts:
  `/usr/lib/x86_64-linux-gnu/libffi.so.8`, `liblzma.so.5`, `libX11.so.6`, and
  `libXext.so.6` in the same directory. Their actual resolved identities must be
  recorded; no silent substitution is allowed.
- `ldd`, plus `readelf`/`objdump` and `file` for reviewed ELF/SONAME qualification.
- A3 controls require owner/permission/symlink semantics, private 0700 roots,
  subprocess creation and **passwordless sudo** for the synthetic root-owned Q3
  stand-in (`sudo -n true`, root-only `chown`, then ownership restoration).
  `/tmp/a3-tmp` and `/tmp/agrisence-a3-control-protected` must initially be absent;
  never remove unexpected fixed-path material. No unrelated process may use the
  runtime during intentional `.pth` mutation.

A Debian-family mapping would normally review build-essential, Python 3.11.2 +
venv, curl, Git, Perl, pkg-config, libffi8, liblzma5, libx11-6, libxext6, sudo,
binutils and file. This is a **package-name hint, not an installation command or
verified host claim**. Do not assume the owner's WSL installation is suitable.

### Measured resources versus recommendation

R2 observed 2 logical CPUs, 3.8 GiB RAM (3.6 GiB initially available), zero swap,
a 21G filesystem with 19G initially available, and `make -j2`/Meson `-j2`.
Peak CPU, RAM and disk consumption were not measured; surviving installed size is
unavailable because the runtime disappeared. These observations do not prove a
capacity minimum.

An **unverified planning recommendation only** is a persistent x86_64 worker with
4 CPUs, 16 GiB RAM and 50 GiB free storage, with actual peak monitoring. Central
must qualify the selected host; reduce no safety requirement to fit capacity.

## 5. Platform paths requiring adaptation

Use one persistent execution workspace and a separate publication checkout:

```bash
export HOST_ROOT=/ADAPT/persistent/agrisence-cp01b-r3
export REPO="$HOST_ROOT/checkout"
export CROOT="$HOST_ROOT/a3-runtime"
export R="$CROOT/runtime"
export P="$R/venv/bin/python"
export OUT="$CROOT/evidence/cp01-b-r3"
export LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64"
```

Replace R2 `/home/user/central-integration-cp01-b-r2-arena-d047b5b9-attempt-001`
roots; `CENTRAL-INTEGRATION-CP01-B-R2-ATTEMPT-001`; `cp01-b-r2`; R2 authority
variables; and the old execution HEAD/tree. Use a fresh R3 attempt ID/nonce and
current output paths. If an existing runtime is reused, keep its explicit runtime
root separate from the fresh evidence root; never move/symlink it to satisfy a
path assumption.

Create a fresh ordinary execution clone at the exact application subject. If
publication evidence has advanced the remote, only the new private execution clone
may be reset to `9055dcc85cfc237aa731f6503ed47337d3965b81`; never reset the old
anomalous or canonical checkout. Require branch `arena/d047b5b9-agrisence`, tree
`0c1d851b5517dcd974e79872b1def0e6c497fcc6`, clean staged/unstaged/untracked/
ignored state and the complete static source gate.

## 6. Proposed qualification policy for a different persistent host

1. **Persistence:** demonstrate ownership, 0700 literal ancestors, non-tmpfs
   persistent storage and checkpoint survival across process/host restart before
   the long suite. A directory existing is not proof of durability.
2. **Single attributable build:** require all 11 archive hashes, the exact build
   script hashes/tool inventory, complete logs and Meson metadata. Record actual
   compiler, linker, host, flags, build roots and resolved system dependencies.
3. **New native candidate:** the four approved R2 digests apply only to the lost
   R2 installation, not prospective host binaries. Measure interpreter, libcrypto,
   libGL and libGLX plus libssl, libsqlite3, zlib and `.pth`; submit all new native
   identities for a separate bounded Central qualification. Do not rewrite R2/R3
   records or force historical bytes. The R2 GLVND variation explanation remains
   `NOT_FULLY_ESTABLISHED`.
4. **Finite GLVND attribution/compatibility:** verify the pinned GLVND 1.6.0,
   Xorg and Chromium archives; immutable `build-gl.sh`; surviving `meson-info`,
   `meson-log`, build options, `build.ninja`/`.ninja_log` and pkg-config metadata;
   private target containment; ELF x86_64 and SONAMEs; GL → GLX/GLdispatch and
   applicable X11/Xext linkage; resolved dependency identities; no `not found` or
   unexpected native substitution. Use `readelf`/`objdump` before reviewed `ldd`.
   Build-path variation is only a hypothesis. No binary-equivalence or universal
   GLVND certification is claimed.
5. **Independent reentry:** establish `LD_LIBRARY_PATH` first. Initial probe is
   `"$P" -E -s -S -B`; require venv/base prefix resolution and no site/user
   customization. Inventory every `.pth` before dependency startup. Require
   CPython 3.12.12, SQLite 3.50.4 and exact source ID, OpenSSL 3.0.20, zlib 1.3.1,
   GLVND 1.6.0, dependency imports including OpenCV, CPU-only/no CUDA,
   `YOLO_AUTOINSTALL=False`, successful `pip check`, byte-exact 123-line freeze,
   and `runtime.sh --preflight` success. Runtime-only imports and in-memory SQLite
   are allowed; application imports are not.
6. **Fresh authority:** only after every gate passes, bind current execution
   HEAD/tree, checkout, actual native/freeze identities, protected observations,
   adapted orchestration hashes, attempt nonce and verifier disposition. Reverify
   immediately before dispatch. Both parent DB variables must be absent.

R2 build-time preflight output is historical only. It is not host reentry proof.

## 7. Corrected orchestration and exact execution stages

Reuse `$R2/commands/` and verify every hash in `persistent-host-materials.json`.
Important sources include `r2_initial_startup.py`, `r2_runtime_static_gate.py`,
`r2_runtime_dependency_gate.py`, `r2_finalize_runtime.py`,
`r2_create_authority.py`, `r2_assert_authority.py`, `r2_runtime_reverify.py`,
`r2_application_stages.sh`, `r2_inference_attestation.py`,
`r2_measure_execution_issues.py`, and `r2_composed_proof_verifier.py`.
Private native-policy adaptations must not weaken A3 launch/database guards.
The accepted R2 fixture preflight (49 suites/3,795 cases) and five causal
rejections are preparation evidence only; rerun fixture controls only if private
verifier semantics change.

Execute in this order after authority:

1. **A3 first:** `scripts/f02_b3_2_runtime/parallel_a3/a3_controls.py`, 121/121,
   including Q1 fail-closed post-state, Q2 suppressed startup and Q3 canonical
   private root. Consume fresh `$A3_ROOT/evidence/control-suite.json`; restore the
   approved `.pth`; stop on failure.
2. **Disease, 146:** exactly `tests_disease/test_parallel_s4_cucumber_hybrid.py`,
   `tests_disease/test_parallel_s4_f03_inconclusive_partitions.py`,
   `tests_disease/test_parallel_s4_f03_sentinel_identity.py`,
   `tests_disease/test_parallel_s4_f04_ancillary_lifecycle.py`,
   `tests_disease/test_parallel_s4_image_validation.py`,
   `tests_disease/test_parallel_s4_integration_seams.py`,
   `tests_disease/test_parallel_s4_lifecycle_cache.py`,
   `tests_disease/test_parallel_s4_rule5_guidance.py`, and
   `tests_disease/test_parallel_s4_tomato_model.py`. Require real frozen
   tomato/cucumber nodes recorded in the JSON, including direct/route inference
   and cucumber debug/fusion; mock-only controls do not count.
3. **Workflows, 74:** `tests/test_m3_b_multipart_rule5.py`,
   `tests/test_unified_disease_phase4.py`, `tests/test_m3_c_workflow.py`,
   `tests/test_unified_workflow_v2.py`.
4. **S1, 265:** `tests/test_f02_b3_2_s1.py` and `_r1.py` through `_r5.py`.
5. **S2, 140:** `tests/test_f02_b3_2_s2.py` and `_r2.py`.
6. **S3, 3,795:** the exact 49-entry `proof_files` array in
   `docs/M3/central_integration/evidence/cp01-a/s3-proof-handoff.json`, SHA
   `007ce8b4c3b41317f7a5ae8dae146fb10b38ae8de90122438374123853c91b38`.
   Run `scripts/generate_f02_b3_2_partial_matrix.py --check` read-only through
   the guarded boundary. Compose fresh JUnit, actual wrapper/generator verdicts,
   measured execution issues and isolation/protected observations with the
   corrected verifier. Never use historical fixture, original strict-audit main,
   a prepopulated empty issue list, or `STRICT_COMPLETION=PASS`.
7. **Full regression:** `tests tests_disease`; expect 7,804 collected / 7,803
   passed / 0 failed / 0 errors / 1 skipped. Sole conditional skip:
   `tests_disease.test_integration_contracts::test_missing_ultralytics_never_silent_classifier_fallback`,
   `Ultralytics installed; test the full cucumber model separately`.

Every application pytest/script must use the accepted A3 guarded wrapper and
suppressed launcher, unique private DB and child environment/application/store/
`PRAGMA main` attestation. Record producer, verifier, logging, wrapper and
enclosing exits. Expected counts never justify editing/filtering tests or source.

## 8. Evidence persistence and publication boundaries

Preserve every completed stage immediately on proven persistent storage. Keep the
execution checkout clean and at the exact application subject. After each stage
reverify runtime/native/freeze/`.pth`, private assignments, child attestations,
protected/default DB absence, source/scientific identities, process exits and
cleanup. Propagate every mandatory failure to an unsuccessful enclosing result.

Only publish screened attributable text/JSON/JUnit/test records, relevant private
scripts, inventories and checksums under:

`docs/M3/central_integration/evidence/cp01-b/r3-existing-runtime-reuse/**`

Never publish runtimes, native binaries, archives, models, caches, DBs/sidecars,
credentials or owner data. In a **separate ordinary publication checkout**, use an
explicit reviewed path list (including ignored logs/JUnit only by exact path):

```bash
git diff --exit-code && git diff --cached --exit-code
git add -f --pathspec-from-file="$REVIEWED_REPO_RELATIVE_PATHS"
# Require only additions under the R3 prefix; verify disk/index/commit manifests.
git commit -m "docs: record CP01-B R3 persistent-host evidence"
git push origin HEAD:refs/heads/arena/d047b5b9-agrisence
```

Normal non-force push only. Verify actual final remote HEAD/tree, manifest path
and digest completeness, all six frozen refs and canonical Central. No merge, PR,
deployment, protected DB migration, scientific modification or physical actuation.

## 9. Remaining authorization and stop conditions

The host must complete source/static gates, attributable native qualification,
independent reentry, fresh authority, 121 controls, all focused execution and real
inference, fresh S3/composed semantics, generator check and full regression.
Integrated S4 acceptance remains subject to independent Central review; no new
historical strict completion is claimed. S5 is not started or authorized.

On missing inputs, native/provenance/linkage/startup/freeze mismatch, failed A3 or
application gate, unexpected DB/source/artifact state, or environment loss: stop,
preserve attributable evidence and return the precise failure. Do not enter a
build/retry loop or hide successful earlier stages behind a later failure.
