# R1 blocked-evidence publication method

The local checkout anomaly is retained, not repaired. No reset, clean, checkout,
branch switch, local ref update, or overwrite is authorized or performed.

For the material-failure publication only, a temporary Git index outside the
checkout is initialized from the exact required continuation tree. Only newly
created files under `docs/M3/central_integration/evidence/cp01-b/r1-runtime-reentry/**`
are added to that temporary index. The resulting tree and commit have the required
continuation commit as their sole parent. Before pushing, the commit delta must
contain only the reviewed new R1 evidence files. A normal non-force push updates
only `refs/heads/arena/d047b5b9-agrisence`, which must still point to the required
continuation before the push.

The default Git index, local branch ref, HEAD, and unexpected working-tree state
are not modified by this publication mechanism. The local checkout therefore
remains unsuitable for execution after publication. Actual remote and committed
manifest completeness are recorded separately in the postpublication closeout.
