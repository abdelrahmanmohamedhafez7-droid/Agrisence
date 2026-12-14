# D33: recovered keyset discovery increment — partial

Local branch metadata had reverted to `a3d19838a21d3171170545d561fcf727a41a894f`
after interruption. Both authenticated remote refs were read at
`510dd5b72f4d123344b722db360026ae200edcbc`, tree
`70d9e25ebccb97c71b07c2e98ab6f3dc476a463e`. Before restoring the existing
branch/index metadata without touching working files, every tracked published blob
and mode was compared: only `iot/f04_domain_reconciliation.py` and
`tests/test_f04_recovery_cursor.py` differed, and no tracked file was missing.
Surviving candidate blob IDs were respectively
`19b450252d3c0760232c33e654dd2504144f5f1a` and
`d5a18126fff04554c2872697ed18dc64eae97409`. No cumulative patch was applied;
root recovery bundles were not staged.

The recovered candidate keyset-pages ledger commands with a persisted scheduling
cursor, counting ineligible visited commands against the page budget. It uses an
F04-named index on the inbox and advances after each visited item, so interruption
before advancement causes replay. It does not create execution or owner authority.
The candidate's original `junit-d32-bounded-cursor-final.xml` (216 passed) and
`junit-d32-bounded-transport-final.xml` (11 passed) survived, with the exact two
source blobs above. Their test populations are disjoint. The original plugin hash
was `7b2ecec4fa64be8c96888124d3928b3fdb3cd58184ce2402c8009c576cc8da33`;
original broker hash was `641dcf1fdd033d33a1f4b72da366f492dc16761cd716d4c413ec850f922a2c18`.

After recovery a supplementary broker and dependencies were reconstructed, not
canonical runtime: broker SHA-256
`d82d27d2017df9c04a6b2ce668d340e34f518022fa1e02728d934cd565be1135`, plugin
SHA-256 `7b2ecec4fa64be8c96888124d3928b3fdb3cd58184ce2402c8009c576cc8da33`.
`junit-d33-recovered-cursor-smoke.xml`: seven passes, including owned F03 reopen,
keyset/wraparound/interruption, real-broker STOP discovery and before/after owner
confirmation reconstruction. A mutation resetting cursor to None failed the
restart-fairness test as intended (`junit-d32-mutation-durable-cursor.xml`).

**Not final bounded recovery:** lazy first index creation can inspect all inbox
rows; subsequent command pages are indexed but the number of receipts consumed
per command remains unbounded. Cursor and index are F04-named and outside the
F03-only content fingerprint; exact schema, corruption and concurrency are not
fully qualified. Repeated reconstruction was tested under the cooperative worker
model, not a general crash/fingerprint or multiworker guarantee. Additional schema
validation, receipt work budget, large-population tests and actual R06 STOP remain
open. Previously published reports 86–87 retain all other open qualification
matrices. This is an incremental publication, not CP03 or physical-delivery PASS.
