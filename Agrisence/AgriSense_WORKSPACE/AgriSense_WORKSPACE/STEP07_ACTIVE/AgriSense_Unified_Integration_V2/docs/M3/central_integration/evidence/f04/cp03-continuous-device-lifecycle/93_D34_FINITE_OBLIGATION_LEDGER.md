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
| R06 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED (exact original wording): D34 §4 actual STOP uncertainty; report 89 and `junit-d34-lost-puback-qualified.xml` | Real process death and reviewed lease recovery; expiry/new-target protocol controls; complete R06 | OPEN |
| R07 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED (exact original wording): Qualified observation/measurement durable before owner reconciliation; report 86 | Verify response-loss/owned recovery and complete original R07 matrix | OPEN |
| R08 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED (exact original wording): Accounting committed before response or authorization resolution; report 86 | Actual committed-accounting response-loss with owned recovery and no second debit | OPEN |
| S01 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: bounded S01–S07 dispositions in report 72 §S; exact original wording not yet fully recovered | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| S02 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: bounded S01–S07 dispositions in report 72 §S; exact original wording not yet fully recovered | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| S03 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: bounded S01–S07 dispositions in report 72 §S; exact original wording not yet fully recovered | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| S04 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: bounded S01–S07 dispositions in report 72 §S; exact original wording not yet fully recovered | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| S05 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: bounded S01–S07 dispositions in report 72 §S; exact original wording not yet fully recovered | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| S06 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: bounded S01–S07 dispositions in report 72 §S; exact original wording not yet fully recovered | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
| S07 | OPEN_SOURCE_REQUIREMENT_UNRECOVERED: bounded S01–S07 dispositions in report 72 §S; exact original wording not yet fully recovered | Recover original discriminator, map existing exact evidence and subject, implement any demonstrated gap, execute required test | OPEN |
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


## D36 bounded increment — no CP03 closure

* **Survival and A06:** the private D35 runtime and broker survived. The
  unchanged P1 `Cold.fingerprints()` code from the clean detached
  `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` checkout recomputed
  `40229e878d43d72e9a0752c5fcdb8e6c7653b9df1dd3ef0657bf61f9e5a4df8e`.
  The exact historical `test_A06_runtime_identity_is_the_qualified_one` now
  uses the executing interpreter and revalidates the accepted manifest, C09
  native hashes, C13 target/fingerprint, mapped libraries and all four original
  version assertions. It passed on test executable `8793e618094dec08714848eea77f3c88c0aaaf2f`,
  tree `be9d248b17a369219e770db8dc327b518f409623`; wrong interpreter control
  intentionally failed (`junit-d36-a06-wrong-interpreter-control.xml`).
  `junit-d36-canonical-binding-connected.xml`: 8 passed, no skip: A06,
  composite-environment identity, accepted source, and five bounded connected
  STOP/accounting controls. Prior skipped and failed D35 receipts are retained.
* **Composite environment:** recovered scientific Python plus separate recovered
  Paho 2.1.0 on `PYTHONPATH`, recovered broker and byte-identical copied plugin,
  and `/usr/bin/openssl` with `OPENSSL_CONF=/etc/ssl/openssl.cnf` and the
  recovered library path. The focused identity test checks actual mapped libs,
  Paho import location/version, interpreter, broker/plugin and config. OpenSSL
  executable SHA-256 `b2eca5aab93387bfd865ba65df16b904458229093a380bf03f391b1e10658304`;
  config `7ae8cae2e64856b34c80276deb1dcf60f76da27bc1e00382201ba7bb7dc33311`.
  This is not an untouched standalone scientific environment.
* **STOP exact lookup:** `362346dcb9328c56507cecbdd7cf8e973b7bdbc8`, tree
  `9bc86bd38181250e8a1208a968bbc44ba21871bc`, loads the existing immutable
  provenance receipt by the F03 primary key and revalidates command, kind,
  applied status and the existing correspondence predicates. It still checks
  the full applicable state-result population for conflicts; it stops after
  a second competing result. The scan, general `_admitted_receipt`, recovery
  iteration and linked STOP correlation are **not bounded**. An exact lookup and
  early break do not prove absence of later conflicts. Test receipt
  `junit-d36-stop-exact-focused.xml`: 59 pass, no skips, including real
  connected lifecycle, OE01–OE12 and unit controls for a non-first candidate,
  competing result, missing/foreign provenance and primary-key query plan.
  It does not qualify the 10,000/5,000 eventual recovery requirement.
* **Read-only recovery inspection:** `e9f8ada7969c141a99df2984c30967f60226b2f1`,
  tree `ff785c41fc6a6a275ca713deee744453067edbed`, tests actual child death,
  copies a disposable unclean F03 database and any WAL/SHM under the existing
  exclusive cooperating lock, inspects the copy in SQLite read-only/query-only
  mode, verifies byte hashes of the original record/database/WAL/SHM unchanged,
  and proves `admit_owned` still refuses afterward.
  `junit-d36-readonly-inspection.xml`: 2 pass. The inspected ledger is empty;
  this does **not** demonstrate populated outbox, provenance, accounting,
  uncertain sends, power failure, or permission to resume an assignment.

### Minimum proposed ownership recovery contract — for Central adjudication only

An authorized reviewer would need: (1) exclusive cooperating recovery lock and
immutable capture of exact assignment, ownership record, DB, WAL/SHM, file and
schema identities; (2) explicit ACTIVE/interrupted classification without
rewriting the original; (3) offline integrity, WAL, foreign-key, ledger, inbox,
outbox reservation and possible-send reconciliation, plus authenticated owner
provenance and accounting/cross-store consistency review; (4) explicit conflict,
missing evidence, uncertain send and expiry dispositions, none inferred away;
(5) a versioned recovery candidate bound to exact bytes, findings, operator and
reviewed authorization; (6) a separately approved, narrowly scoped mechanism to
establish any new baseline, with audit and atomicity boundaries specified. No
such takeover is implemented or authorized here; inspection grants no connected
authority, no fingerprint/record was rewritten and `admit_owned` remains the gate.

### Exact unrecovered original per-ID wording

`ISS-01`–`ISS-12`, `DEV-F01`–`DEV-F14`, `OWNER-T01`–`OWNER-T10`,
`STOP-01`–`STOP-08`, `INFLIGHT-01`–`INFLIGHT-12`, `R01`–`R08`, and
owner-matrix `S01`–`S07` remain `OPEN_SOURCE_REQUIREMENT_UNRECOVERED` for exact
original wording. Existing R06–R08 descriptions and S rows are bounded later
evidence, not recovered verbatim governing text. Older semantic-correction
S01–S04 must not be conflated with the owner matrix. OE, A5/A6, SC01–SC05,
TTL01, legacy, active protection, clock/identity, retransmission expiry/newer
target, historical substance and final regression remain open as recorded above.

**Current blocker:** a shared recurring budget with indexed, resumable selection
and safe handling of append-during-selection/corrupt progress is still needed
across `resume_domain_reconciliation`, `_admitted_receipt`, `_correlate_consumed_stop`,
`_observe_authenticated_stop`, and RUN-to-STOP validation. No eventual 5,000-row
qualification, final collection or full disjoint frozen-subject regression was run.

## D38 prospective scope qualification — no parent acceptance

See `96_D38_TESTED_INCREMENT.md` and retained `junit-d38-*.xml`. F01 restored to accepted blob, original contracts 601 passed, frozen focused controls 64 passed, connected actual stress/mutations 12 passed; bounded F04/F03 scenarios exclude owner internal accounting and one-time index construction. REC-B01, REC-B02, REC-B03, REC-B04, REC-B05, REC-B06, REC-B07, REC-B08, REC-B09, REC-B10, REC-B11 and REC-B12 remain OPEN individually because the governing text and complete qualification remain absent; no per-ID wording is inferred. The pre-existing D36 blocker paragraph is historical, not a claim that none of D37/D38's bounded work exists.

Final unmutated QoS evidence includes two actual `DUP=false` failures. Deterministic before-publish-return scheduling reproduced the state transition and wire behavior; historical D37 cause is not proven, no assertion was weakened, and QoS stays OPEN. Owner exact finite design, global bounds, CP03 final acceptance and Central promotion remain OPEN; no takeover authority or physical-delivery claim is implied.
