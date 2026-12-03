# G01 — Measured prerequisite disposition

**Disposition: `G01_SOURCE_DERIVED_RUNTIME_PREREQUISITES=SATISFIED`**

The previous assessment claimed the accepted runtime could not be reconstructed because CMake, cJSON
headers and system OpenSSL development headers were absent. Measurement shows that claim was derived
from the wrong build architecture: **the accepted provisioner requires none of those three.**

## Actual measured results

`prerequisite_probe.json` — every command actually executed, exit recorded:

| Capability | Required | Exit | Observation |
|---|---|---|---|
| `bash` | yes | 0 | GNU bash 5.2.15 |
| `curl` | yes | 0 | curl 7.88.1 |
| `sha256sum` | yes | 0 | GNU coreutils 9.1 |
| `tar` | yes | 0 | GNU tar 1.34 |
| `make` | yes | 0 | GNU Make 4.3 |
| `cc` | yes | 0 | Debian cc 12.2.0 |
| `perl` | yes | 0 | perl 5.36.0 |
| `python3` | yes | 0 | **Python 3.11.2** — exactly the required version |
| `pip` | yes | 0 | pip 23.0.1 |
| `unshare` | isolation | 0 | util-linux 2.38.1 |
| `ip` | isolation | 0 | iproute2 6.1.0 |
| `ss` | isolation | 0 | iproute2 6.1.0 |
| `cmake` | **no** | 127 | absent — and **not required by this provisioner** |

## Archive reachability

Actual `curl -sIL` status codes against the pinned URLs the provisioner fetches:

```
200  https://codeload.github.com/openssl/openssl/tar.gz/refs/tags/openssl-3.0.22
200  https://codeload.github.com/eclipse-mosquitto/mosquitto/tar.gz/refs/tags/v2.0.23
```

Both pinned archives are reachable. Archive **bytes** are not yet fetched, so their SHA-256 identities
are not yet established; that verification happens at reconstruction time and will be preserved with
its actual output.

## Conclusion

`G01_SOURCE_DERIVED_BLOCKER_DISPOSITION=NO_SOURCE_DERIVED_BLOCKER_EXISTS`

There is no source-derived obstacle to reconstruction. The `MAXIMUM_TOTAL_R3_RECONSTRUCTIONS=1`
allowance remains **UNSPENT** and is now known to be *usable*, which is the important correction: the
previous report implied the allowance could not be productively spent. It can.

Reconstruction is deliberately deferred until the mandatory connected-runner corrections (G02–G08)
are committed, per the required source-first sequence. Spending it earlier would produce a runtime
against known-defective runner architecture.
