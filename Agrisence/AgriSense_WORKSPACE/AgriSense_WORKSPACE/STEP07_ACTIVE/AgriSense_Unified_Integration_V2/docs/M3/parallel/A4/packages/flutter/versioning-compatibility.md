# A4 Flutter Package — Versioning & Compatibility Guidance

Baseline: R12 `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`. This package is a **pre-freeze draft**:
final contracts are frozen only by Central Integration after lane acceptance (S3/S4/S5 + A2/A3/A4
review). Target accepted versions, not moving development heads.

## 1. Version identities actually present at R12

| Surface | Version identity | Source |
|---|---|---|
| Canonical backend | FastAPI `version="1.2.4"`, title "AgriSense AI API" | `api/app.py:57-66` |
| Unified workflow | `workflow_version: "unified_v1"`; `canonical_core: "team_v1.2.4"` | `api/app.py:2690-2702` |
| Disease subsystem | `disease_source: "v1.5"`; standalone app FastAPI `version="1.0.0"` | `api/app.py:2693`, `agrisense/api.py:21-22` |
| Rules authority | `rules_1_to_4_authority: "team_core"`; legacy standalone rules 1–4 archived compatibility only | `api/app.py:2694, 2717` |
| Climate rule/model sets | R1 `team_v1_2_4`, R2 `rule2_comprehensive_v3` (rollback v2), R3/R4 `team_v1_2_4` (registry-pinned) | `docs/M3/M3_F_F02_B_PROGRESS.md`, registries |
| Legacy IoT telemetry envelope | `TELEMETRY_SCHEMA_VERSION="1.0"` (in-process, illustrative) | `iot/contracts.py:14` |
| F01 device message contracts | v1 (legacy default), v2 (explicit), v3 (explicit isolated reference) | `contracts/f01/v{1,2,3}/message.schema.json` |
| F01 REST projection mocks | `1.0.0-draft` / `2.0.0-draft` — **proposed, not live** | `contracts/f01/rest/v*/openapi.json` |
| Workflow graph | `schema_version: "1.0"` | `config/workflow_graph.json` |

## 2. Compatibility rules for clients

1. **No silent downgrade.** Any version negotiation must be explicit (F01 discipline: v1 legacy
   default only where applicable, v2/v3 explicitly selected). REST version skew is reported, not absorbed.
2. **Compatible additions** keep the existing envelope (`status`, `scope`, `executed_components`,
   `skipped_components`, block-level `status/reason`); clients must tolerate unknown additional fields
   (responses are handler-constructed dicts today — no response schemas are frozen yet).
3. **Breaking changes** (renamed/removed fields, changed semantics, new error meanings) require a new
   reviewed version/adapter and owner approval — never a client-side heuristic.
4. **Historical results keep their provenance**: version/identity of the model/rule/profile that
   produced a result must be rendered from the response, never recomputed with current versions.
5. **Unsupported crop/model** responses are explicit (422/503/degraded blocks); clients must not
   substitute another crop's model or cache a success from a different crop.
6. `REFERENCE_OFFLINE_ONLY` assets (F01 REST mocks v1/v2 drafts) must not be treated as live
   endpoints or as frozen production contracts.

## 3. Migration notes for the external Flutter team

- Build against the **canonical** mounted routes only (`endpoints/flutter-endpoint-inventory.json`);
  do not call standalone-only disease routes (`/api/v1/rules/{rule_number}/evaluate` legacy 1–4,
  `/api/v1/simulation/evaluate`, standalone `/api/v1/components`) — they are not part of the unified
  backend surface and may change or be removed without notice.
- Scope fields: send `farm`/`plot` only as conscious absence (omit or `null`); never send blank
  strings; never rely on scope for security.
- Booleans: send literal `true` for `simulation`/`simulation_confirmed`; never `"true"`/`1`.
- Timestamps: timezone-aware ISO-8601 everywhere (`+00:00` or offset); naive datetimes are rejected.
- Numbers: JSON numbers only (no numeric strings); integers where the schema says integer
  (`expected_version`, `month`).
- When Central Integration freezes the accepted contracts (post S3–S5 + lane merges), regenerate
  fixtures/OpenAPI **from the accepted source only** and re-run this package's conformance checks;
  a pre-freeze package is not production-ready.

## 4. Change control for this package

- This package is regenerated only by lane-local tools under `../../conformance/tools/` against a
  verified baseline SHA; `PACKAGE_MANIFEST.json` carries per-artifact SHA-256.
- Any shared-contract change needed by Flutter clients is recorded in `../../shared-change-requests.md`
  (proposal only — A4 never implements shared changes).
- Package version bumps: `0.1.0-a4.draft.N` within A4; a released version number is assigned by
  Central Integration at the accepted freeze.
