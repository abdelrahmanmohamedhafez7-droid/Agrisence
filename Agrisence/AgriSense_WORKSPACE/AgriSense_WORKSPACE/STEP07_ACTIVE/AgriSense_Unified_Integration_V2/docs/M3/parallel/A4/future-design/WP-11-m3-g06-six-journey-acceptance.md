# WP-11 — M3-G06 — Six-journey integrated acceptance (J1–J6)

Status: PLANNED (future work package; design/test plan only) · Lane: A4 (preparation) · Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (`parallel/integration-preparation`).

> This is a downstream work package prepared by the A4 integration lane. It performs NO executable production change (NO_DOWNSTREAM_IMPLEMENTATION). Execution happens only at its named gate with owner/coordinator authorization. Contract status vocabulary: `IMPLEMENTED_AT_R12` / `REFERENCE_OFFLINE_ONLY` / `PLANNED` / `BLOCKED` / `FIXTURE_ONLY` (implementation vs evidence status always kept separate).

## 1. Purpose and scope

M3-G06 prepares the downstream stage named by V4 and the A4 handoff §A4-05 table. Scope of THIS package: an exact, source-grounded crosswalk (current assets, prerequisites, open decisions, candidate data/contracts, test obligations, DoD) so the future stage executes without re-discovery or re-design. Handoff-doc §A4-05 table text transcribed at A4-05 execution time (the uploaded handoff document lives outside the repository); quotations below are the lane's recorded copy.

## 2. Source paths and symbols to reuse — source paths and symbols to reuse

All paths are relative to the backend root at the frozen baseline; hashes computed at build time (a missing citation fails the build):

| Path | Role | sha256 @ baseline | Bytes |
|---|---|---|---|
| `config/workflow_graph.json` | accepted workflow graph driving J1–J6 | `1ff2c55ce6beb966ebb9bf534066628e8c582ef8c1b69b3b43f03ed42512c49e` | 2301 |
| `api/unified_workflow.py` | workflow evaluate/monitor handlers (J1–J6 execution path) | `d23808a6b93e9cffe177cae64c07668d3745e82e31de7592cca7e81ffed0029b` | 85838 |
| `docs/M3/parallel/A4/packages/flutter/journey-map.json` | A4-02 journey map (environment×scenario literals) | `73a986e2253b47f037ce6b7d341876a8a0eac5cfd603023e041606d812c843eb` | 1203 |
| `docs/M3/parallel/A4/interface-inventory.json` | A4-01 route inventory (status per route) | `50c997ca5441a8ba3d63c722b85c29c828113c4ff69d531b702fc03ed76a0827` | 216641 |
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | V4 §6.7 G06 row + Gate SW definition (§ Gate SW) | `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d` | 71112 |

## 3. Current code/assets at the R12 baseline

R12 executes all six journeys through request-triggered workflow routes (A4-01: workflow evaluate/monitor IMPLEMENTED_AT_R12; A4-02 fixtures cover J1–J6 positive + negatives; A4-04 GUI ships J1–J6 scenario presets). What does NOT exist: the integrated G06 acceptance run across the combined candidate (persistence, automation, camera jobs, alerts, GUI, external API contract) — G06 is PLANNED.

## 4. Accepted predecessors and evidence

Named prerequisite (handoff): 'all corresponding prior gates' — S3/S4/S5, B4, F02-C, F03, F04, F05, G01–G05 as applicable. A4-02's 817-check fixture conformance and A4-04's GUI fixture checks are preparation evidence, NOT G06 acceptance.

## 5. Prerequisites and execution gate

Execution gate (handoff): all corresponding prior gates. V4 G06 acceptance: real inference where supported; positive/negative and degraded behavior; auth/scope; offline/restart; end-to-end simulated pump and both windows/camera/alerts; replacement/regression evidence; full suite. Actual Flutter and MCU tests deferred ONLY if sources unavailable and explicitly marked pending.

## 6. Boundaries and prohibitions

No G06 execution in A4. Fixture-only evidence must never be relabeled as integrated acceptance (handoff: no preparation label may conceal later-stage implementation). No claimed external-client interop without actual builds. No physical enablement.

## 7. Open decisions (owner/coordinator)

Coordinator: combined-candidate SHA + environment for the acceptance run; evidence matrix location; owner: Gate SW declaration (separate from Gate FULL).

## 8. Candidate data and contract changes (proposals only)

Candidate (proposal only): the release evidence MATRIX itself — per-journey × per-category (positive/negative/degraded/restart/security) cells, each cell anchored to routes/fixtures/tests, with Gate SW vs Gate FULL separation and a staging/handoff checklist (V4 M5 5.03-5.05).

## 9. Test obligations

Handoff G06/M5 'Outputs now' (transcribed): six-journey combined positive/negative/degraded/restart/security and release evidence matrix, Gate SW/FULL separation, staging/handoff checklist. Concretely: J1–J6 × {positive, negative, degraded, restart, security} matrix; A4-02 negative families (scope conflict, stale buffer, invalid boolean, auth denial, internal failure not disguised) reused as acceptance inputs; full-suite execution on the combined SHA with no skip/xfail-to-pass.

## 10. Evidence and definition of done

DoD: matrix complete with per-cell evidence (SHA, command, counts, exit codes); Gate SW declared only when the V4 Gate SW definition is fully met; pending external-client items explicitly marked; no preparation-label laundering.

## 11. Dependencies on other lanes/workstreams

Every prior WP is an input; A1/A2/A3 accepted outputs compose here; external Flutter/ESP32 teams' actual builds stay pending-marked until sources exist; central integration + owner own the acceptance declaration.

## 12. Risks and failure modes

Premature Gate SW claims (mitigation: definition-anchored checklist); degraded-branch erasure regressions (mitigation: per-journey optional-branch tests); fixture/integrated evidence confusion (mitigation: explicit evidence-class columns).

## 13. Distinctions from similarly named or related work

G06 != A4-02/A4-04 fixture conformance (preparation, offline); G06 != F05 (IoT-stack gate); G06 != M5 (release readiness) though the matrices abut; G06 != Gate FULL (physical integration stays separate per V4).

## 14. Status vocabulary and non-commitment

Package status: PLANNED. Evidence status of THIS document: source-grounded crosswalk at `d57dfd05`; no execution evidence exists or is claimed. Preparation artifacts (A4-01 inventory, A4-02/A4-03 packages, A4-04 GUI fixtures) are REFERENCE_OFFLINE_ONLY / FIXTURE_ONLY inputs, never acceptance evidence for this package. Nothing here commits any lane, gate, owner or timeline; the central coordinator and owner decide execution. PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.
