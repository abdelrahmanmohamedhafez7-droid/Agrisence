# G7p_1 strict wrapper and build configuration

The historical G7p_1 broker control no longer accepts bare content. It requires the
three wrapper keys and calls normal F01 v3 validation with an independently stated
simulation/broker deployment. The existing topic and command correlation assertions
remain. `junit-sc01-g7p1-strict.xml` records the actual 1-pass run on this candidate.
This is one incremental SC01 control, not completion of SC01.

The private broker build used node-provided x86_64 OpenSSL **3.5.6 headers**
(`/usr/local/include/node/openssl/archs/linux-x86_64/asm/include/openssl/opensslv.h`)
and system OpenSSL **3.0.20** shared libraries. This mixed configuration is not
canonical runtime qualification. The surviving config.mk declares TLS, TLS PSK,
threading, bridge, persistence, cJSON, control and epoll enabled; systemd, websockets,
ASAN, jemalloc and SRV disabled. See 44 for source archive and binary hashes, exact
include/link paths, other dependencies and the reconstruction recipe. No rebuild or
reinstall was performed.
