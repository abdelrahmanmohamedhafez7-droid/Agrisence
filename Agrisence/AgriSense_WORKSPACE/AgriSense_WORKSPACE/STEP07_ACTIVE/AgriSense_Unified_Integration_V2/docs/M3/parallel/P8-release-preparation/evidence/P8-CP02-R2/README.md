# CP02-R2 evidence index

This directory contains only R2-local correction and validation evidence. The accepted CP01 record and the CP02-R1 raw evidence are preserved in their historical directories, byte-identically. No R2 formal acceptance is claimed.

Expected generated records:
- `configuration_register.json` — source/default/unknown/profile/rule index.
- `focused_tests.junit.xml`, `focused_tests.console.log`, and `focused_tests.command.txt` — exact Arena R2 focused run.
- `cp01_regression.junit.xml`, `cp01_regression.console.log`, and `cp01_regression.command.txt` — exact regression runner result.
- `runtime_observations.json` — read-only runtime/allocation/manifest observations; not qualification.
- `causal_controls.json` — disposable counterfactual guard-bypass assertions.
- `R2_EVIDENCE_MANIFEST.json` — immutable hashes/lengths of the R2 evidence records.
- `R2_EXECUTION_RECORD.json` — exact final test commands/results and summarized intermediate diagnostic failure causes.
- `INDEPENDENT_CENTRAL_TECHNICAL_ACCEPTANCE.md` — bounded Central technical disposition and review findings supplied under Directive 06; no raw Central logs are fabricated.
- `CP02_RECORD_RECONCILIATION.json` and `CP02_RECORD_INVENTORY_VALIDATION.log` — current 65-node unique inventory reconciliation and actual production inventory validation.
- `PROTECTED_REFS_BEFORE_CLOSEOUT.txt` — authenticated entry snapshot of protected parallel refs.
- `ACTIVE_MANIFEST_IDENTITY.json` — post-generation active handoff manifest digest and byte length.

Central review remains separate from Arena execution results. No Central review result is inferred by these local artifacts.
