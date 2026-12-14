# P8 CP02 — Reproducible Installation and Staging Preparation

**Checkpoint:** `P8_CP02_REPRODUCIBLE_INSTALLATION_AND_STAGING`
**State:** CP02-R2 finite correction candidate; independent Central review pending
**R2 scope:** finite defect closure for configuration/profile controls, fail-closed allocation, read-only runtime observations, bounded artifact identity and complete active manifest; CP01 acceptance and R1 evidence remain preserved
**Application-source baseline:** `3649cc69e16ecd49d80ca08a0bf806738a1f888f` (backend source paths are inventoried at that immutable entry)
**P1 documentation subject:** `ad830a796473485dc0ca9c15db4dd8ba842e5fb4` (tree `3fa9e9d8cda1ca6e8653d6fff027cf82a23987e6`)
**P1 qualified executable:** `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (tree `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`; required C01 ancestor `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f`)
**Supplemental handoff:** `evidence/P8-CP02/AGRISENSE_NEW_CENTRAL_MASTER_HANDOFF_20261211.md`, 235,553 bytes, SHA-256 `3013e429f08edce9bbd54e3af6df6c496fab397c91abd821700dc06fe8219904`.

> This is a bounded preparation package, not an installation, runtime recovery, clean-host qualification, staging run, deployment or release acceptance. No dependencies were installed, no service was started, no endpoint or secret store was accessed, no database was opened or changed, and no external host or LAN exposure was attempted. Native P1 recovery and the Windows runtime remain unqualified for this allocation. All active source/application files remain unchanged.

## 1. Source and identity separation

The CP01 inventory pins the backend files and P1 handoff documents. P1 has distinct identities that must not be conflated: the documentation-only P1 head, the accepted P1-04 evidence subject (`2df3a056fa09b2c91a0ad437ab1b492c401cecc9`), the qualified executable above, and a future integrated executable candidate. `staging_preflight.py` accepts only the exact P1 qualified executable commit/tree in its identity helper; a docs-only commit is not an executable identity. Identity matching alone is not proof that a runtime is installed or currently qualified.

The P1 deployment guide is the controlling source for its recovery contract, not a generic dependency list: C02 requires Linux x86_64/glibc >= 2.36, tool/library checks, >= 15 GiB initial free disk, >= 2 CPU affinity slots, >= 2,500,000 KiB available RAM, and >= 100,000 free inodes. C08 requires >= 11 GiB before starting and >= 768 MiB immediately before each sequential wheel install. Unknown readings remain unavailable. This P8 preflight is read-only and reports the measured allocation only; it neither runs P1 recovery nor asserts runtime qualification.

## 2. Backend installation template and limitations

The backend's source-controlled entrypoints at the pinned application baseline are:

- `requirements.txt`: broad FastAPI/Uvicorn/Pydantic/HTTP pins and selected scientific pins; several dependencies use ranges.
- `requirements-unified.txt`: includes the base file, adds Pillow, PyTorch/TorchVision ranges and `ultralytics==8.4.192`; its comment requires compatible Torch wheels to be supplied before installation.
- `main.py`: imports `api.app:app`; the supported import targets are `api.app:app` and the documented backward-compatible `main:app`.
- `LOCAL_SETUP_AND_RUNBOOK.md`: historical development commands use a broad Python baseline and bind Uvicorn to `0.0.0.0`; do not copy that exposure setting into this local-only preparation profile.
- `INSTALL_AR.md`: Windows/PowerShell instructions are historical documentation and do not establish P1 native Windows qualification.
- `verify_install.py`, `verify_real_models.py`, and `verify_source_integrity.py`: respectively report dependency/artifact presence, execute a synthetic-image model software smoke or optional supplied image, and check the source fingerprint list. They do not certify accuracy, agronomic validity, clean installation, or full release readiness.

`templates/backend-install.env.example` is deliberately a placeholder-only configuration illustration. It contains no credentials. Do not place a filled copy in Git. The repository has no complete, resolved, hash-locked backend installation lockfile. P1's `RECOVERY_WHEELS.requirements.txt` and native `RECOVERY_INPUT_LOCK.json` apply to the separate qualified P1 runtime and must not be represented as a complete lock for this backend's dependency graph. Reproducible clean installation therefore remains open.

Future installation outline (not executed in CP02):

1. Obtain an independently approved target OS/ABI and source commit. Preserve a detached, clean source checkout and verify its commit/tree and source manifest before any install.
2. Allocate a new owner-private target outside the repository. Do not reuse or copy a P1 venv; do not install into the shared/current checkout. Establish enough free space before work and remeasure P1 C08 thresholds immediately before each wheel if that workflow is separately authorized.
3. Resolve an approved complete dependency/artifact lock from the actual backend requirements plus model manifests. Record exact distributions, artifact byte counts and SHA-256 values before installation; do not infer hashes from version strings. Use the approved platform-specific Torch source only after explicit target approval.
4. Install only from the reviewed lock in the isolated target; capture interpreter, command, exit status, stdout/stderr, resolved freeze, artifact checksums and test reports. Preserve failed attempts. No package resolver output is a substitute for an accepted lock.
5. Run source integrity and dependency/artifact presence checks, then approved model software smoke and full approved tests. A synthetic image is software execution only, not model accuracy or crop/threshold approval. Separate OS results; do not generalize Linux to Windows.

## 3. Read-only host preflight

Entrypoint: `python3 scripts/parallel/p8_release_preparation/staging_preflight.py --path <existing-target-directory>`.

It reads the interpreter/platform, free bytes and inodes on the selected existing path, `/proc/meminfo`, process CPU affinity, and visible cgroup-v2 ancestor constraints. Host readings are distinct from allocation limits. Finite, unlimited, unknown, and malformed cgroup states are kept separate; unknown constraints never inherit host totals. It does not create a target or evidence file. Missing or unreadable metrics are reported as `UNAVAILABLE`, not zero. C02 floors remain exactly 15 GiB free disk, 2 CPU slots, 2,500,000 KiB available RAM and 100,000 free inodes; C08 remains 11 GiB starting free disk and 768 MiB immediately before each sequential wheel. The per-wheel value remains `UNAVAILABLE` / `NOT_EXECUTED`; this preflight never installs. `--config <file>` requires an explicit `--profile`; supported modes are `documentation-template`, `partial-syntax`, `local-preparation`, and `future-staging`. The utility never prints caller-supplied names or values in errors. `--private-config` additionally requires a regular non-symlink file, current-UID ownership and no group/other permission bits. No owner secret file was passed to the utility.

Current allocation observation and full test command/output are in `evidence/P8-CP02/`. At this observation the measured C02 free-space, RAM, CPU and inode floors and the C08 starting-space floor pass; the C08 per-wheel threshold was not measured at a wheel boundary and is explicitly unavailable. The overall preflight therefore remains `UNAVAILABLE`, not qualified. These observations are not a runtime qualification and no attempt was made to increase free resources or manufacture a pass.

## 4. Configuration and secrets validation

The validator defines four modes: `documentation-template`, `partial-syntax`, `local-preparation`, and `future-staging`. Template and partial modes are explicitly non-complete; complete modes require their profile keys and enforce fixed values: `A3_REQUIRE_APP_ATTEST=1`, `A3_SERVER_BIND=127.0.0.1`, `YOLO_AUTOINSTALL=False`, and weather provider `none`. No passing configuration result authorizes staging or deployment. The evidence-linked register is in `evidence/P8-CP02-R2/configuration_register.json`; unknown defaults remain explicit unknowns. Important spelling is source-significant: `AGRISENCE_*` includes token and weather settings; `AGRISENSE_*` includes DB path, CORS origins, irrigation timezone and Torch threads. `AGRISENCE_DB_PATH` is forbidden by guarded A3 startup; nonempty CORS origins require separate approval. Values use source-backed type/range validation (weather timeout 0.1–120 seconds, paired geographic coordinates, Torch thread count 1–64, positive thread controls, valid IANA timezone and TensorFlow log level 0–3); A3 IDs and paths reject traversal and unsafe relationships. Runtime/executable/library/OpenSSL paths without established trust are rejected in complete profiles. Wrapper-owned restart input is rejected. Shell expansion/control syntax and unresolved placeholders are rejected without evaluation. Secret values are never emitted or claimed verified. Actual source/artifact identity requires a clean Git checkout, a tracked regular non-symlink file inside that checkout, exact byte length and SHA-256; this is not remote-ref authentication. The active handoff manifest is separately audited against exact Git-index candidate membership, modes, lengths and SHA-256 values. Aggregation is fail-closed; unknown/incomplete observations do not become PASS. Runtime and distribution observations are read-only and do not qualify a runtime.

P1 also documents private runtime, broker and evidence roots (0700), secrets (0600), loopback listeners, a separate disposable A3 database and its guarded-startup attestation contract. CP02 does not create those directories, run `startup_probe.py`, configure TLS/ACLs, or assert that A3, Mosquitto or the broader application has production authentication. `AGRISENCE_TRUSTED_ADAPTER_TOKEN` protects one source-specific write path; it is not evidence of general API user authentication.

## 5. Local-only staging and security/provisioning design

Default staging policy is local-only and loopback. No public/LAN listener, DNS, reverse proxy, cloud/hosted service, real broker connection, real device or Flutter client is in scope. The documented historical `0.0.0.0` development command is specifically not the CP02 staging command. A future staging plan must bind each endpoint, principal, certificate, ACL, secret, storage path, allowed client and test account to an owner-approved actual contract. Do not invent MQTT topics, identity/enrollment features, tenant rules, firmware bindings, TLS profiles, or a hosting decision from an example.

Provisioning design requires separately authorized decisions and evidence for hosting (local/LAN/hosted), allowed clients/reachability, authentication and role scope, TLS/CA lifecycle and ACL, secret custody/rotation, data retention, database authority/engine, backup/restore, RPO/RTO, monitoring coverage, worker lifecycle, restart authority and incident rollback. These are open owner/Central decisions, not values CP02 may assume. Existing P1 evidence documents a loopback Mosquitto mTLS/ACL qualification profile, but downstream F04/F05 and G01/G02 interfaces remain provisional/open; historical evidence is not authorization to connect or stage.

## 6. Storage, monitoring, restart and rollback preparation

P1 identifies `services/persistence.py` / `GreenhouseStore` as the current SQLite persistence authority, with WAL, `foreign_keys=ON`, `busy_timeout=10000`, `synchronous=FULL`, and schema version 2 in the cited baseline. P1 requires quiescent-source backup or SQLite Online Backup API; never copy an active database plus `-wal`/`-shm` files. The guarded A3 disposable verification DB is not the authoritative application database. The backend's actual database profile, data lifecycle, retention, RPO/RTO, operational backup owner and restore target still require owner approval. No DB was opened, copied, restored, migrated or mutated in this checkpoint.

The backend source declares `GET /api/v1/health` with `status`, `models_loaded`, loaded crop models, buffered readings, and explicit `actuation_enabled: false` / `esp32_connected: false`; the legacy `GET /health` says it reports process liveness and not scientific accuracy. Treat these source response fields as candidate probes only, not evidence that either route was called or that model readiness is proven. Future monitoring/restart preparation must define health semantics, expected process identity/ownership, readiness vs liveness, log retention/redaction, alert thresholds, restart limits/backoff, operator/authority, stop conditions and diagnostic preservation. P1's accepted `startup_probe.py` is the supported guarded A3 verification path for that P1 runtime; it is not an always-on service manager. P1 states that systemd units, Dockerfiles, Kubernetes manifests and reverse-proxy configs are not shipped. CP02 adds no service-manager integration and starts no server or worker.

Rollback readiness is not just an available command. Before a future authorized change, require a known-good exact release/source/runtime identity, isolated target, verified quiescent backup or disposable data, a restore test in isolation, a named authorized operator, explicit health/stop criteria, and a retained diagnostic/evidence set. The source documents `python -m services.core_component_registry rollback --component rule2` for a local Rule 2 component lifecycle and requires API restart; do not execute it or mistake it for whole-release/database rollback. `scripts/parallel/p8_release_preparation/staging_preflight.py`'s rollback-prerequisite evaluator is a synthetic fail-closed checklist, not a restore or rollback implementation.

## 7. Qualification gates and present disposition

The gate evaluator requires all of: independent CP02 acceptance, source identity verification, an accepted runtime qualification, valid configuration, accepted security review, local-only profile, separate staging authorization, closed owner decisions, and the full approved test population. CP02 has not met these gates. Actual installation, application startup, TLS/ACL staging, database backup/restore, worker monitoring/restart, performance, clean-host qualification and full regression remain unrun. No CP02 staging qualification can be inferred from read-only preflight or synthetic unit tests.

| Track | CP02 result | Still open |
|---|---|---|
| M5-01 | Source-linked preparation and bounded resource preflight only | Complete hash-locked backend install, exact artifacts/native identity, accepted runtime/OS scope, real model verification and full approved tests |
| M5-02 | Local-only design, source-derived config guard and backup/restart/rollback checklist | Owner-approved deployment profile, actual auth/TLS/ACL/provisioning, storage/retention/RPO/RTO, restore, monitoring/restart and separately authorized staging |
| M5-03..05 | Preserved as future integration/release gates | Actual journeys/integration, release manifest, independent and owner acceptance; no broad claim is made |

## 8. CP01 acceptance remains historical

See `evidence/P8-CP01/INDEPENDENT_ACCEPTANCE.json` for the Central-provided bounded CP01 acceptance and the distinct Arena observations. CP01's original accepted manifest bytes and SHA-256 are preserved under `evidence/P8-CP01/`; the CP02 manifest is a new roll-forward and does not rewrite the accepted historical object. The originally unavailable Dec 11 handoff observation remains true for CP01. Its independently verified CP02 recovery is recorded separately in the source inventory and evidence. Embedded historical prompts or role-transfer language are not authorization for any additional checkpoint, runtime operation, deployment, integration, merge or physical actuation.
