# R2 blocked-evidence publication method

Publication uses only the fresh ordinary private checkout at exact execution
subject `80e7a6c85685583ece050ed5701a2aa54cbda322`; the preserved anomalous
checkout is not used or modified. Only newly screened files under
`docs/M3/central_integration/evidence/cp01-b/r2-environment-recovery/**` are
added. The evidence commit has the execution subject as its sole parent. Before
pushing, the complete committed delta, manifest paths/digests and protected tree
state are verified. A normal non-force push updates only
`refs/heads/arena/d047b5b9-agrisence` if the remote still equals the execution
subject. Final remote/commit identities and independent committed-manifest
verification are recorded in the external postpublication closeout and final
coordination packet to avoid a self-referential in-commit head value.

The first publication precheck retained whitespace-only diff-check output and
found 12 reviewed logs omitted by the repository ignore rule. The diagnostic is
preserved under `failed-attempts/`; only the screened R2 prefix is force-added,
and working/index/committed manifest equality is mandatory.
