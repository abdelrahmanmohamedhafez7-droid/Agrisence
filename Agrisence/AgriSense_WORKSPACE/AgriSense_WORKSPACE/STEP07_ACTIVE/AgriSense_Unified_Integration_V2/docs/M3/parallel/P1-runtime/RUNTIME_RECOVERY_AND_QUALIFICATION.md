# P1-04 runtime recovery and qualification

Repository: `abdelrahmanmohamedhafez7-droid/Agrisence`. Entry: `2af1351f6b2c531c3d72e5ab03acec81e13722e6`, tree `d365c203fef1b0eeb566b1a323290c41d9dc28dc`, parent `97fb1fc032cedd9f61a6fdaa930bf86de45d74a7`. Independent P1 Central technically accepted the bounded CP05-R1 transport/startup results. This checkpoint does not establish complete cold recovery or clean-host transfer.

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

The bounded `--seed-from` path above is unchanged. `recover_runtime.py recover|resume <prefix> --cold --broker <prefix> --evidence <prefix> --entry <published SHA>` now selects the full cold driver. For preparation, stages, exact syntax, interruption rules and measured implementation limits, use [COLD_RECOVERY_EXECUTION_PACKET.md](COLD_RECOVERY_EXECUTION_PACKET.md). `qualify_packages.py --new-runtime` is reserved for independent semantic and target-relative linkage qualification; warm qualification retains historical preservation checks. Cold execution remains untested end to end.


## CP06-R2 independent-allocation result

The actual cold entrypoint was invoked against fresh private targets on `arena/fc6ee1ee-agrisence`, pinned to published entry `8b8c345557965899daeaeec0193658f95b5cd51a`. C01-C03 passed after recovering the missing shallow-history parent; all 11 exact locked native archives were acquired and rehashed. C04 installed six exact-version, hash-enforced build-tool wheel candidates but failed its byte-exact live build-tools freeze gate because direct-URL installation produces PEP 610 freeze lines rather than the accepted canonical `name==version` lines. The expected freeze digest remains unchanged.

No new CPython, scientific package set, native qualification, broker, transport/startup, model inference, complementary controls, final preservation, or full resume was executed. The independent runtime is **not qualified**, full cold recovery is **not tested**, and P1-04 is **not technically candidate-ready**. Preserve `evidence/CP06-R2/` and the external partial targets; the documented correction was only a proposal at that historical checkpoint.

## CP06-R3 reconstructed correction — focused result, not full recovery

The missing earlier R3 worktree/report/proof artifacts were not recovered. The implementation was reconstructed from authenticated published CP06-R2 entry `e3ddb2309ec0b800d4b8e178d147ffa59cdaf11d` (tree `8fa5a76b25e03e5fd5ab449aa662b7ca8c852a6b`) and committed as implementation checkpoint `fa7771fef658d560808b52c7a8e9b2bfcfe18571`, its direct child.

The actual focused proof exercised the shared C04 named-wheel helper in a disposable CPython 3.11.2 venv, not `Cold.run()` or a full cold-driver stage. Six locked candidates passed approved-origin/redirect, filename, exact distribution/version, compatible tag, exact size and SHA-256 checks; installation used a private verified wheelhouse, exact named pins plus hashes, and the isolated/no-index/no-deps pip policy. Raw `pip freeze --all` was retained byte-for-byte (96 bytes, six entries), matched the immutable canonical freeze digest `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2`, and actual `pip check` passed. Tool versions and paths, host/venv interpreter identities, resource observations and wheel receipts are in `evidence/CP06-R3/`.

A separate one-wheel named-pin positive control produced the raw `meson==1.9.2` freeze line without `direct_url.json`. A separate disposable direct-URL negative control reproduced the PEP 610 `meson @ URL#sha256=...` freeze representation. The earlier reported one-wheel PEP 610 control remains historical; its old artifact was not recovered, and neither one-wheel control is counted as the six-wheel positive. The historical CP06-R2 direct-URL freeze failure remains preserved under `evidence/CP06-R2/`.

Validation counts: 34/34 synthetic wheel-helper controls; 22/22 preserved cold protocol controls; 4/4 mocked C08/C10 implementation-path checks. C08 candidate parsing covered 122 locked external candidates only; no scientific wheel was downloaded. C08/C10 were not executed, no broker was built, and Paho was not installed. C01, the full C04 cold stage, C05-C13, new-runtime qualification and full recovery remain untested. P1-04 remains not candidate-ready or accepted; no remote write, merge, deployment, physical actuation or P1-05 work occurred. Review `evidence/CP06-R3/post-proof-validation.json` and the per-proof receipts before any separately authorized fresh full cold attempt.
