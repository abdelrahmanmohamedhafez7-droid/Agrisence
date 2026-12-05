# SECTION 10 packet — F04_ENTRY_CONSUMER_GATE

## Disposition

P1, P2 and P3 close on the evidence here. R1 is conserved as measured; R5 uncertainty is
preserved. No dependency prevented closure.

## Recommendation

**F03 bounded freeze** — reuse the frozen F03 simulation components for F04 entry, with
**qualified exact-candidate verification still pending**. No further F03 architecture cycle and
no new architecture package.

F04 actual transport, when and if Central authorizes it, must still use the accepted immutable
A7 handoff, actual F02 authority (R3), the A5 wrapper fail-closed and A6 strict reconciliation
before any applicable reuse. A4 P12 remains downstream.

## Arithmetic (additive only)

| population | value | status |
|---|---|---|
| this checkpoint F03 collection | 225 collected = 224 passed + 1 named env skip | **new run at c3beeee0** |
| prior measured F03 baseline | 215 | historical, preserved, 0 node IDs lost |
| added this checkpoint | 10 | P1 ×4, P2 ×3, P3 ×3 |
| F02 dependency subset | 785 passed | re-executed for regression |
| targeted mutants | 6/6 killed | new guards only |
| historical F02-C / domain | 192 / 161 | historical, NOT re-run, NOT restated |

## Artifact index

| artifact | what it shows |
|---|---|
| `00_PINNED_SCOPE.txt` | the finite path set, pinned BEFORE edits, and the control inventory |
| `01_CORRESPONDENCE.md` | P1/P2/P3 resolution against Central's findings |
| `02_REMAINING_BLOCKERS.md` | what stays pending; explicit non-claims |
| `junit_f03_f04_entry_gate.xml` | exact collection at the executed candidate |
| `pytest_f03_f04_entry_gate.txt` | same run, plain output |
| `f03_collection_ids.txt` | the 225 collected node IDs |
| `node_id_conservation.txt` | 215 prior IDs conserved, 10 added, 0 lost |
| `junit_f03_dependency_f02_subset.xml` | F02 dependency subset (785) |
| `pytest_f03_dependency_f02_subset.txt` | same, plain output |
| `targeted_mutation_sweep.py` | the finite causal mutant sweep, executable |
| `targeted_mutation_result.txt` | 6/6 killed |
| `probe_r1_r5_state.py` | R1/R5 post-state probe, executable |
| `r1_r5_durable_post_state.txt` | measured before/after/repeat/reopen |
| `runtime_identity.txt` | dev runtime; qualified runtime absent |
| `executable_scope.txt` | exact files changed |
| `execution_candidate.txt` | the commit/tree/parent executed |
| `ARTIFACTS.md` | independent inventory: repo-relative paths, bytes, SHA256 |
| `VERIFICATION.md` | separately published verdict over that inventory |
