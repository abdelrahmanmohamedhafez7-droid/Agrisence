# D47 — coupled recovery remains OPEN; EXPERIMENTAL_NOT_ACCEPTED

## ENTRY_VERIFICATION
Local and authenticated remote execution entry: commit `caa99521e464429b42ceaf795162402b284e8845`, tree `497e33d947f84cf8772706d9d80b99f823778ffe`, parent `35b85ccb599dd91e3a5105231a6392e3461fadb8`. Authenticated Central `arena/b7904c38-agrisence`: `3649cc69e16ecd49d80ca08a0bf806738a1f888f`. The report, F03 recovery, F02 managed and F02 database blobs matched D47's specified identities; frozen F01 matched `33b3d6330de56f6df14e97790a25e30c21a0f45f`.

## RUNTIME_SURVIVAL
`junit-d47-entry-a06.xml`: 10 passed on entry/runtime check. Broker, plugin and Paho hashes matched D47; no runtime rebuild. This is not final integrated A06.

## CANDIDATE_PRESERVATION
D45 archive SHA256 `6a4b886619dfacc83516252fb1a9bc7bde246c30209dc51f9d5df5754172c3f7`: manifest, 26 payload files, lengths, hashes, safe member paths and tracked delta verified. No blind cumulative patch or destructive reset. Archive base is `67b3a205797de582a60ae1c418eb463225ee5422`, historical archived source/test tree `fed4558caa9fb322e292f0bcc9d34a046efafa35`. Current candidate is an unqualified working overlay and is not that historical tree.

`d47-sender-candidate-post-archive.patch` (SHA256 `2609a9e74175a22b64f310d38e4996fc946617669864b3abd60f59ad900ac4ce`) contains the exact new adapter and test changes relative to the preserved 26-file archive, including the new exhaustion test. It is quarantined evidence, not runtime activation. Its safe application to a fresh reconstruction of archived source/tests was checked; all 21 resulting source/test files byte-matched the current candidate. No keys, databases or runtime installations are included. The earlier test-only intermediate delta is also retained.

## TRUSTED_ASSIGNMENT_RELATIONSHIP
OPEN. The actual supervised entry accepts an F03 assignment plus configuration containing `f02_root` and a dynamically loaded domain factory. The test domain factory obtains its owner database from `domain_config`. No durable pre-established relationship among those paths and an authority trust anchor was implemented or proven. `RecoveryStores` alone is not authority.

## COMPLETE_CROSS_STORE_REVIEW
OPEN. No complete semantic review, sender-death attestation, two-pass revalidation or signed assignment-specific authorization was implemented. The D46 logical token is not such a review.

## ACTUAL_F02_WAL_QUALIFICATION
**FAILED SAFETY CONTROL.** `tests/test_f02_d47_checkpoint_gap.py` exercises a populated disposable F02 database using the actual D46 `RecoveryExclusion`. With F03 and F02 flocks and F03/owner SQLite writer reservations still held, it rolls back the F02 writer reservation to run `PRAGMA wal_checkpoint(TRUNCATE)`. A distinct process then opens the actual F02 SQLite path with the real `services.persistence.GreenhouseStore` and successfully commits one `add_light_samples` row. `junit-d47-f02-checkpoint-gap-initial.xml` records the failed required-exclusion assertion and actual output `domain rows committed: 1`; the exact initial test source is preserved as evidence text.

The F02 gateway executor and F02-C worker use `ManagedSimulation` and its flock. However `services.persistence.GreenhouseStore._connect` and domain services do not use that flock; `api/app.py` also accepts an `AGRISENSE_DB_PATH` for a `GreenhouseStore`. Thus it is not sound to infer all supported domain writers are excluded by the F02 flock once the SQLite reservation is released. This test demonstrates that concrete same-database configuration; it is not a claim that every deployment aliases its stores. No WAL or SHM was deleted and no physical fingerprint was published. The maintained executable safety control explicitly xfails only on the demonstrated successful unauthorized write (`junit-d47-f02-checkpoint-gap-known.xml`, 1 xfailed); unrelated subprocess errors do not count as the known gap. This xfail is **not a pass**.

## COUPLED_RECOVERY_IMPLEMENTATION
OPEN. No coupled F02/F03 executor, peer admission guards or baseline transition was implemented; neither ordinary interrupted-state guard was weakened. The checkpoint race prevents a safe physical fingerprint publication based on the present boundary. No actual takeover or physical actuation occurred.

## DURABLE_AUTHORIZATION_CONSUMPTION
OPEN. No trusted assignment-specific signing authority, single coupled durable journal writer or one-use consumption protocol exists.

## COUPLED_CRASH_TRANSITION_RESULTS
OPEN; no coupled durable transition exists to interrupt.

## ACTUAL_POPULATED_RECOVERY_RESULT
NOT RUN. No authorized recovery executor exists. The D46 gateway death control was not a recovery.

## ORDINARY_F02_RESTART
OPEN after recovery; D46 showed ordinary admission refuses the interrupted marker.

## ORDINARY_F03_RESTART
OPEN after recovery; D46 showed ordinary admission refuses ACTIVE.

## ACTUAL_GATEWAY_RESTART
OPEN after recovery.

## OWN_R01_TO_R16_DISPOSITIONS
OPEN; the checkpoint safety control is a failure, not completion of the ownership campaign.

## SENDER_IMPLEMENTATION
An unpublished experimental sender candidate now refuses before invoking Paho if the adapter's publication or subscription MID space is completely retired/in-flight. This conservatively counts retired plus active waiters. Four synthetic controls cover full exhaustion and the final available MID; they manipulate adapter test state, not Paho internals, and are not wire qualification. `junit-d47-mid-exhaustion-initial.xml` preserves two failures before the code change. The 60-test combined focused receipt includes those controls, actual supervised gateway and real broker authority freshness/expiry/lease-handoff controls.

This is not a complete MID solution: when only part of the MID space is retired, Paho chooses the MID inside its public `publish`/`subscribe` call, and current ambiguity detection occurs after invocation. A reused publication MID can already have been sent, so its outcome remains uncertain; no automatic session rotation, fabricated cancellation, Paho private-state change, or assumption of no send was introduced. Complete SUP/H/SHT/W qualification and safe partial-reuse handling are still needed before sender runtime publication.

## SUP_H_SHT_W_DISPOSITIONS
OPEN as complete campaigns. `junit-d47-sender-independent-focused.xml`: 44 passed, 3 failed. The expiry unit test now explicitly bypasses only its sender fence because it has no real gateway; two adapter tests now use the permitted diagnostic namespace. `junit-d47-sender-independent-retry.xml`: 47 passed. These unit accommodations do not establish effecting authority. The subsequent `junit-d47-sender-authority-mid-combined.xml` has 60 passes on a stable candidate and includes nine real gateway/broker authority controls. The earlier standalone nine-test real-authority receipt overlapped an edit to candidate source and is retained but not attributed to an exact stable sender tree. All receipts overlap and must not be added. Prior D45 diagnostic ACL scope remains temporary configured test ACL only.

## FINAL_WIRE_CAMPAIGN
OPEN; no final integrated 10 early/10 late/six original campaign.

## Q01_TO_Q12_DISPOSITIONS
OPEN.

## CAUSAL_WIRE_MUTATION
OPEN. No queue-bypass result is represented as wire-causal proof.

## CONNECTED_RECOVERY_STRESS
OPEN on a stable integrated subject. Owner-internal accounting cost remains unqualified.

## EXACTLY_ONCE_ACCOUNTING
OPEN for the required interruption/recovery/restart sequence.

## FINAL_A06_RESULT
OPEN; entry test is not final.

## FROZEN_F01_BLOB
Unchanged `33b3d6330de56f6df14e97790a25e30c21a0f45f`.

## HISTORICAL_CONSERVATION
HIST-382 substantive conservation remains OPEN. The original F02-C source identity pass and earlier skipped receipt remain preserved; no historical missing-source investigation was repeated.

## FINAL_REGRESSION_READINESS
OPEN. The sender tests are focused, overlap previous receipts, and do not establish full disjoint regression.

## TESTED_EXECUTABLE_HEAD
Sender focused subject is entry HEAD `caa99521e464429b42ceaf795162402b284e8845` plus the preserved sender source/test overlay. The checkpoint control ran on the D46 base with the published exclusion source and test helper overlaid; it is a separate subject.

## TESTED_EXECUTABLE_TREE
Sender focused subject `c1efebd717a09cf7623b8a9ec3439c4c4d035253`, calculated using an isolated index on entry HEAD and the 21 candidate source/test files. Adapter SHA256 `e2f0faa5b009cebec5f0269f7b776fd5d6bdf1552665b7e4ab4e9549e25ffaa1`; MID test SHA256 `1698ecab55e5f789380ee575281dc470a117e595315462ccc373dc839d007473`. It is not a published or fully qualified executable tree.

## PUBLISHED_EXECUTION_HEAD
See authenticated publication readback; this evidence increment does not publish or activate the experimental sender.

## PUBLISHED_EXECUTION_TREE
See authenticated publication readback.

## PUBLISHED_EXECUTION_PARENT
Entry HEAD above; see authenticated publication readback.

## AUTHENTICATED_READBACK
See publication readback. Only the execution branch is authorized for publication.

## PROTECTED_CENTRAL_HEAD
Central `3649cc69e16ecd49d80ca08a0bf806738a1f888f` at entry; no merge, force push or promotion.

## CLOSED_OBLIGATIONS
Entry identity, archive verification, runtime survival, preserved receipts and the specifically stated focused sender controls. These do not close D47-A, D47-B or D47-C.

## OPEN_OBLIGATIONS
Coupled recovery implementation and positive populated execution, crash/replay proof, ordinary F02/F03 and gateway restart, all remaining sender dispositions, final integrated campaigns, HIST-382 and full regression. CP03 final acceptance remains OPEN; Central promotion deferred.

## EXACT_REMAINING_BLOCKERS
The concrete failing source boundary is `GreenhouseStore._connect`/domain writes to the F02 path during the checkpoint-to-fingerprint interval; the failing control is `test_f02_checkpoint_transition_excludes_real_domain_writer` and its initial failing receipt above. Implement and prove a narrow, consistently ordered, actual supported-writer exclusion that spans that entire interval without disabling legitimate protective operations, and verify logical state and F02's physical no-sidecar fingerprint before publication. Also establish trusted actual assignment/store/authority binding and complete two-pass semantic review, implement the coupled fail-closed durable intent/baselines/commit and one-use authorization, then run the required actual populated recovery and crash controls. No additional Central policy decision has been identified as necessary for that engineering under D47's authorization; a full supported-writer/configuration inventory and its safe integration remain necessary. Separately resolve partial MID reuse without treating a possibly transmitted operation as cancelled, complete sender qualification, and execute the requested final integrated campaigns.
