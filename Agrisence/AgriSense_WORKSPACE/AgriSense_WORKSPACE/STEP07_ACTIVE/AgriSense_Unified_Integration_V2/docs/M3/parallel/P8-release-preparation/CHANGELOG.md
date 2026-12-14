# CP01 changelog

## P8_CP01_SOURCE_AND_CONTRACT_INVENTORY

- Bound the generated Arena execution branch to the exact P8 initial base and recorded actual protected-ref observations.
- Inventoried immutable active-backend source files, requirement pins, F01/F02/F03 contracts, and pinned P1–P4 handoff evidence; separately recorded current P5 advancement and P6/P7 state.
- Added five M5 requirement rows, interface seams, path boundaries, runtime limitations, and explicit integration blockers.
- Added a read-only immutable inventory verifier plus 21 stdlib unit/negative-control tests using disposable Git fixtures.
- No production/backend/contract source changes; no native recovery, package installation, broker, service, DB, model inference, central integration, deployment, or actuation.


## Final CP01 candidate reconciliation (2026-12-14 UTC)

- Expanded and reconciled the source catalog to 110 immutable source records, including versioned F01 schema/tests, historical test reports, M2 evidence, and model artifacts; refreshed the five requirement rows and dependency identity index.
- Clarified the route register as static source declarations only (51 api/app.py decorators, two workflow router endpoints, four selected disease routes); no FastAPI import/startup/HTTP request.
- Re-ran final inventory identity validation and the focused 21-test suite after the final source expansion: 21 passed, zero failures/errors/skips.
- Corrected entry cleanliness and path-absence claims to `UNVERIFIED` because the original receipt fields conflict; retained raw observations and caveat.
- Corrected status to unpublished candidate, pending independent review; no formal CP01 acceptance, actual publication/readback, or CP02 authorization.

## P8_CP01_R1 — Directive 02 bounded correction

- Preserved all 33 pre-R1 CP01 candidate paths in a deterministic archive with per-file identities; verified and recovered the seven `.log` files omitted by the transfer (all exact byte/hash matches). Active-root `*.log` ignore rule identified; no ignore rule changed.
- Enforced unique, well-formed test record IDs and test node IDs, including the reproduced different-record-ID duplicate-node mutation.
- Bound validator library calls to explicit trusted expected repository name and numeric ID; production CLI uses fixed authorized P8 repository constants, validates exact M5-01..05 requirement rows, and synthetic fixtures use their own explicit trusted identities.
- Added regression controls for duplicate record/node IDs, malformed/empty node IDs, wrong repository name/ID, missing expected identity, and valid explicitly bound synthetic fixture.
- Immutable local Git-object verification is recorded separately from authenticated remote ownership/readback; CP01 receipt worktree cleanliness remains UNVERIFIED and base-tree namespace absence is separately established from Git tree queries.
- R1 execution evidence, exact test IDs, console/JUnit, causal controls and source verification are isolated under `evidence/P8-CP01-R1/`. Continuation preflight records exact local/remote state and immutable base-tree namespace queries; a concurrent protected arena-ref drift is noted, not modified. Publication remains gated on final audit/commit; CP02 remains unauthorized.


## P8_CP01_R1 actual publication

- Published the coherent 47-file candidate non-force to `refs/heads/arena/21be6054-agrisence`; first commit `e2887e95fa8d837f8c0a62874bb6c46e3652074f`, tree `77358d04697244f796fdf6115431ebc8cd532e2e`, parent `3649cc69e16ecd49d80ca08a0bf806738a1f888f`.
- `git ls-remote`, authenticated GitHub API ref/commit readback, and non-truncated recursive GitHub tree confirmed exact commit/tree and all 47 candidate blobs; 45 manifest-listed blobs matched.
- Official P8 branch remains at the initial base; no protected branch writes. CP01 acceptance is not granted; independent R1 review pending; CP02 remains unauthorized.
