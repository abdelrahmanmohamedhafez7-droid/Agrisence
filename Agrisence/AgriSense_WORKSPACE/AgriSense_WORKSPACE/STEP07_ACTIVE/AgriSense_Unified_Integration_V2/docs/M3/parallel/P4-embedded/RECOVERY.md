# Recovery

Current allocation branch: `arena/bfee799d-agrisence`. Do not switch or push other branches in this session. Do not push the generated branch: assignment forbids it.

Read STATUS.json and verify manifest hashes first. Then run read-only checks:
```sh
git status --porcelain=v1 -uall
git branch --show-current
git rev-parse HEAD HEAD^{tree}
git show -s --format=%P ad0ee98dfd76346f7e0e341b0558d8a023cf08d3
git ls-remote --heads origin
git fetch origin refs/heads/parallel/p4-embedded-handoff
git merge-base --is-ancestor ad0ee98dfd76346f7e0e341b0558d8a023cf08d3 FETCH_HEAD
```
If designated target advanced, inspect its cumulative paths and status without switching this session. Preserve all local work. Only `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P4-embedded/` is writable. No remote writes were performed. Full history was recovered using `git fetch --unshallow origin`; A4 was fetched by exact SHA.

Complete the remaining CP01 reviews listed in STATUS.json, recover isolated dependencies using pinned contract-test requirements without touching production, and rerun bounded checks. NEXT_ACTION=P4_CP02_PROTOCOL_AND_WIRE_CONTRACTS is gated on completion and independent review of CP01. Request a compatible allocation/publication route from Central; do not bypass branch restrictions.
