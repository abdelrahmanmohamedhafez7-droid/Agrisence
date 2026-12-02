# QoS 1 protocol development probes — not authoritative

A focused synthetic broker run inside `unshare -Urn` exercised `tests/test_09_qos.py` with a temporary private run root. Pytest exited 0 with two collected and passed controls; `pytest_session.json` and `controls.json` capture the actual run. The test module was untracked at execution, with SHA-256 `c40fde9ae81f82a660e9c63af3bf99a979329f75a114fef183965ae054c6202e`, so this is not a clean committed-candidate run.

In A7-Q01, a TCP proxy dropped the first broker-to-client PUBACK. The actual Paho publisher's existing QoS 1 outbox was then reconnected using the same MQTT session; the observed wire packets had the same packet identifier and payload hash, with DUP changing from false to true. The broker acknowledged the retransmission, and the isolated receiver observed the same raw application bytes twice with `first_observation` and `identical_repeat` labels. `q01.jsonl` is the wire-proxy record. This is genuine observed protocol retransmission in this bounded experiment, not a claim that every implementation behaves the same way.

In A7-Q02, two deliberate application publish calls used distinct packet identifiers and DUP=false; `q02.jsonl` records that distinct behavior. Receiver repeat labels are transient observations, not F02-B4 replay authority, exactly-once processing, or a production persistence guarantee.

The selected proxy and control records were screened against generated boundary passwords and common credential/private-key formats. Boundary configurations, private keys and runtime files are excluded. Complete isolation, transport configuration, F01 wire/vector coverage, retention/expiry and the authoritative gates remain outstanding.
