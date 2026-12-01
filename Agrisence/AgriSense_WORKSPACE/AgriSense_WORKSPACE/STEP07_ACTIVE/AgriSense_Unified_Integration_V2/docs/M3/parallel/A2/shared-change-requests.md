# A2-CP02 — Shared Change Requests (proposals only; A2 applied NO shared change)

**Checkpoint:** A2-CP02 · **Status of both requests (CP02-R1 central decisions):**
- **SCR-A2-01 → `REJECTED_AS_BLANKET_CONVERSION`** — original proposal retained below for the record; central owner rejected converting `ComponentError` into blanket unavailability typing. **Retained behavior:** `ComponentError` stays a loud 503 (fails safe, never a fabricated success; F02 protection unchanged within tested scope). **Dependent owner:** central API/workflow owner (no A2 action).
- **SCR-A2-02 → `DEFERRED_TO_CENTRAL_API_COMPATIBILITY_REVIEW`** — original proposal retained below; any structured-error change must be **additive/versioned** (e.g., an optional `code` field or versioned error envelope) so existing `{"detail": ...}` clients keep working unchanged. **Dependent owner:** central API compatibility review + Flutter consumer; A2 applies nothing.
**A2 production edits performed:** NONE (deny-by-default write ownership; `agrisense/api.py`,
`api/unified_workflow.py`, `agrisense/rules_bridge.py`, `agrisense/rule5_guidance.py`,
`agrisense/component_registry.py`, `agrisense/registry.py`, `agrisense/model_lifecycle.py`
all read-only for this checkpoint).

Template per request: *17-field structure* → ID, title, requester, owner(s), source checkpoint,
exact reproduction, observed behavior, expected behavior (proposal), affected symbols +
fingerprints, affected tests, protected artifacts touched (none), schema/transport impact,
cross-lane dependency, risk of applying, risk of NOT applying, proposed patch sketch,
verification plan, status, decision required from.

---

## SCR-A2-01 — Type guidance-component state failures as explicit unavailability

1. **ID:** SCR-A2-01
2. **Title:** `ComponentError` from Rule5/guidance component state is a plain HTTP 503 instead of typed `DiseaseComponentUnavailable`
3. **Requester:** A2 lane (CP02 S4-F02 follow-up observation)
4. **Owners:** central API owner (`agrisense/api.py`), integration owner (`api/unified_workflow.py`), component-registry owner
5. **Source checkpoint:** A2-CP02, ledger OB-10/OB-12, finding F02 residual observation
6. **Exact reproduction (no production change):**
   ```text
   # sandbox component registry with guidance artifact pinned to wrong sha, then:
   POST /api/v1/disease/predict  (crop_type=tomato, setting=greenhouse, valid synthetic JPEG,
                                  model-execution seam replaced with deterministic canned result
                                  — see tests_disease/test_parallel_s4_rule5_guidance.py
                                  ::test_guidance_component_checksum_failure_is_explicit_unavailable)
   -> 503 {"detail": "Component checksum mismatch: components/rule5_guidance/integrated_v1_6/guidance.json"}
   Missing artifact variant -> 503 {"detail": "Missing component artifact: agrisense/rule5_guidance.py"}
   ```
   Integrated path: `monitor_with_optional_image` catches `HTTPException` and re-raises anything
   that is not `DiseaseComponentUnavailable` (source `api/unified_workflow.py`, fingerprint
   `d23808a6b93e9cffe177cae64c07668d3745e82e31de7592cca7e81ffed0029b`), so the workflow returns
   hard 503 instead of `monitoring_partial_disease_unavailable`.
7. **Observed behavior:** loud failure on both entry points (never a fabricated success) — but the
   *availability classification* differs from `ModelUnavailable`, which degrades the workflow
   explicitly with `disease_monitoring.prediction=None` + reason.
8. **Expected behavior (proposal):** component-state unavailability (missing/corrupt guidance or
   rule artifact) should raise `DiseaseComponentUnavailable(503, str(exc))` (or a sibling typed
   exception the workflow also degrades on), OR the current fail-closed hard-fail should be
   documented as the intentional contract for advisory-component loss.
9. **Affected symbols:** `agrisense/api.py::disease_predict` except-clause
   (`4142d3052fd316f243e6c303075781fdee6682801eb7edea9cb397b638d0c8b4`),
   `api/unified_workflow.py::monitor_with_optional_image` (`d23808a6…`),
   `agrisense/component_registry.py::verified_artifact` (`44b52c08a542704fc9c9f2a50209c03baa97369f915da7f83661a97000bcc7f3`).
10. **Affected tests:** proposed additions would live with the workflow contract tests (owner-run);
    A2 coverage: `tests_disease/test_parallel_s4_rule5_guidance.py` (route side),
    `tests_disease/test_parallel_s4_integration_seams.py` (classification matrix).
11. **Protected artifacts touched:** NONE.
12. **Shared API schema / camera transport impact:** none (response status stays 503; only typing
    of the exception — and optionally the degraded-workflow branch condition — changes).
13. **Cross-lane dependency:** unified-workflow semantics (A1/central) — A2 must not patch.
14. **Risk of applying:** clients that pattern-match today's 503 detail strings could see a
    different detail/shape if the typed exception adds a code field.
15. **Risk of NOT applying:** a genuine loss of the advisory component makes whole-monitoring
    requests fail where the documented optional-component model would degrade; inconsistency may
    confuse integrators. Safety impact low (current behavior fails safe).
16. **Proposed patch sketch (NOT applied):** in `disease_predict`, add
    `except ComponentError as exc: raise DiseaseComponentUnavailable(503, str(exc)) from exc`
    before the generic `HTTPException(503, str(exc))` handler, and extend the workflow's
    degradation condition to the same exception family; OR add a docstring/contract note
    declaring hard-fail intentional.
17. **Verification plan:** extend the F02 matrix with the ComponentError case asserting
    `monitoring_partial_disease_unavailable` (if typed) or documenting hard-fail (if kept);
    rerun `tests tests_disease`. **Status: `REJECTED_AS_BLANKET_CONVERSION` (central decision,
    CP02-R1)** — blanket conversion rejected; loud hard-fail retained as the accepted behavior;
    no A2 production edit; dependent owner: central API/workflow owner.

---

## SCR-A2-02 — Machine-readable error classification on disease-route 503s

1. **ID:** SCR-A2-02
2. **Title:** unavailable / contract / internal failures on `POST /api/v1/disease/predict` are
   distinguishable only by free-text `detail`
3. **Requester:** A2 lane (CP02 S4-F02/F03 fault battery)
4. **Owners:** central API owner (`agrisense/api.py`)
5. **Source checkpoint:** A2-CP02, ledger OB-01
6. **Exact reproduction:**
   ```text
   fault battery (tests_disease/test_parallel_s4_tomato_model.py ::test_fault_*):
     ModelUnavailable            -> 503 {"detail": "<exact reason>"}            (DiseaseComponentUnavailable)
     PredictionContractError     -> 503 {"detail": "Model reported a different version than the registry"}
     RegistryError (bad digest)  -> 503 {"detail": "Artifact SHA-256 mismatch: <rel>"}
     RuntimeError (internal)     -> 503 {"detail": "Model inference failed; check server logs and checkpoint compatibility"}
   All four share HTTP 503; three share the default {"detail": ...} body shape.
   ```
7. **Observed behavior:** status code alone cannot separate "model unavailable" (degradable) from
   "contract violated" (caller bug) from "internal defect" (operator attention); clients must
   string-match `detail`.
8. **Expected behavior (proposal):** structured body for disease errors, e.g.
   `{"error": {"code": "DISEASE_COMPONENT_UNAVAILABLE" | "DISEASE_CONTRACT_VIOLATION" |
   "DISEASE_INTERNAL_ERROR", "message": ...}}` while keeping HTTP semantics unchanged
   (503/503/503 or 503/503/500 if the owner prefers 500 for internal).
9. **Affected symbols:** `agrisense/api.py::disease_predict` except-chain
   (`4142d3052fd316f243e6c303075781fdee6682801eb7edea9cb397b638d0c8b4`).
10. **Affected tests:** A2 fault battery asserts today's exact strings — would need coordinated
    update if the shape changes (owner-run; A2 tests are additive and read-only to production).
11. **Protected artifacts touched:** NONE.
12. **Shared API schema impact:** YES if applied — Flutter client contract change → central
    milestone, not A2.
13. **Cross-lane dependency:** Flutter consumer + workflow wrapper.
14. **Risk of applying:** client coordination cost; breaking change for string-matching callers.
15. **Risk of NOT applying:** integrators may misclassify 503 causes; S4 evidence already
    documents the exact strings, so impact is ergonomic, not safety.
16. **Proposed patch sketch (NOT applied):** custom `HTTPException` subclass with `code`
    attribute + exception handler serializing `{"error": {"code", "message"}}`; keep
    `DiseaseComponentUnavailable` behavior identical (workflow typing depends on the class).
17. **Verification plan:** contract tests for all three codes + full regression + Flutter
    consumer review. **Status: `DEFERRED_TO_CENTRAL_API_COMPATIBILITY_REVIEW` (central
    decision, CP02-R1)** — if ever applied, must be ADDITIVE/VERSIONED and preserve existing
    `{"detail": ...}` clients byte-for-byte; dependent owner: central API compatibility review
    + Flutter consumer; A2 applies nothing.

---

## Explicit non-requests

- No shared documentation/audit correction is requested from A2 (A1 owns shared corrections).
- No camera-transport, persistence, Flutter, firmware, or actuation change is proposed.
- No protected scientific artifact, threshold, registry active-selection, or rule logic change
  is proposed or applied.
