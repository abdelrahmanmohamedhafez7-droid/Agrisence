# Current backend architecture — immutable CP03-accepted baseline

**Source baseline:** CP03-accepted P8 subject `629ea02f6af32b5ebeeaf288c84c258a7fed4a95`, tree `9367f34d82eeb11c41491ae0592214856e6eb15dc` (see correction in source register if Git abbreviations differ; use full commit/tree from the active manifest). CP03 bounded acceptance is recorded at `evidence/P8-CP03-R1/INDEPENDENT_CENTRAL_FORMAL_ACCEPTANCE.md`. This is the current backend as source inspected at that immutable commit, not the eventual integrated release candidate.

The primary static source identities and exact Git blobs are recorded in `ARCHITECTURE_SOURCE_REGISTER.json`. All API route names in `API_AND_INTERFACE_REGISTER.json` are extracted from source AST without importing the application or starting a server. The static inspection does not generate OpenAPI or prove runtime behavior.

## Diagram A — overall product as presently evidenced

Source: [`diagrams/A_overall_product.mmd`](diagrams/A_overall_product.mmd).

The current P8 root contains an API application, domain/rule/model services, SQLite-based local persistence code, and multiple IoT contract/ledger/runtime modules. Client and firmware handoffs are separate pinned historical artifacts; they are not imported into this source tree as a live integrated Flutter/firmware build. Service boundaries in this diagram distinguish source presence from integrated acceptance. Source implementation is not deployment qualification.

## Diagram B — actual backend component path

Source: [`diagrams/B_current_backend.mmd`](diagrams/B_current_backend.mmd).

`api.app:app` constructs a FastAPI application. It registers handlers in `api/app.py`, includes the `/api/v1/workflow` router from `api/unified_workflow.py`, and appends a bounded set of routes from the separate disease application in `agrisense/api.py`. Workflow routing uses `config/workflow_graph.json` and `services/workflow_graph.py`; pre-planting and monitoring paths call profile, rule, model and persistence components. The `farm`/`plot` fields are partition/scope inputs, not authentication identities. There is no blanket application authentication dependency shown at the root; only selected mutations enforce the trusted-adapter token. Do not expose the development API without a separately approved authentication and deployment boundary.

### Source-implemented components

| Area | Source-backed behavior | Classification / limit |
|---|---|---|
| REST entry and request models | FastAPI handlers, Pydantic inputs and selected route-local guards in `api/app.py`; unified workflow request/handler in `api/unified_workflow.py` | `SOURCE_IMPLEMENTED`; static inspection only, no server started in CP04 |
| Scenario graph | Two environments × three scenario plans; graph validator rejects incompatible nodes and dependency order | `SOURCE_IMPLEMENTED`; does not establish end-to-end journey acceptance |
| Rule registry | Local registry selects pinned built-in or reviewed local plugin paths and verifies artifact hashes before invocation | `SOURCE_IMPLEMENTED`; agronomic approval is not inferred |
| Crop profile/model registries | Profile data covers a broader crop catalog; climate `crop_models.json` enables tomato and cucumber only | `SOURCE_IMPLEMENTED`; profile eligibility is not learned-model support |
| Disease route and image validation | Separate disease package supplies model registry, upload validation and advisory Rule 5 path; only selected routes are attached to the main app | `SOURCE_IMPLEMENTED`; image upload/inference route is not a durable camera-capture receipt workflow |
| Backend persistence | `services/persistence.py` defines SQLite state/history and software pump/window simulation ledgers | `SOURCE_IMPLEMENTED`; engine is owner decision; no owner DB opened and no production restore qualified |
| IoT contracts/authority | F01 strict message parser, F02 schema/registry, F02-C status projection, F03 durable ledger and F04 host simulation/runtime source exist | `SOURCE_IMPLEMENTED` / `BOUNDED_LANE_ACCEPTED` only by their recorded scopes; not a single integrated device deployment |
| Camera/durable receipt, autonomous scheduler, alerts | Some isolated node/transport/runtime source exists; canonical G02/G03/G04 integrated acceptance is absent | `PROPOSED_INTEGRATION` / `PENDING_CENTRAL_INTEGRATION`; no completed durable camera receipt, general scheduler, or provider-delivery claim |
| Flutter and embedded clients | P2/P4 pinned handoff records and P3 mock acceptance are in the P8 source inventory | `HISTORICALLY_DEMONSTRATED`; no actual release-client interoperability or target build is claimed |

### Read-path and authority text

A client request selects its environment/scenario and supplies data. Source validators enforce declared inputs, crop/profile/model eligibility, and missing-data handling; the server-side services and registries select local rule/model implementations. Farm/plot is a routing and persistence partition only. Where route-specific trusted-adapter validation is required, the server reads `AGRISENCE_TRUSTED_ADAPTER_TOKEN` and compares the dedicated request header; caller-provided scope is not identity. Other endpoints have no single global authentication policy, so this source is not an instruction to expose them.

The policy authority resides in the server-side rule/model registry and authoritative store for that domain, not in Flutter, P3 mock screens or embedded nodes. A rule/model recommendation is advisory. The currently connected API code does not establish physical execution. A simulation transition is software-state evidence only.

## Classification and integration boundaries

- `SOURCE_IMPLEMENTED`: implementation is present in the pinned CP03 source tree; not an end-to-end acceptance claim.
- `HISTORICALLY_DEMONSTRATED`: a cited prior lane recorded bounded evidence; not current integrated proof.
- `BOUNDED_LANE_ACCEPTED`: Central accepted only the specified lane scope (CP01–CP03, P1, P2, P3, P4, A5, A6, A7 as applicable).
- `SYNTHETIC_FIXTURE_VERIFIED`: private disposable fixtures only.
- `PROPOSED_INTEGRATION` / `PENDING_CENTRAL_INTEGRATION`: target edges or lifecycle remain to be reconciled at actual Central integration.
- `PENDING_EXTERNAL_TEAM`, `NOT_EXECUTED`, `NOT_QUALIFIED`: Flutter/firmware, clean-host/runtime, real model, staging or operational qualification absent.

The CP03 synthetic four-table fixture is not a production schema. The target ERD separates the current local backend store, F02 simulated ingestion database, F03 fixture ledger, and per-device fixture store; no cross-file foreign keys are implied.

## Static API limitation

`api/app.py` imports dependencies and may initialize mutable stores/configuration at application construction. CP04 intentionally does not import it. The route register is AST-derived from the immutable source and existing versioned F01 artifacts. Future OpenAPI generation must be performed only in an approved isolated runtime with a disposable DB, no owner config/secrets, exact dependencies, and separate Central authorization. No live endpoint test is claimed here.
