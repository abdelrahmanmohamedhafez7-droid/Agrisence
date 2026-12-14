# P8 CP01 source-linked release dependency inventory

**Backend root:** `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/`
**Source snapshot:** entry `3649cc69e16ecd49d80ca08a0bf806738a1f888f`, tree `f41eca13b8091dca88b2c2395d10127f47ee8036`.
**Identity detail:** `SOURCE_INVENTORY.json` carries immutable commit/tree/path/Git blob/mode/SHA256 for each cited source. The validator checks those values against Git objects. Lane documentation HEADs are not conflated with the executable evidence subjects recorded inside those handoffs.

## Pinned dependency identities and subject separation

All lane commits, trees, parents, P1/P2/P3/P4 manifest blobs, and source-ref-to-commit bindings are recorded in `SOURCE_INVENTORY.json` and checked by the validator. CP01-R1 also binds production validation to the trusted constants `abdelrahmanmohamedhafez7-droid/Agrisence` / repository ID `1465939392`, independent of inventory fields; synthetic tests pass their fixture identity explicitly. Invoke production validation from the repository root as `python3 Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/scripts/parallel/p8_release_preparation/validate_inventory.py --inventory Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P8-release-preparation/SOURCE_INVENTORY.json --repo-root .`. The local Git-object checks establish commit/tree/blob/content consistency only; they do not authenticate GitHub repository ownership or remote-ref publication. At entry the exact documentation HEADs were P1 `ad830a796473485dc0ca9c15db4dd8ba842e5fb4` / tree `3fa9e9d8cda1ca6e8653d6fff027cf82a23987e6`; P2 `671ed4c3ef2ec709da2245917de54b82f2332293` / tree `ad2072fb3b87f11a848b1a8958f1b3ea32a078b5`; P3 `e155d5a2b575226762674164532890c95c225ed9` / tree `35c087b5c3d5a294051474471082e66de063ae1e`; P4 `916d80ad08307e345d620b7474284710567bb830` / tree `757563cef23aff4cbb565aed7642df972c7c8edb`. P1's documented accepted evidence subject `2df3a056…` (tree `bd05202e…`) and qualified executable `f2b79f45…` (tree `00fbfa90…`) are separate from the P1 documentation head; the specified C01 ancestor `0f04da11…` is a verified ancestor of the executable. Its R7 C13 fingerprint remains historical/target-specific. P2's bounded acceptance subject is `4ef826f7…` (tree `88f8b6c7…`); P3's mock executable subject is `027b690b…` (tree `06d24b73…`); P4's accepted development-handoff subject is `6278a0d9…` (tree `5128607c…`). Each is distinct from its lane documentation HEAD and all remain bounded by the handoff's scope.

## Authoritative-source discovery

The required Dec 11 master handoff, `AGRISENSE_NEW_CENTRAL_MASTER_HANDOFF_20261211.md`, was searched by exact name in the entry Git tree and filesystem; authenticated GitHub repository code search returned no matches; connected Google Drive name/full-text search returned no matching source document (only two unrelated A7 ZIPs matching a broad `20261211` term). Therefore its expected digest `3013e429f08edce9bbd54e3af6df6c496fab397c91abd821700dc06fe8219904` is **not verified**. No historical wording is invented. The five M5 requirement descriptions below are transcribed from the owner-supplied Directive 01. The source-discovery limitation and search outputs are recorded under `evidence/P8-CP01/`.

## A. Active backend modules and responsibilities — static source findings

| Responsibility | Source-linked files | Inventory finding |
|---|---|---|
| Application entry | `main.py`, `api/app.py` | `main.py` re-exports the FastAPI app; `api/app.py` creates the app, middleware and route registrations. The module docstring and legacy runbook give different launch hosts; no service was started. |
| Unified workflow | `api/unified_workflow.py`, `system_orchestrator.py` | Existing workflow/orchestration integration; the exact endpoint and composition must be reconciled with P2/P3 DTOs before any full-integration assertion. |
| Environment, sensors, rules | `config/settings.py`, `data_collection/**`, `rules/**`, `controllers/**`, `services/**` | Existing environment inputs, validation, advisory decisions and software-only simulation; not proof of field-safe agronomy or physical control. |
| Durable greenhouse state | `services/persistence.py` | `GreenhouseStore` is SQLite-backed. Source explicitly warns farm/plot scope is not an authentication boundary. Existing additive migrations and transactional guards are local subsystem behavior, not a unified multi-tenant deployment contract. |
| F02 schema/provisioning | `iot/f02_schema.py`, `iot/f02_database.py`, `iot/f02_managed_database.py`, `iot/f02_sessions.py`, `iot/f02_registry.py` | Separate managed simulation/provisioning and registry/session state; synthetic/authorized fixtures and owner-scoped connection checks are in code/tests. No new store or schema proposed. |
| F02-C read/worker | `iot/f02c_repository.py`, `iot/f02c_read.py`, `iot/f02c_worker.py`, `iot/f02c_schema.py` | Read-only evidence qualification against current tenant, deployment, node/session/credential/binding and channel authority; this source does not itself establish a production process supervisor or current-host durable worker qualification. |
| F03 authority and ledger | `iot/f03_authority.py`, `iot/f03_ledger.py`, `iot/f03_inbox.py`, `iot/f03_outbox.py`, `iot/f03_reconciliation.py`, `iot/f03_wire.py` | Durable command/provenance/inbox/outbox and reconciliation seams exist. Retain F03 transaction and replay invariants; no cross-lane duplicated accounting is authorized. |
| F04 transport/device | `iot/f04_*.py` | Broker, TLS, principal, gateway, camera/main-node and device lifecycle modules exist in the entry source. General Central owns F04/F05 acceptance; CP01 did not start a broker or assert live transport. |
| Registries | `model_registry.json`, `component_registry.json`, `config/core_component_registry.json`, `config/crop_models.json` | Static registry identities and release-status strings are source assertions only. Rule 1–4 registry labels mark agronomic review pending; Rule 5 entries include draft/reference-only statuses. |

## B. Application routes and configuration seams

`api/app.py` has 51 source-level route decorator declarations; `api/unified_workflow.py` declares two `/api/v1/workflow` routes (`/evaluate`, `/monitor`) and `api/app.py` appends four selected disease routes from `agrisense.api` (`/api/v1/models`, `/api/v1/guidance/coverage`, `/api/v1/image-guidance/{crop_type}`, `/api/v1/disease/predict`). This is static source discovery only; no FastAPI import, runtime route enumeration, startup, or HTTP request occurred. `main.py` is a compatibility import. `AGRISENSE_DB_PATH` selects the `services.persistence` SQLite path (default under the active root's `data/`). `config/settings.py`, `config/model_config.json`, `config/sensors_registry.json`, registries, and environment variables are configuration seams, not evidence that production-safe secrets, TLS, tenant binding, or ACL configuration exists for an M5 deployment.

The runbook's documented `/api/v1` health/request examples and uvicorn commands are static instructions. The existing API's in-code docstring includes loopback host/port while runbook examples include `0.0.0.0`; this must be resolved for the target environment rather than assumed.

## C. State, migrations, workers, and ownership boundaries

Several subsystem SQLite stores and schema lifecycles exist (greenhouse, F02 simulation/managed state, F02-C authority/evidence and F03 ledger/inbox/outbox). Their existence does not answer the M5 requirement for one authoritative cross-domain store or a permitted data migration plan. No P8 source creates a competing production store, scheduler, accounting ledger, runtime worker, API entrypoint, or identity authority.

Historical F03/A06 worker qualification records exist in Central evidence. P1's accepted target qualification also has a purpose-built runtime/supervision path. Neither record is evidence that this current P8 allocation has a durable independent worker, liveness/health contract, service manager, restart test, or clean-host boot qualification. Backup/restore/corruption refusal and recovery remain future test obligations.

## D. Runtime/package pins and target boundary

Active backend requirement files:

- `requirements.txt`: `numpy==2.1.3`, `pandas==2.2.3`, `catboost==1.2.8`, `xgboost==3.1.3`, `lightgbm==4.6.0`, `tensorflow==2.20.0`, `keras==3.13.2`, `rfc8785==0.1.4`; FastAPI `>=0.110,<1`, Uvicorn `[standard] >=0.27,<1`, Pydantic `>=2.6,<3`, requests `>=2.31,<3`, httpx `>=0.27,<1`, pytest `>=8,<10` are ranges, not exact pins.
- `requirements-unified.txt`: includes the above plus `python-multipart>=0.0.20,<1`, `Pillow>=12,<14`, `torch>=2.10,<2.12`, `torchvision>=0.25,<0.27`, and `ultralytics==8.4.192`; comments require a compatible CPU/CUDA Torch wheel before install.
- `requirements-contract-tests.txt`: exact `pytest==9.2.0`, `rfc8785==0.1.4`, `jsonschema==4.25.1`, `openapi-spec-validator==0.7.2`.
- P1 recovery records a separate accepted Debian 12/x86_64 target identity: GLIBC 2.36, CPython 3.12.12, SQLite 3.50.4, OpenSSL 3.0.20, zlib 1.3.1, GLVND 1.6.0, Mosquitto 2.0.23, separate Paho client 2.1.0, and a 123-entry package freeze. The P1 final documentation head is not the P1 qualified executable (`f2b79f4580686f2c9b71614b335bb06bd35d9e1f`, tree `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`); P1 records the historical R7 C13 fingerprint `7bf42743…cfb`. Do not reuse that fingerprint as P8 qualification.

The local CP01 host is Debian 12 x86_64/glibc 2.36 with `/usr/bin/python3` 3.11.2, 2 CPUs, ~3.75 GiB available RAM, and ~19 GiB free filesystem space at observation. Python packages FastAPI, Uvicorn, Pydantic, pytest, RFC8785, NumPy, pandas, Torch, TensorFlow, CatBoost, XGBoost and LightGBM were not importable; Mosquitto and GLVND package were absent. Full runtime/model/test qualification is not executed. See `evidence/P8-CP01/environment.json` for exact runtime/library/resource probes.

## E. Model/component identities and supported operating scope

`model_registry.json` identifies cucumber model v1.0.0 (Torch weights plus YOLO11n lesion detector) and tomato model v1.0.0-integration (Torch weights), with registry status `validation_blocked_development_only`. `config/crop_models.json` routes tomato to a CatBoost/GRU forecast family and cucumber to LightGBM/XGBoost/ExtraTrees, 10-minute forecast horizon. `artifacts/metadata.json` records a 6×10 input window and 5-minute interval for temperature/humidity forecasts. `artifacts/catboost_tair.cbm`, `artifacts/gru_model.keras`, crop-specific model artifacts, preprocessing and registry blobs are bound in `SOURCE_INVENTORY.json` by Git blob/mode and SHA256.

Supported OS/ABI/hardware scope is **not established by this source inventory**. Current artifacts/registries do not qualify P8 native model compatibility, clinical/diagnostic claims, agricultural suitability, CUDA requirements, or production-serving behavior. Existing `verify_install.py`, `verify_real_models.py`, and `verify_source_integrity.py` are read-only discovery anchors; they were not run because dependencies are missing and CP01 does not authorize model runtime execution.

## F. Installation, recovery, verification, rollback, auth, and transport

`LOCAL_SETUP_AND_RUNBOOK.md`, `INSTALL_AR.md`, `ARCHITECTURE_AND_COMPONENT_REPLACEMENT_GUIDE.md`, `verify_install.py`, `verify_real_models.py`, and `verify_source_integrity.py` are present with immutable source identities. They contain legacy versions/instructions (including Python 3.11+, version ranges, fallback install wording, and local developer commands) that conflict with exact M5 reproducibility and must not be executed as authoritative deployment steps. Architecture/runbook registry rollback references exist but are local component lifecycle instructions; they are not an end-to-end deployment rollback or backup-restore proof.

P1 `DEPLOYMENT_PREPARATION.md` and `RECOVERY.md` describe a pinned Linux recovery/qualification process and exact historical target. They explicitly retain clean-host/consuming-allocation and current Central acceptance obligations; no P1 build or recovery was started in P8. Current app seams include a database path env var and CORS middleware; F04 sources contain TLS/principal/broker seams; P1 documents Mosquitto ACL/TLS preparation. No real credential, key, broker, endpoint, or production database was read or started.

## G. Preserved F01/F02/F03 and A4/A5/A6 invariants

The applicable contract source is `iot/f01_contracts.py` (exact base Git blob `33b3d6330de56f6df14e97790a25e30c21a0f45f`). F01 tests and schemas are listed by source identity in the JSON inventory. The table is an inventory of requirements to preserve, not a CP01 behavioral pass:

| Invariant | Exact source references | Classification / limit |
|---|---|---|
| Strict UTF-8 JSON, exact version and closed typed fields | `iot/f01_contracts.py`; `contracts/f01/v1|v2|v3/message.schema.json`; `tests/test_f01_d1_contracts.py`, `test_f01_d2_contracts.py`, `test_f01_e2a_contracts.py`, `test_f01_e2b_artifacts.py`, `test_f01_e2r1_contracts.py` | `SOURCE_VERIFIED`; parser/schema code exists; not rerun in CP01. |
| Duplicate-key, non-finite value, malformed/offset-free timestamp rejection | F01 parser helpers and the exact F01 D1/D2/E2A/E2B/E2R1 test files above | `SOURCE_VERIFIED`; current CP01 tests do not re-execute contract behavior. |
| JCS/RFC8785 canonical digest / SHA256 binding | F01 contract + RFC8785 pin; P4 CP06 portable vector documentation | `HISTORICAL_EVIDENCE` for prior scope; no fresh P8 wire conformance. |
| Trusted device/principal/tenant authority and farm/plot/device isolation | F02 session/registry and F03 authority/ledger; P5 CP01 status; tests for F02/F03 isolation | P5 evidence is synthetic bounded and not integrated; no weakening of authority seams. |
| Replay, operation provenance, ledger idempotency | F03 inbox/outbox/ledger/reconciliation and tests; A4/P4 reconciliation | `SOURCE_VERIFIED` / `HISTORICAL_EVIDENCE`; preserve as downstream acceptance prerequisite. |
| MQTT QoS1 duplicate handling, stale retained executable-command rejection, TLS/ACL | F04 MQTT/transport/principal modules and tests; P1 R7 evidence | Historical target evidence only; no P8 broker or live transport execution. |
| Exact approved JPEG boundary and upload byte receipt | F01 image contract/parser + P4 camera/receipt matrices | `SOURCE_VERIFIED` / `HISTORICAL_EVIDENCE`; no P6/G03 live upload service accepted by P8. |
| Durable worker independence and conservative unknown/degraded state | F02-C worker/read modules, F03 state transitions, F03 A06 historical evidence | Source/historical only; P8 supervision/health/restart not tested. |
| No fabricated inference, delivery, or physical-actuation claims; simulation separated from actual hardware | F01 evidence types, `iot/adapters.py` disabled adapter, P3 mock acceptance, P4 CP08 acceptance | Binding scope limits; no actual hardware/inference/delivery claim in this CP01. |
| One authoritative domain store; no duplicate accounting, scheduler, or identity authority | Existing persistence/F02/F03 boundaries, P5 G01 CP01 status, Central F04/F05 packet | `INTEGRATION_PENDING`; no P8 store/scheduler/authority change. |
| A4/A5/A6 reuse and applicability | P4 `CP01_A4_RECONCILIATION.md`, P1 `P1_FINAL_HANDOFF.md`, Central current F04/A5/A6 coordination evidence | A4 says static inventory-only/historical mappings require documented adaptation; P1 carries `A6_INT_01` open; final applicable A4/A5/A6 reconciliation is not complete for this exact P8 candidate. |

## H. Journey, modularity, regression, and release evidence inventory

Existing source includes `tests/test_six_journey_contracts.py`, M1 six-journey tests, API/persistence/system-orchestrator tests, F01–F04 contract/transport/state tests, model router/input validation tests, M3 workflow/API tests, disease lifecycle/model validation tests, and M2 verification scripts/reports. These are discovery populations, not the CP01 executed suite and not one M5 end-to-end run. Test paths are explicitly counted in `SOURCE_INVENTORY.json`; CP01 executes only its own isolated validator suite. Full project regression is not run against this integration baseline.

## I. Conflicts and future qualification gates

1. `RELEASE_INFO.json` and runbooks cite historic Python 3.11/Windows and test counts, while P1 target qualification requires a distinct Linux CPython 3.12.12/native set. A development report or historical run count is not current M5 qualification.
2. Root requirement ranges are not fully reproducible locks; active model families include native/runtime-sensitive Torch, TensorFlow/Keras, CatBoost, XGBoost and LightGBM components. Model/OS/native artifact hashes, supported operations and clean install remain to be proven on the exact allocation.
3. API host/port documentation differs from the active module docstring; authentication/tenant binding, TLS, ACL and production configuration require owner-approved integration, not inferred from CORS or local adapters.
4. Multiple subsystem persistence boundaries exist; final shared store, schema/migrations, backup/restore, restart and rollback behavior need Central/P5 reconciliation. No state mutation was performed here.
5. P2 remains development-only/mock-only routes; P3 is a bounded mock GUI; P4 is development handoff without target/live/physical evidence. Their acceptance subjects and documentation heads are recorded separately.
6. P5 current remote CP01 candidate is not integrated/accepted; P6/P7 refs did not advance at entry; Central F04/F05 current evidence reports a runtime identity block. No cross-lane candidate is an accepted F04/F05 baseline.
7. Future M5 qualification must execute the exact gates in `REQUIREMENT_MATRIX.json`, retain failed attempts and negative/causal controls, and receive independent P8 Central review before CP02. No M5, Gate SW/Gate FULL, F04/F05, or project acceptance is implied.

## J. CP01-R1 bounded validator correction and transfer recovery

Independent Central's R1-C01 duplicate-node reproduction and R1-C02 repository-label reproduction are addressed only in the P8 inventory validator and its focused tests. Test record IDs and test node IDs are syntax-validated and unique independently. Production CLI validation binds the inventory to fixed trusted constants `abdelrahmanmohamedhafez7-droid/Agrisence` and numeric ID `1465939392`; synthetic callers must pass their trusted fixture name and ID explicitly. The production path requires exactly M5-01 through M5-05. The 110 original source records are preserved. The 28-node focused suite and isolated causal controls are captured under `evidence/P8-CP01-R1/`.

All seven evidence logs omitted from the transferred patch were recovered from this allocation and verified against their exact provided byte lengths and SHA256 digests. `git check-ignore -v` identifies the active backend `.gitignore` line 12 pattern `*.log`; no ignore rule was changed. The exact old 33-file candidate was snapshotted at `evidence/P8-CP01-R1/pre_r1_candidate_snapshot.tar` with a SHA256 inventory at `pre_r1_candidate_snapshot.json`. The seven original CP01 logs remain byte-identical. Local Git-object verification proves only consistency against local immutable objects; GitHub ownership and publication require separate authenticated remote readback.

The entry worktree-cleanliness record remains `UNVERIFIED`. Separately, `git ls-tree` against the immutable base commit `3649cc69e16ecd49d80ca08a0bf806738a1f888f` returned no entries for each exact P8 write prefix (docs, scripts, tests). This establishes base-tree namespace absence and does not repair or imply historical local worktree cleanliness.
