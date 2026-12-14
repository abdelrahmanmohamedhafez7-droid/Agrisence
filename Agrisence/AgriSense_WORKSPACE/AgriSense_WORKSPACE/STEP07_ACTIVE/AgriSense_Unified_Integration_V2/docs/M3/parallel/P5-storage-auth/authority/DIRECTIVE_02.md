# Directive 02 — Operating Record (P5 / G01 CP02)

This file records, in durable repository form, the operative content of the
**Directive 02** instruction received in the Arena session `f5cabea4` on
2026-12-14. It is an operating record authored for this lane; it is **not** a
verbatim reproduction of any earlier directive, because Directive 01 verbatim
text was not persisted and cannot be reproduced without fabrication.

- Repository: `abdelrahmanmohamedhafez7-droid/Agrisence`
- Official ref: `parallel/p5-g01-storage-auth`
- Execution ref: `arena/f5cabea4-agrisence`
- Checkpoint: `P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE`
- Entry head: `b4d1a0c6fbc6d946f7c30d6d2e39a6be7f272dd4`
- Entry tree: `4f9c1c4d844a5b19133a2426bbf407013a55b826`
- Entry parent: `f1331c639eb3dce8d1432e180d77b1f7ab0367c0`

## Directive 02 — operative requirements (recorded)

### §4 Restored control baseline (authoritative)

The original P5-T01..T12 control titles are **restored** and are the only
authoritative mapping. They must not be reinterpreted, renumbered, replaced,
or summarized into different obligations.

| ID | Restored exact title |
|---|---|
| P5-T01 | Authenticated permitted user |
| P5-T02 | Unauthenticated and default deny |
| P5-T03 | Cross-tenant object and list isolation |
| P5-T04 | Nested farm/plot/crop/device mismatch |
| P5-T05 | Revocation during operation and after restart |
| P5-T06 | Role escalation and forged actor refusal |
| P5-T07 | Device principal versus human principal confusion |
| P5-T08 | Constraint and transaction rollback |
| P5-T09 | Representative nonempty migration |
| P5-T10 | WAL-consistent backup/restore and corrupt input rejection |
| P5-T11 | Historical audit and pagination scope |
| P5-T12 | Causal authorization and constraint mutations |

Other discovered obligations are auxiliary requirement IDs and never substitute
for the original controls. Every requirement carries seven separated dimensions:

1. existing source capability
2. actual existing test evidence
3. actual new P5 test evidence
4. bounded fixture verification
5. actual production/integration verification
6. remaining gaps
7. external authoritative decision dependencies

Truth rules:

- Previous `P5-T08` / `P5-T12` `VERIFIED` statuses were **insufficient**.
- CP01 bounded credential revocation is **not** full `P5-T05`.
- CP01 synthetic device authority is **not** full `P5-T01`.
- `P5-T09` keeps its **migration** meaning; `P5-T10` keeps its
  **backup/restore** meaning.
- The JUnit filename discrepancy (`evidence/CP01/07_junit-cp01-harness.xml`
  actual vs `junit-cp01-harness.xml` references) is reconciled explicitly
  without rewriting historical evidence.

### §5 Causal hardening

`scripts/parallel/p5_storage_auth/cp01_causal.py` must not use a bare
`except Exception`. It must distinguish:

- typed authorization refusal (with the expected stable reason where the
  primitive exposes one),
- unrelated exception (which must FAIL the control),
- unexpected acceptance,
- unexpected mutation.

The valid authority must still succeed under the same fixtures. An unrelated
injected error must never yield a false security PASS. The bounded four-step
mutation discipline is retained and no mutated shared source is ever committed.

### §6 A6

Pins: `A6_ACCEPTED_EXECUTABLE=400b2919049194a554a9699429a2dee397d61660`,
`A6_FINAL_HANDOFF=0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c`,
`G01_DECISION_PACKET.md` blob `738de8a2`,
`A5_A6_PREDICATES.md` blob `8442d328`.

Preserve `A6-G01..G17` and `A6-D01..D10` identities. `A6-D03..D07` remain
owner-pending. Build an **adoption applicability matrix** for the actual CP02
artifacts/runners/evidence against the seven `A6_INT_01` reconciliation
predicates, and verify it via real enforcement controls. Do **not** globally
close `A6_INT_01`; do not conflate it with the separate B23-specific negative
worker-cause probe. Isolate blocked behavior and report any prerequisite.

### §7–§12 CP02 authorization and membership core

- Reusable, namespaced, isolated authorization+membership **candidate** over
  accepted primitives. It is not a competing production auth engine.
- Fixtures may fill missing **human-auth seams** only if they are
  non-confusable with real authentication and carry an explicit authority
  boundary. They must not trust caller claims, cannot silently activate
  production, and the same seam must later accept an approved trusted
  principal provider. F02/F03 device and command authority is preserved.
- Trusted server-side principal resolution seam: `user_id`, `tenant_id`,
  `farm_id`, `plot_id`, `crop_session_id`, `device_id`, `role`, `permission`,
  `actor`, `scope` are **claims, not evidence**. Refuse missing, unknown,
  malformed, wrong-type, inactive, expired-fixture, revoked-membership,
  revoked-device-grant, unresolved-resource, unknown-permission,
  unsupported-action, ambiguous-scope. Default deny. No invented token expiry
  (fixture expiry state or injected test clock only). A Python dataclass
  constructor is not a security boundary; document same-process trust
  assumptions.
- Resource graph: at least two tenants, multiple users/farms/plots/crop
  sessions/devices, active and inactive memberships/grants, overlapping local
  ids, synthetic IDs only, disposable SQLite fixture. Full ancestry
  tenant→farm→plot→crop session/device derived from stored relationships and
  real query/transaction seams.
- Enforce list, detail, update, delete, download, export, nested lookup,
  history and pagination with an explicit action→permission map. Prevent
  cross-tenant direct lookup, list leakage, nested substitution, forged
  ownership, role escalation via request fields, unscoped fallback, existence
  disclosure, and stale permission cache. Deletions only on disposable fixture
  records. Verify unchanged state on refused mutations.
- Revocation takes effect at operation time and persists across restart/reopen.
  Role downgrade invalidates. Unrelated tenants are unaffected. Deterministic
  in-flight revocation control via a synchronous barrier/transaction seam and
  separate SQLite connections (no sleep-only races). Define the linearization
  policy. Do not alter F02 lease epoch or solve F04 ACTIVE recovery.
- Immutable audit context: trusted actor, requested scope, resolved scope,
  action, outcome, authoritative membership/grant state, reason class,
  UTC/fixture clock, correlation id. Keep internal diagnostic reason separate
  from the non-disclosing public denial. Refused requests must not mutate
  protected domain state.

### §13–§15 Mandatory CP02 controls, causal mutants, interface

Mandatory controls mapped to the restored baseline: T01 permitted trusted
fixture human principal (state that production auth remains unverified); T02
missing/unauth context, unknown action, default deny; T03 two-tenant object and
list isolation (read/update/delete/download negatives); T04 nested
farm/plot/crop/device mismatch; T05 revocation at operation time, stale
authorization, deterministic concurrent ordering, restart; T06 wrong role,
downgrade, forged actor, escalation; T07 device≠human, human cannot acquire
device authority by claiming a device id; T12 causal authorization enforcement
mutation. Independent positive control per exercised permission/boundary;
denials assert the correct rejection class. T08/T09/T10 and complete T11/T12
constraint coverage are deferred to later checkpoints.

At least three causal authorization mutants: (1) missing tenant boundary
enforcement; (2) missing current membership/revocation enforcement;
(3) wrong principal-domain acceptance. Each runs pristine pass → single
weakening → same discriminating test detects → distinguish unrelated runtime
errors → fresh pristine → pass restored. Never commit a mutant. Record target,
paths, command, exit codes, expected detection reason, restored identity.

Extend the versioned `INTERFACE_REGISTER` with an importable isolated
consumer-facing interface (principal type+provenance, scope ids, requested
action, current decision, membership/revocation semantics, denial taxonomy,
non-disclosing public denial, audit context, failure/unavailable-authority
behavior, fixture-only examples). Classify as `PROPOSED_BOUNDED_CANDIDATE` /
`NOT_PRODUCTION_AUTHENTICATION` / `NOT_SHARED_API_IMPLEMENTATION`. Record
exact discrepancies and unapplied integration proposals. Do not modify P6/P7
and do not promote P2 mock contracts.

### §16–§18 Execution, deliverables, publication

Run the corrected CP01 tests, full P5 lane collection + execution, focused
existing A6/F02/F03/contract tests, causal campaigns, manifest/scope
validators; preserve commands, inventories, JUnit, exit codes, runtime,
failures; no silent exclusions/skip/xfail; do not add historical CP01 counts
to current run counts.

Deliverables live in the P5 docs packet (`docs/M3/parallel/P5-storage-auth/`)
with new evidence under `evidence/CP02/` (CP01 preserved). No production DB,
credentials, venvs or keys.

Publication: verify refs, expected-old, ancestry, changed-path allowlist, no
shared-path changes, manifest hashes/sizes, evidence hygiene; guarded non-force
fast-forward only; authenticated readback of both refs; prove executable
subtree identity between the tested subject and later docs-only commits;
manifest must not contain its own final commit SHA.

## Standing prohibitions (still binding)

- Write fence: only `docs/M3/parallel/P5-storage-auth/**`,
  `scripts/parallel/p5_storage_auth/**`, `tests/parallel/p5_storage_auth/**`
  under ACTIVE_ROOT. All other paths are read-only. No global pytest config
  changes.
- No force push, no history rewrite, no merge, no new Arena session, no
  competing writer.
- Never invent production authentication: no password issuance/hashing, JWT
  or session protocol, refresh-token mechanism, credential lifetime or
  production role policy. No production role is approved.
- Never commit mutated shared source. Mutants only on disposable `/tmp` copies.
- Never mark a full P5 control PASS from partial/synthetic evidence.
- Do not alter F02 lease epoch or solve F04 ACTIVE recovery in P5.
- Do not reopen unrelated A5/A6 or modify P6/P7.

## Stop boundary

CP02 ends at `P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE`. The next checkpoint
is `P5_CP03_STORAGE_AND_MIGRATIONS`; it is not started here.
