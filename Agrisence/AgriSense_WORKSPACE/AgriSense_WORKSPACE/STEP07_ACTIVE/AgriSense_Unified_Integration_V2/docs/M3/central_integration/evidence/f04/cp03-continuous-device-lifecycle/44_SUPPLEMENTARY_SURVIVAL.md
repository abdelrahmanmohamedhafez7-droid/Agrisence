# Supplementary environment survival and provenance

Development-only supplementary environment; not canonical or qualified. Survived without rebuild or reinstall.
Source archives reported as Mosquitto v2.0.23 and cJSON v1.7.18; hashes of surviving archives and build outputs:
```
8edc7c2a7e71637795bb697367de08e9d7d00e21f7550adb983859428dafdf42  /tmp/mosq.tar.gz
3aa806844a03442c00769b83e99970be70fbef03735ff898f4811dd03b9f5ee5  /tmp/cjson.tar.gz
c8b85ff9ff52e4aebcda8cf35732e93269a5b3cbb9470dcad9338581944872e0  /tmp/mqbuild/mosquitto-2.0.23/src/mosquitto
fbc8c9ca41ee0c4c0abd2fd8a34424e16b0d781ed46a0650c19275bb59baf6a9  /tmp/cJSON-1.7.18/libcjson.a
7b2ecec4fa64be8c96888124d3928b3fdb3cd58184ce2402c8009c576cc8da33  /tmp/f04plugin/f04_identity_forward.so
18d782248f05a6eb54ea1750836e6da55b43ad62816a888f001377dcaee20d87  iot/f04_gateway.py
a08779da507360c5c549d1766994ba198faaff50cf1eee5d25d3c6b6e3399a98  tests/test_f04_sc01_outbound_wrapper.py
```
Prior build recipe: gcc/ar static cJSON; Mosquitto src target with CFLAGS=-I/usr/local/include/node -I/tmp/cJSON-1.7.18 -I/tmp/cjson-inc and LDFLAGS=-L/tmp/openssl-libs -L/tmp/cJSON-1.7.18. These node-provided OpenSSL headers were combined with system shared libraries, not a canonical qualification.
```
Python 3.11.2
Name: pytest
Version: 9.2.0
Name: paho-mqtt
Version: 2.2.0
Name: cryptography
Version: 51.0.1
Name: rfc8785
Version: 0.1.4
OpenSSL 3.0.20 7 Apr 2026 (Library: OpenSSL 3.0.20 7 Apr 2026)
	linux-vdso.so.1 (0x00007ffe38bc7000)
	libm.so.6 => /lib/x86_64-linux-gnu/libm.so.6 (0x00007f219aa09000)
	libssl.so.3 => /lib/x86_64-linux-gnu/libssl.so.3 (0x00007f219a960000)
	libcrypto.so.3 => /lib/x86_64-linux-gnu/libcrypto.so.3 (0x00007f219a400000)
	libc.so.6 => /lib/x86_64-linux-gnu/libc.so.6 (0x00007f219a21e000)
	/lib64/ld-linux-x86-64.so.2 (0x00007f219ab3a000)
```
Recovery recipe and paths: /home/user/f04env.sh (supplementary venv, mosquitto path, LD_LIBRARY_PATH, PYTHONPATH); if missing, Python venv plus pytest, paho-mqtt, cryptography, rfc8785 and locally compiled sources as above. No reconstruction performed this turn.
SC01=PARTIAL_CONNECTED_PROOF; SC02=ISSUANCE_PROOF; SC03=OPEN; SC04=OPEN; SC05=PARTIAL_RUNTIME_GATE_PROOF; FINAL_REGRESSION=NOT_RUN; CENTRAL_ENGINEERING_ACCEPTED=false.
The two preserved JUnit receipts are actual surviving files. Other reported runs and mutations are prior observations, not reconstructed receipts. Device test receipt predates runtime allowlist gate; no post-gate full regression is asserted.
