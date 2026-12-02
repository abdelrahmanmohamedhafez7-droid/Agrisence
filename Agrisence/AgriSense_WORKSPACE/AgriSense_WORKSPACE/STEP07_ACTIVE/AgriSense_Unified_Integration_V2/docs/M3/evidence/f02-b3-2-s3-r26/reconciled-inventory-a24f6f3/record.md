# Reconciled inventory/source-binding focused controls

- Candidate `a24f6f335d1a80209e8b70bc3e70f7ceee8560e5`, tree `7f1f224e38dfa48df17b5c60d3fe027758ab9697`.
- Generator `--check` PASS; five source-callsite, condition-binding, fail-closed gate and prerequisite controls **5 passed, 33 warnings**. JUnit SHA-256 `25a28e90f39ac085f10d323c2352308844aa2e02f313fb3b2ab1afb4795afd25`.
- This rerun was required after correcting the stale Rule2-state assertion that failed at `de1ff5a`. The earlier 4-pass/1-fail evidence remains separately preserved. The new assertion checks the actual 192 Rule2 entries, 20 non-measurement container templates and required structural/intersection proof nodes; it does not authorize closure.
- Exact runtime executable, libcrypto and `pip freeze --all` hashes matched the approved isolated-evidence environment. Child DB isolation PASS, wrapper and tee exit 0, seven protected hashes unchanged, checkout DB and sidecars absent. Exact identities and command are in this directory.
- Independent approval is pending. No final strict audit or comprehensive backend regression was performed.
