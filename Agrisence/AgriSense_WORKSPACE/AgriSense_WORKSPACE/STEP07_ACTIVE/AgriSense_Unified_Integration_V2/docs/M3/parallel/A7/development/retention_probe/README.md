# Retention and expiry development probes — not authoritative

A focused synthetic run inside `unshare -Urn` tested an untracked `tests/test_10_retention.py` (SHA-256 `8a9d6e700d46c26dfa7f248478689244bf499a521c29f35b686840153e1f86af`). The namespace wrapper and pytest exited zero; three tests passed. The earlier version of the same focused run also passed 3/3, but did not have the early positive expiry control; these selected records are from the strengthened run. This is dirty-source development evidence, not authoritative execution.

* A7-R01 observes a later trusted-envelope subscriber receiving the same raw telemetry bytes and retained indication.
* A7-R02 observes a retained message with a three-second MQTT expiry arriving at an early subscriber, then absent from a later subscriber after a four-second wait, with a live sentinel proving that the latter subscription receives messages. Broker expiry does not establish application freshness or command lifecycle policy.
* A7-R03 is an **adverse finding**: in a no-plugin synthetic broker, an inert command retained by the boundary principal reaches a subsequently subscribing device client. PASS means the adverse behavior was observed as expected, not that replay is prevented. No hardware or physical actuation was involved. Future application/F03 enforcement remains necessary.

These observations do not prove end-to-end retained-command safety, all expiry edge cases, production policy, or authoritative acceptance. Selected records were screened against runtime boundary passwords and common credential/private-key patterns; private configurations and runtime files are excluded. Complete effective-broker binding, runner gates, external reachability and evidence publication controls remain outstanding.
