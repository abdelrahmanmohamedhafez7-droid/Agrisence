# P3-01 Recovery Procedures

This document records the failures encountered during discovery and the exact
recovery used, so that a later operator does not repeat them or, worse, "fix"
them destructively.

## R1 — Shallow clone made `HEAD^` unresolvable

**Symptom**

```
$ git rev-parse HEAD^
fatal: ambiguous argument 'HEAD^': unknown revision or path not in the working tree
```

**Cause**

The checkout was shallow. `.git/shallow` listed the boundary commit, so the
parent object was absent from the local object database.

**Recovery (non-destructive)**

```
git fetch --deepen=1 origin
```

**Result**

`HEAD^` resolved to `a3ee12cd525292a9c8678ed53597bb0321155aba`, which matches
`EXPECTED_BASE_PARENT`. `.git/shallow` now contains only that parent. The
repository remains shallow; no history was rewritten, and no force-push was
issued.

**What not to do**

Do not run `git reset --hard`, `git clean -fdx`, or a shallow-clone deletion to
"fix" a shallow repository. Each destroys worktree state or local objects.

## R2 — A4 path not found from the P3 base

**Symptom**

```
$ git ls-tree -r HEAD -- <backend>/docs/M3/parallel/A4
(0 entries)
$ ls <backend>/docs/M3/parallel/A4
No such file or directory
```

**Cause**

A4 exists only on the immutable A4 branch
(`arena/ab4efc72-agrisence`, commit `40ed0c3f…`). It is not an ancestor of the
P3 base. Its absence is expected; the assignment anticipated it.

**Recovery**

1. Fetch the A4 ref read-only:
   `git fetch origin refs/heads/arena/ab4efc72-agrisence:refs/remotes/origin/arena/ab4efc72-agrisence`
2. Extract the tree into a private scratch directory (never into the delivery
   root):
   `git archive 40ed0c3f… -- "$R/docs/M3/parallel/A4" | tar -x -C .p3scratch/a4 --strip-components=4`

**Result**

157 files extracted; SHA-256 of the prototype files matched the A4 manifest.
Nothing was merged or cherry-picked.

## R3 — Wrong path prefix in `git archive`

**Symptom**

```
fatal: pathspec 'docs/M3/parallel/A4' did not match any files
```

**Cause**

A4 paths are prefixed with the full repository path
`Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/`.
A bare `docs/M3/...` pathspec resolves relative to the repository root, not
relative to `ACTIVE_BACKEND_ROOT`.

**Recovery**

Re-ran `git archive` with the fully prefixed path. The earlier failed command
extracted nothing and changed nothing.

## R4 — Objects missing after `git cat-file -t`

**Symptom**

```
$ git cat-file -t 40ed0c3f…
fatal: could not get object info
$ git cat-file -t e6238be9…
fatal: could not get object info
```

**Cause**

The commits existed on the remote but their objects had not been fetched.

**Recovery**

Fetched the two refs explicitly. Both objects then resolved as `commit`.

## R5 — Scratch directory polluting `git status`

**Symptom**

After extracting A4 into `.p3scratch/`, `git status --porcelain` reported
untracked content.

**Cause**

`.p3scratch/` was inside the repository working tree and not ignored.

**Recovery**

Added `.p3scratch/` to `.git/info/exclude` (a local, untracked file; not part of
any commit). `git status --porcelain=v1` returned to empty. The scratch tree was
never staged.

**Note**

`.git/info/exclude` is a local file. A fresh clone will not have it. Any future
scratch work must repeat this step or use a directory outside the repository.

## R6 — Missing Python packages

**Symptom**

```
ModuleNotFoundError: No module named 'fastapi'
```

and likewise for `pydantic`, `uvicorn`, `httpx`, `pytest`.

**Cause**

The execution environment is a minimal Python 3.11.2 image; the backend
dependency set is not installed.

**Recovery**

None attempted. Installing a dependency stack solely to complete discovery is
explicitly out of scope, and no package index was sanctioned for this task. The
absence of a runtime is recorded as limitation L-01 rather than worked around.

**Consequence**

No backend import, route smoke test, or test-suite execution is claimed anywhere
in this checkpoint.

## R7 — No browser binary

**Symptom**

`ls /usr/bin | grep -iE 'chrom|firefox|webkit'` returned no matches.

**Cause**

No browser or headless browser is installed.

**Recovery**

None attempted. The A4 prototype was exercised through its shipped Node
DOM-stub smoke test instead. Real-browser layout, reflow, zoom, and
assistive-technology behaviour are explicitly **not** verified (limitation
L-02).

## R8 — Network access restricted

**Symptom**

Only a fixed set of outbound hosts is reachable; package indexes and the
device-network path are not.

**Cause**

Sandbox network policy.

**Recovery**

No network-dependent step was required. All evidence came from local Git object
content and the authenticated remote. No install was attempted.

## R9 — `not recorded` fields in provenance

**Symptom**

Some artefacts (for example the A4 README and the conformance scripts) were read
and executed but not individually hashed.

**Cause**

Hashing was applied to the artefacts that carry behavioural weight; the others
were consumed for scope statements and execution results.

**Recovery / disposition**

Those records are marked `"sha256": "not_recomputed_in_this_checkpoint"` rather
than being assigned a fabricated value. A fabricated hash would be worse than an
absent one: it would look verifiable and not be.

## R10 — Forbidden: rewriting published history

**Rule**

If a defect is found after publication, publish a **new commit**. Never
`git reset`, `git commit --amend` on a published commit, or force-push the target
branch. The published commit is evidence; correcting it in place destroys the
record of what was reviewed.

## R11 — Recovering the revision from the published predecessor

**Rule**

If the local checkout loses the revision working files, recover from the
published predecessor commit
`2be24d273bd4b9d7448af9357d1fd4e32e80ca46` (tree
`2fe14fcdce566b2361c51bf4eea60ead7f72a292`), which is the last accepted
publication of the discovery package. Do not reconstruct the package from
conversation summaries, and do not treat an unpublished working tree as
authoritative.

**Procedure**

1. `git fetch origin refs/heads/parallel/p3-engineering-gui`
2. `git rev-parse FETCH_HEAD` and confirm it matches the revision parent recorded
   in `STATUS.json`.
3. Re-apply only the R1 corrections listed in
   `evidence/P3-01-R1/INDEPENDENT_REVIEW_CORRECTIONS.md`; the correction
   records are the specification, not free-form editing.
4. Re-run `python3 evidence/P3-01-R1/validate_p3_01_r1.py` before committing.
5. Regenerate `HANDOFF_MANIFEST.json`; a stale hash is worse than an absent one.

**What not to do**

Do not amend or reset the published predecessor commit, and do not force-push.
If the predecessor cannot be fetched, stop and report the blocker rather than
fabricating an identity.

## R12 — Recovering or rebuilding the P3-02 shell

**Rule**

The shell is source-only: there is no build artifact, lockfile or generated
bundle that must be reproduced. Recovery means restoring `engineering_gui/` from
the published commit and re-running the tests; it never means reconstructing
pages from screenshots or conversation summaries.

**Procedure**

1. `git fetch origin refs/heads/parallel/p3-engineering-gui`
2. Confirm the fetched tip matches the entry recorded in `STATUS.json`.
3. `cd engineering_gui && npm test` — the suite must report the same test count
   recorded in `evidence/P3-02/`.
4. `node serve.mjs` and confirm the launch command in `README.md` still serves
   `index.html`.
5. If a page was edited, re-run the render smoke test described in
   `evidence/P3-02/`; do not claim browser acceptance from a DOM test.

**What not to do**

Do not delete `node_modules` inside the delivery root (none exists), do not
install a framework to "modernise" the shell, and do not add a network call
outside `readOnlyAdapter.js`. Any such change invalidates the static tests and
requires a new checkpoint rather than an edit to this one.

## R8 — Browser qualification blocked by the environment

**Symptom**

```
$ npx playwright install chromium
Download failure, code=1
```

A later real-browser attempt returned `net::ERR_BLOCKED_BY_ADMINISTRATOR`.

**Cause**

The sandbox allowlist blocks the browser download host; no system browser or
Playwright cache exists. This is an environment policy, not a code defect.

**Recovery (non-destructive)**

Do not retry the identical download loop and do not attempt a TLS or origin
bypass. Deliver the executable suite, pin the dependency, record the blocker,
and keep `browser_qualification: NOT_RUN`.

**Result**

`tests/browser/` contains the suite, config, pinned dependency and lockfile;
the disposition is
`P3_03_FUNCTIONAL_MOCK_CANDIDATE_PUBLISHED_BROWSER_QUALIFICATION_BLOCKED`.

## R9 — Validator edits invalidate the manifest

**Symptom**

`validate_p3_01_r1.py` reports `manifest_entries_verified` failures for files
the checkpoint had just edited.

**Cause**

The validator file is itself listed in the manifest; editing it changes its
bytes and hash.

**Recovery**

Regenerate `HANDOFF_MANIFEST.json` after validator changes, then re-run the
validator. The manifest's own entry is excluded by design, so regenerating it
never invalidates itself.

## R8 — Browser qualification blocked by the environment

**Symptom**

```
$ npx playwright install chromium
Download failure, code=1
```

A later real-browser attempt returned `net::ERR_BLOCKED_BY_ADMINISTRATOR`.

**Cause**

The sandbox allowlist blocks the browser download host; no system browser or
Playwright cache exists. This is an environment policy, not a code defect.

**Recovery (non-destructive)**

Do not retry the identical download loop and do not attempt a TLS or origin
bypass. Deliver the executable suite, pin the dependency, record the blocker,
and keep `browser_qualification: NOT_RUN`.

**Result**

`tests/browser/` contains the suite, config, pinned dependency and lockfile;
the disposition is
`P3_03_FUNCTIONAL_MOCK_CANDIDATE_PUBLISHED_BROWSER_QUALIFICATION_BLOCKED`.

## R9 — Validator edits invalidate the manifest

**Symptom**

`validate_p3_01_r1.py` reports `manifest_entries_verified` failures for files
the checkpoint had just edited.

**Cause**

The validator file is itself listed in the manifest; editing it changes its
bytes and hash.

**Recovery**

Regenerate `HANDOFF_MANIFEST.json` after validator changes, then re-run the
validator. The manifest's own entry is excluded by design, so regenerating it
never invalidates itself.

## R10 — Browser qualification blocked by environment policy

**Symptom**

`npx playwright install chromium` fails with `Download failure, code=1`; a
previous real-browser navigation failed with `net::ERR_BLOCKED_BY_ADMINISTRATOR`.

**Cause**

No browser binary is installed and the browser download/navigation hosts are
outside the environment allowlist. This is a policy boundary, not a suite defect.

**Recovery used**

The suite was repaired and verified statically instead: `npm ci` from the
committed lockfile, `node --check` on every `.mjs`, module loading of
`playwright.config.mjs`, and `npx playwright test --list` (50 tests discovered).
The blocked download and the administrator-blocked navigation were **not**
repeated.

**Result**

`browser_qualification: NOT_RUN` remains the honest disposition. Discovery is
not browser execution; no rendering, responsive-geometry or assistive-
technology result is claimed. A later approved environment can run the suite
without redesign.

## R11 — No-op DOM assertions

**Symptom**

jsdom-dependent tests fell back to `assert.ok(true)` when jsdom was absent, so
the suite could report a pass without exercising the DOM.

**Recovery**

The fallbacks were replaced with `{ skip: "jsdom is not installed" }`; the
conditional crop-mismatch assertion was made unconditional; the ventilation
test now asserts `data-combined-success="false"` and the fault count. Reporting
separates registered, passed, failed, skipped and blocked counts.

## R12 — Standalone extraction exposed an external documentation dependency

**Symptom**

Running `node --test tests/*.mjs` from a standalone copy of `engineering_gui/`
failed four documentation-contract tests with `ENOENT` because
`tests/contracts.test.mjs` resolved `../docs/M3/parallel/P3-engineering-gui`.

**Cause**

The application package was portable, but four tests depended on the delivery
root's documentation tree.

**Recovery**

Bundled byte-for-byte copies of `UI_PAGE_CONTRACTS.json` and
`SCENARIO_FIXTURE_CONTRACT.json` under `engineering_gui/tests/contracts/`, with
a README stating that the canonical documents remain in the delivery root and
must be updated together. The test now reads the bundled copies; the standalone
extraction passes 120 tests with 3 explicit jsdom skips.

**Result**

The dependency-free suite is reproducible from a clean `engineering_gui/`
extraction. The duplication is deliberate and documented; the canonical
documents remain the publication source of truth.

## R13 — Generated Playwright report appeared in the package

**Symptom**

`playwright test --list` created a `tests/browser/playwright-report/` directory.
A manifest scan then reported an unlisted UI file.

**Recovery**

Removed the generated report directory and excluded `playwright-report/` from
manifest generation. Report artefacts are runtime output, not source; they are
not committed.

**Result**

The manifest covers source and documentation only; repeated `--list` runs no
longer affect coverage.


## P3-04-R2 additions

The canonical contract record is generated from
`engineering_gui/src/domain/journeyContract.js`; do not hand-edit
`CANONICAL_JOURNEY_CONTRACT.json`. The full test population is 144 nodes; run
`cd engineering_gui/tests && npm ci && npm test` for DOM-enabled execution, or
`node --test tests/*.mjs` from a dependency-free extraction (four explicit
skips). Real-browser evidence requires an approved browser-capable environment;
do not substitute an arbitrary browser or bypass an allowlist.


## R14 — Generated report was incorrectly indexed

Use a clean published checkout to verify exact manifest coverage before installing tools. `playwright-report` and `test-results` are generated output, not source; keep them outside tracked deliverables. R2-R1's manifest included a report absent from the published tree. The independent reconciliation removes that stale entry and makes the validator reject extra manifest entries. Use the committed locks and actual browser execution for qualification; discovery is not execution.

## R2-R2 — Owner-side browser failures and local unavailability

**Symptom.** The owner-side campaign measured 48/56 browser passes, not 56/56.
The failures were four groups: a Sensor Studio locator that matched every table
on the page, root-hash navigation leaving Overview hidden, and two invalid
selector compositions mixing CSS and Playwright text syntax.

**Recovery.** Scope Sensor Studio rows to the semantic reading table; resolve
empty and root hashes to Overview while leaving unrelated fragments alone;
replace the invalid selectors with scoped role locators; retain the original
behavior assertions. Do not delete or weaken the failing cases.

**Boundary.** The local Arena environment still has no browser binary or
Playwright browser cache. Do not repeat the previously blocked Chromium
download or an administrator-blocked navigation. Local discovery and DOM
evidence do not substitute for owner-side browser execution.


## Owner requalification after measured browser failures

Use the independent exact-commit runner. Reuse the previous isolated Windows toolchain only after checking its official Node archive digest and pinned Chromium revision; install the committed dependency locks in a fresh checkout. Execute the complete Node/DOM and browser populations with zero retries; do not reuse old results. Retain raw evidence and do not perform GitHub writes from the runner.


## R2-R3 requalification after measured mobile pointer interception

Preserve the 55/56 owner archive; use a fresh isolated checkout of the exact published correction, existing locked Node/DOM and Playwright tools, pinned browser revision 1148, zero retries and actual full-suite execution. Do not use force-click, hide overflowing content, or extend test timeouts to mask a touch-layout defect. Keep generated test files outside the manifest. Browser acceptance is pending.


## Final recovery boundary — accepted MOCK

Recover the exact tested subject `027b690b70b0b466871a37ddebd801d43604d66d` for byte-identical runtime and test reproduction; the later documentation-only acceptance receipt preserves the same executable content. Verify its manifest, use locked Node/DOM/Playwright and official Chromium revision 1148, and retain original evidence. Do not rerun merely to reconfirm unchanged bytes. Future executable changes need appropriate qualification. No owner or Arena action remains for bounded MOCK; no live backend activation or merge.
