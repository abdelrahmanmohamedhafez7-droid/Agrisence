# A3-CP01-R1 — F01 Historical Preservation Inventory

This document is part of the **preservation-only** commit (R1-P1). It records the
original CP01 evidence, why five manifested files were absent from the published tree,
and the verification of every preserved original. No raw record here was edited,
regenerated or retro-fitted with an execution header.

---

## 1. The F01 finding as confirmed

The published CP01 manifest (`evidence-manifest.cp01-historical.sha256`, 31 entries) was
produced with a filesystem walk (`find … -print0 | sort -z | xargs -0 sha256sum`) that
does not consult Git ignore rules. `git add` **did** — so five members were silently
never added, while being counted as manifested.

Read-only diagnosis (`git check-ignore -v`):

```
$ git check-ignore -v docs/M3/parallel/A3/evidence/logs/controls-final.log
…/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/.gitignore:8:logs/	docs/M3/parallel/A3/evidence/logs/controls-final.log
```

Two backend-root `.gitignore` rules are involved:

```
line  8: logs/     → matches the A3 evidence *directory* docs/M3/parallel/A3/evidence/logs/
line 12: *.log     → matches every log file anywhere, including evidence/historical/*.log
```

Both are unanchored, so both reach into A3-owned evidence paths. `logs/` explains why the
whole `evidence/logs/` directory showed as `!!` under `git status --ignored`; `*.log`
(this was discovered while staging the preservation commit) explains why `*.log` files
under any A3 directory are also ignored even when the directory itself is not.
`.txt`/`.json`/`.xml` records are unaffected.

Exact discrepancy, measured:

```
published manifest entries ............ 31
manifest members present in HEAD tree .. 26   (31 − 5)
tracked files under docs/M3/parallel/A3/ 27   (26 + the manifest itself)
```

This confirms the reviewers' finding exactly, and confirms that **no original record was
lost** — the five files existed in the working tree and in `$A3_ROOT/logs` throughout.

## 2. The five previously unpublished originals — recovered and verified

Each surviving original was located in the A3 checkout and cross-checked against its own
previously recorded SHA-256 in the historical manifest. **5/5 verified byte-identical**;
they are now force-added (explicitly staged, see §5) unchanged.

| Manifest path | Bytes | SHA-256 | Matches historical manifest |
|---|---|---|---|
| `evidence/logs/controls-final.log` | 8337 | `cef03684048cdced1c972e24a77956bf6e020de50332097ff84fa97041ba0ed6` | **YES** |
| `evidence/logs/full-regression-final.log` | 11356 | `2b86e83164a466f677d7171d35dfbfb5c103d0b205e487977c2b4a79a7c853e0` | **YES** |
| `evidence/logs/inference-final.log` | 4055 | `3f3c0f3f08f10ad6ba34d6485e8c7e7f1d65f678b21265f97bb2f004473c989e` | **YES** |
| `evidence/logs/runtime-build-conclusion.txt` | 2913 | `452d7b0dab74edde369d9ac465f7a9ab71490ec5f9cd07bda5b455eec3396ca4` | **YES** |
| `evidence/logs/serve-final.log` | 3740 | `441084ac1daba43dc60b4f78aa05471a52c1a5c889308b1e408c56a6c29d2fdc` | **YES** |

Locations checked for these records: (a) the checkout working tree (`git status --ignored`),
(b) `$A3_ROOT/logs/`, (c) `$A3_ROOT/evidence/`, (d) `git ls-tree` of `HEAD`. The originals
were present in (a) and (b); nothing had to be recovered from elsewhere and no digest had
to be reconciled.

## 3. Additional original intermediate records now preserved (newly published)

These are **surviving originals** from `$A3_ROOT/logs/`, copied byte-for-byte (verified by
`cp -p` then re-hashing). They are preserved because the R1 authorization requires honest
retention of the failed and intermediate attempts; they were previously only ephemeral.

| Path (`evidence/historical/…`) | Bytes | SHA-256 | Provenance and observed content |
|---|---|---|---|
| `a3-build-env.sh` | 893 | `4bef41d095b9367e29d6a52d9f84da15d2a3bc390b42cea270732bd9cc9878da` | Exact environment export script used for every A3 runtime invocation (`LD_LIBRARY_PATH`, caches, thread caps, `YOLO_AUTOINSTALL=False`, `CUDA_VISIBLE_DEVICES=-1`). |
| `a3-fetch-archives.sh` | 1364 | `13bf695cded796825169832de3ee9c50bcf9516e79cdac9a67ff93ae16dae98a` | Cold archive fetch script with the 11 URLs and pinned digests. |
| `a3-integrity.sh` | 4596 | `614262eaac76e557a539be765351005ab53be277d613abadbc56467b9c67a0d8` | Read-only 10-section integrity snapshot script used for the before/after protected-state records. |
| `a3-run-build.sh` | 509 | `63aef6d150940a1a7fd4abadec4134977355eae2bd339089a23fa52f47435246` | Wrapper that invoked the immutable R12 `runtime.sh --build` and captured `BUILD_EXIT`. |
| `archive-fetch.log` | 13192 | `88e44f4bfa8ebfe380844cf850fdc1a0cf627e1be7192f910f5ed51858dc9f7a` | Cold archive acquisition transcript (11 codeload URLs, HTTP 200, SHA-256 verification). |
| `controls-run1-partial-fail.log` | 8171 | `325124952117466b439faa27f8c98b12b52e63fb4a293a8af5cba12cf871ea1f` | Control suite intermediate run 1: `A3_CONTROLS=FAIL`, 33/38 controls passed; guard `.pth` baseline and pre-gate tripwire ordering defects. Preserved verbatim. |
| `controls-run2-pre-final.log` | 8337 | `f6f217852ff88728de3b3ea437416e94100701efbd32cc6f4947fed3bcef778b` | Control suite intermediate run 2: `A3_CONTROLS=PASS`, 38/38 (pre-final control set, before the 39th control was added). |
| `full-regression-initial-cp01.log` | 340276 | `be8dbab607d285a279f7b4a396a5f5a8ea791f24130c39a3650648ee55ab0938` | Initial CP01 full regression: `328 failed, 5868 passed, 1 skipped, 1 warning in 260.47s`, every failure `SnapshotRejected('sandbox must be a private owned directory below /tmp')` — the harness TMPDIR defect. Preserved verbatim. |
| `inference-run1-fail.log` | 5604 | `869b410be019ed0cf6349b4d78dce5ee5855e1c3c26fac13d0b45dcb6c8d7d68` | Inference run 1 failure: `ModuleNotFoundError: No module named 'common'` from importing `agrisense.rule5_guidance` directly; child exit 1. Preserved verbatim. |
| `inference-run2.log` | 4055 | `b47cbc46572c6fe7344cd1d03eac7b06a23348059f902e82b598660f573b4361` | Inference run 2 (child exit 0) after switching to `rules_bridge.evaluate_rule(5, …)`. |
| `inference-run3.log` | 4055 | `5dbf7eb086dc02f8bb94220a2f8a3a780e5500cda5324887df36c05a5a6ebf1f` | Inference run 3 (child exit 0), metadata-walk correction. |
| `inference-run4.log` | 4055 | `d161ab6cb7eb180212359a174f711bbc06320864bed55697a1c9d3656a006966` | Inference run 4 (child exit 0), tomato climate digests added from `M3_B_RUNTIME_REPRODUCIBILITY.md` §2. |
| `runtime-native-build.log` | 2596041 | `5759fbad3b4156c8c6b403e520f4247465c05f75cb1b186f80f972dff6909025` | Native build transcript ($A3_ROOT/logs/runtime-build.log): BUILD_START=2026-12-01T18:44:27Z … BUILD_EXIT=0, closing identity line and `LOCAL_RUNTIME_PREFLIGHT=PASS`. Original A3-02 build record. |
| `serve-run1-fail.log` | 8153 | `715147e21eba487b4c99dd3a6e801d7af4462529e20bfdfe519b2af3c5116879` | Backend driver run 1: `urllib.error.URLError: <urlopen error [Errno 111] Connection refused>` treated as a crash; child exit 1. |
| `serve-run2-fail.log` | 3740 | `08f081a7d0e81e9249e1bd14933f4487477e000ca9a85c085195e65f5a46f494` | Backend driver run 2: phase 1 passed, phase 2 restart failed closed; child exit 1. |
| `serve-run3.log` | 3740 | `b89b1c95f6efeb151ddd896dc37ad107695fdb033241ee79da2b72bc7d608504` | Backend driver run 3: child exit 0 (restart passed; `restart_probes` not yet recorded). |
| `serve-run4.log` | 3740 | `213cefdf988e32f7e7d9183966e2f63fafec2804f0ef9b9049ecefeb1b4b794c` | Backend driver run 4: child exit 0 (inode/`same_file_identity` recording added). |

Copy verification: each file above was compared to its `$A3_ROOT/logs` source by SHA-256
after copying (`cp -p` preserves mode and mtime). Recorded digests are of the published
bytes.

**Nothing was reconstructed.** In particular there is **no** substitute for a missing log,
and no log was re-run to "re-create" a historical result.

## 4. Historical identity records retained unchanged

| Item | Identity |
|---|---|
| Historical CP01 manifest (immutable record) | `docs/M3/parallel/A3/evidence-manifest.cp01-historical.sha256`, 31 entries, file digest `6dc018e0dc81f14f8f0a3674b22816be8d71f0759fc39ca23f40699ad652ede4` |
| Historical before-execution integrity snapshot | `evidence/integrity-before.txt`, captured at HEAD `fecbd84d78f0ea01f12378301fb65aa262f05f01` |
| Historical after-execution integrity snapshot | `evidence/integrity-after.txt`, captured at HEAD `044d915ee1c410c42b949534e7a6452712ab4e48` |
| Historical full-regression JUnit | `evidence/execution/junit-full-regression.xml` (888 KB, 6197 testcases, 0 failures, 0 errors, 1 skipped) — retained unchanged |
| Historical wrapper JSON records | `evidence/execution/wrapper-final-*.json` — retained unchanged |
| Historical tested executable | `044d915ee1c410c42b949534e7a6452712ab4e48`, tree `f8cce4e5be7659a76f0f35b898597709fe5ab6f7` |

The historical manifest is preserved **verbatim as an immutable record** and is *not*
rewritten. The live `evidence-manifest.sha256` is the R1 manifest of the verified set; the
two are deliberately distinct files so that the historical claim remains auditable exactly
as published.

## 5. Ignore-rule handling (explicit, reviewed, minimal)

* Shared `.gitignore` was **not** modified (out of scope).
* The five previously unpublished originals were staged with an explicit, named
  `git add -f` on the exact five paths — no wildcard, no directory force-add.
* The 13 `.log` intermediate records in `evidence/historical/` were likewise staged with a
  named `git add -f` over that directory's `*.log` members only (`.sh` members staged
  normally).
* No force-add was applied to any path outside the A3 evidence set, so no unrelated
  ignored file could enter the tree. Every staged blob was re-hashed from the index after
  staging (`git show :<path> | sha256sum`) and matched the working-tree bytes.
* Future additions under `evidence/logs/` or any `*.log` require the same explicit
  force-add. Recorded in `path-ownership-manifest.txt`.
* Every staged path was checked against the A3 ownership prefixes before committing
  (deny-by-default; see the R1 findings record).

## 6. Sensitivity scan

All preserved records and all A3 documents were scanned for private keys, cloud
credentials, `ghp_`/`sk-` style tokens and inline password assignments:

```
grep -rIl -E 'BEGIN (RSA|OPENSSH|EC|PGP) PRIVATE KEY|aws_secret|ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}' \
     $A3_ROOT/logs $A3_ROOT/evidence docs/M3/parallel/A3
→ no matches
```

No credentials, tokens, databases, model copies, virtual environments, native binaries or
package caches are committed. The only large artifact is the 2.6 MB native build
transcript, which is original execution evidence.

## 7. Remaining limitations

1. The ignored-directory defect means the **CP01 review was conducted against a tree that
   was missing five manifested logs**. That gap is now closed, but the historical review
   conclusion cannot be retroactively re-derived from them.
2. Only records still present in `$A3_ROOT/logs` at R1 start could be preserved. Any file
   already deleted by an earlier pruning step is gone; none of the manifest members fell
   in that category (verified by digest match above).
3. `evidence/logs/` remains ignored by the shared rule; future additions there require the
   same explicit `git add -f`. This is documented in the path-ownership manifest.
