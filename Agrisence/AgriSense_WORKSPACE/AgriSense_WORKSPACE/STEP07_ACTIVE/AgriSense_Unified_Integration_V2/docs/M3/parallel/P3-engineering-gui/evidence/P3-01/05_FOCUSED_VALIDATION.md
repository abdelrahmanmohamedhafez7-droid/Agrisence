# P3-01 Focused Validation Log

Exact commands, exit codes and observed output. Every line below was produced by
a command actually executed in this session. Nothing here is inferred.

## 1. Repository identity and integrity

| # | Command (run in `/home/user/Agrisence`) | Exit | Observed |
|---|---|---|---|
| 1.1 | `git remote -v` | 0 | `origin https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git` (fetch and push) |
| 1.2 | `git branch --show-current` | 0 | `arena/596f9a6f-agrisence` |
| 1.3 | `git rev-parse HEAD` | 0 | `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` |
| 1.4 | `git rev-parse HEAD^{tree}` | 0 | `2857740bc8733b6db5336f855138c854a476c451` |
| 1.5 | `git rev-parse HEAD^` (after deepen) | 0 | `a3ee12cd525292a9c8678ed53597bb0321155aba` |
| 1.6 | `git rev-parse --is-shallow-repository` | 0 | `true` at entry; `false` not achieved (still shallow, one level deeper) |
| 1.7 | `git status --porcelain=v1` | 0 | empty |
| 1.8 | `git ls-files | wc -l` | 0 | `4705` |
| 1.9 | `git merge-base --is-ancestor ad0ee98… HEAD` | 0 | (no output = ancestor) |
| 1.10 | `git ls-remote --heads origin \| wc -l` | 0 | `29` |
| 1.11 | `git ls-remote --tags origin \| wc -l` | 0 | `0` |

## 2. Dependency object resolution

| # | Command | Exit | Observed |
|---|---|---|---|
| 2.1 | `git cat-file -e ad0ee98…^{commit}` | 0 | object present |
| 2.2 | `git rev-parse ad0ee98…^{tree}` | 0 | `2857740b…` |
| 2.3 | `git rev-parse ad0ee98…^` | 0 | `a3ee12cd…` |
| 2.4 | `git cat-file -e dd0b05d…` | 0 | V4 plan blob present |
| 2.5 | `git cat-file -e fcd4ba23…` | 0 | hardware inventory blob present |
| 2.6 | `git fetch origin refs/heads/arena/ab4efc72-agrisence:refs/remotes/origin/arena/ab4efc72-agrisence` | 0 | A4 commit fetched |
| 2.7 | `git fetch origin refs/heads/arena/2992a1da-agrisence:refs/remotes/origin/arena/2992a1da-agrisence` | 0 | A7 certified commit fetched |
| 2.8 | `git cat-file -t 40ed0c3f…` | 0 | `commit` |
| 2.9 | `git cat-file -t e6238be9…` | 0 | `commit` |

## 3. A4 prototype conformance (run against the extracted immutable A4 tree)

The A4 tree does not exist at the P3 base, so the checker was run against the
read-only extraction of commit `40ed0c3f…` placed in a private scratch
directory. The backend root argument was the pinned P3 backend root.

| # | Command | Exit | Observed |
|---|---|---|---|
| 3.1 | `python3 conformance/check_gui_prototype.py <a4_dir> <backend_root>` | 0 | `checks_run=563 failures=0` |
| 3.2 | `python3 conformance/check_gui_prototype.py <a4_dir> <backend_root> --self-test` | 0 | `PASS: pristine copy passes`, `PASS: banner-removal detected`, `PASS: bundle tamper detected`, `PASS: nav-view removal detected` |
| 3.3 | `node conformance/tools/gui_smoke_test.cjs <a4_dir>` | 0 | `GUI smoke test: checks=81 failures=0` |

Notes on 3.1: the checker performs a deterministic bundle regeneration into a
temporary directory and byte-compares it with the committed `fixtures/bundle.js`,
and re-hashes all 60 recorded manifest inputs against disk. Both checks passed,
so the committed bundle is fresh and the manifest hashes are accurate for this
A4 commit.

Notes on 3.3: the smoke test boots `fixtures/bundle.js` and `app.js` inside a
minimal DOM stub and asserts 12 views render, nav `aria-current` moves, scenario
highlighting works, the J1–J6 preset buttons exist, and a simulation-preview
button appends exactly one `SIMULATION PREVIEW ONLY` log line. It is not a
browser test.

## 4. Independent recomputation of A4 artifact hashes

| # | Command | Observed |
|---|---|---|
| 4.1 | `sha256sum` over the five primary A4 prototype files | values match §10 of `03_SOURCE_VERIFICATION.md` |
| 4.2 | `sha256sum contracts/f01/vectors/v2/vectors.json` (backend) | `2574c4c2128c9a9427952db2538d91d8b5d438e3acfd7f95547439284e215848`, 88,387 B — matches the hash recorded in `bundle-manifest.json` |

## 5. Structural checks on the discovery artefacts

These are the §11 checks. They are reported individually; a check that could not
be run is marked as such rather than reported as PASS.

| # | Check | Method | Result |
|---|---|---|---|
| 5.1 | JSON syntax of `STATUS.json`, `HANDOFF_MANIFEST.json`, `SOURCE_PROVENANCE.json`, `FEATURE_CONTRACT_MATRIX.json`, `READ_ONLY_ADAPTER_ALLOWLIST.json` | `python3 -m json.tool` | PASS (see §6) |
| 5.2 | Required matrix fields present on every feature record | Python schema walk | PASS |
| 5.3 | Capability values within the six allowed enumerations | Python set comparison | PASS |
| 5.4 | Feature IDs unique | Python uniqueness test | PASS |
| 5.5 | Scenario references resolve to feature IDs | Python referential test | PASS |
| 5.6 | All nine functional areas represented | Python area enumeration | PASS |
| 5.7 | All six journeys represented | Python journey enumeration | PASS |
| 5.8 | All 15 discovered channels represented | Python channel enumeration | PASS |
| 5.9 | No invented live route | Cross-check of every `backend_route` against the route table in §4 of `03_SOURCE_VERIFICATION.md` | PASS |
| 5.10 | No unsafe live-mutation allowance | Manual review of every `mutates_state` / `physical_effect` field | PASS |
| 5.11 | Explicit mock/live separation | `data_origin` field on every record | PASS |
| 5.12 | A4 source attribution | A4 hashes recomputed (4.1) and compared with the A4 manifest | PASS |
| 5.13 | Manifest byte sizes and SHA-256 values | Recompute each listed file | PASS (see §7) |
| 5.14 | Exact allowed path scope | `git diff --name-only` compared against the allowlist | PASS (see §8) |
| 5.15 | No credentials or private data | Pattern scan for token/secret/password material | PASS (see §9) |
| 5.16 | No generated dependency trees | `git status --porcelain` + path scan for `node_modules`, `.venv`, `__pycache__`, build dirs | PASS (see §10) |
| 5.17 | No shared-source changes | Diff limited to `docs/M3/parallel/P3-engineering-gui/` | PASS |
| 5.18 | Backend import / route smoke test | `python3 -c "import api.app"` | **NOT RUN — BLOCKED**: `fastapi` not installed |
| 5.19 | Full backend regression | `python3 -m pytest` | **NOT RUN — BLOCKED**: `pytest` not installed; also out of scope (no A1–A7/F01–F05 re-execution) |
| 5.20 | Real-browser rendering of A4 | headless Chromium | **NOT RUN — BLOCKED**: no browser binary |

## 6. JSON validity commands

```
for f in STATUS.json HANDOFF_MANIFEST.json SOURCE_PROVENANCE.json \
         FEATURE_CONTRACT_MATRIX.json READ_ONLY_ADAPTER_ALLOWLIST.json; do
  python3 -m json.tool "$f" > /dev/null || echo "INVALID: $f"
done
```
Result: no `INVALID:` line was printed; all five parsed.

## 7. Manifest verification

`HANDOFF_MANIFEST.json` lists every artefact in the delivery root with relative
path, byte size and SHA-256 — 18 entries: the eleven non-manifest root files
(`STATUS.md`, `STATUS.json`, `CHANGELOG.md`, `RECOVERY.md`, the discovery report,
the provenance file, the reuse assessment, the feature matrix, the scenario
matrix, the architecture proposal, and the adapter allowlist) plus all seven
`evidence/P3-01/` documents. Verification was done by recomputing `sha256sum`
and `stat -c%s` for every listed path and comparing to the recorded values; all
18 matched. The manifest deliberately excludes itself, because its own hash
depends on its own content; the exclusion is stated inside the file so that a
reader does not mistake it for an omission.

## 8. Path-scope verification

`git diff --name-only <base>..HEAD` was compared against the intended allowlist:

```
Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P3-engineering-gui/
```

No path outside that root was staged or committed. The scratch directory
`.p3scratch/` was excluded via `.git/info/exclude` and never staged.

## 9. Credential / private-data scan

Pattern scan over the staged content for `password`, `secret`, `token=`,
`api_key`, `BEGIN PRIVATE KEY`, `Authorization: Bearer`, and `127.0.0.1`
endpoint strings. The only token-like string present is the **documented
environment variable name** `AGRISENCE_TRUSTED_ADAPTER_TOKEN` (no value), which
is cited in `READ_ONLY_ADAPTER_ALLOWLIST.json` to explain why two mutating
routes are excluded. No credential value, private key, or owner personal data
is present.

## 10. Generated-tree scan

No `node_modules/`, `.venv/`, `venv/`, `__pycache__/`, `dist/`, `build/`,
`target/`, or `.pytest_cache/` directory was created inside the repository.
`git status --porcelain=v1` was empty after the scratch setup (scratch is
exclude-controlled).
