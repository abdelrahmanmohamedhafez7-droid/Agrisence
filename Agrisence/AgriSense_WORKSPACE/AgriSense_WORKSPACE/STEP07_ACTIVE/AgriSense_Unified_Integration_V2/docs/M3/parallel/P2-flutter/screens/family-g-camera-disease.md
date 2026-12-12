# Family G — Camera & Disease

**Machine-Readable Source:** `../design/screen-contracts.json`  
**Production Exposure Approved:** `false` (Development-only interface specification)

## SCR-G01: Camera Capture Request & Pending/Failed Status / طلب التقاط صورة الكاميرا وحالة التنفيذ

- **Purpose:** Initiate or inspect remote camera capture requests (or local image selection) with explicit pending/failed states; ESP32-CAM commissioning is BLOCKED in Wave 1.
- **Route Proposal:** `/disease/capture`
- **Applicable Journeys:** `J3, J6`
- **Feature Availability State:** `PROPOSED_MOCK_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Existing cultivation J3 or J6; active crop selected.
- **Authorization Boundaries:** Proposed G03 camera capture lifecycle; hardware ESP32-CAM currently BLOCKED (not commissioned).
- **Layout & Components:** `AgriPageHeader`, `CameraInferenceStatusCard`, `AgriStatusBanner`
- **Required Inputs:** crop_type, captureMode (camera_request|gallery_upload)
- **Validation & Units:** JPEG/PNG only; camera presence does not imply valid leaf frame.
- **Current Endpoint IDs:** `ep_v1_image_guidance_by_crop_get`, `ep_v1_iot_status_get`
- **Proposed Future Contract IDs (G01–G06):** `G03-CAMERA-CAPTURE-V1`, `G03-CAMERA-CAPTURE-STATUS-V1`
- **Data-to-UI Mapping:** `guidance` -> Crop photography tips; `capture.status` -> requested | pending | captured | failed | blocked
- **User Interactions:** Review framing guidance; Select local image for upload SCR-G02; (G03/Mock) Request ESP32-CAM capture
- **Happy Path:** Displays framing guidance and allows selecting a leaf image (or G03 capture request in mock mode) -> moves to SCR-G02.
- **Required Screen States:**
  - `loading`: Pending capture progress state.
  - `empty`: No capture requests submitted yet.
  - `stale`: Expired capture request marked Stale/Timed Out.
  - `unknown`: Capture status unknown after timeout.
  - `degraded`: Low-light / focus warning guidance.
  - `unsupported`: Remote ESP32-CAM trigger disabled while hardware is BLOCKED (not commissioned).
  - `offline`: Offline Banner; capture/upload disabled.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Capture failed banner + Retry.
- **Accessibility & Localization:** Clear framing guidance in EN/AR; accessible capture/pick buttons >=48dp.
- **Negative Acceptance Tests:** Verify remote camera trigger stays disabled while iot_status.mode=disabled.
- **Definition of Done:** Capture pending/failed/blocked states behave cleanly without simulating photo receipt.

## SCR-G02: Image Upload & Server Receipt Status / رفع الصورة وحالة استلام الخادم

- **Purpose:** Handle multipart leaf image upload and explicitly show 'Uploaded — Server Receipt Only (Not Yet Diagnosed)' before any separate inference runs.
- **Route Proposal:** `/disease/upload-receipt`
- **Applicable Journeys:** `J3, J6`
- **Feature Availability State:** `PROPOSED_MOCK_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Leaf image selected/captured in SCR-G01.
- **Authorization Boundaries:** Strict separation: upload receipt NEVER presents disease diagnosis.
- **Layout & Components:** `AgriPageHeader`, `CameraInferenceStatusCard`, `AgriStatusBanner`
- **Required Inputs:** imageFile (JPEG/PNG), crop_type
- **Validation & Units:** Validate JPEG/PNG MIME, pixel/file limits before upload; EXIF handled server-side.
- **Current Endpoint IDs:** `ep_v1_image_guidance_by_crop_get`
- **Proposed Future Contract IDs (G01–G06):** `G03-IMAGE-UPLOAD-V1`
- **Data-to-UI Mapping:** `upload.receipt_id` -> Receipt ID; `upload.received_at_utc` -> Receipt timestamp; `upload.diagnosis_status` -> Fixed: NOT_DIAGNOSED_RECEIPT_ONLY
- **User Interactions:** Upload image; Proceed to SCR-G03 Inference
- **Happy Path:** Server confirms image receipt; UI displays explicit 'Receipt Confirmed — Inference Pending/Not Started' badge and button to trigger/view SCR-G03.
- **Required Screen States:**
  - `loading`: Upload progress bar (percentage of bytes transferred only).
  - `empty`: No file selected prompt.
  - `stale`: Old receipt warns user before re-running inference.
  - `unknown`: Interrupted upload -> Upload Status Unknown (verify before retry).
  - `degraded`: Corrupt/oversized file rejected client/server-side with exact message.
  - `unsupported`: Unsupported file format (e.g., HEIC/SVG) rejected before upload.
  - `offline`: Upload blocked offline.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Upload failed banner + Retry.
- **Accessibility & Localization:** Explicit bilingual warning: upload receipt is NOT a disease diagnosis.
- **Negative Acceptance Tests:** Verify upload success NEVER renders a disease label or green 'Healthy' diagnosis badge.
- **Definition of Done:** Upload receipt strictly separated from Rule 5/model inference across all states.

## SCR-G03: Rule 5 Inference Lifecycle, Results & Limitations / دورة حياة تحليل الأمراض والنتائج والقيود

- **Purpose:** Execute/inspect disease model inference (tomato/cucumber only; development/validation-blocked caveats) and optional Rule 5 bounded advisory guidance.
- **Route Proposal:** `/disease/inference`
- **Applicable Journeys:** `J3, J6`
- **Feature Availability State:** `CURRENT_SOURCE_BACKED_CANDIDATE` (`production_exposure_approved=false`)
- **Entry Conditions:** Valid uploaded image + supported crop (tomato or cucumber).
- **Authorization Boundaries:** Candidate POST /api/v1/disease/predict & /api/v1/rules/5/evaluate + proposed G03 async job; development-only models (tomato validation-blocked, cucumber external validation pending).
- **Layout & Components:** `AgriPageHeader`, `CameraInferenceStatusCard`, `OperationLifecycleTimeline`, `AgriStatusBanner`
- **Required Inputs:** crop_type, optional disease_model_version
- **Validation & Units:** Only tomato (probability confidence) or cucumber (percent confidence); never run Rule 5 on missing/corrupt image.
- **Current Endpoint IDs:** `ep_v1_disease_predict_post`, `ep_v1_rules_5_evaluate_post`, `ep_v1_models_registry_get`, `ep_v1_guidance_coverage_get`
- **Proposed Future Contract IDs (G01–G06):** `G03-DISEASE-JOB-V1`
- **Data-to-UI Mapping:** `prediction.label` -> Localized class + raw enum; `prediction.confidence` -> Exact unit (percent vs probability); `prediction.model_status` -> Development/validation caveat banner; `rule5.advisory` -> Optional bounded guidance (never prescription)
- **User Interactions:** Run/poll inference; Inspect model caveats & Rule 5 advisory; View SCR-G04 History
- **Happy Path:** Displays model version, confidence with exact unit, validation status banner, and separate bounded Rule 5 advisory.
- **Required Screen States:**
  - `loading`: Inference queued/running timeline.
  - `empty`: No inference run for current receipt yet.
  - `stale`: Older inference marked with capture/model version timestamp.
  - `unknown`: Abstained / inconclusive output renders 'Inconclusive — Specialist Review Recommended'.
  - `degraded`: Tomato v1 carries mandatory 'Validation Blocked — Development Only' banner; Cucumber carries 'External Validation Pending'.
  - `unsupported`: Crops other than tomato/cucumber show Unsupported Disease Model (Rule 5 never runs as fallback).
  - `offline`: Cached prior inference read-only; new inference disabled.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: 422/500 error banner + Retry.
- **Accessibility & Localization:** Distinct icon + text for Abstained, Unsupported, and Development-Only caveats.
- **Negative Acceptance Tests:** Verify unsupported crop does NOT fall back to Rule 5 generic advice.; Verify upload receipt never skips to inferred result.
- **Definition of Done:** Inference lifecycle, confidence unit distinction, and Rule 5 disclaimers verified.

## SCR-G04: Access-Controlled Disease & Image History / سجل صور وفحوصات الأمراض المحمي بصلاحيات

- **Purpose:** Show unit-scoped historical leaf uploads and inference records under G01 access control.
- **Route Proposal:** `/disease/history`
- **Applicable Journeys:** `J3, J6`
- **Feature Availability State:** `PROPOSED_MOCK_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Authenticated G01 session with permission to view unit images.
- **Authorization Boundaries:** PROPOSED_MOCK_ONLY (G01/G03 required); no unauthenticated image history exposure.
- **Layout & Components:** `AgriPageHeader`, `CameraInferenceStatusCard`, `AgriStatusBanner`
- **Required Inputs:** filterStatus (all|receipt_only|advisory|abstained)
- **Validation & Units:** Thumbnails fetched only with valid authorized session; never logged.
- **Current Endpoint IDs:** None
- **Proposed Future Contract IDs (G01–G06):** `G01-IMAGE-HISTORY-V1`
- **Data-to-UI Mapping:** `items[].captured_at_utc` -> Farm-tz timestamp; `items[].receipt_vs_inference` -> Distinct status pill; `items[].model_version` -> Version chip
- **User Interactions:** Filter history; Open item detail SCR-G03
- **Happy Path:** Displays authorized unit disease/image timeline distinguishing receipt-only vs inferred items.
- **Required Screen States:**
  - `loading`: Skeleton history cards.
  - `empty`: No disease image history for this unit.
  - `stale`: Stale list warning.
  - `unknown`: Records lacking inference state labeled 'Receipt Only / Unanalyzed'.
  - `degraded`: Failed thumbnail load renders placeholder without crashing.
  - `unsupported`: Disabled in live Wave 1 until G01/G03 endpoints exist.
  - `offline`: Cached metadata list only (no unencrypted image persistence if disallowed).
  - `unauthorized`: 401/403 blocks image thumbnails completely.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Alt-text / semantic labels for thumbnails in EN/AR.
- **Negative Acceptance Tests:** Verify unauthenticated state never renders cached private farm thumbnails.
- **Definition of Done:** Authorized history gating and receipt-vs-inference distinction verified.
