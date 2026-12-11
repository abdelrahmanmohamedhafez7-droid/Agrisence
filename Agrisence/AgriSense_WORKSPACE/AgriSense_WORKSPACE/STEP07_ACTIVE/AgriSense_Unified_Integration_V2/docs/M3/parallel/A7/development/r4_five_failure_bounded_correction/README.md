# A7 R4 — bounded correction of the five actual campaign failures

Directive: `A7_R4_FINAL_FIVE_FAILURES_BOUNDED_CORRECTION`. Nothing here is a certification, an
authorization or an authoritative run. FINAL03 remains `certified=false`. Both consumed issuances
(`a7cp01-run.R4-2dce0915-20261210T035726Z-acef25532ef5`, `a7cp01-run.R4-2dce0915-20261210T180340Z-0d8e28dc0377`)
stay consumed and were not reused.

## Observed failures (campaign 2, run `…180340Z-0d8e28dc0377`, TEST_PRODUCER 160 passed / 5 failed)

| # | Selector | Observed | Family |
|---|---|---|---|
| F01 | test_17 `A7-R2R1-G02` | REUSED_PRIOR_OBSERVATION 0, required ≥ 30 | A |
| F02 | test_18 `A7-R2R2-G03C` causal expiry | PUBACK rc 16 / receiver gone | B |
| F03 | test_18 `A7-R2R2-G06` camera ACL | "receiver is not running" | B |
| F04 | test_19 `A7-R2R2-G02` | ACTUAL_EXPERIMENTAL_PRINCIPAL None for `ack` | A |
| F05 | test_19 `A7-R2R2-G04` | previously admitted 0 ≠ 20 | A |

### Family A — missing producer input (F01, F04, F05)
`test_17`/`test_19` reuse the accepted R2 live observations (candidate `a5e26bba`, A7-R2-B:live,
36 cases / 20 admitted, including `ack`) through `A7_PREVIOUS_CONTROLS_JSON`. The producer environment
(`failed_campaign_0d8e28dc0377/producer_env_previous_controls_absent.json`, derived from the campaign's
`producer_spec.json`) never contained that variable, so all 36 reusable rows were NOT_RUN. The required
artifact is committed in the candidate tree:
`development/r2_end_to_end_residual_policy/candidate_a5e26bba_execution/controls.json`
(sha256 `a788bdd8ea4c9cc50ce7b6b78c9817ed39168b6c22c422dc9704b62a7d33a851`, 176813 B, source candidate
`a5e26bbab77b85239baec0049af5759d0f5b05fa`). The manifest/verifier already distinguish reused from live:
the reconciled matrix marks the 36 rows `REUSED_PRIOR_OBSERVATION` attributed to `a5e26bba` and the
live rows `CORRECTIVE_CANDIDATE_OBSERVATION` attributed to the executing candidate
(`focused_after_b7ce7bb1/g02_reconciled_matrix.json`).

### Family B — receiver control socket path exceeds `sun_path` (F02, F03)
`<run root>/subjects/<subject>/boundaries/<name>/control.sock` is 117 bytes under the campaign run id (125 bytes under the engineering BEFORE run id); the
kernel limit is 107. `Boundary.serve_control` bound it directly and raised `OSError: AF_UNIX path too long`
(`failed_campaign_0d8e28dc0377/receiver_r1-r2r2-expiry/stderr.log.txt`) *after* the receiver had
written `ready`, so `BoundaryProcess.start()` returned, the receiver exited, and the later
`verify_supported_receiver` revalidation observed "receiver is not running" (G06) or the broker
returned PUBACK 16 "no matching subscribers" (G03C). Readiness ordering was not bypassed; the
receiver genuinely died. Shorter engineering run roots never reached 108 bytes, which is why the
readiness path never exposed it.

## Source change (`/tmp/a7exec/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/A7/harness/a7h` only; ordered population unchanged, 165 selectors)

| File | Change | Causal link |
|---|---|---|
| `a7h/unixaddr.py` (new) | `unix_address(path)` yields `/proc/self/fd/<O_PATH dirfd>/<name>` for the same inode | F02/F03 |
| `a7h/boundary.py` | `serve_control` binds through `unix_address`; `control_listening` records path bytes / `exceeds_sun_path` | F02/F03 |
| `a7h/harness_support.py` | `BoundaryProcess.command()` connects through `unix_address` | F02/F03 |
| `a7h/r3_cli.py` | `resolve_previous_controls()`: producer supplies the committed accepted artifact only when its SHA-256 equals the pinned accepted digest, never inherits an ambient value, writes `previous_controls_resolution.json` | F01/F04/F05 |

Not changed: owner key, signature algorithm, issuance contract, isolation, any test assertion,
any skip/xfail, the control manifest or population. `source_diff_2dce0915_to_corrective.patch.txt`
is the exact diff.

## Reproduction and demonstration (non-authoritative engineering driver)
`engineering_driver/a7_engineering_rehearsal.py.txt` runs the normal `r3_cli` stages
(entry gate → runtime qualification → namespace → isolation → adapter build → collection → producer
→ wrapper/logger/loaded-adapter binding → post-execution repository and runtime integrity → semantic
verifier → cleanup → evidence copy → screening → manifest completeness → committed-artifact
verification) under a readiness **engineering** assignment (schema
`a7-r3-readiness-assignment/engineering`); it does not present itself as, and cannot satisfy, an
owner authorization. Run roots are authoritative-length (57–60 chars) so Family B is exercised.

| Run | Candidate | Population | Result |
|---|---|---|---|
| `a7cp01-run.ENGBEFORE-2dce0915-20261210T193340Z-f5repro000001` | 2dce0915 (unmodified) | 13 focused selectors (tests 17/18/19) | **8 passed / 5 failed** — the same five |
| `a7cp01-run.ENGAFTER-b7ce7bb1-20261210T193926Z-f5fix000aft` | corrective stage (parent 2dce0915) | 13 focused | **13 passed** |
| `a7cp01-run.ENGFULLREH-b7ce7bb1-20261210T193926Z-f5fix0ful` | corrective stage (parent 2dce0915) | **165, exact manifest order** | **165 collected = 165 executed = 165 passed, 0 failed/skipped/xfailed**, producer invocations 1, netns `net:[4026532087]`, semantic verifier ok (165 checked), screening ok (164 checks), manifest completeness ok, runtime unchanged |

The full-rehearsal screened package is committed beside this directory under
`r3_authoritative_runner_engineering/bounded_readiness/a7cp01-run.ENGFULLREH-b7ce7bb1-20261210T193926Z-f5fix0ful/`.
The focused run id prefixes `ENGBEFORE`/`ENGAFTER`/`ENGFULLREH` can never collide with an issued
`R4-` run id. (The focused-after and full-rehearsal runs executed on the uncommitted-evidence
source stage `b7ce7bb1`; the consolidated commit contains byte-identical harness sources plus
this evidence directory — see `source_correction/`.)

## Checks exclusive to authoritative execution (not exercised here, by design)
* owner RSA-PSS signature verification of the assignment / issued run id and key-pin match;
* `_authoritative_preconditions` (`A7_PUBLICATION_ORIGIN`/`A7_REMOTE_HEAD` equality with the
  published protected head) — the corrective candidate is unpublished;
* the `committed_artifact_verification` stage against a *published* tree (here it reported
  `ARTIFACT_STAGED_BUT_NOT_COMMITTED` for the in-flight package, which is the expected outcome
  for a rehearsal whose evidence is committed afterwards);
* FINAL03 certification / Phase B.

## Negative discriminators (`source_correction/negative_discriminators_exercise.json`)
* pinned digest mismatch → `NOT_SUPPLIED`, no path exported, rows stay NOT_RUN;
* absent artifact → `NOT_SUPPLIED`;
* direct bind at a 133-byte path → `AF_UNIX path too long`; `unix_address` bind + connect succeed
  and the socket inode exists at the configured path with mode 0600.

## Runtime / isolation
`runtime_preservation/`: prepared inventory 680/680 OK, base 676/677 (the single expected deviation
is the reconciled plugin `0ca6106e…`), tarballs `3ece7b95…`/`8edc7c2a…`, openssl `6d594367…`;
`runtime_post.json` of every run reports no change.
