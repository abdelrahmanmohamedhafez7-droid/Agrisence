# A3 — Coordination Packet (A3-CP01-R1)

```
LANE=A3
CHECKPOINT=A3_CP01_R1_INDEPENDENT_REVIEW
BASE_SHA=d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d
BRANCH=arena/eb780cb6-agrisence
R1_STARTING_HEAD=3db532f0a6c49523e546a5016076e1872f578343
PRESERVATION_COMMIT=e3cdee0ce6011ed8a70f1f8565c74afe01fa63df
EXECUTABLE_CANDIDATE=163fd0646a90e9ed538203b2a11e698618762a19
TESTED_EXECUTABLE=30eba22772b9aa792f28ad3cd7b0ce26421bdf1c
TESTED_TREE=05b72003fc63fc1192e1291ba224440e0fd739e9
REMOTE_EVIDENCE_HEAD=b46b3add270ff5a506b85d347a7490325dd2c431 (evidence set)
EVIDENCE_TREE=9e46bf5ca823e28efcc39dd85b506b67cfa75767
REMOTE_VERIFICATION_COMMIT=f7d4db69cdc6bfd73152c4cc3bf166f3979f0c18 (adds the verification record + regenerated manifest)
HEAD_AT_PACKET_WRITE=pending: the commit that publishes this packet (reported in the R1 completion message; it is the remote tip of arena/eb780cb6-agrisence)
WORKTREE_STATUS=clean (no uncommitted or ignored-but-unpublished file under docs/M3/parallel/A3 or parallel_a3/)
AHEAD_BEHIND=AHEAD_OF_BASELINE=13 / BEHIND_BASELINE=0 (measured at the commit that contains this file)
CHANGED_PATHS=27 files in the evidence set (enumerated below) + this packet; all A3-owned
A3_F01=RESOLVED (5/5 digest-verified recoveries force-added by name; 17 further originals published; historical manifest preserved verbatim)
A3_F02=RESOLVED (post-state is a schema with predicates; 8 new causal controls, each yields exit 5 where a failure is required)
A3_F03=RESOLVED (startup-suppressed launcher -E -s -S -B for every application-capable process; .pth approved by pinned bytes; backend root added only after the gate; 13 prevention/causality controls)
A3_F04=RESOLVED (literal-component validation before resolution; unsafe destinations rejected and never repaired; 10 controls)
A3_F05=RESOLVED (historical tree corrected to f8cce4e5...; true snapshot identities recorded; corrected executable committed and bound before verification)
HISTORICAL_EVIDENCE_AVAILABILITY=COMPLETE (all 5 previously unpublished originals recovered byte-identical; further pre-fix runs preserved)
HISTORICAL_MANIFEST_PRESERVED=YES (evidence-manifest.cp01-historical.sha256, 31 entries, sha256 6dc018e0...)
REMOTE_MANIFEST_ENTRIES=69
REMOTE_MANIFEST_COMPLETENESS=COMPLETE (0 missing, 0 tree files unlisted)
REMOTE_MANIFEST_BYTE_VERIFICATION=ALL_MATCH (69/69 recomputed from the remote object store)
RUNTIME_REUSED=YES
RUNTIME_REBUILT=NO
RUNTIME_PREFLIGHT=LOCAL_RUNTIME_PREFLIGHT=PASS
PACKAGE_FREEZE=PASS (123 entries, 75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597, byte-identical)
PIP_CHECK=PASS (exit 0)
Q1_CAUSAL_CONTROLS=PASS (Q1-R1-01 gate false, 02 missing startup, 03 nonempty tripwire, 04 failed safety, 04b absent launch, 04c unproven .pth, 04d active user site, 05 child failure preserved, 06 positive)
Q2_CAUSAL_PREVENTION=PASS (sitecustomize, executable .pth, usercustomize, PYTHONSTARTUP, PYTHONPATH app-root shadowing, modified real-venv .pth — mutation prevented, executability proven separately, .pth restored byte-identically)
Q3_PATH_CONTROLS=PASS (symlinked A3_ROOT, symlinked parent-root, '//', '..', relative, 0777 TMPDIR, root-owned TMPDIR, missing leaf, live TMPDIR, token dir)
TOTAL_A3_CONTROLS=71/71 PASS (was 39)
BACKEND_STARTUP_AND_RESTART=PASS (start 1.02 s, 48 OpenAPI paths, 6x200 readings, evaluate 200, restart same_file_identity=true, 13 tables, persistence true)
REAL_REGISTERED_MODEL_INFERENCE=PASS (14/14 artifact digests; tomato 79.342809/23.6/CatBoost 23.632693; cucumber 19.917275/83.916804; Leaf_Mold 0.464331; Powdery_Mildew 0.2145; Rule5 inconclusive guidance_only_no_actuation=true; 3/3 import orders exit 0)
GENERATOR_CHECK=PASS (--check regenerates config/f02_b3_2_feature_contracts.json byte-identically, exit 0, through the guarded boundary)
FULL_REGRESSION=PASS (6196 passed, 1 skipped, 1 warning in 184.87 s)
JUNIT_TESTCASES=6197
JUNIT_FAILURES=0
JUNIT_ERRORS=0
JUNIT_SKIPPED=1
CHILD_EXIT=0
POST_STATE=PASS (mandatory_safety: gate=PASS, tripwire=EMPTY, startup=PASS, launch=SUPPRESSED_OK)
OVERALL_EXIT=0
PROTECTED_INTEGRITY=PASS (before/after identical at the same executable: 26/26 artifacts, 6/6 components, V3/V4, freeze, shared scripts, default DB + sidecars absent, tracked_file_count=2198)
PATH_OWNERSHIP=PASS (only docs/M3/parallel/A3/** and scripts/f02_b3_2_runtime/parallel_a3/**; .gitignore unmodified)
ENVIRONMENT_PROVENANCE_LIMITATIONS=carried (no guest-visible image digest or hardware attestation; same Debian-12 family; CPU only)
SHARED_CHANGE_REQUESTS=NONE RAISED (two observations remain recorded in shared-change-requests.md)
REMAINING_MATERIAL_BLOCKERS=None for A3 scope; limitations listed in the candidate report section 9
READY_FOR_INDEPENDENT_REVIEW=YES
FINAL_COMBINED_RELEASE_RETEST=PENDING
A3_FINAL_ACCEPTANCE=PENDING (A3 does not self-approve)
RT02=NOT CLOSED BY A3
M3_B_RUNTIME_EXCEPTION_001=NOT CLOSED BY A3
R12_STRICT_COMPLETION_AUDIT=UNTOUCHED (historically attributed; A3 does not own S3 closure)
```

## Changed paths (all A3-owned; no existing file outside the A3 trees was modified)

```
docs/M3/parallel/A3/evidence/logs/{controls-final,full-regression-final,inference-final,serve-final}.log   (+runtime-build-conclusion.txt)   [F01, force-added]
docs/M3/parallel/A3/evidence/historical/**                     17 preserved originals + 4 driver scripts  [F01]
docs/M3/parallel/A3/evidence/historical-preservation-inventory.md                                        [F01]
docs/M3/parallel/A3/evidence-manifest.cp01-historical.sha256                                            [F01]
docs/M3/parallel/A3/evidence/r1/**                             R1 logs, JUnit, JSON records, integrity, commands
docs/M3/parallel/A3/evidence-manifest.sha256                   regenerated live manifest
docs/M3/parallel/A3/r1-findings-resolution.md                  new
docs/M3/parallel/A3/{CLEAN_RUNTIME_CANDIDATE_REPORT,regression-summary,database-isolation-evidence,
                     runtime-provenance,clean-install-runbook,path-ownership-manifest,coordination-packet}.md|txt  updated
scripts/f02_b3_2_runtime/parallel_a3/a3_launch.py              new  [F03]
scripts/f02_b3_2_runtime/parallel_a3/a3_pth_baseline.json      new  [F03]
scripts/f02_b3_2_runtime/parallel_a3/a3_controls_r1.py         new  [F02/F03/F04 controls]
scripts/f02_b3_2_runtime/parallel_a3/a3_probe.py               new  [controls]
scripts/f02_b3_2_runtime/parallel_a3/a3_f04_probe.py           new  [controls]
scripts/f02_b3_2_runtime/parallel_a3/{a3_run,a3_db_guard,a3_bootstrap,a3_pytest_plugin,
                                      a3_controls,a3_infer,a3_serve}.py   modified [F02/F03/F04]
```

## Commits since the R1 starting head

| Commit | Content |
|---|---|
| `e3cdee0` | F01 preservation-only: five recoveries + 17 originals + historical manifest |
| `163fd06` | F02/F03/F04 executable candidate (schema, launcher, literal paths, 71 controls) |
| `30eba22` | F02 launcher publishes the post-state for plain scripts — **the tested executable** |
| *(evidence commit)* | R1 documentation and evidence (`evidence/r1/**`, regenerated manifest) |

## Evidence map

| Claim | Artifact |
|---|---|
| F01 recoveries and dispositions | `evidence/historical-preservation-inventory.md` |
| F02/F03/F04 causal controls | `evidence/r1/control-suite-r1.json`, `evidence/r1/logs/r1-final-sequence.log`, `evidence/r1/historical/controls-r1-run*.log` |
| Full regression | `evidence/r1/logs/r1-final-sequence.log`, `evidence/r1/junit-r1-final.xml`, `evidence/r1/wrapper-final-full-regression-r1-final.json` |
| Backend | `evidence/r1/backend-startups-r1.json`, `evidence/r1/wrapper-final-backend-startup-r1.json` |
| Inference | `evidence/r1/inference-r1.json`, `evidence/r1/wrapper-final-real-inference-r1.json` |
| Generator | `evidence/r1/wrapper-final-generator-check.json` (child exit 0, no diff) |
| Integrity before/after | `evidence/r1/integrity-r1-before.txt`, `evidence/r1/integrity-r1-after.txt` |
| Literal commands and exits | `evidence/r1/execution-commands.txt` |
| Findings mapping | `r1-findings-resolution.md` |

## Preservation honest notes

1. The first two R1 generator attempts (post-state missing → exit 5; wrong relative target
   path → `SCRIPT_NOT_FOUND` exit 3) were written to the same log file that the successful
   rerun then overwrote. Their outcomes are recorded here and in
   `r1-findings-resolution.md` §F05 from the actual run output; the raw bytes of those two
   attempts no longer exist and are **not** reconstructed.
2. `evidence/r1/historical/` preserves the four intermediate R1 control runs verbatim
   (run1 = 2 failed, run2/run3 = 40/40 with the R1 results silently dropped by a module
   double-import, run4 = 71/71) and the inference smoke run whose import-order probes were
   refused by the gate before each probe got its own assignment.
3. The R1 wrapper's `-E` flag makes `PYTHONHASHSEED` inert, so R1 ran with hash
   randomization active (CP01 used seed 0). Recorded in the launch state as
   `pythonhashseed_honoured: false`; no effect on the result.

## Remote verification (actual)

Method: `git fetch --no-tags origin arena/eb780cb6-agrisence`, then
`git ls-tree -r --name-only <remote> -- <A3>` and
`git cat-file blob <remote>:<path> | sha256sum` for **every** manifested path, compared
against `evidence-manifest.sha256`. Never a local `sha256sum -c` alone.

| Check | Result |
|---|---|
| Manifest entries | **69** |
| Entries present in the remote tree and byte-matching | **69 / 69** |
| Entries missing remotely | **0** |
| Digest mismatches | **0** |
| Files under `docs/M3/parallel/A3` in the remote tree | 70 (69 manifested + the manifest itself) |
| Tree files absent from the manifest | **0** |
| Verdict | **COMPLETENESS=COMPLETE, BYTE_VERIFICATION=ALL_MATCH** |
| Historical CP01 manifest (remote) | `6dc018e0dc81f14f8f0a3674b22816be8d71f0759fc39ca23f40699ad652ede4`, 31 entries, unchanged |
| The five F01 members (remote) | present: 8337 / 11356 / 4055 / 2913 / 3740 bytes, digests `cef03684…`, `2b86e831…`, `3f3c0f3f…`, `452d7b0d…`, `441084ac…` |

Full record: `evidence/r1/A3_CP01_R1_REMOTE_VERIFICATION.txt`.
