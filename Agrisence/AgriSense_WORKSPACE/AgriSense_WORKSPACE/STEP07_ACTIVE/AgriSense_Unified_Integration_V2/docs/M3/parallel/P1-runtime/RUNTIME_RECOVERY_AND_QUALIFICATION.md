# P1-04 / P1-05 runtime recovery, qualification, and deployment handoff

**P1-05-CP09 Closure (`arena/f4ef7b58-agrisence`, entry `ce4864d0b7b10a98d0245ec24b17d6194c6a4716`, parent `2df3a056fa09b2c91a0ad437ab1b492c401cecc9`):**
- Bounded Corrections A–F are complete in [`DEPLOYMENT_PREPARATION.md`](DEPLOYMENT_PREPARATION.md), [`P1_FINAL_HANDOFF.md`](P1_FINAL_HANDOFF.md), [`CENTRAL_REVIEW_PACKET.md`](CENTRAL_REVIEW_PACKET.md), and `evidence/CP09/*` (`P1_FINAL_CANDIDATE_READY_FOR_INDEPENDENT_ACCEPTANCE`).
- `P1-04` prospective acceptance (`P1_REFERENCE_ADJUDICATION_01`, `r7-20261214T044845Z` on `f2b79f4580686f2c9b71614b335bb06bd35d9e1f`) is preserved with `historical_authorization_retroactively_asserted=false`; external `/home/user/p1-r7-*` dirs did not survive sandbox rehydration; `RT02`, `A6_INT_01`, `F04`/`F05`, final integrated regression, `G01`/`G02`, production deploy authorization, agronomic verification, and hardware commissioning remain General Central / owner obligations.

**P1-05-CP08 Update (`arena/f4ef7b58-agrisence`, entry `2df3a056fa09b2c91a0ad437ab1b492c401cecc9`, tree `bd05202e525c580214cfe69fa6e879ed2ae876c5`):**
- `P1_REFERENCE_ADJUDICATION_01` accepted `P1-04` prospectively (`REFERENCE_ADJUDICATION=ACCEPTED`, `P1_04_FINAL_DISPOSITION=ACCEPTED`) based on `r7-20261214T044845Z` (`R7-A`..`R7-F`, pinned subject `f2b79f4580686f2c9b71614b335bb06bd35d9e1f`, `C01`–`C13` PASS, `R7-F` `REUSE`, `C13` fingerprint `7bf42743bab50d3e659bf7bd063dee952b4765ad58171f583291763e54453cfb`, `1,052` exported files in `evidence/R7-CAMPAIGN/r7-20261214T044845Z/R7-F/`). Historical promotion actor, historical promotion authorization, and historical owner approval remain `UNESTABLISHED` (`HISTORICAL_AUTHORIZATION_RETROACTIVELY_ASSERTED=false`).
- External `/home/user/p1-r7-*` runtime/broker/evidence/exec directories did not survive sandbox rehydration. For exact deployment preparation, guarded server startup, persistence boundaries, and rollback steps, see [`DEPLOYMENT_PREPARATION.md`](DEPLOYMENT_PREPARATION.md), [`P1_FINAL_HANDOFF.md`](P1_FINAL_HANDOFF.md), and [`CENTRAL_REVIEW_PACKET.md`](CENTRAL_REVIEW_PACKET.md).
- `REPEAT_COLD_RECOVERY_AUTHORIZED=FALSE` and `PRODUCTION_DEPLOYMENT_AUTHORIZED=FALSE` in `P1-05-CP08`; `RT02` (clean-host/cross-host), Windows, consuming-allocation cold qualification, `G01`/`G02`, `F04`/`F05`, `A6_INT_01`, and independent P1-05 final acceptance remain open.

---

# P1-04 runtime recovery and qualification

Repository: `abdelrahmanmohamedhafez7-droid/Agrisence`. Entry: `2af1351f6b2c531c3d72e5ab03acec81e13722e6`, tree `d365c203fef1b0eeb566b1a323290c41d9dc28dc`, parent `97fb1fc032cedd9f61a6fdaa930bf86de45d74a7`. Independent P1 Central technically accepted the bounded CP05-R1 transport/startup results. This checkpoint does not establish complete cold recovery or clean-host transfer.

## CP06-R6 finalization status — evidence absent; no execution authorized

The published source-preservation head is `249cd4a698a706a62ee83fa8f823cf4054ac2a93` (tree `664edad2cd35e9156dcdb6cf864114bb3438e4d6`, parent `bf8be024da552d4455674273b5379ebc194d198a`). The reported R6 recovery execution subject remains `bf8be024da552d4455674273b5379ebc194d198a`; do not rebind the historical runtime to this newer head.

Prior interactive output reported a successful same-target `resume --cold`, C01–C13 PASS, a successful idempotent second resume, and fingerprint `ef8ab5fca50f0a814f9b421965b49d055d610038ca5a1afeb2005b3254b7f0ec`. At finalization the R6 evidence root, stage receipts, C11 failure, and controller logs were absent. No surviving target.json identified target-bound R6 runtime/broker paths; previously noted CP06-R4 paths were absent and not rebound. The report is therefore narrative-only here; no raw R6 result or fingerprint was independently verified. The C11 CONNACK race is not an established root cause. See `evidence/CP06-R6/` for the absence audit and provenance reconciliation.

The published cold driver was inspected: it replaced existing stage and attempt receipts without first archiving their exact bytes. The current source-level correction now archives exact receipt bytes, SHA-256, byte count, and `target.json` binding before replacement; incomplete or changed-binding archives block future use. Eight focused synthetic controls passed. This correction does not restore missing historical R6 C08/C10 receipts and does not establish runtime qualification for the corrected source.

**No recovery, resume, native rebuild, package installation, broker build, model inference, or target mutation is authorized by this finalization checkpoint.** The commands below are generic interface documentation, not authorization to invoke them. P1-04 acceptance is not claimed; P1-05 is not started. A6, RT02, final integration, and consuming-allocation obligations remain with General Central.

Run from the active backend in a clean checkout containing these files. Use x86-64 Linux, Python 3.11+ for the orchestrator, Bash, Git, coreutils, GNU compiler/make, binutils, curl, tar, Perl and util-linux (`unshare`, `mount`). Warm qualification needs a working private user/mount namespace to direct the unchanged preflight's one output file to scratch. See the transfer contract for ABI and capacity.

```bash
S=scripts/parallel/p1-runtime
D=docs/M3/parallel/P1-runtime
R=/absolute/qualified-runtime
Q=/absolute/private-broker
python3 -B "$S/recover_runtime.py" inventory "$R"
python3 -B "$S/recover_runtime.py" verify-inputs "$R"
python3 -B "$S/recover_runtime.py" plan "$R" --broker "$Q"
O=$(mktemp -d /tmp/p1-qualification.XXXXXXXX)
python3 -B "$S/recover_runtime.py" recover "$R" --broker "$Q" --evidence "$O/recover"
python3 -B "$S/recover_runtime.py" resume "$R" --broker "$Q" --evidence "$O/resume"
# qualify has the same qualification semantics as warm recover/resume.
```

Exit `0` means the selected operation passed, `10` means verified **partial** separate-root progress, `20` means blocked or failed (with first failure retained). Invalid CLI arguments exit `2`. Warm operations rehash inputs, compare exact freeze/PTH/tools and broker identities, and run functional native, import and preflight probes; they do not install or rebuild. They are intended for the accepted binary layout, not proof that an independently reconstructed runtime matches byte-for-byte. Warm recover and resume passed in this allocation. The private mount namespace redirected preflight output without replacing the working file; GL probes compiled in disposable scratch.

To establish an independent subset from a verified input prefix:

```bash
T=$(mktemp -d /tmp/p1-recovery.XXXXXXXX)
python3 -B "$S/recover_runtime.py" recover "$T" --seed-from "$R" --zlib-subset
python3 -B "$S/recover_runtime.py" resume "$T" --seed-from "$R" --zlib-subset
```

Both commands should return **10**, not 0. The actual subset contains independently copied, rehashed source archives and a built zlib 1.3.1, proven by a dynamically linked compression probe. A real controlled failure (`--fail-build` on a fresh target) produced exit 20, preserved the `false` exit 1, removed the stage scratch and did not publish the component. Resume rebuilt zlib and then reused it after functional verification. If killed uncatchably, inspect orphan stage directories and retain them for diagnosis; do not mark them complete or reuse unverified outputs. Never overwrite an existing working prefix. Use another independent target if partial outputs cannot be authenticated. The separate-root CLI stops after this subset; it does not automate the remaining cold stages.

## Model smoke

The four representative cases use the immutable tests and real artifact bytes. Cases 5–10 cover the real GRU path, missing cucumber/GRU artifacts, wrong reading count, unsupported crop, and real advisory disease routing. Use a separate process and private scratch for each case. This command assumes a qualified interpreter, no install/download, and checked artifact hashes from `evidence/CP06-E/artifacts.json`:

```bash
for n in $(seq 1 10); do
  T=$(mktemp -d /tmp/p1-model.XXXXXXXX)
  env -i PATH=/usr/bin:/bin HOME="$T" TMPDIR="$T" XDG_CACHE_HOME="$T" \
     XDG_CONFIG_HOME="$T" TORCH_HOME="$T" KERAS_HOME="$T" YOLO_CONFIG_DIR="$T" \
     AGRISENSE_DB_PATH="$T/smoke.sqlite3" LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64" \
     YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
     TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2 \
     PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 timeout -k 5 100 "$R/venv/bin/python" -IB "$S/model_smoke.py" "$n"
  rc=$?; rm -rf -- "$T"; [ "$rc" -eq 0 ] || break
done
```

The probe denies Python socket operations and subprocess creation; it does not claim a general native-code sandbox. No production services or device interfaces were used. The positive paths call prediction code in-process, and advisory endpoint requests use the in-process test client. Outputs, fixture node IDs, timings, peak RSS, version records and digests are in `evidence/CP06-E/results.json`. Climate temperature is °C and RH is percent; disease adapter confidence is normalized to [0,1]. Tomato climate v1.2.3 uses real GRU for RH and real CatBoost for diagnostic temperature; deployed temperature intentionally uses persistence. Cucumber uses the native v1 ensemble (manifest schema 2.0.0), with current plus predicted delta. The disease cases used a synthetic solid-color image; no accuracy or treatment-effect claim follows. No separate integrated physical-actuation campaign ran.

## CP06-R1 cold mode

The bounded `--seed-from` path above is unchanged. `recover_runtime.py recover|resume <prefix> --cold --broker <prefix> --evidence <prefix> --entry <published SHA>` now selects the full cold driver. For preparation, stages, exact syntax, interruption rules and measured implementation limits, use [COLD_RECOVERY_EXECUTION_PACKET.md](COLD_RECOVERY_EXECUTION_PACKET.md). `qualify_packages.py --new-runtime` is reserved for independent semantic and target-relative linkage qualification; warm qualification retains historical preservation checks. At the CP06-R1 documentation checkpoint, cold execution had not passed end to end; the later R6 execution is described only by prior interactive output and is not independently verifiable from the absent raw evidence.


## CP06-R2 independent-allocation result

The actual cold entrypoint was invoked against fresh private targets on `arena/fc6ee1ee-agrisence`, pinned to published entry `8b8c345557965899daeaeec0193658f95b5cd51a`. C01-C03 passed after recovering the missing shallow-history parent; all 11 exact locked native archives were acquired and rehashed. C04 installed six exact-version, hash-enforced build-tool wheel candidates but failed its byte-exact live build-tools freeze gate because direct-URL installation produces PEP 610 freeze lines rather than the accepted canonical `name==version` lines. The expected freeze digest remains unchanged.

No new CPython, scientific package set, native qualification, broker, transport/startup, model inference, complementary controls, final preservation, or full resume was executed. The independent runtime is **not qualified**, full cold recovery is **not tested**, and P1-04 is **not technically candidate-ready**. Preserve `evidence/CP06-R2/` and the external partial targets; the documented correction was only a proposal at that historical checkpoint.

## CP06-R3 reconstructed correction — focused result, not full recovery

The missing earlier R3 worktree/report/proof artifacts were not recovered. The implementation was reconstructed from authenticated published CP06-R2 entry `e3ddb2309ec0b800d4b8e178d147ffa59cdaf11d` (tree `8fa5a76b25e03e5fd5ab449aa662b7ca8c852a6b`) and committed as implementation checkpoint `fa7771fef658d560808b52c7a8e9b2bfcfe18571`, its direct child.

The actual focused proof exercised the shared C04 named-wheel helper in a disposable CPython 3.11.2 venv, not `Cold.run()` or a full cold-driver stage. Six locked candidates passed approved-origin/redirect, filename, exact distribution/version, compatible tag, exact size and SHA-256 checks; installation used a private verified wheelhouse, exact named pins plus hashes, and the isolated/no-index/no-deps pip policy. Raw `pip freeze --all` was retained byte-for-byte (96 bytes, six entries), matched the immutable canonical freeze digest `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2`, and actual `pip check` passed. Tool versions and paths, host/venv interpreter identities, resource observations and wheel receipts are in `evidence/CP06-R3/`.

A separate one-wheel named-pin positive control produced the raw `meson==1.9.2` freeze line without `direct_url.json`. A separate disposable direct-URL negative control reproduced the PEP 610 `meson @ URL#sha256=...` freeze representation. The earlier reported one-wheel PEP 610 control remains historical; its old artifact was not recovered, and neither one-wheel control is counted as the six-wheel positive. The historical CP06-R2 direct-URL freeze failure remains preserved under `evidence/CP06-R2/`.

Validation counts: 34/34 synthetic wheel-helper controls; 22/22 preserved cold protocol controls; 4/4 mocked C08/C10 implementation-path checks. C08 candidate parsing covered 122 locked external candidates only; no scientific wheel was downloaded. C08/C10 were not executed, no broker was built, and Paho was not installed. C01, the full C04 cold stage, C05-C13, new-runtime qualification and full recovery remain untested. P1-04 remains not candidate-ready or accepted; no remote write, merge, deployment, physical actuation or P1-05 work occurred. Review `evidence/CP06-R3/post-proof-validation.json` and the per-proof receipts before any separately authorized fresh full cold attempt.

## CP06-R5 — focused LightGBM tag-exception installation and application regression

Published CP06-R4 `3ce20934f233f597e012716e7cbadc412b8ae3c3` remains the R5 source baseline. R4's full cold attempt stopped at C08 after 37/122 wheels on a mismatch between the locked LightGBM 4.6.0 filename tags and internal WHEEL tags; R5 preserved the R4 attempt and did not rerun cold recovery.

The local R5 correction is deliberately exact-artifact-only. The lock-derived LightGBM archive and its raw WHEEL metadata identity are bound to the receipt; both filename and WHEEL tag sets still require independent target support. Synthetic/helper/path controls passed (35/35 wheel helper, 10/10 LightGBM exception, 22/22 cold protocol, 10/10 recovery, 4/4 mocked wheel path). A real disposable CPython 3.12.12 venv installed the locked NumPy/SciPy/LightGBM named wheels, passed `pip check`, imported the native LightGBM library, and loaded both real cucumber LightGBM models with finite predictions. The existing cucumber prediction test file passed 5/5 in the focused locked dependency subset.

The disposable venv was separate from the retained R4 partial venv, although it used the preserved R4 CPython 3.12.12 interpreter binary as its base. The R4 partial runtime and lock/canonical freeze were not modified. Focused raw freezes are subsets, not canonical full-lock evidence. The reconstructed WHEEL file is documentary: it was reconstituted from the preserved R4 JSON field and its 106-byte digest verified; the original separate file was not recovered.

This does not qualify the new runtime or complete C08. Full C01-C13, the 123-package environment and canonical freeze, the 122-candidate C08 sequence, broker/Paho, transport/startup, final model campaign and clean-host/cross-host transfer remain untested. P1-04 remains not technically candidate-ready or accepted. Review `evidence/CP06-R5/README.md` and its evidence manifest; any full cold attempt requires separate authorization, a reviewed publication and fresh disjoint private roots. Do not reuse the R4 partial roots or begin P1-05.
