# S10-CP04 — one coordinated allocation backup and verified isolated restore

`services/g01/allocation_backup.py` consumes the S09 authority adapter together with
the P5-imported application domain, so one operation covers every participating
authoritative database behind one maintenance boundary — not a collection of unrelated
per-database backups.

## Domain coverage

Representative allocation used by the controls: nonempty P5 application store, G01
authority with a human owner and audit history, F02 registry node, F03 live authority,
and G01 device ownership records containing **both a revoked and an active binding**.
Manifest members declare `application`, `g01-authority`, `f02-registry` and
`f03-ledger`, each with its own version domain, table set, byte count, SHA-256 and
ordered logical digest.

## Proven

nonempty WAL-consistent backup (a committed WAL-only row is present in the artifact) ·
exact membership with stray paths, symlinks and a cross-domain artifact reuse refused ·
verified isolated restore with per-domain logical conservation · revoked and active
device records conserved · application history conserved row for row · immutable audit
count conserved · wrong identity and wrong-domain manifests refused · corrupt artifact
refused · partial restore cleaned up entirely · restored allocation writes no
provenance marker, reports `NOT_ACTIVATED`, and activation always raises · a closed
allocation cannot be backed up.

13 controls in `tests/g01/test_allocation_backup.py`, all passing.

## Not claimed

The application domain is restored through the G01 coordinator, not by re-running the
P5 restore pipeline (relaxing the P5 guard remains prohibited). No restored allocation
is activated and no distributed-atomicity property is claimed.
