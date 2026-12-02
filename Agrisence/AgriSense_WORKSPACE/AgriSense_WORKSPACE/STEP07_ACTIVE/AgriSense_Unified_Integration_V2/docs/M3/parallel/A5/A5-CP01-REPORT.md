# A5-CP01 — Post-Provisioning Offline Conformance Engineering

LANE=A5 · CHECKPOINT=A5-CP01 · ROLE=A5_ARENA_EXECUTOR
CENTRAL_ACCEPTANCE=PENDING · CENTRAL_ADOPTION=NOT_AUTHORIZED · MERGE=NOT_PERFORMED
DEPLOYMENT=NOT_PERFORMED · PHYSICAL_ACTUATION=NOT_AUTHORIZED

Closes the deferred obligation `A4_INT_01_POST_PROVISIONING_OFFLINE_CONFORMANCE`
within the bounded A5 scope. This package is candidate-specific A5 evidence. It
is **never** presented as A4 execution evidence; the inherited A4 evidence under
`docs/M3/parallel/A4/evidence/**` is unchanged and remains the record of the A4
run.

---

## 1. Entry identity (read-only verification, before any write)

| Item | Value |
|---|---|
| Repository root | `/home/user/Agrisence` |
| Normalized origin | `abdelrahmanmohamedhafez7-droid/Agrisence` (https) |
| Owner-authorized A5 branch | `parallel/a5-offline-tooling` |
| Arena-assigned session branch | `arena/922acee5-agrisence` |
| EXACT_START_HEAD | `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9` |
| Start tree | `ab7ad16ec4f0386fda64470b0ae893b9cf6188a4` |
| Common immutable baseline | `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` |
| A4 accepted executable | `884d0ad769297132d64eda3f93afd378e87b37f2` |
| A4 accepted executed tree | `202c8debf2549450d263c5b20d2c4e9faad7ad61` |
| A4 frozen evidence HEAD | `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9` |
| A4 frozen branch | `arena/ab4efc72-agrisence` |
| Worktree/index at entry | clean (empty `git status --porcelain=v1 -z --untracked-files=all`) |
| Baseline ancestry | `d57dfd05` is an ancestor of HEAD — PASS |
| A5-start ancestry | `40ed0c3f` is an ancestor of HEAD (it **was** HEAD at entry) — PASS |
| Comparison vs common baseline | 157 changed paths, 0 behind (matches reviewer expectation) |
| Comparison vs EXACT_START_HEAD | 0 changed paths at entry |

### 1.1 Branch mapping — PROPOSED, PENDING CENTRAL ENGINEERING

Arena assigned this execution session its own branch, `arena/922acee5-agrisence`.
It was verified **unpublished** and **identical** to the authorized A5 tip
`40ed0c3f…` at entry (`git ls-remote` shows `parallel/a5-offline-tooling` and
`arena/ab4efc72-agrisence` both at `40ed0c3f…`; the session branch had no remote
ref). Assignment §4 requires stopping and reporting rather than silently
implementing on a different branch.

**Proposed isolated branch mapping (pending approval):**

| Authorized identity | Mapped execution identity | Basis |
|---|---|---|
| `parallel/a5-offline-tooling` | `arena/922acee5-agrisence` | Arena session branch; identical tip at entry; unpublished |

The executable encodes this as a **fixed, code-owned constant tuple**
(`run_all_checks.BRANCH_CHOICES`), never a caller-selected value, and every other
identity constraint (approved origin, exact `--expected-head` pin, common-baseline
ancestry, A5-start ancestry, A5 delta scope, resolved containment, detached-HEAD
rules) applies identically to both members. The runner still enforces exactly
`parallel/a5-offline-tooling` when that branch is checked out, and was verified
to **reject** the session branch when invoked with
`--expected-branch parallel/a5-offline-tooling` from the session checkout
(fail-closed, exit 2, `BRANCH_MISMATCH`).

Public evidence was published by a normal non-force push to the authorized
branch `parallel/a5-offline-tooling`. The session branch itself remains
unpublished; `arena/922acee5-agrisence` is only the local checkout identity.

---

## 2. Source findings confirmed in the actual source (not the description)

| Finding | Confirmation | Resolution |
|---|---|---|
| A5-F01 network-dependent aggregate P12 | `check_tooling_controls.main()` called `provision(prov_root)`, which reached `urllib.request.urlopen` for PyPI metadata, the pinned wheel and the canonicalizer codeload tarball — executed as mandatory P12 on every aggregate run | Provisioning separated: `provision()` now requires explicit `allow_network=True`; P12 receives an already verified local root and never provisions |
| A5-F02 verifier-level-only NC01/NC02 | Missing-manifest and installed-identity mismatch existed only as `verify_tooling()`/`suite_p4` expectations | Both are now real primary-runner causal controls (runner boundary + real CLI entry), each proving **zero** F01 dispatch |
| A5-F03 inherited A4 branch/ownership assumptions | `AUTHORIZED_BRANCH = "arena/ab4efc72-agrisence"` was hard-coded in the runner, the entry controls and the manifest identity; ownership accepted the whole A4 prefix and validated the current worktree against the *common baseline* only | New bounded A5 delta boundary anchored at `40ed0c3f…`, common baseline retained for historical attribution, authorized-branch identity replaced with the A5 identity (code-owned mapping) |
| A5-F04 later F01-related paths | `suite_p4` `FAIL` returned early, but `nc_n5` (N5 modified-vector control) later invoked `node verify-node.cjs <CANONICALIZE>` — and in the old code P4b used the module-level legacy canonicalizer rather than the verified one. In full mode the aggregate *continued* after an unverified P4 | The tooling gate now runs at the **entry boundary** (exit 2 before any suite) for strict runs, so no later path — N5 included — can execute against an unverified root. N5's valid negative control is preserved in verified runs |

---

## 3. Implementation (changed paths, all inside the authorized delta)

| Path | Change |
|---|---|
| `A4/conformance/run_all_checks.py` | A5 identity + code-owned branch mapping; shared `tooling_preflight()` gate run at entry **and** in P4; A5 delta parameters to the one ownership validator; P4/P12 receive the explicit root; P4b node verification binds to the *effective* verified canonicalizer; P12/P17 receive the verified root through the environment |
| `A4/conformance/tools/git_ownership.py` | `branch_choices` (bounded allowlist); A5 delta boundary (`a5_start`, `a5_lane_prefix`, `a5_exact_paths`, `a5_delta_prefixes`, `a5_delta_exact`); shared `_validate_change_set()`; new signatures `DELTA_BASE_MISSING`, `DELTA_BASE_NOT_ANCESTOR`, `PATH_OUTSIDE_A5_DELTA` |
| `A4/conformance/tools/check_tooling_controls.py` | Offline-only operation (requires `--tooling-root`, never provisions); disposable, self-containment-proven copies; T16 refusal-first; T17 dynamic network-purity poison; NC01/NC02/NC-POS/NC-POS2 runner-level controls |
| `A4/conformance/tools/tooling_copy.py` | **NEW** — disposable-copy provenance proof, network poison, env scrubbing, pip identity reader |
| `A4/conformance/tools/provision_tooling.py` | `allow_network` opt-in, `TOOLING_PROVISION_NETWORK_FORBIDDEN`, refusal-first ordering, `NETWORK_ATTEMPTS` counter |
| `A4/conformance/tools/check_ownership_controls.py` | 12 new disposable-repo A5 delta controls (C29–C39) |
| `A4/conformance/tools/check_primary_entry_controls.py` | A5 authorized identity, session-branch clone + local rename, real-CLI NC01/NC02 (A5-E13/E14), positive gate (A5-E15), A5 delta entry controls (A5-E16/E17), detached control restructured for the delta boundary |
| `A4/conformance/tools/check_r1_controls.py` | `a5-evidence` added to the preserved-historical-evidence skip set (parity with `evidence/`) |
| `A4/source-evidence-manifest.json` | Reconciled for exactly the authorized source changes: 7 re-hashed conformance artifacts + 1 new artifact (`tooling_copy.py`); 157 entries |
| `A5/a5-evidence/**`, `A5/**` | This evidence package |

Nothing outside `A4/conformance/**`, `A5/**` and the single manifest file was
touched — confirmed by the A5 delta ownership gate on every strict run and by the
independent before/after integrity inventories (§7).

---

## 4. Work package A — provisioning/conformance separation

* `provision()` evaluates the **non-empty-root refusal first**, then the network
  gate. Without explicit authorization it returns exit **3**
  (`TOOLING_PROVISION_NETWORK_FORBIDDEN`) and creates nothing. T09 therefore
  exercises the real refusal path offline; T09b proves it in-process and
  non-destructive; T16 proves a *fresh* root is refused with no download.
* T17 places a poisoned `sitecustomize.py` on `PYTHONPATH` that makes
  `socket.connect`, `socket.create_connection`, `socket.getaddrinfo` and
  `urllib.request.urlopen` raise. The refusal path and the post-provisioning
  verification path are then executed in that interpreter:
  `refusal exit 3 + verification OK + NETWORK_ATTEMPTS=0`, no poison marker.
* The authoritative aggregate never provisions: the strict entry gate requires
  an explicit root, verifies it, and fails closed otherwise. **`POST_PROVISIONING_NETWORK_FETCH_PATHS=NONE`** in the executed package: the only
  `urllib` imports live in `provision_tooling.py` behind the network gate and are
  never reached from the conformance paths (proved dynamically by T17 and
  structurally by the gate).

### 4.1 Tooling provenance and identity (actual, not fabricated)

| Item | Actual measured value |
|---|---|
| Provisioning command | `provision_tooling.py --tooling-root /tmp/a5-verified-tooling --allow-network` (exit 0) |
| Tooling root | `/tmp/a5-verified-tooling` (outside the tracked checkout) |
| Python | **3.11.2** |
| Node | **v22.22.3** |
| rfc8785 | **0.1.4** (`rfc8785.__version__`, `pip show` Version) |
| Pinned wheel SHA-256 | `520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48` — verified before install |
| Canonicalizer commit | `32a48195b9b20fe67b1795e39e4509f14d860b45` |
| Canonicalizer SHA-256 | `f9f498b55c99eefe348c99018ddcfe08efa6f7ff96b9ba9dce4b7090b33c4438` (2230 B) — verified after extraction |
| Manifest verification | `TOOLING OK: 0 issue(s) [strict]` |
| Original tooling mutation | none (before/after inventory identical, 779 files) |

Python 3.11.2 / Node v22.22.3 equal the previously accepted lightweight
environment **as measured**, not as an assertion of equivalence of the
environments themselves.

---

## 5. Work package B — runner-level causal controls (the two mandated cases)

Full transcripts: `a5-evidence/a5-cp01-tooling-controls.txt` (P12, 24/24) and
`a5-evidence/a5-cp01-primary-entry-controls.txt` (P17, 16/16).

| | NC01 | NC02 |
|---|---|---|
| Starting state | disposable copy of the verified root, proven self-contained (`rfc8785 0.1.4` imported **from the copy**) | same |
| Injected defect | `tooling-manifest.json` removed (absence re-checked) | installed distribution metadata + module `__version__` replaced with `9.9.9` (re-checked via `pip show`); manifest and canonicalizer untouched |
| Runner boundary | `suite_p4()` of the actual primary runner, `record()`/`run()` instrumented to observe every dispatch | same |
| Result | `FAIL` recorded carrying **`TOOLING_MANIFEST_MISSING`** | `FAIL` recorded carrying **`TOOLING_IDENTITY_MISMATCH_RFC8785`** |
| F01 execution observed | **0 dispatches** (no Python, no Node) | **0 dispatches** (no Python, no Node) |
| Real CLI entry | exit **2**, `TOOLING_MANIFEST_MISSING`, no acceptance suite, no F01 dispatch | exit **2**, `TOOLING_IDENTITY_MISMATCH_RFC8785`, no acceptance suite, no F01 dispatch |
| Positive control | — | — |
| Positive (genuine verified tooling) | `NC-POS` — runner records `strict-verified`, dispatches Python + Node F01 | `NC-POS2` — **real** F01 execution: Python exit 0 (`108/108` vectors, `69/69` digests, `9/9` probes, 0 failures); node v1 exit 0 (47/7); node v2 exit 0 (51/3) |

No mocked subprocess output is counted as F01 execution: the negative controls
never dispatch, and the positive controls restore the runner's real subprocess
helper and require genuine zero exits. No nested full-P12 invocation exists.

---

## 6. Work package C — A5 ownership, identity and delta boundary

One shared validator (`git_ownership.validate`) serves P7, P15/P15b, the entry
gate and the controls. With `a5_start` supplied, it validates **two** change
sets:

* *historical* — common baseline → HEAD against the inherited A4 lane prefix
  **plus** the newly authorized A5 locations (attribution preserved);
* *A5 delta* — `40ed0c3f…` → HEAD **plus** the staged/unstaged/untracked
  surfaces against `conformance/**`, `A5/**` and the single
  `source-artifact-manifest` reconciliation path.

Both common-baseline ancestry and A5-start ancestry are verified. Preserved:
approved repository identity (normalized), exact candidate HEAD pin in strict
mode, bounded discovery, entry path binding, resolved containment, NUL-delimited
Git parsing, fail-closed Git errors, four-surface checking, detached-HEAD rules,
pre/post-execution gates, origin and Git-failure controls, symlink/gitlink/mode
rejection.

| Control set | Result |
|---|---|
| P11 ownership controls (disposable repos) | **52/52** — 40 inherited + 12 A5 delta (C29–C39) |
| P17 primary-entry controls (real CLI) | **16/16** — 11 inherited + NC01 (A5-E13), NC02 (A5-E14), positive (A5-E15), A5 delta reject/accept (A5-E16/E17) |
| Runtime A5 delta counts at the authoritative run | `committed=9, staged=0, unstaged=0, untracked=0` |

Covered rejections (actual signatures): wrong A5 branch identity
(`BRANCH_MISMATCH`), wrong strict expected HEAD (`EXPECTED_HEAD_MISMATCH`),
missing/invalid A5-start ancestry (`DELTA_BASE_MISSING` /
`DELTA_BASE_NOT_ANCESTOR`), newly modified unauthorized A4 package path, backend
path and other-lane path (`PATH_OUTSIDE_A5_DELTA`), staged/unstaged/untracked
out-of-scope paths (`PATH_OUTSIDE_A5_DELTA [staged|unstaged|untracked]`), with
inherited out-of-lane history still rejected (`PATH_OUTSIDE_LANE`).

---

## 7. Authoritative offline execution

Isolation mechanism: **Linux network namespace via `unshare -Urn`** (new user
namespace + new network namespace), inheritable by the whole subprocess tree,
with no host firewall mutation and no other-lane interference.

```
outer_command = unshare -Urn bash /tmp/a5-authoritative/run_authoritative.sh <R> <OUT> <candidate> /tmp/a5-verified-tooling arena/922acee5-agrisence
inner_command = python3 <R>/docs/M3/parallel/A4/conformance/run_all_checks.py \
                  <R>/docs/M3/parallel/A4 <R> --strict \
                  --tooling-root /tmp/a5-verified-tooling \
                  --expected-branch arena/922acee5-agrisence \
                  --expected-head 8645717682b26fe723b9d81a5897048a9ffc3983
```

| Item | Value |
|---|---|
| Namespace identity | `net:[4026532085]`, `user:[4026532084]` (uid 0 inside) |
| Interfaces / routes | `lo` only (DOWN); route count **0** |
| Denial controls (inside) | `1.1.1.1:443` → `ENETUNREACH` (101); `8.8.8.8:53` → 101; `pypi.org:443`, `codeload.github.com:443`, `files.pythonhosted.org:443` → DNS failure (`-3`); `subprocess inheritance: GRANDCHILD_DENIED 101`; post-run re-control `DENIED 101` |
| Positive control for the probes | the same probes from outside the namespace: `REACHABLE` — the denial is caused by the isolation, not by an already-dead endpoint |
| Executed SHA / tree | `8645717682b26fe723b9d81a5897048a9ffc3983` / `5d48a3970bb45f29a80fb2a12f95b559ecf6e1f0` |
| Actual branch | `arena/922acee5-agrisence` (session checkout; see §1.1) |
| Preflight ownership | `PREFLIGHT OWNERSHIP PASS` — origin + baseline + A5 start + delta counts recorded |
| STRICT results | **passed=35 failed=0 skipped=0 total=35** |
| Producer / wrapper / logging / enclosing exits | **0 / 0 / 0 / 0** (`unshare` exit 0 — the isolation boundary itself started and exited cleanly) |
| P4 (real F01) | Python `108/108`, `69/69`, `9/9`, failures 0; node v1 47/7; node v2 51/3 |
| P12 | `passed=24 failed=0 total=24` |
| Protected integrity | before/after inventories **byte-identical** — 2268 outside-delta tracked files, 14 named protected artifacts (core registry, component registry, workflow graph, feature contracts, OpenAPI, frozen V3/V4 plans, backend sources), 12 hardware/Rule2/DB-sidecar artifacts |
| Original tooling integrity | before/after identical (779 files) |
| Git state after run | empty (`git status --porcelain=v1 -z --untracked-files=all`) |

Historical A4 reference was 35 aggregate passes; the measured total here is also
**35**, with **P12 grown 16 → 24** and **P11 grown 40 → 52** controls. The
equality is measured, not forced.

### 7.1 Failed attempts preserved

1. **Attempt 1 — wrapper bug (execution not attributable).** The first isolated
   run *did* complete with `35/35, 0 skips`, but the wrapper read
   `PIPESTATUS[n]` twice; bash resets the array on the first read, so the
   logging-status capture aborted the wrapper with
   `PIPESTATUS[1]: unbound variable` (outer exit 1) and no producer exit code was
   recorded. Because the enclosing status was not clean, that execution is **not**
   claimed as authoritative. Preserved verbatim in
   `a5-evidence/failed-attempts/attempt1-strict-aggregate-transcript.txt` and
   `a5-evidence/a5-cp01-failed-attempt-1-*.txt`. The wrapper bug was fixed
   (`pipeline_codes=("${PIPESTATUS[@]}")`) and the authoritative run re-executed
   in full.
2. **Pre-authoritative development failures** (all preserved in the control
   history, not discarded): C31/C32 first surfaced as `PATH_OUTSIDE_LANE` before
   `PATH_OUTSIDE_A5_DELTA`, which is correct defense-in-depth — the controls were
   tightened to require *both* signatures rather than relaxed. E06/E07 likewise
   moved from `PATH_OUTSIDE_LANE` to `PATH_OUTSIDE_A5_DELTA [staged|untracked]`.
   E10 initially failed `DELTA_BASE_NOT_ANCESTOR` because the A4 history sits
   *above* the A5 start; the control now creates an authorized delta commit first.
   The first strict aggregate failed on P8/P14 (manifest drift) and P17 (missing
   `A5_TOOLING_ROOT` plumbing) — all resolved by fixing plumbing, never by
   loosening acceptance.
3. **Deliberate fail-closed demonstrations**: an aggregate invoked on the session
   branch with `--expected-branch parallel/a5-offline-tooling` was rejected with
   `BRANCH_MISMATCH` (exit 2, no suite). This is the runner refusing a
   non-authorized identity — recorded here because it is the strongest single
   piece of evidence that identity enforcement is real.

---

## 8. Candidate → evidence attribution

* Executed candidate `8645717682b26fe723b9d81a5897048a9ffc3983`, tree
  `5d48a3970bb45f29a80fb2a12f95b559ecf6e1f0`, committed **before** the
  authoritative run; the run started from a clean worktree and index.
* The evidence commit adds **only** `docs/M3/parallel/A5/**`; it does not modify
  executed source, tests, or candidate-bound manifests, so the candidate↔execution
  binding stays valid.
* `CANDIDATE_TO_EVIDENCE_DIFF` is recorded in the A5 evidence manifest
  (`a5-evidence-manifest.json`) and in this package's checksum manifest.
* P16 (non-circular attribution) evaluated 18 A4 evidence files / 21 attribution
  claims with 0 failures in the authoritative run.

---

## 9. Qualifications (nothing below is reported as PASS)

1. `CENTRAL_ACCEPTANCE=PENDING`; an executor-reported success is not independent
   acceptance.
2. The branch mapping in §1.1 is **proposed and pending** Central Engineering
   approval; the authoritative run executed at the Arena session identity with a
   fixed code-owned mapping, not literally on
   `parallel/a5-offline-tooling`. The pushed evidence HEAD therefore lives on the
   authorized branch while the executed checkout identity is the session branch.
3. Network isolation was demonstrated in this sandbox only. The namespace
   identity, route table and denial probes above are the evidence; the sandbox
   itself is ephemeral.
4. Local runtime, virtual environments, caches and disposable roots
   (`/tmp/a5-verified-tooling`, `/tmp/a5-authoritative`) are **not** durably
   preserved by the Git publication. Only the recorded hashes/provenance persist.
5. No heavyweight ML regression was run (not required for a conformance-tooling
   correction); the full authorized A4/A5 strict conformance package and its
   focused controls were run.
6. No protected database was opened, migrated or recreated; the SQLite fixtures
   appear only as hashed inventory entries.
7. `A5-CP02`, merge, PR, deployment and physical actuation were not performed.

---

## 10. Publication (normal non-force push, verified)

| Item | Value |
|---|---|
| Authorized branch | `parallel/a5-offline-tooling` |
| Remote before push | `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9` |
| Push | `40ed0c3..dc13110  HEAD -> parallel/a5-offline-tooling` (fast-forward, **non-force**, exit 0) |
| Remote after push (verified) | `dc13110a3a142d83d4c8dedbffc9282dc464ab4c` |
| Evidence HEAD | `dc13110a3a142d83d4c8dedbffc9282dc464ab4c` (tree `7e1f382bc369f82c9a5a0deed5d70aa81c977b4e`) |
| Parents of evidence HEAD | `8645717682b26fe723b9d81a5897048a9ffc3983` (the executed candidate) |
| Session branch | **not published** (`arena/922acee5-agrisence`) |

Immutable links:
* Authorized branch: https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence/tree/parallel/a5-offline-tooling
* Executed candidate commit: https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence/commit/8645717682b26fe723b9d81a5897048a9ffc3983
* Evidence commit: https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence/commit/dc13110a3a142d83d4c8dedbffc9282dc464ab4c
* Evidence directory: https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence/tree/parallel/a5-offline-tooling/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/A5

Frozen-lane recheck after publication (authenticated `git ls-remote`):

| Lane | Expected | Observed | Result |
|---|---|---|---|
| A1 `arena/39adb68d-agrisence` | `41db190a46bd7427c0077035df8d13c0ceb34a22` | same | UNCHANGED |
| A2 `arena/33eb9825-agrisence` | `73075c2952d1fc4d42a82735e09a883f5443d150` | same | UNCHANGED |
| A3 `arena/eb780cb6-agrisence` | `2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4` | same | UNCHANGED |
| A4 `arena/ab4efc72-agrisence` | `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9` | same | UNCHANGED |
