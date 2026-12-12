# CP06-R1 implementation-only evidence

No full second runtime, package reinstall, broker rebuild, warm campaign, or real model rerun was performed here. The scoped cold driver implements C01–C13; a real end-to-end cold run awaits a fresh allocation. The working canonical runtime and broker were only measured. The historical CP06 evidence is unchanged.

`discriminators.json` separates synthetic stage/identity tests from real harmless `true`/`false` subprocesses and interrupted-output quarantine. `acquisition.txt` measures exact branch, immutable commit endpoint and locally reconstructed Git archive bytes for SQLite. The verified branch response was independently retrieved; the tested immutable variants do not meet the exact compressed-byte gate. The Mosquitto archive was independently recomputed from the surviving pinned Git object without rebuilding the broker.

`cold-resource-control.json` records a real clean-checkout C01 pass followed by a C02 storage rejection. Both `recover` and `resume` exited 20, and the runtime/broker targets were untouched. No C03 stage began. `broker-input-check.txt` records the authenticated remote annotated tag and peeled commit plus the freshly acquired, hash-verified Paho wheel. The wheel was not installed.
