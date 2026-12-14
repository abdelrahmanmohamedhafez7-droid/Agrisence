# D32: historical OE fixture amendment — partial

This test-only increment follows `5ce690e859fab2cd2ed3b78a0aed1ab235ee731f`.
It does not change production authority or confirmation validation. The original
failing OE04/OE07/OE09/OE11 diagnostic remains in
`junit-d32-oe-other-diagnostic.xml`.

The exact historical test names are retained. OE04, OE07 and OE09 now execute the
actual broker/receiver/owner scenario, with a configured sensor and committed
execution times, instead of the earlier reservation-derived direct-F03 helper.
The control explicitly checks the independently measured 140 mL is not the
reservation. Exact MQTT replay retains one confirmed event and debit. A changed
same-observation report is a conflict; a genuinely later observation with a
changed volume is retained by F03 only as historical `applied=0`, and the gateway
reports `measurement_provenance_incomplete`, `receipt_may_be_recorded`, no retry
eligibility. The established 140 mL debit and terminal confirmation remain
unchanged. This latter cross-store interruption is not represented as atomic.

OE11 sends an actual MQTT measurement lacking duration and verifies the source
boundary refuses confirmation, owner remains awaiting confirmation and water
accounting remains zero. This is a qualified-path negative control, not evidence
that incomplete measurements are accepted or proof of physical execution.

On the test subject of this increment:

- `junit-d32-oe-amendment-final.xml`: 215 passed, none skipped, including the
  exact OE03/OE04/OE06–OE12 nodes, normal connected lifecycle and controls.
- `junit-d32-oe05-diagnostic.xml`: exact OE05 passed separately on the same
  subject. Earlier 10-test transport result was run before the final test-only
  assertion change, so is not combined into this subject's total.
- Earlier OE replacement diagnostic XMLs are retained as executed.

All other qualification limitations and named blockers in report 86 remain open,
especially bounded-work recovery, actual uncertain STOP/lost PUBACK, full legacy
compatibility, migration/source-integrity controls, all matrix obligations,
deterministic complete shards and canonical runtime. No global PASS is asserted.
