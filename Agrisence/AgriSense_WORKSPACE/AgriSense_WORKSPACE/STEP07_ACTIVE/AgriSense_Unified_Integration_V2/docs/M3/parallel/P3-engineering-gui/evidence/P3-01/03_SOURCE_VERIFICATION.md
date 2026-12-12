# P3-01 Source Verification Results

Every source below was read from the pinned base commit
`ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (or, for A4, from the immutable A4
commit `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9`) unless noted. Blob SHAs are
the Git object identities reported by `git ls-tree -r HEAD`; SHA-256 values are
of the consumed bytes as checked out.

## 1. Pinned base integrity

| Check | Command | Result |
|---|---|---|
| Base commit exists | `git cat-file -e ad0ee98…^{commit}` | exit 0 |
| Base tree | `git rev-parse ad0ee98…^{tree}` | `2857740bc8733b6db5336f855138c854a476c451` |
| Base parent | `git rev-parse ad0ee98…^` | `a3ee12cd525292a9c8678ed53597bb0321155aba` |
| Ancestry | `git merge-base --is-ancestor ad0ee98… HEAD` | exit 0 |
| Designated target equals base | `git rev-parse refs/heads/parallel/p3-engineering-gui` vs `ad0ee98…` | equal |

## 2. Master plans

| Source | Blob | SHA-256 of consumed bytes | Size |
|---|---|---|---|
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md` | `758b102668f8ba2816d4d53d72ea17861a4478c2` | `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc` | 45,135 B |
| `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | `dd0b05dd8c8dafb9057603d67d5ed5d7bf791ae3` | `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d` | 71,112 B |

* The V4 blob identity `dd0b05dd8c8dafb9057603d67d5ed5d7bf791ae3` matches
  `V4_EXPECTED_BLOB` exactly. `git cat-file -e dd0b05d…` → exit 0.
* The V4 plan itself states it is a planning document, not an acceptance record,
  and that it does not modify or waive V3. V3 is preserved byte-for-byte
  (`46d4a1d4…`).
* V4 §7.3 ("Engineering GUI and simulator") and §4.2 ("Modularity … G05 + G06")
  are the direct authority for the P3-01 discovery scope. V4 §10 item 6 gives the
  four-status classification vocabulary that this checkpoint extends with the
  P3-specific six-value vocabulary.

## 3. Hardware inventory

| Source | Blob | SHA-256 | Size |
|---|---|---|---|
| `docs/M3/OWNER_HARDWARE_INVENTORY_V2.json` | `fcd4ba2314a0c6f4c7cea2cb14d1d98d820bb1a3` | `8c6f3c2cca60fcd2dd66f3256aa98483d47b589431913b806a5c55bcc997adbf` | 27,324 B |

* Blob identity matches `HARDWARE_INVENTORY_EXPECTED_BLOB`.
* The document declares `status: RECORDED_NOT_COMMISSIONED` and
  `evidence_classification: DOCUMENTATION_ONLY_NO_HARDWARE_VERIFICATION`.
  It is not an installed inventory, datasheet, or calibration record.
* It enumerates 36 components (`HW-611` … `HW-636`) and 10 unconfirmed
  engineering additions (`ADD-01` … `ADD-10`).

## 4. Backend API surface

| Source | SHA-256 | Size | Notes |
|---|---|---|---|
| `api/app.py` | `8fb3ad2c70a9c22ec2a86f74dc744fcfe1187be9a2f7154abd9afbcbf20245be` | 120,634 B | Canonical FastAPI application, 2,743 lines |
| `api/unified_workflow.py` | `21f036b97bb7352347fb691256506f1586dffb750c8446b3cea9d4a5923118ad` | 86,235 B | `APIRouter(prefix="/api/v1/workflow")` |
| `agrisense/api.py` | `4142d3052fd316f243e6c303075781fdee6682801eb7edea9cb397b638d0c8b4` | 6,412 B | Standalone disease/rule app; 4 routes mounted into the canonical app |
| `agrisense/registry.py` | `029d485ecf62c5adbb0cfc60ee27be36c07f2c99038bdeb4e66cff496fb67af4` | 3,659 B | `CROPS = ('cucumber','tomato')` |

### Route inventory (canonical application)

`api/app.py` registers the following routes. `api/unified_workflow.py` adds two
under `/api/v1/workflow`. Four disease routes are copied from `agrisense/api.py`
by path allowlist at `api/app.py` lines 2669–2678.

| Method | Path | Handler / line |
|---|---|---|
| GET | `/` | `root()` L441 |
| GET | `/api/v1/health` | `health()` L446 |
| GET | `/health` (hidden from schema) | `legacy_disease_health()` L465 |
| GET | `/api/v1/iot/status` | `iot_status()` L482 |
| GET | `/api/v1/iot/contracts` | `iot_contracts()` L488 |
| GET | `/api/v1/config` | `config()` L499 |
| GET | `/api/v1/providers` | `get_api_providers()` L519 |
| GET | `/api/v1/models/registry` | `get_model_registry()` L524 |
| PUT | `/api/v1/models/crops/{crop_id}` | `upsert_crop_model()` L549 |
| DELETE | `/api/v1/models/crops/{crop_id}` | `delete_crop_model()` L566 |
| GET | `/api/v1/models/crops` | `get_crop_model_registry()` L585 |
| POST | `/api/v1/models/reload` | `reload_crop_models()` L598 |
| GET | `/api/v1/sensors/registry` | `get_sensor_registry()` L611 |
| GET | `/api/v1/sensors/mapping` | `get_feature_mapping()` L616 |
| PUT | `/api/v1/sensors/registry/{sensor_id}` | `upsert_sensor()` L621 |
| DELETE | `/api/v1/sensors/registry/{sensor_id}` | `delete_sensor()` L635 |
| POST | `/api/v1/sensors/reload` | `reload_sensor_configuration()` L650 |
| POST | `/api/v1/pre-planting/evaluate` | `evaluate_pre_planting()` L667 |
| GET | `/api/v1/profiles/crops` | `list_crops()` L679 |
| GET | `/api/v1/profiles/crops/{crop_id}` | `get_crop()` L684 |
| PUT | `/api/v1/profiles/crops/{crop_id}` | `upsert_crop()` L692 |
| DELETE | `/api/v1/profiles/crops/{crop_id}` | `delete_crop()` L705 |
| POST | `/api/v1/profiles/reload` | `reload_profiles()` L719 |
| PUT | `/api/v1/irrigation/state` | `put_irrigation_state()` L748 (trusted-adapter gated) |
| POST | `/api/v1/irrigation/confirmed-dose` | `record_confirmed_irrigation()` L775 (trusted-adapter gated) |
| GET | `/api/v1/irrigation/state` | `get_irrigation_state()` L820 |
| POST | `/api/v1/pump-simulation/operations` | `create_pump_simulation_operation()` L872 |
| POST | `/api/v1/pump-simulation/operations/{operation_id}/transitions` | `record_pump_simulation_transition()` L931 |
| GET | `/api/v1/pump-simulation/operations/{operation_id}` | L976 |
| GET | `/api/v1/pump-simulation/operations` | L989 |
| GET | `/api/v1/pump-simulation/accounting` | `get_pump_simulation_accounting()` L996 |
| POST | `/api/v1/vent-simulation/initialize` | `initialize_vent_simulation()` L1903 |
| POST | `/api/v1/vent-simulation/evaluate` | `evaluate_vent_simulation()` L1925 |
| POST | `/api/v1/vent-simulation/operations` | `create_vent_simulation_operation()` L1965 |
| POST | `/api/v1/vent-simulation/operations/{operation_id}/transitions` | `transition_vent_simulation_operation()` L2000 |
| POST | `/api/v1/vent-simulation/operations/{operation_id}/safety` | `observe_vent_operation_safety()` L2070 |
| GET | `/api/v1/vent-simulation/operations/{operation_id}` | L2091 |
| GET | `/api/v1/vent-simulation/state` | `get_vent_simulation_state()` L2120 |
| POST | `/api/v1/vent-simulation/overrides` | `activate_vent_override()` L2142 |
| POST | `/api/v1/vent-simulation/overrides/{override_id}/release` | `release_vent_override()` L2165 |
| GET | `/api/v1/vent-simulation/overrides/{override_id}` | `get_vent_override()` L2187 |
| GET | `/api/v1/vent-simulation/overrides` | `list_vent_overrides()` L2215 |
| POST | `/api/v1/readings` | `_ingest_reading` (L2278) |
| POST | `/api/v1/readings/batch` | L2289 |
| POST | `/api/v1/cycle` | L2399 |
| DELETE | `/api/v1/readings` | `clear_readings()` L2659 |
| POST | `/api/v1/rules/5/evaluate` | `evaluate_disease_rule_only()` L2682 |
| GET | `/api/v1/integration/status` | `unified_integration_status()` L2690 |
| GET | `/api/v1/components` | `unified_component_status()` L2704 |
| GET | `/api/v1/workflow/plan` | `read_workflow_plan()` L2723 |
| GET | `/api/v1/workflow/dependencies` | `workflow_active_dependencies()` L2728 |
| POST | `/api/v1/workflow/evaluate` | `evaluate_workflow()` (unified_workflow.py L1406) |
| POST | `/api/v1/workflow/monitor` | `monitor_with_optional_image()` (unified_workflow.py L1419) |
| GET | `/api/v1/models` | mounted from `agrisense/api.py` |
| GET | `/api/v1/guidance/coverage` | mounted |
| GET | `/api/v1/image-guidance/{crop_type}` | mounted |
| POST | `/api/v1/disease/predict` | mounted |

The A4 interface-status matrix independently recorded 61 decorated routes at the
frozen R12 baseline `d57dfd05…`; the present tree carries the same families plus
the workflow router. This is a **different source commit** and is recorded only
as a cross-check, not as verification of this tree.

## 5. Model and rule entry points

| Source | SHA-256 | Relevant symbols |
|---|---|---|
| `rules/rule1_soil_analysis.py` | `ca8d32c62640c2718c81535221eafd36b75ec7c797453b3d3293b7f0868ca089` | `analyze_soil(payload, *, now=None)` L37 |
| `rules/rule2_comprehensive.py` | `594dbeba6ebc4591616bb15a271072e49c38e413b2cf907fbfba7219f78c565b` | `assess_crop()` L896, `evaluate_crops()` L1317 |
| `rules/rule3_dynamic.py` | `d97194000f3db6070013a7c86320d6a7fe04d2db7c4cc55f361947b50b64784b` | `list_greenhouse_crops()` L39 |
| `rules/rule4_dynamic.py` | `50a24cd1af93b495da066fcc133f31f8acd23ee328840ef794729a5f871802d2` | Rule 4 decision logic |
| `services/rule4_simulation.py` | `9fcc48f6a20b3d43d43c15d36baeb6c33e9dcb1d0c067f3739ae9312ec128190` | `simulation_irrigation_decision()`, `load_simulation_thresholds()` |
| `services/vent_controller.py` | `79e729d03c1e59826da52cf96a3d2032f3100240b8b811134f84fe38cee3fb6b` | `evaluate_vent_decision()` |
| `agrisense/rule5_guidance.py` | `013516d5ac3e9cab602456babf24d64d0f86424948552f0cd4e1a5101490c31d` (5,176 B) | `disease_guidance()` |
| `services/pump_simulation.py` | `024075cc0ef01686cfa5ac2259453bd9a85befa60b161573fefec4dcf0554af7` | `PumpSimulation`, `resource_key()` |
| `services/vent_simulation.py` | `baa8dba142601fcff435a68fe3662fe4e3d9c09de5b6a4d21637e865228956aa` | `VentSimulation` |
| `services/persistence.py` | `64401f418f57fc7ffb18e221e5592c8171e2b4e2ccfd0db880f53e853d95467f` | `GreenhouseStore` |

## 6. Sensor contract

| Source | SHA-256 | Content |
|---|---|---|
| `config/sensors_registry.json` | `52b7e4ddc51e5977f0318a8078295a4faef5fb36b9e82d32089d57231d91b72c` | 7 logical sources; 5 disabled optional sensors |
| `config/feature_mapping.json` | `d6ab1d6b8f55c2ffd2f92812ee222eff119081d1c172f76f89c9bc5e87757de8` | 10 model features + 4 `optional_rule_features` |
| `data_collection/sensors_manager.py` | `ed606bacae710f9aa4b02aa3d6985f4ae1f5861f79d27963d11315ac7d2557d` | `process_reading()`, `_extract_source_value()`, conflict detection |

The 15-channel vocabulary is **not** a REST contract. It is defined in the
F04 main-node simulator (`iot/f04_main_node.py`, SHA-256
`84adfdad779e56b34f7a856575dc3ff7304a7adfbb638d7ece75033da54dca28`) and
documented in `docs/M3/central_integration/evidence/f04/cp03-continuous-device-lifecycle/06_G3_MAIN_NODE_SIMULATOR.md`
(SHA-256 `5786b51bbd7424f29f8ff57dbf13a33132efd5febe62542d544a409fb343e28f`).
See `P3_01_DISCOVERY_REPORT.md` §5 for the channel-by-channel reconciliation.

## 7. Journey definitions

| Source | SHA-256 | Content |
|---|---|---|
| `config/workflow_graph.json` | `1ff2c55ce6beb966ebb9bf534066628e8c582ef8c1b69b3b43f03ed42512c49e` | 6 plans keyed `<environment>:<scenario>` |
| `config/crop_models.json` | `6963a26342df6f1d1cab41a0a7889be4f399820d97057954d9560ff8851104f3` | 2 climate-model crops (tomato, cucumber) |
| `config/profiles_dynamic_draft.json` | `6735d608b57f9e5c6e74c9dc8b93bcb1137e20615176625c43995b93901a5539` | 20 crop profiles (18 active + wheat/maize archived) |
| `services/preplanting_service.py` | `c0f0d0ab089bf4570556542c17a6d6aa7d11c1aa3ea42205d08c5ff6cc3f47f4` | `evaluate_preplanting()` |

## 8. F01 / F02 / F03 acceptance semantics

| Source | SHA-256 | What it establishes |
|---|---|---|
| `docs/M3/M3_F_F01_OWNER_BASELINE_ACCEPTANCE.md` | `dfb808fe117056b70d5430643cd69ecb64391b9fc6c83b53a73956658a27bfe6` | Gate A accepted as offline structural baseline; transport/security/commissioning explicitly not authorized |
| `docs/M3/M3_F_F02_B3_1_BOUNDED_OWNER_ACCEPTANCE.md` | `31637e5ea57b14de40b990427af021a7765ee1149af60d55384b034982bedb87` | Bounded synthetic reference mathematics accepted; not physical calibration |
| `docs/M3/M3_F_F02_B3_2_S1_OWNER_ACCEPTANCE.md` | `363849e1fb875bcc66cefc19f575102836d12b56aab9cf62c9cb90bddef6b34a` | S1 software compatibility accepted; S2 authorized |
| `docs/M3/M3_B_DISEASE_RULE5_INTEGRATION.md` | `9bf4bb8af27add80330ad3187a17cc835201ea24d7c8e01ad26184b0186fce28` | Disease/Rule 5 contract semantics, fail-closed HTTP behavior |

These records describe acceptance at **other** commits. They are not re-run and
are not used to upgrade any capability status in this checkpoint.

## 9. F04 development evidence

| Source | SHA-256 | Content |
|---|---|---|
| `…/f04/cp02-secure-broker/00_FINAL_DISPOSITION.md` | `6fd54325fcec060d7bb6c9cb54877a6e53e4ddcb721540224aff3c8de61ca7e3` | CP02-R1: publication withheld; 33/33 mutants killed; H3 caveat |
| `…/f04/cp02-r2-trusted-publisher/00_FINAL_DISPOSITION.md` | `6d77afdd803a4950101b3b3ae7de31ef2db40661a7ded1b0d25abcca7097148c` | CP02-R2: broker-derived publisher identity; published to `arena/b7904c38-agrisence` |
| `…/f04/cp03-continuous-device-lifecycle/06_G3_MAIN_NODE_SIMULATOR.md` | `5786b51bbd7424f29f8ff57dbf13a33132efd5febe62542d544a409fb343e28f` | G3: 15-channel vocabulary, four forbidden conversions refused |
| `…/f04/cp03-continuous-device-lifecycle/08_G5_CAMERA_NODE.md` | `b37e5c152a3a5e847d31fe79dd1ee12766ac60a1b78dcc63c4816b82d249dea0` | G5: camera node; capture admission blocked |
| `…/f04/cp03-continuous-device-lifecycle/10_G7_PUMP_AND_WINDOWS.md` | `ff9ff364112a7b1ffd1a8353a4ae35a01df1b6f744fcce19909572cf6201f4d9` | G7: pump lifecycle and independent windows A/B |
| `…/f04/cp03-continuous-device-lifecycle/11_G8_QUALIFICATION.md` | `137063a5071ab3b440ff0fb83fa9fa74bab11dfa0690a43307c11d3187f6a657` | G8: 3 of 4 canonical identities reproduced; GLVND blocked |

These are **development checkpoints**, not acceptance. Their statuses
(`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`,
`FULL_RUNTIME_QUALIFICATION_PENDING=true`) are carried forward verbatim and
are not upgraded here.

## 10. A4 prototype (immutable A4 commit)

A4 is **absent** from the P3 base (`git ls-tree -r HEAD -- …/docs/M3/parallel/A4`
→ 0 entries), so it was extracted read-only from
`40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9` into a private scratch directory.
Source bytes were preserved; no A4 file was merged or cherry-picked.

| A4 file | SHA-256 | Bytes |
|---|---|---|
| `docs/M3/parallel/A4/gui-prototype/index.html` | `845202587775910a26a813e9459894a937a18c1a627691c0afd7f977ea98af76` | 6,926 |
| `docs/M3/parallel/A4/gui-prototype/styles.css` | `0f3cbc6839e1b8dafcf080a7c5022c368266a0538d3850425e3d35c14a07859d` | 7,646 |
| `docs/M3/parallel/A4/gui-prototype/app.js` | `87ce5f7502001556d2532175e4471fea874a7b294347efd683dad9d6f87a42e3` | 16,577 |
| `docs/M3/parallel/A4/gui-prototype/fixtures/bundle.js` | `c93e6cf0ec4801dbfbd3be745400461c82af3efa276dd89e49624cabb7de5c7b` | 127,581 |
| `docs/M3/parallel/A4/gui-prototype/fixtures/bundle-manifest.json` | `b86c65e1f4d3b5f3bc858a8f07e6ec4412b5c2eb5909dcdb7930536a1ba772fb` | 11,572 |
| `docs/M3/parallel/A4/interface-inventory.json` | not recomputed (217,518 B) | 217,518 |
| `docs/M3/parallel/A4/interface-status-matrix.json` | not recomputed (52,015 B) | 52,015 |
| `docs/M3/parallel/A4/INTEGRATION_PREPARATION_REPORT.md` | not recomputed (29,789 B) | 29,789 |
| `docs/M3/parallel/A4/conformance/check_gui_prototype.py` | not recomputed (14,821 B) | 14,821 |
| `docs/M3/parallel/A4/conformance/tools/gui_smoke_test.cjs` | not recomputed (10,342 B) | 10,342 |

The bundle's own recorded output hash (`c93e6cf0…`) matches the recomputed SHA-256
of the extracted `bundle.js`, confirming byte-preservation through the
`git archive` extraction.

## 11. Historical limitations carried forward

* The checkout was shallow at entry; one deepen was required before
  `HEAD^` was resolvable. No history was rewritten.
* `fastapi`, `pydantic`, `uvicorn`, `httpx` and `pytest` are **not installed** in
  the execution environment (Python 3.11.2). No backend runtime test was
  executed in this checkpoint; backend statuses therefore stop at
  `IMPLEMENTED_NOT_VERIFIED` unless independently evidenced.
* No browser or headless browser binary exists in the environment; browser
  runtime behaviour of the A4 prototype was verified only through the shipped
  Node DOM-stub smoke test (below), not through a real browser.
