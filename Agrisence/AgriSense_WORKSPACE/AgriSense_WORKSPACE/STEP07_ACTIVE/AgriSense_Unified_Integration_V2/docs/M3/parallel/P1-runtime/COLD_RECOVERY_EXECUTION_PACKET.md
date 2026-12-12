# P1-04 fresh-allocation cold execution packet

Repository: `abdelrahmanmohamedhafez7-droid/Agrisence`. This implementation descends from accepted partial CP06 `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f` (tree `aef9ec698ee82850f9b94290d31e310d659dc6ee`, parent `2af1351f6b2c531c3d72e5ab03acec81e13722e6`). CP06 warm recovery and four real-model smoke results are accepted as bounded evidence. Full cold recovery is not accepted or tested. Obtain the exact new publication commit/tree/parent from Central; authenticate the P1 remote readback and use an isolated clean checkout at that publication. This packet does not guess its future SHA.

## Provision and execute

Use Debian-compatible x86-64 Linux with glibc ≥2.36, matching Debian libffi 3.4.4 and liblzma 5.4.1 ABI packages, real libX11/libXext, Python 3.11 with functioning private venv, gcc/make, Perl, Git, curl, tar, binutils, Bash and Linux procfs. Require at least two CPU affinity slots, 2,500,000 KiB available RAM and 100,000 free inodes. Initial gate: **15 GiB available** in runtime filesystem, and separate capacity for broker and evidence. CP06's **12 GiB** remains a lower planning estimate, not a guarantee. Quarantined installs consume additional capacity; a failed package install can require significantly more than 15 GiB to resume without deleting evidence.

From the active backend root, after verifying the Central-provided commit/tree/parent, run (three real empty `0700` roots outside Git, with distinct paths):

```bash
umask 077
R=$(mktemp -d /approved-volume/p1-runtime.XXXXXXXX)
Q=$(mktemp -d /approved-volume/p1-broker.XXXXXXXX)
E=$(mktemp -d /approved-volume/p1-evidence.XXXXXXXX)
ENTRY=$(git rev-parse HEAD)  # only after comparing with the authenticated Central pin
python3 -B scripts/parallel/p1-runtime/recover_runtime.py recover "$R" \
  --cold --broker "$Q" --evidence "$E" --entry "$ENTRY"
# After diagnosing a bounded failure, use the same target paths and exact entry:
python3 -B scripts/parallel/p1-runtime/recover_runtime.py resume "$R" \
  --cold --broker "$Q" --evidence "$E" --entry "$ENTRY"
```

Optional `--input-cache /absolute/private/archive-cache` on either invocation imports only matching archives with the same `cache_relative` layout as `RECOVERY_INPUT_LOCK.json`; it never takes executables or installed files from the cache. Exact source/wheel hash validation is mandatory. Do not copy an absolute-path venv. Exit 0 means all C01–C13 passed. Exit 20 means blocked or failed; inspect the JSON result and current `Cxx.attempt.json` before resuming. Exit 2 means CLI misuse. The existing subset exit 10 applies only outside `--cold`.

| Stage | Implementation and live gate | Free-space gate |
|---|---|---:|
| C01 | Exact requested HEAD, clean checkout, CP06 ancestry, immutable source/lock diff and private disjoint roots | — |
| C02 | Host tools, ABI, private venv capability, memory, CPU and inodes | 15 GiB initial |
| C03 | `intake.acquire`, or copy from verified cache; rehash all 11 archives and check sizes | 760 MiB; recheck per download |
| C04 | New Python 3.11 venv, private verified wheelhouse, six exact named pins with hashes; exact raw freeze, pip check and live tools | 256 MiB plus wheel expansion reserve |
| C05 | Historical `build-native.sh`, then P1 `foundation-check`; C libffi, SQLite/source ID, zlib, OpenSSL, bzip2 and lzma | 900 MiB |
| C06 | P1 `configure` then `python`; configure must enable `_ctypes` before make; live interpreter/ctypes and native identities | 1,400 MiB |
| C07 | P1 `gl` invokes historical `build-gl.sh`; `gl-check` uses actual pinned headers, pkg-config, private libraries and headless GLX | 256 MiB |
| C08 | Preserve bundled pip 25.0.1; 122 lock-derived wheels acquired/validated and installed one at a time by exact named pin/hash from private wheelhouses; exact freeze/PTH/pip check | 11 GiB before install; 768 MiB plus wheel expansion reserve per wheel |
| C09 | `qualify_packages.py --new-runtime`; live semantic/linkage gates, 12 ML imports and unchanged `runtime.sh --preflight` | 512 MiB |
| C10 | Pinned Mosquitto tag/commit and hash-verified archive, CP05 flags, unchanged F04 plugin; Paho exact named pin/hash/recorded size in separate private client venv | 512 MiB plus wheel expansion reserve on broker filesystem |
| C11 | Five selected F04 controls, fixed-window MQTT 5 control, guarded A3 readiness, and unchanged measured runtime | 256 MiB |
| C12 | Four unmocked model cases and six focused complementary controls using verified repository artifacts, separate CPU processes and private scratch | 512 MiB |
| C13 | Native/package/broker/archive revalidation and final preservation receipt | 64 MiB |

Timeouts and commands are in `cold_recovery.py`; actual runtime receipts record commands, exit statuses, elapsed time and bounded output tails. Full historical campaigns, production devices, external endpoints for model inference, and actuation are outside scope. A6, RT02 and integrated regression remain General Central residuals.

## Acquisition, failure, and evidence

- Input locks are `RECOVERY_INPUT_LOCK.json` and `RECOVERY_WHEELS.requirements.txt`. The six build-tool hashes identify legitimate exact-version candidates; original CP02 archive-byte equivalence is not established. CP04 wheel hashes distinguish the actual large scientific variants; no CPU-wheel substitution.
- SQLite: require `src/sqlite.tar.gz`, **4,450,968 bytes**, SHA-256 `33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4`. The approved branch URL yielded those exact bytes during CP06-R1 and embedded commit `5c6e22554f8d30f94161611583ec72e46d4081ce`. Tested immutable commit URL and locally generated Git archive did **not** match the compressed archive. If the branch response changes or is unavailable, the consumer must supply an approved exact-byte copy through `--input-cache`. No digest substitution.
- Broker build verifies the exact annotated tag object and peeled commit, and then the Git archive SHA-256 reproducing the accepted compressed input. If the tar generator differs, stop at the provenance gate. Paho stays outside the canonical runtime. Development/redistribution rights are not inferred from license metadata.
- Stage receipts and running-attempt journals are written atomically. Existing markers cannot replace live validation. Revalidate earlier stages on resume, preserving qualified components. Known interrupted outputs that cannot pass are quarantined without deletion, never overlaid on the old working runtime. Check retention and disk implications before continuing. Changed previously qualified native or broker components stop for diagnosis. Do not modify a receipt to force success.
- C09 records new measured digests at the chosen prefix. It does not compare them with CP03 binaries. Previously accepted warm qualification still runs its historical path/digest preservation checks. Focused C11/C12 evidence can be reused only with the same qualified input fingerprint and publication/target mapping.
- Preserve `target.json`, each `Cxx.json` and attempted/failure journal, the C09 qualification folder, model output/fixture and artifact observations, broker/A3 evidence, and the final resource/ref inventory. Report first failure separately from cleanup. Preserve quarantined data privately; do not export binaries, keys, databases, or wheelhouses as Git evidence.

**Execution boundary:** the current checkpoint implemented the stage paths and exercised focused controls and provenance checks. It did not exercise C03–C13 as a complete real pipeline. Treat the first authorized fresh execution as qualification of both the automation and the new runtime. Do not move to P1-05 on this packet alone.


## CP06-R2 actual independent execution — stopped at C04

The authenticated entry was `8b8c345557965899daeaeec0193658f95b5cd51a` (tree `9d96136584e321a772762047c12b9a7b4182c432`, parent `0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f`). The actual local branch was `arena/fc6ee1ee-agrisence`. Initial resources passed the 15 GiB gate, though the preferred 20 GiB was unavailable. The checkout initially lacked its immediate parent because it was shallow; after a read-only `git fetch --deepen=1`, the supported `resume` revalidated C01, passed C02 and acquired/rehashed all 11 C03 archives. SQLite was observed at the required 4,450,968 bytes and SHA-256 `33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4`.

C04 downloaded and hash-enforced all six locked build-tool candidates and installed their exact versions. Its live `build_tools_live` check then compared `pip freeze --all` byte-for-byte with the accepted six-line pin freeze. Because requirements were installed as direct wheel URLs, PEP 610 metadata made pip emit `name @ URL#sha256=...` lines instead; observed freeze SHA-256 was `d1b12108beeac36d1472879fae4cd944ef333d1635686a276ebfa7218313b16e`, not the required `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2`. Exact versions and candidate digests passed; the stage's accepted freeze predicate did not. This is an implementation incompatibility; do not change the canonical digest or mark C04 complete.

**Correction proposal for Independent Central review (not applied):** retain the pinned candidate URLs and index hashes; place each wheel in a private, SHA-256-verified wheelhouse, then install exact `name==version` requirements using `--require-hashes` and only that wheelhouse via `--find-links`, so the measured freeze remains the accepted canonical pin form. Alternatively verify the installed direct-URL metadata against the six locked URLs/hashes and compute a separately named normalized pin freeze, without claiming that it is the raw pip freeze. Preserve the distinction from historical CP02 archive-byte identity. Do not weaken any qualification predicate.

Cold recover and supported resume each exited 20; first incomplete stage C04. C05-C13, including native runtime, canonical package install, new-runtime qualification, broker, transport/A3, all real-model cases, complementary controls, final fingerprint and successful idempotent resume, were **not reached**. The partial roots and stage journals are retained at `evidence/CP06-R2/`; no P1-04 candidate or acceptance is claimed. Await a reviewed corrected publication before any further execution.

## CP06-R3 reconstructed C04 correction — focused proof only

The prior R3 temporary worktree/report/proof artifacts were absent and were not recovered. The corrected implementation was reconstructed from published CP06-R2 entry `e3ddb2309ec0b800d4b8e178d147ffa59cdaf11d` (tree `8fa5a76b25e03e5fd5ab449aa662b7ca8c852a6b`) and committed locally as implementation checkpoint `fa7771fef658d560808b52c7a8e9b2bfcfe18571`.

`verified_wheels.py` now acquires only approved HTTPS wheel candidates with bounded redirects/retries/timeouts and private staging; validates recorded size (lock size where present, response `Content-Length` for the C08 lock records that lack sizes), SHA-256, safe archive members/no symlinks, exact metadata and target tags; and invokes pip only with private `--find-links`, exact named pins plus hashes, `--isolated --disable-pip-version-check --no-cache-dir --no-index --no-deps --require-hashes`. C08 remains ordered and one-wheel-at-a-time; C10 targets a separate Paho venv outside the canonical scientific environment.

An actual focused C04 proof installed the six locked candidates in a disposable CPython 3.11.2 build-tools environment. All six locked byte counts and hashes matched, the raw `pip freeze --all` was exactly 96 bytes/six entries and byte-matched SHA-256 `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2`, `pip check` passed, private tool versions/resolution were recorded, and temporary roots/wheelhouse were removed. Receipts: `evidence/CP06-R3/c04-positive.json`, raw bytes `c04-raw-freeze.txt`, summary `c04-proof-summary.json`.

Separate disposable one-wheel tests showed named-pin installation yields the raw `meson==1.9.2` freeze line and direct-URL installation yields PEP 610 `meson @ URL#sha256=...`. The earlier reported one-wheel PEP 610 negative remains historical; its prior artifact was not recovered, and this new one-wheel negative is separate from the six-wheel positive. Synthetic controls passed 34/34; cold protocol controls 22/22; mocked C08/C10 path checks 4/4, including parsing all 122 locked C08 candidates without downloads.

This did **not** execute the full cold-driver C04 stage: C01 and the cold driver were not run. C08/C10 were not executed, no scientific wheels or Paho were acquired, no broker was built, and no C05-C13 stage or new-runtime qualification ran. Full cold recovery, clean-host transfer and P1-04 acceptance remain outstanding. No remote write, merge, deployment, physical actuation or P1-05 work occurred. See `evidence/CP06-R3/post-proof-validation.json` and the individual control/proof receipts.

## CP06-R5 exact LightGBM mismatch correction — focused proof only

R5 is based on published CP06-R4 `3ce20934f233f597e012716e7cbadc412b8ae3c3` (tree `716d093bdcf3e8644e6ad538e3c4e1c9d7ab9dec`). The R4 full cold attempt remains historical: it stopped in C08 after 37/122 wheels on the exact LightGBM filename/WHEEL tag disagreement; C09-C13 were not reached. R5 did not rerun `recover --cold` or `resume --cold`, and did not modify the R4 partial roots.

The only mismatch exception in `verified_wheels.py` is bound to the locked `lightgbm==4.6.0` URL, filename, 3,569,831-byte archive and SHA-256 `cb19b5afea55b5b61cbb2131095f50538bd608a00655f23ad5d25ae3e3bf1c8d`, both exact tag sets, and the raw 106-byte WHEEL metadata SHA-256 `f7500c694fe3499b3db6a0c36dbc1ef817ab28f9e62d2c561fd7481a0283a2d3`. The filename tag is `py3-none-manylinux_2_28_x86_64`; the internal WHEEL tag is `py3-none-linux_x86_64`; their strict intersection is empty. The target must independently support each set, and the receipt records each target-compatible set. All non-exception candidates retain strict intersection checks.

R5 validation included syntax/import, 35/35 wheel-helper controls, 10/10 read-only exact-LightGBM controls, 22/22 cold protocol, 10/10 recovery and 4/4 mocked cold-wheel-path controls. Separately, the actual named-wheel helper installed locked NumPy 2.1.3, SciPy 1.18.1 and LightGBM 4.6.0 in a fresh private CPython 3.12.12 venv; `pip check`, LightGBM import, and loads/predictions for both 122-feature cucumber LightGBM artifacts passed. The existing `tests/test_cucumber_prediction_pipeline.py` suite passed 5/5 in a separate focused 12-pin venv inventory including locked pytest, XGBoost and the conftest's `rfc8785` dependency. The venv used the preserved R4 CPython binary as a base but was separate; no installation was made into the R4 venv or prefix.

These are focused helper, installation and application regression results only. No full C08 candidate sequence, 123-package lock, canonical freeze, C01-C13, broker/Paho, transport/startup, new-runtime qualification or clean-host/cross-host transfer is claimed. P1-04 remains not technically candidate-ready or accepted. Detailed receipts and the documentary WHEEL reconstruction are in `evidence/CP06-R5/README.md`; the standalone WHEEL text is reconstructed from R4 JSON, not claimed as recovered source evidence.
