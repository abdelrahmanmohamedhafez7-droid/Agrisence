# D51 Allocation Reentry and Complete Authoritative Recovery Review

**Directive 51 deliverable — complete read-only coupled recovery review and cold runtime recovery on execution branch `arena/803721a2-agrisence` (base `837c2060fb1e10e2e236b095defe150090b3d745`).**

This deliverable closes the four unreviewed coupled-review boundaries left explicitly fail-closed in D50 (`117_D50_REVIEW_IMPLEMENTATION_PARTIAL.md`), recovers and exports a freshly qualified P1 cold runtime/broker environment after sandbox allocation loss, and supplies the exact candidate A06 replacement-binding tuple for Central authorization. It implements **read-only review and cryptographic verification only**: `verify_coupled_review_signature` always returns `recovery_permitted=false`, `authorization_consumed=false`. No ordinary admission, F01 contract, `services/pump_simulation.py`, A06 binding (`tests/f04_a06_binding.py`), preserved D48 sender candidate, durable baseline, or recovery executor was modified or activated.

---

## 1. Allocation Reentry & Survival Audit

Upon allocation reentry on branch `arena/803721a2-agrisence`, every workspace, git, runtime, broker, and candidate invariant was audited prior to any code change:

| Survival Dimension | Observed Value | Evidence / Disposition |
| --- | --- | --- |
| `WORKSPACE_SURVIVAL` | `PARTIAL_SURVIVED` | Repository checkout survived; local git ref/index had drifted from published D50 HEAD before restoration. |
| `GIT_OBJECT_SURVIVAL` | `LOST_LOCALLY_RESTORED` | Local branch ref and index re-aligned to published D50 commit `837c2060fb1e10e2e236b095defe150090b3d745` (parent `2c67de5721e836dca81f85412daa5548d8a50786`, tree `55e88719...`); pre-realignment tracked diff archived outside git at `.arena/d51-entry/tracked-base-diff.patch` (SHA256 `d0356457...`). All 7 published D50 Central blobs, unchanged D49 receipt (`1bdbfb0b2d9dbe0d8ae64c0886c235a207f15863`), and frozen `iot/f01_contracts.py` (`33b3d6330de56f6df14e97790a25e30c21a0f45f`) verified byte-identical. |
| `RUNTIME_SURVIVAL` | `LOST` -> **RECOVERED** | D39 `/home/user/p1-runtime-d39` missing (never aliased). Fresh Path C cold recovery (`p1-cold-runtime-recovery-d51-07e6ea4c`) qualified into `0700` `/home/user/p1-runtime-d51`. |
| `BROKER_SURVIVAL` | `LOST` -> **RECOVERED** | D39 `/home/user/p1-broker-d39` and `/tmp/f04-d39-qualified-plugin` missing (never aliased). Fresh Path C cold recovery built and qualified Mosquitto 2.0.23 + `f04_identity_forward.so` + `paho-mqtt 2.1.0` into `0700` `/home/user/p1-broker-d51`. |
| `CANDIDATE_SURVIVAL` | `SURVIVED` | All `22/22` dirty unactivated D48 sender candidate files verified exact SHA256 match against `d49-d48-sender-candidate-preservation.tar.gz` (SHA256 `a119c0e04a68838573b4bac370d848b6c994d2d6261b9022387f6b38eec364be`). Preserved strictly untouched, unactivated, and unstaged. |
| `REPLACEMENT_BINDING_REQUIRED` | `YES` | `tests/f04_a06_binding.py` remains untouched and bound exclusively to lost D39 identities; Central authorization is required before any rebinding. |

---

## 2. Candidate A06 Replacement-Binding Tuple (For Central Authorization Only)

**Do not treat this tuple as self-authorized.** `tests/f04_a06_binding.py` was not modified. Running `tests/test_f04_d40_a06_binding.py` on the recovered D51 interpreter continues to fail closed (`mandatory runtime absent` on N01/N05/N06; N02/N03/N04/N07/N08 pass; `tests/test_f02_b3_2_s3_r18_a06.py` passes `12/12`).

Path C cold recovery (`p1-cold-runtime-recovery-d51-07e6ea4c`) exited `0` (`COLD_RUNTIME_QUALIFIED`, stages `C01`–`C13`) from local P1 commits `ad830a796473485dc0ca9c15db4dd8ba842e5fb4` (`DEPLOYMENT_PREPARATION.md`) and `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (executable subject, tree `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`), and `export_cold_evidence.py` exported and verified `1052` evidence files (`PASS`, `exact_byte_identity_verified: true`, `LIVE_FINGERPRINT_MATCH: true`) into `docs/M3/central_integration/evidence/f04/cp03-continuous-device-lifecycle/d51-p1-r7f-export/`.

| Binding Field | D51 Candidate Value (Awaiting Central Authorization) | Lost D39 Historical Reference |
| --- | --- | --- |
| `RUNTIME` | `/home/user/p1-runtime-d51` (`0700`) | `/home/user/p1-runtime-d39` (missing) |
| `BROKER` | `/home/user/p1-broker-d51` (`0700`) | `/home/user/p1-broker-d39` (missing) |
| `EVIDENCE_RELATIVE` | `docs/M3/central_integration/evidence/f04/cp03-continuous-device-lifecycle/d51-p1-r7f-export` | `.../d39-p1-r7f-export` |
| `TARGET.entry` | `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` (tree `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`) | `f2b79f4580686f2c9b71614b335bb06bd35d9e1f` |
| `TARGET.contract` | `52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a` | `52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a` |
| `EXPORT.run_id` | `r7-export-20261215T084804Z-da42932d` | `d39` |
| `EXPORT.disposition` | `FULL_COLD_RUNTIME_QUALIFIED` (`full_qualification_claimed: true`, `ACTUAL_RUNTIME_EVIDENCE`) | `FULL_COLD_RUNTIME_QUALIFIED` |
| `EXPORT.file_count` | `1052` (plus `export-manifest.json` & `export-verification.json` = `1054` total) | `1118` (`1120` total) |
| `MANIFEST_BYTES` | `373628` | `399597` |
| `MANIFEST_SHA` | `6646385ea148d50a2ad72ccbcc564bb53283f66e2de59bed724466142c9cd80b` (blob `e60bc6a43d7c1f3304e7a2c7922e47a0e03a091f`) | `191bf4223b3c89e26f18ca2f70d0e3d344fc4d29bd425d302bf234d81e707276` |
| `EXPORT_VERIFICATION_SHA` | `f0aaeef92a75489ed39a3b9d3ae88d9cb0426d60a2d81e63726f8cb67db2cb59` (blob `1748124d48d41f176c64d5d9e0344c52056d51ee`) | — |
| `TARGET_JSON_SHA` | `98ddf6b41a69cd1366d77da2673919cfcd76a7e49b0f6bc5bd0c86c09a82c085` (blob `0ca9a817d7b4d7897f3ac69f4e2f07e3b124bed3`) | `b3a4f3ffee831dcd51dd8b16e7acf40d8c56aefad58a75ca26ef03a0b1c597d0` |
| `C09_JSON_SHA` | `d49afb2f72d88aad9e8958038bc1f91084beadc2d1653b16ef89c750562407a1` (blob `10225a6ee45198811a02107d3ef764a6e0bc8b52`) | — |
| `C13_JSON_SHA` | `d1f7bfd8d6a57611c05622516036b031fb67c85d03a36777e4573155618ed4bb` (blob `10fb708f551ab8133ebbab81bd6a916ddfba5f3f`) | — |
| `CAMPAIGN_SUMMARY_SHA` | `107778cef4eeeb3f782b6af15af525338129a08056c4f340465fe617aa8d9533` (blob `054bc62426657f63bb4f32021bbc964bd5c20fd2`) | — |
| `C13_FINGERPRINT` | `830362d492aaa6502c58711fcfe9229cb635bcee468fcdc0f2e07a2de44c90ac` (`LIVE_FINGERPRINT_MATCH: true`) | `36bb465f27c7c9d6dc64d87c1a654e88a849760b5d25130f32c15c2b0f50de5c` |
| `BROKER_SHA` (`mosquitto 2.0.23`) | `bb5ac9ba9feae3a51605f92e7912113c7755a235766133bef611229273c435f0` | `4d9d0ab6ff2eb908753474163e99154ef1619697c0c34cf0c6336c8642bb258a` |
| `PLUGIN_SHA` (`f04_identity_forward.so`) | `2cc7aab6b0e433faf5c3c74daeb21a50ee27e2391865a77668bc7287a15e3cc1` | `83b93d1b02fa6dfd7091654b6dc3416df9ced32ed7506f0f757bc183bdf271dc` |
| `PAHO_SHA` (`paho-mqtt 2.1.0`) | `5a3f0f73b344541828586a90f79a6beecb8e4396d8b81064bc2920c1a853618a` | `5a3f0f73b344541828586a90f79a6beecb8e4396d8b81064bc2920c1a853618a` |
| Native Stack | Python `3.12.12` (`2b46f95b232a6608c8e0b868e310bac66877c4b8ce98aad27397935c86256019`), SQLite `3.50.4`, OpenSSL `3.0.20`, zlib `1.3.1` | Python `3.12.12`, SQLite `3.50.4`, OpenSSL `3.0.20`, zlib `1.3.1` |

---

## 3. Complete Authoritative Read-Only Recovery Review (`iot/f03_owned_recovery.py`)

Source blob: `f315dd354feaaf70fb07b5850ba6fff8dc9ef1db` (SHA256 `5e64be9599752fbafc85dae2fce419a481798e438e2f86208f5672fa65db2417`).
All existing D48/D50 APIs and fail-closed behaviors are preserved, and all four D50 unreviewed boundaries are now implemented strictly read-only (`PRAGMA query_only=ON`, zero database mutation, deterministic canonical JSON packet `f04-coupled-review/1`):

1. **Boundary 1 — Trusted Instantiated Domain-Factory Binding (`validate_instantiated_domain_bindings` + `SupervisedRecoveryBinding`)**:
   - Before gateway launch, `SupervisedRecoveryBinding` validates the configured `domain_factory`, instantiates and inspects the returned domain objects, verifies each domain's underlying `store._connect()` opens the exact concrete `owner_db` inode/identity (`PRAGMA database_list` + `os.stat` device/inode + owner schema SHA256), rejects aliased, wrong, or spoofed stores (`opened unrelated database`), enforces valid timezone configuration, accepts valid `'pump'` (supported) and `'window'` (recorded `supported=false`) mappings, and refuses unknown domain keys before startup.
2. **Boundary 2 — Authoritative Read-Only Receipt, Confirmation & Owner Provenance**:
   - Under held three-store exclusion (`F03`, `F02`, `owner`), `_review_provenance` validates F02 session/grant bindings, F03 `f03_command_journal` / `f03_outbox_attempt` / `f03_preparation_intent` / `f03_domain_link` cross-table integrity, reconstructs every `f03_operation_inbox` receipt ID using `f03_contracts.AcknowledgementIdentity` (detecting `receipt_id_mismatch`, `receipt_command_field_mismatch`, `receipt_wire_digest_mismatch`), validates STOP-to-original command links via `f03_domain.validate_original_stop_link` over a read-only `_ReadOnlyLinks` adapter (zero DDL under `PRAGMA query_only=ON`), and verifies `pump_measurement_provenance` evidence digests and payload correspondence against `pump_simulation_operations`.
   - Unresolved `CLAIMED` / null-sent reservations remain explicitly classified as unresolved (`CONSISTENT_UNRESOLVED_STATE`) rather than guessed as unsent or confirmed; confirmed lifecycles with complete receipt, stop-link, measurement provenance, and device correspondence classify as `CONSISTENT_CONFIRMED_STATE`.
3. **Boundary 3 — Exact Owner Accounting Under Configured Domain/Timezone Semantics**:
   - Reuses `services/pump_simulation.py` read-only (zero modifications to `services/pump_simulation.py`) — specifically `_pump_parse_time`, `_validate_cycle_identity`, `_op_day_evidence`, `_usage_today_and_lifetime`, and `_events_by_op` — under the owner store's authoritative `trusted_tz`.
   - Verifies exact rational `Fraction` (`'num/den'`) conservation for daily and lifetime totals (e.g., `'150/1'`, `'140/1'`, `'0/1'`), detects scalar/relational/provenance/timezone contradictions (`CONTRA...`), and refuses unsupported populated domain tables (e.g., non-empty `vent_simulation_operations` -> `CONTRADICTORY_OR_UNREVIEWABLE_STATE`).
4. **Boundary 4 — Complete External F04 Artifact Review (`_canonical_external_artifacts`, `_review_external_artifacts`)**:
   - Validates explicit external artifact declarations (`broker_persistence`, `device_stores` with `node_id`, `path`, `resource_key`, `required`), rejecting relative, symlinked, duplicate, or malformed paths at binding time.
   - Inspects required device SQLite stores read-only: checks presence (`missing_required_device_artifact`), rejects symlinked DB or `-wal`/`-shm` sidecars (`symlinked_device_sqlite_sidecar`), detects active concurrent device writers (`device_artifact_writer_active`), validates device schema and immutability triggers (`synthetic_flow_{config,frames,samples}_no_{update,delete}`, detecting `device_artifact_schema_invalid`), cross-checks device command/operation/synthetic-flow-frame identities and digests against F03/owner records (`device_command_digest_or_identity_mismatch`), and computes WAL-checkpoint-invariant logical hashes (`_sidecar_meta`) so release/reacquire revalidation remains byte-identical across WAL checkpoints.
5. **External Ed25519 Signature Verification (`verify_coupled_review_signature`)**:
   - Re-executes `review_coupled` under freshly held exclusion, requires `eligible_for_authorization=true` and byte-identical packet digest, checks action/policy/key-identity/authorization-ID format and `issued_at`/`expires_at` bounds against the verifier clock (`authorization expired or not yet valid`), verifies the OpenSSL Ed25519 signature against the pre-launch captured public key, and always returns `recovery_permitted=false`, `authorization_consumed=false`.

---

## 4. Verification Evidence & Receipts

### 4.1 Overlay Qualification Suite (`junit-d51-review-final-verified.xml`)
- **Artifact**: `junit-d51-review-final-verified.xml` — blob `d82631f57a472ae01d1e98e18dedadc4faff4ebd`, SHA256 `509c5abb131a24d5943072932c57f393f377fa7b4007fd49a36da1e7c632a70e`
- **Result**: **144 passed, 0 failed, 0 errors, 0 skipped** (`44.31s`) on recovered D51 runtime (`/home/user/p1-runtime-d51` + `/home/user/p1-broker-d51`, Mosquitto `2.0.23`, `f04_identity_forward.so`, seccomp-contained `GatewayProcess`) over `837c2060fb1e10e2e236b095defe150090b3d745` + 22 byte-identical archived unactivated D48 sender files (test subject only) + 3 D51 tracked files:
  - `iot/f03_owned_recovery.py` — blob `f315dd354feaaf70fb07b5850ba6fff8dc9ef1db` (SHA256 `5e64be9599752fbafc85dae2fce419a481798e438e2f86208f5672fa65db2417`)
  - `tests/test_f03_d50_review_boundary.py` — blob `e9eb11e54f50cb8f08a4220ad52f208c73b4673d` (SHA256 `50e7538469f42363913c6bdae139f23eeb18789017f5462d86e31e0991dbe4bc`, **8/8 passed**)
  - `tests/test_f04_d50_actual_review.py` — blob `8f7321ca1d347545bedcdbf098e5b7db74f5dc95` (SHA256 `cf4ebccb3a3c1379c857969fc809d0b723295aeb2928ec0a36a60d8a33a9b004`, **5/5 passed**):
    1. `test_d51_actual_populated_unresolved_review_and_external_signature`: live interrupted gateway with actual unresolved `CLAIMED`/null-sent row -> `CONSISTENT_UNRESOLVED_STATE`, `eligible_for_authorization=true`, zero DB mutation, release/reacquire byte-identical packet + ephemeral Ed25519 sign/verify (`recovery_permitted=false`, `authorization_consumed=false`), negative checks on live sender, forged/wrong-signer/wrong-authority/expired/not-yet-valid/wrong-action tokens, and post-sign owner write invalidation; F02/F03 ordinary admissions continue to refuse.
    2. `test_d51_actual_confirmed_lifecycle_review_and_external_signature`: live full RUN -> synthetic flow telemetry -> STOP -> confirmed lifecycle (`140.0 mL`, exact `'140/1'`, `findings == []`) -> `CONSISTENT_CONFIRMED_STATE`, `eligible_for_authorization=true`, verified stop-receipt & measurement proofs, external Ed25519 verification across release/reacquire.
    3. `test_d51_causal_negative_wrong_and_spoofed_factory_store` (`wrong_owner_domains`, `spoofed_owner_domains`): both refused with `RecoveryRefused` before gateway startup.
    4. `test_d51_causal_negative_provenance_accounting_external_and_unsupported_domain`: causal tamper matrix on live confirmed state verifying `CONTRADICTORY_OR_UNREVIEWABLE_STATE` (`eligible_for_authorization=false`) for missing required device store, active concurrent device writer, device command digest/identity mismatch, altered device schema/dropped immutability trigger, exact accounting scalar/relational mismatch, tampered inbox `command_sha256` (with immutability trigger restored), tampered inbox `receipt_id` (with immutability trigger restored), tampered `pump_measurement_provenance` digest (with immutability trigger restored), and populated unsupported `vent_simulation_operations` domain row.

### 4.2 Isolated Clean-Source Suite (`junit-d51-isolated-final-verified.xml`)
- **Artifact**: `junit-d51-isolated-final-verified.xml` — blob `3d39488cdb2265341effca04d259cea6a5fc2ed3`, SHA256 `40dd12dc27eb6f19d37a2c6e821ac2851ab1d4e5410ebe3bd6d3951ebfd19fec`
- **Result**: **139 passed, 1 skipped (`experimental sender overlay required`), 0 failed, 0 errors** (`26.91s`) executed in a clean temporary checkout (`git archive 837c2060fb1e10e2e236b095defe150090b3d745` + ONLY the 3 D51 tracked files, zero dirty sender candidate overlay).

### 4.3 Preserved & Frozen Invariants
- `iot/f01_contracts.py`: unchanged frozen blob `33b3d6330de56f6df14e97790a25e30c21a0f45f`.
- `junit-d49-actual-recovery-initial.xml`: unchanged blob `1bdbfb0b2d9dbe0d8ae64c0886c235a207f15863`.
- `services/pump_simulation.py`, `tests/f04_a06_binding.py`, `d39-p1-r7f-export/`: `0` lines diff vs `837c2060fb1e10e2e236b095defe150090b3d745`.
- Preserved D48 sender candidate (`22/22` files): verified exact SHA256 match against `d49-d48-sender-candidate-preservation.tar.gz` (`a119c0e04a68838573b4bac370d848b6c994d2d6261b9022387f6b38eec364be`); not staged, not published, not activated.

---

## 5. Explicit Non-Claims and Remaining Open Gates

- **A06 replacement binding is NOT yet authorized**: `tests/f04_a06_binding.py` remains bound to lost D39 until Central explicitly authorizes replacement with the D51 tuple in Section 2.
- **No recovery execution or authorization consumption**: D51 implements read-only coupled review and signature verification only (`recovery_permitted=false`, `authorization_consumed=false`). Durable replay protection, authorization consumption, baseline replacement, interruption resume, and gateway restart are not implemented.
- **Open CP03 / Central gates**: experimental D48 sender session safety, OWN-R01–R16, HIST-382, final campaigns, CP03 acceptance, and Central promotion remain **OPEN / DEFERRED**.
