# WP-06 — M3-G01 — Users/roles/membership, tenant auth & authorization

Status: PLANNED (future work package; design/test plan only) · Lane: A4 (preparation) · Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (`parallel/integration-preparation`).

> This is a downstream work package prepared by the A4 integration lane. It performs NO executable production change (NO_DOWNSTREAM_IMPLEMENTATION). Execution happens only at its named gate with owner/coordinator authorization. Contract status vocabulary: `IMPLEMENTED_AT_R12` / `REFERENCE_OFFLINE_ONLY` / `PLANNED` / `BLOCKED` / `FIXTURE_ONLY` (implementation vs evidence status always kept separate).

## 1. Purpose and scope

M3-G01 prepares the downstream stage named by V4 and the A4 handoff §A4-05 table. Scope of THIS package: an exact, source-grounded crosswalk (current assets, prerequisites, open decisions, candidate data/contracts, test obligations, DoD) so the future stage executes without re-discovery or re-design. Handoff-doc §A4-05 table text transcribed at A4-05 execution time (the uploaded handoff document lives outside the repository); quotations below are the lane's recorded copy.

## 2. Source paths and symbols to reuse — source paths and symbols to reuse

All paths are relative to the backend root at the frozen baseline; hashes computed at build time (a missing citation fails the build):

| Path | Role | sha256 @ baseline | Bytes |
|---|---|---|---|
| `api/app.py` | R12 posture: no user/tenant auth; trusted-adapter HMAC token is the only trusted boundary (fail-closed 403) | `aae28c6dd1b0b028f24971cb5832bde28fd6c13b9c7b722c297eb4ad72686ce2` | 120591 |
| `iot/f02_schema.py` | tenant_id/farm_key/plot_key scope columns (scope partitioning precedent, NOT auth) | `527def199f1aa4b752b7955be7fe8842f213b80b3e322f847a70320047ef97c3` | 28547 |
| `docs/M3/parallel/A4/packages/flutter/auth-tenant-limitations.md` | A4-02 recorded limitation: farm/plot are scope keys, not auth; G01 BLOCKED table | `f8807beda9afdbb7f4960920a6cf9d78062e4fa6d1798d3fbc1135c1de48b151` | 4288 |
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | V4 §6.7 G01 row (scope + acceptance criteria) | `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d` | 71112 |
| `iot/f02_managed_database.py` | existing storage ownership/entities to expand (handoff G01 'Outputs now') | `fc2a639362a6f11c30588dbc0bb4cbdd5556aa1aaa8753252aa06ff5936f8d1f` | 10999 |

## 3. Current code/assets at the R12 baseline

R12 has NO users/roles/membership/tenant authentication. farm/plot are scope partition keys, not authentication (A4-02 auth-tenant-limitations). The trusted-adapter token (api/app.py HMAC, fail-closed) is the only trusted boundary. A4-01 records M3-G01 as PLANNED and production user/tenant auth as BLOCKED.

## 4. Accepted predecessors and evidence

Accepted dependencies: B-layer storage primitives (iot/f02_*), F01 identity semantics. Design approval by owner/coordinator is the named gate condition.

## 5. Prerequisites and execution gate

Execution gate (handoff): 'accepted dependencies and design approval'. V4 G01 acceptance: nonempty migration, FK/unique/index/transaction constraints, tenant isolation incl. IDOR and revoked access, restore and downgrade protections, one state authority, no secrets. SQLite local simulation policy; NO unapproved PostgreSQL migration.

## 6. Boundaries and prohibitions

No engine chosen without owner (handoff G01 row). No auth implementation in A4. Do not infer deployment authentication from local request schemas (A4-01 rule). No secrets in repo. Do not treat R12's scope keys as an authorization model.

## 7. Open decisions (owner/coordinator)

Owner decisions outstanding (handoff): final DB engine/hosting; branch/merge policy for the auth work; client/framework source (login UI ownership sits with the external Flutter team per V4 M4-B02).

## 8. Candidate data and contract changes (proposals only)

Candidate (proposal only): reviewed repository/storage layer expansion — users/roles/membership entities, farms/plots/crop sessions, device ownership, histories, migrations, backup/restore with downgrade protection. Migration/backup/restore design ALTERNATIVES must be presented for owner decision (handoff), not pre-chosen.

## 9. Test obligations

Handoff G01 'Outputs now' (transcribed): existing storage ownership and entities, tenant auth/IDOR, migration/backup/restore design alternatives and decisions. Concretely: IDOR test matrix (cross-tenant read/write attempts), revoked-access tests, restore+downgrade drills, migration nonempty-run tests, constraint violation tests, single-state-authority proof, secret-scanning of the design.

## 10. Evidence and definition of done

DoD: design alternatives documented with owner decision recorded; every s9 test specified; tenant isolation provable; no engine migration without explicit owner approval; evidence on integration candidate SHA.

## 11. Dependencies on other lanes/workstreams

A1 lane owns shared versioned safety contract implementation — G01 auth must compose with, not bypass, it. External Flutter team owns login UI (M4-B02). Central integration sequences G01 after dependencies.

## 12. Risks and failure modes

Premature engine commitment (mitigation: alternatives-only design); IDOR regressions (mitigation: cross-tenant test matrix); secret leakage (mitigation: no-secrets acceptance criterion); scope/auth confusion (mitigation: A4-02 limitations doc as the recorded truth).

## 13. Distinctions from similarly named or related work

IMPORTANT — future M3-G01 (V4 §6.7 tenant authentication gate) is DISTINCT from any 'G01' label inside A1 lane's S3 acceptance records: those are A1-internal work-item numbers in a different lane's progress docs and carry no M3-gate meaning. A4 consumes no A1 moving head and makes no claim about A1's internal numbering. Also distinct: R12 farm/plot scope keys (partitioning, not auth) and the trusted-adapter token (device-boundary HMAC, not user auth).

## 14. Status vocabulary and non-commitment

Package status: PLANNED. Evidence status of THIS document: source-grounded crosswalk at `d57dfd05`; no execution evidence exists or is claimed. Preparation artifacts (A4-01 inventory, A4-02/A4-03 packages, A4-04 GUI fixtures) are REFERENCE_OFFLINE_ONLY / FIXTURE_ONLY inputs, never acceptance evidence for this package. Nothing here commits any lane, gate, owner or timeline; the central coordinator and owner decide execution. PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.
