# CP06-R4 — corrected full cold-recovery attempt

## Disposition

**BLOCKED at C08.** The published cold-recovery driver completed C01–C07, then stopped when a locked scientific wheel failed the wheel filename-versus-`WHEEL` metadata tag check. The process exited with status **20**. This is not a successful cold recovery or qualification.

The exact first failure recorded by the controller is:

> `Blocked: verified named-wheel installation failed: wheel filename tags disagree with WHEEL metadata`

The unmodified stage attempt is `C08.attempt.json`; the controller's final result is `controller-result.json`. The stage's own error string does not name a package. The 37 successful install traces and immutable lock order identify the next candidate as `lightgbm==4.6.0`; a separate read-only archive inspection subsequently confirmed that exact locked wheel is the source of the predicate failure (details below). No `C08.json` success receipt exists.

### Direct inspection of the exact locked blocker

After the failed run had stopped, the exact LightGBM wheel URL from the immutable lock was fetched to private `/tmp` and its SHA-256 was verified as `cb19b5afea55b5b61cbb2131095f50538bd608a00655f23ad5d25ae3e3bf1c8d`, matching the lock. The 3,569,831-byte ZIP archive was inspected without executing or installing its payload. Its `METADATA` identifies LightGBM 4.6.0; its raw `WHEEL` file is preserved as `lightgbm-4.6.0.WHEEL.txt`.

The archive filename claims `py3-none-manylinux_2_28_x86_64`, while `WHEEL` declares only `py3-none-linux_x86_64`; the expanded tag sets have no intersection. Running the unchanged published `inspect_wheel` implementation against that hash-authenticated archive raises exactly `wheel filename tags disagree with WHEEL metadata`. `locked-wheel-inspection-lightgbm-4.6.0.json` records the URL, digest, tag sets, inspector source hash, result, and the exact source `WHEEL` member text (including its terminal blank line) as a JSON string. The wheel archive itself is not included in the repository. The implementation and lock were not modified, and no candidate was replaced or predicate bypassed.

## Run identity and private roots

- Published entry: `80566961087b781c12fe86725f4d2ade1109ed22`.
- Branch: `arena/fc6ee1ee-agrisense`.
- Exact command and working directory: `invocation.json`.
- Private roots (owner UID 1001, mode `0700`, distinct, outside the repository):
  - R: `/tmp/p1-cp06-r4-runtime.RR3QScP0`
  - Q: `/tmp/p1-cp06-r4-broker.gtcuSz2w`
  - E: `/tmp/p1-cp06-r4-evidence.kwWdSO4p`
- The initial old-root/cache survival check found no compatible archive cache; the run omitted `--input-cache` and acquired the pinned inputs through C03.
- After the blocker, Q remained empty; R contains the built runtime and partial C08 environment. These external roots were not deleted. No runtime binary, wheel archive, database, or private key is committed here.

## Stage results

| Stage | Result | Evidence / detail |
|---|---|---|
| C01 | PASS | Entry-bound receipt in `C01.json` and `C01.attempt.json`. |
| C02 | PASS | Mandatory 15 GiB gate passed; receipt records 19,992,551,424 bytes free. |
| C03 | PASS | All 11 pinned native/source archives were acquired; no old compatible cache was reused. |
| C04 | PASS | Six verified build-tools wheels; actual raw freeze is preserved in `C04-raw-freeze.txt` (96 bytes, SHA-256 `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2`). The live build-tools `pip check` succeeded. |
| C05 | PASS | Native foundation build and live checks completed. |
| C06 | PASS | Private CPython 3.12.12; SQLite 3.50.4 with locked source ID `2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3`; OpenSSL 3.0.20; zlib compile/runtime 1.3.1. The recorded assertion command exited 0. |
| C07 | PASS | GLVND/Xorg native build, live checks and linkage probes completed. |
| C08 | FAIL | 37 of 122 locked external wheels installed sequentially. The next candidate, `lightgbm==4.6.0`, is confirmed by direct inspection of the hash-matched locked archive; its filename and internal `WHEEL` tag disagree. |
| C09–C13 | NOT REACHED | No stage receipt was created; see `C09-C13-not-reached.json`. |

Only C04's build-tools `pip check` is verified. C08 did **not** complete: the final scientific raw freeze, PTH digest verification, full 122-wheel population, C08 `pip check`, scientific imports, and unchanged preflight were not verified. The lock specifies bundled pip 25.0.1 and pytest 9.2.0; the fresh-environment baseline showed `pip==25.0.1`, but pytest was later in the locked sequence and was not reached. The expected final freeze and PTH digests are recorded as expectations, not as observed results, in `input-integrity.json`.

## Later work deliberately not run

C09 qualification, C10 private broker build, C11 mTLS/forwarding/startup/transport controls, C12 four real tomato/cucumber climate/disease smokes and complementary controls, and C13 final preservation were not reached. Qualification and supported resume/idempotence were not run because cold recovery did not succeed. No stage beyond C07 is represented as passing.

## Resource observations

`host-initial.txt`, `C02.json`, `resource-observations.json`, and `host-after.txt` preserve the measurements. Initial free disk was 20,017,950,720 bytes: above the mandatory 15 GiB gate, but below the preferred 20 GiB. C02 independently recorded 19,992,551,424 bytes free. C08's 11 GiB pre-install gate passed by control flow (the installer loop ran), but the driver did not persist that gate's exact free-byte sample. After recovery, 17,891,221,504 bytes remained free. The blocker was wheel metadata validation, not a resource-gate failure.

## Safety and patch-baseline note

The input lock and wheel requirements were not modified; their digests are in `input-integrity.json`. No remote write, merge, PR, deployment, physical actuation, model training, or P1-05 work occurred. `run-disposition.json` records the scope and private-root safety checks.

The earlier BASE-to-entry patch discrepancy is resolved in `patch-baseline-investigation.json`: the historical expected 514,403-byte SHA-256 `7245c80c…` is reproduced from the actual branch base `8b8c345…` using `git diff --binary` **without** `--full-index`. That exact binary patch was applied in a temporary detached worktree; the reconstructed Git tree matched published entry `acc85933e6d5ec42f4f5de98b15d0cbe8318d838`, with zero cached diff against the entry. The scratch worktree was removed and the session branch/index were not changed by reconstruction. The earlier comparison used the CP06-R2 parent `e3ddb23…` and included `--full-index`; endpoint and option differences explain the distinct size/hash.
