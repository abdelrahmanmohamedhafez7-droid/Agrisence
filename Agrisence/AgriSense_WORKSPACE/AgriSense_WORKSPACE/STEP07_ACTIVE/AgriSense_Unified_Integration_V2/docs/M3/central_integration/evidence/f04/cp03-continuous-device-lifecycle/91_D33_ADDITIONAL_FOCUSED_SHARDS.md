# D33: additional bounded focused shards, not complete regression

The executable subject is `f5d44646a02f269b3a073e9e6bf343a4ce7cc196`, tree
`9126b38b282aa8c0db6b60afa540891278c29253`. This commit adds evidence only.
Supplementary broker and plugin fingerprints are in report 90. No canonical
runtime was built.

- `junit-d33-schema-increment-final.xml`: 220 passed, no skips.
- `junit-d33-schema-transport-final.xml`: 11 passed, no skips.
- `junit-d33-owner-shard.xml`: 33 passed, no skips; owner stop lineage, races,
  storage, and gateway submission.
- `junit-d33-boundary-shard.xml`: 26 passed, no skips; F03 B07, TTL01, and
  SC02/SC05 controls.

All four JUnit testcase identity sets were compared as `(classname,name)`;
they are disjoint, totaling 290 unique passing identities on this subject.
This is not the full inventory or all 382 historical obligations. Mandatory
missing shards, complete ISS/DEV/OWNER/STOP/INFLIGHT/R/S/OE matrices, QoS/lost
PUBACK, per-command bounded recovery, canonical runtime, A5/A6, full SC mapping
and the other blockers in reports 86–90 remain open. The completed controls do
not by themselves elevate any complete matrix or CP03 to PASS.
