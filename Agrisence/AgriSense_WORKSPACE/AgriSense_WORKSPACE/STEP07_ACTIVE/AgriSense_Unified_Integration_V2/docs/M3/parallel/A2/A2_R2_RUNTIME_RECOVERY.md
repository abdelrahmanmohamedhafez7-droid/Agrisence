# A2-R2 environment recovery record (bounded exact-runtime reconstruction)

Authorization: `A2_CP02_R2_ENV_RECOVERY=AUTHORIZED_BOUNDED_EXACT_RUNTIME_RECONSTRUCTION`
under `A2_CP02_R2_RUNTIME_RECOVERY_AND_CONTINUATION.md`.  This record stores
the textual recovery evidence durably in the repository (per §5 of the
authorization).  Original payload bytes were transferred once from the
authorization document and are never retransmitted or recreated.

## 1. Workspace state before recovery (§2 preflight)

- Second sandbox git-history reset detected: local branch
  `arena/33eb9825-agrisence` had returned to baseline
  `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` with all A2 files surviving as
  untracked/ignored files (30 untracked + 19 ignored paths).
- Remote branch HEAD was the expected published `cd269188ef33e69c8d83873b3cd031580706dbdd`
  (5 commits over baseline); remote source = baseline; A1 remote
  `895ecdc4…` observational only; single worktree; origin URL correct; no
  credentials in logs.
- Recovery executed exactly per authorization: `git fetch` → byte-verified
  every untracked + ignored file against the remote `cd269188` blobs
  (30/30 and 19/19 MATCH, 0 DIFF, 0 NOTIN) → backup copy to
  `/tmp/agrisence-a2-recovery2.wVeEHXfS` → removed byte-identical duplicates →
  `git merge --ff-only cd269188ef33e69c8d83873b3cd031580706dbdd`.
- Post-recovery: HEAD = `cd269188ef33e69c8d83873b3cd031580706dbdd`,
  tree = `3816137289c1fea9b6908efc2143c14d3fa73504`, porcelain clean,
  `d57dfd05…...HEAD` left/right = 0/5.  No reset, no force-push, no
  overwrite of any unexpected remote HEAD.

## 2. Embedded original materials (§4)

The authorization's embedded base64 payloads were decoded verbatim (the
command block was extracted programmatically from the authorization file,
not retyped) into a fresh
`mktemp -d /tmp/agrisence-a2-recovery-materials.XXXXXXXX`:

```
run_a2.sh: bytes=1324 sha256=2a3517dc3a83304d0db5552134af5225d61b22a847156a47c96208f798397bca
package-freeze.txt: bytes=2292 sha256=75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597
ORIGINAL_MEMBER_TRANSFER=PASS
RECOVERY_MATERIALS=/tmp/agrisence-a2-recovery-materials.FErqssKH
```

Both digests match the authorization's required identities.  The freeze
payload is byte-identical to the recorded repository baseline
`docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt`
(`cmp` clean).  An earlier aborted decode attempt left an empty staging
directory `/tmp/agrisence-a2-recovery-materials.S3jXKjYr` (no files written;
preserved as a failed-attempt artifact).  The launcher's embedded absolute
paths were verified to match the actual workspace (HOME/cache/runtime/
backend-root paths all present on this host).

## 3. Immutable build inputs verified (§5)

All five R12 inputs match the R12 baseline blobs exactly:

```
MATCH_R12 scripts/f02_b3_2_runtime/runtime.sh (08cb0a79f83b532b6a142ed4ce1e789e58142201)
MATCH_R12 scripts/f02_b3_2_runtime/build-native.sh (aa39cf30099759940f2ca8fc6b4c51299eb1c93b)
MATCH_R12 scripts/f02_b3_2_runtime/build-python.sh (5d01047bb42b233e56f6891776bdea09ff349ee6)
MATCH_R12 scripts/f02_b3_2_runtime/build-gl.sh (0a6c4b6480896f6fc125870dcdcbd3d6a0d5934a)
MATCH_R12 docs/M3/M3_F_F02_B3_2_RUNTIME_BUILD_COMMAND_MANIFEST.md (eb61f668de52ac3a2f32c31fd13a843c9671df49)
```

Pinned constraint file: `docs/M3/evidence/cp06-2/pip-freeze-before.txt`
(sha256 `5315e2ed07ce6bd9cc59602a8e71a624db86890e0caf3091ac0323bc09fb198d`).

## 4. Build-tool bootstrap (A2-owned, never agriSense-f02)

System lacked `meson`, `ninja`, `pkg-config`.  Bootstrapped an A2-owned
tools venv at `/home/user/.cache/agrisence-a2/build-tools-venv` with the
exact historical pins from the R12 manifest:

```
meson==1.9.2
ninja==1.13.0
pkgconf==3.0.7.post0
pkgconfig==1.5.5
BOOTSTRAP_PYTHON=Python 3.11.2
```

`AGRISENCE_BUILD_TOOLS=/home/user/.cache/agrisence-a2/build-tools-venv/bin`
was set explicitly on every build invocation (the build-gl.sh default
`/home/user/.cache/agrisence-f02/venv/bin` was never used — that path does
not exist and was never created).  No system-wide installs.

## 5. Reconstruction command (exact, single-line env)

```
env AGRISENCE_RUNTIME_ROOT=/home/user/.cache/agrisence-a2/runtime AGRISENCE_BUILD_TOOLS=/home/user/.cache/agrisence-a2/build-tools-venv/bin PATH=/home/user/.cache/agrisence-a2/build-tools-venv/bin:$PATH bash /home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/scripts/f02_b3_2_runtime/runtime.sh --build
```

Full build log: `/tmp/agrisence-a2/runtime-build.log`.  Outcome:

```
LOCAL_RUNTIME_PREFLIGHT=PASS; portable deployment and independent approval not established
BUILD_EXIT=0
```

The script's own refusal guard (`Refusing to rebuild over existing Python or
venv`) confirmed the target was absent before building.  Downloads came only
from `codeload.github.com` with the R12-pinned archive SHA checks inside the
immutable scripts.

## 6. Required identities verified (§5)

Probe executed with launcher-equivalent environment
(`LD_LIBRARY_PATH=$R/deps/lib:$R/deps/lib64 YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1`):

```
IDENTITY_OK 3.12.12 OpenSSL 3.0.20 7 Apr 2026 3.50.4 1.3.1 2.11.0+cu130 0.26.0+cu130 2.20.0 5.1.0
sqlite_source_id = 2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3
freeze sha256 = 75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597 (cmp clean vs recorded baseline)
pip check = clean (inside script preflight)
native lib linkage: _ssl/_sqlite3/zlib -> $R/deps; libGL.so.1 -> libGLX -> $R/deps (inside script preflight)
AUTOINSTALL off, CUDA unavailable (inside script preflight)
```

Note: `torch.__version__` reports the local `+cu130` build suffix while the
freeze line is `torch==2.11.0`; the freeze comparison (the authoritative
identity) is byte-clean.  Identity probe without `YOLO_AUTOINSTALL=False`
shows `AUTOINSTALL=True` — that is the ultralytics default when the variable
is unset; the launcher always sets it to `False` (verified).

## 7. Legitimate runtime components restored (§5)

- **Launcher**: the original `run_a2.sh` bytes staged at
  `/tmp/agrisence-a2/run_a2.sh` (mode 0755), sha256
  `2a3517dc3a83304d0db5552134af5225d61b22a847156a47c96208f798397bca` —
  the same path recorded in the R1 runtime-identity evidence.  Smoke test:
  `LAUNCHER_OK 3.12.12 NODBVAR NOWRONG` (launcher does not set either DB
  variable; caller must provide `AGRISENSE_DB_PATH`).
- **Torch-first pytest plugin**: `runtime/pytest-plugin/cp06_torch_first.py`
  restored from the documented R12 recipe (sha256
  `20a89f14c73a09d3beeca76da148ea424c32065744ead90d9fc4bd41b8d094b1`),
  content exactly a docstring plus `import torch` then `import torchvision`,
  no pytest hooks — as recorded in `M3_F_F02_B3_2_RUNTIME_BUILD_COMMAND_MANIFEST.md`
  and the CP06 regression docs.
- **A2 directories**: `/home/user/.agrisence-a2` (HOME/config/data),
  `/home/user/.cache/agrisence-a2` (cache/torch/keras/matplotlib/runtime),
  `/tmp/agrisence-a2/tmp` (TMPDIR).
- No historical DB was opened, restored, deleted or migrated.  No
  system-wide installs.  No shared script/requirements edits.  No
  `sitecustomize` or diagnostic startup file was created anywhere.

## 8. What was NOT recovered (disclosure)

- The R1-era `/tmp/agrisence-a2/run_a2.sh` and runtime directory contents
  were wiped by the sandbox resets along with the git history; recovery used
  only the authorization-embedded originals and the immutable in-repository
  build scripts.  Build outputs are ephemeral and untracked (consistent with
  the R12 manifest).  CP01 archives remain outside the repository and were
  not retransmitted.
- ENV-002 permanent limitation is unchanged
  (`A2_ENV_002=DOCUMENTED_HISTORICAL_LIMITATION`,
  `INITIAL_DATABASE_FINGERPRINT=UNAVAILABLE`,
  `PREEXISTING_DATABASE_IMPACT=NOT_FULLY_PROVABLE`).

## §9 CP02-R3 preservation addendum (2026-12-01)

R3 reused the functioning runtime (NO rebuild authorized or performed).
Before any mutation-capable R3 execution, the original recovered artifacts were
durably preserved in `docs/M3/parallel/A2/runtime-recovery/original/` —
`run_a2.sh` (1324 B, `2a3517dc…`), `package-freeze.txt` (2292 B, `75d305cf…`),
and `runtime-build.log` (2 695 695 B, `350287b1…`) — with byte/SHA-256
verification, `SHA256SUMS.txt`, and `RECOVERY_INSTRUCTIONS.md` (launcher
labeled historical, non-executable, mode 0644; the new trusted runner is
`tests_disease/parallel_s4/run_lane.py`).  Credential scan of the recovered
materials found only benign incidental matches (gcc/`/etc/passwd` filenames).
Committed as `3e7c9f13807acea65d8aab2297cebffc9139c6d4` (docs-only) after the
R2 evidence commit `ef40dff`.  Historical R2 raw evidence remains byte-unchanged
(no retrospective headers).  The runtime identity was re-verified at R3 entry:
`RUNTIME_ID_OK 3.12.12 / OpenSSL 3.0.20 / SQLite 3.50.4 / zlib 1.3.1`, freeze
sha `75d305cf…` == embedded == recorded, launcher `2a3517dc…` — matches §4/§8
exactly, so R3-G's no-rebuild condition held.
