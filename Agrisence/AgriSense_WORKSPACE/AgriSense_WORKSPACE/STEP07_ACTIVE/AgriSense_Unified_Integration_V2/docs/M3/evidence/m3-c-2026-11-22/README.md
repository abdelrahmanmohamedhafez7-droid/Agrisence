# M3-C Evidence — Independent-Review Capture

Captured 2026-11-22 (local UTC). This is the independent-review evidence package
for the corrected M3-C contracts. The self-contained evidence capture file is
`evidence_capture.json`; this README summarizes what it contains.

Everything captured here is produced by actual code paths (`rules/soil_texture.py`,
`rules/nutrition_assessment.py`, `services/preplanting_service.py`,
`api/unified_workflow.py`, `api/app.py`) and actual test suites — no canned
responses, no synthetic outputs.

| File | Scenario |
| --- | --- |
| `evidence_capture.json` | Env identity, changed-file SHA-256s, full/targeted test commands + results, defects A–H reproductions, corrected Case A/B/C classifications, API integration results, counterfactual evidence |

**Note:** These are evidence of implementation behavior, not approval, not a
certification, and not a claim of physical hardware readiness. M3-C requires
independent review and owner approval before any deployment.
