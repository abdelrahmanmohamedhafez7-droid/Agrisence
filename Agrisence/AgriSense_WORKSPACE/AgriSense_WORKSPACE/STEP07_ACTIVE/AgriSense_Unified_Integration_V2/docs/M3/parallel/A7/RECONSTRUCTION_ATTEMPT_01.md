# A7-CP01 reconstruction attempt 01 — development, not authoritative

After publication of preservation commit `b8b866523c9ba4e697aa6b143fd9788fa7dfeb93`, the preserved provisioning script was invoked against a fresh private temporary root. It exited **22** before downloading or building any dependency. The failing command requested `https://codeload.github.com/openssl/openssl/tar.gz/refs/tags/openssl-3.0.22.tar.gz`; curl reported HTTP **404**. No broker was launched.

Diagnosis: both preserved codeload URLs appended `.tar.gz` to the Git tag in the URL path, although that suffix is valid for the local archive filename, not the tag. Authenticated Git remote tag lookups succeeded for both requested tags; HTTP checks against the same codeload paths without the suffix returned **200**. The subsequent correction changes only the request paths, not pinned tags or expected SHA-256 values. A successful HTTP response alone does not establish archive integrity; provisioning must still verify each pinned digest.

Before this attempt, a namespace-only probe using `unshare -Urn`, loopback setup, `ip -o addr show`, `ip route show` and `readlink /proc/self/ns/net` completed with exit 0, loopback-only addresses and no IPv4 routes. This is not sufficient evidence of broker containment or full security isolation.
