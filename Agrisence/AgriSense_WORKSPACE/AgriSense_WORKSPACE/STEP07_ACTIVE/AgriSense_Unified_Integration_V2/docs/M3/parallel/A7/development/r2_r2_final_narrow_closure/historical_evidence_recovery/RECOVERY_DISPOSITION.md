# Historical evidence recovery — finite disposition (assignment §8)

This is a **finite** disposition: inspection happened once, at entry, before any source engineering
or runtime construction. No further recovery cycle will run after this file, per Central §9.

## 1. What was inspected

| Location class | Probe | Result |
|---|---|---|
| previous corrective checkout `/home/user/a7r2r1/repo` | `test -e` | **ABSENT** |
| previous scratch root files (16 probed: `runtime_root_path.txt`, `qualification.txt`, `preconditions.txt`, `candidate.txt`, `previous_controls.json`, `run_focused.sh`, `a7_publish_gate.sh`, all `gate_*.txt`, all `domain_*.txt`) | `test -e` each | **16/16 ABSENT** |
| previous runtime roots `/tmp/a7r2r1-rt.*` | glob | **ABSENT** |
| previous run roots `/tmp/a7r2r1-run.*` | glob | **ABSENT** |
| `/tmp/a7cp01_root_path`, `/tmp/a7cp01.*`, `/tmp/a7-r2.*` | `test -e` / glob | **ABSENT** |
| assigned checkout `/home/user/Agrisence` (anomalous) | inspected only | PRESENT, HEAD `d57dfd05`, 87 untracked — **not touched** |

Probe transcript: `survival_probe.txt` (verbatim, with exit codes).

Nothing outside these previously assigned locations was searched. No owner location was scanned.

## 2. What genuinely survives, and where

Every surviving original item listed below is a **tracked, committed artifact** in the previous
checkpoint's evidence package (`development/r2_r1_bounded_residual_correction/corrective_execution/`),
verified by digest in `ENTRY_AND_PRESERVATION.md` §4:

| Surviving artifact | Contents retained |
|---|---|
| `qualification.txt` | version lines, build flags excerpt, per-step exit count, ELF/SONAME/linkage, private library resolution, complete 12-distribution inventory, import locations, private-namespace capability, namespace identities |
| `preconditions.txt` | assigned root, realpath, symlink status, owner/euid, mode, architecture, kernel, cpu, memory, disk, compiler, make, python, `unshare` capability, UTC |
| `runtime_identity.json` | sanitized runtime identity (published derivative) |
| `domain_b_inventory.txt` | complete 673-entry inventory with symlink targets |
| `runtime_pre.txt` / `runtime_post.txt` | Domain A/B/C pre and post values |
| `repository_pre.txt` / `repository_post.txt` | repo head/tree/parent/status/utc pre and post |
| `isolation_pre.txt` / `isolation_post.txt` | namespace identities, interfaces, addresses, routes, listeners, surviving processes |
| `controls.json` | full structured control records for all 9 executed controls |
| `pytest.txt` | original pytest transcript, 9 passed, 11.97 s |
| `evidence/*.json` | G01, G01b, G02 matrix+summary+CSV, G03A/B/C, G04 policy+inventory+summary |
| `publication_gate/gate_stage1_pre.txt` … `gate_final_pre.txt` | four push-gate transcripts |

Additionally, all four corrective attempts' failure evidence survives
(`attempt_01_failed/` … `attempt_03_failed/`), each with its own pytest output, controls, isolation,
repo/runtime pre-post records and the preserved raw journals for the two attempts whose journals
mattered causally.

## 3. What does not survive, and the explicit inventory

Eleven artifacts are inventoried in `unavailable_artifacts.json`, each with description, original
location, provenance, actual inspection result and exit, survival status, published corroboration and
remaining limitation. Summary:

```
ABSENT (original bytes or raw transcript)        11
RECONSTRUCTED FOR HISTORY                         0
RE-RUN TO REGENERATE A HISTORICAL TRANSCRIPT      0
```

No historical measurement was reconstructed, no command was re-run to fabricate a transcript, and no
runtime was rebuilt for the purpose of evidence recovery. Where an original is gone, the disposition
says so and names what survives instead.

## 4. Honest limits of the surviving record

* Raw boundary journals for the accepted 9-test run are gone; only screened structured observations
  derived from them survive. Per-record duplicate tracing is therefore impossible.
* Continuous process accounting is gone; only pre/post listener and process snapshots survive.
* Three of the seven previous push gates were never copied into the evidence package and are
  unrecoverable; the other four are published.
* The unsanitized Domain A preimage is gone; Domain A is therefore not independently recomputable
  (see `DIGEST_DOMAIN_RECONCILIATION.md` §2).

These limits are recorded rather than papered over, and they do not block the corrective work: every
claim this checkpoint makes about new behaviour is backed by evidence produced and published inside
this assignment.
