# P2 CP01 Fixtures

No positive workflow, disease, model, pump, vent, hardware, authentication, or persistence fixture is promoted in CP01.

The single observed negative request-validation case is preserved in `../../evidence/CP01-runtime-verification.md` and `../../evidence/CP01-evidence.json`: an extra forbidden `WorkflowRequest` property produced HTTP 422 before handler execution, with no climate-buffer change. This is a validation observation, not a reusable positive fixture or evidence of an end-to-end journey.

A4's static fixture files were inspected read-only and verified for manifest size/hash and JSON syntax, but none were copied or re-labelled as P2 fixtures. A4 fixture integrity does not show that a payload is safe, current, authoritative, or accepted against this pinned backend.

Do not add a synthetic success response or fabricate sensor/model values to fill this directory. Future fixtures require a pinned source/version, exact request/response provenance, safety review, and an explicit indication whether they are examples, mocks, simulation-only, or observed runtime evidence. Preserve unavailable/missing measurements rather than guessing conversions.
