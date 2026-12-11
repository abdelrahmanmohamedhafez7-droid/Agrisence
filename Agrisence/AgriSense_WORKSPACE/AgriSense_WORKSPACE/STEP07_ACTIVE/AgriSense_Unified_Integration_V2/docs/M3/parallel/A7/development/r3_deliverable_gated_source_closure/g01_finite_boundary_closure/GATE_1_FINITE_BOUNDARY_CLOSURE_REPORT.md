# A7 Gate 1 — Finite Boundary Closure

Four finite corrections and one documentation package. Gate D is frozen and was executed
unchanged, not reimplemented. General Gate 1 reimplementation is prohibited, so nothing here
re-runs the broad 86 / 56 / 55 / 99 / 165 campaigns.

| gate | cases | result |
|---|---|---|
| A — TLS diagnostic positions | 33 | all passed |
| B — expiry authority anchor | 18 | all passed |
| C — record identity assignment | 14 | all passed |
| D — authorization (frozen) | 10 | all passed |
| E — immutable boundary | 7 | all passed |
| **total** | **82** | **all passed** |

## A01 — diagnostic positions

The emitter wrote its offsets under `observed`; the contract resolved
`evidence.diagnostic_line_offsets`. The verifier guarded the field with `isinstance(..., list)`, so
when the field was absent the check did not fail — it never ran. A check that disappears along with
its input is not a check.

Emitter and contract now agree on one location. Positions are mandatory, strictly typed
(non-negative integers, `bool` excluded), and must match both the line count and the measured
window. Offsets remain character offsets in the decoded log, not byte offsets.

A second defect surfaced while proving `ACTUAL_EMITTER_SHAPE=ACCEPTED`: the contract required
`broker_identity` = `envelope_tls`. No broker of that name exists anywhere — the real `BrokerSpec`
is named `tls`, and the emitter writes that name straight through. Genuine emitted evidence would
have been **refused**. It is corrected, and the acceptance harness now derives the identity by
calling the real emitter, aborting loudly on any disagreement. That guard was verified to bite by
reintroducing the fabricated name.

No live TLS was run. Overlapping-live-exchange correlation remains explicitly pending.

## B01 — expiry authority anchor

Absent `authority_evidence_base`, the root resolved to `Path(evidence_root)` — cwd-relative,
directly contradicting the comment above it. Resolution now uses the trusted A7 repository anchor;
a declared base is still honoured.

Proven from `/tmp`: the old path does not exist there, the new anchor resolves, and the authority is
accepted. The acceptance cases use the **unmodified** manifest, so what ships is what is proven.

The reference now also binds `parent` and the full 40-hex publication. The previous 7-character
prefix could not express publication identity — it compares equal to any commit sharing those seven
characters.

## C01 — record identity

`run()` read the expected identity from the record under test. Any self-consistent forgery — invented
candidate, tree, run and producer, mutually consistent — satisfied that comparison and authorised
itself. Identity now comes from an independent assignment. Measured both ways: the forgery is
**accepted** under the old logic and **refused** now.

The record's real identity is candidate `6ac63f8a…` / tree `c6fa3c39…`. An earlier packet stated
`f2792c7…` / `8de4b160…`, which belong to the separate 55-control Gate E regression execution. This
is corrected additively; the raw record is untouched (sha256 `114b7b9b…`, unchanged).

## E01 — immutable boundary

`committed_bytes` read `git show HEAD:<path>` while the inventory declares a separate immutable
boundary. The generator did the same, so expectations were recorded from one commit while naming
another. Both now resolve at the declared boundary, and its measured tree must equal the declared
tree or the run refuses.

Mandatory coverage is derived **independently of the supplied inventory**: taking required coverage
from the inventory it validates is circular, since an inventory that omits an artifact would define
that artifact as unnecessary. The m06 committed-verification object and `r4_manifest.py` are
required.

`HEAD_DIFFERENT_FROM_DECLARED_BOUNDARY` is proven on the one object that genuinely differs between
the two commits: 8178 bytes at the boundary, 8429 at HEAD. A HEAD-reading implementation refuses
that object; this one accepts it, which is what shows the boundary is what gets read.

The 37-artifact / 111-operation domain is preserved as a subset and the 21/63 m06 domain kept
distinct. The boundary tree carries manifest `54c26868…`; the final recomputed manifest is
`aa971c45…`. Generation is deterministic — regenerating twice is byte-identical — and the identity
file agrees with the digested manifest on disk.

## Package B — read-only

Source-callsite and execution-dependency map for Phase A construction, the immutable summary
preimage, prepublication eligibility, stages, protected-ref observation, packaging and manifest
verification, and fresh committed-object verification.

`GATE_2_EXECUTABLE_CHANGES=0`. `GATE_2_EXECUTION=NOT_RUN`. Appendix 1 is reference only.
Phase A/B orchestration was not modified.

## Preserved

`PHASE_A=EXECUTED_NOT_CERTIFIED`, `PHASE_A_CERTIFIED=false`, `PHASE_B_ELIGIBLE=false`, enclosing
process exit 1. Gate D frozen and unmodified.
