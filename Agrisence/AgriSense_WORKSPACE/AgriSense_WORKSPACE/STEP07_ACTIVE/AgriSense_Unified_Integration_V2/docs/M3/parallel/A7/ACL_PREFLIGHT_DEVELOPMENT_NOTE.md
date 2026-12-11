# ACL preflight development increment — not a supported candidate

A narrowly scoped synthetic ACL checker and controlled development probe have been added. The checker accepts only the exact finite ACL generated from the current synthetic registry, rejects deviations including injected trusted-namespace writes, anonymous grants and pattern rules, and independently requires write grants to be anchored to `a7/v1/`. The focused private-namespace probe passed without starting a broker.

This does **not** complete A7-F01. The checker is not yet coupled to the effective broker configuration or actual broker process; listener authentication, configuration includes, immutable registry identity, filesystem races and trusted configuration provenance remain unresolved. It must not be treated as evidence that a broker is safe. The adverse A7-N24 failure-mode finding remains unchanged. Property mode remains rejected as an accepted candidate; A7-N25 and A7-N26 are retained.
