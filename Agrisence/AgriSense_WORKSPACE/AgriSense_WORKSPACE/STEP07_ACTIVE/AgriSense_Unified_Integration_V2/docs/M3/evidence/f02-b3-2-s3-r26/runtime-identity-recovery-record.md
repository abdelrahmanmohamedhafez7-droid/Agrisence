# A1 S3 runtime identity and recovery record

**Disposition:** finite provenance record; current executable is unavailable in the resumed sandbox. This record is not runtime approval, does not change the strict-audit executable pin, and does not authorize an audit or regression.

## 1. Candidate and approval boundary

- Authorized lane: `arena/39adb68d-agrisence`.
- Published checkpoint before this record: `226bfff7eb0b55d4a384996cfb58f2d8fd7a7c58`.
- Runtime root required by the A1 runner: `/home/user/.cache/agrisense-b32`.
- Previously approved identity, as supplied in the central-review continuation: `a3ec4ea312b5373a7033515ecf1780871cef10fc99e71ef71111e23e2ca7bc53`.
- Last reconstructed identity reported and measured in the preceding sandbox: `0de974bad1e8975f89d6db24371ff1cb6ccefe095cd91ab3f6c8326e212f4eb1`.
- Earlier unresolved executable observation: `8f7ba5297987c37204b4623eb137a54936f5eb3e57b5c8bcca93523c117d062f`.
- Current resumed-sandbox availability: runtime root, venv executable, base interpreter, dependency tree, and build-tools tree are absent. There is no current supported interpreter path, resolved target, or executable digest to report. Host `/usr/bin/python3` is CPython 3.11.2 and is not the approved A1 runtime.
- The current audit still pins `a3ec4ea312b5373a7033515ecf1780871cef10fc99e71ef71111e23e2ca7bc53`. It has not been edited, bypassed, or weakened. Central review must explicitly disposition the reconstructed `0de974…` identity before any pin update or approved execution.

The prior reconstructed interpreter reported CPython `3.12.12 (main, Dec 1 2026, 21:59:44) [GCC 12.2.0]`; its symlink resolved from `/home/user/.cache/agrisense-b32/venv/bin/python` to `/home/user/.cache/agrisense-b32/python312/bin/python3.12`. These are raw prior-sandbox observations, not current filesystem facts. Build strings and captured host timestamps are retained without chronology inference.

## 2. Runtime contract and prior bounded checks

Required runtime contract: CPython 3.12.12; SQLite 3.50.4; OpenSSL 3.0.20; zlib 1.3.1; GLVND 1.6.0; CPU-only execution; YOLO automatic installation disabled; exact package freeze below.

- Exact committed freeze artifact: `docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt`.
- Required SHA-256: `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` (recomputed in the resumed sandbox; matches).
- The preceding reconstruction's `runtime.sh --preflight` used `pip freeze --all`, compared the produced bytes to that artifact, and reported an exact match; `pip check` reported “No broken requirements found.” Its version check reported CPython 3.12.12, SQLite 3.50.4, OpenSSL 3.0.20, zlib 1.3.1, CPU Torch/TorchVision, TensorFlow 2.20.0, and OpenCV 5.1.0.95. The strict preflight output explicitly said this was a local preflight and did not establish portable deployment or independent approval.
- Those are prior-run results, not a current preflight: the runtime tree is absent now. No rebuild, package installation, preflight, or application test was run during resume verification.
- The preceding bounded isolated tests were reported as 8 database-isolation tests passed and 15 R25 inventory tests passed after fixing private cache-directory modes. These were not rerun in this resumed sandbox and are not approved strict-audit or regression results.

## 3. Source archives and build recipe

The retained source-archive report records successful SHA-256 verification of all eleven inputs before its extraction/build step (`runtime-recovery-source-archives.txt`). It is historical evidence; the archive files are not present in the current cache.

| Input | Retained source identity | SHA-256 |
|---|---|---|
| CPython | cpython v3.12.12 | `75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c` |
| zlib | madler/zlib v1.3.1 | `17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c` |
| OpenSSL | openssl-3.0.20 | `ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece` |
| SQLite source | weiwenhao/nature-sqlite `main` snapshot | `33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4` |
| SQLite header source | node commit `d795edb56765d4ec743bcda5a0c1452bed74de0c` | `6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d` |
| bzip2 | libarchive/bzip2 1.0.8 | `db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df` |
| xz | tukaani-project/xz v5.4.1 | `65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1` |
| libffi headers | libffi v3.4.4 | `828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867` |
| GLVND | NVIDIA/libglvnd v1.6.0 | `e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf` |
| X.Org protocol headers | wep21/xorgproto 2022.1 | `78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675` |
| Chromium net source | hanpfei/chromium-net commit `9df8ce98c2a14fb60c2f581853011e32eb4bed0f` | `cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01` |

Tracked build recipes are `scripts/f02_b3_2_runtime/runtime.sh`, `build-native.sh`, `build-python.sh`, and `build-gl.sh`; their checkpoint SHA-256 values are respectively `fa6aa4f7c9b0fe81641cf4300f765d3b71eedf307dab1a0a294bd52092ece2bd`, `319ba07cea150feecd85129b1035649fd90eac4b16afd67f712f5ad12aa700b1`, `5bbbff615e948bc33c2f0136c1c5000cc873cb49f60277faa1724aea9b5d0543`, and `70e433da2cd1735835e385bb9afab96b2546c48494fb78101a62992a34aa799d`.

The surviving archived command record (`runtime-build-command.txt`) is:

```text
env AGRISENCE_RUNTIME_ROOT=/home/user/.cache/agrisense-b32 AGRISENCE_BUILD_TOOLS=/home/user/.cache/agrisense-build-tools/bin PATH=/home/user/.cache/agrisense-build-tools/bin:$PATH bash scripts/f02_b3_2_runtime/runtime.sh --build
```

It records exit 0. The separate recovery build-tools log records an isolated tools venv under `/home/user/.cache/agrisense-b32/build-tools` with Meson 1.9.2, Ninja 1.13.0, pkgconfig 1.5.5, and pkgconf 3.0.7.post0. The preceding sandbox's reconstruction used that A1-local tool directory. The older archived command and the later recovery tool layout are kept as distinct provenance observations; the missing cache-side raw reconstruction console log is not recreated.

`build-native.sh` builds zlib, OpenSSL, SQLite, and bzip2, and uses the recorded system ABI libraries for liblzma and libffi. `build-python.sh` builds CPython against those dependencies and creates the venv. `build-gl.sh` builds GLVND against the retained X.Org and Chromium-net inputs. The runtime wrapper then installs Torch/TorchVision and `requirements-unified.txt` under the checked-in CP06-2 constraints, then `pi-heif==1.4.0` and `jsonschema==4.26.0`, before preflight. No build recipe was modified by this record.

## 4. Native linkage and binary identity limits

The retained integrity report records that `_ssl` resolved OpenSSL from A1 `deps/lib64`, `_sqlite3` resolved the A1 `libsqlite3.so.0`, zlib resolved A1 `libz.so.1`, and the GL chain resolved A1 `libGLX.so.0` and `libGLdispatch.so.0` when `LD_LIBRARY_PATH=/home/user/.cache/agrisense-b32/deps/lib:/home/user/.cache/agrisense-b32/deps/lib64` was set. It records `ISOLATED_GL_LINKING=PASS`. GL's X11/XCB dependencies and the libffi/liblzma ABI runtimes were system libraries, not bundled portable dependencies.

The preceding sandbox's direct measurements recorded these binary SHA-256 values; all listed A1 paths are absent in the current sandbox, so these remain historical, not revalidated identities:

| Library | Prior resolved path | SHA-256 |
|---|---|---|
| libssl.so.3 | `/home/user/.cache/agrisense-b32/deps/lib64/libssl.so.3` | `d5ec6e5e8e8bf4f5c21145ed673af42e9c3873c288f2edbe50abd15ce99eef0e` |
| libcrypto.so.3 | `/home/user/.cache/agrisense-b32/deps/lib64/libcrypto.so.3` | `ee813241889c58d28435b870dcab67d9ff9ab8c50994591cae7e17fe7908e76f` |
| libsqlite3.so.0 | `/home/user/.cache/agrisense-b32/deps/lib/libsqlite3.so.0` | `6d6b691c138bd431f748fcfc76fc40a22ccd57c463aa24978d0dcb9833f56d86` |
| libz.so.1 -> 1.3.1 | `/home/user/.cache/agrisense-b32/deps/lib/libz.so.1` | `bc19eb69a6c27e3c1f8cdbbaf5d006e407f5953f5520c81c09bff548a0781eb4` |
| libGL.so.1 -> 1.7.0 | `/home/user/.cache/agrisense-b32/deps/lib/libGL.so.1` | `ef8710daec9ae1d09877acd72ffff2bf8120a014c5eeaeb384999236709d8193` |
| libGLX.so.0 | `/home/user/.cache/agrisense-b32/deps/lib/libGLX.so.0` | `c5caf5b5a112b5adfc3b9af9c08d7c7634eaa1a1a05d2376d44617ce7d900b4a` |
| libGLdispatch.so.0 | `/home/user/.cache/agrisense-b32/deps/lib/libGLdispatch.so.0` | `7cf9ad21e834ac4a54f06466f956b411d4c90bf895c12d5f8a37a752e886a8cf` |
| system libffi.so.8 | `/usr/lib/x86_64-linux-gnu/libffi.so.8` | `983e72b7e964f3db43fe8a3dc8b338e731fade6ca38df6867aebb58186aaeb68` |
| system liblzma.so.5 | `/usr/lib/x86_64-linux-gnu/liblzma.so.5` | `aaead752b2f290547267341891424f17244d86a95202c3f3a41cc75c77d76821` |
| system libX11.so.6 | `/usr/lib/x86_64-linux-gnu/libX11.so.6` | `688d7edc1a02a0e7993722d57a42821b22435e249071554625a5ec4784787d3d` |
| system libXext.so.6 | `/usr/lib/x86_64-linux-gnu/libXext.so.6` | `32471a718f4cfef053aae4b84154ebb34ad16996d5db5dd6254e41e5fb36079e` |
| system libxcb.so.1 | `/usr/lib/x86_64-linux-gnu/libxcb.so.1` | `35e218293d7c1f65b765337b92c6425f3495e80f5973058d8847fa08258cb97e` |

These measurements do not bind the missing interpreter to the prior approved digest. Native binary hashes are retained as raw prior-sandbox observations; the archived integrity report's source/build-script hashes, versions, and `ldd` resolution are independently persistent evidence.

## 5. Persisted provenance artifact identities

The following retained evidence files are tracked and their hashes were recomputed during resume verification:

| Artifact | SHA-256 |
|---|---|
| `runtime-recovery-build-tools.txt` | `fe2f9303c8c1edef9eac0a66ff5a31d451639741d122ae6697c79df0c1d53016` |
| `runtime-recovery-source-archives.txt` | `8bb6fd40e0551ff58a372f899208aead9ccb9d5325c057c6526591634d77009c` |
| `runtime-recovery-native-build.txt` | `fe5c48dd713d056347bf9aae4bc3529fe1df7b87e56d72b10a3b21d6615bce12` |
| `runtime-recovery-python-build.txt` | `afc1f838e05deae43886452f3400a86febffad3ba279c5a959ce503d303864bb` |
| `runtime-recovery-gl-build.txt` | `9a791a39d63cae6a3661a998fbc59720bdaa3d51ffe9ba1d5756629b912c7ef5` |
| `runtime-recovery-package-install.txt` | `1d477477c885f864c3eabd99ea975ba4a2bcd7267292508bc731b14e8d92285a` |
| `runtime-recovery-pip-freeze.txt` | `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` |
| `runtime-recovery-integrity-validation.txt` | `97fbc248c41fe56da364e49b83252d0c46b837d6d40c394c0bb57001dfc94b89` |
| `runtime-build-command.txt` | `see the tracked command record adjacent to the artifacts; its contents and exit code were inspected` |
| `pip-freeze-before-tests.txt` | `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` |

The record intentionally distinguishes persistent text-evidence hashes from unavailable runtime files and prior-session binary measurements.

## 6. Resume safety and protected identity

At resume verification, `/home/user/.cache/agrisense-b32` and all checked interpreter/native/build-tool paths were absent; the user cache had 19 GiB free. The A1 current cache roots therefore have no current private-mode attestation. No build, reinstall, test, or strict audit was started. Current supported-runtime preflight and current isolated execution status are **NOT ESTABLISHED**.

The checkout default database path and its `-wal`, `-shm`, and `-journal` sidecars were all absent by safe filesystem metadata checks. No application initialization or SQLite connection was used. The historical 151552-byte observation remains conflicting; `DATABASE_ORIGIN=UNKNOWN`, `HISTORICAL_DATABASE_IMPACT=UNKNOWN`, and `CONTINUOUS_HISTORICAL_PRESERVATION=NOT_ESTABLISHED` remain unchanged.

The tracked scientific workbook `data/AGRIDATA.xlsx` was inspected by hash only: worktree SHA-256 `d3c24840f4383886da73700fc1a07828a3f176369dfad6b68c59a318fc5019ff`; Git blob is unchanged. Frozen A1 plan/evidence and configuration identities were also inspected by hash only: `docs/M3/M3_A_EXECUTION_PLAN.md` `117dd48028f7ba2238f19d40928b35f2188a329e1d5a6ce3188b75e080f4a30f`; `docs/M3/M3_F_F02_B3_2_CLOSURE_EVIDENCE.md` `4b6228851b051d89185c961b2cd5718d4e5d82f3a49cb9fbbe2656023c45b85f`; `docs/M3/M3_F_F02_B3_2_S3_IRRIGATION_AND_VENTILATION_EVIDENCE.md` `02045d2db9e3588dbb447b66f8facb948a87e85181410ba85eb18994c1bd54f1`; `config/core_component_registry.json` `f3e2ebe7ea5e1e6d58ebfa6b4df7a07373480fc124594815f32f9635026c891b`; `config/irrigation_simulation_thresholds.json` `f2450f5e65037d0b076c91082646418eb622bddb7c51c32741728c0580ed547f`; and `config/profiles_dynamic_draft.json` `6735d608b57f9e5c6e74c9dc8b93bcb1137e20615176625c43995b93901a5539`. No scientific workbook or registry was changed by this record.

## 7. Explicit disposition

`RUNTIME_CURRENTLY_AVAILABLE=NO`

`LAST_RECONSTRUCTED_EXECUTABLE_SHA256=0de974bad1e8975f89d6db24371ff1cb6ccefe095cd91ab3f6c8326e212f4eb1 (prior observation only)`

`PREVIOUSLY_APPROVED_PIN=a3ec4ea312b5373a7033515ecf1780871cef10fc99e71ef71111e23e2ca7bc53`

`RUNTIME_IDENTITY_APPROVAL_REQUIRED=YES`

`APPROVED_RUNTIME_PREFLIGHT_CURRENT_SANDBOX=NOT_ESTABLISHED`

`STRICT_AUDIT=NOT_RUN`

`FULL_BACKEND_REGRESSION=NOT_RUN`

`S3_ACCEPTANCE=NOT_CLAIMED`
