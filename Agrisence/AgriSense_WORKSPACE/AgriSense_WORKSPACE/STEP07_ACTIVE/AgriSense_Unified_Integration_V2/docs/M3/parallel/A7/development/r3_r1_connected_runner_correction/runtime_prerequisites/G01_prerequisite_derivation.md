# G01 — Source-derived runtime prerequisites

**Purpose.** Replace the previous speculative blocker ("no CMake, no cJSON, no OpenSSL headers") with
the prerequisites actually implied by the accepted provisioner's own commands.

The previous readiness refusal established only `READINESS_EXIT=66 / NO_QUALIFIED_RUNTIME_ASSIGNED`.
It did **not** establish that the accepted runtime cannot be reconstructed. This record derives the
real prerequisite set from source.

## Actual callsites

| Prerequisite | Source callsite | Why it is required |
|---|---|---|
| `bash` ≥ 4 | `provision_environment.sh:1` | The provisioner is a bash script using arrays and `set -euo pipefail`. |
| `curl` | `provision_environment.sh:fetch()` → `run curl -fsSL --retry 3 --max-time 600` | Fetches the two pinned archives. |
| `sha256sum` | `provision_environment.sh:fetch()` → `sha256sum "$out"` | Verifies archive bytes before extraction. **Mandatory gate.** |
| `tar` (gzip support) | `provision_environment.sh` → `run tar -xzf` | Extracts both archives. |
| `make` | OpenSSL `run make -j2`, `run make install_sw`; Mosquitto `run make -C lib ... -j2` | Builds both. |
| C compiler (`cc`) | OpenSSL `./Configure linux-x86_64` (invokes the C compiler); `plugin/build_plugin.sh` → `$CC_BIN -std=c11 -fPIC -shared` | Compiles OpenSSL, Mosquitto and the adapter. |
| Perl | OpenSSL `./Configure` | OpenSSL's Configure is a Perl script. |
| `python3` ≥ 3.11 | `provision_environment.sh` → `python3 -m pip install --target`, manifest generator heredoc | Private package install and manifest generation. |
| `pip` | `run python3 -m pip install --quiet --disable-pip-version-check --target "$ROOT/pylib" "${PY_PACKAGES[@]}"` | Installs the four pinned Python packages. |
| OpenSSL **headers** | Built from source by the provisioner into `$OSSL/include` | **Produced**, not required from the system. |
| `libmosquitto.so.1` | Produced by `make -C lib install` | **Produced** by the provisioner. |
| `unshare`, `ip`, `ss` | Runtime isolation stages (`r3_cli.py` namespace worker) | Needed for the measured namespace, not for provisioning. |
| `gcc`/`cc` linking against the **private** OpenSSL | `build_plugin.sh` receives `$ROOT/src/mosquitto-2.0.23` and links the adapter | Adapter build. |

## Prerequisites that are NOT required, contrary to the previous assessment

| Claimed blocker | Actual status | Source evidence |
|---|---|---|
| **CMake** | **NOT REQUIRED** | The provisioner never invokes `cmake`. Mosquitto 2.0.23 upstream supports a plain `make` build, and the provisioner uses exactly that: `run make -C lib ...`, `run make -C src ...`, `run make -C client ...`. |
| **cJSON headers** | **NOT REQUIRED** | The provisioner builds Mosquitto with `WITH_CJSON=no` in `COMMON=(...)` for every `make` target, and the resulting manifest explicitly records `"not_provided": ["cJSON (Mosquitto built with WITH_CJSON=no)"]`. |
| **System OpenSSL development headers** | **NOT REQUIRED** | OpenSSL 3.0.22 is built from source into a private prefix with `--openssl... --libdir=lib no-shared no-tests`, and Mosquitto is compiled against it with `CFLAGS="-Wall -O2 -I$OSSL/include" LDFLAGS="-L$OSSL/lib"`. The headers come from the private build. |
| docbook-xsl / xsltproc | **NOT REQUIRED** | `WITH_DOCS=no` for every Mosquitto make target. |

## Consequence

The previous blocker was derived from an **unrelated build architecture** (the generic
CMake+cJSON+system-OpenSSL recipe), not from this provisioner. It was therefore not a valid
source-derived blocker, exactly as Central found.

The genuine gap is narrower: this environment lacks `curl`-reachable pinned archives only insofar as
network egress to `codeload.github.com` is restricted to an allowlist, and it lacks `perl` for the
OpenSSL `Configure` step if perl is absent. Those are **measurable** conditions and are checked
below by the actual prerequisite probe rather than asserted.

`MAXIMUM_TOTAL_R3_RECONSTRUCTIONS=1` remains **unspent**. No substantial reconstruction is attempted
while material connected-runner defects remain — which they do, at the time this record was written.
