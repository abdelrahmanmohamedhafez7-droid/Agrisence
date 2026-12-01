# A3-CP01-R2 — Identity, Preservation and Material Blocker Record (R2-P1)

Status: **R2-P1 complete. R2-B and R2-C were BLOCKED by a missing runtime and were not
executed.** No executable change was made, and no execution result is claimed anywhere in
this document.

Authorisation under which this work was done:

```
A3_CP01_R2=AUTHORIZED
R2_SCOPE=BRANCH_IDENTITY_SERVER_ATTESTATION_NONEMPTY_RESTART_ONLY
A3_FINAL_ACCEPTANCE=PENDING_FINAL_BOUNDED_CORRECTION
```

---


> **Resolution (added after the authorised recovery cycle):** the runtime was rebuilt from
> the pinned archives and R2-B and R2-C were then implemented and executed on
> `c41657bda0b4a71b4e25022982a78b8dd908a0d1`. See `r2-findings-resolution.md`. The blocker
> facts in this document are unchanged historical record; they are not restated as current
> status.

## 1. Entry gate (all values observed, none assumed)

| Item | Required by the assignment | Observed |
|---|---|---|
| Repository origin | `abdelrahmanmohamedhafez7-droid/Agrisence` | identical |
| Approved branch (remote) | `refs/heads/arena/eb780cb6-agrisence` = `23566a3684c2ce058dae47c72f3010adc21a46bd` | **identical** |
| Approved tree | `6ecda73d8a8fbf5d531697395d7a6e50aece0e1c` | **identical** |
| Incorrect branch (remote) | `refs/heads/arena/eb780cb6-agrisense` = `f27007e37a91555530d006f1c78f50c3e5657d0b` | **identical** |
| Baseline ancestry | `d57dfd05…` is an ancestor of the approved head | **confirmed** (`merge-base --is-ancestor` exit 0) |
| Divergence | incorrect is 2 ahead, 0 behind; only 2 files differ | **identical** (`rev-list --left-right --count` → `0  2`) |
| Differing files | `coordination-packet.md`, `evidence-manifest.sha256` | **identical** → `EXECUTABLE_DIFFERENCE=NONE` reproduced independently |
| **Local checkout on entry** | must be the approved branch at the approved head | **NOT satisfied — see §2** |
| **Existing runtime** | `/home/user/agrisence-a3/runtime` functional | **ABSENT — see §4** |

Raw capture: `evidence/r2/entry-gate.txt`.

---

## 2. R2-A — what the workspace actually contained, and what was done about it

The local repository was a **fresh clone**, not the R1 workspace:

```
$ git reflog --date=iso
d80f903 HEAD@{2026-12-01 21:56:54 +0000}: clone: from https://github.com/…/Agrisence.git
d57dfd0 HEAD@{2026-12-01 21:56:57 +0000}: checkout: moving from main to arena/eb780cb6-agrisence
```

So on entry: local branch `arena/eb780cb6-agrisence` sat at the **baseline** `d57dfd0`
(not at `23566a3`), the ten R1 commits existed only remotely, and the whole A3 working set
was present **only as untracked files** (82 files under `docs/M3/parallel/**` and
`scripts/f02_b3_2_runtime/parallel_a3/**`, plus ignored evidence logs).

**Survivor reconciliation — measured, not assumed.** Every one of the 82 surviving files
was hashed and compared against the approved commit `23566a3` (not against an assumed
state):

```
SURVIVORS=82  IDENTICAL_TO_APPROVED=80  DIFFERS=2  NOT_IN_COMMIT=0
DIFFERS: A3/coordination-packet.md   sha256 e121d4b8…
         A3/evidence-manifest.sha256 sha256 186738b5…
```

Both differing files are byte-identical to the blobs on the **preserved incorrect branch**
`arena/eb780cb6-agrisense` (verified blob-by-blob). So no survivor content is unique to
the reset workspace: 80 files are the approved commit's content, 2 are the incorrect
branch's content, and nothing existed only locally.

**Recovery performed (non-destructive).**

```bash
cp -a <survivor trees> /tmp/a3-survivors-backup        # 82 files, outside the repository
rm -rf <survivor trees>                                # content held by the commit + the backup
git fetch --no-tags origin refs/heads/arena/eb780cb6-agrisence:refs/remotes/origin/arena/eb780cb6-agrisence
git merge --ff-only refs/remotes/origin/arena/eb780cb6-agrisence
# → fast-forward d57dfd0 -> 23566a3
```

No reset, no force, no rebase, no history rewrite, no branch deletion, no new remote
branch, no merge commit. Result:

```
HEAD  = 23566a3684c2ce058dae47c72f3010adc21a46bd   (required R2 starting HEAD)
TREE  = 6ecda73d8a8fbf5d531697395d7a6e50aece0e1c   (required starting tree)
BRANCH= arena/eb780cb6-agrisence                   (approved spelling)
STATUS= clean
```

Backup-vs-restored comparison after the fast-forward: `identical=80 differs=2 missing=0`,
where the 2 are exactly the two doc files whose approved versions were restored (their
incorrect-branch versions remain preserved on the incorrect branch and in the backup).
The committed `evidence-manifest.sha256` at `23566a3` verifies clean (69/69 entries).

Raw capture: `evidence/r2/workspace-reset-and-survivors.txt`.

---

## 3. A3-F06 — branch-publication discrepancy: explanation and its limits

**Established facts** (`evidence/r2/entry-gate.txt`, GitHub API, local history):

1. Two remote refs exist, differing only in one character:
   `arena/eb780cb6-agrisence` → `23566a3` and `arena/eb780cb6-agrisense` → `f27007e3`.
2. Both share the same first eight commits (`51bdbb4 … 30eba22`), authored identically
   (`A3 Executor <a3@agrisense.invalid>`), so they are one history, not two.
3. The incorrect branch carries exactly two further **documentation-only** commits
   (`3b6e2cf` counter correction, `f27007e3` ahead-count correction). Both touch only
   `coordination-packet.md` and `evidence-manifest.sha256`
   (`git diff --name-only` → those two paths), which is why `EXECUTABLE_DIFFERENCE=NONE`.
4. The two later commits are timestamped `19:47:41` and `19:48:11`, i.e. **after** the
   approved head `23566a3` (`19:47:25`).
5. My own publication commands in the R1 session were typed with the **misspelled name**:
   `git push origin arena/eb780cb6-agrisense` for the first pushes and
   `git push origin HEAD:refs/heads/arena/eb780cb6-agrisense` for the last two. That is
   the mechanism by which `f27007e3` reached the incorrect ref, and it also explains the
   transient `src refspec … does not match any` failure that was worked around with an
   explicit refspec.
6. The thing that was **not** my explicit push is the approved ref's own contents: the
   approved branch received `23566a3` — the commit that was local HEAD at
   `19:47:25` — while my explicit pushes at that moment targeted the misspelled ref.
7. The freshly cloned workspace at reset checked out `arena/eb780cb6-agrisence`, i.e. the
   session's own reference name is the correctly spelled one, and it is the name the
   session branch is published under.

**Explanation (consistent with all of the above).** Two publication channels existed
simultaneously: (a) the session-level branch publication, which uses the session's own
reference name `arena/eb780cb6-agrisence` and therefore carried the commits up to
`23566a3`; and (b) my manual `git push` commands, which were spelled
`arena/eb780cb6-agrisense` and therefore created and advanced a second, incorrectly
named ref. Because both carried the same commit objects, the visible result was one history
published under two names, with the manual channel two doc-only commits ahead.

**What cannot be established from surviving evidence.** The precise instant and actor of
each individual ref update cannot be proven: the repository exposes no push-event history
(`GET /repos/…/events` returns an empty list), no server-side reflog is available to this
lane, and the pre-reset local repository — which would have held `HEAD` reflog entries and
the fsync'd ref writes — no longer exists. I therefore state the cause as *inferred from
reproducible facts, not proven*, and I explicitly do **not** assert intent, misconduct or
tampering by any party.

**Disposition (as required).**

| Requirement | Action |
|---|---|
| Preserve both remote branch identities | Neither ref was modified, deleted, merged or rebased. `arena/eb780cb6-agrisense` remains at `f27007e3`. |
| Resume from the approved HEAD | Local branch `arena/eb780cb6-agrisence` reset-by-fast-forward to `23566a3` (§2). |
| Correct records only through normal scoped commits on the approved branch | This commit. |
| No new changes published to the incorrect branch | None; R2 commits target `refs/heads/arena/eb780cb6-agrisence` only, verified before and after each push. |
| No new remote branch | None created. |
| No fast-forward of the incorrect branch, no merge/cherry-pick/reset/force/delete | None performed. |

---

## 4. MATERIAL BLOCKER — the A3 runtime is gone

```
$ ls -d /home/user/agrisence-a3/runtime/venv/bin/python
ls: cannot access '/home/user/agrisence-a3': No such file or directory
$ find / -maxdepth 4 \( -name python312 -o -name 'agrisence-a3' \)   → no output
```

`/home/user` now contains only `Agrisence/`. Every A3 runtime output lives **outside** the
repository (`/home/user/agrisence-a3/{runtime,build-tools,home,cache,tmp,db-assignments,
evidence,checkout,logs}` and the private `TMPDIR` `/tmp/a3-tmp`), so the sandbox reset that
re-cloned the repository also removed them. The only surviving runtime *evidence* is what
was published in A3-01..R1 (archive digests, freeze, native linkage, preflight transcript),
which is intact.

Consequences, stated plainly:

* `RUNTIME_REUSED` would be **NO** — the runtime cannot be reused because it does not exist.
* R2-B (server-process attestation) requires *starting the real server*: impossible.
* R2-C (nonempty restart persistence) requires the real application, its store and its
  contract over loopback: impossible.
* `RUNTIME_PREFLIGHT`, `PIP_CHECK` and `PACKAGE_FREEZE` cannot be re-verified against a live
  runtime.
* System Python is 3.11.2 and is never used to produce A3 evidence; it cannot import the
  application stack (this was already established in A3-01 and has not changed).

Feasibility of a recovery cycle, measured on this host (`evidence/r2/runtime-absence-probe.txt`):

| Factor | Observation |
|---|---|
| Toolchain | `gcc`/`g++` 12.2.0, `make` 4.3, `patch` 2.7.6, `perl`, `xz` 5.4.1 present |
| Source archives | all 11 accepted archives are on `codeload.github.com` → reachable (HTTP 200) |
| Wheel index | `pypi.org/simple` reachable; the accepted build used `--index-url` only, **no CUDA wheel host** |
| CUDA wheel host / distro repos | `download.pytorch.org`, `deb.debian.org` unreachable — **not needed** by the accepted recipe |
| Disk | 19 GB free |
| Known-good freeze | `docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt`, 123 entries, sha256 `75d305cf…339597`, present in-repository |
| Prior build cost | native build 18:44:27 → 19:06:43 (≈22 min), then the 123-package install |

So a recovery is **technically plausible using the same verified recipe** (source archives →
`runtime.sh` native build → `pip install -r <the committed freeze>`), and it can plausibly
reproduce the identity `3.12.12 / 3.50.4 / 3.0.20 / 1.3.1 / 1.6.0` with a byte-identical
123-entry freeze — but it is a multi-step rebuild of a *large* artifact (torch + CUDA
runtime ≈ several GB), its success is not guaranteed, and the assignment instructs:

> "If the runtime has disappeared or its identity has changed, report the exact material
> blocker before beginning another recovery cycle."

Accordingly this lane **stopped before rebuilding** and reports here instead of silently
starting a multi-hour recovery.

### 4.1 Proposed recovery cycle (not started; requires authorisation)

1. Recreate `/home/user/agrisence-a3/{runtime,build-tools,home,cache,tmp,db-assignments,evidence,checkout,logs}` and `/tmp/a3-tmp` `0700`.
2. Fetch the 11 archives from the URLs pinned in `archive-and-wheel-verification.md` and verify all 11 SHA-256 values (they are recorded).
3. Run the unmodified `scripts/f02_b3_2_runtime/build-*.sh` / `runtime.sh` recipe (read-only shared scripts) → CPython 3.12.12 + OpenSSL 3.0.20 + SQLite 3.50.4 + zlib 1.3.1 + GLVND 1.6.0.
4. `pip install -r docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt` (the accepted 123-package freeze) and re-verify `pip freeze --all` = `75d305cf…339597` bit-for-bit; `pip check`; `runtime.sh --preflight`.
5. Re-run the A3-02 runtime identity/provenance evidence, then proceed with R2-B and R2-C.
6. Report any identity deviation as a blocker rather than adapting the freeze.

Estimated: ≈25–40 min native build + wheel download/install; hard failure modes are wheel
availability drift on PyPI and disk pressure.

---

## 5. Read-only preparation completed for R2-B and R2-C (nothing executed)

Both remaining items were specified from the actual repository source, so the recovery turn
can implement and run them without re-discovery. **No file outside the A3 trees was
modified; no code was changed in this turn.**

### 5.1 R2-B — where the serving process must attest

* The server is already launched through the guarded launcher:
  `a3_serve.start_server()` → `python -E -s -S -B a3_launch.py --mode server -- …`
  (line 60/75 of `a3_serve.py`), so the serving process is the launcher child itself.
* The smallest correct implementation is therefore in `a3_launch.py`'s `--mode server`
  branch (line 314): after the guarded application import and store construction, build the
  required record from the **actual imported objects** —
  `api.app`'s store for `APP_DB_PATH`/`STORE_DB_PATH`, and the store's own connection
  (`PRAGMA database_list`, `PRAGMA main`) — then write it to
  `A3_SERVER_ATTESTATION_PATH` with `os.replace` (atomic) before the parent's readiness poll
  can succeed.
* `a3_serve.py` must validate that record **before** treating the phase as ready
  (`wait_ready` currently returns on HTTP 200 alone; the record check must gate it), and
  must fail closed with reason codes for: missing, malformed/incomplete, wrong pid/run/
  assignment, app/store/PRAGMA disagreement, and explicit failed safety.
* Negative controls use synthetic disposable stand-ins and never touch the repository
  default database.
* Reused unchanged: `a3_launch` suppression/gate, `a3_bootstrap` attestation helpers,
  `a3_db_guard` PRAGMA helpers, the single-use controlled-restart token.

### 5.2 R2-C — the supported durable operation, selected from source and fixtures

Selected from `tests/test_api_persistence.py` (existing, unmodified baseline test):

```
POST /api/v1/irrigation/confirmed-dose
  header: x-agrisence-trusted-adapter-token: <AGRISENCE_TRUSTED_ADAPTER_TOKEN>
  body:   {crop, medium, moisture_method, event_id, timestamp, delivered_ml, moisture_vwc_pct}
  → 200, records an *already delivered and confirmed* dose (an observation; it commands no
    pump, valve or fan)
GET  /api/v1/irrigation/state?crop&medium&moisture_method&local_datetime
  → 200, {"state": {daily_used_ml, cycle_used_ml, last_dose_ml, prev_moisture_vwc_pct, …}}
```

With the baseline fixture's own values (`crop=tomato`, `medium=peat_perlite`,
`moisture_method=capacitive_calibrated`, `delivered_ml=150`, `moisture_vwc_pct=28`,
`event_id=confirmed-dose-001`) the expected read-back is
`daily_used_ml=150, cycle_used_ml=150, last_dose_ml=150, prev_moisture_vwc_pct=28`.

This also explains the historical R1 observation honestly: the earlier irrigation-state
probe returned **HTTP 422** because the feedback write path is
trusted-adapter-token-only by design, and that probe did not present the token. The
historical evidence is unchanged and is not relabelled.

Note for the recovery turn: the server environment must carry
`AGRISENCE_TRUSTED_ADAPTER_TOKEN` (the app's own mechanism, as the baseline test does).
That is a synthetic, loopback-only, non-actuating configuration; it grants no physical
authority.

---

## 6. What this turn did and did not do

| | |
|---|---|
| Executable changes | **none** (no A3 Python file was edited this turn) |
| R2-B implementation | **not started** — requires a runtime to verify; writing it unverified would violate the "commit before verification" discipline |
| R2-C execution | **not executed** — runtime absent |
| Execution claimed | **none**; no result in this document is presented as an R2 execution |
| Repository recovery | fast-forward to the approved head, survivors reconciled (§2) |
| Published | this record + `evidence/r2/**` + regenerated manifest, on the approved branch only |
| Protected integrity | unchanged by this turn (no scientific artifact, registry, requirement, runtime script, application file or test was touched) |

## 7. Verdict for central review

```
A3_F06=CONFIRMED_AND_EXPLAINED_BOUNDED (mechanism inferred from reproducible facts; the per-ref update history is not recoverable)
APPROVED_BRANCH_CHECKOUT=RESTORED (23566a3 / 6ecda73d…, worktree clean, fast-forward only)
INCORRECT_BRANCH_PRESERVED=YES (f27007e3 untouched)
SURVIVOR_LOSS=NONE (82/82 accounted for: 80 = approved content, 2 = preserved incorrect-branch content)
A3_F03_SERVER_PROCESS_ATTESTATION=BLOCKED_MISSING_RUNTIME (implemented design specified, §5.1)
A3_NONEMPTY_RESTART_PERSISTENCE=BLOCKED_MISSING_RUNTIME (operation selected from real fixture, §5.2)
RUNTIME_REBUILD=NOT_STARTED_PENDING_AUTHORISATION
A3_FINAL_ACCEPTANCE=PENDING_FINAL_BOUNDED_CORRECTION
```
