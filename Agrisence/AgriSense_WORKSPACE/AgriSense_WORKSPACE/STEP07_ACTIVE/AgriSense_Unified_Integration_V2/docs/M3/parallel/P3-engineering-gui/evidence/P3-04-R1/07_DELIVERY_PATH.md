# P3-04-R1 — Delivery-path verification

## Authoritative guide

| Path | Role | Bytes |
| --- | --- | --- |
| `docs/M3/parallel/P3-engineering-gui/ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md` | Authoritative delivery-tree copy | 21,247 |
| `engineering_gui/ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md` | Portable copy for the standalone package | 21,247 |

Parity check:

```bash
cd engineering_gui
node tests/checkGuideParity.mjs
```

```text
guide parity OK: 21247 bytes
```

The check compares the two buffers with `Buffer.equals` and exits non-zero on
any difference. In a standalone extraction that lacks the documentation tree it
prints an explicit "not applicable" line rather than silently passing; the
authoritative copy is always the one under `docs/M3/parallel/P3-engineering-gui/`.

## Link reconciliation

* `P3_04_DELIVERY_REPORT.md` lists the authoritative path first and describes
  the UI-package copy as a byte-identical portable copy verified by
  `tests/checkGuideParity.mjs`.
* `STATUS.md` (P3-04 section and the P3-04-R1 section) names the authoritative
  path; the historical P3-04 changelog entry that first introduced the guide
  under `engineering_gui/` is preserved as history.
* `CHANGELOG.md` gained a `P3-04-R1` section recording the relocation.
* `engineering_gui/README.md` continues to link the portable copy that ships
  with the standalone package.
* `STATUS.json` lists the authoritative path in the F07 disposition.

## Status correction

Before: `STATUS.json` carried `checkpoint = P3-04_DELIVERY_PACKAGE` and a
`next_action` that cited a P3-03 candidate review boundary and stated that
P3-04 acceptance was unauthorized.

After:

* `checkpoint = P3-04-R1_FINITE_CLOSEOUT_CORRECTIONS`
* `revision_disposition = P3_04_R1_FINITE_CLOSEOUT_CORRECTIONS_APPLIED`
* `production_ready = false`
* `next_action = Independent P3 closeout review; real-browser qualification
  remains NOT_RUN pending an approved browser environment.`

`lane_accepted` and `project_accepted` remain `false`; no acceptance claim is
made anywhere in the R1 evidence.

## Manifest

`HANDOFF_MANIFEST.json` excludes itself from its own coverage (its hash would
otherwise depend on its own content). All other delivery-root files and all
`engineering_gui/` source files are listed with recomputed byte counts and
SHA-256 digests; `subject_commit` remains `null` so no containing commit embeds
its own identifier. The manifest was recomputed after the R1 edits, and the
structural validator's manifest-coverage and digest checks are re-run against
the final bytes.
