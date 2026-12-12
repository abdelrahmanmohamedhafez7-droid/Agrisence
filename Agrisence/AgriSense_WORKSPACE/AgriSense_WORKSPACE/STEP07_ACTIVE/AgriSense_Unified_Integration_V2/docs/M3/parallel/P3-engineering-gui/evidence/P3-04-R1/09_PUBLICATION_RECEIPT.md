# P3-04-R1 — Publication receipt

This receipt records the publication of the R1 correction commit. It is written
after the push and therefore cannot contain its own commit identifier; the
identifier below refers to the commit that carries the corrections and this
receipt's siblings.

| Item | Value |
| --- | --- |
| Publication ref | `refs/heads/parallel/p3-engineering-gui` |
| Prior remote tip | `b75030a9861e92ba94b8c998ff69aa0db19bc95c` |
| Published commit | `0c333f02600512420fdfd71015bfc29c4e4b14cb` |
| Tree | `87cbe49d23d57e5cbb738c08d486b230191c640b` |
| Parent | `b75030a9861e92ba94b8c998ff69aa0db19bc95c` |
| Remote readback | `0c333f02600512420fdfd71015bfc29c4e4b14cb\trefs/heads/parallel/p3-engineering-gui` |

## Publication steps

```bash
git ls-remote origin refs/heads/parallel/p3-engineering-gui
# b75030a9861e92ba94b8c998ff69aa0db19bc95c	refs/heads/parallel/p3-engineering-gui

git push origin HEAD:refs/heads/parallel/p3-engineering-gui
# b75030a..0c333f0  HEAD -> parallel/p3-engineering-gui

git ls-remote origin refs/heads/parallel/p3-engineering-gui
# 0c333f02600512420fdfd71015bfc29c4e4b14cb	refs/heads/parallel/p3-engineering-gui

git fetch origin parallel/p3-engineering-gui
git rev-parse FETCH_HEAD^{tree} HEAD^{tree}
# 87cbe49d23d57e5cbb738c08d486b230191c640b  (both)
```

The push was a normal fast-forward from `b75030a` to `0c333f0`; no
force-push, no merge, no additional branch and no tag was created.

## Scope verification

`git diff --name-only b75030a9..0c333f0` contains only paths under
`docs/M3/parallel/P3-engineering-gui/` and `engineering_gui/`. No shared
backend source, production contract or out-of-scope file was touched. The
structural validator reports `committed_scope_vs_immutable_base` and
`committed_scope_vs_entry` as passing with no outside paths.

## Post-publication checks

* Structural validator against the published tree: 41/41 checks passed,
  including manifest entry digests, manifest completeness (manifest excludes
  itself), committed-delta scope and staged-delta scope.
* Worktree clean after publication; no generated `node_modules` or
  `playwright-report` content was committed.
* `subject_commit` in `HANDOFF_MANIFEST.json` remains `null`: no containing
  commit embeds its own SHA.

## Remaining state

Real-browser qualification remains `NOT_RUN`; see `08_REMAINING_BLOCKERS.md`.
The lane remains unaccepted (`lane_accepted=false`,
`project_accepted=false`, `production_ready=false`).
