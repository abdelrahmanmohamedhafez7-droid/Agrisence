# A7 Gate 1 — final residual closure

Checkpoint `A7_GATE_1_FINAL_RESIDUAL_CLOSURE`. Authorized scope was R01, R02, R03, the existing M02
authorization-entrypoint qualification, and R04. `GENERAL_GATE_1_REIMPLEMENTATION=NOT_AUTHORIZED`;
the accepted 43-contract implementations, the exact-population integration, the 56-control witness
and the recorder case correction were not reopened.

This directory is additive. It does not modify or supersede
`g01_connected_micro_closeout/`, whose 30-entry evidence manifest is preserved unchanged.

## R01 — TLS diagnostic content, actually enforced

**The residual.** `A7-T04`, `A7-T06` and `A7-T07` consumed `broker_attribution`, a string the
*emitter* writes. The contract asserted that the producer had typed the expected sentence. A
verifier reading a producer-supplied label is checking nothing: `T04` could assert
`wrong version number` with no diagnostic behind it, and a generic `SSL error` would satisfy all
three if labelled correctly. The corrected rejection stages were right; the enforcement was not.

**What now decides.** `tls_diagnostic_content` reads `evidence.broker_lines` — the recorder
interface the emitters already use — and requires the diagnostic text present, the other controls'
diagnostics absent, and the line tied to a broker identity, a listener identity and index, the
attempt that produced it, the log-offset window it was taken over, and the expected non-admission.

**Measured.** Three baselines accepted; seven required mutations refused: missing diagnostic lines,
contradictory content, T06/T07 cause substitution, wrong listener identity, wrong connection
identity, evidence outside the observation window, and generic SSL failure substitution.

The attribution facts were not previously recorded, so the historical records cannot satisfy the
corrected contract. That is the audit trail of the residual being real, not a fixture problem. The
baselines carry the real diagnostic lines from the accepted `isolation_dev55` development run plus
the attribution the corrected emitter now records.

## R02 — corrected-expiry authority

**The residual.** Nothing bound the corrected-expiry claim to the experiment that established it.
Any truthy reference read as authoritative, and the most plausible wrong target is the failed
earlier attempt, whose arms shared a topic and so could not attribute expiry at all.

**What now decides.** `r2_authority.retrieve_expiry_authority` fixes the identity set from committed
evidence — candidate `1968384…`, tree `17d75ef9…`, parent `2dc0b614…`, publication `b06ff9c…`, run
`attempt-09`, control `A7-R2R2-G03C` — and requires a reference to reproduce all of it. Evidence
digests are measured from the committed bytes.

**Measured.** Accepted on the real authority; refused for arbitrary truthy reference (including a
bare string, which raised before it refused), wrong candidate, wrong run, wrong control, missing
evidence, digest mismatch, confounded same-topic arms, unmet causal property, and absent
`causal_requirements` block.

The causal rule is exercised directly, not only through retrieval: mutating a property through
retrieval changes the evidence digest, so the digest check fires first and the causal rule is never
reached — a refusal that looks like proof and is not. Against the field it consumes, the baseline is
accepted and the mutation is refused.

Authority was retrieved from the accepted run's own committed evidence. The experiment was not rerun
and no authority was manufactured.

## R03 — the genuine G04-CASES record

The real node
`tests/test_21_r3r1_connected_corrections.py::test_r3r1_g04_parameter_case_substitution_is_detected`
was executed in a fresh run root, and the record it emitted was captured byte-identical
(`sha256 90ee22ae…`; session exit 0, 1 collected, 0 failed). No in-process reproduction, no record
assembled from manifest expectations. The node needs only the recorder fixture, so no broker or TLS
was involved and nothing about runtime qualification is implied.

Its claims were re-derived from an independently established manifest and reconciliation
expectations — verdicts, node sets, reason codes and violation codes all recomputed, never read out
of the record under test. Twelve genuine mutations are refused; the unmutated baseline is accepted.

Two mutations were accepted on the first pass and both were our fault, recorded rather than quietly
replaced: `SWAP_REASON_CODES` was a genuine no-op, and
`STRIP_SWAPPED_VIOLATIONS_TO_LOOK_CLEAN` exposed that violations were never consumed.

## R-AUTH — authorization entrypoint

`r3_cli._verifier_stage` is driven against an isolated disposable manifest on a fixture-only identity
set, with the authority constructed by the real `r3_cli.ExactPopulation`. The baseline is authorized
before any mutation is judged, so each refusal is attributable to the mutation and not to a fixture
too incomplete to pass anything.

Refused: `PARAMETER_CASE_SUBSTITUTION`, `REQUIRED_SELECTOR_REMOVAL`,
`UNAUTHORIZED_SELECTOR_ADDITION`, `EQUAL_CARDINALITY_IDENTITY_SUBSTITUTION`,
`EMPTY_REQUIRED_POPULATION`, and a population disagreeing with the authority. Mode populations stay
56 / 99 / 165, re-measured from the real authority.

The first fixture refused everything including the baseline because records omitted the parameter
case, the case-qualified node id and the six mandatory run artifacts. Refusals from that state would
have proved nothing, so the fixture was corrected before anything was recorded.

## R04 — this evidence set and its counts

21 unique artifacts, each verified three ways from committed Git objects: parse, completeness, and
committed-artifact verification. That is **21 unique artifacts and 63 verification operations**.
These are different domains and are not interchangeable: 63 operations over 21 artifacts is three
checks each, not 63 artifacts.

Consumed-manifest digests are likewise distinct domains — entry, intermediate and final — and each is
recomputed from the bytes actually consumed. The final digest is not a reuse of any earlier value.

## What this checkpoint does not establish

Qualified runtime execution is unchanged and still unavailable: OpenSSL 3.0.20 is not 3.0.22, and
`mosquitto` is absent. No live TLS or transport verification was run or claimed, and the historical
diagnostic classifications above are retained as historical rather than re-presented as current
transport qualification.

`A7_FINAL_ACCEPTANCE=CENTRAL_AUTHORITY_ONLY`. Phase A remains `EXECUTED_NOT_CERTIFIED` with
enclosing exit 1, and Phase B remains `ELIGIBLE=false`; the committed-artifact verification in this
checkpoint does not retroactively certify either.
