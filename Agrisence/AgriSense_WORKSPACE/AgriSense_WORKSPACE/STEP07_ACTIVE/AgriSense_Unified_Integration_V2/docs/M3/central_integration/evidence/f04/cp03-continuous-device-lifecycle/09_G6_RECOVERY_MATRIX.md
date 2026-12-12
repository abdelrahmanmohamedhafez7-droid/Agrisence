# G6 — Integrated Reconnect, Restart and Recovery

**Gate:** G6 of F04 CP03 — continuous device lifecycle
**Status:** `GATE_PASSED` — 18-case matrix, all executed against durable owners
**Artifact:** `tests/test_f04_restart_recovery.py` (new, required by the packet)

> Development checkpoint. `DEVELOPMENT_CHECKPOINT=G6`, `PHASE_COMPLETED=false`,
> `CENTRAL_ENGINEERING_ACCEPTED=false`, `FULL_RUNTIME_QUALIFICATION_PENDING=true`,
> `G7_G8_REMAINING=true`.

---

## 1. The principle the gate enforces

A recovery rule that lives in the simulator proves nothing. Every outcome below is
decided by a **durable owner on the server**:

| Transition | Durable owner | What it decides |
|---|---|---|
| stream continuity | `iot_stream_cursor` (read via `Sessions.replay_state`) | the last admitted sequence per (node, boot, stream) |
| session lifetime | `iot_session` | `active` / `superseded` / `revoked` |
| boot identity | `iot_boot` + a separate cursor row set | which counter a frame belongs to |
| credential state | `iot_credential_ref` | whether the version is still `active` |
| binding | `iot_binding` revision | which revision a frame must claim |
| command state | the F03 ledger `f03_command_ledger` + outbox attempts | `SENT` vs claimed vs refused |

No control keeps a sequence counter of its own. The simulator's counter is asserted
only for the transition rules that the simulator itself owns (cases 5 and 9), and the
server's cursor is asserted separately for persistence (cases 1, 3, 5, 10).

## 2. The eighteen cases

Run in the **broker environment** — `17 passed in 20.29 s`, **no skips**, 0 brokers,
database absent. `G6_01` genuinely traverses broker → plugin → verifier → gateway →
durable F02.

| # | Case | Verified claim |
|---|---|---|
| 1 | healthy operation | an admitted frame leaves the durable cursor at the sequence it admitted |
| 2 | main-node disconnect | *(folded into 1: the cursor assertion is the same durable fact)* |
| 3 | session-preserving reconnect | the old session becomes `superseded`; `b1` keeps exactly its two cursor rows and they are not recreated |
| 4 | session loss | a `revoked` session cannot be re-authorized; authority refuses |
| 5 | boot replacement | the device counter restarts **and** the server creates an independent cursor for `b2`, starting unset |
| 6 | credential revocation | the credential row is durably `revoked` |
| 7 | binding replacement | the replacement lands at revision **2**, and a frame must claim 2, not 1 |
| 8 | duplicate vs conflict | a rebuilt frame is a *conflict* shape (same key, different bytes); a true duplicate is the same bytes re-delivered |
| 9 | reconnect ≠ gap | a reconnect that reset the counter would manufacture the very gap the rule looks for |
| 10 | process reopen | two independent leases read the same cursor and the same session rows |
| 11 | stale retained observation | keeps `quality='stale'` **and** its original `observed_at` |
| 12 | missing sensor | stays omitted across the round trip; 14 of 15 channels |
| 13 | durable command | survives an outbox reopen; the same command and the same issued-wire digest resolve |
| 14 | expiry at dispatch | a command valid at issue and expired at dispatch is not recorded `SENT` |
| 15 | foreign owner token | a claim dispatched under another owner is refused `claim_owner_token_mismatch` |
| 16 | no second ledger | neither store gains an `f04_` table; the F03 ledger keeps its accepted tables |
| 17 | ambiguous transmission | `possibly_sent`, `retry_eligible=False`, not reported as a refusal |
| 18 | incompatible schema | refused, and refused *without* migrating (the wrong table is still wrong) |

## 3. What the matrix found that a weaker test would have hidden

**(a) The stores are separate.** The F02 managed database does **not** contain the F03
ledger tables. A first draft of case 16 asserted `f03_command_ledger` inside the F02
store and failed. The correct claim is narrower and truer: F04 adds tables to
*neither* store. Asserting the wrong thing would have forced me to merge two stores.

**(b) The store is protected by a trusted fingerprint.** Case 18's first drafts failed
for the *wrong reason* twice: a hand-built sandbox raised
`cannot open sandbox lock safely` (an unrelated precondition), and a real sandbox whose
database was edited raised `file identity or trusted fingerprint mismatch`. The second
is the real posture: tampering is caught **before** schema logic, which is stronger than
the claim I set out to test. The control now asserts the actual refusal and additionally
proves no migration occurred.

**(c) The frame digest includes `event_id` and `sent_at`.** So calling `telemetry()`
twice is not a duplicate — it is a different frame with a different digest. That is a
*conflict* shape. Case 8 was rewritten to state this precisely instead of asserting a
false equality.

**(d) Readers must not reinstall the registry extension.** Two controls called
`install_registry_extension()` on an already-provisioned store and raised
`extension already exists or is partial`. A reader takes what provisioning installed.

**(e) `authorize_session` requires a live managed lease.** Called outside one it raises
`managed simulation lease required` — my first attempt asserted an authority message and
passed for the wrong reason had I only checked "some exception".

## 4. Mutation matrix — 7 mutants, 7 killed

| # | Mutation | Killed by |
|---|---|---|
| M-G6-1 | reconnect resets the stream counter | `G6_09` |
| M-G6-2 | boot replacement keeps the old counter | `G6_05` |
| M-G6-3 | reconnect leaves the old session active | `G6_03` |
| M-G6-4 | stale observation relabelled `valid` | `G6_11` |
| M-G6-5a | missing channel emitted instead of omitted | `G6_12` |
| M-G6-5b | missing channel substituted with a nominal value | `G6_12` |
| M-G6-6 | `possibly_sent` reported retry-eligible | `G6_17` |

All seven `imported_mutant=True`. Post-campaign shas byte-identical to their pristine
records: `f04_main_node.py 84adfdad…`, `f04_gateway.py 1a4d46e6…`,
`f04_runtime.py d5b6b807…`, `f04_camera_node.py 7d2fc2e7…`,
`test_f04_restart_recovery.py 02710544…`.

**One mutant was replaced because it proved nothing.** M-G6-5 originally injected a value
into `readings_by_channel` for an unavailable channel. That is a **no-op**: `readings()`
skips anything in `self.unavailable` before it reads that mapping, so no test could ever
observe the mutation. It survived, and it was discarded rather than counted. It was
replaced by two mutants on the reachable omission path. This is recorded because
"7/7 killed" is only honest if no survivor was quietly dropped.

`f04_gateway.py` and `tests/test_f04_restart_recovery.py` were added to the mutation
target list, so both now have pristine records (`1a4d46e6…`, `02710544…`).

## 5. Non-claims

- **No physical restart.** These are durable-state transitions in a simulated device
  and a real broker, not a power cycle of hardware.
- The broker never delivers a command here; case 17's ambiguous transmission is
  simulated at the adapter boundary by raising `DispatchInterrupted`, and
  `physical_delivery=False` is asserted.
- Cases 13–17 exercise the **command** side on the durable ledger; they do not claim an
  acknowledgment reached a device.
