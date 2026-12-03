# Coordination field corrections (G07 / §11)

Additive corrections only. The previous historical records are not rewritten.

## 1. The "zero pull requests" claim was wrong, and wrong in scope

The R4-R3-R2 packet stated:

```
PULL_REQUESTS_TO_DATE=0
```

That is **incorrect**, and Central is right to reject it. I measured pull requests
only in the immediate lane I was working on and then generalised the result to the
entire repository. Measured now against the authenticated repository:

| # | Title | Head branch | State |
|---|---|---|---|
| 7 | A7-CP01-R3: connected authoritative-runner machinery (host-only scope closed) | `arena/2992a1da-agrisence` | open |
| 6 | M3-E — Software-Only Greenhouse Ventilation and Persistent Servo Simulation | `arena/m3-e-ventilation-simulation` | open |
| 5 | M3-D — Common Irrigation Decision Architecture + Persistent Servo Simulation | `arena/m3-d-irrigation-simulation` | open |
| 4 | M3-C: Optional NPK participation, soil texture and bounded nutrition assessment | `arena/m3-c-soil-nutrition` | open |
| 3 | M3-B — Real AI Model Integration | `arena/m3-b-ai-integration` | open |
| 2 | M3-A — AI, Rules, Six-Journey and Embedded Architecture Audit | `arena/m3-a-audit` | open |
| 1 | Gate05: comprehensive 18-crop catalog, Rule 2 rebuild, owner review package | `arena/38ada4cb-agrisence` | open |

The correct disposition distinguishes three separate things:

- **No unauthorized merge established on Central.** `MERGE_COMMITS_IN_INCREMENT=0`,
  `MULTI_PARENT_COMMITS=0`. This remains true.
- **No Central-created PR within the inspected scope.** The authorized execution
  branch `arena/b7904c38-agrisence` is the head of **no** pull request; verified
  explicitly rather than inferred.
- **An existing independent A7 PR incident.** PR #7 exists on
  `arena/2992a1da-agrisence`, which is a different branch. It predates and is
  outside this lane. Its head ref is recorded here as observed and was **not**
  consumed, merged or modified: `refs/heads/arena/2992a1da-agrisence` =
  `2ec799fa045ecb3747d8250e9dc0237fc3969e0b`.

So `PULL_REQUESTS_TO_DATE=0` should read
`PULL_REQUESTS_IN_THIS_LANE=0 / PULL_REQUESTS_TO_DATE=7 (1 A7, 6 M3-line)`.

## 2. The R25 disposition contradicted the index

The previous packet carried both:

```
F05_R25_ADOPTION_DECISION=R25_ADOPTION_NOT_REQUIRED
```

and an index entry stating that candidate-specific proof-source adoption *is*
required. Those cannot both stand. The measured facts settle it:

- the original R25 node runs a strict audit that hard-codes
  `/home/user/.cache/agrisense-b32` and requires `HOME`, `XDG_CACHE_HOME`,
  `TORCHINDUCTOR_CACHE_DIR`, `TRITON_CACHE_DIR` and `AGRISENCE_BUILD_TOOLS` to be
  contained inside it, plus an A1-rooted `TMPDIR` and A1-rooted evidence directory;
- on this candidate that root does not exist and must not be spoofed.

Corrected value:

```
F05_R25_ADOPTION_DECISION=R25_CANDIDATE_SPECIFIC_PROOF_SOURCE_ADOPTION_REQUIRED
F05_R25_CANONICAL_EDIT_APPLIED=NO
F05_R25_ADOPTION_STATUS=PROPOSAL_ONLY_PENDING_CENTRAL_AUTHORIZATION
```

`NOT_REQUIRED` was wrong: adoption *is* required, it just is not authorized yet.

## 3. What was actually delivered for R25 in this checkpoint

Because implementation of a candidate-specific helper **was** authorized, the
replacement now exists and passes both positive and negative controls:

- `candidate_strict_preflight.py` — full predicate-by-predicate reconciliation
  (`G05_COMPLETE_R25_PREDICATE_RECONCILIATION`);
- `g05_candidate_preflight_controls.py` — 14/14, one broken predicate per control.

The **canonical** R25 test and the historical strict audit remain unmodified. The
exact adoption patch is returned for review and **not applied**.
