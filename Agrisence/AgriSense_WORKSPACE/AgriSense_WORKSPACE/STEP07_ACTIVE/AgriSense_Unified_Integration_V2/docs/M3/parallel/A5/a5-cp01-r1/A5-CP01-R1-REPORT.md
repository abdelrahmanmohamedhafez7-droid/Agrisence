# A5-CP01-R1 — Centrally Authorized Bounded Corrective Report

LANE=A5 · CHECKPOINT=A5-CP01-R1 · ROLE=A5_ARENA_EXECUTOR
EXECUTION_AUTHORIZATION=APPROVED_BOUNDED
A5_FINAL_ACCEPTANCE=PENDING_INDEPENDENT_REVIEW
A4_INT_01_CLOSURE=PENDING_CENTRAL_ACCEPTANCE
CENTRAL_ADOPTION=NOT_AUTHORIZED · MERGE=NOT_PERFORMED · DEPLOYMENT=NOT_PERFORMED
PHYSICAL_ACTUATION=NOT_AUTHORIZED

This package is R1-specific. The historical A5-CP01 report, evidence,
`SHA256SUMS` and failed-attempt records are **unchanged** (verified below in §8).

---

## 1. Governance correction — canonical checkout, no session-branch dependency

| Item | Actual value |
|---|---|
| Canonical isolated checkout | `/tmp/agrisence-a5-r1.A5frOyie/checkout` (private `mktemp -d`, `umask 077`, full clone, not shallow) |
| Authorized execution branch | `parallel/a5-offline-tooling` (attached symbolic HEAD) |
| Actual start HEAD | `e0586bbef2e6112f0d836d96ea1d95855e79147f` = REQUIRED_R1_START_HEAD ✔ |
| Actual start tree | `0e5f9c0fa617c5dbebb8f1102c3a8f15145a6dd4` = REQUIRED_R1_START_TREE ✔ |
| Normalized origin | `abdelrahmanmohamedhafez7-droid/Agrisence` ✔ |
| Common-baseline ancestry | `git merge-base --is-ancestor d57dfd05… HEAD` exit 0 ✔ |
| Original A5-start ancestry | `git merge-base --is-ancestor 40ed0c3f… HEAD` exit 0 ✔ |
| Entry clean state | `git status --porcelain=v1 -z --untracked-files=all` → **0 bytes** ✔ |
| Historical session ref | **absent** from `refs/heads` and `refs/remotes` (grep count 0) ✔ |
| Original Arena checkout | `arena/922acee5-agrisence` — **not renamed, reset, rewritten or modified**; all R1 work occurred in the separate canonical checkout ✔ |

The previous executor's branch-mapping substitution was **not** repeated: R1
implementation, candidate commits and the authoritative aggregate all ran on the
canonical branch, and the obsolete session identity was **removed from the
executable allowlist** (it survives only as a negative-control probe).

---

## 2. Pre-correction defect reproduction (actual, not assumed)

### A5-R02 — hardcoded historical session branch

Exact pre-correction `--quick` P17 execution in the canonical checkout (no
session ref anywhere):

```
[FAIL] harness — harness assertion: git ('clone', '--shared', '--quiet', '--branch',
  'arena/922acee5-agrisence', '<canonical checkout>', '<tmp>/clone') exit 128:
  fatal: Remote branch arena/922acee5-agrisence not found in upstream origin
primary-entry controls: passed=0 failed=1 total=1
repro_A_exit=1
```

`check_primary_entry_controls.SESSION_BRANCH` was a hard requirement: from an
ordinary canonical checkout the **entire** mandatory P17 control suite aborted
(0/1).

### A5-R03 — attached unauthorized branch escapes via the detached flag

Disposable repository, **all other prerequisites genuine** (approved origin,
exact HEAD `e0586bb…`, tree `0e5f9c0f…`, baseline + A5-start ancestry, clean
permitted path state, verified tooling); only the branch differed:

```
branch=unauthorized-attached   head=e0586bbef2e6   origin=…/Agrisence.git   status=''

WITH --allow-detached-head : exit 0
  # PREFLIGHT OWNERSHIP PASS: head=e0586bbef2e6 branch=unauthorized-attached …
  # --preflight-only: entry-point gate passed; no acceptance suite executed

WITHOUT the flag : exit 2
  # PREFLIGHT OWNERSHIP FAIL: BRANCH_MISMATCH: current='unauthorized-attached' is not one
  # of the authorized execution branches ['parallel/a5-offline-tooling','arena/922acee5-agrisence']
```

**Confirmed:** the detached-mode flag silently authorized an *attached*
unauthorized branch (`preflight_ownership` passed `branch=None` **and**
`branch_choices=None`, which the validator reads as detached).

### A5-R04 — distribution-only identity mismatch accepted

Freshly verified disposable copy; module version/file kept at `0.1.4`, only
`METADATA`'s `Version: 0.1.4 → 9.9.9`:

```
before: module_version=0.1.4  module_file=…/site-packages/rfc8785/__init__.py
        dist_version=0.1.4   dist_root=…/site-packages/rfc8785-0.1.4.dist-info
after : module_version=0.1.4  dist_version=9.9.9  (same paths)
verify_ok=True  issues=[]
```

**Confirmed:** the old verifier accepted an installation whose *distribution*
metadata disagreed with the pin — module identity alone was treated as
sufficient.

---

## 3. A5-R02 correction — canonical-checkout reproducibility

* `check_primary_entry_controls.py`: `SESSION_BRANCH` deleted. The harness now
  1. asserts it runs from the canonical checkout (`symbolic-ref` == authorized),
  2. resolves the **exact executable candidate** from that checkout,
  3. clones **local objects** only (`git clone --shared`, no fetch),
  4. detaches and moves to that exact commit,
  5. establishes `parallel/a5-offline-tooling` **inside** the control repo
     (`git checkout -B`), and
  6. asserts the historical session ref is **absent** from the control repo
     before any control runs.
* `run_all_checks.py`: the obsolete session entry removed from `BRANCH_CHOICES`
  → `('parallel/a5-offline-tooling',)`. The historical identity is retained only
  as probe data (`HISTORICAL_SESSION_BRANCH`) for the R03-NC04 rejection control.
* New focused control **R02 canonical-checkout preparation** (green in the
  authoritative run) proves preparation + entry execution from an ordinary
  canonical checkout with no session ref.
* The finite boundary is unchanged: the runner still invokes P17 with `--quick`,
  so the aggregate never recursively invokes itself.

---

## 4. A5-R03 correction — attached/detached enforcement

`git_ownership.head_attachment()` (new, fail-closed): `git symbolic-ref -q HEAD`
exit **1 + empty stdout** is the only accepted detached signal; any other
non-zero exit raises `GIT_COMMAND_FAILED`, and a symbolic HEAD outside
`refs/heads/` is a malformed state (also `GIT_COMMAND_FAILED`). Git errors are
never read as detached authorization.

| State | Enforced behaviour |
|---|---|
| **Attached** | Canonical branch identity enforced **unconditionally**, including under `--allow-detached-head`. Unauthorized attached branch → `ATTACHED_BRANCH_UNAUTHORIZED`. No caller-controlled identity is possible: the runner always passes the singleton allowlist. |
| **Detached** | Accepted C01 semantics preserved exactly: explicit authorization + exact `--expected-head` + meaningful authorized-branch association + branch-tip rejection. |

`preflight_ownership()` now passes `branch=None, branch_choices=BRANCH_CHOICES`
for **both** modes, closing the `None/None` escape. `--expected-branch` is still
required to equal the fixed canonical identity when supplied.

Controls (all with otherwise-valid prerequisites):

| Control | Result |
|---|---|
| R03-NC01 unauthorized attached **with** `--allow-detached-head` | `ATTACHED_BRANCH_UNAUTHORIZED`, exit 2, no suite |
| R03-NC02 unauthorized attached **without** the flag | `ATTACHED_BRANCH_UNAUTHORIZED`, exit 2, no suite |
| R03-POS01 canonical attached branch | entry PASS |
| R03-POS02 canonical attached **with** the flag | entry PASS (flag cannot exempt the checks) |
| R03-NC03 invalid explicit `--expected-branch` | `BRANCH_MISMATCH`, exit 2 |
| R03-NC04 historical session branch name | `ATTACHED_BRANCH_UNAUTHORIZED`, exit 2 |
| E10 authorized detached control (preserved) | gate PASS |
| E04 / E05 unauthorized + orphan detached (preserved) | `BRANCH_MISMATCH` |
| C40 / C41 / C42 / C43 (P11) | attached reject ×2, authorized attached pass, malformed symbolic HEAD → `GIT_COMMAND_FAILED` |

---

## 5. A5-R04 correction — bounded installed identity verification

A single probe, executed by the **selected** interpreter under `-I` (isolated,
no user site) with a sanitized environment (`PYTHONPATH`/`PYTHONHOME`/
`PYTHONUSERBASE`/`PYTHONSTARTUP`/`VIRTUAL_ENV`/`PIP_*` removed,
`PYTHONNOUSERSITE=1`, cwd outside the tree), reports **resolved** facts:
module version + file, distribution version + metadata root, `sys.prefix`, and
interpreter flags. Containment is computed on `os.path.realpath` values, never
on caller-supplied strings.

| Requirement | Enforced by |
|---|---|
| module version == pin | `TOOLING_IDENTITY_MISMATCH_RFC8785` |
| distribution version == pin | `TOOLING_IDENTITY_MISMATCH_RFC8785_DIST` (separate signature — no masking) |
| module resolves inside the selected installation | `TOOLING_IDENTITY_MISMATCH_RFC8785_LOCATION` |
| metadata belongs to the selected installation | `TOOLING_IDENTITY_MISMATCH_RFC8785_DIST_LOCATION` |
| missing distribution metadata never falls back to module identity | `TOOLING_MISSING_DISTRIBUTION_RFC8785` |
| interpreter/`sys.prefix` is the selected installation + probe was isolated | `TOOLING_MISSING_VENV` |
| ambient import/metadata substitution | prevented by `-I` + sanitized env (measured, see NC05/NC06) |

F01 **execution** was rebound to the same sanctioned environment and cwd, with
`-I`, so the verified installation is the executing installation
(`verdict: verified-one = executed-one`).

### 5.1 R04 measured identity (genuine selected installation)

```
module_version   = 0.1.4
module_file      = /tmp/a5-verified-tooling/venv/lib/python3.11/site-packages/rfc8785/__init__.py   contained=True
dist_version     = 0.1.4
dist_root        = …/site-packages/rfc8785-0.1.4.dist-info                                        contained=True
prefix           = /tmp/a5-verified-tooling/venv
strict_verifier  = OK (0 issues)
```

### 5.2 R04 independent causal controls (each from its own verified copy)

| Control | Injected mutation (independently re-measured) | Signature |
|---|---|---|
| R04-POS01 genuine installation | none | verification PASS (module 0.1.4, dist 0.1.4, both contained) |
| R04-NC01 missing manifest | manifest deleted only | `TOOLING_MANIFEST_MISSING` |
| R04-NC02 module-version-only | module 9.9.9, dist still 0.1.4 | `TOOLING_IDENTITY_MISMATCH_RFC8785` |
| R04-NC03 distribution-version-only | dist 9.9.9, module still 0.1.4 | `TOOLING_IDENTITY_MISMATCH_RFC8785_DIST` (module not masked) |
| R04-NC04 missing distribution metadata | `dist-info` removed, module imports 0.1.4 | `TOOLING_MISSING_DISTRIBUTION_RFC8785` |
| R04-NC05 unexpected module location | `PYTHONPATH` → out-of-tree `rfc8785` | substitution **prevented** (`-I`); resolved `…/site-packages/rfc8785/__init__.py` inside the installation |
| R04-NC06 unexpected distribution location | `PYTHONPATH` → out-of-tree matching `dist-info` | metadata resolution **not** redirected (`rfc8785-0.1.4.dist-info` inside) |
| R04-NC02R module-only at runner boundary | as NC02 | FAIL `…_RFC8785`; **python F01 dispatches = 0, node F01 dispatches = 0** |
| R04-NC03R distribution-only at runner boundary | as NC03 | FAIL `…_RFC8785_DIST`; **python F01 dispatches = 0, node F01 dispatches = 0** |

Dispatches are observed through the primary runner's own instrumented
`run()`/`record()` boundary (positive control R04-POS01 / NC-POS2 prove genuine
Python **and** Node F01 execution occurs when the tooling is valid).

---

## 6. Candidate and aggregate

| Item | Value |
|---|---|
| Executable candidate SHA | `9243347933db5af7afa3ddb31b396a2ba40f55ff` |
| Executable candidate tree | `a35e33e8a850db4b0b92f917860388527ae973e9` |
| Corrective R1 changed paths | **7** (vs `e0586bb…`) |
| Cumulative A5 changed paths | **26** (vs `40ed0c3f…`) — matches Central's verified expectation |
| Authority for the delta | `PATH_OUTSIDE_A5_DELTA` gate green at runtime (`a5_delta` counts measured inside the authoritative run) |

Corrective R1 delta:

```
M R/docs/M3/parallel/A4/conformance/run_all_checks.py
M R/docs/M3/parallel/A4/conformance/tools/check_ownership_controls.py
M R/docs/M3/parallel/A4/conformance/tools/check_primary_entry_controls.py
M R/docs/M3/parallel/A4/conformance/tools/check_tooling_controls.py
M R/docs/M3/parallel/A4/conformance/tools/git_ownership.py
M R/docs/M3/parallel/A4/conformance/tools/provision_tooling.py
M R/docs/M3/parallel/A4/source-evidence-manifest.json
```

Manifest reconciliation: **6** conformance artifacts re-hashed (no new artifact
this round), with an explicit `a5_cp01_r1_reconciliation` note; coverage, reverse
coverage, the scope floor, nested package manifests and all historical A4 /
A5-CP01 evidence are untouched.

---

## 7. Authoritative network-isolated aggregate

Isolation: **Linux network namespace** `unshare -Urn` — a new user namespace plus
a new network namespace, inherited by the whole process tree, with no host
firewall change.

```
outer_command = unshare -Urn bash <OUT>/a5-r1-authoritative-wrapper.sh <R> <OUT> \
                  <candidate> /tmp/a5-verified-tooling parallel/a5-offline-tooling
inner_command = python3 <R>/docs/M3/parallel/A4/conformance/run_all_checks.py \
                  <R>/docs/M3/parallel/A4 <R> --strict \
                  --tooling-root /tmp/a5-verified-tooling \
                  --expected-branch parallel/a5-offline-tooling \
                  --expected-head 9243347933db5af7afa3ddb31b396a2ba40f55ff
```

The wrapper published here (`r1-executed-wrapper.sh`) **is** the executed file
(copied out of the execution directory, not re-created).

| Item | Actual |
|---|---|
| netns identity | `net:[4026532085]` |
| userns identity | `user:[4026532084]` |
| Interfaces / routes | `lo` only (DOWN); route count **0** |
| Pre-execution denial | `1.1.1.1:443` `ENETUNREACH(101)`, `8.8.8.8:53` `101`, `pypi.org:443`/`codeload.github.com:443`/`github.com:443` DNS `-3` |
| DNS denial | `dns/pypi.org` and `dns/github.com` → `Temporary failure in name resolution` |
| Subprocess inheritance | `CHILD_DENIED 101` |
| Grandchild inheritance | `GRAND_DENIED 101` |
| Post-execution denial | `POST: DENIED 101` |
| Positive connectivity qualification (unisolated) | `1.1.1.1:443`, `8.8.8.8:53`, `pypi.org:443`, `github.com:443` all **REACHABLE** — the in-boundary denials are caused by the isolation |
| Strict result | **passed=35 failed=0 skipped=0 total=35** |
| Exit codes | pre-probe **0**, producer **0**, logging **0**, post-probe **0**, wrapper **0**, enclosing `unshare` **0** |
| Real F01 | Python 108/108 vectors, 69/69 digests, 9/9 probes, 0 failures; node v1 exit 0, node v2 exit 0 |
| P12 | 33/33 tooling controls |
| P11 | 56/56 ownership controls |
| P17 | 23/23 primary-entry controls |
| P14 | 11/11 manifest controls |
| Git state after run | clean (empty status) |
| Runtime A5 delta counts | `a5_delta={'committed': 26, 'staged': 0, 'unstaged': 0, 'untracked': 0}` |

The aggregate total remains **35** because P4/R04 controls were added *inside*
the existing P11/P12/P17 mandatory suites rather than as new aggregate rows; the
nested control counts grew (P11 40→56, P12 16→33, P17 16→23). Historical totals
were not forced.

---

## 8. Integrity, historical preservation and attribution

| Item | Result |
|---|---|
| Historical A5-CP01 `SHA256SUMS` | **16 entries**, `sha256sum -c` exit **0**, 16/16 OK |
| Historical A5-CP01 evidence files | **0 changed** (`git diff --name-only e0586bb -- docs/M3/parallel/A5` empty) |
| Before/after integrity | **IDENTICAL** across 6 inventory sections: 2268 outside-delta tracked files, 17 historical A5-CP01 files, 15 named protected artifacts (core registry, component registry, workflow graph, feature contracts, OpenAPI, frozen V3/V4 plans, backend sources, A4 evidence), 9 package/fixture/hardware/Rule2 artifacts, 779-file tooling root, and the git identity block |
| Original tooling integrity | unchanged (779 files, `tooling-manifest.json` sha256 `711ebbd7…`, wheel `520d690b…`, canonicalizer `f9f498b5…` / 2230 B) |
| Protected databases | **not opened, migrated, recreated or deleted**; existing SQLite fixtures appear only as hashed inventory entries |
| Candidate attribution | candidate committed **before** the run; worktree and index clean at run start and after; the evidence commit adds only `R/docs/M3/parallel/A5/a5-cp01-r1/**` |

---

## 9. Qualifications (measured facts vs unavailable evidence)

1. `A5_FINAL_ACCEPTANCE=PENDING_INDEPENDENT_REVIEW`;
   `A4_INT_01_CLOSURE=PENDING_CENTRAL_ACCEPTANCE`. An executor report is not
   acceptance.
2. Isolation and denial values are measurements from **this sandbox**; the
   namespace identity is not reproducible outside it. `/tmp/a5-verified-tooling`
   and `/tmp/agrisence-a5-r1.A5frOyie` are ephemeral and are **not** durably
   preserved by the Git publication — only their recorded hashes/provenance are.
3. Python **3.11.2** and Node **v22.22.3** were re-measured and match the
   previously recorded environment; no equivalence to any other environment is
   claimed.
4. R04-NC05/NC06 demonstrate **causal prevention** (isolation + containment) with
   the resolved locations recorded; they do not construct an installation whose
   real metadata path physically differs from a valid one, because that state
   cannot be reached through the sanctioned interpreter.
5. No ML/backend regression was executed (a tooling-only correction); the full
   authorized A4/A5 strict conformance package and the focused controls were run.
6. No merge, PR, deployment, A5-CP02 or physical actuation.
