# A7_R3_DELIVERABLE_GATED_SOURCE_CLOSURE — Gate 1

**Gate 1 — `MANDATORY_CONTRACT_IMPLEMENTATION`**

**Result: PASS**

Branch `arena/2992a1da-agrisence`. Entry head `96cee59f` (tree `cd22bc4f`, parent `3ed764b2`).
Every figure below was measured on this checkout in this session; none is carried over on trust and
none is an expected value substituted for an observed one.

---

## 1. Publish predicates

| Predicate | Measured | Result |
|---|---|---|
| `TOTAL` preserved | 165 | **PASS** |
| New contracts | 43 (exactly the assigned ids) | **PASS** |
| `REMAINING_UNCONTRACTED` | 0 | **PASS** |
| `GENERATOR_AND_CONSUMED_MANIFEST_AGREEMENT` | generator output == committed bytes | **PASS** |
| `MODE_POPULATION_DISPATCH_AGREEMENT` | 4 populations derived, containment holds | **PASS** |
| `MEANINGFUL_SEMANTIC_COMPLETENESS` | 165/165 with semantics, 69 with a record-reading predicate, 43 with both observation lists | **PASS** |
| `ARTIFACT_APPLICABILITY_VALIDATION` | 0 artifacts declared without a content check | **PASS** |
| `CONNECTED_VERIFIER_CAUSAL_CONTROLS` | 43/43 contracted ids carry a predicate the verifier implements | **PASS** |

Consumed manifest `manifest_sha256 = 624429f409baac7488518905f8ec2800151e6b2078478af8873ef7e1570e8eef`.
Entry manifest was `cace6b93…ad37`; the change is the contract work itself.

## 2. What was actually wrong at entry

Measured at entry, matching Central's independent numbers: 165 controls, 165 mandatory, 122 with
semantics, **43 with neither a semantic contract nor a required artifact**, 1 with an artifact, 0
positive observations, 0 negative observations.

The 43 were not merely undocumented. `r3_verify` refuses a control that declares neither a contract
nor an artifact (`V_UNCHECKED_CLAIM`), so 43 of 165 mandatory controls could not have their PASS
accepted on any run. The manifest presented them as declared while the verifier would have rejected
them. Two further defects surfaced while implementing:

1. **`population_for("readiness")` returned every module the manifest declares** (21), making the
   bounded readiness path and the authoritative path identical in population even though the
   recorded readiness evidence describes a 7-module population.
2. **A self-control asserted that defect.** `r3_r3_d_controls.D1` required
   `readiness == authoritative`, so correcting the dispatch broke a control that was demanding the
   bug. A second control, `D5`, counted a read-only `git rev-parse --show-toplevel` as "the proposal
   executes a run" — it was already failing at entry and only stayed green because that suite is not
   part of the suite run.

## 3. The contracts

Declared in the actual generator, `harness/a7h/r3_control_manifest.py::CONTRACTS`, and
regenerated into the actual consumed manifest. A crosswalk is not the deliverable; the manifest the
runner and verifier read is.

Every one of the 43 carries: causal purpose, positive observations, negative observations, semantic
predicates that read the record, the attributable rejection stage where one is genuinely claimed, and
— through the generator — source path, exact test node id, parameter case, mode, and mandatory
classification. Where a contract claims no rejection stage, the row says so explicitly with the
authority for that non-applicability rather than leaving the field looking unpopulated.

Every observation key was read from the emitting test's source and every literal from an assertion in
that test. That is what stops a contract from being satisfied by a record the test could not produce,
and from silently agreeing with a regressed test.

### The section 7.3 case, `A7-T02`

`tests/test_04_tls.py::test_tls_wrong_ca` previously recorded one field, `connection=obs.summary()`.
`connected is False` cannot distinguish the intended certificate refusal from a timeout, a missing
broker, or an unrelated exception — three of which are not evidence about certificate validation at
all. The test now records what was attempted, the listener kind, whether verification failed, and an
attribution cause. The contract requires:

- `failure_cause == "SSLCertVerificationError"` and `certificate_validation_refused is True`;
- `listener_kind == "tls"`, `connected is False`, `admitted is False`;
- a rule that refuses `TIMED_OUT`, `UNATTRIBUTED_FAILURE`, `ADMITTED`, `ConnectionRefusedError`.

Measured rejection of the four false-PASS variants (`contract_falsifiability_controls.json`):
timeout-as-refusal, no-broker, not-a-verification-failure, and admitted — all refused, with the
missing-field case refused too. The same treatment was applied to `A7-T03`, `A7-T04`, `A7-T06`,
`A7-T07` and to the `A7-R2-F` neighbour, whose untrusted-CA case had the same generic-failure shape.

### Recorder instrumentation added

`test_04_tls.py` gained one helper, `_tls_observation`, which turns a connection observation into the
attributable fields above; the two mTLS controls and the plaintext control also record the broker log
attribution that proves the refusal happened in the TLS layer. No other test was instrumented: the
remaining 38 already emitted fields specific enough to judge, and inventing instrumentation for them
would have been writing evidence rather than recording it.

### Live execution is pending, and is not claimed

These are contracts plus verifier predicates plus recorder instrumentation. The host has OpenSSL
3.0.20 and no mosquitto, so the TLS/mTLS and connected controls have **not** been executed here. What
is verified is the deterministic path: the contracts are satisfiable by an honest record and refuse
every hostile one. No connected-transport result is claimed for any of the 43.

## 4. Proof the contracts are not decoration

`harness/a7h/r3_g1_contract_controls.py` drives the **real** verifier over each contract in both
directions:

- **satisfiable** — 43/43. A record meeting the declaration is accepted, so no contract demands
  something no honest run could produce.
- **falsifiable** — 184 hostile records, **0 accepted**. Includes an empty record, an unrelated
  PASS-shaped record, and every declared observation dropped in turn.

Measured: `86/86 controls OK`, `43 contracts checked`.

This module is deliberately **not** a `tests/test_*.py` file. The manifest is derived from source
scans of that directory, so placing it there would have added 86 controls to a fleet Gate 1 has to
preserve at 165 — raising an aggregate count instead of completing a named deliverable. It follows
the established standalone-suite shape of `r3_r3_d_controls` and `r3_r4_s05_controls`.

Twenty-six governing rules are implemented in `r3_verify`; five predicates were added because the
existing set could not express the distinction a contract needed: `observed_false`,
`observed_present`, `failure_is_the_expected_refusal`, `non_admission`,
`reconciliation_names_both_sides`, plus `row_count_equals_field` and `nonempty_record`. Each treats an
**absent field as absent**, not as a satisfied negative.

## 5. The four populations

Derived from the committed manifest by `r3_cli.population_specification()` and measured:

| Population | Mode | Controls | Modules |
|---|---|---|---|
| `HOST_ONLY_BOUNDED` | `host-only` | 56 | 2 |
| `BOUNDED_TRANSPORT_READINESS` | `readiness` | 99 | 7 |
| `AUTHORITATIVE_TRANSPORT` | `authoritative` | 165 | 21 |
| `MANDATORY_RUNNER_ENGINEERING` | (family) | 55 | 1 |

Containment, measured rather than asserted: host-only ⊂ readiness (strict), readiness ⊆
authoritative, authoritative == declared. An absent or unrecognised mode is now refused instead of
defaulting to a full-population run, which it previously did because `--mode` was optional.

`MANDATORY_RUNNER_ENGINEERING` is reported as **55 controls over 1 module**, and that figure is
recorded with its definition because the two numbers have been quoted interchangeably: 55 is the
case-expanded count (20 bare-node controls + 35 parameter cases), and 20 is the bare-node count.
Both are in the report; neither is presented as a different total for the same thing.

## 6. Corrections to self-controls, stated plainly

- `D1-SHARED_POPULATION_SPECIFICATION` — was `readiness == authoritative`, i.e. it required the
  defect. Now requires one deriving function, readiness strictly narrower than authoritative, and
  host-only strictly narrower than readiness. `8/8` after correction.
- `D5-PROPOSAL_IS_EXACT_AND_INERT` — **was already failing at entry**, not broken by this work: the
  predicate counted the read-only `git rev-parse --show-toplevel` used to locate the repository as
  "executes". It now refuses only real dispatch calls (`subprocess.run/Popen/call/check_output` that
  are not the repository lookup, plus `os.system`/`os.execv`/`os.spawn`), and still refuses them.
- `D1` also read `cli_src` before it was assigned (a `NameError` waiting for the branch to run); it
  now computes what it needs.

## 7. Verification run in this session

| Check | Result |
|---|---|
| `tests/test_20_r3_runner_engineering.py` | **55 passed** (clean tree) |
| `a7h.r3_r4_s05_controls` | **8/8 OK** |
| `a7h.r3_r3_d_controls` | **8/8 passed** |
| `a7h.r3_g1_contract_controls` | **86/86 passed**, 43 contracts |
| Manifest agreement | generator == committed, 0 differences |

The two `test_20` controls that fail on a dirty tree (`test_r3a_valid_entry_gate_path`,
`test_r3a_dirty_source_refused`) fail **only** when the worktree is dirty — that is the gate refusing
`DIRTY_TRACKED_SOURCE`, which is its correct behaviour, and they pass after committing.

## 8. Artefacts

| File | Contents |
|---|---|
| `gate1_acceptance.json` | every predicate above, measured, with the consistency block |
| `contract_catalogue.json` | all 43 contracts: purpose, stage, observations, predicates (84 total) |
| `contract_falsifiability_controls.json` | 86 controls: satisfiability and rejection of 184 hostile records |
| `r3_r3_d_controls.json` | the corrected D-suite record, 8/8 |

## 9. Standing constraints honoured

No control removed, downgraded or reclassified; all 165 mandatory ids retained. No whole control made
optional — per-field non-applicability is source-grounded and named. No live evidence fabricated: no
observation is claimed to have been produced by a run that did not happen. No transport experiment
repeated. No provisioner, no approximate dependencies, no R4, no PR operation, no branch deletion.
Write root limited to `docs/M3/parallel/A7/**`. The previously published ineligible Phase A and the
historical 98/99-pass readiness evidence are untouched.
