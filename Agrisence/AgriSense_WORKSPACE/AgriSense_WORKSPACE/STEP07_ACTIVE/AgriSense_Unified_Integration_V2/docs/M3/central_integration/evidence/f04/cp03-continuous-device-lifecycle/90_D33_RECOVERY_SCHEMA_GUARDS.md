# D33: recovery scheduling schema guard — partial

Recovery now checks the exact SQLite `type` and stored DDL for the F04 scheduling
cursor and inbox index before using them. Incompatible pre-existing tables or
indexes raise a refusal; an absent index is additively initialized for an owned
ledger with the already-published cursor. The original F03 schema checks and
fingerprint logic are unchanged. These F04 scheduling objects are not execution
or owner authority, and are not covered by the existing F03-only fingerprint.
Absence after a previous installation is indistinguishable from first migration:
index recreation does not prove absence of tampering. Cursor deletion can reset
fairness. These limitations are not represented as closed.

Tests include wrong cursor/index shape, missing-index additive compatibility,
owned F03 reopen, indexed keyset plan, restart/wraparound/interruption, actual
missing-STOP discovery, owner reconstruction and uncertain STOP. Same-subject
`junit-d33-schema-increment-final.xml` has 220 passed; the disjoint
`junit-d33-schema-transport-final.xml` has 11 passed; no skips. Supplementary
broker SHA-256 `d82d27d2017df9c04a6b2ce668d340e34f518022fa1e02728d934cd565be1135`,
plugin `7b2ecec4fa64be8c96888124d3928b3fdb3cd58184ce2402c8009c576cc8da33`.
The test subject is this increment's source, not the original D32 broker build.

The first index creation can scan all inbox rows. Recurring per-command receipt
enumeration remains unbounded; concurrent workers, large populations, crash/lease
reacquisition and deletion/tamper detection are not qualified. Lost-PUBACK STOP,
full R06–R08 and all remaining matrices in reports 86–89 remain open. Do not
interpret these focused results as complete CP03 acceptance.
