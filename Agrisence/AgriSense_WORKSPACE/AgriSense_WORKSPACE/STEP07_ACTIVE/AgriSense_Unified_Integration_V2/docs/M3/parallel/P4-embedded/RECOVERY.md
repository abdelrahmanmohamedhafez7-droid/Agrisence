# Recovery — CP01 R2 partial, Central-managed publication

Stay on `arena/bfee799d-agrisence`; no push, branch creation/switch, destructive reset/clean/rebase, merge or PR. Write only this P4 delivery root. Source subject `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`; latest entry verified this execution `cdcf79f4e85a6e7c777627f98237e9f67e5d0218` (tree `59ca2c641967c523a8411930b8ae7bc8bc06c464`, parent `44f494c0453933623e539d6cb31fffcefe84a1ae`).

## Verify before resuming

```sh
git status --porcelain=v1 -uall
git branch --show-current
git rev-parse HEAD HEAD^{tree}
git ls-remote --heads origin
git fetch origin refs/heads/parallel/p4-embedded-handoff
git show -s --format='%H %T %P' FETCH_HEAD
git merge-base --is-ancestor ad0ee98dfd76346f7e0e341b0558d8a023cf08d3 FETCH_HEAD
git diff --name-only ad0ee98dfd76346f7e0e341b0558d8a023cf08d3 FETCH_HEAD
```

Read STATUS.md/STATUS.json and verify all manifest sizes/SHA-256 against committed bytes. Inspect any newer published delta/status before applying anything. Preserve unexpected local changes. The R2 entry record shows how the exact Central-only corrections were applied with git apply --check after full P4-only delta verification. Local candidate may have different ancestry than Central but patches must reproduce exact whole tree.

## Completed, not to redo blindly

Published manifest 18/18 and entry identities verified; Central corrections synchronized. Prior CP01 failure and Central archive preserved. Selected semantic ranges and material A4 conflicts documented; 26 BOM components/additional sections round-trip verified. New checks: 518 F01 +58 interface/verifier +41 managed ingress =617 pytest passes; exact A4 reference runner 108/69/9 matched. No broker, physical or canonical runtime qualification.

## Environment recovery

```sh
python -m venv /tmp/p4-cp01-r2-venv
/tmp/p4-cp01-r2-venv/bin/python -m pip install -r <backend>/requirements-contract-tests.txt
```

Use actual backend path from source inventory. Environment JSON records exact direct pins and resolved transitive freeze; do not use it as an A3 runtime claim. Test result JSON records exact executable, commands, working directory and outputs. PYTHONDONTWRITEBYTECODE=1 and pytest -p no:cacheprovider used. Set AGRISENSE_DB_PATH to a private isolated path **before** any possible api.app import; ingress tests use their own tmp_path stores. Do not repair unrelated native dependencies.

## Reproducible next work

NEXT_ACTION=P4_CP01_REMAINING_OBLIGATIONS. Follow precise STATUS.json remaining items: full source/effect/config audit, scientific/profile/freshness vocabulary, actual workflow routing, complete plans/historical evidence and A4 fixture reconciliation. Material findings have path/blob/symbol/ranges; do not promote unreviewed files or indexed pins to semantic verification. `tools/build_cp01_r2_evidence.py` rebuilds the reviewed subset only, not an acceptance gate; rebuild may replace manual extensions, so inspect before reuse.

Central-managed publication: after local scoped commit, export git diff --binary --full-index from verified published entry and separately from immutable base to final HEAD. Verify both using isolated GIT_INDEX_FILE: read-tree <start>, git apply --cached --check, git apply --cached, write-tree == final HEAD tree. Never put containing commit SHA or its own patch hash into committed artifacts. Refresh manifest last. Return full commit/tree/parent, patch sizes/SHA and actual exports to Independent Central. CP02 remains prohibited.
