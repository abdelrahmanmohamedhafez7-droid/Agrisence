# B07 — The frozen D07 matrix applied to isolated CP02

Status: **COMPLETE for the isolated population.** 15 of 15 rows have executable
positive and negative controls. 11 of 12 causal mutations were killed; the twelfth
survivor is a redundant defensive check and is reported as such rather than removed or
quietly scored as a pass.

Measured: **17 passed** in `tests/test_f03_b07_matrix.py` (15 rows, with R11 covering
three restart boundaries).

---

## 1. Correction to the row inventory

An earlier working note of mine said this matrix had **eighteen** rows and named them
`EXACT_SCHEMA_AND_REOPEN` … `NO_PHYSICAL_AUTHORITY`. That was wrong, and it matters
because a matrix with an invented row list cannot be reconciled against the design
authority.

What the frozen CP01 design actually contains
(`evidence/f03/cp01-command-ledger-design/D07_ACCEPTANCE_MATRIX.md`):

> **15 rows.** Not 150.

Numbered `R01` … `R15`. A repository-wide grep for `EXACT_SCHEMA_AND_REOPEN` returns
nothing. The eighteen-name list was my own shorthand, it was never published, and it is
not used in the implementation or in this record. The eighteen-row figure should not be
carried forward by anyone reading my earlier notes.

This correction is recorded rather than silently applied because the difference between
"fifteen rows I can trace to a frozen document" and "eighteen rows I remember" is
exactly the kind of drift this checkpoint exists to prevent.

## 2. What each row supplies

Following D07 §3, every row has:

* a **positive** control whose expected durable state is read back from SQLite, not from
  a return value;
* a **negative** control naming the expected refusal and proving the forbidden row is
  absent;
* a **causal** measurement — a mutation of the module that the row depends on, and the
  observation that the row's control fails.

The mutation record is in §4. Where a row's claim is partly about the real domain, the
non-executable part is marked `PENDING_CONNECTED_VERIFICATION` in the control itself.

## 3. Row-by-row disposition

| Row | Requirement | Control | Disposition |
|---|---|---|---|
| R01 | Six identities stay separate | `test_B07_R01_command_identity_is_not_operation_identity` | PASS |
| R02 | Window A and B independent | `test_B07_R02_window_a_and_b_are_independent` | PASS |
| R03 | No windowless default | `test_B07_R03_windowless_window_is_refused_with_no_row` | PASS |
| R04 | Expiry is binding | `test_B07_R04_clock_advance_between_authorize_and_dispatch` | PASS |
| R05 | Expired cannot become executable on reconnect | `test_B07_R05_reconnect_abandons_expired_before_dispatch` | PASS |
| R06 | Duplicate ACK is harmless | `test_B07_R06_duplicate_ack_changes_no_durable_state` | PASS |
| R07 | ACK ≠ completion | `test_B07_R07_ack_never_becomes_a_physical_outcome` | PASS |
| R08 | Offline ≠ stopped | `test_B07_R08_absence_never_writes_a_physical_state` | PASS |
| R09 | Unknown position blocks unsafe op | `test_B07_R09_unknown_domain_position_is_refused_upstream` | PASS, domain half `PENDING_CONNECTED_VERIFICATION` |
| R10 | No duplicate irreversible effect | `test_B07_R10_uncertain_dispatch_is_never_reissued` | PASS |
| R11 | Restart at each boundary | `test_B07_R11_restart_at_boundary_is_detectable_and_idempotent` (×3) | PASS |
| R12 | Conflicting command refused | `test_B07_R12_version_advance_supersedes_but_contradiction_is_refused` | PASS |
| R13 | Scope isolation | `test_B07_R13_request_identity_does_not_cross_scopes` | PASS |
| R14 | No simulation→physical authority | `test_B07_R14_no_actuation_or_network_symbol_exists` | PASS |
| R15 | Broker outage is not stale accumulation | `test_B07_R15_reconnect_offers_only_fresh_work` | PASS |

R11 covers three boundaries (`after-submit`, `after-claim`, `after-accept-before-sent`),
which is why the file runs 17 controls for 15 rows.

### Rows marked pending, and what remains open

**R09** — the ledger half is proven: when the domain refuses a move, no command row is
written and the refusal is typed. The half that is *not* proven is that the real
ventilation simulation refuses on `UNKNOWN` position, because CP02 is forbidden from
calling it. That requires `REAL_DOMAIN_OPERATION_INTEGRATION`, which is
`NOT_AUTHORIZED`.

**R14** is proven as an absence over the module set, which is what D07 asks for on a
row whose claim is structural. It cannot be proven by exhaustively enumerating every
possible way to reach a device; it can be proven for the transport entry points a
Python module could plausibly use, and that list was widened during this checkpoint
after a mutation escaped an earlier version (§4.1).

## 4. Discrimination measurements

Each mutation was applied to the real module, the row's control was run, and the module
was restored. A mutation that produced a `SyntaxError` or that failed to match its
anchor was rejected rather than counted — an invalid mutation proves nothing, and an
earlier pass of this work produced two false "survivors" that way (§4.2).

| Row | Mutation | Result |
|---|---|---|
| R01/R12 | supersession of older live versions disabled | **KILLED** (2 failed) |
| R03 | windowless window identity silently accepted | **KILLED** (1 failed) |
| R04 | dispatch-time expiry gate removed | **KILLED** (2 failed) |
| R05 | `reconcile` stops marking expired commands | **KILLED** (2 failed) |
| R06/R07 | existing-receipt short-circuit removed (both ACK and result paths) | **KILLED** (2 failed) |
| R08 | absence encoded as `disposition='REFUSED'` | **KILLED** (16 failed) |
| R09 | admission gate's authorization check removed | **KILLED** (1 failed) |
| R10 | uncertain `CLAIMED` attempt made retryable | **KILLED** (1 failed) |
| R13 | scope predicate dropped from request-identity lookup | **KILLED** (16 failed) |
| R14 | `import http.client` added at module scope | **KILLED** (1 failed) |
| R14 | `import socket` added at module scope | **KILLED** (1 failed) |
| R15 | `pending_commands` expiry filter removed | **SURVIVED** — see §4.3 |

### 4.1 R14's first control was too narrow

The initial forbidden-symbol list named `socket.socket` and `urllib.request` — specific
*expressions* rather than the modules that provide them. A mutation inserting a bare
`import http.client` survived, because the control was searching for one particular way
of using the socket rather than for the ability to make a request at all.

The list was widened to name transport and process-execution modules
(`socket`, `http.client`, `urllib.request`, `urllib3`, `requests`, `httpx`, `aiohttp`,
`websockets`, `subprocess`, `os.system`, …) and now kills all four probes tried
(`http.client`, `socket`, `subprocess`, `requests`). This is the honest version of R14:
it claims absence over a named, reviewed set of entry points, not over all conceivable
ones.

### 4.2 Two false survivors, and why they happened

The first discrimination pass reported R03 and R06 as surviving. Neither mutation had
actually landed: the anchor strings did not match the source, and the test run was
therefore measuring unmodified code. Both were re-applied by discovered indentation with
an assertion that the file content changed and that the result still parses, after which
both were killed.

A third false result came from anchoring on `if last is not None and last[1] ==
'CLAIMED':` at the wrong nesting depth, which mutated a different function. The
procedure is now: locate the anchor, assert exactly one match, replace preserving the
discovered indent, `ast.parse` the result, assert the file actually differs.

### 4.3 The R15 survivor, stated plainly

Removing the expiry check inside `pending_commands` does not fail any control. The
reason is that `pending_commands` selects on `disposition='AUTHORIZED'` first, and
`reconcile()` has already moved expired commands to `EXPIRED` and abandoned their outbox
rows in the same transaction, before `pending_commands` is consulted.

So the expiry check in `pending_commands` is **unreachable defence in depth**: correct,
cheap, and impossible to exercise through the public API without deliberately
constructing a state that `reconcile()` cannot produce. It is not dead code — it
protects against a future caller that queries pending commands without reconciling
first — but no honest control can kill its removal.

This is recorded as a survivor rather than worked around in three ways that were
available and rejected:

* deleting the check, so the mutation table reads 12/12 — that would remove a real
  safeguard to make a number look better;
* weakening the mutation into one that also breaks the `disposition` filter, so it dies
  for the wrong reason;
* writing a control that hand-edits the database into a state `reconcile` cannot reach
  and then asserting on it — a test of an unreachable state certifies nothing about the
  reachable system.

## 5. Scope

Every control in this file runs against a disposable SQLite ledger under `tmp_path`.
No device, relay, servo, pump or network path is contacted. The only dispatch adapter is
`SimulationDispatchAdapter`; the only operation adapter is `FixtureOperationAdapter`.

`REAL_DEVICE_DISPATCH=NOT_AUTHORIZED`
`REAL_DOMAIN_OPERATION_INTEGRATION=NOT_AUTHORIZED`

Completion of this matrix is not milestone acceptance. It is the isolated evidence for
F03 CP02 and it is bounded by the rows above.
