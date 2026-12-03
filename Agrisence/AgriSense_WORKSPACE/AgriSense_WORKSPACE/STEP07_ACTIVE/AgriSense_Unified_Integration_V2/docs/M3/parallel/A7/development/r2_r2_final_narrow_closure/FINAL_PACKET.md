# A7-CP01-R2-R2 — final coordination packet

| item | value |
|---|---|
| checkpoint | `A7_CP01_R2_R2_FINAL_NARROW_CLOSURE` |
| branch | `arena/2992a1da-agrisence` |
| final commit | set in the commit that contains this file; the packet is committed last |
| final tree | recorded with the final commit |
| passing candidate | `196838422483c7360e7959bc8a801877cbbf9418` (tree `17d75ef9…`) |
| runtime reconstructions used | **1 of 1** (`<runtime_root>`, `PROVISION_COMPLETE`) |
| final focused execution | 4 collected, **4 passed**, exit 0, 21.43 s |
| isolated namespace | inner `net:[4026532577]` vs host `net:[4026531840]`, `lo` only |
| stray ref `arena/2992a1da-agrisense` | unchanged `1cabc3467dbad731953261027defbb72712413ab` before and after every push |
| publication verification | fresh `git fetch` of the remote: 204/204 manifest digests match, 0 missing |

## Attempt ledger

Nine focused executions were run against the single provisioned runtime. Every failure is preserved
under `attempt_NN_failed/` with its own `ATTEMPT.md`, raw broker logs, subject ACLs and receiver
journals. No failing attempt was deleted, retried-by-overwrite, or described as a success.

| # | candidate | result | cause of failure |
|---|---|---|---|
| 01 | `d360c87` | 0/4 | receiver names did not match the `r1-` profile invariant; a `None` experimental topic; a vector id (`command`) that is not a canonical vector |
| 02 | `8cbc5a7` | 1/4 | G06 first passed; retained read used a device principal with no read ACL, structural rows had no in-run observation to cite, population assertion was wrong |
| 03 | `ef629ca` | 2/4 | G04 and G06 passed; both experiments shared one broker directory and the second start truncated the first's log; prior-observation attribution assertion was wrong |
| 04 | `0686432` | 3/4 | G02 passed; the probe principal held `a7/v1/#` only and could not read the trusted prefix at all |
| 05 | `6be8e2a` | 3/4 | stopped at preflight: my ACL amendment tripped `UnsafeACL` — the finite baseline correctly refused it |
| 06 | `bbc98b6` | 3/4 | matched a raw payload digest against an envelope digest field, so a delivered retained value read as absent |
| 07 | `d63da2a` | 3/4 | expiring arm verified; the comparison arm was read through an already-subscribed receiver, so it arrived live (`r0`) not retained |
| 08 | `1968384`¹ | 3/4 | `AttributeError`: `BoundaryProcess` has `stop()`, not `close()` |
| 09 | `1968384` | **4/4 PASS** | — |

¹ attempt 08 ran the same candidate as 09; only the harness call was corrected.

Six of the eight failures were defects in **my measurement instrument**, not in the system under test:
principal-scope, digest domain, subscription ordering, and shared-state collisions. Each was fixed by
changing the instrument or making it symmetric, never by relaxing an assertion. Two were correct
safety refusals of my own doing (`UnsafeACL` in 05, the `r1-` invariant in 01).

## What is now established

1. Finite original-evidence preservation — DELIVERED.
2. G02 emitted-field correction, verified against the exported 51-row artifacts — DELIVERED.
3. G04 temporal correction, presence split from validation — DELIVERED.
4. Causal expiry — **ESTABLISHED**, both arms measured by fresh mandatory receivers, with a
   non-expiring comparison arm surviving, a live sentinel admitted afterwards, exactly one publish to
   the expiring topic, and no clear or replacement.
5. Six camera-specific ACL denials at PUBACK 135 plus a permitted camera-originated positive —
   **ESTABLISHED**.
6. Prospective evidence and package — DELIVERED, with 17 previously-unpublished logs recovered.

## Corrective disclosure

A pre-existing ignore rule (`*.log`) was silently excluding all broker logs and the runtime provision
transcript from every commit, including one record that Stage 1 had described as captured. This was
found by verifying the published artifacts from the remote rather than trusting a local commit. All 17
files are now published as byte-identical `.log.txt` derivatives; the mapping, per-file digests and
limitations are in `PUBLICATION_GAP_CORRECTION.json`. The repository's ignore rules were not modified
and no published artifact was overwritten.

## Not established — scope of this packet

* `R2_G03A_BROKER_SESSION_CONTINUATION` — **NOT_ESTABLISHED**
* `R2_G03C_EXPIRY_CAUSAL_VERIFICATION` — **ESTABLISHED** (this checkpoint)
* `MQTT_BROKER_SESSION_CONTINUATION` — **NOT_ESTABLISHED**
* `ORIGINATING_DEVICE_RECONNECT` / `APPLICATION_SESSION_AUTHORITY_AFTER_RECONNECT` —
  `PREVIOUSLY_ACCEPTED_BOUNDED`, unchanged

No production session, replay, clock, freshness, command, storage or credential authority is
implemented or implied. No threshold was invented. Behaviour established here is that of the selected
synthetic transport profile against synthetic principals; it is not evidence about real cameras,
hardware, or production effects.

`R2_FINAL_CLOSURE=NOT_SELF_AUTHORIZED` · `A7_FINAL_ACCEPTANCE=NOT_SELF_AUTHORIZED`.

## Stop condition

The six authorized objectives are discharged and published. R3 and R4 were not started, no PR was
opened, nothing was merged, and no further runtime reconstruction was consumed. Work stops here for
independent final R2 review.
