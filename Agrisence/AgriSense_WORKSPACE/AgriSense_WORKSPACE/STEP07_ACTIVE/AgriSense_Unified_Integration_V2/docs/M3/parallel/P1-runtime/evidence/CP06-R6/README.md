# CP06-R6 finalization — raw evidence absent

This directory records what survived the CP06-R6 finalization check and the authorized future receipt-retention correction. It does **not** contain the historical R6 stage receipts.

## Identity separation

- Actual recovery execution subject reported for R6: `bf8be024da552d4455674273b5379ebc194d198a`.
- Published source-preservation head fetched and verified: `249cd4a698a706a62ee83fa8f823cf4054ac2a93`, tree `664edad2cd35e9156dcdb6cf864114bb3438e4d6`, direct parent `bf8be024da552d4455674273b5379ebc194d198a`.
- The publication is not the historical runtime execution subject. The current local receipt-retention source is not qualified by the prior R5 execution.

## R6 evidence survival

At the beginning of this directive, `/tmp/p1-cp06-r6-evidence`, the previously reported runtime and broker roots, named preflight files, and controller process logs were absent. The original C11 failure receipt could not be re-read, and its full SHA-256 was not recalculated. No R6 C01–C13 stage receipt, attempt journal, C09 output, C11/C12 detail, C13 receipt, successful exit log, or REUSE journal was recovered. The required `final-verification.json`, `resume-idempotence.json`, and `stage-receipt-retention-gap.json` are deliberately **not** recreated as substitutes.

The previous conversation reported successful cold resume and idempotence with C01–C13 PASS and fingerprint `ef8ab5fca50f0a814f9b421965b49d055d610038ca5a1afeb2005b3254b7f0ec`. Those are retained only as prior narrative claims; this checkpoint has no raw bytes with which to independently verify them or recompute the fingerprint. C11's suspected CONNACK race remains unconfirmed.

## C08/C10 provenance

The R6 successful detailed C08/C10 receipts were not found in the bounded surviving locations. Current R6 installed package metadata and broker/client binaries are unavailable because their roots are absent. The repository lock identifies expected inputs; it does not prove actual acquisition or installation. Do not use CP06-R4 failures or CP06-R5 focused LightGBM work as replacement R6 provenance.

## Receipt-retention correction

`receipt_history.py` preserves exact prior stage and attempt receipt bytes, byte counts and SHA-256, plus a byte-exact `target.json` binding, in exclusive versioned directories before either current receipt is replaced. A partial/corrupt archive or changed target binding blocks subsequent work before receipt replacement. `cold_recovery.py` invokes the history validation and preservation path while holding the existing evidence lock. The focused controls use disposable synthetic receipts only: **8 passed, 0 failed**, including a forced version-collision no-overwrite check. No recovery/resume driver, package installation, broker, or model inference was run in this directive.

## Durable files here

- `evidence-survival-audit.md` — immediate absence check and exact paths checked.
- `runtime-survival-check.json` — target/runtime absence and expected lock values clearly separated from actual measurements.
- `receipt-retention-reconciliation.json` — finite C08/C10/C11/C12/C13 provenance status table.
- `source-publication-readback.json` — authenticated publication identity and source blob readback.
- `receipt-retention-controls.json` — actual synthetic retention-control output.
- `global-manifest-validation.json` — exact global P1 manifest scope and hash validation summary.
- `evidence-manifest.json` — inventory of the six durable audit/control files in this folder; it excludes itself and the post-manifest global validation report.

No actual R6 receipts are claimed or fabricated. P1-04 remains unadjudicated; P1-05 is not started. A6, RT02 and final integration remain General Central residuals.
