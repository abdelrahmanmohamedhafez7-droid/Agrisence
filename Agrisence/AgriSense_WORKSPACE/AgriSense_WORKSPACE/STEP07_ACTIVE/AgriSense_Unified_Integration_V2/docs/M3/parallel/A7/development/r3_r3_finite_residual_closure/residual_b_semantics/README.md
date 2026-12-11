# Residual B - mandatory identity binding and real artifact content checks

Central measured the accepted run at `DECLARED_CONTROLS=165`, non-empty required observations `95`,
non-empty semantic rules `26`, **required evidence artifacts `0`**, and **control-specific artifact
checks `0`**. The verifier also accepted an absent identity, because it tested
`cand not in (None, expected)` - absence was read as consent. Both defects are addressed in source
here, and both are measured through the real code paths rather than asserted.

## B1/B2 - identity binding

`ControlResult` now carries `candidate_head`, `candidate_tree`, `run_id`, `invocation_id` and
`parameter_case`, and the recorder copies them from the run context onto **every** record at persist
time. The parameter case is published by the pytest hook from `callspec`, not by the test, so a test
cannot claim a case it did not run. Missing context stays missing: it is never defaulted, because
defaulting would manufacture the binding the verifier exists to check.

`verify_controls` now treats an absent field as a failure (`WRONG_EXECUTION_IDENTITY`) exactly like a
wrong one, and additionally refuses `EXECUTION_IDENTITY_UNBOUND` when no expectation was supplied at
all. The legacy `candidate` alias must still agree when present, so an older record cannot pass by
carrying the new field while contradicting the old one.

## B4 - artifact content

`r3_evidence.py` implements nine content checks - principal, topic identity, payload identity,
boundary decision, journal occurrence, PUBACK, profile, retention, reconnect - selected per control
by `record_type` and `where` filters. The verifier now:

* refuses an artifact path that escapes the run directory (`EVIDENCE_ARTIFACT_OUTSIDE_RUN_DIRECTORY`);
* refuses a required artifact with no declared content check (`EVIDENCE_ARTIFACT_UNCHECKED`);
* refuses an unknown check name rather than skipping it (`EVIDENCE_ARTIFACT_UNCHECKED`);
* refuses content that does not support the claim (`EVIDENCE_CONTENT_UNSATISFIED`);
* records, per artifact, what each satisfied check actually established (`content_scope`).

`PUBACK_135=AUTHORIZATION_REFUSAL`, `PUBACK_16=NO_MATCHING_SUBSCRIBERS` and
`PUBACK_0_DOES_NOT_ESTABLISH_APPLICATION_ADMISSION` remain distinct: the PUBACK check compares the
exact declared code and refuses a forbidden one, so the three can never be substituted.

## What the payload check can and cannot prove

This matters more than the check itself. In the real journal, `raw_b64` holds the **inner**
application payload - the boundary decodes the envelope before recording - so it authenticates
`raw_sha256` and `raw_len` exactly. `observed.payload_sha256` and `observed.payload_len` describe the
*wire* bytes, and the wire bytes are not retained. Hashing the inner payload and comparing it with the
wire digest proves nothing, so the check is arranged never to appear to have done so: the wire values
are required to be present and are explicitly recorded as attested, not recomputed.

Measured on the accepted run: **29/29** inner payloads recompute to their `raw_sha256`/`raw_len`, and
**29/29** envelope `content` digests reproduce `envelope.sha256`. Only 4/29 have a wire digest equal
to the inner digest, which is expected and is exactly why the two are kept apart.

## Evidence in this directory

* `b_identity_and_artifact_controls.json` - 17 controls through the real verifier, each on an isolated
  fixture: 15 refusals with their exact reason codes and 2 positive siblings that must be accepted.
* `real_artifact_content_checks.json` - the same checks applied unchanged to the accepted R3-R2 run.
* `manifest_evidence_coverage.json` - what the manifest now declares, and its honest extent.
* `fixtures/` - the deterministic journal fixture built from the accepted n28 journal.

## Qualification

Only controls whose evidence is produced under a per-control path are declared, so this is a real
subset - one control, five artifact checks - not coverage of all 165 declared controls. No runtime
exists in this session, so no runtime-dependent result is claimed; the accepted run is re-read, never
re-executed.
