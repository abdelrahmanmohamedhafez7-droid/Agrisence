# WP-10 — M3-G05 — Component lifecycle hardening (MOD-01..12 executable acceptance)

Status: PLANNED (future work package; design/test plan only) · Lane: A4 (preparation) · Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (`parallel/integration-preparation`).

> This is a downstream work package prepared by the A4 integration lane. It performs NO executable production change (NO_DOWNSTREAM_IMPLEMENTATION). Execution happens only at its named gate with owner/coordinator authorization. Contract status vocabulary: `IMPLEMENTED_AT_R12` / `REFERENCE_OFFLINE_ONLY` / `PLANNED` / `BLOCKED` / `FIXTURE_ONLY` (implementation vs evidence status always kept separate).

## 1. Purpose and scope

M3-G05 prepares the downstream stage named by V4 and the A4 handoff §A4-05 table. Scope of THIS package: an exact, source-grounded crosswalk (current assets, prerequisites, open decisions, candidate data/contracts, test obligations, DoD) so the future stage executes without re-discovery or re-design. Handoff-doc §A4-05 table text transcribed at A4-05 execution time (the uploaded handoff document lives outside the repository); quotations below are the lane's recorded copy.

## 2. Source paths and symbols to reuse — source paths and symbols to reuse

All paths are relative to the backend root at the frozen baseline; hashes computed at build time (a missing citation fails the build):

| Path | Role | sha256 @ baseline | Bytes |
|---|---|---|---|
| `component_registry.json` | existing protected component registry (digest-verified loading) | `d40a6374339a20d452b8b0ebff5b67281cf912221f111a19dbeeda02e9cab894` | 3289 |
| `agrisense/registry.py` | existing registry code (lifecycle locations to reuse) | `029d485ecf62c5adbb0cfc60ee27be36c07f2c99038bdeb4e66cff496fb67af4` | 3659 |
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | V4 §4.2 MOD-01..12 table + §6.7 G05 row | `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d` | 71112 |
| `docs/M3/M3_F_F02_B3_1_BOUNDED_OWNER_ACCEPTANCE.md` | B3.1 replacement evidence precedent ('not yet G05 full system replacement acceptance') | `31637e5ea57b14de40b990427af021a7765ee1149af60d55384b034982bedb87` | 1686 |
| `config/workflow_graph.json` | graph as a lifecycle-managed component (no mutation) | `1ff2c55ce6beb966ebb9bf534066628e8c582ef8c1b69b3b43f03ed42512c49e` | 2301 |

## 3. Current code/assets at the R12 baseline

R12 already enforces: protected original components + digest-verified loading; registry inspection routes (A4-01: /api/v1/components, models/registry, crops CRUD, reload IMPLEMENTED_AT_R12). B3.1 has bounded synthetic replacement evidence (V4 §4.2 note: fixture revision/profile substitution proven, 'not yet G05 full system replacement acceptance or physical commissioning'). Full MOD-01–12 executable acceptance is G05 PLANNED.

## 4. Accepted predecessors and evidence

Named prerequisite (handoff gate): 'actual component/graph/profile/adapter integration' — S5 consolidated compatibility acceptance plus the eleven compatibility families/FC01–FC05, RT01–RT02 work (V4 critical path).

## 5. Prerequisites and execution gate

Execution gate (handoff): after actual component/graph/profile/adapter integration. V4 G05 acceptance: MOD-01–12 executable evidence; replace and rollback actual version; independent optional removal; incompatible/cyclic changes rejected; audit/history intact; no physical operation; no new architecture or unreviewed code upload.

## 6. Boundaries and prohibitions

No new registry/controller/schema authority (handoff: no duplicate registry, controller, workflow engine, schema authority or shadow API). No untrusted code upload or activation (A4-04 GUI mirrors this). Compatible replacement must preserve the existing client envelope; incompatible dimensions/signatures/labels/safety semantics require reviewed version/adapter and no silent downgrade.

## 7. Open decisions (owner/coordinator)

Coordinator: acceptance sequencing vs G06; which candidate replacements get executed first; owner: any protected-component change remains forbidden in lane work.

## 8. Candidate data and contract changes (proposals only)

Candidate (proposal only): an executable acceptance PLAN mapping MOD-01..12 onto actual existing lifecycle locations (registry.py, component_registry.json, profiles, adapters), with safe add/replace/disable/remove/rollback procedures, rejection tests (incompatible/cyclic/digest/scope), history/snapshot preservation, and stable integration snapshots before/after compatible replacement (MOD-12).

## 9. Test obligations

Handoff G05 'Outputs now' (transcribed): executable acceptance plan for MOD-01–12, actual existing lifecycle locations, safe add/replace/disable/remove/rollback, incompatible/cyclic/digest/scope rejection, history/snapshot. Concretely: wrong-digest/feature/class/shape/runtime rejection (MOD-01); active version+history unchanged on failure; cyclic-dependency rejection; scope/permission violations rejected; snapshot equality across compatible replacement (MOD-12); audit/history intact after rollback.

## 10. Evidence and definition of done

DoD: all twelve MOD rows mapped to executable cases at named code locations; rejection paths proven; no cascading changes to unrelated modules/clients (MOD discipline); no protected scientific hash drift; evidence on integration SHA.

## 11. Dependencies on other lanes/workstreams

A1: shared versioned safety contract participates as a lifecycle-managed component; A2: disease models are replaceable candidates; S5 acceptance is the integration precondition; external clients must not need changes for compatible replacements.

## 12. Risks and failure modes

Silent downgrade smuggling (mitigation: envelope-preservation tests); cyclic dependency activation (mitigation: preflight rejection tests); history loss on rollback (mitigation: audit-integrity checks); registry drift (mitigation: digest-verified loading unchanged).

## 13. Distinctions from similarly named or related work

G05 != B3.1 bounded synthetic replacement evidence (precedent, not the full gate); G05 != GUI registry view (A4-04 preview-only); G05 != M4-C physical commissioning (no physical operation in G05).

## 14. Status vocabulary and non-commitment

Package status: PLANNED. Evidence status of THIS document: source-grounded crosswalk at `d57dfd05`; no execution evidence exists or is claimed. Preparation artifacts (A4-01 inventory, A4-02/A4-03 packages, A4-04 GUI fixtures) are REFERENCE_OFFLINE_ONLY / FIXTURE_ONLY inputs, never acceptance evidence for this package. Nothing here commits any lane, gate, owner or timeline; the central coordinator and owner decide execution. PHYSICAL_ACTUATION=NOT_AUTHORIZED; MERGE=NOT_AUTHORIZED.
