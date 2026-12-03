# G01 private runtime recovery — bounded procedure

Synthetic Arena-only development tooling. This is not a production bootstrap, a portability guarantee or permission for another reconstruction. Obtain explicit Central authorization before any future rebuild. Never overwrite an existing root or `/tmp/a7cp01_root_path`: the existing provisioner writes that pointer at completion. Do not upload toolchain bundles, keys, credentials, run directories or archives to Git.

The authorized provisioner is `harness/provision_environment.sh`, committed Git blob `4ded466c5cef88063d41249855a0c221c5ee16d7`. It downloads and checks **before extraction**:

* `https://codeload.github.com/openssl/openssl/tar.gz/refs/tags/openssl-3.0.22` — SHA-256 `3ece7b957a36cdbbe4dde080d96efe099dc46287bdb586687f277e4f20444c52`
* `https://codeload.github.com/eclipse-mosquitto/mosquitto/tar.gz/refs/tags/v2.0.23` — SHA-256 `8edc7c2a7e71637795bb697367de08e9d7d00e21f7550adb983859428dafdf42`

Before an authorized run, check exact clean committed source, approved branch, origin and object identity; inspect free space/memory, x86-64 Linux, Python 3.11.2, pip, GNU cc/make, curl, tar, perl, install and namespace capability. The observed recovery used Debian GCC 12.2.0 and GNU Make 4.3. The provisioner configures OpenSSL `linux-x86_64 --libdir=lib no-shared no-tests -O2`; Mosquitto uses `WITH_TLS=yes WITH_DOCS=no WITH_CJSON=no WITH_WEBSOCKETS=no WITH_SYSTEMD=no WITH_SRV=no`, private OpenSSL includes/libs, `-Wall -O2`, and `make -j2`. Adapter build flags and source are in the committed `harness/plugin/build_plugin.sh` and `a7_identity_forward.c`.

Only after the above checks, and with a specifically authorized fresh empty root, the core invocation is:

```sh
H="$CHECKOUT/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/A7/harness"
test ! -e /tmp/a7cp01_root_path
R=$(mktemp -d /tmp/a7cp01-recovery.XXXXXXXX)
chmod 700 "$R"
python3 "$H/a7h/private_root.py" toolchain "$R"
test -z "$(ls -A "$R")"
"$H/provision_environment.sh" "$R"
```

Check each command and abort on failure; the snippet alone is not a complete qualification or retry authorization. Root validation checks only literal path, canonical root, owner and permissions. Do not rely on the pointer as authority, reuse partial output as qualified, or rerun the restartable provisioner after a failed allowed reconstruction without renewed authorization. Record the actual private root and complete provisioner log privately; extract only screened nonsecret build commands, versions and hashes for evidence.

The provisioner pins `paho-mqtt==2.1.0`, `pytest==8.3.4`, `jsonschema==4.23.0`, `rfc8785==0.1.4`; these are **not** a transitive lock. This recovery observed: attrs 26.1.0, iniconfig 2.3.1, jsonschema-specifications 2025.9.1, packaging 26.4, pluggy 1.7.0, referencing 0.37.0, rpds-py 2026.9.1 and typing_extensions 4.16.0, in addition to the four pins. Actual distribution `RECORD` digests and requirements are captured in the associated screened qualification evidence; downloaded wheel/archive hashes were not retained. Versions may change on a future recovery.

Qualification requires rehashing actual archives, committed adapter source and every native output against the actual manifest; inspecting actual ELF architecture and native linkage (including private `libmosquitto` resolution); verifying versions and package imports actually resolve to the private target; enumerating all installed distributions; validating root ownership; and proving broker, adapter and TLS capabilities through an isolated live selected-profile probe. Freeze all identities before execution and recheck afterward. An absent optional `file` utility caused the first observation collector in this recovery to exit 1; `readelf -h` subsequently supplied actual ELF architecture without rebuilding. Record this diagnostic, not a fictitious successful first collector. Historical binaries may differ: source and version agreement is not binary equivalence.

Before any broker dispatch create a fresh validated run root and a verified distinct `unshare -Urn` namespace with loopback only and no routes; observe inside connectivity, process/listener ownership and teardown. Host-loopback alone is insufficient because of platform port mirroring. Run only the committed focused controls authorized at that time, capture real commands/exit statuses and screen selected evidence. The global authoritative guard remains disabled. Temporary paths may disappear between sessions. No officially documented Arena durable private artifact store was identified in the available task/tool interface; this is a limited read-only discovery, not proof that no such service exists.
