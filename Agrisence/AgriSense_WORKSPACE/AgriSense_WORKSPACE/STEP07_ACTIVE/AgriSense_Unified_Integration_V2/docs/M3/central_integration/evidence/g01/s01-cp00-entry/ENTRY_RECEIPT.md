# S01-CP00 — Authenticated Entry and Session Binding Receipt

**Directive:** GC-S01 `G01_CENTRAL_ADOPTION_P5_AND_APPLICABLE_A6_AUTHORITY`
**Date:** 2026-12-17 (Africa/Cairo)
**Repository:** `abdelrahmanmohamedhafez7-droid/Agrisence`
**Status:** `ENTRY_VERIFIED=PASS` · read-only measurement, no mutation before this receipt

---

## 1. Repository and actual HEAD identity

Measured with actual Git commands at entry, before any write.

| Item | Actual value |
|---|---|
| Worktree root | `/home/user/Agrisence` |
| Remote (fetch/push) | `https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git` (no embedded credentials present) |
| Current branch | `arena/92fe256e-agrisence` |
| HEAD commit | `cf6ec59634987594c0a07ade0611f405cc4826ee` |
| HEAD tree | `2727536525311f11099ab219df8b12476f3cbcb0` |
| HEAD parent(s) | `ded6f2836a1badf4ac08207e147dd3adf8b0ef76` (single parent) |
| `git status --porcelain=v1` at entry | empty (clean worktree) |
| Ancestry | **full** — clone arrived shallow at depth 1, `git fetch --unshallow` succeeded; `git rev-list --count HEAD` = **812** |
| Object availability | parent `ded6f283`, `9e1b164f` (F05 tested executable), P5 and A6 refs all resolvable |

`EXPECTED_ENTRY_HEAD` in the directive (`cf6ec59634987594c0a07ade0611f405cc4826ee`) **equals the actual HEAD**. No unexpected advancement.

## 2. Execution-ref mapping (old → new)

The directive's preferred execution ref is safely usable, and Arena additionally allocated a managed ref for this session at the identical commit.

| Role | Ref | Commit | State |
|---|---|---|---|
| Preferred execution ref (directive) | `arena/803721a2-agrisence` | `cf6ec59634987594c0a07ade0611f405cc4826ee` | remote-verified, **unchanged, preserved** |
| **Active session execution ref** | `arena/92fe256e-agrisence` | `cf6ec59634987594c0a07ade0611f405cc4826ee` | Arena-allocated, same tree `27275365…` |
| Mapping | `arena/803721a2-agrisence@cf6ec596` → `arena/92fe256e-agrisence@cf6ec596` | — | **identical start commit; no rebase, no rewrite, no history change** |

- Immutable entry ancestry established: `cf6ec596` → parent `ded6f283` → `5c011eb7` (D60-R5 review) → accepted executable `9e1b164f`.
- The old execution ref is **not** updated, rewritten, or deleted by this session.
- `EXECUTION_REF_AUTHORIZED=PASS` — write authority is the current branch only.

## 3. Protected refs — verified unchanged at entry

| Ref | Directive expected | Actual (`git ls-remote`) | Verdict |
|---|---|---|---|
| `main` | `d80f903eb4d980c8e21d64447c31fc904f860a86` | `d80f903eb4d980c8e21d64447c31fc904f860a86` | **MATCH** |
| `arena/b7904c38-agrisence` (protected Central) | `3649cc69e16ecd49d80ca08a0bf806738a1f888f` | `3649cc69e16ecd49d80ca08a0bf806738a1f888f` | **MATCH** |

## 4. The 16 declared remote references — independently re-read

All sixteen were re-read with `git ls-remote --heads origin` and **all matched the directive exactly**:

| Ref | Verified HEAD | Ref | Verified HEAD |
|---|---|---|---|
| `arena/803721a2-agrisence` | `cf6ec596…` | `arena/f5cabea4-agrisence` | `5cc05996…` |
| `arena/b7904c38-agrisence` | `3649cc69…` | `parallel/p6-g03-camera-inference` | `d14cd7a4…` |
| `main` | `d80f903e…` | `arena/05177125-agrisence` | `d14cd7a4…` |
| `parallel/p1-runtime-recovery` | `ad830a79…` | `parallel/p7-g04-alerts-notifications` | `dbad70eb…` |
| `parallel/p2-flutter-handoff` | `671ed4c3…` | `arena/f1a30657-agrisence` | `dbad70eb…` |
| `parallel/p3-engineering-gui` | `e155d5a2…` | `parallel/p8-m5-release-preparation` | `566f06ab…` |
| `parallel/p4-embedded-handoff` | `916d80ad…` | `arena/21be6054-agrisence` | `566f06ab…` |
| `parallel/p5-g01-storage-auth` | `72f23bf9…` | `arena/2992a1da-agrisence` | `e6238be9…` |
| `arena/797cdd6a-agrisence` (A6) | `0b811b56…` | — | — |

No concurrent writer was detected: HEAD equals the expected entry head and the worktree was clean.

## 5. Independent F04/F05 comparison — reproduced

| Check | Directive claim | Actual | Verdict |
|---|---|---|---|
| `9e1b164f` → `cf6ec596` ahead/behind | 3 / 0 | `git rev-list --left-right --count` = **0 behind, 3 ahead** | **PASS** |
| Newly added files | exactly 3 documentation files | `42_D60_R5_INDEPENDENT_GENERAL_CENTRAL_REVIEW.md`, `43_D60_F05_OWNER_BOUNDED_ACCEPTANCE.md`, `44_FINAL_CURRENT_GENERAL_CENTRAL_HANDOFF_AND_GITHUB_PRESERVATION_AUDIT.md` — status `A` only | **PASS** |
| Executable changes | none | zero non-documentation paths in the range | **PASS** |

## 6. Evidence blob identities — verified

| Record | Expected blob | Actual blob | Verdict |
|---|---|---|---|
| `42_D60_R5_INDEPENDENT_GENERAL_CENTRAL_REVIEW.md` | `6048035e744ca09c3f9f6a9d60e6f01657446c26` | identical | **MATCH** |
| `43_D60_F05_OWNER_BOUNDED_ACCEPTANCE.md` | `35bb50163c22ec5899b31c0d01edf7ca7eca9f2c` | identical | **MATCH** |
| `44_FINAL_CURRENT_GENERAL_CENTRAL_HANDOFF…md` | `78ffd19f01c642f881f78fef7820039694ea71b5` | identical | **MATCH** |

## 7. Conserved source identities — verified, unmodified

| Subject | Expected | Actual | Verdict |
|---|---|---|---|
| `iot/f01_contracts.py` (frozen F01 v3) | `33b3d6330de56f6df14e97790a25e30c21a0f45f` | identical | **CONSERVED** |
| `docs/M3/OWNER_HARDWARE_INVENTORY_V2.json` (historical V2) | `fcd4ba2314a0c6f4c7cea2cb14d1d98d820bb1a3` | identical | **CONSERVED** |
| F05 tested executable `9e1b164f` | reachable | reachable | **CONSERVED** |
| F03/F04/F05 accepted source and evidence | per `43_*` | untouched by this checkpoint | **CONSERVED** |

## 8. Attachment byte verification — before import

All four supplied inputs were verified against the directive's expected SHA-256 **before** any import, and identified by content (uploads had normalized `.md` names for two `.md`/`.json` inputs — identity was established by exact bytes, not by filename).

| Attachment | Expected SHA-256 | Actual | Verdict |
|---|---|---|---|
| `AGRISENSE_SUCCESSOR_GENERAL_CENTRAL_MASTER_HANDOFF_V7_2026121629.md` | `31804653…4771602` | identical | **MATCH** |
| `AgriSense_Owner_Hardware_Catalog_V3_1.json` | `7ffc73d9…0ce7a7de` | identical | **MATCH** |
| `AgriSense_Hardware_V3_1_Backend_Alignment.md` | `cbc0ebc3…381388c7` | identical | **MATCH** |
| `AgriSense_Embedded_Practical_Coding_Guide_V2_1.md` | `8f312b97…6860ca052` | identical | **MATCH** |

No original bytes were reconstructed from excerpts.

## 9. Runtime survival — qualified native target did NOT survive

| Probe | Result |
|---|---|
| `/home/user/p1-runtime-d60r4a` | **MISSING** |
| `/home/user/p1-broker-d60r4a` | **MISSING** |
| `/home/user/p1-evidence-d60r4a` | **MISSING** |
| `python3.12` | **ABSENT** (host is CPython **3.11.2**) |
| `mosquitto` / `mosquitto_pub` | **ABSENT** (required 2.0.23) |
| `sqlite3` CLI | ABSENT (module present: SQLite **3.40.1**, required 3.50.4) |

Consequences recorded in `s01-cp03-a6-int-01/A6_INT_01_STATUS.md`:

- Historical qualified C13 identity `1d3207178a95280b40c31096c029d9d68eb3dd9364a0b302509d5b66e659d2a0` **cannot be reproduced on this host**.
- No C13 was forged, no A06 pin was dynamically repinned, and the 10/10 guard was **not** relaxed.
- Per directive §2, safe independent source/contract work continues; host-only results are attributed to their **actual** environment and are never represented as native qualification.

## 10. Entry disposition

```text
ENTRY_VERIFIED=PASS
EXECUTION_REF=arena/92fe256e-agrisence@cf6ec59634987594c0a07ade0611f405cc4826ee
EXECUTION_REF_AUTHORIZED=PASS
ENTRY_ANCESTRY=IMMUTABLE_FULL_812_COMMITS
F05_PRIOR_BOUNDED_ACCEPTANCE_PRESERVED=TRUE
PROTECTED_REFS_UNCHANGED=TRUE
ATTACHMENT_BYTES_VERIFIED=4/4_PASS
QUALIFIED_NATIVE_RUNTIME_SURVIVED=FALSE
WRITE_AUTHORITY=CURRENT_EXECUTION_BRANCH_ONLY
MERGE_AUTHORIZED=FALSE · FORCE_PUSH=PROHIBITED · DEPLOYMENT=NOT_AUTHORIZED
```
