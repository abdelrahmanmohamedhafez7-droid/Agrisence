# M3-E E-PLAN — Checkpoint Crosswalk & Engineering Decision Register

**Checkpoint:** E-PLAN (documentation-only) · **Milestone:** M3-E · **Date:** 2026-11-26 (UTC)
**Base SHA:** `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd` (clean worktree at start)
**Companion documents:** `AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md` (verbatim owner plan, sha256 `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc`), `OWNER_HARDWARE_INVENTORY_V2.json` (proposed intended BOM), `OWNER_HARDWARE_INVENTORY_V1.json` (preserved byte-for-byte, sha256 `41d905d8f81f2011f48cc0db6e40bb39da3c85ffdd409dd60977775b9ca52409`)
**Status:** PROPOSED — pending independent engineering review (ChatGPT) and owner ratification. No implementation, no runtime/flag/migration/test change is authorized by this document.

---

## 1. Purpose

This single companion document provides (a) the E-PLAN architecture review of the master plan V3 against the actual implementation at the base SHA, (b) the old-to-new roadmap crosswalk (original `docs/M3/M3_A_EXECUTION_PLAN.md` and recorded M3-B…M3-E checkpoints → plan V3 checkpoint IDs), and (c) the engineering decision register (plan §9 decisions D1–D10, known baseline issues, and E-PLAN review observations). It does not duplicate any existing registry, acceptance record or evidence manifest; historical records remain authoritative for completed work.

## 2. E-PLAN repository verification (starting state)

| Item | Expected | Observed | Result |
|---|---|---|---|
| Repository | `abdelrahmanmohamedhafez7-droid/Agrisence` | `origin` = that repository | OK |
| Assigned session branch | `arena/39adb68d-agrisence` (isolated M3-E workspace, branched from `arena/m3-e-ventilation-simulation`) | checked out, clean | OK — see finding F-01 |
| Local HEAD at start | `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd` | exact match | OK |
| Remote `arena/m3-e-ventilation-simulation` | `fb77eb64…` | `git ls-remote` exact match; not advanced | OK |
| PR #6 | OPEN / DRAFT / not merged, base `arena/m3-d-irrigation-simulation` @ `29defeb`, head `fb77eb64` | confirmed via `gh pr view 6` | OK |
| Working tree | clean (`git status --porcelain` empty) | clean | OK |
| Historical branches | main `d80f903`, M2 `a7393fb`, M3-A `22df2cd`, M3-B `ce12feb`, M3-C `687912b`, M3-D `29defeb`, notebook `c47f4a9` | all present on remote with exact SHAs from plan §1 | OK |
| Last completed checkpoint | CP03B (Increment 2) | HEAD commit `M3-E CP-03B: public vent simulation HTTP API (Increment 2)`; PR body records CP-01…CP-03B | OK |
| Active backend root | `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/` | exists; `docs/M3/` present with V1 inventory and M3-A…M3-E records | OK |

Milestone history at base SHA: M3-B/C/D owner software acceptances recorded under `docs/M3/`; M3-E CP-01…CP-03B recorded in `docs/M3/M3_E_*.md` and PR #6; evidence directories exist for M3-B/C/D closures. No M3-E evidence directory exists yet in-repo (CP03B evidence lives in PR #6); E-PLAN does not create one beyond this document's validation section.

## 3. Architecture review findings (plan V3 vs. actual implementation)

### 3.1 Verified plan assumptions (all checked at `fb77eb64`)

| # | Plan claim | Evidence | Result |
|---|---|---|---|
| A1 | Named building blocks exist (`model_registry.json`, `agrisense/registry.py`, `agrisense/model_lifecycle.py`, `component_registry.json`, `services/core_component_registry.py`, `config/core_component_registry.json`, `config/workflow_graph.json`, `services/workflow_graph.py`, `models/crop_model_router.py`, `api/app.py`, `api/unified_workflow.py`, `services/persistence.py`, `iot/contracts.py`, `iot/adapters.py`, `services/vent_controller.py`, `services/vent_simulation.py`, `ARCHITECTURE_AND_COMPONENT_REPLACEMENT_GUIDE.md`, `docs/M3/M3_A_EXECUTION_PLAN.md`) | all 19 paths present | CONFIRMED |
| A2 | CP03B exposes initialize/evaluate/create/transition/get-operation/get-state routes | six `POST/GET /api/v1/vent-simulation/*` routes in `api/app.py` (L1457–L1631) | CONFIRMED |
| A3 | `TRUSTED_PRODUCTION_CRITERIA` empty | `rules/nutrition_assessment.py:165` = `frozenset()` | CONFIRMED |
| A4 | Catalog: 18 open-field + 9 greenhouse active crops; wheat/maize archived; climate/disease models tomato+cucumber only | `config/profiles_dynamic_draft.json` (18 active + archived wheat/maize; 9 with greenhouse environment — exact plan lists match); `config/crop_models.json` (tomato, cucumber only) | CONFIRMED |
| A5 | Six canonical plans preserved | `config/workflow_graph.json` has exactly the six `open_field:*` / `greenhouse:*` plans | CONFIRMED |
| A6 | `control_enabled` interlock intact | `rules/rule3_dynamic.py` gates on `control_enabled` default false; `services/vent_contracts.py` enforces literal `false` in the vent policy | CONFIRMED |
| A7 | Trusted per-farm timezone in vent lane | `services/vent_simulation.py::_trusted_farm_timezone` + `AGRISENSE_FARM_LOCATIONS` override (Africa/Cairo) exercised by CP03B boundary tests | CONFIRMED |
| A8 | CP03B evidence claims are qualified, not "green suite" | PR #6: 226 focused; full suite 1518/1/1 **with trusted-timezone test file excluded**; pre-existing failure `test_rule3_cucumber_end_to_end_strict` (also fails at CP-01 baseline `46bf82ed22aaeb9875c3ad792747f8be30b913b4` — corrected per E-PLAN reviewer; the earlier `b290adc` reference was wrong) | CONFIRMED — plan §1 repeats this honestly |
| A9 | M3-F components not yet present (F01–F05 future) | `iot/` = contracts+adapters only; no `services/embedded_comm.py`, `command_ledger.py`, `device_identity.py` | CONFIRMED (expected gap) |
| A10 | No manual override API yet | `services/vent_controller.py` docstring: "Manual override and hazard-dependent fault policy are CP-04"; no override routes in `api/app.py` | CONFIRMED (expected gap) |

### 3.2 Findings — conflicts, missing dependencies, incorrect assumptions

| ID | Severity | Finding | Disposition |
|---|---|---|---|
| F-01 | Process | The Arena session for this checkpoint is bound to the isolated workspace branch `arena/39adb68d-agrisence`, which was created from `arena/m3-e-ventilation-simulation` at exactly `fb77eb64`. Direct push to `arena/m3-e-ventilation-simulation` is not available from this session. Per plan §1 ("if Arena's session is bound to another branch or cannot push, report the restriction; never circumvent it") the E-PLAN commit is pushed to the session branch only; `arena/m3-e-ventilation-simulation` remains untouched at `fb77eb64`. **Restriction reported, not bypassed.** Reviewer/owner decide whether to fast-forward the M3-E branch from this commit. |
| F-02 | Architecture (real gap) | Vent identity is singular end-to-end: `VENT_ID`/`vent_resource_key` in `services/vent_contracts.py`, one row per resource in `vent_simulation_states`, no `window_a`/`window_b` anywhere in `services/` or `api/`. Dual-window work is a genuine additive migration, not a rename. | Matches plan CP03C-B exactly. Constraint applies: legacy single-window confirmation must map to an explicit legacy/unknown second-window state, never duplicated to both windows. |
| F-03 | Roadmap re-sequencing | Original M3-A M3-E DoD requires "manual override precedence works" and "vent decision propagation to the embedded comm layer (M3-F)". V3 moves override to CP04A and propagation to F03, closing CP06 earlier than the original DoD wording. | Not a conflict **if ratified**: both items remain scheduled, just later. Reviewer must confirm CP06 can close M3-E software acceptance with override + propagation open, or re-require them before CP06. **Open — reviewer decision R-1.** |
| F-04 | Dependency (evidence) | CP05 requires "tomato/cucumber real-inference six-sample traces", but `M3-B-RUNTIME-EXCEPTION-001` (OpenCV dependency mismatch in the isolated environment) is still OPEN. | Real-inference capability of the test environment must be confirmed at CP05 entry; if unavailable, CP05 evidence is blocked and escalated — never mocked as real inference, never closed by weakening tests. |
| F-05 | Baseline defect (pre-existing) | `test_rule3_cucumber_end_to_end_strict` fails at base (and at CP-01 baseline); the trusted-timezone file `tests/test_p0_1_trusted_timezone.py` is excluded from the recorded full-suite runs. | CP06 gate correctly requires investigate/close-or-explicit-block. Neither may be skipped, xfailed or tolerance-broadened to manufacture a green suite. |
| F-06 | Shared-file collision risk | CP03C-A/B, CP04A/B and CP05 all touch `services/persistence.py`, `services/vent_*.py` and `api/app.py`; F03/G01 later extend the same persistence layer for the command ledger and repository layer. | Sequential single-branch execution as planned; F01 ADR must land before G01 to avoid two authoritative state stores. No parallel writers to these files on unapproved branches. |
| F-07 | Schema/migration risk | CP03C-B migrates `vent_simulation_states`/`vent_simulation_operations` which were created additive-only in CP-03A; pump/irrigation tables share the same SQLite file. | Plan requires migration proven against a real legacy schema with nonempty history plus rollback plan. Missing today: a reusable legacy-DB fixture — must be created inside the CP03C-B allowlist, not in E-PLAN. If migration cannot be proven: stop and request design decision (plan §5), never reset the database. **Resolved at CP03C-B (`947af76`)**: frozen byte-identical fixtures `tests/fixtures/vent_legacy_v1_moving.sqlite3` / `vent_legacy_v1_awaiting.sqlite3` (manifest + generator recorded in the commit) prove migration, restart, idempotency, historical preservation, blocked/ambiguous operations and rollback on injected failure. |
| F-08 | Hardware/feature gap (confirmed) | BOM vs. model features: MQ-135 ≠ CO2 ppm, BH1750 ≠ Iglob, single BME280 ≠ indoor+outdoor, servo angle ≠ VentLee/Ventwind encoding, no window position feedback. | Correctly recorded as gates D6/A01/C02 in plan §4. Unsupported inputs must surface as explicit unavailable/blocked — never fabricated. Feature-compatibility gate mirrored in `OWNER_HARDWARE_INVENTORY_V2.json`. |
| F-09 | BOM delta V1→V2 | V2 adds quantities (2 floats, 2 servos, 2 buck converters, camera node, indicators, buzzer, passives, enclosure/mount, wiring) and engineering additions not confirmed purchased. V1 implied no quantities and lacked camera/indicator parts. | Not a conflict: V1 preserved byte-for-byte as M3-B record; V2 is additive and explicitly "not commissioned". Reviewer should confirm V2 quantity/role table matches the owner BOM screenshots (plan §11 source). |
| F-10 | Status-flag accuracy (known debt) | `models_loaded` is a single global flag in `api/app.py` (plus `system_orchestrator._models_loaded`) used in health payloads — not model-specific. | Plan §6 already tracks this; fix only as a targeted later checkpoint with tests. E-PLAN changes nothing. |
| F-11 | Assumption checked — no conflict | Plan §2 journey matrix (J1–J6), R1–R5 semantics, six canonical plans, "no Swagger needed for ordinary operation" goal (G02) vs. current state where routes exist but no scheduler/automation workers yet. | Consistent: G02 is correctly future work; nothing in plan assumes it exists today. |
| F-12 | Assumption checked — no conflict | Plan's "existing provisional timing values are not hardware limits" matches the actual provisional simulation deadlines: **acknowledgment 30 s, movement-start 30 s, movement 120 s, result 300 s** (corrected per E-PLAN reviewer; the earlier mislabelled wording in this row was wrong). | Consistent; CP04B/firmware A03 will define real bounds — provisional values must not be quoted as hardware limits. |

No architectural conflict was found that blocks E-PLAN publication. No missing dependency prevents starting E-PLAN itself. Implementation checkpoints must not begin until the reviewer ratifies this plan (plan §5, §10).

## 4. Old-to-new roadmap crosswalk

### 4.1 Milestone level (original `M3_A_EXECUTION_PLAN.md` + recorded history → plan V3)

| Original roadmap item | Status at `fb77eb64` | Plan V3 successor | Disposition |
|---|---|---|---|
| M3-B disease/climate/rules + light | Accepted (conditional); 808 passed/1 skipped/1 warning; runtime exception OPEN | §6 known debt + G05 hardening | Historical record preserved; debt tracked, not reopened |
| M3-C NPK + soil type | Accepted; 965/1/1 | G05/G06 re-verification only | Preserved |
| M3-D irrigation both environments + pump sim | Accepted; 1136/1/1 | F03 (pump through command ledger), G06 | Preserved; pump sim reused |
| M3-E CP-01 foundation/contracts | Accepted (PR #6) | — (already inside M3-E) | Complete |
| M3-E CP-02/CP-02B decision controller | Accepted; 70 tests | — | Complete |
| M3-E CP-03A persistence + lifecycle | Accepted | — | Complete |
| M3-E CP-03B boundary hardening + public HTTP API | Accepted at HEAD (226 focused; full-suite caveat) | — | Complete |
| M3-E remaining: manual override, hazard/fault matrix, dual-window, workflow wiring, full regression | Not started (single-vent, no override API, no hazard matrix) | **CP03C-A, CP03C-B, CP04A, CP04B, CP05, CP06** | New V3 IDs; supersedes ad-hoc "CP-04/CP-05" placeholders in code docstrings |
| M3-E DoD item: "vent decision propagation to M3-F" | Not started | **F03** (durable command ledger connects both vents) | Re-sequenced — reviewer ratification R-1 |
| M3-F continuous embedded bidirectional comms (16 deliverables in original plan) | Not started | **F01–F05** (contract freeze/ADR → telemetry → command ledger → continuous simulator → integration gate) | Expanded: adds device registry/auth, persistence ADR, security/identity gates; original requirements map onto F02/F03/F04 |
| M3-G six-journey integration + acceptance (original) | Not started | **G01–G06** | Expanded: adds central alert engine (G04), component-replacement hardening (G05), storage/automation (G01/G02), camera jobs (G03) |
| M3 "honest milestones / non-goals" (no hardware in M3) | In force | **M4-A/M4-B/M4-C** and **M5** (new scope) | New milestones: firmware, Flutter/GUI, physical bench, release/UAT/dissertation evidence — previously deferred out of M3 |
| M2 / STEP06 baselines | Historical | Preservation rules §1 | Untouched |
| Notebook delivery branch | Separate | Preservation rules §1 | Untouched |

### 4.2 M3-E checkpoint level (detail)

| V3 checkpoint | Scope (plan §5) | Entry dependency | Exit evidence gate |
|---|---|---|---|
| **E-PLAN** (this commit) | Plan + inventory V2 + crosswalk/decision register; inspect architecture; docs-only | Assigned branch @ `fb77eb64`, clean tree | Reviewer ratifies plan; owner accepts; allowlist = 3 new docs |
| CP03C-A | Boundary gaps: bool/string coercion, trust projection after unknown/failure, foreign-scope error mapping, time snapshot, read-only expiry semantics | E-PLAN ratified | Positive/negative boundary tests + old lifecycle/persistence regressions |
| CP03C-B | Dual-window schema + additive migration (group demand, per-window identity, legacy mapping, per-resource locks) | CP03C-A | Migration from real legacy nonempty DB, restart, rollback plan, concurrency — **evidence produced at `947af76`** (frozen nonempty fixtures; migration/restart/idempotency/rollback/concurrency/API tests; M3-E suite 313 passed) |
| CP04A | Persistent manual override (actor/reason/scope/expiry/version, double opt-in) | CP03C-B | Activation/release/replay/restart/expiry/start interlock tests; window independence |
| CP04B | Hazard/fault matrix; desired vs authorized vs reported; local protection requirements for firmware | CP04A (may pair with CP04A per plan) | Table-driven scenarios; unknown stays unknown; no blind retry |
| CP05 | Wire shared controller into unified climate monitoring + cycle routes; expose group/per-window state | CP04A/B | Real-inference six-sample traces (see F-04), scope/expiry/manual tests, no preplant vent |
| CP06 | Full regression + release integrity + M3-F handoff | CP05 | Exact tested SHA, raw logs, no excluded mandatory suites, known issues closed or explicitly blocked |

Old DoD items from original M3-E (desired/reported state machine, temp/RH logic, outdoor gating, hysteresis, dwell/anti-chatter, expiry/ack/result, hazard-dependent fail-safe, history persistence, hardware disabled) are implemented at CP-02/CP-03A/B except: **manual override** (→CP04A), **hazard-dependent fault policy completeness** (→CP04B), **workflow integration** (→CP05). **Dual-window** (the CP03C-B V3 requirement) is implemented at `947af76`: dual-window schema, conservative additive migration, per-window identity/state with shared group demand, explicit window targeting and group projection in the API. CP06 is the only point where the original M3-E DoD can be declared fully met (modulo R-1).

## 5. Engineering decision register

### 5.1 Plan §9 decisions (owner/reviewer decisions; not blockers for E-PLAN)

| ID | Decision | Proposed default / needed proof | Gate | State |
|---|---|---|---|---|
| D1 | Dual-window mapping/group strategy | Separate physical identity; conservative additive migration; shared group demand; independent state + partial failure | CP03C-B | RATIFIED — the owner CP03C-B prompt adopts this strategy as the required approach; executed at `947af76` (see §5.4) |
| D2 | Persistence engine | PostgreSQL candidate; SQLite preserved for dev/tests with proven parity; MySQL alternative | F01/G01 | OPEN |
| D3 | Broker/provisioning/network | MQTT with TLS/ACL + HTTPS for JPEG; local LAN first; ADR before firmware | F01 | OPEN |
| D4 | Firmware stack and pins | PlatformIO/Arduino-ESP32 candidate; exact board variants; electrical review | A01 | OPEN |
| D5 | Actuator feedback/electrical additions | 4 limit switches or equivalent; lighting, fuses, suppression, terminals, e-stop, mechanical stops; owner approves purchases | A01/C04 | OPEN (ADD-01..ADD-10 in inventory V2) |
| D6 | Model-feature measurement compatibility | True CO2/outside/radiation only if justified; otherwise explicit unavailable/fallback | F01/C02 | OPEN |
| D7 | GUI framework, Flutter source, ownership | Discover actual sources; reuse; never overwrite teammate work | B01 | OPEN |
| D8 | Operational thresholds/validation | Agronomist + local calibration + explicit policy approval; else simulation/advisory/supervised demo only | C04/C05 | OPEN |
| D9 | Alerts/push/storage deployment | FCM candidate; protected image storage; tested local/cloud deployment | G03/G04/5.02 | OPEN |
| D10 | Final branch/merge strategy | Existing stacked draft chain preserved; owner explicitly decides integration/release | 5.05 | OPEN — PR #6 stays draft |

### 5.2 Baseline issues / technical debt (from plan §6; tracked, not fixed here)

| ID | Issue | Earliest resolution gate |
|---|---|---|
| DEBT-1 | `M3-B-RUNTIME-EXCEPTION-001` OPEN (OpenCV dependency mismatch in isolated env) | Before deployment/physical commissioning; must be green for CP05 real-inference evidence (F-04) |
| DEBT-2 | `test_rule3_cucumber_end_to_end_strict` pre-existing failure + `tests/test_p0_1_trusted_timezone.py` exclusion | CP06 — investigate/close or explicitly block; never weaken |
| DEBT-3 | CRLF/line-ending sensitivity of rule checksums + native LightGBM; narrow `.gitattributes` policy needed (no mass rewrite) | 5.01 release engineering |
| DEBT-4 | Stale release manifest vs development source; versioned manifest from exact tested packaging | 5.01 |
| DEBT-5 | Global `models_loaded` flag not model-specific/device-specific | Targeted separate checkpoint if confirmed |
| DEBT-6 | Provisional soil/profile/scientific thresholds; NPK method distinction; USDA texture; calibrated VWC; CO2/PPFD/Iglob/vent training semantics | Preserve in UI/report + automation eligibility (D6/C02) |

### 5.3 E-PLAN review observations (new, for reviewer response)

| ID | Observation | Proposed handling |
|---|---|---|
| R-1 | F-03: original M3-E DoD items (override, M3-F propagation) re-sequenced past CP06 | Reviewer explicitly ratifies CP06 exit criteria wording, or moves items back before CP06 |
| R-2 | F-07: no reusable legacy vent-DB fixture exists yet | Create inside CP03C-B scope; E-PLAN must not add fixtures (allowlist) |
| R-3 | F-01: E-PLAN commit lands on session branch `arena/39adb68d-agrisence`, not `arena/m3-e-ventilation-simulation` | Owner decides how to fast-forward M3-E branch after review; no force-push, no retarget, PR #6 remains draft @ `fb77eb64` until owner acts |
| R-4 | Inventory V2 quantities/roles should be cross-checked against owner BOM screenshots (plan §11) | Reviewer/owner confirm at ratification; corrections = new inventory version, never edit V1 |
| R-5 | Plan §5 CP04B "may pair" sequencing with CP04A is ambiguous in source text | Reviewer confirms strict serial CP04A→CP04B or allowed pairing under one prompt |

### 5.4 CP03C-B execution record (dual-window)

Recorded at the CP03C-B completion commit (append-only; no earlier row is
rewritten). D1's strategy was executed exactly as the owner prompt restated
it; the D1 state cell above is the owner-authorized in-place ratification.

| Item | Record |
|---|---|
| Strategy | D1: separate physical window identity; conservative additive migration; shared group demand; independent per-window state/safety; no second Rule 3; no historical evidence assigned to a window without explicit mapping; Window B never inherits fabricated confirmation. |
| Migration | `VENT_SCHEMA_VERSION` 0 → 2, additive conservative versioned transactional migration (`_migrate_vent_dual_window` + `_seed_legacy_reconciliation`): table/column additions and backfills only; every historical row byte-identical; non-terminal legacy operations blocked and frozen pending explicit reconciliation (only honest terminal fail/cancel allowed); pump/irrigation rows untouched; idempotent and restart-safe; rollback on injected failure proven. |
| API | Optional strictly-canonical `window` on the four vent POST bodies and both GETs (controlled 422 when invalid); `scope.window` echoed only when targeted; windowless reads project the group (never hiding failed/uninitialized windows) or keep the byte-identical legacy shape; windowless mutations stay legacy-lane-only; cross-window/cross-farm/duplicate-event/stale-version rejections share the controlled 404/409 model; reconciliation block = 409. |
| Commits | `31e3ba9` (C1: contracts + migration + fixtures + migration tests), `49f819f` (C2: service/controller window threading + group projection + reconciliation blocking), `947af76` (C3: API targeting + HTTP tests + WAL signature normalization). |
| Evidence | M3-E suite (13 files) **313 passed** ×3 runs, exit 0; M3-D pump persistence **76 passed**; frozen fixture shas `fe362152…` (moving) / `616c93ac…` (awaiting) byte-identical after migration; trusted-timezone tests included in the suite. |
| Known limitations | Full-repository suite not runnable (ML dependencies absent) — never claimed; inherited cucumber-strict, trusted-timezone exclusion and `M3-B-RUNTIME-EXCEPTION-001` obligations stay open (plan §6); physical actuation, manual override, hazard matrix, workflow and firmware remain out of scope (CP04A/CP04B/CP05/CP06). |

## 6. E-PLAN changed-file allowlist and validation

**Allowlist (exactly these three new files, nothing else):**

1. `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md` (new; byte-identical to owner attachment)
2. `docs/M3/OWNER_HARDWARE_INVENTORY_V2.json` (new; V1 untouched)
3. `docs/M3/M3_E_EPLAN_CROSSWALK_AND_DECISION_REGISTER.md` (this file, new)

All paths are relative to the active backend root. No application source, migrations, tests, model weights, frozen rules, profiles, registries or dependency files are modified.

**Validation evidence (recorded at commit time):**

- Plan copy: `diff` against attachment empty; sha256 `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc` = source file.
- V1 inventory: sha256 `41d905d8f81f2011f48cc0db6e40bb39da3c85ffdd409dd60977775b9ca52409` unchanged (pre- and post-commit).
- V2 JSON: parses with `python3 -m json.tool` / `json.load`; contains all 23 owner-BOM rows (26 component records after row expansion), 10 engineering additions, 6 deferred requirements, safety constraints, feature-compatibility gate.
- `git status --porcelain` shows only the three allowlisted paths; `git diff --stat` empty for tracked files; `git diff --name-only` against `fb77eb64` lists only the three new paths.
- Runtime/flags/migrations/tests/deps: untouched (verified by the same name-only diff).
- Full test suite is **not** re-run for a docs-only checkpoint; no test result is claimed beyond the historical PR #6 numbers cited in §3.1 A8.

## 7. Stop criteria

Stop after this publication. Do **not** begin CP03C-A, CP03C-B, CP04A or any implementation until (1) independent review confirms this plan, and (2) the owner accepts. Subsequent prompts address exactly one checkpoint ID each, with branch/base SHA, allowlist, prohibited changes, tests and stop criteria (plan §7). No merge, retarget, force-push, physical actuation or branch creation beyond the assigned session branch.

---

## 8. E-PLAN reviewer dispositions (append-only, recorded at CP03C-A)

The independent reviewer verified E-PLAN commit `1d9a7cf3558b02adb9163d0d525c699ccf871bc1`
(direct ancestry from CP03B `fb77eb64`, the three documentation-only additions,
hardware inventory quantities and the master-plan Git blob identity) and the
owner accepted Master Engineering Plan V3 as the engineering roadmap. The
dispositions below close items R-1…R-5 of §5.3 and correct two register facts.
Append-only discipline: no historical Git commit is ever rewritten; the only
edits ever made to earlier rows are the two reviewer-authorized corrections
listed below (the A8 SHA and the F-12 provisional deadlines, applied
in-place in commit `769bff6` after the CP03C-A independent review), and every
subsequent correction likewise lands in a new commit on top. All other
earlier rows stay as written.

| ID | Reviewer disposition (verbatim intent) | Effect on register |
|---|---|---|
| R-1 | Manual override (CP04A) and hazard policy (CP04B) are **mandatory before CP06** software acceptance. Embedded transport propagation remains an explicit **pending F03 obligation**, not an already satisfied original DoD item. | Closes §5.3 R-1: CP06 exit criteria require CP04A + CP04B; F-03's re-sequencing of propagation to F03 is ratified as pending, never "done". §4.1/§4.2 rows marked "reviewer ratification R-1" are now ratified on these terms. |
| R-2 | Create and test the **nonempty legacy database migration fixture during CP03C-B**, not now. | Closes §5.3 R-2: fixture work stays out of CP03C-A scope and belongs to CP03C-B's allowlist (F-07 unchanged). |
| R-3 | **Continue on the assigned session branch** `arena/39adb68d-agrisence`. Final canonical-branch integration requires separate owner authorization. | Closes §5.3 R-3: push target for every checkpoint is the session branch; `arena/m3-e-ventilation-simulation` and PR #6 stay untouched at `fb77eb64` until the owner authorizes integration. |
| R-4 | **V2 inventory quantities and intended roles are accepted.** Proposed engineering additions remain unconfirmed and no hardware is commissioned. | Closes §5.3 R-4: `OWNER_HARDWARE_INVENTORY_V2.json` quantities/roles ratified; `engineering_additions_not_confirmed_purchased` stays unconfirmed; V1 stays byte-for-byte. |
| R-5 | **Strict serial execution: CP04A before CP04B.** | Closes §5.3 R-5: the §5 CP04B ambiguity resolves to strict serial CP04A → CP04B (no pairing under one prompt). |

Corrections applied to earlier rows of this register (authorized by the
reviewer with these dispositions):

- **A8 / CP-01 baseline reference**: corrected to
  `46bf82ed22aaeb9875c3ad792747f8be30b913b4` (replacing the erroneous
  `b290adc`).
- **F-12 provisional deadlines**: corrected to the actual provisional
  simulation deadlines — acknowledgment **30 s**, movement-start **30 s**,
  movement **120 s**, result **300 s**.

Open items that remain open after these dispositions: D1–D10 (§5.1),
DEBT-1…DEBT-6 (§5.2), F-01…F-12 findings not otherwise closed here, and the
known cucumber regression, trusted-timezone exclusion and
`M3-B-RUNTIME-EXCEPTION-001` closure obligations (plan §6).

## 9. CP03C-B independent review corrections (append-only)

Recorded at the review-correction commits; no earlier row is rewritten.
Each finding was reproduced against the CP03C-B completion checkpoint
`f785ec5f5a1169b08a5613239b3e664ff9abce5c` first (failing tests in
`tests/test_m3_e_vent_cp03cb_review.py`), then fixed and pinned.

| ID | Finding | Correction | Evidence |
|---|---|---|---|
| B-R1 | `project_operation()` permitted windowless reads of windowed (A/B) operations and passed the legacy resource key into the state projection, misreporting the owning lane's position trust; the API doc already required an explicit window. | Windowed operation reads now require their own explicit canonical window; missing/wrong window and unknown id share one indistinguishable controlled 404 (detail echoes only the requested id); projection keyed by the operation's own stored resource key; legacy reads and single-snapshot reads unchanged. | commit `9dff47c`; review-module R1 tests; M3-E subset 316 passed. |
| B-R2 | Simultaneous active operations collapsed the group `active_command` to `None` (interlock lost → eligible group movement mid-flight); `partial_failure` conflated untrusted with failed; contradictory trust projections consumed; blocked legacy reconciliation invisible outside the legacy lane. | Full `active_operations` list carried into the controller (any unresolved operation blocks; start masks only its own operation); explicit `position_trusted=false` gate on positive movement; contradictory trust claims rejected at validation; `partial_failure` = actual failure only (unknown position after failure); `legacy_reconciliation_pending` + `legacy_blocked_operations` on every projection until honest terminal reconciliation. | commit `a7a4780`; review-module R2 tests incl. simultaneous movement (service + HTTP); M3-E suite 322 passed. |
| B-R3 | Schema-version verification ran only before the migration transaction (a concurrent loser reseeded migrated/newly created operations) and future versions were silently accepted. | Version rechecked inside `BEGIN IMMEDIATE` after the write lock (loser = complete no-op); seed restricted to window-less legacy identities; future `user_version` rejected via `PersistenceError` before any pragma/DDL. | commit `ae6d493`; review-module R3 tests (deterministic loser race + 4-thread concurrent initialization); M3-E suite 325 passed; M3-D pump 76 passed. |

Corrections land only on the assigned session branch; frozen fixtures,
V1 inventory (`41d905d8…`), plan V3 (`46d4a1d4…`), historical branches
and PR #6 (OPEN/DRAFT at `fb77eb64`) remain untouched. Full-repository
acceptance is still not claimed (model-runtime dependencies absent);
cucumber-strict, trusted-timezone exclusion and
`M3-B-RUNTIME-EXCEPTION-001` closure obligations stay open (plan §6).

## 10. CP04A entry safety checks (append-only)

Recorded after the CP04A start verification (baseline 331 passed, exit 0,
at `c17e634`); nothing above this line was edited.

| # | Entry check | Evidence |
| --- | --- | --- |
| E-1 | Position-trust validation consolidated: projection validation and the trusted-vs-historical distinction now share one contradiction helper (`_position_trust_contradictions` in `services/vent_controller.py`), closing the gap where simultaneous `active_operations` with no singular `active_command` still emitted a trusted current position; no evaluation return path (full or early) can emit a trusted current position for a contradictory/malformed projection, and derivation plus the historical label treat unresolved operations alike | `test_e1_position_trust_gap_simultaneous_ops_without_singular_command` (full-output path, early-return path, validator parity) |
| E-2 | Same-scope unresolved legacy reconciliation explicitly considered before authorizing new movement: the controller refuses positive movement while the scope-exact pending flag is set, `create_operation` raises before evaluation, and every lane's advisory blocks — while unrelated farms/plots are never blocked | `test_e1_legacy_gate_blocks_new_movement_same_scope_only` (legacy lane, windowed lane, group projection, create rejection, unrelated-scope create + recommendation) |
| E-3 | Movement start defers honestly when another legacy operation in the same scope is pending: the started operation stays untouched (acknowledged pre-start record, no pretended stop, no failure), and only the operation being started is exempt so it can begin its own reconciliation cycle | `test_e1_legacy_gate_start_defers_until_reconciled`, `test_e1_legacy_gate_start_exempts_only_the_operation_itself` |

Verification: review module 22/22; M3-E suite 335 passed (exit 0). CP04A
entries 2–4 (override lifecycle, authority/interlocks, HTTP API) follow in
subsequent increments.

## 11. CP04A increment 2 — persistent override lifecycle (append-only)

| # | Check | Evidence |
| --- | --- | --- |
| L-1 | Durable activation contract: unique identity (`vent-ovr-<event_id>`), explicit normalized scope (`a`/`b`/`group` — windowless/legacy/unknown rejected, never silently expanded to both windows), requested position, declared operator (simulation context, NOT authenticated authorization), reason, activation/expiry timestamps, lifecycle status, version, bounded duration (`VENT_OVERRIDE_MAX_DURATION_S = 3600` provisional simulation policy), literal double opt-in | `test_activation_persists_full_contract_and_audit`, `test_activation_requires_explicit_double_opt_in`, `test_scope_is_explicit_and_never_defaulted`, `test_strict_request_validation` |
| L-2 | Idempotent replay + changed-intent refusal + one-active-per-scope conflict, all transactional (failed attempts leave zero partial rows); release is version-optimistic with audit events; expiry is clock-derived (stored audit row never rewritten), blocks release honestly, and frees the scope; restart recovery reopens state + full event history | `test_idempotent_replay_and_changed_intent_conflicts`, `test_release_lifecycle_versioning_and_replay`, `test_expiry_is_derived_and_blocks_release_but_frees_scope`, `test_restart_recovery_preserves_state_and_history` |
| L-3 | Scope isolation across farms/plots/windows; `control_enabled`/`hardware_actuated` false on every read/write path (no physical command anywhere in the override lifecycle) | `test_scope_isolation_across_farms_plots_and_windows`, actuation counters in `test_activation_persists_full_contract_and_audit` |

Storage: additive `vent_overrides` + `vent_override_events` tables created
`IF NOT EXISTS` at open (pump-table convention — runs only AFTER the
future-schema rejection, so `VENT_SCHEMA_VERSION` stays 2 and the accepted
CP03C-B migration tests remain untouched and green). Verification: override
module 9/9; M3-E suite 344 passed exit 0; M3-D 76 passed; plan V3
`46d4a1d4…` and frozen fixtures byte-identical.

## 12. CP04A increment 3 — authority and interlocks (append-only)

| # | Check | Evidence |
| --- | --- | --- |
| A-1 | Manual supersedes automatic recommendations but NEVER hard safety: `evaluate_vent_decision` now emits an additive `safety_blocked`/`safety_reasons` verdict (position trust, weather eligibility, dwell/anti-chatter, same-scope legacy reconciliation) computed on every full path independent of demand; manual create/start require an explicit `safety_blocked is False`, while automatic demand gating is untouched | `test_manual_supersedes_recommendation_but_never_hard_safety` (cool-evidence supersession + dwell/trust/weather refusals), controller suite unchanged |
| A-2 | Covered scopes refuse new automatic movement (create raises with the advisory-availability note) while the advisory evaluation itself stays fully visible; after release the same automatic create succeeds under fresh evidence (no stale replay) | `test_automatic_create_blocked_under_override_advisory_stays_visible`, `test_fresh_automatic_evaluation_after_release_no_stale_replay` |
| A-3 | Deterministic scope coverage and overlap: `group` covers windows A+B (legacy lane documented outside coverage), windows a/b are disjoint; overlapping activations (group↔window, same scope) are rejected with the precedence rule stated in the error, a∥b coexist | `test_override_scope_coverage_matrix`, `test_overlapping_scopes_rejected_windows_disjoint` |
| A-4 | Activation interlocks: pre-movement automatic ops (awaiting_ack/acknowledged) in the overlapped scope are invalidated atomically inside the activation transaction (cancel + reason + version + event); in-flight (moving/result_pending) operations DEFER activation with an honest "never pretended stopped" error and no override row is written | `test_activation_atomically_invalidates_pending_automatic_ops`, `test_activation_defers_in_flight_movement_honestly` |
| A-5 | Manual operations bind override id+version in the authorization snapshot and operation record; movement start revalidates effective authority (released/expired/version-changed → refused); started operations complete honestly after release; expired/released authority permits no new movement; window feedback independent with per-window `manual_override` group/lane views | `test_manual_binding_revalidated_at_movement_start`, `test_started_manual_op_completes_honestly_after_release`, `test_window_independence_and_group_override_views` |
| A-6 | No physical command on any manual-authority path (`control_enabled`/`hardware_actuated` false through activation, lifecycle, reads and release) | `test_no_physical_actuation_on_manual_authority_paths` |

Verification: authority module 11/11; full M3-E suite 355 passed exit 0
(16 files); M3-D 76 passed; plan V3 and frozen fixtures byte-identical.

## 13. CP04A increment 4 — HTTP API and end-to-end verification (append-only)

| # | Check | Evidence |
| --- | --- | --- |
| H-1 | Documented simulation endpoints with existing API conventions: `POST /overrides` (activate), `POST /overrides/{id}/release`, `GET /overrides/{id}` and `GET /overrides` (read-only), strict `extra="forbid"` models (windowless activation never defaults), world envelope with `physical_vent_command=false`/`actuation_enabled=false`, controlled 404 (unknown≡foreign, no existence leak) / 409 (conflicts, overlaps, deferral, expiry, release, strict `expected_version`) / 422 (contract + hard-safety) mapping; `CreateVentOperationIn.manual_override_id` passes the binding through | `tests/test_m3_e_vent_override_api.py` 13 tests: roundtrip + disabled actuation, duplicate/changed-intent, 13 malformed-input cases, version check + 404 privacy, clock-driven expiry |
| H-2 | Authority over HTTP: automatic create 409 under override with advisory evaluate intact and fresh evaluation after release; pending auto op cancelled atomically; in-flight deferral; group/window overlap 409 with disjoint a∥b allowed; manual happy path binds id+version; weather + uncertain-position hard-safety 422; release between create and start refuses the start | `test_auto_vs_manual_race_and_fresh_evaluation_after_release`, `test_pending_auto_op_invalidated_and_in_flight_defers`, `test_group_vs_window_overlap_conflicts`, `test_manual_create_hard_safety_interlocks_over_http`, `test_release_between_create_and_start_refuses_start` |
| H-3 | Read-only projections never mutate (status/version/event counts identical across repeated GETs); failed overlapping activation rolls back to a single row; restart recovery on the same database preserves released state + both audit events; frozen v0 fixture still migrates to `user_version=2` with empty override tables (no fabricated history) and blocked legacy ops intact | `test_cross_scope_isolation_and_read_only_projections`, `test_restart_recovery_and_history_preserved`, `test_migration_safety_with_override_tables` |

Verification: API module 13/13; full M3-E suite 368 passed exit 0 (17
files, includes `test_api_smoke`, `test_api_persistence`,
`test_p0_1_trusted_timezone`); M3-D 76 passed; plan V3 `46d4a1d4…` and
frozen fixtures byte-identical. CP04A is complete and stops here for
independent review (CP04B/CP05 not started).

## 14. CP04A R1–R3 final closure (append-only)

Reviewer accepted R1, R2 and R3 within their bounded scopes; no earlier
register entries are revised.

| Correction | Closure evidence |
| --- | --- |
| R1 `8b07d06` | Manual create/start hard-safety validation includes invalid/stale measurements; `test_r1_manual_movement_*` exercises rejection and valid movement. |
| R2 `7490e82` | Delayed activation/release replays preserve original timestamps; expiry uses chronological comparisons. Lifecycle and HTTP replay and expiry-boundary regressions are included below. |
| R3 `d5968d7` | Transactional normalized release scope gate, mandatory strict positive version, indistinguishable foreign/unknown 404s, pre-coercion validation and historical replay without rewriting are covered by service and HTTP tests. Historical unversioned release retry supplies its original consumed version. |
| Final coverage | `test_closure_concurrent_activation_and_auto_create_are_serialized` exercises both transaction orderings using independent SQLite stores; `test_closure_activation_failure_rolls_back_operation_and_audit` injects an audit-write failure after pending-operation invalidation and checks all affected tables. `test_r3_historical_release_replays_without_rewriting` / `test_r3_http_replays_legacy_release_without_version` cover legacy replay; `test_manual_binding_revalidated_at_movement_start` checks expiry at start. |

From the integration root, one combined run:
`.venv/bin/python -m pytest tests/test_m3_e*.py tests/test_api_smoke.py tests/test_api_persistence.py tests/test_p0_1_trusted_timezone.py tests/test_m3_d_pump_simulation.py -q`
→ **499 passed, 1 warning, exit 0**. This is CP04A-scoped verification, not
full-repository acceptance. The inherited cucumber-strict, trusted-timezone
exclusion and `M3-B-RUNTIME-EXCEPTION-001` / model-runtime obligations
remain open; inclusion of the trusted-timezone module here does not close
those broader obligations. Physical actuation remains disabled; CP04B was
not started.

Frozen hashes verified unchanged: V1 inventory `41d905d8…`, plan V3
`46d4a1d4…`, moving fixture `fe362152…`, awaiting fixture `616c93ac…`.
Historical branch `arena/m3-e-ventilation-simulation` remains `fb77eb64…`,
`arena/38ada4cb-agrisence` remains `a7393fbb…`, and PR #6 remains OPEN/DRAFT.

## 15. CP04B final verification — closure blocked (append-only)

Tested code SHA `4f5724063bc0239872481dcd84102637f2ee4384`. The requested
combined command, run once from the integration root,
`.venv/bin/python -m pytest tests/test_m3_e*.py tests/test_api_smoke.py tests/test_api_persistence.py tests/test_p0_1_trusted_timezone.py tests/test_m3_d_pump_simulation.py -q`,
returned **628 passed, 1 warning, exit 0**. This is a scoped regression, not
full-repository acceptance. The warning is the existing Starlette/httpx
TestClient deprecation. Coverage includes automatic opening and recovery
closing, override/hazard precedence, independent lane faults and partial
groups, read-only observations, validation, history and no actuation. The
existing tests do **not** establish all cross-projection trust consistency.

**Open closure blocker — operation trust differs from fault/state/controller.**
A supplemental HTTP regression `test_cp04b_closure_operation_position_trust_matches_fault_and_state`
was run with
`.venv/bin/python -m pytest tests/test_m3_e_vent_safety_api.py::test_cp04b_closure_operation_position_trust_matches_fault_and_state -q`
and returned **1 failed, 1 warning, exit 1**. After initialization and creation,
acknowledge at T+10s and query at T+5s (injected server test clock): state and
controller deny position trust and the fault assessment confirms no current
position, but the operation GET reports `position_trusted: true`. Inspection:
`project_operation` copies the raw `_project_state_conn` trust flag rather than
using the same-snapshot fault alignment used by state/evaluate. The failure is
a reported-trust inconsistency; this test does not establish physical
actuation or an unsafe lifecycle authorization. The failing regression remains
in the working tree for reproduction, uncommitted; no historical assertion was
weakened. **CP04B is not closed** pending an authorized correction and
verification. Accepted increment scopes are not retroactively revised.

Intentional CP04B simulation policy: conflicting protective demands and
missing, stale or untrusted required evidence fail closed; manual authority
cannot bypass hard safety or move away from an already satisfied protective
position. Neutral manual movement and normal automatic recovery remain subject
to existing gates. A prior pre-movement failure or unavailable physical
communication evidence is not itself a permanent simulated movement ban.
Protective preference, authorized movement and confirmed position are distinct;
observed in-flight hazards do not assert a stop or completion.

M3-F and firmware handoff obligations remain open: define and validate
communication identity, authenticated delivery, acknowledgments, ordering,
health/heartbeat and timeout semantics; independent per-window position and
movement feedback with provenance, timestamps and reconciliation; and a
continuously operating local protection/interlock strategy for hazards and
communication loss. Resolve safe recovery, arbitration and hardware limits
with owners and real hardware evidence before deployment. This simulation has
no continuous monitor, physical health/stop proof or actuation; its provisional
simulation timings are not firmware safety limits. No new hardware thresholds
or transport guarantees are established here.

Frozen SHA-256 verification: inventory `41d905d8f81f2011f48cc0db6e40bb39da3c85ffdd409dd60977775b9ca52409`,
plan V3 `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc`,
moving fixture `fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8`,
awaiting fixture `616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c`.
Remote historical refs match §1 (main `d80f903`, M2 `a7393fb`, M3-A `22df2cd`,
M3-B `ce12feb`, M3-C `687912b`, M3-D `29defeb`, notebook `c47f4a9`, M3-E
`fb77eb64`); PR #6 remains OPEN/DRAFT at `fb77eb64`. The inherited
cucumber-strict failure, broader trusted-timezone exclusion and
`M3-B-RUNTIME-EXCEPTION-001`/model-runtime obligations remain open; passing the
included timezone module here does not resolve those full-suite obligations.

## 16. CP04B-R1 correction and closure evidence (append-only)

The owner authorized the narrow correction to the §15 blocker. Code commit
`14e72293698eb9059fb56f936764a3e2a2ea8881` aligns `project_operation`'s
position trust with the existing lane fault assessment and state alignment on
the operation read's own connection and snapshot, after scope ownership is
checked. It does not alter stored history, reconcile expiry, authorize
movement or perform physical actuation. The original failing HTTP regression
is preserved and committed; additional regressions cover normal lifecycle
reads, future-dated confirmation, immutable records, foreign scopes and a
concurrent transition between projection and assessment.

From the integration root:

- Before correction, the three focused regressions returned **3 failed,
  1 warning, exit 1** (the original future-acknowledgment discrepancy, future
  confirmation, and missing same-snapshot fault-assessment hook).
- The same three focused regressions after correction returned **3 passed,
  1 warning, exit 0**.
- `.venv/bin/python -m pytest tests/test_m3_e_vent_safety_api.py tests/test_m3_e_vent_api_integration.py tests/test_m3_e_vent_fault_assessment.py tests/test_m3_e_vent_dual_window.py tests/test_m3_e_vent_simulation.py -q --tb=short`
  returned **128 passed, 1 warning, exit 0**.
- On the pushed code commit, the combined suite was run once:
  `.venv/bin/python -m pytest tests/test_m3_e*.py tests/test_api_smoke.py tests/test_api_persistence.py tests/test_p0_1_trusted_timezone.py tests/test_m3_d_pump_simulation.py -q`
  returned **631 passed, 1 warning, exit 0**. The warning is the existing
  Starlette/httpx TestClient deprecation. The subsequent closure commit changes
  only this register; it is not a new tested code SHA.

The §15 trust blocker is corrected within this tested simulation scope. CP04B
verification is complete for independent review; no full-repository acceptance,
physical safety/health, continuous monitoring or hardware control is claimed.
The M3-F and firmware communication, feedback, monitoring, local protection,
reconciliation and hardware-evidence obligations in §15 remain open. The
inherited cucumber-strict, broader trusted-timezone exclusion and
`M3-B-RUNTIME-EXCEPTION-001`/model-runtime obligations remain open.

Frozen SHA-256 values remain as in §15; historical remote refs remain at the
same SHAs listed there, and PR #6 remains OPEN/DRAFT at `fb77eb64`. No CP05
implementation, new thresholds, dependency changes, PR creation or merge.

## 17. M3-E owner acceptance and CP05/CP06 final closure (append-only)

### Owner disposition and scope

The owner accepts **M3-E software simulation** following successful independent
review of CP06-2. This acceptance covers the tested software-only ventilation
and workflow integration, not physical operation. It records the owner's
explicit disposition; earlier entries remain intact as historical evidence and
must be read at their respective checkpoints. This entry supersedes their
then-open cucumber-strict and trusted-timezone **regression obligations only
within the verified runtime**; it does not retroactively rewrite earlier results
or close the separate deployment and hardware gates below.

### CP05 and CP06 evidence crosswalk

| Checkpoint | Recorded outcome and evidence |
| --- | --- |
| CP05-1 | Authoritative ventilation advisory integrated into the climate cycle, preserving the existing Rule 3 result and non-actuating behavior; code `256c1acc4d09427f08e70a0d79577ec69d00f554`; focused regression **106 passed, 1 warning, exit 0**. A separate disease-inclusive run had **111 passed, 2 failed** due to the then-missing OpenCV `libGL.so.1`; that earlier result is not a full pass. |
| CP05-2 | Bounded unified workflow integration with the shared advisory; code `f8d2ca569603b40884aa6557ab17365659c15b49`; focused regression **204 passed, 1 warning, exit 0**. The separate real-model module had **16 passed, 2 failed** for the same OpenCV import blocker. |
| CP05-3 | Real tomato/cucumber climate artifacts, six-sample HTTP traces, and explicit simulated operation lifecycle; code and verification record `336b94a29812211c8033210805752b59f72aecc6`, `M3_E_CP05_3_REAL_MODEL_VERIFICATION.md`; focused set **176 passed, 1 warning, exit 0**. The tomato initialization/health defect was reproduced and corrected without replacing artifacts or actuating hardware. |
| CP06-PRE | Reconstructed Python 3.12 runtime, real GLVND/OpenCV import and dependency check, two real cucumber disease tests and both clean-process model startup orders verified; evidence commit `54a69c118574b3ee5fb5f29bf1840759275d943b`, `M3_E_CP06_PRE_RUNTIME_VERIFICATION.md`. The environment and libraries are temporary, not a portable deployment. |
| CP06-1 | Full suite on `54a69c118574b3ee5fb5f29bf1840759275d943b`: **1744 passed, 1 failed, 1 skipped, 1 warning, exit 1**. The failure was the obsolete ventilation-controller test seam; evidence commit `b2f79cde1ef8e8fc6d0c9faadc779f875433c616`, `M3_E_CP06_1_FULL_REGRESSION.md`. The test failed during setup and did not prove that the real controller's routing was wrong. The run also exposed an import-order-dependent zlib selection and an unexpected `pi_heif` installation; earlier evidence is retained. |
| CP06-R1 | Owner-authorized routing-test correction forwards to the real authoritative ventilation controller with a genuine Rule 3 result and preserves routing/no-actuation assertions; missing safety evidence fails closed. Supported `YOLO_AUTOINSTALL=False`, explicitly provisioned `pi-heif`, the local library path and matching SQLite/zlib versions in both relevant import orders stabilized the temporary runtime. Corrected test **1 passed**; affected regression set **212 passed, 1 warning, exit 0**; correction/evidence commit `cddb1e5a6eac2ef53b4ba66297ce23f3b378b3c7`, `M3_E_CP06_R1_ROUTING_RUNTIME.md`. The exact earlier `pi_heif` trigger remained unproven. CP06-R1 was independently reviewed and accepted by the owner. |
| CP06-2 | Full `tests tests_disease` regression, without excluded modules, on tested SHA **`cddb1e5a6eac2ef53b4ba66297ce23f3b378b3c7`**: **1745 passed, 0 failed, 1 existing conditional skip, 1 warning, exit 0**. Evidence commit **`adfa147e042ec5a87e473fa41eb4334234297826`** has that tested SHA as its parent; exact commands, environment, exit codes and raw logs are in `M3_E_CP06_2_FULL_REGRESSION.md` and `evidence/cp06-2/`. Package-version inventories were unchanged, `pip check` passed before/after, frozen scientific artifacts matched, and named historical refs were preserved. |

The historical `test_rule3_cucumber_end_to_end_strict` and all 15 tests in
`tests/test_p0_1_trusted_timezone.py` were included and passed in CP06-2; their
regression obligations are resolved **for this verified runtime and tested
SHA**, without weakening or excluding them. This does not establish a universal
numerical/scientific explanation for every earlier cucumber failure. The one
existing conditional skip is
`tests_disease/test_integration_contracts.py::test_missing_ultralytics_never_silent_classifier_fallback`,
which skips when ultralytics is installed; the absent-ultralytics branch was not
exercised in CP06-2. Actual real cucumber disease inference and the both-crop
endpoint passed separately in the full run. The warning is the existing
Starlette/httpx deprecation. These qualifications are part of the acceptance,
not omitted or relabeled as a zero-skip run.

### Remaining gates and M3-F handoff

- **Deployment reproducibility and `M3-B-RUNTIME-EXCEPTION-001` remain open.**
  The verified Python/GLVND runtime, local library path, preloading plugin and
  `pi-heif` provisioning are ephemeral. A clean, supported, reproducible target
  environment, dependency verification, real inference and required deployment
  validation are still needed before deployment or physical commissioning.
  Package inventory equality is not a claim that every runtime file is immutable.
- **Embedded transport remains open:** device identity/ownership, authentication,
  delivery and ordering, acknowledgments, heartbeat/timeouts and reconciliation
  need reviewed contracts and verification. M3-E simulation does not establish
  a functioning embedded connection or trustworthy physical feedback.
- **Firmware, physical safety and commissioning remain open:** independent
  window position/feedback, local continuous interlocks and protection, failure
  handling and recovery, hardware limits and qualified real-hardware evidence
  require separate design, verification and owner approval. Simulated desired,
  authorized and reported states do not prove movement, a stop or physical
  safety; provisional simulation timings are not firmware safety limits.
- **M3-F readiness:** M3-E software simulation is ready for handoff; **F01 is
  the next checkpoint** for contract freeze v1+, device registry/ownership and
  capabilities, enrollment/authentication, MQTT/HTTPS and persistence design,
  versioned negative fixtures, and the broker/security/database decision or an
  explicit local-simulation fallback. F01 work is not started or authorized by
  this closure record and requires its own review and checkpoint evidence.

At closure preparation, frozen inventory V1 SHA-256 was `41d905d8f81f2011f48cc0db6e40bb39da3c85ffdd409dd60977775b9ca52409`,
plan V3 was `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc`,
the moving fixture was `fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8`,
and the awaiting fixture was `616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c`;
the 26 tracked scientific files matched the CP06-1 manifest. Historical refs
remain as recorded in §15, and PR #6 remains OPEN/DRAFT at `fb77eb64`.
Starting HEAD for this documentation-only record was
`adfa147e042ec5a87e473fa41eb4334234297826`; the original dirty checkout was
preserved. No successful tests were rerun, source code or frozen master plan
changed, physical actuation performed, M3-F started, PR created or merge made.
