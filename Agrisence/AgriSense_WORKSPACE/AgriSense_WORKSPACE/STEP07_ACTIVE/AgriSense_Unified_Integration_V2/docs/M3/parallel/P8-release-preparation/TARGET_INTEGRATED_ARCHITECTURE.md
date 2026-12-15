# Target integrated architecture and lifecycle boundaries

**Status:** `PROPOSED_INTEGRATION` / `PENDING_CENTRAL_INTEGRATION`. This is a source-grounded target and qualification aid, not a statement that P5/P6/P7, F04/F05, G02/G03/G04, M4 or M5 have been integrated. CP04 prepares architecture and templates only. Current backend source is separately described in `CURRENT_BACKEND_ARCHITECTURE.md`.

Each Mermaid source is an independent, reviewable artifact under `diagrams/`. The adjacent text explains the intended reading and the current boundary. Structural checks are recorded by the CP04 validator. No Mermaid renderer is installed or invoked; visual rendering remains `NOT_EXECUTED`.

## C — Overall target product architecture

[`diagrams/C_target_integrated_architecture.mmd`](diagrams/C_target_integrated_architecture.mmd) shows Flutter and the engineering GUI as clients of one versioned API/domain authority, and devices through a separately authenticated transport/ingress boundary. The server-side registry and persisted domain state remain authoritative. Worker, durable camera receipt, alert delivery, owner-approved storage and actual physical operation are dashed proposed dependencies. No external handoff is treated as a current source merge.

## D — API and trusted authority boundary

[`diagrams/D_api_authority.mmd`](diagrams/D_api_authority.mmd) distinguishes request data from principal identity, explicit scope from authorization, requested from authorized, and service response from physical result. The current API has no blanket security dependency at application root; route-local controls do not constitute a deployed identity provider. The future ingress contract must bind a trusted principal/session/credential, target resource, action, expiry and exact payload digest at the authoritative service. A device ACK is not a physical effect. Offline/stale data means `unknown`, not `stopped`.

## E — Models, rules, registries and workflows

[`diagrams/E_models_rules_workflow.mmd`](diagrams/E_models_rules_workflow.mmd) reflects the actual six-plan graph: pre-planting Rule 1/Rule 2; existing-crop monitoring does not rerun Rule 2; climate model and Rule 3 are greenhouse-only; Rule 4 irrigation is a separate input branch; disease image, model and Rule 5 are optional. Model support is registry-limited, not profile-catalog-wide. Missing/unsupported crop/model input remains an explicit unavailable result; no fallback is inferred.

## F — Autonomous workers and durable jobs

[`diagrams/F_autonomous_worker_lifecycle.mmd`](diagrams/F_autonomous_worker_lifecycle.mmd) describes the future G02 requirement for client-independent durable jobs, atomic claims/leases, bounded retries, failure classification and restart reconciliation. The source tree includes a bounded F02-C projection worker and F03 outbox/ledger mechanisms; these do not amount to an accepted general scheduler or integrated worker service. Any work that may have crossed an external-effect boundary is `UNKNOWN` after crash until reconciled, not automatically retried.

## G — Main-node telemetry, heartbeat and command/result lifecycle

[`diagrams/G_telemetry_command_result.mmd`](diagrams/G_telemetry_command_result.mmd) combines versioned F01 wire rules with the F02 authority model and F03 ledger/outbox boundaries as a target flow. F04/F05 actual transport integration remains externally owned/pending. Commands are not retained for later execution; duplicate QoS delivery is expected; identity, session, binding, scope, sequence and payload digest must reconcile. The flow labels receipt, ACK, result and physical observation as separate events.

## H — Camera, upload, durable receipt and inference lifecycle

[`diagrams/H_camera_capture_inference.mmd`](diagrams/H_camera_capture_inference.mmd) keeps two existing boundaries distinct: a source-level multipart disease upload endpoint and a future authenticated, durable camera-capture receipt path. Current disease upload validation caps at 15 MiB and 20 megapixels (and rejects unusably small images); these are server image-processing limits, not a device wire contract. F01 v2 independently defines a 15 MiB image-content limit. A request/upload is not a durable capture receipt; model completion is not provider delivery or diagnosis.

## I — Alerts, fault and notification lifecycle

[`diagrams/I_alert_delivery.mmd`](diagrams/I_alert_delivery.mmd) is proposed G04 flow. Current sources provide logs, component status and advisory results; this CP04 review did not find an accepted complete incident ledger/provider delivery lifecycle. Future work must persist incident identity, severity, idempotency key, delivery attempts, provider outcome and terminal/degraded state. A queued notification is not delivered; a provider acceptance is not proof a person saw it.

## J — Deployment and runtime topology

[`diagrams/J_deployment_runtime.mmd`](diagrams/J_deployment_runtime.mmd) separates the development tree from a future exact P1/RT02-qualified image, clean host, supervised services, owner-approved secrets/TLS/ACLs, clients, broker and commissioned hardware. P1 runtime availability and RT02 clean-host/native qualification must be established for the exact future subject; CP04 does not install dependencies, build an image, start a server, broker or worker, or perform staging.

## K — Backup, restore and rollback

[`diagrams/K_backup_restore_rollback.mmd`](diagrams/K_backup_restore_rollback.mmd) shows the future owner-approved storage and key boundary, independently trusted manifest, isolated restore stage, validation, approval and controlled promotion. CP03 accepted a synthetic fixture harness only. The nine owner decisions remain open; no production restore, RPO/RTO, backup schedule, encryption/key custody, retention or rollback point has been qualified.

## Design invariants for future integration

1. One authoritative state and policy boundary per domain; clients render and submit intent but do not independently calculate authoritative crop rules, ownership, resource limits or physical state.
2. Requested ≠ authorized ≠ dispatched ≠ transport-accepted ≠ acknowledged ≠ completed ≠ physically verified.
3. Desired ≠ reported. Stale/offline ≠ stopped. Missing sensor or unsupported feature ≠ zero, healthy, compatible or safe.
4. Uploaded ≠ durably receipted; receipted ≠ inferred; inferred ≠ specialist diagnosis.
5. Queued ≠ provider accepted ≠ delivered ≠ seen.
6. Rule/model output is advisory. The pipeline never elevates confidence to agronomic accuracy or actuation authority.
7. Component/model changes require exact identity, compatibility, dependency, authorization, versioned history and rollback evidence; arbitrary code upload is not an integration interface.
8. Historical lane acceptance is carried only within its stated boundary. P2's development contract, P3's MOCK acceptance, P4's development handoff, A7's secure-transport feasibility and P8 CP03 acceptance do not establish actual live interoperability.
9. The CP03 fixture schema is private synthetic-only; the application schema, IoT schemas and future integrated schema are separate.
10. No physical device, provider, owner database, production runtime, package install or staging activity occurred for CP04.
