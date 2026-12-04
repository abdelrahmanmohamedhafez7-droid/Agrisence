# Residual C - Phase A completeness and Phase B verification

## What was wrong

The accepted Phase A record carried **13 of the 17 required fields**, with `candidate_tree` explicitly
`null`, and its `run_summary_digest` was computed as
`sha256(json.dumps(summary, sort_keys=True))` - over a serialisation whose separators and whitespace
are Python defaults, not part of any file. Phase B could therefore never recompute it. Worse, the
summary it purported to digest (`run_summary.json`) is **not present in the accepted evidence at all**,
so the digest bound Phase A to nothing that could be read back.

Nothing enumerated the required fields, and nothing recomputed the digest, so both gaps were
invisible. Measured on the real accepted record:

```
fields absent : candidate_parent, executed_controls, population_count,
                run_summary_sha256_preimage_algorithm
fields empty  : candidate_tree
digest        : PHASE_A_SUMMARY_PREIMAGE_ALGORITHM_UNSTATED
run_summary.json present in accepted evidence: False
```

## What now holds

**Phase A** (`write_phase_a`) now carries all 17 fields from `PHASE_A_FIELDS`, states its preimage
algorithm as `sha256(raw file bytes of run_summary.json)`, and refuses to write a record that fails
its own completeness check instead of publishing one that claims authority it does not carry. The
outcome remains `EXECUTED_NOT_CERTIFIED` with `certified: false`.

**Phase B** (`finalize`) now:

* refuses a Phase A that is missing or empty in any required field
  (`PHASE_A_RECORD_INCOMPLETE`), including the null `candidate_tree` case;
* reads `run_summary.json` and recomputes the digest **from its bytes**, refusing a stated digest that
  does not match (`PHASE_A_SUMMARY_DIGEST_NOT_THE_SUMMARY_BYTES`);
* refuses a manifest row that is malformed, that names the same path twice
  (`EVIDENCE_MANIFEST_MALFORMED`), or that declares a byte count the file does not have;
* reads the published bytes out of a **separate object store** fetched from the authenticated remote
  and re-hashes them, so a published artifact that differs from the local one is refused
  (`FETCHED_REMOTE_ARTIFACT_DIGEST_MISMATCH`) rather than passing on path presence.

A byte-count discrepancy is reported as an *evidence* failure, not a formatting one: the manifest is
well formed, the artifact is simply not the one it describes. Conflating the two hides which happened.

## Evidence in this directory

`c_finalizer_refusal_controls.json` - 12 controls, all through the real `finalize()`, each on an
isolated fixture repository with its own bare "remote":

| Control | Observed reason |
| --- | --- |
| C3-VALID_FIXTURE_FINALIZES | (none - finalized) |
| C3-NULL_CANDIDATE_TREE | `PHASE_A_RECORD_INCOMPLETE` |
| C3-MISSING_RUN_SUMMARY_DIGEST | `PHASE_A_RECORD_INCOMPLETE` |
| C3-MISSING_PREIMAGE_ALGORITHM | `PHASE_A_RECORD_INCOMPLETE` |
| C3-STALE_SUMMARY_DIGEST | `PHASE_A_RECORD_INCOMPLETE` |
| C3-MISSING_CANDIDATE_PARENT | `PHASE_A_RECORD_INCOMPLETE` |
| C3-PHASE_A_CLAIMS_CERTIFICATION | `PHASE_A_DOES_NOT_REQUEST_FINALIZATION` |
| C3-DUPLICATE_MANIFEST_ROW | `EVIDENCE_MANIFEST_MALFORMED` |
| C3-MALFORMED_MANIFEST_ROW | `EVIDENCE_MANIFEST_MALFORMED` |
| C3-MANIFEST_BYTE_COUNT_MISMATCH | `LOCAL_ARTIFACT_DIGEST_MISMATCH` |
| C3-LOCAL_ARTIFACT_ALTERED | `LOCAL_ARTIFACT_DIGEST_MISMATCH` |
| C3-PUBLISHED_BYTES_DIFFER | `ARTIFACT_ABSENT_FROM_FETCHED_REMOTE`, `FETCHED_REMOTE_ARTIFACT_DIGEST_MISMATCH` |

11 refusals, 1 positive that must actually finalize. A refusal set without that positive sibling would
prove only that the finalizer refuses everything.

## Qualification

Every fixture is a throwaway repository under `/tmp` with its own local bare remote. **No real remote
reference is created, moved or deleted by any control.** The fixture is laid out at the same paths the
finalizer recognises, so the finalizer's own rules apply unweakened rather than being relaxed for the
test.

No runtime exists in this session, so no runtime-dependent result is claimed.
