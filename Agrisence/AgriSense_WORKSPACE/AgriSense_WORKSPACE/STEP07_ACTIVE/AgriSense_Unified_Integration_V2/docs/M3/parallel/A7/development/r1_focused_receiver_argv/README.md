# R1 focused run with exact receiver argv — development

Clean committed source `ddf3e055704b3407a9c1b33c6af22eba4dd04431`, tree `ff9b374e8e0d9dba6b03e4bced109174f1786942`, was exercised in a private `unshare -Urn` network namespace. The focused controls collected and passed 20 tests; pytest, namespace wrapper and enclosing process exited 0. Pre/post HEAD/tree matched and checkout status was clean. This is attributable R1 development evidence, not global authoritative A7 execution.

A7-R1-08 tests synthetic wrong-module and extra-argument cases against the same exact argument-vector check used for the live receiver. The other controls exercise selected TLS, process observations, broker-derived identity, original bytes, trusted namespace denial, property-mode and TLS substitution refusal, receiver uniqueness and explicit lifecycle checks. N24/N25 and historical results remain adverse/qualified. A7-R1-07's extra-listener observation is injected, not a real extra listener. Only selected screened records are included; private configs, runtime keys and password stores remain excluded.

This candidate's lifecycle tests caught the required exception within pytest, so they did not independently record the exit of a separate bounded selected execution. A later increment must exercise that execution exit; this record is not attributable to that later source.
