# Corrective focused attempt 03 — failed, preserved

Candidate `3c97b7aff965891523c30e75c8a7ba626af25ca6`, tree `2f340b7ad77cd5bf56521b53c46a693b46f62d82`; clean worktree.

Result: pytest exit 1 — 6 passed / 3 failed. The evidence emitter *did* run and produced 11 files
(kept in `evidence/`), which is why this attempt is materially useful.

Passes: `G01`, `G01b`, `G03A`, `G03B`, `G03C`, `G04b`.

## Defect 1 (substantive, and it would have been a false claim): camera upload double-counted

The emitted matrix marked all five `image_upload*` vectors as **both**
`POSITIVE_SELECTED_ROUTE_APPLICABILITY = true` **and** `NEGATIVE_SELECTED_ROUTE_PROBE_APPLICABILITY
= true`. Because the per-row positive flag ignored the stream class while the *summary* counter did
not, the row-level taxonomy contradicted the summary-level taxonomy.

This matters: Central explicitly requires camera `image_upload` to stay HTTPS-canonical and the
historical structural-rejection claim to be corrected. A row asserting positive MQTT route
applicability for `image_upload` is exactly the unsupported claim this checkpoint must retire.
Corrected in `r2r1_reconcile.py`: the positive flag now excludes `image_upload` unconditionally, and
the negative-probe counter is stream-derived rather than string-matched against one probe wording.

## Defect 2: G04 used an unconnected publisher
`client.publish(...)` referenced a name never bound in that test (`NameError`). The control had never
executed; it now connects a real originating device through `connect_device` with client id
`a7-r2r1-g04` on the selected listener and keeps the retained-superseded-session ordering assertion.

## Defect 3: G02/G04c asserted keys the emitters never return
The controls asserted `GENUINELY_NONAPPLICABLE`, `all_admitted_carry_sent_at`, and a string-matched
structural count. `reconciliation_status`, the emitted classification and the reconciliation record
use different names, and `all_admitted_carry_sent_at` is only present when an application dataset is
supplied. Assertions now bind to the emitted keys and to exact expected values
(`51` timestamp-bearing, `39` up-direction, `5` camera probes, `31` positive route, `12` ACL denials,
`3` structural ingress).

No observation was re-taken to change a result. Every value asserted here was already produced by
this attempt's own run.
