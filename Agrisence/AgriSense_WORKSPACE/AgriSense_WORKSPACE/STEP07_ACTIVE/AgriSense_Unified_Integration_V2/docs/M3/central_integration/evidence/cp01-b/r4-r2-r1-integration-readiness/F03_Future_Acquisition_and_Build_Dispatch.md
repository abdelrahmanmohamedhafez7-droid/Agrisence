# F03 — future-only runtime acquisition and build dispatch

**Disposition: PREPARED / NOT EXECUTED.** No `curl`, package installation, extraction, compile, build recipe, application import, preflight, or runtime process was run. The commands below are for a later explicitly approved owner-side attempt only; they are not executable from the control-only orchestration API.

## Trust boundaries

- The eleven archive digests and four source-recipe digests below are immutable content pins. HTTPS transport to `codeload.github.com` and the external GitHub tag/commit namespace are acquisition inputs, not proof of source authorship or independent authority. A matching SHA-256 proves bytes match the recorded pin only.
- The six build-tool package versions and full build-tools freeze digest pin package inventory; they do not establish PyPI publisher trust, compiler/toolchain provenance, host ABI, or build reproducibility.
- `runtime.sh --build` dispatches network acquisition, native compilation, Python environment construction, and package installation from PyPI. Therefore it is a privileged owner-side action. The control-only interface accepts only four fixed host-substitute stages and cannot forward `argv`, a shell string, a script path, or an arbitrary command.
- This work does not issue Central authorization, select a signing key, or assert that the source pins have an upstream signature. A real owner-side attempt still requires trusted outer approval and independent observation.

## Preserved pins

| Archive | Acquisition URL | SHA-256 |
|---|---|---|
| `runtime/cpython-3.12.12.tar.gz` | `https://codeload.github.com/python/cpython/tar.gz/refs/tags/v3.12.12` | `75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c` |
| `runtime/src/zlib.tar.gz` | `https://codeload.github.com/madler/zlib/tar.gz/refs/tags/v1.3.1` | `17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c` |
| `runtime/src/openssl.tar.gz` | `https://codeload.github.com/openssl/openssl/tar.gz/refs/tags/openssl-3.0.20` | `ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece` |
| `runtime/src/sqlite.tar.gz` | `https://codeload.github.com/weiwenhao/nature-sqlite/tar.gz/refs/heads/main` | `33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4` |
| `runtime/src/sqlite-header.tar.gz` | `https://codeload.github.com/nodejs/node/tar.gz/d795edb56765d4ec743bcda5a0c1452bed74de0c` | `6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d` |
| `runtime/src/bzip.tar.gz` | `https://codeload.github.com/libarchive/bzip2/tar.gz/refs/tags/bzip2-1.0.8` | `db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df` |
| `runtime/src/xz.tar.gz` | `https://codeload.github.com/tukaani-project/xz/tar.gz/refs/tags/v5.4.1` | `65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1` |
| `runtime/src/ffi.tar.gz` | `https://codeload.github.com/libffi/libffi/tar.gz/refs/tags/v3.4.4` | `828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867` |
| `runtime/src/glvnd.tar.gz` | `https://codeload.github.com/NVIDIA/libglvnd/tar.gz/refs/tags/v1.6.0` | `e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf` |
| `runtime/src/xorgproto.tar.gz` | `https://codeload.github.com/wep21/xorgproto/tar.gz/refs/tags/xorgproto-2022.1` | `78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675` |
| `runtime/src/chromium-net.tar.gz` | `https://codeload.github.com/hanpfei/chromium-net/tar.gz/9df8ce98c2a14fb60c2f581853011e32eb4bed0f` | `cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01` |

Source recipes (current preserved pins):

| Recipe | SHA-256 |
|---|---|
| `scripts/f02_b3_2_runtime/runtime.sh` | `fa6aa4f7c9b0fe81641cf4300f765d3b71eedf307dab1a0a294bd52092ece2bd` |
| `scripts/f02_b3_2_runtime/build-native.sh` | `319ba07cea150feecd85129b1035649fd90eac4b16afd67f712f5ad12aa700b1` |
| `scripts/f02_b3_2_runtime/build-python.sh` | `5bbbff615e948bc33c2f0136c1c5000cc873cb49f60277faa1724aea9b5d0543` |
| `scripts/f02_b3_2_runtime/build-gl.sh` | `70e433da2cd1735835e385bb9afab96b2546c48494fb78101a62992a34aa799d` |

Build tools: `meson==1.9.2`, `ninja==1.13.0`, `pip==23.0.1`, `pkgconf==3.0.7.post0`, `pkgconfig==1.5.5`, `setuptools==66.1.1`; full freeze SHA-256 `60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2`. The pinned runtime package baseline remains 123 entries with SHA-256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. The remaining recorded runtime identities are CPython 3.12.12, SQLite 3.50.4 and source ID `2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3`, OpenSSL 3.0.20, zlib 1.3.1, and GLVND source 1.6.0.

## Exact future acquisition, verification and dispatch (do not execute in this checkpoint)

```bash
set -euo pipefail
umask 077
BACKEND=/absolute/path/to/AgriSense_Unified_Integration_V2
SCRIPT="$BACKEND/scripts/f02_b3_2_runtime"
ATTEMPT=/absolute/path/to/private-attempt
R="$ATTEMPT/runtime"
mkdir -m 700 "$ATTEMPT"
mkdir -m 700 "$R"
mkdir -m 700 "$R/src"
: "${ATTEMPT_ID:?trusted outer approval must supply a unique attempt ID}"
CHECKOUT="$(git -C "$BACKEND" rev-parse --show-toplevel)"
HEAD="$(git -C "$CHECKOUT" rev-parse HEAD)"
TREE="$(git -C "$CHECKOUT" rev-parse 'HEAD^{tree}')"
python3 - "$ATTEMPT" "$ATTEMPT_ID" "$HEAD" "$TREE" <<'PY'
import json,os,sys
from pathlib import Path
root=Path(sys.argv[1]); payload={'schema':'cp01b-r1-attempt-v1','attempt_id':sys.argv[2],'candidate_head':sys.argv[3],'candidate_tree':sys.argv[4],'runtime_relative_path':'runtime'}
fd=os.open(root/'.cp01b-attempt.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,'w') as stream: json.dump(payload,stream,sort_keys=True);stream.write('\n');stream.flush();os.fsync(stream.fileno())
PY
export AGRISENCE_RUNTIME_ROOT="$R"
cat > "$ATTEMPT/build-tools-freeze.txt" <<'TOOLS'
meson==1.9.2
ninja==1.13.0
pip==23.0.1
pkgconf==3.0.7.post0
pkgconfig==1.5.5
setuptools==66.1.1
TOOLS
printf '%s  %s\n' 60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2 "$ATTEMPT/build-tools-freeze.txt" | sha256sum -c -
python3 -m venv "$ATTEMPT/build-tools"
"$ATTEMPT/build-tools/bin/python" -m pip install --disable-pip-version-check -r "$ATTEMPT/build-tools-freeze.txt"
"$ATTEMPT/build-tools/bin/python" -m pip freeze --all > "$ATTEMPT/build-tools-observed.txt"
cmp "$ATTEMPT/build-tools-freeze.txt" "$ATTEMPT/build-tools-observed.txt"
export AGRISENCE_BUILD_TOOLS="$ATTEMPT/build-tools/bin"
PACKAGE_BASELINE="$BACKEND/docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt"
printf '%s  %s\n' 75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597 "$PACKAGE_BASELINE" | sha256sum -c -
test "$(wc -l < "$PACKAGE_BASELINE")" -eq 123
fetch_pin() { local path="$1" url="$2" digest="$3"; mkdir -p "$(dirname "$R/$path")"; curl -fL --retry 2 --max-time 180 "$url" -o "$R/$path"; printf '%s  %s\n' "$digest" "$R/$path" | sha256sum -c -; }
fetch_pin cpython-3.12.12.tar.gz https://codeload.github.com/python/cpython/tar.gz/refs/tags/v3.12.12 75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c
fetch_pin src/zlib.tar.gz https://codeload.github.com/madler/zlib/tar.gz/refs/tags/v1.3.1 17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c
fetch_pin src/openssl.tar.gz https://codeload.github.com/openssl/openssl/tar.gz/refs/tags/openssl-3.0.20 ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece
fetch_pin src/sqlite.tar.gz https://codeload.github.com/weiwenhao/nature-sqlite/tar.gz/refs/heads/main 33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4
fetch_pin src/sqlite-header.tar.gz https://codeload.github.com/nodejs/node/tar.gz/d795edb56765d4ec743bcda5a0c1452bed74de0c 6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d
fetch_pin src/bzip.tar.gz https://codeload.github.com/libarchive/bzip2/tar.gz/refs/tags/bzip2-1.0.8 db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df
fetch_pin src/xz.tar.gz https://codeload.github.com/tukaani-project/xz/tar.gz/refs/tags/v5.4.1 65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1
fetch_pin src/ffi.tar.gz https://codeload.github.com/libffi/libffi/tar.gz/refs/tags/v3.4.4 828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867
fetch_pin src/glvnd.tar.gz https://codeload.github.com/NVIDIA/libglvnd/tar.gz/refs/tags/v1.6.0 e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf
fetch_pin src/xorgproto.tar.gz https://codeload.github.com/wep21/xorgproto/tar.gz/refs/tags/xorgproto-2022.1 78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675
fetch_pin src/chromium-net.tar.gz https://codeload.github.com/hanpfei/chromium-net/tar.gz/9df8ce98c2a14fb60c2f581853011e32eb4bed0f cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01
# Persist the complete archive manifest at the attempt root and verify every downloaded file again.
cat > "$ATTEMPT/archive-pins.sha256" <<'PINS'
75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c  runtime/cpython-3.12.12.tar.gz
17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c  runtime/src/zlib.tar.gz
ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece  runtime/src/openssl.tar.gz
33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4  runtime/src/sqlite.tar.gz
6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d  runtime/src/sqlite-header.tar.gz
db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df  runtime/src/bzip.tar.gz
65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1  runtime/src/xz.tar.gz
828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867  runtime/src/ffi.tar.gz
e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf  runtime/src/glvnd.tar.gz
78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675  runtime/src/xorgproto.tar.gz
cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01  runtime/src/chromium-net.tar.gz
PINS
(cd "$ATTEMPT" && sha256sum -c archive-pins.sha256)
# Verify the four executable recipe identities before dispatch.
(cd "$BACKEND" && printf '%s\n' 'fa6aa4f7c9b0fe81641cf4300f765d3b71eedf307dab1a0a294bd52092ece2bd  scripts/f02_b3_2_runtime/runtime.sh' '319ba07cea150feecd85129b1035649fd90eac4b16afd67f712f5ad12aa700b1  scripts/f02_b3_2_runtime/build-native.sh' '5bbbff615e948bc33c2f0136c1c5000cc873cb49f60277faa1724aea9b5d0543  scripts/f02_b3_2_runtime/build-python.sh' '70e433da2cd1735835e385bb9afab96b2546c48494fb78101a62992a34aa799d  scripts/f02_b3_2_runtime/build-gl.sh' | sha256sum -c -)
# Explicitly approved owner-side build dispatch only; NOT part of control-only execution.
bash "$SCRIPT/runtime.sh" --build
```

The heredoc deliberately requires an independently reviewed manifest file not yet issued here; the command is a template, not a turnkey bypass. A later signed/approved dispatch packet must also fix the temporary-root mapping, owner identity, network policy, exact package freeze input and observed command sequence. In particular, the current shell's `--build` path additionally installs packages from the public package index, and is not authorized by this artifact.
