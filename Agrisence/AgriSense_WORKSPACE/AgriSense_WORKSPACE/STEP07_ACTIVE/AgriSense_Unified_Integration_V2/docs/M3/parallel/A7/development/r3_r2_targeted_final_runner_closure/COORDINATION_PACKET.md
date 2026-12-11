# A7-CP01-R3-R2 — Coordination Packet

**Assignment:** A7-CP01_R3_R2_TARGETED_FINAL_RUNNER_CLOSURE
**Status:** ready for independent R3 final review. **Not closed.** R3 closure requires explicit owner approval.
**Repository:** `abdelrahmanmohamedhafez7-droid/Agrisence`
**Branch (authorized):** `arena/2992a1da-agrisence`
**Final head:** `ef2d5f5a2e6d8a1f8ab4021cfc27f98d50ab4534`
**Finalized candidate:** `805dda16563d5ca649735ccfe5c7d02bcdc67e3e`
**R4:** NOT AUTHORIZED. No PR, no merge, no branch deletion, no protected-ref mutation.

---

## 1. Correction that must be read first: wrong publication target

The branch was named in the session as `arena/2992a1da-agrisense` (with an **e**). The repository's
actual branch is `arena/2992a1da-agrisence` (without the **e**). On that spelling I published ~48
commits to a ref that did not exist before this work and that is **not** among the frozen protected
refs.

- Authorized ref `refs/heads/arena/2992a1da-agrisence`: was at `bd833db1`, is now at `ef2d5f5a`. It was
  verified to be a clean ancestor of the work head before publishing, so this was a
  fast-forward with no history rewrite.
- Unauthorized ref `refs/heads/arena/2992a1da-agrisense`: created by this work. **Left in place,
  untouched.** Deleting a branch is prohibited and it is not mine to remove.
- Root cause is now closed in source: the guarded-ref constant in `r3_gate.py` named the same
  misspelling, so the protected-ref watch was aimed at a branch that should not exist while the
  authorized branch went unchecked. Every ref literal in the harness, both test modules and the
  derived assignment now derives from `r3_gate.STRAY_REF`; zero stale literals remain.

**Owner decision required:** removal of `refs/heads/arena/2992a1da-agrisense` is outside my authority.

## 2. Completion criteria — each cited to actual implementation and durable evidence

Evidence of record: run `a7cp01-run.7JZe7yyS`, finalized, committed and published under
`development/r3_r2_targeted_final_runner_closure/bounded_readiness/a7cp01-run.7JZe7yyS/`.
Verifier: `collection_ok=True, controls_ok=True, evidence_ok=True, final=True`, 99 controls checked,
**0 violations**. Manifest: 66 artifacts, all digest-verified.

| # | Requirement | Implementation | Observed |
|---|---|---|---|
| C01 | candidate-bound assignment, protected refs, per-file digests, runtime identity, **actual loaded adapter binding** | `r3_gate.Assignment` (mandatory + certifying fields), `source_inventory` per-file digests, `runtime_probe` over 6 measured domains, `_adapter_identity` | assignment bound to `805dda16`; inventory digest pinned; `loaded_adapter_binding.json`: `loaded=True`, `mapped_matches_assigned=True`, mapped `/tmp/a7cp01-toolchain.AWY8pWM6/plugin/a7_identity_forward.so`, compiled sha `b8db4618…`, source sha `3c380135…` |
| C02 | control identity binding, control-specific semantics, artifact verification, exact parameterized collection, normal-verifier negative controls | `ControlRecorder` node attribution via lifecycle hook; `SEMANTICS` per control; `reconcile_collection` exact-case; `verify_controls` | every record carries its producing node; 165 declared controls, 165 distinct nodes; 10 verifier negative controls each require the reason code they induce; `CONTROL_RECORD_NODE_UNBOUND`/`MISMATCH` = 0 |
| C03 | Phase A outcome, Phase B finalization, **connected enclosing exit zero**, fresh authenticated remote verification | `r3_finalize.write_phase_a` before the evidence copy; `finalize()` hashes the package out of a tree fetched from the authenticated remote | Phase A `EXECUTED_NOT_CERTIFIED`; Phase B `finalized=true`, `verified_from_fetched_remote=66`, remote_head `363ea651`; causal driver `enclosing_exit=0` |
| C04 | exact authoritative population, connected future-authorized path, default-deny non-dispatch | bounded `READINESS_POPULATION`; authoritative mode still refused without Central R4 authorization | producer collected and executed exactly the 99 authorized nodes; `A7-R3-A01` `allowed=true, dispatch_permitted=true`; authoritative path remains refused by design |
| C05 | **actual selected-TLS camera admission** | A7-N28 on the supported TLS broker built with `supported_registry` | `admitted=true`, `decision_stage=trusted_context.accepted`, `f01_outcome=accepted`, `image_upload_admitted=false`, `image_bytes_transported=false`, `tls_verify_mode=CERT_REQUIRED`, `tls_check_hostname=true`, `listener_kind=tls` |
| C06 | finite command restrictions, permitted connectivity, outside-reachability denial, owned process+listener cleanup | namespace worker allowlist; `OUTSIDE_PROBES` synthetic ranges only; `process_cleanup` | outside reachability denied 4/4 from inside the measured namespace; `process_cleanup.remaining=[]`; no public endpoint is probed (see §4) |
| C07 | actual static source corrections + emitted field verification | A7-N28 assertions rewritten against the journal; delivered fields verified by the verifier | `password_authentication`-profile controls and the `image_upload` interlock are read from the record selected by `claimed_stream`, not by index; `A7-R1-01` `plaintext_connected=false` with `publisher_tls.verify_mode=CERT_REQUIRED` |
| — | CAUSAL_DRIVER_ACTUAL_EXIT_ENFORCEMENT | `run_causal_controls.py` returns 1 on any non-causal, unjudged or defective fault | `causal_driver_exit.json`: `causal_count 19 / fault_count 19`, `unjudged_faults []`, `defects {}`, `enclosing_exit 0` |

#### The observed failure the C03 requirement asks for

Two independent nonzero enclosing exits were observed, not modelled:

- Controlled fault `FAILED_MANDATORY_POSTCONDITION`: `enclosing_exit=1`, `certified=false`,
  `failed_stage=POST_EXECUTION_REPOSITORY_INTEGRITY`.
- Real uncommitted run: all mandatory stages green, producer exit 0, and the enclosing process still
  exits **1** at `COMMITTED_ARTIFACT_VERIFICATION`
  (`ARTIFACT_PRESENT_BUT_NOT_STAGED,ARTIFACT_STAGED_BUT_NOT_COMMITTED`) until the evidence is
  committed and re-verified.

## 3. Defects found and corrected in this session

Each was found by a mandatory stage refusing, not by a passing total.

1. **Adapter binding scanned the wrong process table.** Brokers are children of the namespace, not of
   the worker, and namespace PIDs do not resolve from outside. The worker now reports its own
   namespace's processes and their adapter mappings, observed *while the brokers are alive*.
2. **The run's own adapter build was not the artifact under test.** Subjects loaded the runtime's
   bundled plugin; the build is now promoted into the assigned path and the worker starts subjects
   with the assigned runtime environment.
3. **`pytest.current_node` does not exist** (checked against pytest 8.3.4). Every control record had
   `node=None`, so no record was attributable. Fixed with a `hookwrapper` on `runtest_protocol`.
4. **38 recorded controls declared nothing checkable**; their PASS was the producer's word. All are now
   bound to facts their own assertions establish.
5. **`A7-R3-B07` asserted 164/132 as literals** while source had grown to 165/133 — it failed for being
   stale. It now recomputes its totals from the rows it lists.
6. **Parameterized controls were bound to their function, not their case**, so a sibling case could
   satisfy them. Now bound to the exact collected identity.
7. **Runner fault controls named stage labels the runner never emits.** These were my own guesses; each
   is now bound to the stage the runner's causal table assigns.
8. **`A7-R1-09` inverted its own control** (required the broker *not* to start, accepted exit 0).
9. **Phase A was written after the evidence copy**, so no published run could contain it and Phase B
   was unreachable by construction.
10. **Phase B required head == candidate**, which no real run can satisfy because evidence must be
    committed to be published. It now requires the candidate to be an ancestor and every post-candidate
    path to be evidence with no source, harness, runtime, manifest or test change.
11. **The finalizer doubled the ref prefix** (`refs/heads/refs/heads/…`), reporting "remote not
    authenticated" against a ref that cannot exist.
12. **The finalizer's own record dirtied the tree**, blocking every retry.
13. **The causal driver ran without an explicit assignment** and died with a `KeyError`, and counted
    a fault that produced no ledger as a passing row.

## 4. Compliance notes

- **A public endpoint was removed.** The isolation stage had probed a public resolver address. Probing
  a public endpoint is outside the authorized scope and an unreachability claim about it would describe
  a third party's availability. It is replaced by the RFC 2544 benchmarking range; the three TEST-NET
  documentation ranges remain. No public endpoint is referenced anywhere in the harness.
- All subjects are synthetic; transport is server-authenticated TLS with a password-authenticated
  synthetic principal — **not** mutual TLS. Property mode remains rejected.
- No production, deployment or actuation. No credential retrieval.
- The runtime was **reused, not rebuilt**: `/tmp/a7cp01-toolchain.AWY8pWM6`
  (`ADDITIONAL_RUNTIME_RECONSTRUCTIONS=0`), requalified this session and stable across probes.

## 5. What is NOT claimed

- **R3 is not closed.** Central acceptance of this packet is required.
- **R4 is not authorized** and was not started.
- The bounded readiness run is **not** an authoritative acceptance execution.
- The unauthorized `arena/2992a1da-agrisense` ref still exists and needs an owner decision (§1).
- `paho` reports version `unknown` in the runtime probe; it is recorded as measured rather than
  corrected, so as not to assert a version the runtime does not expose.
- The NUL-range journal mechanism remains **UNESTABLISHED**; nothing here claims otherwise.

## 6. Independent review entry points

```
refs/heads/arena/2992a1da-agrisence = ef2d5f5a2e6d8a1f8ab4021cfc27f98d50ab4534
run:            development/r3_r2_targeted_final_runner_closure/bounded_readiness/a7cp01-run.7JZe7yyS/
manifest:       <run>/MANIFEST.sha256            (66 artifacts)
phase A:        <run>/phase_a_outcome.json
phase B:        <run>/phase_b_finalization.json  (finalized=true, 66 remote-verified)
verifier:       <run>/semantic_verifier.json     (99 controls, 0 violations)
controls:       <run>/controls.json              (99 PASS, node-bound)
adapter:        <run>/loaded_adapter_binding.json
isolation:      <run>/namespace_reachability.json, <run>/process_cleanup.json
causal matrix:  development/r3_r1_connected_runner_correction/causal_failure_controls/causal_driver_exit.json
runtime:        development/r3_r2_targeted_final_runner_closure/runtime_survival/runtime_survival.json
```
