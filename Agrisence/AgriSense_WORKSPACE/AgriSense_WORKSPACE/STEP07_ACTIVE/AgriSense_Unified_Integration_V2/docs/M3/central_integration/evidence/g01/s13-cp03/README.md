# GC-S13 CP03 — B07_R14 narrow review, ledger reconciliation, device status

Host-only document except where stated. `G01_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW`.

## B07_R14 — narrow review of `iot/f03_owned_recovery_inspection.py`

| aspect | finding |
| --- | --- |
| origin | present at the accepted base `cf6ec596` (F05 preservation commit); not introduced by S13 |
| imports | stdlib only (`hashlib`, `json`, `os`, `sqlite3`, `stat`, `tempfile`, `dataclasses`, `pathlib`) plus `iot.f03_schema` and `iot.f03_contracts.F03SchemaError` |
| forbidden symbols | **none** — checked against the full `FORBIDDEN_SYMBOLS` set (device/fieldbus, network entry points, process execution) |
| call graph | imported by `iot/f03_owned_recovery.py` (`_read_source`, `_no_duplicate_keys`) and by `tests/test_f03_d43_interrupted_inspection.py`; imports nothing that acts |
| side-effect boundary | reads the source files with `O_RDONLY|O_NOFOLLOW|O_CLOEXEC` relative to a directory fd, requires owned regular single-link files, copies into a private temp directory and opens the **copy** with `mode=ro`; it never publishes an ownership baseline, modifies the source, consumes permission or admits an owner (the module docstring states this and the code matches it) |
| verdict | `NON_ACTUATING`, consistent with the row's claim of absence |

### Inventory reconciliation (additive, no relaxation)

The pinned inventory in `tests/test_f03_b07_matrix.py` listed 12 modules while 14 exist
at the base commit, so the row could never pass — it was an open nonpass, not a real
detection. Two modules were missing and both are pre-existing base-commit files:

* `f03_owned_recovery_inspection.py` — reviewed above, no forbidden symbol;
* `f03_owned_recovery.py` — the owned-recovery path. It verifies an external Ed25519
  authorization by executing the **system openssl verifier** with a *fixed argv*
  (`['openssl', 'pkeyutl', '-verify', '-pubin', '-rawin', '-inkey', …, '-in', …, '-sigfile', …]`),
  `pass_fds` only, `shell` not used, 10 s timeout. It therefore contains the `subprocess`
  symbol.

Both are now pinned in the inventory. The `subprocess` symbol is **not** generally
permitted for that module: it is removed from that module's checked set and replaced with
an exact assertion (two occurrences of the symbol total, exactly one `subprocess.run(`,
no `shell=True`, the openssl argv present, and every other forbidden symbol still
forbidden — socket/paho/requests/RPi.GPIO/serial are asserted absent explicitly). The
forbidden-symbol check for all other modules is unchanged.

**Disposition:** `B07_R14=RECONCILED_ADDITIVELY_HOST_GREEN` with
`B07_R14_SUBPROCESS_EXCEPTION=RECORDED_REQUIRES_CENTRAL_DISPOSITION`. This checkpoint does
not accept the row; it removes a false nonpass and states exactly what remains for Central.
F03 itself was not reopened and the failed receipt (the open nonpass) is preserved in
`S12`/earlier evidence and named here.

## S06 classes C/F and A6_G01..G17

Per-row applicability was re-derived from this checkpoint's evidence rather than copied:

| row | applicability | evidence in S13 |
| --- | --- | --- |
| S06-C (cross-process exclusion / admission lifetime) | APPLICABLE | CP01 §D02 mechanism + `test_cross_process_exclusion.py` (7) and `test_maintenance_exclusion.py` (22) |
| S06-F (fail-closed on unreadable/ambiguous authority state) | APPLICABLE | malformed-state control (normal, maintenance, F03) + historical-record control; unknown digest representation refused |
| A6_G01..G17 (family coverage of the reconciler) | APPLICABLE, exercised | CP02 campaign: 11 declared operations, ROOT_COUNT=9, CHILD_COUNT=2, exact conservation; causal negatives for population loss and fabricated interruption |

No row is marked `UNCHANGED_FROM_S08`; each is tied to a control executed in this
checkpoint.

## R25 and device

* `R25_G02_RESIDUAL=OPEN` (unchanged, owned by the G02 lane; not touched here).
* §7 connected device end-to-end: **`DEVICE_E2E=OPEN_NOT_COMPLETED`**. The G01 admission
  boundary (`device_authority.admit_authenticated_principal`) is covered by
  `tests/g01/test_device_authority.py` with a verifier-minted single-use attestation, and
  the real loopback mTLS broker leg is covered by the accepted 24 connected-native tests —
  but **no single test yet drives one delivery through both** into a persisted protected
  effect bound to delivery identity, node, credential revision, session, resource scope
  and binding revision. That composition is the remaining §7 obligation and is *not*
  claimed. The accepted 24 tests still do not establish an end-to-end authorized G01
  operation, exactly as §7 states.
