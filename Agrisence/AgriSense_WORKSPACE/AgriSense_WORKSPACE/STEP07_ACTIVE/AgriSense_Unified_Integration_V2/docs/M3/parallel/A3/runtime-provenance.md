# A3 — Clean-Host Runtime Provenance

Lane: **A3** (independent clean-host runtime reproducibility and QA)
Approved execution branch: `arena/eb780cb6-agrisence`
Base commit (immutable R12 baseline): `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`
Expected starting tree: `cf71d1ce232ab7dec89c947be0c9bf8dddb3f1d6`
Immutable source branch: `parallel/s4-disease-compatibility` (read-only, unmodified)
Originally proposed branch `parallel/runtime-reproducibility`: **remained uncreated** (verified absent locally and at `origin`).

This document records what was actually observed and executed. Nothing here is inherited
from A1/A2 runtime state: no installed environment, compiled native library, wheel cache or
package cache was copied between lanes.

---

## 1. A3-01 — Source and environment inventory (executed)

Capture timestamp (UTC): `2026-12-01T18:44:56Z`.

### 1.1 Entry-gate identities (verified before any modification)

| Item | Value |
|---|---|
| Repository origin | `https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git` |
| Actual Arena branch | `arena/eb780cb6-agrisence` |
| Local HEAD at entry | `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` |
| HEAD tree at entry | `cf71d1ce232ab7dec89c947be0c9bf8dddb3f1d6` |
| Ahead/behind vs base | `0 / 0` |
| Worktree | clean (no staged, unstaged, untracked, renamed or deleted paths) |
| Remote `parallel/s4-disease-compatibility` | `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (unchanged) |
| Remote `parallel/runtime-reproducibility` | absent (`git ls-remote --heads` empty, exit 0 — absence, not a network failure) |
| Workspace owner | `user:user`, mode `755`, single provisioned checkout |

### 1.2 Host / image identity

| Property | Observed value |
|---|---|
| Provisioning mechanism | Arena/E2B sandbox VM (`E2B_SANDBOX=true`, `E2B_SANDBOX_ID=ixirxl42i678vca8i3unx`, `E2B_TEMPLATE_ID=jalyrq61z6ksrcytlqtk`) |
| OS | Debian GNU/Linux 12 (bookworm) |
| Kernel | `Linux e2b.local 6.1.158+ #1 SMP PREEMPT_DYNAMIC x86_64` |
| Architecture / ABI | `x86_64`, glibc 2.36 (`Debian GLIBC 2.36-9+deb12u14`), SysV/x86-64 Linux ABI |
| Compiler | gcc (Debian 12.2.0-14+deb12u1) 12.2.0 |
| CPU | 2 vCPU, Intel(R) Xeon(R) @ 2.60GHz |
| RAM | 4,131,278,848 bytes total (~3.85 GiB); swap 0 |
| Root filesystem | `/dev/vda` on `/`, ext4, `rw,relatime,discard` |
| Disk at preflight | 21,834,924,032 bytes total; **19,445,334,016 bytes available (18.1 GiB)** |
| Inodes at preflight | 5,714,800 total; 5,682,791 free (1% used) |
| Image digest | **not available** — the sandbox does not expose an OCI image digest or template content hash to the guest. Recorded as a provenance limitation. |

### 1.3 Freshness and absence of prior project runtime

Verified *before* any provisioning inside the A3 root:

- `/home/user` contained only `.bashrc`, `.profile`, `.bash_logout` and the provisioned checkout.
- `/home/user/.cache` **did not exist** (no warm pip/torch/keras/matplotlib cache).
- System interpreter was stock `/usr/bin/python3` 3.11.2 with only `pip 23.0.1`, `setuptools 66.1.1`, `wheel 0.38.4`.
- `meson`, `ninja`, `pkg-config` were **not present** (`command not found`) — build tools were bootstrapped fresh.
- No A3 runtime existed: `runtime/venv` and `runtime/python312` both absent at inventory time.
- All historical/protected destinations were verified **absent** in this sandbox:
  `/home/user/.cache/agrisence-b32`, `/home/user/.cache/agrisence-f02`,
  `/home/user/.cache/agrisence-a2`, `/home/user/.cache/agrisence-cp05`,
  `/home/user/.agrisence-a2`, `/tmp/agrisence-a2`, `/tmp/agrisence-a2-cp02`.
- `/tmp` contained only base OS socket directories plus an unrelated `/tmp/arena-workspace`.

### 1.4 Exclusive A3-owned roots

Single private root, created with `umask 077`, owner `user:user`, mode `0700`, every child
verified to be a real directory (no symlink, no alias):

```
/home/user/agrisence-a3/
├── runtime/            # AGRISENCE_RUNTIME_ROOT (source build + venv)
│   ├── src/            # verified source archives and extraction trees
│   ├── deps/           # local zlib/OpenSSL/SQLite/bzip2/xz/libffi/GLVND install prefix
│   ├── python312/      # source-built CPython 3.12.12
│   └── venv/           # project virtualenv
├── build-tools/        # AGRISENCE_BUILD_TOOLS (meson/ninja/pkg-config venv + bin)
├── home/               # dedicated HOME, XDG_CONFIG_HOME, XDG_DATA_HOME
├── cache/              # XDG_CACHE_HOME, PIP_CACHE_DIR, TORCH_HOME, KERAS_HOME, MPLCONFIGDIR
├── tmp/                # TMPDIR
├── db-assignments/     # trusted DB assignment parent-root (A3-03)
├── evidence/           # raw execution evidence staging
├── checkout/           # reserved for the disposable clean checkout used for execution
└── logs/               # build/execution logs
```

Explicitly exported for every build and execution step:

```bash
export A3_ROOT=/home/user/agrisence-a3
export AGRISENCE_RUNTIME_ROOT="$A3_ROOT/runtime"
export AGRISENCE_BUILD_TOOLS="$A3_ROOT/build-tools/bin"
export PATH="$AGRISENCE_BUILD_TOOLS:$PATH"
export HOME="$A3_ROOT/home"                       XDG_CACHE_HOME="$A3_ROOT/cache"
export XDG_CONFIG_HOME="$A3_ROOT/home/.config"    XDG_DATA_HOME="$A3_ROOT/home/.local/share"
export PIP_CACHE_DIR="$A3_ROOT/cache/pip"         TORCH_HOME="$A3_ROOT/cache/torch"
export KERAS_HOME="$A3_ROOT/cache/keras"          MPLCONFIGDIR="$A3_ROOT/cache/matplotlib"
export ULTRALYTICS_CONFIG_DIR="$A3_ROOT/home/.config/Ultralytics"
export TMPDIR="$A3_ROOT/tmp"
```

The protected/historical paths listed in the assignment are **denied by construction**: the
A3 root is disjoint from all of them and they do not exist in this sandbox.

### 1.5 Environment classification

```
ENVIRONMENT_KIND=INDEPENDENT_FRESH_HOST_OR_CONTAINER
```

Justification (actual evidence, not inference from a branch name or clean git status):

1. New sandbox instance with a distinct `E2B_SANDBOX_ID`, provisioned fresh for this session.
2. Empty user-level cache/tooling state — no pip cache, no bootstrapped build tools, no project venv.
3. Every A1/A2/CP05/CP06-era path named by the assignment is absent, so no writable state is shared with those lanes.
4. All artifacts under test were acquired cold from network sources into the A3 root, then digest-verified.

Provenance limitations recorded honestly:

- The guest cannot observe its own image digest or the physical host identity; "independent host"
  is established to the level of *separate sandbox instance with no shared writable state*, not by
  a hardware attestation.
- The base OS (Debian 12, glibc 2.36, gcc 12.2.0) is the same distribution family A1/A2 used.
  This means the run demonstrates reproducibility **on a freshly provisioned Debian 12-class
  x86_64 environment**, not portability to a different distribution or ABI.

### 1.6 Build prerequisites (verified before the build)

| Prerequisite | Status |
|---|---|
| `gcc` 12.2.0, `make` 4.3, `curl` 7.88.1, `tar` 1.34, `sha256sum` | present (system) |
| `meson` 1.9.2, `ninja` 1.13.0, `pkg-config` 3.0.7 (`pkgconf` 3.0.7.post0, `pkgconfig` 1.5.5) | bootstrapped into `$AGRISENCE_BUILD_TOOLS` from pinned versions |
| `/usr/lib/x86_64-linux-gnu/libffi.so.8` | present |
| `/usr/lib/x86_64-linux-gnu/liblzma.so.5` | present |
| `/usr/lib/x86_64-linux-gnu/libX11.so.6`, `libXext.so.6` | present |
| Network reachability | `codeload.github.com` HTTP/2 200; `pypi.org/simple/` HTTP/2 200 |
| Disk headroom before downloads | 18.1 GiB available, 5.68 M inodes free |
| Privileged/system-wide install | **not used** (no `apt`, no `/usr/local` writes) |

Bootstrap commands actually executed:

```bash
python3 -m venv "$A3_ROOT/build-tools/venv"
"$A3_ROOT/build-tools/venv/bin/python" -m pip install --no-cache-dir \
  'meson==1.9.2' 'ninja==1.13.0' 'pkgconfig==1.5.5' 'pkgconf==3.0.7.post0'
# observed: Successfully installed meson-1.9.2 ninja-1.13.0 pkgconf-3.0.7.post0 pkgconfig-1.5.5
```

### 1.7 Baseline source identities independently re-verified in this checkout

| Protected file | Expected SHA-256 | Observed |
|---|---|---|
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md` | `46d4a1d4…cec3cdc` | MATCH |
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | `61d2ec02…4b1309d` | MATCH |
| `docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt` | `75d305cf…ed339597` | MATCH |
| `docs/M3/evidence/cp06-2/pip-freeze-before.txt` | `5315e2ed…c09fb198d` | MATCH |

Git blob identities of the read-only shared runtime scripts (must not be modified by A3):

| Script | Expected blob | Observed |
|---|---|---|
| `scripts/f02_b3_2_runtime/runtime.sh` | `08cb0a79f83b532b6a142ed4ce1e789e58142201` | MATCH |
| `scripts/f02_b3_2_runtime/build-native.sh` | `aa39cf30099759940f2ca8fc6b4c51299eb1c93b` | MATCH |
| `scripts/f02_b3_2_runtime/build-python.sh` | `5d01047bb42b233e56f6891776bdea09ff349ee6` | MATCH |
| `scripts/f02_b3_2_runtime/build-gl.sh` | `0a6c4b6480896f6fc125870dcdcbd3d6a0d5934a` | MATCH |

The CP06-2 constraints file and the final F02 package freeze are confirmed to be **distinct
files** with distinct digests (`5315e2ed…` vs `75d305cf…`), matching the assignment.

---

## 2. A3-02 — Isolated clean runtime build (executed)

Command (immutable R12 recipe, unmodified):

```bash
bash scripts/f02_b3_2_runtime/runtime.sh --build      # exit 0; BUILD_EXIT=0
```

Stages actually observed in the A3 log: zlib → OpenSSL (`shared no-tests`) → SQLite
(FTS3/FTS3-parenthesis/FTS4/FTS5/RTREE, header from the pinned Node commit, header
digest `abd1514e…`) → static bzip2 → lzma/libffi headers → CPython 3.12.12
(`--with-openssl=$DEPS`, explicit module flags, rpath to `deps/lib` and `deps/lib64`) →
venv → xorgproto + genuine GLVND 1.6.0 (`-Dx11=enabled -Dglx=enabled -Degl=false …`) →
constrained wheel installs → `LOCAL_RUNTIME_PREFLIGHT=PASS`.

Result:

| Check | Observed |
|---|---|
| Build exit status | `0` |
| `runtime.sh --preflight` | `LOCAL_RUNTIME_PREFLIGHT=PASS` |
| Python | `3.12.12 (main, Dec 1 2026) [GCC 12.2.0]` |
| OpenSSL | `OpenSSL 3.0.20` |
| SQLite | `3.50.4`, source id `2025-07-30 19:33:53 4d8adfb3…` |
| zlib | compile `1.3.1` = runtime `1.3.1` |
| torch / torchvision | `2.11.0+cu130` / `0.26.0+cu130`, `cuda_available=False` |
| tensorflow / keras | `2.20.0` / `3.13.2` |
| opencv | `5.1.0` |
| `YOLO_AUTOINSTALL` | `False` |
| `pip freeze --all` | 123 entries, sha256 `75d305cf…ed339597`, **byte-identical** to the recorded F02 freeze |
| `pip check` | `No broken requirements found.` (exit 0) |
| stdlib self-tests | `test_zlib` + `test_sqlite3`: 550 run, 7 skipped, `Result: SUCCESS` |
| Runtime tree size | 9.7 GiB, 63,078 files in the venv |
| Total disk after everything | 12 GiB used of 21 GiB |

Archive detail: `archive-and-wheel-verification.md`. Exact command sequence:
`clean-install-runbook.md`.

### 2.1 Preserved failure (not erased)

The first capture of the version probe ran without `LD_LIBRARY_PATH` and failed closed
with `ImportError: libGL.so.1`. The runtime was correct and unchanged; the probe
environment was not. Both the failed capture
(`evidence/cp01-p2/runtime-verification-first-attempt.txt`) and the corrected capture
(`evidence/cp01-p2/runtime-verification-second-capture.txt`) are committed.


---

## 3. A3-CP01-R1 — runtime reuse (no rebuild, no installation)

R1 was authorised on the explicit condition that the working runtime is *not* rebuilt.
Verified at R1 start and again after the final execution, on the same files:

| Identity | Observed |
|---|---|
| `CPYTHON` | `3.12.12` (`…/runtime/python312/bin/python3.12` via `…/venv/bin/python`) |
| `SQLITE` | `3.50.4`, source id `2025-07-30 19:33:53 4d8adfb3…e20a3` |
| `OPENSSL` | `OpenSSL 3.0.20 7 Apr 2026` |
| `ZLIB` | `1.3.1` compile = `1.3.1` runtime |
| GLVND | `1.6.0` (native build from A3-02, unchanged) |
| Package freeze | 123 entries, sha256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`, **byte-identical** to `docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt` |
| CP06-2 constraints | `5315e2ed07ce6bd9cc59602a8e71a624db86890e0caf3091ac0323bc09fb198d` |
| `pip check` | exit 0 |
| `runtime.sh --preflight` | `LOCAL_RUNTIME_PREFLIGHT=PASS` |
| Native linkage | `_ssl→runtime/deps/lib64`, `_sqlite3→runtime/deps/lib`, `zlib→runtime/deps/lib` |
| torch / torchvision | `2.11.0+cu130` / `0.26.0+cu130`, `cuda_available=False` (CPU only) |

`RUNTIME_REBUILT=NO`, `RUNTIME_REUSED=YES`. No package installation, no dependency
substitution and no metadata change was performed in R1.

### 3.1 `.pth` byte baseline (new in R1)

`scripts/f02_b3_2_runtime/parallel_a3/a3_pth_baseline.json` pins the SHA-256 of every
`.pth` file installed in the venv site-packages, generated **from the installed bytes**
(`interpreter_at_generation: 3.12.12`, `interpreter_path_at_generation:
…/runtime/venv/bin/python`) with explicit provenance: it is a freeze of observed bytes,
not an authenticated historical record. The single member is
`distutils-precedence.pth` (151 bytes, `2638ce9e…f5d224`), the setuptools distutils shim.

Verification semantics: each `.pth` found in the trusted site-packages must appear with
identical bytes; unknown, modified, symlinked or missing members are rejected, and approval
is **never** by filename. R1 exercised a deliberate byte modification of that file: the
launcher rejected it (`LAUNCH_PTH_DIGEST_MISMATCH`) and the file was restored
byte-identically and re-verified in the same control run.
