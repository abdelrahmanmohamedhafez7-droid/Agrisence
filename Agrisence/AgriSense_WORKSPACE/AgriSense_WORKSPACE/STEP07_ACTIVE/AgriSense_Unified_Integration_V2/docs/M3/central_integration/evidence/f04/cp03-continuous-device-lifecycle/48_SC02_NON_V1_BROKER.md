# SC02 version-2 broker observation — partial

A version-2 simulation-fixture submission went through gateway issuance, durable F03
wire binding, claim, normal transport dispatch and the mutual-TLS loopback broker. The
device subscriber validated the received bytes using normal F01 v3 with an independent
simulation/broker deployment and confirmed command ID, operation ID and version 2.
`junit-sc02-broker-version2.xml` records one actual pass. This is not a real domain
operation version or proof of lifecycle version authority: the submission's operation
identity is a test fixture. Original-run correlated stop, durable owner version
resolution, and SC04 lifecycle remain open. No physical actuation was attempted.

Test ran against source at execution checkpoint 52665b58, with this test added; no
full post-change regression has run.
