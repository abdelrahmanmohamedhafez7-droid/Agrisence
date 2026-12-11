# SECTION 10 — EP-01-R1 finite closure

`EP01_R1_F04_ENTRY_FINITE_CLOSURE` · issuer NEW CENTRAL ENGINEERING · recipient EXISTING CENTRAL
ARENA EXECUTOR · repository `abdelrahmanmohamedhafez7-droid/Agrisence`

## Disposition

**`CENTRAL_A7_ADOPTION_AND_F04_ENTRY_READY`**

Every mandatory entry predicate passes on the tested candidate. The one failed test Central
correctly refused to accept as closure is now **fixed in the candidate**, not in a scratch copy:
225 collected / 225 passed / 0 failed / 0 errors / 0 skipped / 0 xfailed, with the historical node
set conserved exactly (`225 == 225`, 0 missing, 0 added).

## The correction, in one paragraph

`_init_window` derived its initialization instant from `_vent_clock()`, which is the wall clock,
while the control dispatches at the frozen `NOW = 2026-12-06T00:00:00Z`. The persisted
`last_transition_at` was therefore in the future of the reference instant and
`services/vent_controller.py:465` correctly refused — so Window A could not dispatch. The control
passed historically only because that run happened on 2026-12-05. The fix initializes at
`_domain_time() − 10 min`: the same frozen instant the dispatch uses, with the same 10-minute lead
the fixture has always had. The lead is not cosmetic — `min_closed_dwell_s = 300 s` requires it, and
`init = NOW` is measurably refused. A keyword-only `now=` parameter was added; **all 7 call sites
are unchanged.**

**One file. Test-only. 12 insertions, 2 deletions.**

## Two EP-01 claims corrected in R1

Central was right to doubt both.

**(1) A7 mechanical impossibility — WRONG in EP-01.** EP-01 claimed A7 "cannot be merged or
cherry-picked" because its tree showed F02-C/F03 files as deleted. That was a tree-comparison
artifact. Merge-base-aware analysis (`mb = d57dfd05`, 359 commits, 2621 paths) shows **0 conflicts,
0 deletions, 2621 purely additive paths**, and a direct `git merge-tree` simulation produces a clean
tree `f41ad2f5` that preserves **all six** protected blobs byte-for-byte. A whole-branch merge would
be mechanically clean — and is **PROHIBITED by Central and was not performed**. The correct
statement is *tree difference ≠ mechanical impossibility*; selective cherry-pick is not ruled out by
mechanism, only by policy.

**(2) Runtime "drift" — a false alarm I raised, now retracted.** A mid-run freeze comparison showed
122 vs 123 entries. The cause was the verb: the canonical record uses `pip freeze --all` (which
includes `pip==25.0.1`), a plain `pip freeze` omits it. With `--all` the freeze is **123 entries,
byte-identical, sha256 `75d305cf…`**. No drift occurred.

## Environment — reused, not rebuilt

Nothing survived at entry; the runtime was rebuilt once in EP-01 and is **reused unchanged** in R1.
Re-verified this session: CPython 3.12.12, SQLite 3.50.4, OpenSSL 3.0.20, zlib 1.3.1, PTH
`2638ce9e…5f5d224`, freeze `75d305cf…`, `pip check` clean, native libs resolved inside the runtime.

The relocation arrangement is documented in `04_runtime/RUNTIME_AND_LINK_ARRANGEMENT.md`: real root
`/home/user/agrisence-a3/runtime`, baked `RUNPATH` satisfied by the compatibility link
`/home/user/central-f04-entry/a3-runtime`, and — importantly — **the link cannot bypass the
launcher's predicates**, because `a3_launch.py` resolves the real path and refuses `S_ISLNK`,
non-canonical `realpath`, or a different uid. Every R1 run recorded `verdict: SUPPRESSED_OK` and
`post_state: PASS`.

## Arithmetic (additive; historical values never restated)

| population | value | status |
|---|---|---|
| F03 corrected population | 225 = 225 passed, 0 failed, 0 errors, 0 skipped, 0 xfailed | **new run, tested candidate, qualified runtime** |
| historical F03 population | 225 = 224 passed + 1 named env skip | historical, preserved, **not relabelled** |
| node conservation | 225 == 225, 0 missing, 0 added | node-identity comparison |
| F02 dependency | 785/785 | carried, with non-impact proof |
| targeted mutants | 6/6 killed | **re-executed on the corrected candidate** |
| artifact inventory | 17/17 byte-identical | **re-verified at this commit** |
| connected file | 100 passed | new run |
| previously failing control | 1 passed | new run |

## What R1 did not do

No F04 implementation. No A7 merge, cherry-pick, import or re-run. No production source change. No
schema change. No migration. No cross-branch operation. No force-push. No physical actuation. No
owner database read or created. No credential, secret or consumed authorization published.

## Two pre-existing observations, reported not acted upon

1. **The vent control authorizes movement at every hour tested** (00/03/06/12/18/21/23) although
   `daypart()` correctly returns `night` outside 06–18 and the night target is `[16, 22] °C`.
   Reproduces on the **pristine HEAD tree**, so it is pre-existing. Material to F04: a transport
   delivering a night-time open command would be delivering an unsanctioned command.
2. **`_vent_clock`'s docstring cites `test_B_nighttime_ventilation_is_not_forced_open`, which does
   not exist anywhere** (0 definitions). The docstring claims coverage the suite does not have.

Both are recorded in `13_obligations/` and neither was altered.

## Recommendation

**F04 bounded implementation may begin** against the frozen F01/F02/F03 surfaces under the allowlist
in `12_f04_proposals/`, with transport abstracted so broker work is separable. Before any F04 merge:
G1–G10 must exist with each mutant killed; the F04 schema bump must ship with a refusal test; the
harness must assert profile resolution at startup.

F04 must still **not** create branches or merge A7, must not add a schema migration, and must not
claim broker-authenticated end-to-end delivery until the principal-forwarding path is proven.

## Obligations that remain open (none is an entry predicate)

O1 Central acceptance of A5_R1_Q02 · O2 B23-specific negative cause · O3 A7 transport acceptance ·
O4 G1–G10 · O5 F04 schema bump · O6 harness startup assertion · O7 night-time observation ·
O8 missing test reference · O9 transport adapter + broker work. Detail in `13_obligations/`.

## Artifact index

| path | what it shows |
|---|---|
| `01_ep01_packet/` | original EP-01 Section 10 packet, control matrix, launch contract, env preflight |
| `02_failure_and_diagnosis/` | original failure JUnit/log, defect report, all discriminators, date-independence proof |
| `03_correction_and_candidate/` | exact diff, pre/post file blobs, candidate identity |
| `04_runtime/` | qualification, freeze, PTH, build-log identity + redaction record, relocation/link arrangement |
| `05_a06/` | both A06 attempts, including the correctly-refused first one |
| `06_f02_regression/` | 785-node JUnit/log + carried-forward impact analysis |
| `07_mutation/` | mutation sweep + R1/R5 durable post-state |
| `08_corrected_f03/` | corrected 225-node JUnit/log, connected file, node conservation, attempt-1 path error |
| `09_a7_reuse/` | immutable reuse map + the **corrected** merge-base analysis |
| `10_authority_map/` | F02/F03 authority map, cwd-dependent `load_json`, schema identities |
| `11_a5_a6_reuse/` | A5/A6 predicates, mechanisms, remaining causal predicates |
| `12_f04_proposals/` | allowlist, causal test population G1–G10, safe parallel packages |
| `13_obligations/` | open obligations and the two pre-existing observations |
| `14_refs/` | entry/exit identity and complete remote reference inventories |
| `EVIDENCE_INVENTORY.md` | independently computed repository-relative inventory with sizes and SHA-256 |

## Exit identity

```
ENTRY_HEAD      a3d19838a21d3171170545d561fcf727a41a894f
ENTRY_TREE      2b6bf1563c80b6a903e3032d729acbf7ef87dbe2
TESTED_CANDIDATE_HEAD  f34039cf440984422371b6031c602dc4bcd9b1a5
TESTED_CANDIDATE_TREE  e43301876bf708d14a6bff29f6c8e33289e66e42
publication target     refs/heads/arena/b7904c38-agrisense   (fast-forward, never force)
```

Final head and remote readback are recorded in `14_refs/PUBLICATION_READBACK.txt` after the push.
