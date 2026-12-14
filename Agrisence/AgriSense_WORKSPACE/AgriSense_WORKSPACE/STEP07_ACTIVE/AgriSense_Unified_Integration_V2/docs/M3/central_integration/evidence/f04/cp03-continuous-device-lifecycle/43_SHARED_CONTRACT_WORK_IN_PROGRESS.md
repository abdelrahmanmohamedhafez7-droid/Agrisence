# Shared contract closure — work in progress (not a verdict)

The packet remains **OPEN**. This note records partial observations only; the old
382-test result predates these changes and is not a post-change regression result.

* SC01: device-side controls `test_f04_sc01_outbound_wrapper.py` passed 4/4
  (real broker and F01 validator); replacing wrapper transmission with bare content
  caused all four to fail. The fix was restored. Existing broker integration: 14 passed;
  C02_1: 1 passed.
* SC02: `test_f04_sc02_sc05_controls.py` tests version 2 through the gateway and
  durable issued content. Reinstating the wrong field/default caused F03's normal
  binding to refuse the mismatch, failing the test. This is connected issuance, not
  yet a real-broker version-2 lifecycle proof.
* SC05: runtime now checks the inbound allowlist before routing. The focused routing
  suite passed 7/7; a local control demonstrates refusal even if the receipt router is
  accidentally widened. Removing the gate makes the control fail. This does not yet
  constitute the packet's requested real-broker negative proof.
* SC03 outcome/quality correspondence, SC04 disposition, full post-change F04/F03
  regression, mutation-matrix refresh, final evidence and publication remain open.

No F01, F02, or database schema changes are included in this work in progress.
