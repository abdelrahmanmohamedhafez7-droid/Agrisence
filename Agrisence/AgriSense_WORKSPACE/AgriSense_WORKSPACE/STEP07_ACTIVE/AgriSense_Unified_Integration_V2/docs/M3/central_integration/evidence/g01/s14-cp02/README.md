# GC-S14 CP02 — §4 A6 coverage, §5 A5 disposition, §6 B07_R14 provenance

Native interpreter: `/home/user/p1s10-runtime/venv/bin/python` (3.12.12), `-B`,
`PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`. Runtime fingerprint before and after:
`53f551c5…`, 73,340 entries.

## §4 — what the three device-tier reads changed, exactly

`services/g01/device_authority.py` now opens through the accepted managed opener:

```
read_connection(path, operation_id=…, opener=…)   # one connection, one admission, one close
├── live_authority()            (was: bare sqlite3.connect)
├── binding_for()               (was: bare sqlite3.connect)
└── binding_for_principal()     (was: bare sqlite3.connect)
```

No new authority was introduced: `ManagedSqliteOpener`, the cross-process admission and the
operation identifiers are the ones accepted in GC-S13/D02. What changed is *which* boundary
the production reads use, so the A6 coverage for these reads is now coverage of the real
call path rather than of an optional connection used only by the campaign.

### A6 population — the accepted campaign, unchanged, plus one honest extension

The accepted GC-S13 campaign (`services/g01/a6_integration.py::PLAN`) is **conserved
exactly**: 11 operations / 9 roots / 2 children, with the same 11 operation ids

```
g01-identity-ownership      device-authority-lookup    device-ownership-lookup
migration-inventory         migration-verification     snapshot-source
snapshot-destination(child) backup-source              backup-destination(child)
restore-destination         interrupted-recovery-verify
```

and its control still asserts `observations == 11`, `roots == 9`, `children == 2`
(`tests/g01/test_a6_integration.py`, 13 passed after the extension).

The three device-tier reads were **genuinely unobserved**: the campaign exercised the
resolvers on a *campaign-supplied* connection (`binding_for(node_id, connection=…)`), while
production called them with no connection and they opened a bare `sqlite3.connect`. §4 asks
for exactly this case, so the campaign is extended for it — **additively**, as a separate
campaign, so the accepted verdict is not quietly redefined:

```
DEVICE_READ_CAMPAIGN = "g01-a6-device-reads"     3 operations, 3 roots, 0 children
g01-device-live-authority      → live_authority(node_id, opener=…)
g01-device-binding-for         → binding_for(node_id, opener=…)
g01-device-binding-principal   → binding_for_principal(device_id, opener=…)
```

The extension passes no connection and no query — it calls the production functions on their
default path, so the open that is counted is the open a live consumer performs. Verdict:
`observations == 3 == expected_operations`, `roots == 3`, `children == 0`, `failures == 0`.
Controls also prove the reads answer what the consumers need (`authority_revision`,
`binding_id` for both the node and the transport identity, agreeing) and that they refuse
precisely: an authorized node read through a transport identity with no grant yields `None`
from `binding_for_principal` while the other two still answer; a node with no live F03
authority is refused by the accepted resolver (`DeviceAuthorityRefused`) instead of being
fabricated.

### File-level class B — exact paths, with the reason no open exists

| path | what it does | why B |
| --- | --- | --- |
| `services/g01/storage_adoption.py::verify_journal_snapshots` (`:1106`) | `_file_sha256` over each snapshot file (`:1122`), compares to the journal | hashes files; opens no database |
| `services/g01/storage_adoption.py::_file_sha256` / `_manifest` | digest and manifest write | plain file I/O |
| `services/g01/allocation_backup.py::_assert_membership` (`:161`) | path containment check | string/path logic |
| campaign fixture copy (`shutil`, `_write_domain`) | stages domain files into a temp root | copies files the campaign itself authored |
| `services/g01/allocation_backup.py::_normalize_artifact` (`:81`) / `_describe_artifact` (`:150`) | open the **backup artifact** to normalise/describe it (`:86`, `:153`) | artifact is a produced copy, not an allocation domain; counting it would inflate the normal population with a file this code just wrote |

Maintenance-owned opens (`_online_snapshot` `:1042`/`:1044`, `_restore_snapshot`
`:1094`/`:1096`, `_restore_from_journal`) run **inside** `maintenance_lease(...)`. They are
not "unobserved normal operations": D02 makes the lease exclusive, so while they run there is
no concurrent operation to exclude, and §4 asks for coverage of operations that maintenance
must exclude. They are recorded as A-in-maintenance and their interval is observed by the
recovery operation (#13). No open was invented to raise a count.

### Native results for §4

* `tests/g01/test_a6_integration.py` → **13 passed** (10 accepted controls + 3 extension
  controls): accepted population 11/9/2 unchanged; extension 3/3/0 with 0 failures.
* `tests/g01/test_device_authority_managed.py` → 3 passed (CP01): the default read holds the
  admission for its lifetime; cross-thread default reads are refused
  `maintenance_in_progress`; the reads are reconciler-visible.
* `tests/g01/test_device_end_to_end.py` → 8 passed (CP01).

## §5 — A5 R1 Q02

`A5_R1_Q02_ACCEPTED_WRAPPER_REUSE_IN_G01=NOT_APPLICABLE_FOR_CURRENT_VERIFIED_CALLPATHS` is
**conserved as accepted**; A5 is not reopened and no second process wrapper was added. The
connected-device path reaches the durable boundary in-process
(`SimulationExecutor.submit_ingest`) and needs no wrapper at all, which is consistent with
(and does not weaken) the accepted non-applicability.

## §6 — B07_R14 exact provenance against `cf6ec596`

| item | value |
| --- | --- |
| reviewed file | `iot/f03_owned_recovery.py` |
| blob at `cf6ec596` | `9d115738dcdefa9bc3e3ec987d22053591b03d43` |
| blob at HEAD | `9d115738dcdefa9bc3e3ec987d22053591b03d43` (byte-identical; never touched) |
| content sha256 | `482900578de4a998b60c6a1159b84c9dc511f44feb26de2c3024cdbcbcb72759` |
| exact call site | `iot/f03_owned_recovery.py:3467` in `verify_coupled_review_signature` |
| control file | `tests/test_f03_b07_matrix.py`, blob `0560b59bfabb35da4a22e95a2b0bd1c05e6ebb40`, `EXACT_REVIEWED_EXCEPTION = 'f03_owned_recovery.py'` (`:617`) |

The call site satisfies §6 term by term:

* **fixed executable and operation** — the argv literal is exactly
  `openssl pkeyutl -verify -pubin -rawin -inkey /proc/self/fd/<key> -in /proc/self/fd/<payload>
  -sigfile /proc/self/fd/<sig>`; no variable is spliced into a command name or an option.
* **no shell** — `subprocess.run([...])` with a list; `shell=True`, `os.system`, `os.popen`,
  `os.execv/execve`, `os.spawn`, `subprocess.call/Popen/check_output` are absent from the file
  (asserted).
* **no caller-selected command** — the only arguments are three `memfd` descriptors created in
  this function and passed via `pass_fds=tuple(fds)`; the caller supplies a key, a payload and
  a signature, never argv.
* **no network or device access** — no `socket`, `paho`, `requests`, `serial`, `RPi.GPIO`.
* **bounded timeout** — `timeout=10`, asserted as a fixed value.
* **failure propagation** — `check=False` plus
  `if result.returncode != 0: raise RecoveryRefused('authorization signature verification failed')`,
  so a failed verification is a refusal, never a success.
* **ownership / signature semantics** — the payload is the canonical coupled review payload,
  the key is the review binding's `_public_key`, and `signature_verified: True` is returned
  only after exit 0; `authorization_consumed: False` keeps the single-use semantics intact.
* **fds closed on both paths** — `finally: for fd in fds: os.close(fd)`.

`tests/test_f03_b07_matrix.py` now pins this **call site** instead of an occurrence count: a
count could not distinguish this fixed invocation from arbitrary future subprocess behaviour,
which is exactly what §6 forbids. Textual counting alone is therefore no longer the proof.

### Executed

* `tests/test_f03_b07_matrix.py` → **17 passed** (`B07_R14` rows: 17/17), `junit-b07-signature-native.xml`.
* Exact-invocation diagnostic (`b07_invocation_diagnostic.py` → `b07_invocation_diagnostic.json`):
  valid signature exit `0`; wrong signature exit `1`; signature over a different payload exit
  `1`; `fails_closed: true`; OpenSSL 3.0.20. This is labelled a diagnostic because of the
  pre-existing failure below — it is not claimed as a passing product control.

### Pre-existing failure, reported as such

`tests/test_f04_d50_actual_review.py` (3 failed / 2 passed) and
`tests/test_f04_d52_durable_coupled_recovery.py` (7 failed) fail in this sandbox because the
supervised gateway process never reaches `BROKER_SUBSCRIPTIONS_READY` (it stops after
`CONTAINMENT_ESTABLISHED`, `F03_ADMITTED`).

Those failures are **not caused by GC-S13 or GC-S14**: the identical counts reproduce at the
accepted GC-S13 head `6a150aba` and at the protected F05 base `cf6ec596`

```
cf6ec596  tests/test_f04_d52_durable_coupled_recovery.py::…sigkill_interruption…  7 failed
6a150aba  same selection                                                          7 failed
HEAD      same selection                                                          7 failed
cf6ec596  tests/test_f04_d50_actual_review.py                                     3 failed, 2 passed
HEAD      tests/test_f04_d50_actual_review.py                                     3 failed, 2 passed
```

They are recorded as pre-existing environment failures and are not counted as passes, not
claimed as coverage, and not "fixed" by weakening anything. The B07_R14 requirement they would
otherwise support is carried by the green structural control plus the executed diagnostic.
