# A4-CP00 Identity & Isolation Verification Evidence

- Lane: A4 | Checkpoint: A4-CP00 | Date: 2026-12-02 (UTC) | Executor: Arena session on branch `arena/ab4efc72-agrisence`
- Mode: READ-ONLY verification. No implementation writes, no pushes, no commits before mapping approval.

## Environment

- Workspace: `/home/user/Agrisence` (dedicated clone; `git rev-parse --show-toplevel` = `/home/user/Agrisence`)
- Tools: git 2.39.5, system Python 3.11.2 (no FastAPI importable; no ML runtime; none required for A4 prep)
- HOME `/home/user` contains only the clone and dotfiles; no shared caches, no other worktrees, no lane processes.

## Verified facts (actual command outputs)

| Check | Command | Result |
|---|---|---|
| Current branch | `git branch --show-current` | `arena/ab4efc72-agrisence` |
| Local HEAD | `git rev-parse HEAD` | `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` (subject: "Record partial S3 R12 review and exact regression") |
| Worktree clean | `git status --porcelain=v1 --untracked-files=all` | 0 lines; `git ls-files --others --exclude-standard` = 0; no `.git/index.lock` |
| Origin identity | `git remote -v` / `git config --get-regexp '^remote\.'` | `https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git` (no credentials in URL; authenticated access works) |
| Approved source branch on origin | `git ls-remote --heads origin refs/heads/parallel/integration-preparation` | `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` — exact equality with immutable baseline |
| Prescribed fetch | `git fetch origin parallel/integration-preparation` | OK; `.git/FETCH_HEAD` = `d57dfd05…` |
| Baseline ancestry | `git merge-base --is-ancestor d57dfd05… HEAD` | PASS (HEAD == baseline) |
| Ahead/behind | `git rev-list --left-right --count d57dfd05…HEAD` | `0	0` |
| Changed paths | `git diff --name-status d57dfd05…HEAD`; NUL-delimited count | empty; 0 |
| Tree identity | `git rev-parse HEAD^{tree}` vs baseline tree | both `cf71d1ce232ab7dec89c947be0c9bf8dddb3f1d6` |
| Execution branch on origin | `git ls-remote --heads origin refs/heads/arena/ab4efc72-agrisence` | ABSENT before this lane's first push — no other A4 executor |
| Active backend root | `test -d …/STEP07_ACTIVE/AgriSense_Unified_Integration_V2` | EXISTS; contains `api/app.py`, `api/unified_workflow.py`, `agrisense/api.py`, `contracts/f01`, all mandatory `docs/M3` sources |
| Frozen V3 SHA-256 | `sha256sum …/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md` | `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc` — MATCHES expectation |
| Frozen V4 SHA-256 | `sha256sum …/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` | `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d` — MATCHES expectation |
| A4 lane dir at baseline | `test -e docs/M3/parallel/A4` | ABSENT at baseline (created by this lane after approval) |
| Default branch not used | `git ls-remote origin refs/heads/main` | `d80f903e…` ≠ baseline; session not on main |

## Read-only lane observations (ls-remote only; nothing fetched into this worktree)

- A1 `arena/39adb68d-agrisence` @ `e65024224dfed46c129b3d499fe94fbb2aaa454c` — matches instruction-observed HEAD (2 Dec 2026). NOT fetched.
- A2 `arena/33eb9825-agrisence` @ `73075c2952d1fc4d42a82735e09a883f5443d150` — matches frozen evidence HEAD. NOT fetched.
- A3 `arena/eb780cb6-agrisence` @ `2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4` — matches frozen evidence HEAD. NOT fetched.
- `parallel/s4-disease-compatibility` @ `d57dfd05…` (baseline). Observational only.

## Mapping determination and approval

Arena auto-assigned execution branch `arena/ab4efc72-agrisence` (alternative-branch case per assignment §3).
It is content-identical to the approved source branch `parallel/integration-preparation` @ `d57dfd05…`
(0 ahead / 0 behind, zero changed paths, identical tree).

Mapping packet was returned to the owner/Central Engineering with `OWNER_MAPPING_APPROVAL=REQUIRED` and
`IMPLEMENTATION_WRITES=NOT_STARTED`. The owner selected **"Approve mapping — proceed"** in this session
(approval record: owner answer to question `a4_branch_mapping_approval`, 2026-12-02).

Approved mapping in effect:
- A4 execution branch: `arena/ab4efc72-agrisence` (pushes exclusively to `origin/arena/ab4efc72-agrisence`).
- Baseline for all source references: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`.
- Sole writable prefix: backend-relative `docs/M3/parallel/A4/` (deny-by-default everywhere else).

## Deny-by-default path ownership policy (established)

- WRITABLE (A4-exclusive): `docs/M3/parallel/A4/**` (backend-root-relative).
- READ-ONLY: every other path in the repository, including existing application source, shared API
  contracts, `contracts/f01/**`, production schemas, scientific artifacts, model registries, database
  services, existing tests, requirements, shared runtime scripts, frozen V3/V4 plans, progress docs,
  and all other lanes' directories.
- No production dependencies. No temporary files outside the lane directory. No shared caches or services.
- Enforcement: NUL-delimited `git diff --no-renames --name-only -z` / `git ls-files --others --exclude-standard -z`
  prefix check before every commit/push; never `git add .`; any unauthorized path = hard stop.
