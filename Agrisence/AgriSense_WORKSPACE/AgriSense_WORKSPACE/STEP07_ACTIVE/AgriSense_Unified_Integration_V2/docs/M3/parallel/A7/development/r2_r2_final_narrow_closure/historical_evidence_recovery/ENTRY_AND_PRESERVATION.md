# Stage 1 — entry verification, surviving-evidence preservation, digest-domain reconciliation

Checkpoint `A7_CP01_R2_R2_FINAL_NARROW_CLOSURE`. This file records **actual** measurements taken at
entry. Nothing here is inherited from a narrative; every value was re-measured in this session.

## 1. Entry identities (measured)

```
utc                         2026-12-03T17:25:06Z
repository_root             /home/user/a7r2r2/repo
origin                      https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git
symbolic_branch             arena/2992a1da-agrisence
HEAD                        8ec553fa08612cc81bdbfed12a3582eab7064500
HEAD^{tree}                 28ec1d32d17822959b200795ca24ce287c71ac33
HEAD^                       96c705efe98dcbc111cdc2c3e58fa1834c48361e
common_baseline             d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d
common_baseline_tree        cf71d1ce232ab7dec89c947be0c9bf8dddb3f1d6
commits_ahead_of_baseline   57
commits_behind_baseline     0
staged / unstaged / untracked   0 / 0 / 0
ignored_entries             0
```

All three Central-listed continuation identities (`8ec553fa`, `28ec1d32`, `96c705ef`) match exactly.

### Cumulative path ownership (complete NUL census, untruncated)

```
git diff --name-only -z d57dfd05 HEAD     -> 463 paths
  inside docs/M3/parallel/A7/**           -> 463
  outside authorized scope                -> 0
status segmentation                       -> 463 x A (added), 0 modified, 0 deleted
```

This reproduces Central's independent figures (`463` cumulative distinct changed paths, `57` commits
ahead, `0` behind, `0` out-of-scope) and supersedes the earlier 300-path comparison, which was never
a complete ownership proof.

## 2. Checkout recovery

The previously assigned corrective checkout `/home/user/a7r2r1/repo` is **absent**, together with
every scratch file under `/home/user/a7r2r1` (16/16 probed files absent) and every temporary root
(`/tmp/a7r2r1-rt.*`, `/tmp/a7r2r1-run.*`, `/tmp/a7cp01*`, `/tmp/a7-r2.*`). This was established by
actual `test -e` probes recorded in `historical_evidence_recovery/survival_probe.txt`.

The exact published continuation was recovered through the previously authorized ordinary clone
mechanism into a new private root:

```
/home/user/a7r2r2                mode 700
/home/user/a7r2r2/repo           clean worktree, branch arena/2992a1da-agrisence
clone flags                      --no-hardlinks (no shared-object aliasing with any other tree)
post-clone status                0 entries
```

The anomalous checkout `/home/user/Agrisence` was **not** touched: re-verified as HEAD
`d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` with 87 untracked paths, exactly as at previous entry.
No reset, clean, normalization or overwrite was performed on it.

## 3. Frozen reference integrity (measured by `git ls-remote`)

| Reference | Expected | Measured | Result |
|---|---|---|---|
| `arena/39adb68d-agrisence` (A1) | `41db190a…b34a22` | `41db190a46bd7427c0077035df8d13c0ceb34a22` | match |
| `arena/33eb9825-agrisence` (A2) | `73075c29…43d150` | `73075c2952d1fc4d42a82735e09a883f5443d150` | match |
| `arena/eb780cb6-agrisence` (A3) | `2c3c4775…db76c4` | `2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4` | match |
| `arena/ab4efc72-agrisence` (A4) | `40ed0c3f…6e2d9` | `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9` | match |
| `parallel/a5-offline-tooling` (A5) | `40e6eb71…07dd` | `40e6eb71f4ffa1e720a82bcff31dd6ed13ae07dd` | match |
| `arena/797cdd6a-agrisence` (A6) | `0b811b56…4f0a7c` | `0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c` | match |
| `parallel/a7-secure-transport` (A7 immutable) | `d57dfd05…35c1d` | `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` | match |
| `arena/2992a1da-agrisence` (approved) | `8ec553fa…64500` | `8ec553fa08612cc81bdbfed12a3582eab7064500` | match |
| `arena/2992a1da-agrisense` (stray) | `1cabc34…413ab` | `1cabc3467dbad731953261027defbb72712413ab` | match |

No protected reference was modified, created or deleted.

## 4. Accepted historical evidence verification (recomputed, not assumed)

```
r2_r1_bounded_residual_correction/corrective_execution/EXECUTION_MANIFEST.json
  measured sha256   04863c5410956abff899f434089d4bac5cfc7aa8965a437198db60230b8ac981   (expected: matches)
  listed files      28
  recomputed        28/28 sha256 match, 0 missing, 0 size mismatch

r2_end_to_end_residual_policy/candidate_a5e26bba_execution/MANIFEST.json
  measured sha256   36ca8fd1e517b9a847fb0039cee204d1b0c0a150ef8a2dbdfa9821771fd20796   (expected: matches)
  declared/listed   42 / 42
  recomputed        42/42 sha256 match, 0 missing, 0 size mismatch
```

Note on method: the accepted R2 package lists its artifacts under the key `files`, not `entries`.
An `entries`-only reader reports `listed 0` and would have produced a false "nothing to verify"
result; both keys were checked and the 42 real artifacts were recomputed.

## 5. Preserved, unmodified, accepted results

`R1` stays closed. The historical 58-test development execution, R1 21-test execution, G01 14-test
execution, original R2 20-test execution and the corrective 9-test execution remain under their
original candidate identities with their original evidence. The four corrective attempt outcomes are
preserved verbatim:

```
ATTEMPT_01=4_PASS_5_FAIL   attempt_01_failed/
ATTEMPT_02=5_PASS_4_FAIL   attempt_02_failed/
ATTEMPT_03=6_PASS_3_FAIL   attempt_03_failed/
ATTEMPT_04=9_PASS_0_FAIL   corrective_execution/   (candidate 96c705ef, 11.97 s, exit 0)
```

No historical matrix, observation, transcript or runtime record was modified, and none will be. All
corrections in this checkpoint are **additive**: new files, plus new fields in the new artifacts.
The only in-place edits are to the shared harness modules that Central explicitly authorized
(`r2r1_reconcile.py`, `r2r1_temporal.py`), whose previous emitted artifacts stay untouched.

## 6. Historial claim that Central has rejected, and what this checkpoint does about it

```
R2_G03C_EXPIRY_CAUSAL_VERIFICATION = NOT_ESTABLISHED     (Central's disposition)
```

The previous declaration `EXPIRY_CAUSAL_VERIFICATION_ESTABLISHED` appears inside the published
artifact `corrective_execution/evidence/g03_expiry.json`. That artifact is **preserved unchanged**
under A7-REC-01. Instead of rewriting it, this checkpoint publishes an additive supersession:

```
development/r2_r2_final_narrow_closure/historical_evidence_recovery/G03C_SUPERSESSION.md
```

which names the exact defect (a second retained publish to the same rewritten topic could have
replaced the expiring value), withdraws the causal claim for that experiment only, and leaves the
transport observations themselves intact and correctly attributed. A new, separately attributable
causal experiment is implemented in §13 of the assignment.
