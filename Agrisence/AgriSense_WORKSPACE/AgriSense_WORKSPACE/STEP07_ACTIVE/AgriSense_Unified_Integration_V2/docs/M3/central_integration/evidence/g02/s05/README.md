# GC-G02 S03 — evidence packet (index)

Stage S03 of lane GC-G02 (the durable scheduler), branch `arena/92fe256e-agrisence`.
Every item is evidence for review; nothing here is an acceptance claim.

Start with **`08_FINAL_RETURN_TO_GENERAL_CENTRAL.md`** — it maps every S02 finding to the
checkpoint that answered it and to the control that would fail on regression.

| file | what it is |
|---|---|
| `08_FINAL_RETURN_TO_GENERAL_CENTRAL.md` | the return packet: findings → answers, numbers, honest negatives, re-run commands, tokens |
| `cp05_p6_conformance_p7_handoff.md` | P6 clause-by-clause conformance against pin `d14cd7a4…`, and the P7 producer handoff crosswalk |
| `cp06_a06_reclassification.md` | the three A06 classes, the census, the native suite, and the CWE-639 decision |
| `cp07_soak_supervision.md` | the 300 s soak, the supervised `SIGKILL` restart, renewal at soak level, the harness-leak fix |
| `a06_native_qualification.json` | native A06 suite report (reconciliation + classification) |
| `runtime_fingerprint.json` | runtime identity, unchanged: `2fcde148…`, 73,340 entries |
| `measure_fingerprint.py` | the read-only measurement script that produced it (copied from the S02 packet) |
| `junit-g02-cp05.xml`, `junit-g01-cp05.xml` | CP05: 128 passed / 2 skipped · 373 passed |
| `junit-g02-cp06.xml`, `junit-g01-cp06.xml` | CP06: 136 passed / 2 skipped · 373 passed |
| `junit-g02-cp07.xml`, `junit-g01-cp07.xml` | CP07: 138 passed / 3 skipped · 373 passed |
| `junit-g02-soak.xml` | the gated 300 s soak, executed: 1 passed in 302.21 s |

CP01–CP04 evidence lives in the sibling `../s03/` directory (`cp02_effect_ordering.md`,
`cp03_api_scope.md`, `cp04_authoritative_inputs.md`, and their junit files); this directory
continues that series rather than duplicating it.

## Gated controls, and why they are quoted separately

`G02_SOAK_SECONDS` (S02 soak), `G02_CAMPAIGN_SECONDS` (S02 campaign) and
`G02_S03_SOAK_SECONDS` (S03 soak) gate controls that take real time. Ungated they report
`skipped`, never `passed`. Each was executed with a real budget in this cycle and its measured
result is quoted from its own junit file and from the checkpoint documents above.
