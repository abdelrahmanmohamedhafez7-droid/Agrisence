# A5-CP01-R1-E1 — Supplemental strict CLI identity evidence

**Checkpoint:** `A5-CP01-R1-E1`  **Authorization:** `EXECUTION_AUTHORIZATION=APPROVED_EVIDENCE_ONLY`
**Subject (executable):** `9243347933db5af7afa3ddb31b396a2ba40f55ff` / tree `a35e33e8a850db4b0b92f917860388527ae973e9`
**Continuation base:** `a113c236874b1b687c71c0ff3ef27a3b76d7d4d1` / tree `267739c6da3f8ff15d3afb7210138ba3ad3b3b35`
**Branch:** `parallel/a5-offline-tooling`

---

## 1. Objective

Provide final supplemental evidence that the *actual command-line interface* — not a stub, not an
internal helper — fails closed on tooling identity before any acceptance suite can run, and that the
module-only and distribution-only mutations produce **distinct** signatures with **no F01 dispatch**.
No executable source was changed. No full aggregate was re-run. No ML regression, no A1–A4 reopen.

## 2. Entry verification (read-only)

| Item | Observed | Verdict |
|---|---|---|
| Remote `parallel/a5-offline-tooling` | `a113c236874b1b687c71c0ff3ef27a3b76d7d4d1` | match |
| Frozen A1 / A2 / A3 / A4 | `41db190a` / `73075c29` / `2c3c4775` / `40ed0c3f` | match |
| Session branch `arena/922acee5-agrisence` on remote | 0 matches | absent (correct) |
| Candidate is ancestor of continuation | yes | verified |
| Candidate → continuation diff | 25 paths, all `a5-cp01-r1/` | additive evidence only |
| Baseline `d57dfd05`, A5 start `40ed0c3f` ancestry | ancestors of `9243347` | verified |

## 3. Separate checkouts

* **Publication checkout** — full clone, `parallel/a5-offline-tooling`, HEAD `a113c23` / tree `267739c6`, clean (0 status bytes), held at the continuation commit until publication. Never moved or rewritten by any control.
* **Disposable execution checkout** — `git clone --no-checkout --shared <publication>`, then `checkout -B parallel/a5-offline-tooling 9243347`, `remote set-url origin <approved URL>`; HEAD `9243347933db…` / tree `a35e33e8a850db4b0b92f917860388527ae973e9`, clean. **All three controls executed from this checkout** and are attributed to `9243347`, never to the evidence HEAD.

The seven executable files E1 exercised hash identically in both clean checkouts, e.g.
`run_all_checks.py` = `07ef4c61f3e6…`, `git_ownership.py` = `a8dd96475744…`,
`provision_tooling.py` = `978f7bee87a7…`, `source-evidence-manifest.json` = `2a56eefcdcd7…`.

## 4. Tooling (re-provisioned; the prior `/tmp` lane was wiped)

| Pin | Measured |
|---|---|
| Python | `3.11.2` |
| Node | `v22.22.3` |
| `rfc8785` wheel sha256 | `520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48` |
| canonicalizer | `32a48195…` / `f9f498b55c99eefe348c99018ddcfe08efa6f7ff96b9ba9dce4b7090b33c4438`, 2230 B |
| strict verify | `TOOLING OK: 0 issue(s) [strict]`, exit 0 |
| probe flags | `isolated=true, no_user_site=true, ignore_environment=true` |
| exhaustiveness | 1501 files / 189 dirs / 4 links entered into the pristine inventory |

Provenance is recorded in `e1-tooling-provenance.txt`; the pristine byte inventory is
`e1-pristine-tooling-inventory.json`.

## 5. Control results (measured, exact-token oracle)

| Control | Tooling root state | Exit | Signature (exact token equality) | F01 dispatch observed |
|---|---|---|---|---|
| **E1-POS** `--strict --preflight-only` | pristine (0.1.4 / 0.1.4) | **0** | `# PREFLIGHT OWNERSHIP PASS:` | **0** |
| **E1-NC01** `--strict` | module `9.9.9`, dist `0.1.4` | **2** | `TOOLING_IDENTITY_MISMATCH_RFC8785` | **0** |
| **E1-NC02** `--strict` | module `0.1.4`, dist `9.9.9` | **2** | `TOOLING_IDENTITY_MISMATCH_RFC8785_DIST` | **0** |

Verbatim rejection lines:

```
# PREFLIGHT OWNERSHIP FAIL: TOOLING_UNVERIFIED: TOOLING_IDENTITY_MISMATCH_RFC8785: imported rfc8785 module version '9.9.9' != pinned '0.1.4'
# PREFLIGHT OWNERSHIP FAIL: TOOLING_UNVERIFIED: TOOLING_IDENTITY_MISMATCH_RFC8785_DIST: installed rfc8785 distribution version '9.9.9' != pinned '0.1.4'
```

Both negatives terminated **at the entry boundary** (`no acceptance suite executed`), before any
suite. In each negative the traced process tree consists of exactly **two** execve records — the
runner entry and one identity probe — and nothing else: no node, no canonicalizer, no F01 vector
verifier, no suite.

**E1-POS is a gate-only control.** It is *not* an aggregate execution and is not described as one;
the `--preflight-only` line (`no acceptance suite executed`) is itself part of the acceptance.

### Signature distinctness

The oracle is **exact token equality**. `TOOLING_IDENTITY_MISMATCH_RFC8785` is a literal prefix
substring of `TOOLING_IDENTITY_MISMATCH_RFC8785_DIST`, so every control declares the *other* signature
as a forbidden token and the evaluator requires its absence. E1-NC01 shows no `_DIST` token;
E1-NC02 shows no bare module token. Substring matching is never used as an oracle.

## 6. No-dispatch evidence — method and limitations

`strace`, `ltrace` and `bpftrace` are **absent** in this environment. Rather than inferring counts from
missing output, a purpose-built `ptrace(2)` execve observer was compiled (`exec_tracer.c`, `gcc -O1`)
and the CLI was launched under it inside the isolated namespace, following forks/clones/vforks at any
depth (`PTRACE_O_TRACEFORK|TRACEVFORK|TRACECLONE|TRACEEXEC|TRACESYSGOOD|EXITKILL`). Dispatch is decided
by **exact basename equality** of argv entries against the F01 markers. The tracer propagates the
CLI's own exit status (verified 0/2/7 exact), so no exit code is ever the tracer's.

Limitations, stated plainly: the observation covers the traced tree only; it records execve
*attempts*, not their completion; and it cannot see in-process decisions that never `exec`. The gate
under test is a subprocess-launch gate, so `execve` is the relevant boundary and the claim is scoped
to dispatch (`e1-no-dispatch-method-and-limitations.txt`).

## 7. Isolation

All three controls ran under `unshare -Urn` — `userns user:[4026532084]`, `netns net:[4026532085]`,
interfaces `lo` only, route count 0. Network and DNS denial were mandatory **pre-probes that gate
execution** (14/14 passed) and were re-verified **after** the run (post-probes pass). Denial was
confirmed in a grandchild (`GRANDCHILD_DENIED 101`), and a control run *outside* isolation confirms the
denial is real (`UNISOLATED=REACHABLE`). Each CLI wrote to its own stdout/stderr files, with no
pipeline and no `tee`; exits were captured immediately. A negative control's exit 2 is treated as
success, not harness failure. The enclosing harness exited **0**; it exits nonzero on any unexpected
result, signature, probe or logging failure (demonstrated in this checkpoint: it returned 13 twice
before the controls were correct).

## 8. Negative-control mutation integrity

Each disposable root was proven byte-identical to the pristine installation *before* mutation, then
mutated on exactly one field:

* **NC01** — `rfc8785/__init__.py`: `__version__ = "0.1.4"` → `"9.9.9"` (496 → 496 B, 1 occurrence).
* **NC02** — `rfc8785-0.1.4.dist-info/METADATA`: `Version: 0.1.4` → `Version: 9.9.9` (3379 → 3379 B, 1 occurrence).

After mutation each root differs from pristine in **exactly one path**, and the two identities were
measured **separately**: NC01 = module `9.9.9` / dist `0.1.4`; NC02 = module `0.1.4` / dist `9.9.9`.
Containment, manifest and canonicalizer were preserved in both.

## 9. Integrity and checksums

Executable identity unchanged before/after (`9243347` / `a35e33e8a850db4b0b92f917860388527ae973e9`,
clean, branch intact); no protected database opened or migrated; no tracked byte changed. The only
worktree side effect is `__pycache__/`, which is `.gitignore`-matched, invisible to `git status`, and
changes no tracked byte.

* CP01 `SHA256SUMS`: **16/16 OK**, exit 0 (verified from the manifest-relative directory).
* R1 `SHA256SUMS`: **24/24 OK**, exit 0, verified in the publication checkout because R1 evidence
  postdates the execution subject.

No manifest was edited and no hash was forced.

## 10. Harness authority qualification (recorded requirement)

The historical R1 wrapper is **not** a reusable fail-closed authority. This E1 harness is
purpose-built for these three controls and is not offered as a general wrapper. The standing future
requirement is recorded verbatim:

```
A5_R1_Q02_REUSABLE_WRAPPER_FAIL_CLOSED_REQUIRED_BEFORE_REUSE
```

with these obligations before any reuse: no aggregate after failed pre-isolation checks; nonzero on
post-run reachability; propagate probe/logging/producer failures; and causal tests of those paths.

## 11. Defects found and corrected inside this checkpoint (harness only)

All were in harness code, and each was caught by the harness's own fail-closed behavior or
self-tests — never by accepting a wrong result:

1. Tracer returned its own exit status instead of the CLI's → fixed, verified 0/2/7 exact.
2. Backend argument was the checkout root instead of `R` → fixed; the gate rejected it with `ENTRY_PATH_BINDING_MISMATCH`, which is correct gate behavior.
3. The first two control runs used **unmutated** roots, so the negatives legitimately passed → the mutation step was missing; after applying single-field mutations both negatives reject with the exact signatures.
4. Evaluator self-tests found: fixtured tracer frame mismatch, full-path vs basename matching, and a stale-log fixture; all fixed and the 7-case sensitivity suite now passes (`e1-harness-self-tests.json`).

## 12. Scope and changed paths

Additive evidence only, under `R/docs/M3/parallel/A5/a5-cp01-r1-e1/`. No existing file modified; the
executable, tooling implementation, A4 manifest, CP01 evidence and R1 evidence are byte-untouched.
The harness is published as an attributed record, not as reusable production tooling.

## 13. Status

* `A5_R1_Q02_REUSABLE_WRAPPER_FAIL_CLOSED_REQUIRED_BEFORE_REUSE` — recorded above.
* `A5_FINAL_ACCEPTANCE=PENDING_INDEPENDENT_REVIEW`
* `A4_INT_01_CLOSURE=PENDING_CENTRAL_ACCEPTANCE`

**Recommendation:** all three E1 controls behaved as required on the exact executable, with distinct
exact-token signatures and observed zero F01 dispatch, so this checkpoint supports **final A5
acceptance and freeze** — but it does not declare it. No merge, PR, deploy, physical actuation or DB
operation was performed, and no further checkpoint (including A5-CP02) was started.
