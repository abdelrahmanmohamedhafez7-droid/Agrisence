# A6-CP01 — Isolated Storage, Authentication and Migration Engineering Preparation

Checkpoint: **A6-CP01-R1** · Lane: **A6** · Status: **R1_CORRECTED / INDEPENDENT_REVIEW_PENDING**

## Purpose and boundary

This package is a bounded, source-derived preparation checkpoint for future
**M3-G01**. It does **not** implement production G01, production authentication,
a production schema migration, a database-engine change, or deployment. Every
production change described here is **PROPOSED**. Standalone probes are
`ISOLATED_AUTHORIZATION_FEASIBILITY` / storage feasibility only; they are not
`PRODUCTION_AUTHENTICATION_ACCEPTANCE` or
`PRODUCTION_G01_SECURITY_CERTIFICATION`.

## Authoritative identity

| Item | Value |
|---|---|
| Repository | `abdelrahmanmohamedhafez7-droid/Agrisence` |
| Common immutable baseline | `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` |
| Baseline tree | `cf71d1ce232ab7dec89c947be0c9bf8dddb3f1d6` |
| Approved execution/publication branch | `arena/797cdd6a-agrisence` |
| Immutable reference branch | `parallel/a6-storage-auth` (must remain at baseline) |
| Exclusive write scope | `docs/M3/parallel/A6/**` under the active backend root |
| Branch mapping | `A6_BRANCH_MAPPING=APPROVED` |

## Layout

- `SOURCE_GAP_LEDGER.md` — Deliverable A, finite source-derived gap inventory.
- `G01_DECISION_PACKET.md` — Deliverable E, unresolved owner/Central decisions.
- `G01_PROPOSED_DELTA.md` — Deliverable D, proposed future production delta.
- `G01_IMPLEMENTATION_PLAN.md` — dependency-ordered future plan + transferability.
- `SOURCE_REFERENCE_MANIFEST.json` — exact paths, blob identities, A4 references.
- `feasibility/` — isolated standard-library probes, tests and runner.
- `evidence/cp01/` — preserved historical CP01 candidate and execution
  evidence. Historical CP01 had 15 authorization tests, 24 storage tests,
  and 6 isolation/ownership tests (45 total). The earlier narrative count of
  14 authorization tests was inaccurate; historical raw evidence is not
  rewritten.
- `evidence/cp01-r1/` — R1 correction crosswalk, pre-correction
  observations, candidate identity, complete connection attestations,
  accounting, entry/post gate controls, test results, limitations and
  checksum manifest.
- `COORDINATION_PACKET.txt` — final coordination packet.

## Reproduce the isolated checks

The runner requires an isolated, no-site, no-bytecode interpreter and a clean
committed candidate:

```bash
cd <backend-root>/docs/M3/parallel/A6
python3 -I -S -B feasibility/run_checks.py \
  --repo-root <repository-root> \
  --evidence-dir <private-evidence-dir> \
  --expected-head <candidate-sha> \
  --expected-tree <candidate-tree> \
  --expected-start-head <candidate-sha> \
  --r1-start-head 1aefcfe501144747d8398ad5823c914509f907f8
```

The evidence directory must be an empty, canonical, A6-owned 0700 destination
outside the repository; it is validated before creation. The runner verifies
origin, branch, candidate identity, baseline ancestry, the R1 start ancestry,
immutable reference branch, frozen A1–A4 branches, protected Git objects,
complete baseline and R1 path ownership, forbidden environment variables,
protected default database/sidecar absence before and after execution,
private-root containment, actual `PRAGMA database_list` identity, foreign-key
enforcement, complete connection accounting, and a clean post-state. It
executes the complete selected suite (99 tests at R1) and exits nonzero on
any failed, errored, skipped, or unexpected test, on missing attestations,
on evidence-writing failure, and on any mandatory post-gate failure.

## Source-derived legacy fixtures (not invented schemas)

`feasibility/fixtures/legacy_schema.json` was generated once at authoring time
from pinned Git blobs:

- `iot/f02_schema.py` (blob `6cc8bef382b91b583f295f1449488cb0dea3a45c`):
  22 tables, 9 indexes, 75 triggers.
- `services/persistence.py` (blob `6a9f28a4e0e271f7b23f8604fba401d20a4b490b`):
  literal `CREATE` statements extracted with Python `ast` (no execution).

The runtime test process does not import the production application or
`services.persistence`. It builds nonempty synthetic state from those exact
DDL structures and compares complete ordered logical records before/after
proposed isolated migration plans.

## What the probes establish

- Historical preservation, FK/unique/scope/delete constraints, transaction
  rollback, deterministic pre-commit process interruption, idempotence,
  inconsistent-partial-state rejection, online backup/restore into a different
  private path, bounded concurrency, and re-evaluation of revoked/stale state.
- Authorization feasibility with real positive controls and causal negative
  controls (cross-tenant, IDOR, scope substitution, wrong device ownership,
  membership/device/grant revocation, role change, stale permissions,
  unauthenticated principal, invalid relationships, client-claim denial,
  Window A/B isolation, wrong-purpose grants, and unsupported operations).
- R1 causal corrections: fail-closed protected-state entry gate, validated
  private evidence destinations before creation, a complete attested
  synthetic SQLite connection boundary with independent open-event
  accounting, mandatory post-execution gate, tenant-consistent composite
  ownership, non-vacuous two-tenant protected data and IDOR controls, and
  complete shadow-schema/marker validation before idempotence.

## What remains unproven

Production migration compatibility with real owner data, final engine choice,
deployment topology, auth/session strategy, transport principal propagation,
retention/deletion policy, backup RPO/RTO, production coordinator integration,
Flutter/embedded integration, F05 acceptance, and physical actuation. See the
decision packet and implementation plan.

## Runtime note

Authoritative runtime identities are recorded in `evidence/cp01/`. The
reference accepted production runtime (CPython 3.12.12 / SQLite 3.50.4) is not
claimed unless verified by the recorded evidence. Probe transferability is
bounded accordingly.
