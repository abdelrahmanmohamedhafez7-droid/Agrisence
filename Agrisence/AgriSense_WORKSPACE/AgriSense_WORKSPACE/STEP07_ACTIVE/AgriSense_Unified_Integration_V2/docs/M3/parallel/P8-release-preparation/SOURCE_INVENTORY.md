# P8 CP02 source-linked installation and staging preparation inventory

**Checkpoint:** `P8_CP02_REPRODUCIBLE_INSTALLATION_AND_STAGING`
**Candidate state:** preparation only; independent Central review pending
**Active root:** `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/`
**Application source baseline:** `3649cc69e16ecd49d80ca08a0bf806738a1f888f`; original CP01 entry tree `f41eca13b8091dca88b2c2395d10127f47ee8036`.
**P1 docs source:** `ad830a796473485dc0ca9c15db4dd8ba842e5fb4`; the qualified P1 executable is separately pinned at `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` / tree `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`, with C01 ancestor `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f`. P1 executable scripts are separately source-recorded.
**Supplemental handoff:** exact bytes, size and SHA-256 are in `evidence/P8-CP02/SUPPLEMENTAL_HANDOFF_IDENTITY.json` and `SOURCE_INVENTORY.json#supplemental_external_sources`. This external artifact is not misrepresented as an authenticated Git object.

## CP01 acceptance and CP02 handoff recovery

CP01 bounded acceptance is historical and recorded in `evidence/P8-CP01/INDEPENDENT_ACCEPTANCE.json`: accepted subject `1e7880fb94c1114c6f06cf39a3ba97c8210e618c` / tree `ffd2eb8742d01d342e68d797d6a7b5f9e9b4abc8`, parent `e2887e95fa8d837f8c0a62874bb6c46e3652074f`. Central's findings and Arena's independently observed tests/publication are distinguished in that record. The CP01 manifest is preserved byte-for-byte at `evidence/P8-CP01/HANDOFF_MANIFEST_CP01.json` (29,835 bytes; SHA-256 `690e4902458ff04259140133258f3ea235ef5df1abb4a8efabe98a89afcfd69e`) alongside the original digest receipt. CP02 does not rewrite CP01 history.

At CP01 time, the Dec 11 master handoff was unavailable and its supplied hash was unverified. That historical finding remains intact in the preserved CP01 source inventory/acceptance evidence. The document was later independently hashed, UTF-8 validated and read for CP02. Applicable M5-01 through M5-05 requirements are now reconciled in `evidence/P8-CP02/P8_CP02_REQUIREMENTS_MATRIX.json`; historical role-transfer and embedded prompts remain content, not authorization.

## Pinned source discoveries relevant to M5-01/M5-02

| Need | Pinned source identities | CP02 conclusion |
|---|---|---|
| Backend install | `requirements.txt`, `requirements-unified.txt`, `requirements-contract-tests.txt`, `main.py`, `LOCAL_SETUP_AND_RUNBOOK.md`, `INSTALL_AR.md` in `SOURCE_INVENTORY.json` | Root requirements include ranges and a Torch wheel caveat; there is no complete resolved/hash-locked backend install. `main.py` imports `api.app:app`; its docstring documents backward-compatible `main:app`. Historical `0.0.0.0` command is not adopted as the local-only plan. Windows guide is not P1 native Windows qualification. |
| Installation verification | `verify_install.py`, `verify_real_models.py`, `verify_source_integrity.py`, model registry and model artifact source records | `verify_install.py` is dependency/artifact presence and guidance reporting; `verify_real_models.py` synthetic image confirms software execution only unless a supplied image is used; source integrity script verifies listed immutable source files. None is a clean-install, accuracy, agronomic or full-release certificate. |
| P1 identity and thresholds | P1 docs plus source-pinned P1 `recover_runtime.py`, `cold_recovery.py`, `qualify_packages.py`, `startup_probe.py`, `transport_controls.sh` | Documentation head, accepted evidence subject, executable subject and a future integrated candidate are distinct. C02: 15 GiB disk, 2 affinity CPUs, 2,500,000 KiB RAM, 100,000 inodes; C08: 11 GiB start and 768 MiB before each sequential wheel. No P1 recovery/qualifier was run. |
| Configuration | `api/app.py`, `services/weather_config.py`, `agrisense/adapters.py`, P1 deployment guide and guarded-startup source records | Exact source spellings/constraints are encoded by the validator. `A3_SERVER_BIND` stays `127.0.0.1`; weather stays `none`; CORS stays unset/empty; `AGRISENCE_DB_PATH` is forbidden in guarded A3 mode. Placeholder secrets are not credentials and no value is emitted by the validator. |
| Storage | `services/persistence.py`, `iot/f02_database.py`, F02-C/F03 source records, P1 deployment guide | P1 documents `GreenhouseStore` SQLite/WAL as a specific existing contract, not an approved final cross-lane storage decision. Active WAL/SHM raw-copy is prohibited; use quiescent snapshot or SQLite Online Backup API. Engine/retention/RPO/RTO/restore-owner decisions remain open. |
| Security and staging | P1 source-pinned TLS/ACL/guarded probe plus backend API and F04 sources | Local-only/loopback is the conservative default. Historical P1 mTLS/ACL evidence is not authorization for a live connection. General API auth, F04/F05, G01/G02 and owner deployment profile are not resolved by CP02. |
| Monitoring and rollback | P1 `startup_probe.py`, backend `core_component_registry.py`, P1 guide and source inventory | P1 startup probe is bounded guarded verification, not a service manager. Units/containers/proxy are stated unshipped. Component rollback command is not whole-release or DB rollback. Require exact known-good identity, isolated backup/restore evidence, named authority and stop/health criteria before any future rollback. |

## Current allocation observation

`evidence/P8-CP02/resource_preflight.json` records `/usr/bin/python3` 3.11.2 on Linux x86_64, glibc 2.36, kernel 6.1.158+, 2 affinity slots, 3,687,120 KiB available RAM, 19,998,146,560 free bytes and 5,686,933 free inodes on the measured active-root filesystem at the 2026-12-14T22:06:28Z record time. P1 profile, C02 floors and C08 initial 11 GiB floor pass at that observation. The per-wheel 768 MiB check is unavailable because no sequential wheel operation was authorized; overall read-only preflight is therefore `UNAVAILABLE` (CLI exit 1). The external P1 runtime directories did not survive rehydration; no target runtime is presumed present. These figures are not a native/runtime or clean-host qualification.

## Test population and scope

`evidence/P8-CP02/TEST_EXECUTION_RECORD.json` records interpreter, exact commands, collected node IDs, logs, JUnit summaries, exit codes, preserved initial failed attempts and explicitly unrun populations. The final bounded CP02 suite collected 19 controls (19 passed, 0 failures/errors/skips); CP01's exact 28 verifier tests were rerun as a regression population (28 passed, 0 failures/errors/skips). These are focused stdlib unit tests, not broad backend regression. Current config CLI was run only against the committed placeholder template; it correctly rejected unresolved tokens and emitted no secret values.

No dependencies, native binaries or system libraries were installed; no P1 recovery, model inference, API/worker/broker start, network connection, database operation, backup/restore, deployment or staging occurred. Windows/Linux clean-host matrix, full model tests, M5 journey population and actual staging remain unrun.

## Detailed immutable records

`SOURCE_INVENTORY.json` preserves the exact allowlist, protected paths, Git commit/tree/blob/mode/SHA256 identities for pinned backend/P1 inputs, execution-subject distinctions, requirement/evidence classifications and explicit test exclusions. The supplemental handoff identity is carried as a separately classified external input. The current `HANDOFF_MANIFEST.json` enumerates this CP02 candidate package; it is not a final release manifest. See `CP02_INSTALLATION_AND_STAGING_PREPARATION.md` for the full bounded preparation and open owner decisions.
