# A2-CP02 C1 — Disease Compatibility Contract Ledger

**Lane:** A2 · **Checkpoint:** CP02 bounded independent S4 implementation
**Baseline:** `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (immutable source `parallel/s4-disease-compatibility`)
**Class:** lane-local contract mapping (read-only analysis of production sources; no production file modified)
**Fingerprints:** SHA-256 of each source at CP02 analysis time (see `evidence/raw/source-fingerprints.sha256`).

Legend — **Disposition values (findings):** `CONFIRMED_FIXED` · `CONFIRMED_SHARED_CHANGE_REQUEST` ·
`NOT_REPRODUCED_WITH_EVIDENCE` · `EXISTING_CONTRACT_ALREADY_PROTECTS` · `BLOCKED_WITH_EXACT_REPRODUCTION`.
For obligations that are not findings, the disposition states the verified contract status.

---

## 1. Producer ↔ consumer matrix (direction of every contract)

| # | Producer (writes the contract) | Artifact / output | Consumer (reads/enforces it) | Direction check |
|---|---|---|---|---|
| P1 | `agrisense/images.read_upload` | decoded PIL image + `image_validation` info dict | `agrisense/api.disease_predict` (standalone route) and, indirectly, `unified_workflow.monitor_with_optional_image` via `disease_predict` | producer→consumer: route only maps `InvalidImage`→422; info dict passed through verbatim (keys `valid/original_width/original_height/oriented_width/oriented_height/format/warnings/note`) |
| P2 | `agrisense/registry.select_model` | `(version_key, entry)` or `ValueError`/`RegistryError` | `agrisense/adapters.predict`, `agrisense/api.disease_predict`, `rules_bridge._rule5_classes` | route maps `ValueError|RegistryError`→422; adapters raise into route's 503 tier; no silent fallback anywhere (negative keys rejected) |
| P3 | `agrisense/registry.ensure_artifact` | re-hashed artifact path or `RegistryError('Artifact SHA-256 mismatch…' / 'Missing artifact…')` | `TomatoAdapter/CucumberAdapter/PythonPluginAdapter.__init__` (via `get_adapter`) and `model_lifecycle._validate_entry/preflight` | producer→consumer: mismatch aborts adapter construction before any weights load; route maps `RegistryError`→503 with exact detail |
| P4 | `agrisense.adapters.predict` | validated prediction dict (`status/predicted_class/rule_label/confidence/raw_*/model_version/model_registry_key/model_release_status`) | `agrisense/api` route envelope `prediction`; `rules_bridge.evaluate_disease_prediction` (`rule_5`) | producer→consumer: only `classified|inconclusive` outputs leave `predict`; inconclusive normalizes to `predicted_class=None, confidence=0.0, rule_label=None` — consumer never sees unvalidated class/confidence |
| P5 | `adapters.get_adapter` (lru_cache keyed `(crop, version, weights_sha256)`) | adapter instance | `adapters.predict` (every call re-reads registry, passes CURRENT digest) | consumer→producer: digest change ⇒ cache miss ⇒ fresh construction that re-verifies all artifacts; mismatch ⇒ `RegistryError('Registry changed during adapter load')` when the cached-key digest disagrees with the registry entry |
| P6 | `models/cucumber/v1/inference.CucumberHybrid` (frozen policy) | pipeline output `{predicted_class, confidence (percent ×100 round 2), status:'accepted', model_version}` + `predict_batch_with_debug` debug dict | `CucumberAdapter.predict` (normalizes percent→probability, adds `fusion_prediction` provenance) | producer→consumer: adapter divides by 100 and rounds to 6 dp; debug labels (`full_prediction/roi_prediction/roi_label/fusion_prediction`) are the branch evidence surface |
| P7 | `agrisense.rules_bridge.evaluate_disease_prediction` | result with injected authority flags (`automatic_treatment=False`, `guidance_only_no_actuation=True`, `diagnosis_confirmed=False`, `agronomist_approved=False`, `input_compatibility=legacy_consumer_disposition()`) and `guidance_status` ladder | `agrisense/api.disease_predict` → HTTP `rule_5`; unified workflow `disease` step; Flutter contract (read-only) | producer→consumer: flags injected on EVERY return path (ok / insufficient / inconclusive / no_classification) — verified by tests on all partitions |
| P8 | `agrisense.rule5_guidance.disease_guidance` | guidance details (`actions`, `guidance_reviewed`, `specialist_confirmation`, `result_type`, reasons text) | `evaluate_disease_prediction` (ladder + authority injection) | consumer wraps producer; `specialist_confirmation = (kind != healthy)` means "confirmation still required", not granted |
| P9 | `agrisense.component_registry` (`active_rule/active_guidance/verified_artifact`) | component entries + verified artifact paths, or `ComponentError('Missing component artifact…' / 'Component checksum mismatch…')` | `rules_bridge`, `rule5_guidance`, `api.rule_evaluate` (`ComponentError`→503) | producer→consumer: bad/missing component state fails loud; NOT typed as `DiseaseComponentUnavailable` (see SCR-A2-01) |
| P10 | `agrisense.model_lifecycle` (`register/preflight/activate`) | immutable registry entries, atomic `_atomic_registry_write`, `MODEL_RELEASE_HISTORY.jsonl` audit, `ReleaseError` | runtime `registry.read_registry` → `select_model` → `get_adapter` (routing) | producer→consumer: activation changes routing only after digest-verified technical smoke; rejected candidates leave registry bytes unchanged (MOD-01) |
| P11 | `agrisense.api.disease_predict` (standalone) | HTTP 200 envelope `{prediction, image_validation, rule_5, limitations[4]}` / 415 / 422 / 503 (`DiseaseComponentUnavailable` subclass vs `HTTPException` detail) | external clients AND `api/unified_workflow.monitor_with_optional_image` (imports the same function) | integrated consumer re-raises every `HTTPException` that is NOT `DiseaseComponentUnavailable`; degradation shape is `disease_monitoring.prediction=None` + `status=monitoring_partial_disease_unavailable` (see §4, F02) |
| P12 | `unified_workflow.monitor_with_optional_image` | degraded monitoring response or re-raised HTTP error | workflow clients (Flutter) | consumer-side classification: only typed unavailability degrades; contract/internal/415/422 remain loud errors (F02) |

---

## 2. Obligation ledger

### S4-OB-01 — Standalone route `POST /api/v1/disease/predict`
- **Source/symbol:** `agrisense/api.py` · `disease_predict`
- **Fingerprint:** `4142d3052fd316f243e6c303075781fdee6682801eb7edea9cb397b638d0c8b4`
- **Behaviors (verified order):**
  1. `setting` Form default `'greenhouse'`; invalid value → 422 `'setting must be greenhouse or open_field'`.
  2. `select_model(crop_type, model_version)` → `ValueError|RegistryError` → 422 (messages: `'crop_type must be cucumber or tomato'`, `'Unknown model version for <crop>: <v>'`).
  3. Declared MIME gate: `content_type ∈ {image/jpeg, image/png, application/octet-stream}` else 415 `'Content type must be image/jpeg or image/png'`.
  4. Read window `file.read(MAX_FILE_BYTES+1)` then `read_upload` → `InvalidImage` → 422 with the decoder's exact message.
  5. `predict` + `evaluate_disease_prediction` inside one try: `ModelUnavailable` → `DiseaseComponentUnavailable(503, str)` (HTTPException subclass); `RegistryError|PredictionContractError|ComponentError` → `HTTPException(503, str(exc))` (exact contract message); any other `Exception` → logged + `HTTPException(503, 'Model inference failed; check server logs and checkpoint compatibility')`.
  6. 200 envelope `{prediction, image_validation, rule_5, limitations[4]}` — limitations text fixed (experimental/not diagnosis/reviewed=false not approved/no actuation/release status).
- **Test mapping:** `test_parallel_s4_image_validation` (MIME matrix, read-limit seam, validation-vs-internal 500), `test_parallel_s4_tomato_model` (422 negatives, every 503 fault class, envelope), `test_parallel_s4_cucumber_hybrid` (envelope + fault), `test_parallel_s4_rule5_guidance` (rule_5 shape/authority), `test_parallel_s4_integration_seams` (F02 standalone side).
- **Disposition:** contract confirmed by test; no defect found → obligations complete for this symbol.

### S4-OB-02 — `read_upload` decoder contract
- **Source/symbol:** `agrisense/images.py` · `read_upload`
- **Fingerprint:** `fdaf1aa3524050a60a1f8ec078d2028d0ec2d35e93717ca07b8bb37ac0e87f3f`
- **Behaviors:** empty → `'Empty image file'`; `len > 15 MiB` (`MAX_FILE_BYTES=15*1024*1024`) → `'Image exceeds 15 MiB upload cap'`; decoded format ∉ `{JPEG, PNG}` → `'Only JPEG and PNG are supported'`; `w*h > 20_000_000` → `'Image exceeds 20 megapixel safety cap'`; `min(w,h) < 96` → `'Image too small to process reliably (minimum 96 pixels on each side)'`; decode failure → `'The uploaded image cannot be decoded safely'` (re-raises `InvalidImage` unchanged). EXIF transpose applied; output forced `RGB`; info dict carries original vs oriented sizes, decoded `format`, warnings list, and the note that validation is **not** disease validity/OOD confidence.
- **Test mapping:** `test_parallel_s4_image_validation` (partitions, boundaries at exactly-96 px and exactly-cap via constant seams, EXIF/grayscale/RGBA/palette, corrupt/truncated/GIF).
- **Disposition:** contract confirmed; F01's 15 MiB envelope is numerically identical to the F01 camera envelope but independently verified here (both the route read window and the decoder cap are exercised).

### S4-OB-03 — `image_guidance`
- **Source/symbol:** `agrisense/images.py` · `image_guidance`
- **Fingerprint:** same file as OB-02.
- **Behaviors:** unsupported crop → `ValueError('crop_type must be cucumber or tomato')` (route maps to 422); camera block (`formats ['jpg','jpeg','png']`, `file_limit_mib 15`, `recommendation_only True`); per-crop `model_preprocessing` (cucumber: thumbnail+gray pad, YOLO 640; tomato: direct resize 224); `validated_photo_quality_thresholds=False`.
- **Test mapping:** `test_parallel_s4_image_validation::test_image_guidance_contract_documented`.
- **Disposition:** contract confirmed.

### S4-OB-04 — `select_model` / `ensure_artifact`
- **Source/symbol:** `agrisense/registry.py`
- **Fingerprint:** `029d485ecf62c5adbb0cfc60ee27be36c07f2c99038bdeb4e66cff496fb67af4`
- **Behaviors:** crop must be cucumber/tomato (`'crop_type must be cucumber or tomato'`); `version=None` → active key; unknown version → `ValueError('Unknown model version for <crop>: <v>')` — **no fallback**; `ensure_artifact` re-hashes on every call (`Artifact SHA-256 mismatch: <rel>` / `Missing artifact: <rel>`).
- **Test mapping:** `test_parallel_s4_lifecycle_cache::test_select_model_no_fallback_and_stable_manifest`, tomato/cucumber digest-mismatch 503 tests, `test_parallel_s4_tomato_model::test_unknown_model_version_fails_closed_422`.
- **Disposition:** contract confirmed.

### S4-OB-05 — `adapters.predict` / `get_adapter`
- **Source/symbol:** `agrisense/adapters.py`
- **Fingerprint:** `5fb718710e293aaffc59c693cfc09caf1f1b259af5b8b53c329aec20e85e65ed`
- **Behaviors:** non-dict → `PredictionContractError('Adapter must return a dictionary')`; status ∉ {accepted,classified,inconclusive} → `'Unexpected adapter status'`; `raw.model_version != entry.version` → `'Model reported a different version than the registry'` (checked before the inconclusive branch); classified: label ∈ classes else `'Unexpected <crop> prediction class: …'`; confidence bool/non-finite → `'Invalid model confidence'`, percent÷100 or probability passthrough, out of 0..1 → `'Confidence out of range'`, `round(conf,6)`; inconclusive → normalized `{predicted_class:None, confidence:0.0, rule_label:None}` with `raw_*` passthrough; cache key `(crop, version, weights_sha256)` + `'Registry changed during adapter load'` digest gate; every `predict` call re-reads the registry.
- **Test mapping:** `test_parallel_s4_tomato_model` fault battery (7 classes), `test_parallel_s4_cucumber_hybrid` wrong-version fault, `test_parallel_s4_lifecycle_cache` F04 cache tests.
- **Disposition:** F03 → **EXISTING_CONTRACT_ALREADY_PROTECTS** (see §4).

### S4-OB-06 — Tomato adapter (real inference)
- **Source/symbol:** `agrisense/adapters.py::TomatoAdapter` + `model_registry.json` `models/tomato/v1`
- **Fingerprint:** adapters `5fb71871…`; registry `293a96280fc05aacbd3383640ad7ff40878654a10c75a8c222a1ef42f6b2bab8`
- **Behaviors:** `version=tomato-model-v1.0.0-integration`, adapter `tomato_efficientnet_b0`, `confidence_unit=probability`, 10-class order == `class_names.json`, weights sha `b5c498e22a2162f6a6ba84e45a7747426f65f1181325594dc771f0a9fa1184c7` (== on-disk, verified pre-load), `release_status=validation_blocked_development_only`; softmax on CPU; Resize(224,224)+ImageNet norm; adapter status `accepted`; route rule_5 authority flags all false/true as specified.
- **Test mapping:** `test_parallel_s4_tomato_model` (registry identity, REAL direct, REAL route, no-fallback, faults).
- **Disposition:** C3 tomato obligations confirmed with REAL evidence (synthetic input disclosed; no accuracy claim).

### S4-OB-07 — Cucumber hybrid (real inference + fusion branches)
- **Source/symbol:** `models/cucumber/v1/inference.py` (`a78522ba401761ffb8590fd15d5c61f6fb556b543b2c74840ae2d0edc81f4b73`), `frozen_policy.json` (`1e2df3ace0b9f5214b8ce3e8406e56ea8af9099552feb37b20ee3c2144e0a530`)
- **Behaviors:** policy `status=frozen_for_reserved_test`; thresholds conf 0.25 / iou 0.7 / imgsz 640 / margin 0.25 / min_side 4 / temperature 0.53787; detector labels {angular_lesions, anthracnose, healthy, leaf_miner}; fusion default `full_image_classifier`; override iff `roi_label=='anthracnose' AND roi=='Anthracnose'`; confidence = selected-branch softmax ×100 round 2 (percent); `predict` → inconclusive `'Not Supported'`/0.0 only when `read_image` fails; policy/registry/on-disk digests agree (weights `22b80a1570ee…`, detector `15d4399e4f20…`); OOD gates off, `ood_gate_validation_failed=true` disclosed; init re-verifies both artifact shas + implementation.
- **Test mapping:** `test_parallel_s4_cucumber_hybrid` (identity/policy, REAL direct+route+debug, REAL fault path, CONTROLLED ROI filters, CONTROLLED fusion override/disagreement/no-ROI/detector-label, dependency-missing, digest mismatch).
- **Disposition:** C3 cucumber obligations confirmed; branch evidence reported as REAL vs CONTROLLED in `real-inference-evidence.md`.

### S4-OB-08 — `evaluate_disease_prediction` (authority seam)
- **Source/symbol:** `agrisense/rules_bridge.py` (`ad09d321a54b56211b307e5ce7bdad639a370c1227a770ba8ca58c44f32f4a07`)
- **Behaviors:** `guard_consumer_evidence` first; crop/setting validation; `image_ok = (status=='classified' and rule_label)`; guidance via builtin `rule5` (active `integrated_v1_6`); authority flags injected on every path; `guidance_status` ladder `no_classification → inconclusive → not_mapped → provisional_unreviewed → requires_expert_review → available`; provenance (`model_version/model_registry_key/model_release_status/guidance_version`) attached to details.
- **Test mapping:** `test_parallel_s4_rule5_guidance` (all partitions + authority on each).
- **Disposition:** C4 authority obligations confirmed.

### S4-OB-09 — `disease_guidance` (Rule5 advisory)
- **Source/symbol:** `agrisense/rule5_guidance.py` (`013516d5ac3e9cab602456babf24d64d0f86424948552f0cd4e1a5101490c31d`) + guidance JSON `components/rule5_guidance/integrated_v1_6/guidance.json` (sha `31d9f845…` pinned in `component_registry.json` `d40a6374…`)
- **Behaviors:** threshold 0.60 (`DEFAULT_CONF`); `not image_ok` → `'Image is not suitable; retake the leaf photo…'`; class ∉ model list → `'Class is not in the model class list'`; conf < 0.60 → `result_type=inconclusive` + "High confidence alone is not laboratory confirmation"; no mapping → `no_approved_guidance` + `Class '…' has no approved guidance yet`; mapped → `result_type=kind`, `specialist_confirmation=(kind!='healthy')`, `guidance_reviewed=item.reviewed` (all false in this build → never approved).
- **Test mapping:** `test_parallel_s4_rule5_guidance` (supported/healthy/unknown/low/inconclusive/missing-mapping + `evaluate_rule(5)` input contract 422s).
- **Disposition:** C4 advisory partitions confirmed.

### S4-OB-10 — Component registry verification
- **Source/symbol:** `agrisense/component_registry.py` (`44b52c08a542704fc9c9f2a50209c03baa97369f915da7f83661a97000bcc7f3`)
- **Behaviors:** `verified_artifact` requires pinned 64-hex sha, file existence, digest equality → `ComponentError('Missing component artifact: …' / 'Component checksum mismatch: …')`; path escape rejected; active keys: `rule5=integrated_v1_6`, `rule5_guidance=integrated_v1_6`.
- **Test mapping:** `test_parallel_s4_rule5_guidance::test_guidance_component_checksum_failure_is_explicit_unavailable` (+ missing-artifact path observed during sandboxing).
- **Disposition:** contract confirmed; availability-typing nuance → **SCR-A2-01**.

### S4-OB-11 — Model lifecycle (register/preflight/activate)
- **Source/symbol:** `agrisense/model_lifecycle.py` (`dd9591f5ceeaf337b3fe39365641391ae5d607c1419d64c8b06b255be3091be3`)
- **Behaviors:** register refuses duplicate key (`never overwrite versions in place`) and duplicate public version (`unique within each crop`); registration forces artifacts under `models/<crop>/<key>/`, recomputes all digests, forces `release_status=development_only_unvalidated`; preflight re-validates digests + runs technical smoke (`scientific_accuracy_checked=False`); activate = preflight then `_atomic_registry_write` (concurrent-sha re-check → `'Concurrent registry modification; no change made'` BEFORE any write, backup + audit jsonl); no remove/retire/delete API exists.
- **Test mapping:** `test_parallel_s4_lifecycle_cache` (F04 cache/registration/concurrency/manifest sub-obligations; MOD-01/MOD-02 sub-obligations; OBL-prefixed descriptive obligations), `test_parallel_s4_f04_ancillary_lifecycle` (cucumber identity, warm cache, activation/rollback, MOD-09 threaded sub-obligation, MOD-07 surface sub-obligations). Canonical MOD records: `A2_R01_CANONICAL_MOD_MAPPING.md`.
- **Disposition:** see §4 MOD table.

### S4-OB-12 — Integrated workflow seam
- **Source/symbol:** `api/unified_workflow.py::monitor_with_optional_image` (`d23808a6b93e9cffe177cae64c07668d3745e82e31de7592cca7e81ffed0029b`), mount in `api/app.py` (`aae28c6dd1b0b028f24971cb5832bde28fd6c13b9c7b722c297eb4ad72686ce2`)
- **Behaviors:** only `DiseaseComponentUnavailable` degrades → `status=monitoring_partial_disease_unavailable`, `disease_monitoring{status:disease_inference_unavailable, image_received:true, image_validation:'not_established', prediction:None, rule5_guidance:None, reason}`, skipped `disease_model_unavailable`+`rule5_no_prediction`; every other `HTTPException` (415/422/503-contract/503-internal) re-raised; unsupported crop with valid image → explicit `disease_unavailable('No disease model is registered…')`; invalid MIME for unsupported crop → 415 before degradation; missing image → `monitoring_partial_without_image`.
- **Test mapping:** `test_parallel_s4_integration_seams` (F02 matrix: unavailable→degraded, contract→503 not-degraded, internal→503 not-degraded, invalid image→422 not-degraded, bad MIME→415/422 not-degraded, no-image control).
- **Disposition:** F02 → **EXISTING_CONTRACT_ALREADY_PROTECTS** (see §4).

### S4-OB-13 — Python plugin adapter (lifecycle-bound execution)
- **Source/symbol:** `agrisense/adapters.py::PythonPluginAdapter`
- **Behaviors:** requires `implementation` + `implementation_sha256`; `ensure_artifact` on weights (+detector/class_names if present) AND implementation before exec; `create_adapter(entry)` contract; used by lifecycle smoke path.
- **Test mapping:** `test_parallel_s4_lifecycle_cache` (plugin registration, activation smoke, digest re-verification on construction).
- **Disposition:** contract confirmed.

### S4-OB-14 — `POST /api/v1/rules/5/evaluate` input contract
- **Source/symbol:** `agrisense/api.py::rule_evaluate` + `rules_bridge.evaluate_rule`
- **Behaviors:** `RulePayload.setting` default `'greenhouse'`; `RuleInputError|ValueError|RegistryError` → 422; `ComponentError` → 503; other → 500 `'Rule execution failed; see logs'`; rule5 payload checks: prediction object, `predicted_class` text, confidence finite probability (bool rejected), `model_registry_key` text, crop/setting validated first; unknown `status` does not raise but cannot produce classified guidance (falls to `no_classification`).
- **Test mapping:** `test_parallel_s4_rule5_guidance` (`evaluate_rule(5)` unit 422s + route 422 + unknown-status safety).
- **Disposition:** contract confirmed.

---

## 3. Standalone vs integrated comparison (same producer, two consumers)

| Input / fault | Standalone `POST /api/v1/disease/predict` | Integrated `POST /api/v1/workflow/monitor` | Consistent? |
|---|---|---|---|
| Genuine `ModelUnavailable` | 503 detail = exact reason (`DiseaseComponentUnavailable`) | **200** `monitoring_partial_disease_unavailable` + `disease_monitoring.prediction=None` + reason | Yes — typed unavailability is the ONLY degraded path |
| `PredictionContractError` (e.g. wrong version, bad status) | 503 detail = exact contract message | 503 re-raised, NOT degraded | Yes — loud on both sides |
| Unexpected internal `RuntimeError` | 503 `'Model inference failed; check server logs and checkpoint compatibility'` (logged) | 503 re-raised, NOT degraded | Yes — never disguised as success |
| Corrupt/empty/oversize image | 422 with decoder message | 422 re-raised, NOT degraded | Yes |
| Declared MIME unsupported | 415 | 415 (pre-check for unsupported crop; `disease_predict` for supported crop), NOT degraded | Yes |
| Unsupported crop + valid image | 422 (`crop_type must be cucumber or tomato`) | explicit degraded `disease_unavailable('No disease model is registered…')` | Documented difference: workflow treats unregistered crop as absent optional component; standalone fails input validation. Both explicit; no fabricated result |
| Missing image | n/a (file required) | 200 `monitoring_partial_without_image` | n/a |
| Missing/corrupt rule5 guidance artifact | 503 detail `Component checksum mismatch/…` | 503 re-raised (NOT typed unavailability) | Loud both sides; typing inconsistency → SCR-A2-01 |

---

## 4. Finding dispositions (S4-F01..F04) — hypotheses reproduced, not presumed

### S4-F01 — MIME envelope vs decoder contract
- **Hypothesis:** 15 MiB / MIME / decoded-format checks could be conflated or inconsistently enforced.
- **Reproduction:** full declared×decoded matrix (9 partitions) at the real route; boundary seams for the byte cap (exactly-cap accepted by size gate, cap+1 rejected) and pixel cap (exactly-cap accepted, +1 rejected); read window `MAX_FILE_BYTES+1` proven to feed the same decoder cap; EXIF/grayscale/alpha/palette/crop-size partitions at `read_upload`.
- **Result:** both gates are independent and both enforced: declared ∉ {jpeg,png,octet-stream} → 415; decoded ∉ {JPEG,PNG} → 422; declared/decoded mismatch *within* the accepted sets succeeds and the decoded truth is reported in `image_validation.format`. The 15 MiB route window and the 15 MiB decoder cap are the same constant but verified through two distinct code paths (route read vs decoder size check) — no envelope/decoder conflation defect observed.
- **Disposition:** **EXISTING_CONTRACT_ALREADY_PROTECTS**
- **Central decision (CP02-R1):** `S4_F01_LEGACY_DISEASE_API=EXISTING_INDEPENDENT_ALLOWLIST_SEMANTICS_ACCEPTED_BOUNDED_SCOPE` — current allowlist behavior + decoded-format authority + caps preserved; future ESP32-CAM transport requirements documented as future-only (no camera work in A2; MOD-08 centrally owned).
- **Evidence:** `test_parallel_s4_image_validation.py` (18 tests), `evidence/raw/s4-focused-run5.log`.

### S4-F02 — Internal defect treated as optional-component unavailability?
- **Hypothesis:** the integrated workflow might swallow unexpected disease failures into `monitoring_partial_disease_unavailable`.
- **Reproduction:** single seam `agrisense.api.predict` raising `ModelUnavailable` / `PredictionContractError` / `RuntimeError`, exercised through BOTH entry points; plus invalid-image and bad-MIME workflow paths.
- **Result:** degradation fires only for `DiseaseComponentUnavailable` (raised exclusively for `ModelUnavailable`). Contract errors and internal defects re-raise as 503 and are absent from the degraded JSON; invalid image → 422; bad MIME → 415/422. The degraded body carries `disease_monitoring.prediction=None`, `image_validation='not_established'` and an explicit reason — receipt is never presented as validity.
- **Disposition:** **EXISTING_CONTRACT_ALREADY_PROTECTS**
- **Central decision (CP02-R1):** `S4_F02=EXISTING_PROTECTION_ACCEPTED_WITHIN_TESTED_SCOPE` — tests extended only where F03/F04 required; no production edit.
- **Evidence:** `test_parallel_s4_integration_seams.py` (6 tests).
- **Residual observation:** guidance-component state errors (`ComponentError`) are loud 503s but not typed as unavailability → SCR-A2-01, now **REJECTED_AS_BLANKET_CONVERSION** by central decision (does not weaken F02: still never a fabricated success; see `shared-change-requests.md`).

### S4-F03 — Inconclusive/malformed adapter outputs bypass validation?
- **Hypothesis:** confidence/version/provenance checks might be skipped on the inconclusive branch.
- **Reproduction:** fault battery through the real `adapters.predict` consumer: wrong version, invalid status, unknown class, NaN/bool/out-of-range confidence, non-dict output — plus inconclusive normalization checks.
- **Result:** `model_version` equality and `status` membership are validated BEFORE the inconclusive branch (missing/wrong version = contract error, never a KeyError); classified-only checks (label membership, confidence range) are correctly skipped for inconclusive because the output normalizes `predicted_class=None, confidence=0.0, rule_label=None`; `model_registry_key`/`model_release_status` are set from the registry, not from raw output; Rule5 receives `image_ok=False` → `no_classification` (no fabricated guidance). No bypass of any *applicable* validation found.
- **R1 finite partitions (CP02-R1, contract derived from actual outputs/registry/HTTP/Rule5):** missing key, None, registered valid label, frozen cucumber sentinel `Not Supported`, empty string, unsupported string, int, bool, list, mapping → all HTTP 200 with exact normalized fields (`predicted_class=null, rule_label=null, confidence=0.0`) and `raw_predicted_class` echoed as provenance only; raw confidence (NaN/string/-1/1e9/None/true) intentionally DISCARDED → 0.0 (no raw-confidence field in contract); non-finite label and non-serializable label → actual HTTP 500 (lenient client; loud response-serialization failure, never fabricated success); wrong/missing `model_version` → 503 contract error; invalid `status` → 503; non-dict raw → 503; integrated consumer: serializable malformed stays advisory with honest inconclusive payload, non-serializable → 500; Rule5 `guidance_status=no_classification`, `automatic_treatment=False`, `diagnosis_confirmed=False`, no actions on every partition.
- **R2-C correction (CP02-R2, central `S4_F03=AUTHORIZED_BOUNDED_CONTRACT_CORRECTION`):** the exposed raw label is now validated BEFORE serialization — permitted = missing key, None, a string in the selected entry's `classes`, or the cucumber-only `Not Supported` sentinel (derived from `adapter_type=='cucumber_hybrid_v1'` AND the registered implementation actually containing the sentinel; tomato/python-plugin entries reject it); unsupported/empty string, int, bool, list, dict, non-finite and non-serializable values raise `PredictionContractError` → HTTP 503 standalone AND integrated (contract errors are never degraded), with no coercion/silent-None; envelope and raw-confidence discard unchanged; classified path untouched. Eight-condition justification: `A2_R2_F03_EIGHT_CONDITIONS.md`. Historical R1 200/500 results remain historical facts, never re-attributed.
- **Disposition:** R1: **EXISTING_CONTRACT_ALREADY_PROTECTS** (evidence-backed; no production edit) → R2: **AUTHORIZED_BOUNDED_CONTRACT_CORRECTION — COMPLETED** in `bd633a7af140ff595eaad9b0fd1529d7971b62a7` (`agrisense/adapters.py` only, +15 lines).
- **Evidence:** `test_parallel_s4_tomato_model.py` fault tests, `test_parallel_s4_rule5_guidance.py` inconclusive partition, **`test_parallel_s4_f03_inconclusive_partitions.py` (29 tests after R2-C)**, `evidence/raw/r1-s4-guarded-129.log`, `evidence/raw/r1-focused-disease.log`, `evidence/raw/r1-full-regression.log` (R1 historical); R2: `evidence/raw/r2c-f03-focused.log` (29 passed), `evidence/raw/r2-full-regression.log` (6350 passed/1 skipped, exit 0), `evidence/junit-full-regression-r2.xml` (6351/0/0/1) (the original `/tmp` F03/F04 development-run logs `f04-run1/2/3.log` were destroyed in the pause-time tmp wipe — retrieval outcome and equivalents recorded in `A2_R1_DB_INCIDENT.md` §8; no command/log is fabricated).

### S4-F04 — Adapter cache missing detector/class_names/implementation digest → stale reuse?
- **Hypothesis:** cache keying on weights digest alone could serve stale detector/class code.
- **Reproduction:** cache identity tests (hit requires identical `(crop, version, weights_sha256)`; different digest = different key = fresh construction that re-verifies artifacts and fails loudly on mismatch); per-call registry re-read test (digest change ⇒ miss ⇒ construction-time `Artifact SHA-256 mismatch`); lifecycle rules test (in-place overwrite refused, duplicate public version refused ⇒ artifact change must mint new key/version ⇒ new cache key); MOD-01 rejected-candidate test (active preserved, registry bytes unchanged).
- **Result:** stale reuse cannot occur through the supported lifecycle: registration is immutable and versioned, activation re-validates all digests + smoke before routing changes, `predict` re-reads the registry every call and passes the current digest, and every construction re-verifies ALL declared artifacts (weights, detector, class_names, implementation) via `ensure_artifact`/implementation pinning. The absence of detector/class_names/implementation digests from the cache *key* is compensated by construction-time verification of exactly those files. Residual risk limited to out-of-contract manual registry edits (protected by repo/manifest integrity, disclosed).
- **R1 completion (CP02-R1):** cucumber detector identity verified through sandbox copies (valid unchanged identity re-verified; wrong detector digest refused at registration; artifact-mismatch refused at ensure; originals untouched); warm-cache sequence (cold → same-identity hit → compatible new version rebuild → changed-identity routing → rejected mismatch without stale reuse; external-mutation probes labeled as isolated-copy probes, no continuous warm-cache rehash claim); activation proof (frozen route + envelope → PLUGIN-labeled candidate activation + actual candidate routing → rejected activation preserving selection → supported rollback → REAL frozen inference after rollback + post-rollback client response; no unrelated fallback; Rule5 advisory); bounded genuine-thread version-consistency during activation/rollback (no MOD-09 acceptance claim; deterministic SHA pre-write rejection recorded separately).
- **Disposition:** **EXISTING_CONTRACT_ALREADY_PROTECTS**
- **Evidence:** `test_parallel_s4_lifecycle_cache.py` (8 tests, R01-renamed), **`test_parallel_s4_f04_ancillary_lifecycle.py` (13 tests)**, focused runs `evidence/raw/r1-s4-guarded-129.log` (129) and `evidence/raw/r1-focused-disease.log` (214/1) — the referenced `s4-r1-focused.log` never existed under that name (corrected R2; original name was a tmp-only working log, lost).
- **Accepted F04 limitations (central `S4_F04=EXISTING_LIFECYCLE_PROTECTION_ACCEPTED_WITH_EXPLICIT_LIMITATIONS`; not reopened):** thread tests observe `select_model` only — complete in-flight inference consistency is NOT established; observation of both versions is not guaranteed by current final assertions; thread exception capture is limited; restart safety is outside the bounded proof; continuous warm-cache tamper detection is NOT established (construction-time verification only). No further F04 investigation, concurrency architecture, lifecycle redesign or rehashing performed.

### MOD-01..MOD-12 dispositions (corrected per canonical V4 table — R01)

**The CP02-era MOD-01..07 table below this line has been WITHDRAWN and replaced.** The canonical MOD definitions live in V4 §4.2.5 (lines 180–191); the full 11-field records for MOD-01..12 are in **`A2_R01_CANONICAL_MOD_MAPPING.md`** (this directory). Corrected headline mapping (disease side only; no system-wide MOD acceptance):

| MOD | Canonical concern (frozen) | Disposition (closed set) |
|---|---|---|
| MOD-01 | register with digests; wrong digest reject | `DISEASE_SIDE_SUB_OBLIGATION_VERIFIED` (6 tests) |
| MOD-02 | activation → routing → rollback | `DISEASE_SIDE_SUB_OBLIGATION_VERIFIED` (4 tests) |
| MOD-03 | R1–R5 reviewed candidate versions / checksum / selection / rollback | `PARTIAL_APPLICABLE_PROOF` (rule-lifecycle sub-obligations via pre-A2 accepted `test_component_lifecycle_v1_5.py`; disease MODEL lifecycle EXCLUDED; reviewed-version governance central) — **≠ joint tomato/cucumber atomicity; ≠ Rule5-advisory-only; ≠ disease model activation** |
| MOD-04 | rule graph | `NOT_APPLICABLE_WITH_REASON` — **≠ adapter-cache rollback** |
| MOD-05 | sensor calibration | `NOT_APPLICABLE_WITH_REASON` — **≠ concurrent registry writing** |
| MOD-06 | optional sensor suspension | `NOT_APPLICABLE_WITH_REASON` — **≠ manifest consistency (that is a MOD-12 sub-property)** |
| MOD-07 | refused removal of active/rollback/referenced + safe retirement | `PARTIAL_APPLICABLE_PROOF` — **≠ mere absence of remove functions** (absence is only the surface sub-property) |
| MOD-08 | transport adapter | `NOT_APPLICABLE_WITH_REASON` (F01 documents future ESP32-CAM transport as future-only) |
| MOD-09 | concurrent activation / in-flight / rollback / restart | `PARTIAL_APPLICABLE_PROOF` (threaded version-consistency sub-obligations + deterministic pre-write rejection; **no MOD-09 acceptance claim**) |
| MOD-10 | missing dependency fails closed | `DISEASE_SIDE_SUB_OBLIGATION_VERIFIED` (disease slice) |
| MOD-11 | permission/simulation vs physical | `DISEASE_SIDE_SUB_OBLIGATION_VERIFIED` (disease-side authority flags; **Rule5 advisory alone ≠ MOD-11**) |
| MOD-12 | stable integration snapshots | `DISEASE_SIDE_SUB_OBLIGATION_VERIFIED` (envelope + manifest snapshots; unrelated surfaces central) |

**Withdrawn CP02 claims (R01 corrections, retained here only as a correction trail):** "MOD-03 = joint tomato/cucumber atomicity", "MOD-04 = rollback reuses stale adapters", "MOD-05 = concurrent registry write", "MOD-06 = manifest/version consistency", "MOD-07 = absence of removal API", and the EXISTING_CONTRACT_ALREADY_PROTECTS pseudo-dispositions on MOD rows — all replaced by the canonical records above. Concurrent activation evidence is recorded under MOD-09 sub-obligations; stable client-envelope/integration snapshots under MOD-12.

**No `CONFIRMED_FIXED` / `CONFIRMED_SHARED_CHANGE_REQUEST` / `NOT_REPRODUCED_WITH_EVIDENCE` / `BLOCKED_WITH_EXACT_REPRODUCTION` dispositions arise for F01–F04: all four hypotheses were actively reproduced and the existing contract protected the behavior in every partition.** Two non-blocking observations were filed as SCR proposals in `shared-change-requests.md` (availability typing + error-code distinguishability); neither is a reproduced safety defect.

---

## 5. Producer↔consumer gaps / SCR index

| ID | Gap | Evidence | File |
|---|---|---|---|
| SCR-A2-01 | `ComponentError` (guidance component missing/corrupt) → plain 503, not typed `DiseaseComponentUnavailable`; workflow therefore hard-fails instead of explicit degraded monitoring (fail-safe but inconsistent with ModelUnavailable handling) | sandbox corrupt-guidance repro in `test_parallel_s4_rule5_guidance::test_guidance_component_checksum_failure_is_explicit_unavailable` (route side) + workflow classification code path | `shared-change-requests.md` |
| SCR-A2-02 | Response bodies distinguish unavailable vs contract vs internal only via free-text `detail`; no machine-readable error `code` on plain `HTTPException` responses | fault battery details captured in `s4-focused-run5.log` | `shared-change-requests.md` |

Neither SCR requires an A2 production patch. **Central decisions (CP02-R1):** `SCR_A2_01=REJECTED_AS_BLANKET_CONVERSION`; `SCR_A2_02=DEFERRED_TO_CENTRAL_API_COMPATIBILITY_REVIEW` (additive/versioned structured-error proposal preserving existing clients — see `shared-change-requests.md`). `agrisense/api.py` and workflow remain A2-read-only.
