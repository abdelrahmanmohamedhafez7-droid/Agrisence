# R18 Package B — bounded executable evidence

**Assignment:** AgriSense AI V1, A1, S3, existing R18 assignment. **Branch:** `arena/39adb68d-agrisense`. **Scope:** B01–B04 only; no A2/A3/A4 changes, migrations, hardware, physical actuation, release, S4, branch change, merge or PR.

## Accepted upstream baseline

Package A is reused as accepted at the finite boundary; it was not restarted or re-run for this checkpoint. Its tested executable is `6aef0e26be47f00412baf8181938fdf8b79d854f`. Retained evidence: `full-regression-isolated-package-a-final.txt` records **6,861 passed, 1 skipped, 1 warning**, child isolation PASS, runner exit 0; `strict-audit-package-a-mapping-final.txt` records **2,973 passed, 1 warning**, proof collection/status PASS, `PACKAGE_A_NUMERICAL_CLOSURE=PASS_FINITE_BOUND`, and strict exit 1 solely for the two independent global blockers. Do not conflate this accepted finite Package-A closure with global S3 completion or repeat Package A absent a reproduced regression.

The separate enclosing historical tool exit 1 remains recorded as `OUTER_SHELL_EXIT_DISCREPANCY=DOCUMENTED_CAUSE_NOT_ESTABLISHED`; the unavailable original shell/pipeline statuses are not reconstructed. The two global strict blockers remain `independent_all_nine_consumers_bidirectional_semantics_and_carriers` and `independent_all_supported_paths_and_ambiguities`. Package B evidence does not clear either one.

## B dispositions

All four dispositions are finite and specific to the actual software-only direct Rule4 simulation consumer, its declared inputs and the retained crosswalk. The crosswalk's earlier R17 `PENDING_SPECIFIC_PROOF` rows remain historical; this R18 continuation supersedes them only for the B01–B04 scopes below.

| Obligation | Disposition | Executed proof and bounded result |
|---|---|---|
| **B01 — path-specific carriers/exceptions** | `VERIFIED_NEW` | R13/R17 actual dose/state paths; all five typed evidence families; nested dict/list/tuple/Reading/Result-details carriers; both Reading roots and metadata; R14 profile-Result traversal and retained context-specific behavior. New R18 tests fill the remaining non-MeasurementResult state-root carrier cells and assert the exact original evidence identity/path and non-actuator diagnostic. Every actual path rejects typed evidence before numeric use. This does not imply universal traversal in other consumers. |
| **B02 — dynamic-profile provenance, mappings and ambiguity** | `VERIFIED_NEW` | R8 independent finite profile-field grammar oracle and competing-binding rejection; R1 delimiter-bearing key identity; R8 actual selected/unselected typed evidence and duplicate-match diagnostic; new R18 actual decision with a conflicting unselected profile first, selected map-key/declared-key/source provenance, plus a wrong competing static binding that is rejected as ambiguous. The selection is method/media-specific; diagnostic provenance is not treated as decision authority. |
| **B03 — conditional simulation interactions** | `VERIFIED_NEW` | New R18 actual-call matrix includes active cycle with required feedback valid and omitted; required feedback missing; inactive cycle; stale and not-strictly-after-dose readings; inadequate post-dose response; invalid moisture unit; invalid selected-profile unit; and stale selected network source. Each case asserts its expected decision and missing dependency, with active valid controls asserting selected profile/source, data-source provenance and feedback result. All returned branches remain `pump_on=False`, require external safety interlocks, and explicitly set `automatic_actuation=False`. |
| **B04 — direct-simulation numerical dependencies** | `VERIFIED_NEW` | New R18 direct-call proof checks the requested dose and caller-supplied daily/cycle usage limits (including exact nonzero remaining balances), original caller inputs unchanged, exact `Fraction` volume/runtime/rate bounds, and a sentinel that fails if the direct simulation opens the persisted `GreenhouseStore`. Reuses the accepted A01 direct numeric proof. Confirmation-flow A04 and SQLite accounting/snapshot A05/A06 are `NOT_APPLICABLE_WITH_PROOF` to this direct pure decision boundary; B04 does not close or re-scope those separate obligations. |

No conclusion is made for downstream workflows outside this direct consumer, unsupported numeric types, arbitrary caller object graphs, physical delivery, production authorization, or the two global strict obligations.

## B03 implementation correction

The first actual intersection run exposed that early fail-closed returns through the shared `_stop` helper contained `pump_on=False` and external interlocks but omitted the simulation output's `automatic_actuation` field. `services/rule4_simulation.py` now sets `automatic_actuation=False` in the public simulation wrapper after every branch result, so the contract is present on both positive and early error/blocked paths. The final B03 tests assert this for all covered branches. No shared production helper, numeric threshold, flow tolerance, database, actuator or persistence semantics were changed.

## Executed selections and exact statuses

Supported runtime: `/home/user/.cache/agrisence-b32/venv/bin/python`, Python 3.12.12; `pip check` clean. The active project, `services/rule4_simulation.py`, and the new test file resolve to the authorized active A1 checkout. The reviewed runner is `scripts/f02_b3_2_runtime/isolated_pytest.py`; the selected tests do not invoke the `build-gl.sh` script whose default tool path is beneath the protected root.

- `package-b-new-tests-focused.txt` / JUnit: **33 passed, 1 warning**, pytest 0, isolation runner 0, tee 0, pipeline 0, enclosing shell 0. New package-B suite collected 33 nodes; mandatory manifest name-count SHA-256 is `031b3674f208d77485a47c4cd372b611d35cc951217c9992b112068f44f54061`.
- `package-b-focused-verified.txt` / JUnit: **486 passed, 1 warning**, pytest 0, isolation runner 0, tee 0, pipeline 0, enclosing shell 0. This includes the selected retained R1, R8–R17 simulation/carrier/numerical evidence plus all new B01–B04 nodes. Warning is the existing Starlette/httpx deprecation.
- The final focused child reported PID 56712 / PPID 56710, UID 1001, supported executable SHA-256 `d49a2c2c8a2a24823eabcfa841963a6a7187de324360ca5c28f5ad2b4ae90a3b`; app DB, store DB and `PRAGMA database_list` all resolve to `/tmp/agrisense-pytest-isolation-x2ejkm_9/app.sqlite3`. The complete captured command, child report and five exit statuses are in the referenced log.
- All eleven B01–B04 strict-audit group definitions matched passing nodes in the verified focused JUnit (`PACKAGE_B_GROUP_CHECK=PASS`). The R6 strict audit now includes the new test module in `EXTRA_PROOF_TESTS`, pins its exact 33-node manifest, and requires the B01–B04 proof groups while preserving prior groups and global blockers. This is manifest/group wiring validation, **not** a claim that the complete strict audit was rerun at this checkpoint.

An initial exploratory collection used a nonexistent R8 node name and exited 4; it collected no tests and is retained separately. The first B03 run found the implementation omission above (481 passed / 4 failed). A later attempt had two Python test-helper `UnboundLocalError`s (484 passed / 2 failed); the helper was corrected. The final two selections above pass. These earlier logs remain diagnostic history and are not represented as passing evidence.

## Protected-state comparison

Before and after targeted Package-B execution, the protected root `/home/user/.cache/agrisence-f02` retained the same root/checkout metadata; checkout tracked diff SHA-256 `5d8f3adc0b04992b5ae9a3bda8a3a9aeeff37cc3853d74560df1ffd8eac348e7`; untracked reproduction-content SHA-256 `c642d28f92d6614be45548c272f1ee5607a2471ea5a6892bf70240403563d4ce`; database size 151,552 and SHA-256 `c03dbcc3fbc276b1081f1f369ff5a91fb805971d1d6b86cd3bc0502478a6c134`; WAL/SHM absent; workbook size 3,889,638 and SHA-256 `d3c24840f4383886da73700fc1a07828a3f176369dfad6b68c59a318fc5019ff`. The workbook was fingerprinted only, not opened for application processing. Protected stash `d5f1d3fe85ab48de5b1d17d57611e0e16a63b39d` remains retained and untouched. Full before/after metadata and evidence are in `package-b-protected-state-integrity.txt`.

The accepted central disposition remains `A1_ENV_002=CLOSED_CURRENT_INVESTIGATION_WITH_DOCUMENTED_HISTORICAL_LIMITATIONS`; path discrepancy confirmed; current DB loss not evidenced; historical DB impact and ownership unknown. Its append-only path erratum is `a1-env-002-central-disposition-erratum.txt`; no historical cause is assigned.

## Checkpoint source and evidence fingerprints

- Tested `services/rule4_simulation.py`: SHA-256 `9fcc48f6a20b3d43d43c15d36baeb6c33e9dcb1d0c067f3739ae9312ec128190`.
- New R18 test module: SHA-256 `adacb7edffb43bee1a20b037e72765d7e2c5c8aba5360ae4c90a4d1dab8ce4e4`.
- Updated strict-audit manifest/groups: SHA-256 `1a3fd53826fb113d7501e0a8e466d69d0d432530aeaa756e8b8edb4bb58f2d66`.
- Verified focused log / JUnit SHA-256: `ac0d5af9b8149799b932a33c246fbc455e2a5df375e52ba8a249ef5b402ea0b1` / `d869f5a495eab7e49e10b7a8973bf5d9ce2a1deaa77f3e3d2406ef7f7d663821`.
- New-test log / JUnit SHA-256: `bcbc8f46d3f9755d3b243e924e7817f783ce05ead77e68f85be8dcfee1f96aa9` / `eda6f363f6f0dd8a761d5eb207393a12aa8a1b137c5c39878cb2fa5c53fdd987`.
- Protected-state evidence SHA-256: `2d622d97d1e68851f58e7efeeb9b3b474b65b5a9c2b88c44758a83bf330f69bf`.

`PACKAGE_B_EXECUTABLE_COMMIT=b15644cea9376593c9cb37d29628ec0b963f3357` is the exact tested implementation checkpoint; it is pushed to `origin/arena/39adb68d-agrisense`. The executable source hash above identifies the bytes run by the focused suites. A following commit changes this evidence file only.

## Next ordered obligations

B01–B04 are now `VERIFIED_NEW` at the bounded scope above. Proceed next to C01, then D01–D05, then G01–G02. Keep both global blockers until their mandatory independent proofs pass. Comprehensive regression remains reserved for the exact final committed S3 executable.
