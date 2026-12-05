# §10 packet — F03 pre-F04 finite reuse gate

## 1. Executed identities

| Item | Value |
| --- | --- |
| HEAD | `08a6824dabbe4a5124dc006dcd78afc222b2d8d2` |
| TREE | `0ca78bd03976a0e68deaf9f3a75a28142d7293e8` |
| PARENT | `e2a164c0a6e35ebb2d26cfdf13c83e494b5d72da` |
| ENTRY | `bb6698b9e6f7a099df0bdb5984cfb38154554f7f` |
| ENTRY TREE | `920e7f3d263453575dfb90fe330ec0a179f26c42` |
| Branch | `arena/b7904c38-agrisence` |
| Published ref | `refs/heads/arena/b7904c38-agrisence` = `08a6824d…` (verified by `ls-remote`) |
| Duplicate, untouched | `arena/b7904c38-agrisense@91ff1cf386e38d273f0c7384ac6c4472c480eabb` |

Commits in this gate, all guard-classified and pushed in order:

| Commit | Group |
| --- | --- |
| `9d96f1d` | `F03_EXECUTABLE` (E01 ownership, E02 issuance snapshot) |
| `09d758c` | `F03_CP03_EXECUTABLE` (E03 runtime correspondence) |
| `2eff37d` | `F03_CP03_EXECUTABLE` (discriminators, corrected D03) |
| `e2a164c` | `COORDINATION_EVIDENCE` (guard allowlist) |
| `08a6824` | `F03_CP03_EVIDENCE` (16-artifact packet) |

## 2. Required node identities

All 174 original F03 node identities retained: 40 (cp02_isolated) + 17 (b07_matrix) +
68 (cp03_entry) + 49 (cp03_connected). Eight added, nine changed net within connected/entry.

- `test_f03_cp02_isolated.py` — 40
- `test_f03_b07_matrix.py` — 17
- `test_f03_cp03_entry.py` — 67 (was 68: 1 control hardened to `chmod 0700`, none removed)
- `test_f03_cp03_connected.py` — 58 (was 49: +8 E-controls, +1 corrected D03 flow)

## 3. Executed results and exits

| Population | Result | Exit |
| --- | --- | --- |
| F03 (all four files) | **182 passed, 1 skipped** | 0 |
| F02 B1–B3.1 canonical subset | **785 passed** | 0 |
| Targeted mutation sweep | **4/4 killed** | 0 |

JUnit: `junit_f03_post_e01_e02_e03.xml`, `junit_f03_dependency_f02_subset.xml`.
The single skip is the runtime-identity control, **skipped by name — not a pass.**

Populations deliberately **not** re-run: F02-C 192, domain 161. No F02-C or domain source
changed (B4 blobs `8d42790c`/`0e5c803f`/`2b903ade` intact; 0 protected files modified; no
`test_f02_*` module imports F03). Prior results stand.

## 4. Durable post-state

From `durable_post_state.txt`, executed against the accepted service:

- E01: ownership record `state=released` after clean release; reopen succeeds.
- E02: snapshot persisted as `session-1 / cred-1 / dev-1`, issuer `n`, revision `1`.
- E03: `dispatched SENT`; command runtime `85.7`; operation `authorized_runtime_s` `85.7`;
  exact match `True`; status `command_created`.

## 5. Runtime pre/post

Pre and post identical: CPython 3.11.2, SQLite 3.40.1, OpenSSL 3.0.20, zlib 1.2.13.
`QUALIFIED_RUNTIME_AVAILABLE=NO` (both qualified paths ABSENT);
`ADDITIONAL_RUNTIME_RECONSTRUCTIONS=0`. No result here is labelled qualified.

## 6. Freeze and refs

B4 frozen sources: 3/3 blob IDs match the frozen values, 0 modifications.
Protected path changes: **0** (F01, F02-C, B4, scientific models, domain service/store, A7,
production APIs, historical evidence untouched). No A7 import, no merge, no force.

## 7. Artifact verification

16 artifacts, sizes and SHA-256 fixed in `ARTIFACTS.md` **before** comparison, then verified
against independently fetched committed objects: **16/16 verified, 0 mismatches.**

## 8. E01/E02/E03 closure

**E01 — CLOSED within the supported model.** Directory admission (absolute, uid-owned,
non-symlink, 0700) enforced before the ledger is opened; exclusive cooperating lease held
admission → use → release; durable ownership record with a content fingerprint that detects
same-inode rewrite *between* admissions; clean release re-fingerprints the holder's own work;
substitution and missing files refused without creating anything. The historical limitation
control is preserved with its original docstring and now asserts detection. **Not claimed:**
protection against privileged or lock-ignoring writers.

**E02 — CLOSED.** The defect was reproduced exactly (replacement authority with identical
boot/binding dispatched, adapter calls 1). `bind_issued_wire` now snapshots the issuance
authority as values and the dispatch gate compares it; a missing snapshot is refused rather
than treated as a match. Canonical bytes/digest unchanged, no second canonicalizer, no
incompatible wire field, caller-supplied authority still untrusted.

**E03 — PARTIALLY CLOSED.** Exact runtime correspondence is enforced with no tolerance and
no substitution, and a disagreement is refused before the run under its own non-retryable
reason. `create_operation` remains server-authoritative (no runtime parameter, Rule 4 not
reproduced). The old `> 0` correspondence claim is corrected additively with real effect
counts for both the valid-but-different and exact cases. **Connected stop remains
`STOP_CONNECTED_UNSUPPORTED`** — published with the measured identity mismatch.

## 9. Remaining exact reuse blockers

| ID | Blocker | Owner |
| --- | --- | --- |
| B1 | No F03→domain operation-identity correlation for `pump_stop` | Central (interface) |
| B2 | No read-only decision preview ⇒ runtime can be matched but not known in advance | Central + domain service |
| B3 | No disposal path for a prepared operation on runtime disagreement | Central |
| B4 | F02 transport authority integration deferred to F04 (as instructed) | F04 |
| B5 | Qualified runtime still absent; runtime-identity control skips | Central |

`STOP_CONNECTED_UNSUPPORTED` and the F04 reuse restriction
(`RUNTIME_AUTHORITY_MISMATCH` must never become retry-eligible) are published in
`STOP_CONNECTED_UNSUPPORTED.md`.

## 10. Recommendations

1. Decide B1 and B2 together — both are about F04 needing the domain's authoritative value
   before it acts.
2. Decide B3 before any F04 dispatch loop exists.
3. Keep `RUNTIME_AUTHORITY_MISMATCH` permanently outside `SAFE_RETRY_REASONS`.
4. Do not upgrade the E01 fingerprint into a tamper-proofing claim.
5. Resolve B5 before any qualification claim; the runtime-identity control must **pass**.

## X. Disclosures

- **Fixture change:** every F03 test root is now explicitly `chmod(0o700)` because
  `mkdir()` yields 0755 under umask 022 and the ownership precondition refuses it. Fixture
  setup only; no control was weakened.
- **Fixture runtime value:** pump commands carry `round(150/105*60, 1)` — the arithmetic and
  rounding of the accepted rule, computed from the fixture's own declared inputs, not read
  back off the service. This is a limitation of the connected path (blocker B2), published.
- **Pre-existing F02 failures:** a blanket `pytest tests/test_f02_*.py` yields 2007 failed /
  2068 passed / 25 collection errors because 25 modules need `fastapi`/`httpx`/`starlette`,
  absent here. Stash-controlled attribution on two such files: **10 failed, 76 passed at
  ENTRY** and **10 failed, 76 passed with the changes** — identical. Not attributable to this
  gate and not repaired.

## Scope statement

Finite source/reuse disposition only. **No F04 code, no real dispatch, no production
migration, no physical operation, no deployment.** F03 general reimplementation not
performed; F03 full connected reuse still NOT YET AUTHORIZED.
