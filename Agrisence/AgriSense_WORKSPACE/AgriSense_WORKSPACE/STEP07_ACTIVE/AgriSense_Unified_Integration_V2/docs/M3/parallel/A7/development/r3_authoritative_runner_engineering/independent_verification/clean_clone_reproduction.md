# Independent reproduction from a clean clone

Purpose: demonstrate that the R3 machinery, the control manifest and the host-only control
population do not depend on the state of a working checkout.

Source of truth: `https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git`,
branch `arena/2992a1da-agrisence`, head `342ebc0611ccf974bdbe4485d259f15f02e524f0`.

## Manifest reproduction

Fresh clone, manifest regenerated from source and live collection:

```
control_count=137
test_node_count=113
manifest_sha256=a6a592352694f75722ead8d0f72d05ab749810c94a4aa89f04e29b0272938128
```

Committed manifest file digest in the same clone:
`a61d4fbbff668fb3cb0bbf47f68a19e52d9326bdcc9f4425334688ca5a98898e`

Byte-identical to the working checkout. The manifest is a function of source, not of environment.

## Host-only control population

```
47 passed
```

## Connected pipeline

```
ENTRY_GATE .. MANIFEST_COMPLETENESS   pass
COMMITTED_ARTIFACT_VERIFICATION       stops: evidence not yet committed
```

Identical behaviour to the working checkout, including stopping at the same honest boundary.

## One negative result, recorded because it looked like a defect and was not

A `--depth 1` shallow clone makes `test_r3a_valid_entry_gate_path` fail with
`CANDIDATE_PARENT_MISMATCH`. That is correct: the gate requires the candidate parent commit, and a
shallow clone genuinely does not contain it. The gate refusing an unverifiable parent is the
intended behaviour. Re-running in a full clone gives 47/47. Shallow clones must therefore not be
used to validate entry-gate behaviour.
