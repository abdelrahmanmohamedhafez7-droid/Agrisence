# Team verification and recovery

## PATH A — standalone package (Python standard library)

Extract AgriSense_Embedded_Handoff_v0.1.0.zip to an empty directory, open START_HERE.md, and run from its root:

```sh
python3 tools/verify_team_handoff.py --root . --results /tmp/team-integrity-results.json
python3 tools/verify_team_handoff.py --root . --negative-controls --results /tmp/team-controls.json
```

Use a result path outside the package: adding it inside correctly fails exact coverage on a later run. Default mode requires neither Git, RFC8785 nor repository/source objects, hardware, broker or backend. It verifies package bytes/JSON/vector/source metadata/guide/traceability/templates/gates only. It does not execute schemas, strict F01 parsing, the 91 CP06 tests, firmware, or physical tests. Exit 1 means failed integrity; no silent skipping. Preserve the exported receipt to authenticate manifest/archive hashes out of band; a mutable self-manifest is not a signature.

## PATH B — repository-backed development

Obtain the official repository at accepted entry f403a7cc9792388277b1a115dd1da71939e3a851 (or a separately reviewed descendant). Its CP06 candidate 88c47eed98739187139fa3bf178f707df8e50f29 has the same tree as original local 003a6eadb23c77f359518a2faeb9f3e550653850, not the same ancestry. Never rewrite one identity into the other.

The accepted tools require immutable BASE ad0ee98dfd76346f7e0e341b0558d8a023cf08d3, CP05 entry ace3699447c407981b04b54a3f88ece5f962dd09 and original local R1 02b357f066d7eaf0fe49b4f5da11033a8f035391 / R2 76012aebc853ca05cfb214b81419173082c93cff. Full official ancestry supplies BASE/CP05; original local objects are not assumed remotely available. The default COMPLETE package includes the required exact R2 ancestry closure since BASE, 799709 bytes, not a new branch publication. It carries R1 and R2 needed by the accepted history checks; R3 object itself is not a required history-check input. Bundle metadata and archive hashes identify its exact bytes.

In a separate team repository clone with BASE available, verify and import only object availability (FETCH_HEAD, no branch advance):

```sh
git bundle verify /path/to/provenance/CP06_required_provenance.bundle
git fetch /path/to/provenance/CP06_required_provenance.bundle HEAD
git cat-file -e 02b357f066d7eaf0fe49b4f5da11033a8f035391^{commit}
git cat-file -e 76012aebc853ca05cfb214b81419173082c93cff^{commit}
```

These are eventual team recovery instructions, not owner-side work required to preserve this candidate. Verify bundle/receipt hashes before import. No force, branch switch or arbitrary remote write is required. Byte equality alone is not restoration of Git objects. Without the bundle, unavailable historical checks correctly remain BLOCKED; standalone history-index integrity is a separate weaker claim.

Create an isolated Python 3.11 environment with rfc8785==0.1.4 from conformance/CP06_REQUIREMENTS.txt; use its explicit executable. The old /tmp/cp02-venv path is an observation, never a portable requirement. From the original repository root run the unchanged accepted conformance/verify_p4_development_package.py at the P4-embedded path. Do not run relocated copies expecting repository layout to exist. It loads actual pinned BASE iot/f01_contracts.py and checks worktree bytes; no mock parser substitution. Missing Git/context/object/source/library blocks; source mismatch and real whitespace finding fail. Aggregate exits: failed1; blocked-only2; all-pass0.

The required complete-package bundle was verified and fetched in a new bare scratch repository with BASE prerequisite, proving exact R1/R2 availability. Full historical fixture execution in an unrelated new developer machine is not claimed. Current accepted CP06 results are reused (Arena91/17/11, Central20 and isolated5pass/86blocked); CP07 does not sum or rerun them for counts. Team target build/vector/memory/device/physical qualification remains future and separately approved.

## R2 durable complete-package assembly and degraded mode

The publication candidate stores only text-safe Base64 chunks under `handoff/provenance_transport/`, with ordered per-chunk hashes and exact decoded identity. From a published source snapshot, the CP07 assembler reconstructs these bytes by default without any original temporary bundle. It fails closed on absent/changed chunks or unexpected decoded identity. No Base64 chunks are copied into the team ZIP.

```sh
python3 handoff/tools/build_team_package.py --output /tmp/team-complete --zip /tmp/team-complete.zip
python3 handoff/tools/restore_provenance_bundle.py --output /tmp/recovered-provenance.bundle
```

Paths above are from the P4 source directory, not the extracted team ZIP. Outputs must be external, new/empty locations. The bundle SHA256 is `82129bd14a2b2d5620faef1005aebda1d165908e49f4990bb4a6825c9c4da9a2`; exact size is 799709 bytes. Its prerequisite is immutable BASE `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, export tip is original R2 `76012aebc853ca05cfb214b81419173082c93cff`, and original R1 is `02b357f066d7eaf0fe49b4f5da11033a8f035391`. The package includes `provenance/BUNDLE_DESCRIPTOR.json` recording that identity and prerequisite. PATH A verifies bytes and classification, never imports Git objects or executes CP06. Use actual Git commands above for PATH B. Missing prerequisites remain BLOCKED, not a pass.

Only explicit `--degraded-path-a-only` requests omit the bundle. Their archive root, `PACKAGE_VERSION.json` name, package class and descriptor are labeled `DEGRADED_PATH_A_ONLY`, never the complete release identity. Degraded packages provide integrity/guide review only, not complete historical object recovery. The restore tool in an extracted team ZIP does not have transport chunks: the included decoded bundle is the recovery artifact. Durable chunks belong to the publication source only. Ordinary package controls and the source-only decoder transport controls are separate finite populations; neither executes the accepted 91-check suite.
