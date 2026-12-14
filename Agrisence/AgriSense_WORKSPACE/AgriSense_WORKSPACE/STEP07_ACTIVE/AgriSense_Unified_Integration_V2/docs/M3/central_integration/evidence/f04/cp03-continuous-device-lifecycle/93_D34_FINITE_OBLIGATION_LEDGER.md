# D34 finite obligation ledger — working, not closure

This is the single working ledger for outstanding D34 obligations. `OPEN` does
not mean a demonstrated failure; it means the entire governing obligation is
not yet qualified. Bounded controls may pass while their parent obligation stays
OPEN. We have **not recovered each original individual ISS/DEV/OWNER/STOP/
INFLIGHT/R/S wording** from the published evidence available so far. Those rows
explicitly say so rather than assigning invented semantics. Their exact
requirement recovery, discrimination, test and subject remain indispensable.

Executable source: production at `1d557b4e801f9aa27e99f8290bcbbb38ec7f534a`
(tree `8db6ef8da253cbc5dfb02acaf595d1144702c76c`); tests subsequently add
recovery characterizations only. JUnit files are under this directory. No broad
qualification is inferred from historical evidence on another executable.

| ID | Governing requirement / existing evidence | Missing discriminator and required action / test | Disposition |
|---|---|---|---|
| MQTT-STOP | D34 §§4–5: actual stop, lost PUBACK and protocol retransmission; `junit-d34-lost-puback-qualified.xml` and report 92 | Real process death and reviewed F03 lease recovery; expiry and newer target interaction; rerun relevant causal controls | OPEN |
| REC-COMMAND | D34 §6: indexed bounded command discovery; `junit-d34-recovery-characterization-final.xml` | Prove supported crash/restart and concurrency with full finite-work recovery | OPEN |
| REC-RECEIPT | D34 §6: bound per-command receipt work without changing selection; 5,000-row characterization | Design bounded, starvation-free selection preserving authoritative semantics and test 10,000 commands plus large single-command history | OPEN |
| REC-SCHEMA | D34 §7: exact schema lifecycle; report 90 and recovery characterization | Cursor deletion, interrupted initialization and integrity outside F03 fingerprint; qualify owned lifecycle and migration | OPEN |
| REC-LEASE | D34 §7: actual ownership boundary; `junit-d34-owned-death-control.xml` | Real unclean worker death correctly refuses automatic re-admission; perform accepted reviewed recovery without repinning or bypass | OPEN |
| VERTICAL | D34 §3: independently measured seven-second/140 mL simulated owner confirmation; report 86 and `junit-d34-lost-puback-qualified.xml` | Bounded acceptance only; complete global crash, expiry, conflict and regression obligations | OPEN |
| LEGACY | D34 §9: v1/v2/v3 compatibility; OE12 tests unchanged identity only | Run complete supported compatibility suite, validate old databases and historic receipts | OPEN |
| A5-A6 | D34 §§11–12: A5/A6 amendments and canonical runtime; prior report 60 | Recover canonical runtime with accepted P1 procedure and execute mandatory controls | OPEN |
| SC01-SC05 | D34 §11: full mapping including TTL01/SC05; `junit-d33-boundary-shard.xml` | Publish each governing mapping and exact final-subject evidence | OPEN |
| HIST-382 | D34 §11: all 382 historic identities and substantive requirements; `d34-interim-historical-map.txt` | 0 missing identities in interim collect, but substantive conservation and prior wide failures remain unverified | OPEN |
| FINAL-REG | D34 §13: freeze exact executable, inventory and disjoint shards; `d34-interim-collected-identities.txt` | Executable not finally frozen; run full affected subject, retain failure/skip/missing records | OPEN |
| CANONICAL | D34 §12: accepted P1 consuming-allocation recovery and preflight | Current broker/plugin supplementary; canonical environment not recovered or qualified | OPEN |
| ISS-01 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| ISS-02 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| ISS-03 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| ISS-04 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| ISS-05 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| ISS-06 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| ISS-07 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| ISS-08 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| ISS-09 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| ISS-10 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| ISS-11 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| ISS-12 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| DEV-F01 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| DEV-F02 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| DEV-F03 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| DEV-F04 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| DEV-F05 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| DEV-F06 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| DEV-F07 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| DEV-F08 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| DEV-F09 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| DEV-F10 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| DEV-F11 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| DEV-F12 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| DEV-F13 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| DEV-F14 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| OWNER-T01 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| OWNER-T02 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| OWNER-T03 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| OWNER-T04 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| OWNER-T05 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| OWNER-T06 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| OWNER-T07 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| OWNER-T08 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| OWNER-T09 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| OWNER-T10 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| STOP-01 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| STOP-02 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| STOP-03 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| STOP-04 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| STOP-05 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| STOP-06 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| STOP-07 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| STOP-08 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| INFLIGHT-01 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| INFLIGHT-02 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| INFLIGHT-03 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| INFLIGHT-04 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| INFLIGHT-05 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| INFLIGHT-06 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| INFLIGHT-07 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| INFLIGHT-08 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| INFLIGHT-09 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| INFLIGHT-10 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| INFLIGHT-11 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| INFLIGHT-12 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| R01 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| R02 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| R03 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| R04 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| R05 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: exact original per-ID wording not yet recovered; see D27–D34 and reports 64–91 | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| R06 | D34 §4 actual STOP uncertainty; report 89 and `junit-d34-lost-puback-qualified.xml` | Real process death and reviewed lease recovery; expiry/new-target protocol controls; complete R06 | OPEN |
| R07 | Qualified observation/measurement durable before owner reconciliation; report 86 | Verify response-loss/owned recovery and complete original R07 matrix | OPEN |
| R08 | Accounting committed before response or authorization resolution; report 86 | Actual committed-accounting response-loss with owned recovery and no second debit | OPEN |
| S01 | Bounded S01–S07 dispositions in report 72 §S; exact original wording not yet fully recovered | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| S02 | Bounded S01–S07 dispositions in report 72 §S; exact original wording not yet fully recovered | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| S03 | Bounded S01–S07 dispositions in report 72 §S; exact original wording not yet fully recovered | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| S04 | Bounded S01–S07 dispositions in report 72 §S; exact original wording not yet fully recovered | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| S05 | Bounded S01–S07 dispositions in report 72 §S; exact original wording not yet fully recovered | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| S06 | Bounded S01–S07 dispositions in report 72 §S; exact original wording not yet fully recovered | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| S07 | Bounded S01–S07 dispositions in report 72 §S; exact original wording not yet fully recovered | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| OE01 | Exact node `test_OE01_operation_evidence_travels_the_real_authenticated_path`; `junit-d34-oe01-oe05.xml` passed on 1d557b4 test subject | Preserve original substantive semantics and include in final frozen-subject regression; full compatibility remains separate | OPEN |
| OE02 | Exact node `test_OE02_original_run_is_resolved_from_server_owned_records`; `junit-d34-oe02-oe12.xml` passed on 1d557b4 test subject | Preserve original substantive semantics and include in final frozen-subject regression; full compatibility remains separate | OPEN |
| OE03 | Exact node `test_OE03_sufficient_measurements_confirm_through_the_domain`; `junit-d34-oe02-oe12.xml` passed on 1d557b4 test subject | Preserve original substantive semantics and include in final frozen-subject regression; full compatibility remains separate | OPEN |
| OE04 | Exact node `test_OE04_delivery_is_the_measurement_not_the_reservation`; `junit-d34-oe02-oe12.xml` passed on 1d557b4 test subject | Preserve original substantive semantics and include in final frozen-subject regression; full compatibility remains separate | OPEN |
| OE05 | Exact node `test_OE05_state_only_result_cannot_confirm_delivery`; `junit-d34-oe01-oe05.xml` passed on 1d557b4 test subject | Preserve original substantive semantics and include in final frozen-subject regression; full compatibility remains separate | OPEN |
| OE06 | Exact node `test_OE06_wrong_operation_or_missing_run_is_refused`; `junit-d34-oe02-oe12.xml` passed on 1d557b4 test subject | Preserve original substantive semantics and include in final frozen-subject regression; full compatibility remains separate | OPEN |
| OE07 | Exact node `test_OE07_exact_replay_creates_no_duplicate_water_effect`; `junit-d34-oe02-oe12.xml` passed on 1d557b4 test subject | Preserve original substantive semantics and include in final frozen-subject regression; full compatibility remains separate | OPEN |
| OE08 | Exact node `test_OE08_contradictory_content_for_one_observation_is_detected`; `junit-d34-oe02-oe12.xml` passed on 1d557b4 test subject | Preserve original substantive semantics and include in final frozen-subject regression; full compatibility remains separate | OPEN |
| OE09 | Exact node `test_OE09_later_contradictory_evidence_cannot_become_the_confirmation`; `junit-d34-oe02-oe12.xml` passed on 1d557b4 test subject | Preserve original substantive semantics and include in final frozen-subject regression; full compatibility remains separate | OPEN |
| OE10 | Exact node `test_OE10_restart_after_admission_resumes_without_retransmission`; `junit-d34-oe02-oe12.xml` passed on 1d557b4 test subject | Preserve original substantive semantics and include in final frozen-subject regression; full compatibility remains separate | OPEN |
| OE11 | Exact node `test_OE11_partial_or_missing_execution_stays_unconfirmed`; `junit-d34-oe02-oe12.xml` passed on 1d557b4 test subject | Preserve original substantive semantics and include in final frozen-subject regression; full compatibility remains separate | OPEN |
| OE12 | Exact node `test_OE12_legacy_identity_and_window_evidence_are_unchanged`; `junit-d34-oe02-oe12.xml` passed on 1d557b4 test subject | Preserve original substantive semantics and include in final frozen-subject regression; full compatibility remains separate | OPEN |


## D35 continuation — still open

* `REC-RECEIPT`: a locally attempted bounded overflow refusal was **not retained**.
  The linked RUN measurement path can invoke `_observe_authenticated_stop` for a
  *different* STOP command, whose receipt scan would remain unbounded. A cap on
  the current command therefore does not bound the complete call graph and would
  also defer, rather than eventually recover, a 5,000-receipt command.
  `junit-d35-bounded-probe-initial.xml` (12 passed) and
  `junit-d35-bounded-page-initial.xml` (8 passed, 4 failed because the synthetic
  cursor-only test schema did not include `receipt_id`) record two temporary,
  unretained prototypes. Neither is evidence of qualification or of the current
  production tree. No test fixture was weakened to pass the second prototype.
* `REC-LEASE`: F03 `admit_owned` explicitly refuses `active` and `interrupted`
  ownership records. The F03 final-domain correspondence and schema demand
  separately reviewed recovery but do not provide an executable reviewed
  takeover in the materials inspected. Minimum missing contract: a reviewed,
  authorized offline recovery mechanism, exclusive ownership and tamper-evident
  audit, validation of ledger/inbox/outbox/possible-send and owner provenance,
  conflict and accounting integrity, and a narrowly governed new ownership
  baseline after validation. This is a design requirement, not authority to edit
  the record or use raw SQLite as a connected owner.
* `CANONICAL` and `A5-A6`: D35 authorizes a single consuming allocation.
  Official documentation head `ad830a796473485dc0ca9c15db4dd8ba842e5fb4`;
  detached subject `f2b79f4580686f2c9b71614b335bb06bd35d9e1f`, tree
  `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`, C01 ancestor
  `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f`. Initial C01 and C02 passed;
  initial C03 failed on a 90-second acquisition timeout (292,113,335 bytes of
  323,070,038). The exact pinned archive was acquired separately and verified
  SHA-256 `cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01`
  as the documented private input cache. One resume was refused because its
  cache parent was not mode 0700; correcting that private directory permission
  allowed C03 to pass with the expected partial exit 10. C07, C08 and C10
  likewise completed with partial exit 10. Initial C11 failed: two devices were
  connected but the gateway was not (`d35-p1-c11-initial-failure.json`); the
  native TLS/ACL five-test command in that attempt passed. A same-allocation
  resume passed C11–C13 with exit 0; full reuse revalidation also exited 0.
  Actual C13 fingerprint: `40229e878d43d72e9a0752c5fcdb8e6c7653b9df1dd3ef0657bf61f9e5a4df8e`.
  Official exporter reported `FULL_COLD_RUNTIME_QUALIFIED`, exact-byte coverage
  PASS, 1,133 files, manifest SHA-256
  `a1548cb3701895f8b7c241f14ce06c38a87afc39b966b4030a075be99f25b9cf`;
  see `d35-p1-consumer-export/`. This is the newly recovered allocation, not
  the old run's machine or binary hashes. External runtime prefixes themselves
  are not durable across sandbox rehydration.
* `CANONICAL` connected follow-up: on publication subject `e297268006ca768cbda58d039b97694f4eaf194c`
  (production unchanged from `2de9f358c212d541765f7720c3a32e688b6e3a95`),
  using the recovered P1 Python, separate recovered Paho 2.1.0 client package
  on `PYTHONPATH`, recovered Mosquitto and byte-identical copied plugin, the
  five selected STOP/QoS/OE accounting tests and accepted source identity passed;
  the historical A06 runtime identity test skipped because its hardcoded
  `/home/user/agrisence-a3/runtime` is absent. See
  `junit-d35-canonical-connected-and-a06-retry.xml` (6 pass, 1 skip). This is a
  composite execution environment, not the untouched scientific venv alone;
  plugin SHA-256 `40bd283771300ae67b24cdaa9070e408bf726995bb94bb9bd4015fe871715277`,
  broker SHA-256 `6c9efbb0d6dbc5f5c5077273c41375617c0aca53ce4c9ecd7ba8147eee1c8ce3`.
  Initial test run had four failures and one error because `/usr/bin/openssl`
  loaded recovered libraries whose default config path was absent. Retry used
  `OPENSSL_CONF=/etc/ssl/openssl.cnf`; initial results remain in
  `junit-d35-canonical-connected-and-a06.xml`. A06 as written, full integrated
  regression, and the complete canonical obligation remain OPEN.
