# A7-F05 adapter error-handling increment — development only

The property-mode adapter previously ignored the return codes of all property-add operations. The correction checks each operation; on failure it frees only the partially constructed replacement list, preserves the original broker-owned property pointer, and returns the actual error. The envelope expiry-property failure path also frees any partial replacement before returning.

The ownership model is source-derived from pinned Mosquitto 2.0.23 `src/plugin.c`: the dispatcher compares event pointers to the stored message and adopts changed pointers even when the callback subsequently returns an error. Therefore an error must leave the original pointer unchanged. The pinned `include/mosquitto.h` documents error returns for both property-add APIs.

`tests/property_fault_probe.c` invokes the actual adapter transformation with controlled failures at all six property-add positions, asserts error propagation, cleanup invocation, original pointer and expiry preservation, and checks a successful replacement. A focused private-namespace development run returned one passing pytest test. The injected API failures are simulations, not observed real allocation failures or proof against every possible memory error. Full broker execution and authoritative rerun remain outstanding.

Property mode remains an experimental path, **not an accepted transport candidate**: A7-N25 and N26 must remain visible. This increment does not resolve its coverage problem or establish the required envelope namespace invariant. The authoritative runner remains disabled.
