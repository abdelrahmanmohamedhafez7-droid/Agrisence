# Final integrated qualification template — future checkpoint only

> **Not evidence of qualification.** CP04 only prepares this form. No central integration, M5/final acceptance, clean install, staging, production deployment, restore, physical validation or final release decision occurred. CP05 is not authorized. Keep each blank field blank until a separately authorized exact-subject execution is independently reviewed.

## 0. Immutable subject and scope

- Repository / owner / repository ID: `TBD`
- Branch/ref and authorized official-ref policy: `TBD`
- Commit / tree / parent / manifest digest / candidate identity: `TBD`
- Exact included source and artifact blob identities; production inventory verified against immutable Git objects: `TBD`
- Included and explicitly excluded paths; all evidence artifacts enumerated: `TBD`
- Acceptance authority, explicit decision, timestamp and authenticated readback: `TBD`
- Scope claim and non-claims: `TBD`

## 1. G01 — durable scoped storage and authorization

**Gate definition:** G01 is the downstream integrated backend gate for durable, tenant/resource-scoped storage and server-enforced authorization. It is not the historical A1/A2 G01/G02 work and must not be relabeled as central architecture/shared-contract integration.

Evidence required: the durable repository/data model and migrations for users, roles, memberships, farms, plots, crop sessions, ownership and grants; authenticated principal-to-tenant/resource scope on every read/write; tenant isolation and cross-farm/plot refusal; IDOR and revoked-grant/session negatives; durable transactions, relational constraints and concurrency semantics; rollback and a nonempty authorized restore rehearsal; applicable A6 reconciliation with exact strict reconciliation before reuse. Attach exact source/tree/schema/migration identities, test population, commands, refusal/allow records, logs, nonempty before/after snapshots and independent review. Record each condition `NOT_EXECUTED`, `PASS` or `FAIL` on the immutable subject. This P8 closeout has not accessed an owner database or executed the integrated G01 gate. Shared API/client contract interoperability is a separate dependency and cannot be inferred from G01.

## 2. G02 — durable autonomous operation independent of manual endpoints

Evidence: job/operation acceptance persists before work; atomic claim, idempotency, leases, crash/restart recovery, bounded retry and permanent-failure handling; unknown-after-effect reconciliation; no operator Swagger interaction required. Test queued/claimed/running/completed/failed/unknown states, concurrency and restart. Attach DB state snapshots and exact worker logs. Client-independent durable worker is a gate, not satisfied by F02-C projection or isolated F03 source alone.

## 3. G03 — camera capture, durable receipt and inference lifecycle

Evidence: authenticated independent camera identity; capture status and bytes/digest; durable receipt/object reference and retention/access policy; duplicate/retry behavior; receipt-to-inference correlation; exact model and preprocessing; unavailable/reject behavior; audit and user-visible state. Separate camera capture receipt from HTTP upload and model result. Attach fixtures, object/receipt IDs, hashes, model artifacts, all lifecycle timestamps, privacy/security review and actual client/firmware interoperability. No diagnosis or field efficacy implied.

## 4. G04 — incident, fault, alert and notification lifecycle

Evidence: durable incident identity/severity/dedup; ACK vs mute vs resolution; notification outbox, retries/idempotency, provider receipt/failure, registration/revocation, per-node intent and recovery evidence. Exercise offline/stale, low tank/no flow/unknown window, invalid sensor/model/camera, repeated storms and provider outage. Do not claim provider accepted equals delivered or seen. Include configured provider identity only if authorized and redacted safely in logs.

## 5. G05 — executable modularity matrix

Complete every MOD-01–MOD-12 row from `MODULARITY_MOD01-MOD12_QUALIFICATION_TEMPLATE.md`. Attach exact integrated candidate, before/after stable contract snapshots, hashes, tests and explicit failures. No row may be inferred from a design document or isolated lane test.

## 6. G06 — six integrated journeys and user-facing demonstration

Execute J1–J6 from `J1-J6_QUALIFICATION_TEMPLATES.md` using actual approved clients and shared backend. Provide recording/step log, exact input fixtures, client/API/build identity, response/evidence IDs, persistence snapshots, degraded/negative cases and no-effect assertions. No manual Swagger substitution. UI must render exact server state/version and explicit unavailable/unknown status; no shadow rule calculation.

## 7. Exact runtime, real model, operating system and test scope

- Approved supported OS/host/hardware matrix and exact native/runtime identity: `TBD`
- Complete lock with exact hashes and provenance; clean isolated install log: `TBD`
- Artifact inventory: every model/scaler/label/config/firmware artifact and digest: `TBD`
- Authorized real model verification/inference and expected fixture provenance: `TBD`
- Full approved backend/client/firmware/transport/native test population, exact commands and collection: `TBD`
- CP01–CP04 test preservation/reconciliation and excluded/unrun populations: `TBD`
- Results, stdout/stderr/JUnit hashes, exit codes, skips/warnings and defects: `TBD`
- P1 runtime and RT02 clean-host prerequisite subject/evidence: `TBD`

No package installation or real model inference is implied by this CP04 template.

## 8. Deployment, security, backup and recovery

Confirm approved authN/authZ and scope; threat model; TLS and owner-issued keys; secret/key custody; broker ACLs; network exposure; least privilege; observability/audit; rollback; backup/restore; retention; incident response; commissioning interlocks. Record exact target subject, authorized change ticket, operator, approval, start/end, evidence, rollback. Production restore and physical effects require separate explicit owner authorization and qualification.

### Unresolved owner decisions (all remain pending)

1. `FINAL_DATABASE_ENGINE`
2. `BACKUP_STORAGE_LOCATION`
3. `BACKUP_ENCRYPTION_AND_KEY_CUSTODY`
4. `BACKUP_RETENTION`
5. `RPO`
6. `RTO`
7. `ACTUAL_BACKUP_SCHEDULE`
8. `PRODUCTION_RESTORE_AUTHORIZATION`
9. `DEPLOYMENT_PROFILE`

No production deployment or backup/restore assertion may proceed while its required owner decision is unresolved.

## 9. Exit decision

- G01–G06 evidence complete and independently reviewed: `TBD`
- P1 / RT02 / external team / hardware owner prerequisites met: `TBD`
- All deviations/risks accepted by named authority: `TBD`
- Production/physical permission: `TBD` (separate from software qualification)
- Decision: `NOT_DECIDED`
- Approver / date / exact subject readback: `TBD`

A final acceptance statement must name only the validated immutable subject and its bounded scope. No inherited historical evidence silently substitutes for this exact-subject proof.


## 10. Downstream integrated gate traceability (pending)

| Gate | Required bounded subject | Current disposition |
|---|---|---|
| G01 | Durable scoped storage, authentication and server-side authorization | NOT_EXECUTED / pending integrated backend |
| G02 | Autonomous durable workers, retries, leases and restart recovery | NOT_EXECUTED / pending integrated backend |
| G03 | Camera capture, durable receipt and inference lifecycle | NOT_EXECUTED / pending camera and inference integration |
| G04 | Durable incidents, alert and notification lifecycle | NOT_EXECUTED / pending alert integration |
| G05 | Executable MOD-01–MOD-12 modularity qualification | NOT_EXECUTED / pending integrated candidate |
| G06 | Integrated J1–J6 user journeys | NOT_EXECUTED / pending Central/client integration |

G01–G06 are downstream integrated backend gates. Historical A1/A2 G01/G02 results are not substitutes. Reuse of A5 wrappers or A6 reconciliation requires their lane-specific qualifications before that reuse; no frozen lane is reopened by this handoff.
