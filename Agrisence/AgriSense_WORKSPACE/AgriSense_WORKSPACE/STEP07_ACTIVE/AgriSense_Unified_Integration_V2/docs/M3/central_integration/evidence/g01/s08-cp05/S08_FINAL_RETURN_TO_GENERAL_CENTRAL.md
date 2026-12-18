# GC-S08 — final return to General Central

Branch `arena/92fe256e-agrisence`. Non-force. No merge, no deployment, no physical
actuation, no authority activation.

| identity | value |
|---|---|
| entry head | `a6b2ae1ec61c62acfc6dd0bed5026643dd9862b9` |
| tested executable head | `400c968f0849e7a212d52005a7ca692fc9f1c0d1` |
| tested executable tree | `6348f9bdf98d9d2086d3fb9485eba337af1750f2` |
| tested executable parent | `a6b2ae1ec61c62acfc6dd0bed5026643dd9862b9` |
| final published head | fixed by the push readback |

## Section 8 ledger

| identifier | actual result |
|---|---|
| `P1_PRIOR_ACCEPTANCE_PRESERVED` | **TRUE** — no recovery run, no reinstall, no replacement target |
| `C13_IDENTITY_PRESERVED` | **TRUE** — 0 files newer than the C13 closeout in the qualified payload |
| `A06_PRIOR_ACCEPTANCE_PRESERVED` | **TRUE** — binding untouched, collection not rerun (no identity change) |
| `G01_DEVICE_AUTHORITY_IMPLEMENTED` | **TRUE** |
| `G01_EXISTING_F02_F04_AUTHORITY_REUSED` | **TRUE** — F02 registry provisioning + F03 `current_authority` / `revoke_current_authority` |
| `G01_DEVICE_OWNERSHIP_BINDING` | **IMPLEMENTED** — `g01_device_bindings`, Owner-granted, revision-pinned |
| `G01_DEVICE_REVOCATION_ENFORCEMENT` | **IMPLEMENTED** — F03 revocation and supersession both refuse; verified through `admit_owned` |
| `G01_ACTUAL_SOFTWARE_DEVICE_ADMISSION` | **TRUE** — authorized node ingests into its bound scope over real HTTP |
| `G01_UNAUTHORIZED_DEVICE_MUTATION_REFUSAL` | **TRUE** — every refusal leaves the buffer unchanged (9 controls) |
| `G01_AUTHORITY_ALLOCATION_GATE` | **IMPLEMENTED** — refuses non-disposable paths, symlinks, configured databases |
| `G01_NONEMPTY_CROSS_DOMAIN_MIGRATION` | **IMPLEMENTED + HOST_TESTED** — two domains, own version domains, nonempty population |
| `G01_SCHEMA_VERSION_COMPATIBILITY` | **ENFORCED** — app domain and authority domain never write each other's `user_version`; authority v6 |
| `G01_HISTORY_CONSERVATION` | **PASS** — every application row ≥ before, logical state identical across restart |
| `G01_DEVICE_TRUST_CONSERVATION` | **PASS** — binding id and F03 revision unchanged across migration |
| `G01_MIGRATION_ROLLBACK` | **PASS** — both file digests identical after injected failure |
| `G01_MIGRATION_RESTART` | **PASS** — idempotent second migration |
| `G01_INTEGRATED_BACKUP` | **HOST_TESTED** for the application domain (WAL-consistent, manifest-verified, source unchanged) |
| `G01_VERIFIED_ISOLATED_RESTORE` | **HOST_TESTED** — integrity, FK, schema and logical reconciliation verified |
| `G01_RESTORED_AUTHORITY_ACTIVATION_REFUSAL` | **TRUE** — unconditional refusal |
| `A6_ACTUAL_CONNECTION_COVERAGE` | **PARTIAL** — authority, migration and storage opens observed; the integrated restore path of the *authority* domain is not yet routed through the same pipeline |
| `A6_NATIVE_QUALIFICATION` | **FALSE** |
| `A6_INT_01` | `IMPLEMENTED_CANDIDATE` / `HOST_TESTED` / `NOT_NATIVE_QUALIFIED` |
| `A5_R1_Q02` | **not qualified** |
| `G01_FARM_WIDE_SOURCE_SELECTION` | **PASS** — farm-wide grant selects every plot of its farm |
| `G01_PLOT_SPECIFIC_ISOLATION` | **PASS** — a plot grant selects exactly that plot |
| `G01_NESTED_RESOURCE_ISOLATION` | **PARTIAL** — device node → farm/plot nesting is now bound and enforced; crop-session nesting still has no persisted resource to bind |
| `AFFECTED_NATIVE_TEST_POPULATION` | 220 G01 tests on the qualified interpreter; 381 host tests in both orders |
| `AFFECTED_NATIVE_TEST_RESULT` | **220 passed** native; **381 passed** host |
| `S06_AFFECTED_NONPASS_DISPOSITION` | C and E remain open, F unresolved; no aggregate green claim |
| `A6_G01_G17_LEDGER` | A06 MET (unchanged); A6 connection instrumentation conserved; per-requirement ledger otherwise unchanged |
| `R25_G01_DISPOSITION` | device binding closed; storage migration implemented and host-tested; A6_INT_01/A5_R1_Q02 open |
| `R25_G02_RESIDUAL` | **OPEN** — G02 not started |
| `G01_INTEGRATED_QUALIFICATION` | **FALSE** |
| `G01_CANDIDATE_READY_FOR_CENTRAL_REVIEW` | **TRUE** |
| `G01_ACCEPTED` | **FALSE_PENDING_CENTRAL_REVIEW** |
| `G01_AUTHORITY_ACTIVATED` | **FALSE** |
| `PHYSICAL_ENABLEMENT` | **FALSE** |
| `GATE_SW_ACCEPTED` / `GATE_FULL_ACCEPTED` | **FALSE** |

## Remaining open items (precise)

1. **Authority-domain backup/restore through the integrated pipeline.** The accepted
   backup primitive admits only a source directly under the OS temp root; the
   authority file lives in the allocation. Resolution requires either extending that
   admission (a P5-adjacent decision) or registering the authority domain with the
   same manifest/verification path — a Central decision, not a code shortcut.
2. **A6_INT_01 / A5_R1_Q02 native qualification** at the integrated boundary.
3. **Nonpass classes C, E, F** in the affected historical suites.
4. **Crop-session nesting** — no persisted crop-session resource exists on these
   routes yet; binding one would mean introducing a resource, which is a product
   decision.
