# CP03 — Final Flutter-team handoff package: checkpoint report

- **Checkpoint:** `P2_CP03_FINAL_TEAM_HANDOFF`
- **Entry:** `c8b497cc62f2949009dda33016fab433e2c6d77b` (tree `dc0941de09cac7f5a9473318f84e1e698b97c6ad`, parent `5c46450ba0bf8eeb2be87c9fb216b6837c97928c`, P2 subtree `114388fba50aced4099535f4373108f4432ef932`)
- **Pinned backend base:** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (tree `2857940bc8733b6db5336f855138c854a476c451`)
- **Working branch:** `arena/39c0fe61-agrisence` — nothing committed, pushed, merged, force-pushed or released
- **Verdict:** `CP03_QUALIFIED` — 25 of 25 controls, 12 of 12 isolated semantic negative controls
- **Gates:** `lane_accepted=false`, `project_accepted=false`, `external_team_released=false`, `merge_performed=false`, `production_approved=false`, `flutter_build_performed=false`, `commit_created=false`, `remote_refs_written=none`

## 1. What was asked and what was done

CP03 had to turn an already-qualified API/mock/design/screen package into something a Flutter team can execute without the issuing chat, prove that the package is exactly the entry package plus those additions, and prove that the new controls can fail.

| Requirement | Delivered | Evidence |
|---|---|---|
| standalone guide, sections A–H usable without the chat | 2,782-line guide with A product, B setup from zero, C design system, D 40 screen contracts, E API integration, F mock-first, G 17 milestones, H mandatory handover, I remaining gaps, plus Arabic RTL quick start, English glossary, document map and command reference | `guide-completeness.json`, guide `CONTROL` set `GUIDE-01`, `SCREEN-01`, `JOURNEY-01`, `AR-01`, `SETUP-01` |
| all 40 screens specified | 40 `#### SCR-xx` blocks, each with purpose, journeys and proposed route, entry conditions, role and scope boundary, inputs and validation, data sources and availability class, required components, user actions, response-to-view mapping, nine failure/edge states, accessibility and localization, negative acceptance tests, definition of done, machine-checked safety invariants | `SCREEN-01`, `guide-completeness.json` field counts |
| 17 ordered milestones with inputs, responsibilities, artifacts, DoD, positive tests, negative tests, blocking conditions | M1–M17 present; M16 is the only milestone blocked on an external approval and the only one that may not start immediately | `PLAN-01` |
| mandatory handover list and explicit rejections | §H lists the deliverables and rejects Figma-only, screenshots-only, APK-only, binaries-only, missing lockfiles, hardcoded credentials, untested mock, partial-as-complete and an app that cannot switch to the approved APIs; signing keys, keystores and real farmer data are forbidden | `HANDOVER-01`, `CHECK-01` |
| 18 unresolved fail-closed bindings published | §I.1 table: screen and field, purpose, missing evidence, the `UNAVAILABLE` state the UI must render, resolver owner, reopen condition | `FIELD-01`, `BINDINGS` in the guide |
| mandatory delivery checklist | 15 sections, 64 open items, owner review procedure, rejection criteria, ambiguity reporting, sign-off tables | `TEAM_DELIVERY_CHECKLIST.md`, `CHECK-01` |
| machine-readable contract manifest at the package root | `CONTRACT_MANIFEST.json` mirror + `manifests/contract-manifest.json` sidecar, byte-identical, `--check` clean | `MANIFEST-01`, `CONTRACT-01` |
| no rebuild of the API/architecture/screens/schemas/fixtures/mock/journeys | the 22 current OpenAPI schemas, 9 observed fixtures, 27 proposed contracts, 128 proposed schemas, 263 proposed fixtures and 57-route inventory are unchanged from entry | `PRESERVE-01`, `entry-verification.json` |
| transfer inventory against the entry | `evidence/cp03/transfer-inventory.json` — declared additions and modifications, nothing else | `MANIFEST-02`, `package_cp03.py --check` |

## 2. Measured results

| Measure | Value |
|---|---|
| CP03 controls | 25 of 25 pass |
| CP03 isolated semantic negative controls | 12 of 12 fail on the mutated corpus with their exact expected control id |
| CP03 verdict | `CP03_QUALIFIED` |
| focused pytest (`test_cp02b_r2`, `r2a`, `r2b`, `r3`, `test_cp03`) | 68 passed, 0 failed |
| `conformance/test_cp03.py` | 6 passed |
| contract manifest `--check` | `sidecar_matches`, `mirror_records_current_sidecar_sha256`, `mirror_matches_sidecar` all `true` |
| packaging `--check` | `inventory_matches`, `manifest_matches` both `true` |
| R2B journey runner | 6 journeys, 12 lifecycle scenarios, 208 steps, 0 failing |
| sample contract client | 6 journeys executed, 0 failed |
| guide | 2,782 lines / 208,389 bytes, 40 screen contracts, 17 milestones, 11 wire codes, 2,265 Arabic characters, 0 placeholder residue |
| checklist | 189 lines, 15 sections, 64 open items |
| Flutter-consumable current routes | 23 of 25 inventory-eligible (18 reads + 5 mutations), 32 excluded by class, 0 production-eligible |
| proposed contracts | 27, all `PROPOSED_MOCK_ONLY`, 0 approved |
| unresolved field bindings | 18 of 112 |
| entry files unchanged by this checkpoint | 571 of 581; 10 modified, 0 missing, 0 outside scope |
| files added by this checkpoint | 16 transfer entries (plus the two self-referential records), 597 artifacts in the manifest (bytes recorded there) |

## 3. Design decisions that a reviewer should be able to challenge

1. **Telemetry ingest is not application authority.** The inventory marks `ep_v1_readings_post` and `ep_v1_readings_batch_post` as eligible mutations, but a client that can write readings can forge the measurements the product displays. The guide and the consumer index therefore exclude them from the Flutter surface (23, not 25) while leaving the inventory untouched. The exclusion is recorded in the contract manifest under `excluded_from_flutter_surface.telemetry_ingest_not_a_farmer_action`.
2. **`ep_v1_models_crops_get` is a read.** The pinned source is `@app.get("/api/v1/models/crops")` (`api/app.py:585`) and the inventory says `READ_ONLY_IDEMPOTENT`; the consumer index row was corrected. No eligibility flag moved.
3. **The R3 guide is archived, not deleted.** CP03 replaces the document R3 qualified. `evidence/cp03/superseded/r3-guide.md` preserves it byte-for-byte (`sha256 40370e96…`), `evidence/cp03/superseded-guides.json` records its source commit, and `conformance/validate_cp02b_r3.py` gained a declared-supersession branch that verifies the archive and keeps every semantic control pointed at the live package. UT-1 below records the alternative that was rejected.
4. **The guide carries no internal mechanics.** No Arena instructions, no patch-transfer procedure, no checkpoint-recovery operations. Those live in `RECOVERY.md`, which is not team-facing.

## 4. Verification commands and their exact results

```text
python3 conformance/validate_cp03.py                  -> CP03_QUALIFIED, exit 0
python3 conformance/validate_cp03.py --verbose        -> 25 PASS, 12 negative controls PASS
python3 conformance/build_contract_manifest.py --check -> three true values, exit 0
python3 conformance/package_cp03.py --check           -> inventory_matches=true, manifest_matches=true
python3 -m pytest -q -p no:cacheprovider conformance/test_cp02b_r2.py \
    conformance/test_cp02b_r2a.py conformance/test_cp02b_r2b.py \
    conformance/test_cp02b_r3.py conformance/test_cp03.py -> 68 passed
python3 conformance/journey_runner_cp02b_r2b.py       -> RESULT: PASS, 208 steps, 0 failing
python3 conformance/sample_contract_client.py --profile mock --journey all -> 6 journeys, 0 failed
```

## 5. Failure ledger (preserved)

Every failure below happened in this checkpoint and is recorded with its cause and its resolution. Nothing is presented as if it had passed first time, and nothing is deleted.

| # | Failure observed | Cause | Resolution | Still true? |
|---|---|---|---|---|
| F1 | `FAIL JOURNEY-01` — "the guide does not state the invariant 'a receipt is never labelled a diagnosis'" | the invariant existed as a rule in three places but never as an explicit journey invariant sentence | added an explicit invariants paragraph after the journey table, in the assembled source of truth | fixed |
| F2 | `FAIL REF-01` — "22 consumable routes are not referenced in the guide" | the control collected all 55 non-ingest routes instead of the 25 eligible ones, so excluded routes were demanded in a team guide | control scoped to `ui_exposure_eligibility` candidates, which is the intended surface | fixed (control bug, not a package defect) |
| F3 | `FAIL AR-01` — "the guide carries no substantive Arabic text" | the control required one 40-character contiguous Arabic run; real bilingual headings contain Latin, punctuation and spaces | control now counts Arabic characters (2,265 present) | fixed (control bug) |
| F4 | `FAIL SETUP-01` — "the guide claims 'certified diagnosis'" | the phrase list of forbidden build claims also contained a prohibition sentence's phrase, so the guide was flagged for forbidding it | removed from the claim list; the guide's prohibitions are now checked by `PROD-01` and `DESIGN-…` semantics instead | fixed (control bug) |
| F5 | `FAIL HANDOVER-01` — "the handover section omits 'complete `lib/` dart source'" | the control searched a phrase the guide renders as prose | control matches the requirement's meaning ("all Dart source") instead of one casing of one sentence | fixed (control bug) |
| F6 | `FAIL MANIFEST-02` ×6 and `FAIL INT-01/INT-02` ×5 — checkpoint mismatch, path-set drift, hash mismatch on the guide, `STATUS.md`, the consumer index and both manifests | the artifact manifest still described the R3 package; packaging had not been re-run after the CP03 documents were written | regenerated the contract manifest, then the transfer inventory, then the artifact manifest, in that dependency order | fixed |
| F7 | `FAIL FIELD-01` ×8 — "an unresolved row does not require an unavailable state" | the 18 published bindings described the unavailable behaviour in prose without naming the `UNAVAILABLE` state the UI must render | every row's required-UI cell now leads with `` `UNAVAILABLE` (fail-closed) `` | fixed |
| F8 | `FAIL PRESERVE-01` — `EXCEPTION: KeyError: 'response_sha256'` | the control used a field name the observed-fixture manifest does not have (`sha256` and `payload_sha256` are the real fields) | control reads the manifest's own schema | fixed (control bug) |
| F9 | `FAIL PRESERVE-01` — "23 current schemas, expected 22" | the directory count included `schema-manifest.json`, which is an index, not an OpenAPI component schema | control excludes the index and counts 22 component schemas | fixed (control bug) |
| F10 | `FAIL VER-01` ×5 — `STATUS.json`/`README.md` did not carry the CP03 checkpoint, version or classification | the durable records still described R3 | rewrote `STATUS.md`, `STATUS.json`, `README.md`, `RECOVERY.md`, `HANDOFF_MANIFEST.json` and prepended the `CHANGELOG.md` entry | fixed |
| F11 | `NC-11` did not fire — "farmer telemetry ingestion is authorized -> expected CONSUMER-01, saw []" | the negative control's mutation appended prose naming the HTTP path, while the control keys on endpoint ids, and the control's negation vocabulary accepted the word "ingest" | mutation names `ep_v1_readings_post` / `ep_v1_readings_batch_post`; the control's negation vocabulary no longer treats "ingest" as a disclaimer | fixed; `CONSUMER-01` now fails exactly when the guide authorizes ingest |
| F12 | `FAIL GUIDE-01` ×12, `FAIL SEP-02`, `FAIL SEP-03`, `FAIL API-02` ×3, `FAIL REF-01`, `FAIL INT-01`, `FAIL INT-02` ×4 in the **R3** validator | CP03 legitimately replaced the R3 guide, extended the consumer index with the §2.1 boundary and moved the artifact manifest forward; R3 asserted its own document identity against the live tree | see §6: archived the R3 guide, added the declared-supersession branch, and fixed the three genuine CP03 defects R3 exposed (an undeclared contract id, the §2.1 table shape, and a phrase R3's naive regex read as a production claim) | fixed; all six R3 tests pass |
| F13 | 44 failed / 8 errors on the first full focused pytest run, all HTTP suites reporting `RemoteDisconnected` and `KeyError: 'date-time'` | the recreated virtualenv had `jsonschema` 4.25.1 without `rfc3339-validator`, so the mock aborted on its first timestamped response and closed the connection | installed `rfc3339-validator` (and `rfc3987`, `webcolors`); the mock then validated normally | fixed; this is an environment dependency, documented in `RECOVERY.md` |
| F14 | R3 negative controls and `test_cp02b_r3.py` relied on the live guide and manifest | same as F12 | after the supersession branch, 6 R3 tests and 12 R3 negative controls pass against the CP03 package | fixed |

Historical failures that are **not** fixed here, by design: the 14 R1B and 1 CP01-R4 validator failures recorded in `evidence/cp02b-r3/historical-campaigns.json` assert prior package identity at their own subjects. They are preserved, not repaired, and the CP03 run does not claim a green historical full suite.

## 6. Historical compatibility detail

The R3 validator is a historical artifact; CP03 changed it. The change is narrow and inspectable:

- a `SUPERSEDING_CHECKPOINTS` tuple containing only `P2_CP03_FINAL_TEAM_HANDOFF`;
- `supersession()` which activates only when `manifests/contract-manifest.json` names a declared successor **and** `evidence/cp03/superseded-guides.json` records an archive for `P2_CP02B_R3_INTEGRATION_QUALIFICATION` whose hash still matches;
- `check_integrity` accepts a declared successor checkpoint only if that preservation record verifies and pins the R3 commit, and keeps the full path-set, hash and scope verification;
- `check_guide` runs its chapter assertions against the hash-verified archive when supersession is active, and against the live guide otherwise;
- every other R3 control is untouched and still runs against the live package.

Rejected alternative (UT-1): skip the R3 document controls when superseded. That would have been shorter, but it would have deleted an assertion instead of redirecting it, and this checkpoint refuses to buy green by weakening a check.

## 7. What is not true

- No Flutter application was implemented; no Dart or Flutter toolchain exists in this environment; no APK, no build log, no test-on-device claim.
- No route became production-eligible (`0/57`), no screen is production-approved (`0/40`), no proposed contract is approved (`0/27`).
- No contract was frozen, no shared backend source was read for modification or written, no staging was executed, nothing was deployed, nothing was released to an external team, nothing was merged.
- The 18 unresolved bindings remain unresolved; each needs a backend decision this lane cannot make.
- The package is a candidate. `CP03_QUALIFIED` means the package satisfies its own published contract; it does not mean any human or Central accepted it.
