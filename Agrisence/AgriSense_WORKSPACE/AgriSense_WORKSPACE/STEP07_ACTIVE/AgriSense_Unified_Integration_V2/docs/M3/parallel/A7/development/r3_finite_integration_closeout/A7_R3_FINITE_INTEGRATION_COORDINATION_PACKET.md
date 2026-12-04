# A7-R3 Finite Integration Closeout - coordination packet

Checkpoint `A7_R3_FINITE_INTEGRATION_CLOSEOUT`. Gates G01-G05 complete. **Stopped for independent
review.**

| | |
| --- | --- |
| Repository | `abdelrahmanmohamedhafez7-droid/Agrisence` |
| Branch | `arena/2992a1da-agrisence` |
| Head at packet | `3ed764b22a74ef0050bac1f901d9db5772377227` |
| Stray ref | `refs/heads/arena/2992a1da-agrisense` at `515f0fbefed8ac73712fab764aeb4423a0e54f83` (unchanged) |
| Protected refs | all seven at their frozen literals, verified before and after every push |
| Entry commit | `48d18c259cce77d15d5e03cbdf6f441e1eb4894c` |

What this checkpoint did **not** do: no R4 dispatch, no runtime reconstruction, no PR, no branch
operation, no protected-ref write, no reopen of R1/R2 or of any accepted experiment.

## 1. Published work

| commit | gate | subject |
| --- | --- | --- |
| `16432fec` | G01 | restore the evidence-gate API a later commit deleted |
| `87a85a09` | G01 | bind affirmative verifier controls to execution identity |
| `5cf6dfe5` | G01 | evidence `a7cp01-run.g01test10` |
| `70f45e19` | G01 | evidence for negative controls g01m1-g01m3 |
| `c5514b95` | G01 | evidence `a7cp01-run.g01final` (positive normal path) |
| `5574d50c` | G01 | close the gate: 7 positive outcomes, 4 negatives, all from real runs |
| `c76ea445` | G02 | Phase B authority fixed; fixture covering 10 controls |
| `644608e2` | G03 | 43-control crosswalk, corrected journal claim, three populations |
| `b806540b` | G04 | ten authorization bindings, renamed expiry control, route applicability |
| `3ed764b2` | G05 | candidate-bound inventory, checkpoint manifest, recovery reference |

## 2. G01 - one coherent normal-path Phase A

A real host-only run (`a7cp01-run.g01final`), orchestrated by `a7h.r3_cli`, now does exactly one
thing once: run the technical stages, assemble the summary, serialize it **once**, bind Phase A to
those bytes, copy the package, screen it, manifest it, attempt committed verification, then record
the enclosing exit. Phase A is no longer a stage and is constructed exactly once.

Seven required outcomes, each measured rather than asserted
(`development/r3_finite_integration_closeout/g01_phase_a_coherence.json`):

1. One summary, serialized once - packaged bytes equal the frozen bytes.
2. Phase A bound to those bytes - digest recomputed from the shipped file, algorithm stated.
3. The digest covers no future result and no self-digest; post-freeze outcomes live in
   `post_package_dispositions.json`.
4. Built once, after the ledger closed - `PHASE_A` does not appear in the stage list.
5. Mandatory set derived from `r3_runner.HOST_ONLY_STAGES`; the observed producer stage is
   `TEST_PRODUCER`, and `PRODUCER_EXECUTION` is absent.
6. The package carries byte-identical copies of both the summary and the Phase A record.
7. A separate `--verify-committed` invocation accepted the published package: `ok: true`,
   no reason codes, 63 artifacts.

Four negatives, each through the real orchestration:

| fault | run | observed | Phase B eligible |
| --- | --- | --- | --- |
| `FAILED_TEST_PRODUCER` | `g01m1` | `MANDATORY_STAGE_FAILED:TEST_PRODUCER` | no |
| `FAILED_SCREENING` | `g01m2` | `MANDATORY_STAGE_FAILED:EVIDENCE_SCREENING` | no |
| `MISSING_MANIFEST_LISTED_ARTIFACT` | `g01m3` | `MANDATORY_STAGE_FAILED:MANIFEST_COMPLETENESS` | no |
| `FAILED_EVIDENCE_COPY` | `g01m6` | `NO_PACKAGE_PRODUCED` at `EVIDENCE_COPY` | no |

`FAILED_EVIDENCE_COPY` produces no package by construction, so its run directory was the only
record and it lived in `/tmp`. It is preserved in
`g01_negative_no_package/` and marked `NOT_SCREENED_BY_THE_RUN`, because the screening stage is
exactly what the injected fault refused.

**Seven real defects were found by running these, not by reading.** The largest: `r3_evidence.py`
had lost `parse_manifest`, `verify_manifest`, `combine`, `screen_tree`, `GateResult` and the
screening constants, while four callsites and five tests still called them - the manifest stage,
the committed-verification stage and the verifier could not run at all. Phase A also crashed on
every negative run, so a refusal could not be documented. And `phase_b_authorized` was `true` on a
run whose manifest stage had failed.

## 3. G02 - Phase B fixed authority

Phase B accepted six consequential values as arguments and compared almost none. Now:

* **origin** and **target** are compared with the assignment's; a mismatch refuses.
* **protected refs** are compared by name *and* value with `FROZEN_PROTECTED_REFS`. A narrowed
  expectation map is a refusal, because "judge me against one ref" would otherwise pass.
* **stray containment head** must equal the literal `515f0fbe...`. An expectation the caller
  supplies is an expectation the caller can re-adopt.
* **candidate head and tree**: the candidate must be an ancestor of HEAD *and* produce its expected
  tree. Previously it only had to be somewhere behind HEAD, which a never-published candidate
  satisfies vacuously.
* **mode** is validated before it is used, and the recorded population must contain every mandatory
  stage for it.
* **required artifacts** are checked for presence independently of every digest. A package missing
  the record of a mandatory stage now refuses even when all digests verify - and the fixture proves
  exactly that case by rebuilding the manifest over the reduced file set.
* **remote blobs** are hashed out of fetched objects, and the remote is separately asked, in its own
  fetch, whether it holds the candidate commit at the expected tree. (The fetch is depth-limited to
  the head, so asking the *head* store about the candidate could only ever fail.)
* **enclosing exit** is bound to the stage outcomes rather than merely stored.

`harness/verify_phase_b_fixture.py` builds a throwaway origin and checkout, constructs a genuinely
valid package, and runs all of it: **10/10** - 1 positive finalizes, 9 negatives each refuse with
their own reason code.

Two defects found here by running it: Phase B re-derived eligibility with the *default* mode, so
every host-only record was judged against the readiness stage list; and an undefined mode raised
instead of being refused.

## 4. G03 - the 43-control crosswalk (principal deliverable)

`development/r3_finite_integration_closeout/g03_crosswalk/G03_CONTROL_CROSSWALK.md`, generated by
`harness/build_control_crosswalk.py` and `harness/build_populations.py`.

The 43 are exactly the controls declaring neither `required_evidence_artifacts` nor `semantics` -
165 total, 43 without a contract. Disposition is derived from surviving records, and the states are
kept apart: **41 `NOT_EXECUTED_IN_SCOPE`** (the node exists in the suite; no surviving run recorded
it) and **2 `EXECUTED_NOT_VERIFIED`** (`A7-R2R2-G02`, `A7-R2R2-G04`, whose PASS records sit in
`focused_execution/`, which has no verifier). Records inside the eight `attempt_NN_failed`
directories are deliberately **not** counted as results: an attempt recorded as failed is not a
result for the control it carried.

The "no journals survive" claim is corrected by enumeration rather than by counter-example:
**395** boundary journals survive and all are indexed with size and sha256 in
`surviving_journals.json`. N28 is one of them - committed, 8 records, sha256 `e8df8762...`, with the
validator and schema digests it ran under intact.

Three distinct populations, as exact ids: **READINESS 56** (the accepted host-only run; its selected
56 and its verified 56 are the same set), **AUTHORITATIVE 165**, **RUNNER_ENGINEERING 20**. All
three distinct. 109 authority controls were not selected for host-only readiness and remain
required; nothing was removed or marked nonmandatory.

## 5. G04 - authorization binding, expiry naming, temporal routes

* The authorization gate checked 3 of the 10 authorities the assignment names. It now binds
  repository, literal execution ref, candidate head, candidate tree, run id, runtime authority,
  manifest identity, inventory identity, control manifest sha256, mode and the exact population. A
  binding whose expected value is unavailable is recorded **unbound**, never satisfied: an unbound
  expectation can always be met by the record itself.
  `harness/verify_authorization_binding.py`: **12/12** through the real callsite.
* `S04-4-EXPIRED_AUTHORITY` renamed `S04-4-MANIFEST_BINDING_MISMATCH`. Nothing expired it; it
  substitutes the manifest digest. There is no clock authority anywhere in this codebase - no issue
  time, no expiry, no trusted now - so the old name asserted a property that could never fail for the
  reason its name gave. Historical evidence keeps the old name.
* `r2r2_temporal` now answers four separate questions per vector: canonical transport, canonical
  direction, whether the observation is on the **selected inbound route**, and whether it is an
  **adverse probe**. All 54 vectors classified: 46 selected route, 5 adverse probes of the HTTPS
  camera upload, 3 with no canonical stream. Timestamp **range** validity stays separate from
  **syntax** validity, and each is stated with its own evidence.

## 6. G05 - candidate-bound inventory and durable recovery

`g05_final_authority/checkpoint_authority_inventory.json` is bound to the executable candidate
`b806540b` / tree `f18dd660`, and verified from a bare object store created empty and given only
that commit, fetched **by identity** from the authenticated remote: **16 files read out of the
fetched blobs and re-hashed, 16 agree, 0 mismatch.**

The one file that cannot be present in the commit it describes is the inventory itself. It is
recorded as `SELF_REFERENCE` with its reason - not counted as a failure, not silently dropped.

`durable_recovery_reference.json` consolidates the runtime the qualified results were measured in -
OpenSSL 3.0.22, mosquitto 2.0.23, python 3.11.2, paho 2.1.0, pytest 8.3.4, jsonschema 4.23.0,
rfc8785 0.1.4; archive SHA-256 `3ece7b95...` and `8edc7c2a...` - citing the committed toolchain
manifests that record those versions. It states what this host has instead: **OpenSSL 3.0.20 and no
broker.**

## 7. What is verified, and what is not

**Verified by execution at this head:** the host-only normal path end to end including committed
verification (63 artifacts); 4 negative controls through real orchestration; 10 Phase B controls
against an isolated fixture repository; 12 authorization-bindings through the real callsite;
`tests/test_20_r3_runner_engineering.py` 55/55.

**Full-suite context, unchanged from the entry commit:** `tests/` reports 5 failed / 78 passed /
82 errors. The 82 errors are `EnvironmentBlocked: A7_MOSQ_PREFIX` - there is no broker on this
host, and they are not counted as passing. The 5 failures are identical at the entry commit
`48d18c25` (verified in a throwaway worktree), so none is introduced here.

**Remaining runtime-dependent verification - explicitly not done, and not claimed:**

* anything requiring a broker: TLS profile controls, ACL preflight, propagation, QoS, retention,
  namespace and isolation controls;
* `readiness` and `authoritative` modes at all - every run in this checkpoint is host-only;
* real Phase B finalization against the live origin (the fixture proves the checks, not a grant);
* any claim of runtime qualification, transport publication, `PUBACK`-as-admission, or app
  admission;
* `R3_CONNECTED_FINAL_ACCEPTANCE`, `AUTHORITATIVE_R4_EXECUTION`, `A7_FINAL_ACCEPTANCE`.

**Disclosed, not repaired:** `tests/test_21_r3r1_connected_corrections.py` references
`r3_gate.STRAY_REFERENCE` without importing `r3_gate`, so its G07 controls error with `NameError`
before asserting anything; three further G05 controls in the same file fail on a `LOGGER` key even
after adding the import. That file belongs to the R3-R1 lane, so it was reverted rather than
modified here.

**Standing disclosure preserved:** the 17-file deletion from an earlier commit remains as recorded;
history was not rewritten.

## 8. Reproduction

```
python3 harness/build_control_crosswalk.py      # 43 rows, derived dispositions
python3 harness/build_populations.py            # three populations and their relations
python3 harness/verify_phase_b_fixture.py       # 10/10, isolated fixture repository
python3 harness/verify_authorization_binding.py # 12/12, real callsite
python3 harness/build_checkpoint_manifest.py    # candidate-bound inventory, fresh fetch
```

Every number in this packet comes from one of those runs or from a committed artifact those runs
produced.

**Stopping here for independent review. No R4 dispatch was performed and none is proposed.**
