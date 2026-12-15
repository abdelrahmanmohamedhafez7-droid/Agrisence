# P8 canonical source and test inventory — Directive 10

The authoritative machine-readable inventory is `SOURCE_INVENTORY.json`. It retains the 127 accepted CP01–CP03 nodes, adds the original eight CP04 documentation nodes and 18 Directive 10 controls (15 individually identifiable negatives and 3 causal controls), and preserves all 15 explicit test exclusions. Total current test population: **153 unique nodes**. Outcomes and exact IDs are in `evidence/P8-CP05-FINAL/FINAL_REGRESSION.json`; JUnit and command logs are adjacent.

The inventory verifier checks source Git-object identities against the recovered repository and validates the production repository identity. It does not imply whole-project correctness or acceptance. The Dec 11 master handoff authority is identified in the earlier CP02 evidence and hash-verified in the closeout record. Directive 10's canonical current-file manifest is `HANDOFF_MANIFEST.json`; its self-reference and separate post-generation identity receipt are the two justified exclusions. Derived Python bytecode/cache is excluded with an explicit reason; it is neither source nor test evidence.

The G01–G06 downstream gate definitions, J1–J6 journeys, MOD-01–12 executable matrix, M5-01–05 software-versus-Gate-FULL distinctions, external dependencies, and nonclaims are in `FINAL_CENTRAL_HANDOFF.md`. All integrated gates remain pending. No CP04/CP05 formal acceptance, M5, Gate SW/FULL, production, deployment, Central integration, or physical qualification is claimed.

Previous CP03/D09 markdown snapshot is preserved at `evidence/P8-CP05-FINAL/SOURCE_INVENTORY_PRE_D10.txt`; prior status snapshots are likewise retained there. Historical claims remain historical and are not deleted.
