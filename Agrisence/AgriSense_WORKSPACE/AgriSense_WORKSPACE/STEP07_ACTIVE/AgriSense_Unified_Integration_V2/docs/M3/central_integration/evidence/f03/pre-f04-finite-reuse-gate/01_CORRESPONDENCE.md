# F03 pre-F04 finite reuse gate — correspondence

Entry commit `bb6698b9e6f7a099df0bdb5984cfb38154554f7f`, tree
`920e7f3d263453575dfb90fe330ec0a179f26c42`, parent `252ce6b250f38d129e4e04330b76d5ae28025eff`.

This gate is a **finite handoff of existing obligations**, not a new architecture and not
another F03 development campaign. It closes what could be closed against the accepted
domain service without protected-source changes, and names precisely what it could not.

## E01 — enforce existing ownership before connected reuse

**What the assignment objected to.** `dev:ino` from `PRAGMA database_list` plus
`Path.stat()` is not handle identity, and the committed control
(`test_D01_content_rewrite_on_the_same_file_is_not_detected_and_is_documented`) recorded
that a same-inode rewrite went undetected. Reporting that as coverage would have been false.

**The trust model actually enforced, stated so it can be attacked:**

- The ledger directory must be a real directory, absolute, uid-owned, **mode 0700**, not a
  symlink. Checked **before** the database is opened, so an unowned directory never reaches
  a connection.
- The supported connected path serializes on the exclusive cooperating lock that the
  accepted F02 preflight already provides
  (`iot.f02_b1_preflight.sandbox_startup_lock`), via `f03_schema.ownership_lock`. The lock
  is created by an explicit provisioning act (`ensure_ownership_files`), never by mere
  admission.
- A durable ownership record (`f03-ownership.json`) carries holder, claim time, state, and a
  **content fingerprint** over ordered table names, row counts and `sqlite_master` SQL.
- A clean release re-fingerprints the holder's own work (`release_ownership(root, conn=...)`).
  Without that, every legitimate write would read as unowned mutation and the check would be
  unusable rather than strict.

**What this does NOT claim.** It is not protection against a privileged writer, nor against a
same-UID process that ignores the lock. Those are outside the supported model and are not
claimed as covered. This is stated in the module docstring, not only here.

**The historical control is preserved, not relabelled.** It keeps its original docstring
recording that it once passed *because* the rewrite was invisible, and now asserts the
detection instead. The new discriminator is
`test_E01_same_inode_rewrite_is_detected_by_the_ownership_fingerprint`.

| Control | What it discriminates |
| --- | --- |
| `test_E01_unowned_directory_is_refused_before_the_ledger_is_opened` | 0750 refused, symlink refused, assignment still usable after both refusals |
| `test_E01_concurrent_second_writer_is_refused` | second holder refused while first holds; successor acquires after release |
| `test_E01_same_inode_rewrite_is_detected_by_the_ownership_fingerprint` | inode preserved, content differs, admission refused |
| `test_E01_substituted_entry_is_refused_and_missing_file_is_not_recreated` | replaced entry refused; absent ledger refused and nothing created |
| `test_D01_admitted_ledger_accepts_a_real_connected_cycle` | healthy path: write on admitted connection, clean release, durable reopen |
| `test_D01_content_rewrite_..._is_documented` | kept as historical record; now asserts detection |

Fixture change, disclosed: `_check_owned_directory` refuses mode 0755, and `mkdir()` yields
0755 under umask 022. Every F03 test root is now explicitly `chmod(0o700)`. This is fixture
setup, not a test weakening — the controls assert the same behaviour they did before.

## E02 — complete immutable issued authority

**The defect, reproduced before the fix.** A command was issued, then a *replacement*
authority was recorded with the same node, device, boot and binding revision but a different
session, credential and revision. `_authority_refusal` compared only node/device and the wire
node/boot/binding, all of which the replacement preserved, and the command dispatched —
**`outcome=dispatched SENT`, adapter calls = 1** under a session that never issued it.

The root cause is structural: F01 v3 puts the session in the **wrapper**, not the content,
and the content carries no `authority_revision` at all. The old code derived
`authority_revision` from `frame['content'].get('authority_revision')`, which is always
`None`. It then compared the wire against the *current* authority rather than against what
was issued, so a replacement that preserved the envelope's fields inherited the command.

**The fix.** `bind_issued_wire` now snapshots the issuance authority **as values** at the one
moment it is known and durable: `wire_session_id`, `wire_credential_id`, `wire_device_id`,
`wire_issuer_node`, `wire_scope`, plus the revision the ledger itself holds. Binding refuses
if the authority is absent, if any required field is empty, or if the session named in the
envelope is not the durable session. `_authority_refusal` compares every snapshot field
against the current authority and refuses on a revision change. A NULL snapshot is refused as
`NO_ISSUED_AUTHORITY_SNAPSHOT` — absence of evidence is not a match.

Canonical content bytes and digest are unchanged; the local request digest, wire content
digest and full encoded message remain distinct. No second canonicalizer was added and no
incompatible wire field was introduced — the snapshot is **F03 ledger state about** the wire
message, not a change to the wire contract.

| Control | What it discriminates |
| --- | --- |
| `test_E02_replacement_authority_cannot_inherit_an_issued_command` | the exact reproduced defect; refusal + zero pump operations created |
| `test_E02_only_a_revision_bump_is_enough_to_refuse` | narrowest form: only the revision differs |
| `test_E02_unbound_command_has_no_dispatchable_authority` | no snapshot ⇒ `NO_ISSUED_WIRE_BINDING`, no effect |

Both primary controls were verified to **fail** against the pre-fix `f03_outbox.py` and pass
after it (`git stash` round-trip, restored byte-identically). They are discriminators, not
restatements.

## E03 — command/domain contract without duplicating the pump engine

**The correspondence defect.** `test_D03_mismatched_parameters_refuse_before_effect`
dispatched `authorized_runtime_s=600` and then asserted only `> 0`. The service derived
**85.7 s**; the command said 600; the difference was recorded `SENT` — and the assertion
passed because any positive number satisfies it. It could not tell a matching duration from a
valid-but-different one.

**What the adapter now does.** After `create_operation` returns, before
`record_resolution`, the adapter reads the *operation's own* `authorized_runtime_s` and
compares it to the command's, **exactly**. No tolerance: a tolerance would be widening the
command's authority. Disagreement refuses before the run.

**The refusal is not advertised as a safe retry.** The domain creates an operation record
before the comparison runs, so the resource is held. Reporting `TRANSPORT_REFUSED` would
promise a retry that does not exist — an honest retry with the corrected duration is in fact
refused for holding the prepared record. The mismatch therefore carries its own reason,
`RUNTIME_AUTHORITY_MISMATCH`, which is deliberately not in `SAFE_RETRY_REASONS`. This was
found by measuring, not assumed.

`create_operation` remains server-authoritative: **no runtime parameter was added** and Rule
4 was not reproduced.

**Connected stop is NOT closed.** For `transition(...)` the adapter would need the *domain's*
operation identity and current version. The command carries F03's own identity
(`op-stopq`) while the domain issues `sim-f03-…` (measured, see
`e03_connected_stop_probe.txt`). The command therefore does not name which domain operation
to stop. Safe unsupported-intent refusal is preserved, and the blocker is published —
see `STOP_CONNECTED_UNSUPPORTED.md`.

| Control | What it discriminates |
| --- | --- |
| `test_D03_mismatched_parameters_refuse_before_effect` | 120 s refused with real counts; exact 85.7 s accepted and agreeing |
| `test_E03_connected_stop_remains_unsupported_and_the_reason_is_measured` | identities differ; stop refused before effect; existing op untouched |
| `test_E03_runtime_disagreement_never_substitutes_the_duration` | neither the command nor the operation is rewritten to fit |

## Population

| Population | Result |
| --- | --- |
| F03 (40 + 17 + 67 + 58) | **182 passed, 1 skipped** (was 173/1; +8 E-controls, +1 corrected D03) |
| F02 B1–B3.1 canonical subset | **785 passed** |
| F02 C controls 192 / domain 161 | **not re-run by design** — no F02-C or domain source changed (B4 blob digests and protected-path check below confirm) |
| B4 frozen sources | 3/3 blobs match `8d42790c…`, `0e5c803f…`, `2b903ade…`; 0 modifications |
| Protected path changes | 0 |

The skipped node is the runtime-identity control, skipped by name. A named skip is not a
pass and is not counted as one.

### Pre-existing F02 failures, disclosed

A blanket `pytest tests/test_f02_*.py` collects unimportable modules (`fastapi`, `httpx`,
`starlette` absent in this dev runtime) and reports 2007 failures. These are **not**
attributable to this gate: no F02 test imports F03 (verified by grep), and a
stash-controlled comparison of `test_f02_b3_2_s1_r4.py` + `test_f02_b3_2_s1_r5.py` gives
**10 failed, 76 passed at ENTRY and 10 failed, 76 passed with the changes**. They are
recorded here rather than hidden, and no attempt was made to repair them.
