# A2-R2-C — F03 production correction eight-condition justification

Authorized correction: `A2_CP02_R2_CONTINUATION` (S4-F03
`AUTHORIZED_BOUNDED_CONTRACT_CORRECTION`).  Single production file:
`agrisense/adapters.py` (inconclusive-branch raw-label validation only).
No other production file, no new production helper, no
`images.py` change.

## Condition 1 — Existing S4 independent test demonstrated an observable contract error

R1's independent S4 suite (`tests_disease/test_parallel_s4_f03_inconclusive_partitions.py`,
historical run `9988760…`/`85db2d6…`) demonstrated the observed
pre-correction behavior on the real route: serializable malformed raw labels
were exposed as HTTP 200 provenance (`raw_predicted_class` passthrough of
int/bool/list/dict/empty/unsupported strings) and non-serializable values
produced HTTP 500.  The repro (raw injection at the model-execution seam +
real route) is preserved in the updated test file; historical logs
`evidence/raw/r1-full-regression.log` remain untouched as historical facts.

## Condition 2 — No simpler consumer-owned normalization boundary

The exposed raw provenance is produced at exactly one shared boundary:
`agrisense/adapters.py::predict`'s inconclusive projection — the last point
before the payload enters JSON serialization and both the standalone and
integrated consumers.  Downstream consumers (`rules_bridge`, `rule5_guidance`,
workflow assembly) receive the already-projected envelope; validating there
would require editing shared consumer files outside the A2 write ownership
(`rules_bridge.py`, `api/app.py`, `api/unified_workflow.py` — all shared,
denied).  No lane-owned wrapper exists on the production path.  Therefore the
adapters projection is the only correctable boundary within the authorized
write scope.

## Condition 3 — Existing normalization contract established

The accepted contract (CP02 ledger, F03 R1 partitions, F04 lifecycle tests)
fixes the inconclusive envelope: `predicted_class=None`, `rule_label=None`,
`confidence=0.0`, `status='inconclusive'`, with `raw_predicted_class` as
provenance.  The correction preserves this envelope byte-for-byte for
permitted raw values and extends it with a pre-serialization gate for
impermissible raw values (fail closed as `PredictionContractError` → HTTP
503).  Raw-confidence discard behavior is untouched.

## Condition 4 — No weights, detector labels, preprocessing or thresholds changed

`git diff` for the correction touches only `agrisense/adapters.py` inside the
inconclusive branch.  No model weight, detector label, calibration,
preprocessing, threshold, matrix-generator, runtime script or requirements
file is modified.  The frozen cucumber source
(`models/cucumber/v1/inference.py`) is read (not written) solely to derive
sentinel applicability for the selected registry entry.

## Condition 5 — No blanket conversion and no silent normalization

The gate performs a strict type check first (`isinstance(label, str)`), then
membership against the selected entry's `classes`, then an exact sentinel
test (`label == 'Not Supported'`) that additionally requires the selected
entry's `adapter_type == 'cucumber_hybrid_v1'` **and** the registered
implementation artifact to actually contain the sentinel.  There is no
`str()` coercion, no defaulting to `None`, no broad exception swallowing, and
the classified path is untouched.  The tomato entry (whose `implementation`
key points at `agrisense/adapters.py` itself) is rejected for the sentinel by
the `adapter_type` clause, so the sentinel is never accepted
indiscriminately.

## Condition 6 — Deterministic independent route tests exist

`tests_disease/test_parallel_s4_f03_inconclusive_partitions.py` (29 tests)
exercises the standalone route (`POST /api/v1/disease/predict`) and the
integrated route (`POST /api/v1/workflow/monitor`) with deterministic
model-execution seams: permitted partitions → HTTP 200 with exact envelope;
eight malformed partitions (empty, unsupported string, int, bool, list,
mapping, NaN, non-serializable) → HTTP 503 with the exact contract detail,
never 200/500; cucumber sentinel positive; tomato sentinel negative;
cucumber unsupported-string negative; integrated contract errors re-raised as
503 (no `monitoring_partial` degradation).  Focused run:
`evidence/raw/r2c-f03-focused.log` (29 passed).

## Condition 7 — Rollback equals a single-file revert

Rollback = `git revert` of the single `agrisense/adapters.py` hunk (or
manual restore of the inconclusive branch to its previous five lines).  No
other production file participates; tests remain valid historical records of
both behaviors (the file documents the R1→R2-C behavior change explicitly).

## Condition 8 — No claim that all prior results remain behaviorally identical

This correction intentionally CHANGES observable behavior for malformed raw
inputs: HTTP 200 raw passthrough and HTTP 500 serialization failures become
HTTP 503 contract rejections.  R1's historical results (6325 passed, JUnit
6326, focused runs) remain historical facts attributed to source `9988760…`
and are never re-attributed to the R2 source.  The final R2 regression will
be a separate, newly executed run attributed only to the committed R2 tree.

## Sentinel derivation (registry/implementation/version contract)

| Check | Cucumber v1 | Tomato v1 | python_plugin_v1 |
|---|---|---|---|
| `adapter_type == 'cucumber_hybrid_v1'` | yes | no | no |
| registered implementation contains `'Not Supported'` | yes (`models/cucumber/v1/inference.py:417`) | n/a (short-circuit) | n/a (short-circuit) |
| sentinel accepted | **yes** | no → 503 | no → 503 |

The frozen cucumber README documents the sentinel semantics ("Not Supported
currently represents an unreadable or…").  No other label outside
`entry['classes']` is accepted for any model.
