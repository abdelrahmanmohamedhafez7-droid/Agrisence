# WP-12 — M5 — Release/deployment readiness (Gate SW boundary, staging, handoff)

Status: PLANNED (future work package; design/test plan only) · Lane: A4 (preparation) · Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (`parallel/integration-preparation`).

> This is a downstream work package prepared by the A4 integration lane. It performs NO executable production change (NO_DOWNSTREAM_IMPLEMENTATION). Execution happens only at its named gate with owner/coordinator authorization. Contract status vocabulary: `IMPLEMENTED_AT_R12` / `REFERENCE_OFFLINE_ONLY` / `PLANNED` / `BLOCKED` / `FIXTURE_ONLY` (implementation vs evidence status always kept separate).

## 1. Purpose and scope

M5 prepares the downstream stage named by V4 and the A4 handoff §A4-05 table. Scope of THIS package: an exact, source-grounded crosswalk (current assets, prerequisites, open decisions, candidate data/contracts, test obligations, DoD) so the future stage executes without re-discovery or re-design. Handoff-doc §A4-05 table text transcribed at A4-05 execution time (the uploaded handoff document lives outside the repository); quotations below are the lane's recorded copy.

## 2. Source paths and symbols to reuse — source paths and symbols to reuse

All paths are relative to the backend root at the frozen baseline; hashes computed at build time (a missing citation fails the build):

| Path | Role | sha256 @ baseline | Bytes |
|---|---|---|---|
| `requirements.txt` | dependency lock baseline for reproducible install | `4100b8953853e2616efa4c5ef7a8f4b17a7889a204cbdaa6ef5d282135dcc32e` | 363 |
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | V4 §8.2 M5 table (5.01–5.05) + Gate SW/FULL definitions | `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d` | 71112 |
| `docs/M3/parallel/A4/interface-inventory.json` | A4-01 inventory (release-surface truth per route) | `03ec75b7f36b209c06dc2a7d212415ec50374f52d0e8c1a63d47130c40a44f69` | 217518 |
| `docs/M3/parallel/A4/gui-prototype/README.md` | A4-04 GUI limits (fixture-only; framework approval pending) | `33873716777011f80c02e55360ac2350b0518dc6770d18db2342630df969c6fd` | 7730 |
| `api/app.py` | runtime entrypoint whose startup/clean-install must be proven | `aae28c6dd1b0b028f24971cb5832bde28fd6c13b9c7b722c297eb4ad72686ce2` | 120591 |

## 3. Current code/assets at the R12 baseline

R12 software state: the backend runs from the frozen baseline with accepted contracts and disabled actuation. No release packaging, clean-install proof, staging deployment, backup/restore drill, or runbook exists in-lane. M5 is PLANNED (A4-01: 'M5 release/deployment readiness' PLANNED, source V4 §8.2).

## 4. Accepted predecessors and evidence

Named prerequisite (handoff): 'all corresponding prior gates' — G01–G06 and the S/B/F chain accepted, Gate SW criteria defined in V4.

## 5. Prerequisites and execution gate

Execution gate: V4 §8.2 software portion (5.01 reproducible clean install + artifact hashes + full tests; 5.02 approved deployment + auth/TLS/ACL + secrets/provisioning + backup/restore + worker monitoring; 5.03 J1–J6 + simulated IoT + faults + replacement/rollback + GUI/REST contract tests; 5.04 runbook/evidence matrix; 5.05 exact candidate manifest + independent review + owner readiness decision). Gate FULL stays physical and separate.

## 6. Boundaries and prohibitions

No deployment, no secrets handling, no infrastructure changes in A4. No release/merge/tag declaration by any lane (owner-only). Physical Gate FULL items stay unclaimed. A3 runtime drafts are handed to the coordinator, never changed by A4.

## 7. Open decisions (owner/coordinator)

Owner decisions outstanding (handoff): clean runtime environment; branch/merge policy; final DB engine/hosting (ties G01); retention/provider (ties G04); client/framework source (ties M4-B).

## 8. Candidate data and contract changes (proposals only)

Candidate (proposal only): the M5 evidence matrix + staging/handoff checklist (shared with G06 row) mapping 5.01–5.05 software rows to executable proof, with Gate SW/FULL separation and the exact integration-candidate manifest format (5.05).

## 9. Test obligations

Handoff G06/M5 'Outputs now' (transcribed): release evidence matrix, Gate SW/FULL separation, staging/handoff checklist. Concretely: clean-install drill on an isolated host; pip-check + artifact hash freeze; full-suite execution records (commands, versions, counts, durations, exit codes, DB isolation per handoff §verification); backup/restore drill; worker restart/monitoring proof; runbook completeness review; 5.05 manifest + independent review packet.

## 10. Evidence and definition of done

DoD: every 5.0x software row has executable evidence or an explicit pending mark; Gate SW never conflated with Gate FULL; owner readiness decision recorded; no pre-freeze package claimed production-ready (handoff rule).

## 11. Dependencies on other lanes/workstreams

All prior WPs feed M5; A3 runtime drafts hand off via coordinator; external teams' evidence stays pending-marked; central integration owns final manifest; owner owns release.

## 12. Risks and failure modes

Environment drift between lanes (mitigation: clean-host re-run on final combined release); hidden skip/warning concealment (mitigation: full-suite disclosure rules); release/merge overreach (mitigation: owner-only declaration); secret exposure (mitigation: no-secrets criterion + scanning).

## 13. Distinctions from similarly named or related work

M5 software portion != Gate FULL (physical integration, M4-C); M5 != G06 (G06 is the journey acceptance gate; M5 is release readiness that consumes it); M5 != A3 runtime drafts (handed off, not executed here).

## 14. Status vocabulary and non-commitment

Package status: PLANNED. Evidence status of THIS document: source-grounded crosswalk at `d57dfd05`; no execution evidence exists or is claimed. Preparation artifacts (A4-01 inventory, A4-02/A4-03 packages, A4-04 GUI fixtures) are REFERENCE_OFFLINE_ONLY / FIXTURE_ONLY inputs, never acceptance evidence for this package. Nothing here commits any lane, gate, owner or timeline; the central coordinator and owner decide execution. PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.
