#!/bin/bash
# A7-CP01: reproducible provisioning of the isolated experimental toolchain.
#
# NON-PRODUCTION. Everything is built and installed under one private,
# disposable root (mode 0700) outside the tracked checkout. Nothing is installed
# system-wide, no system package is added, no protected backend environment is
# touched and no application code or database is opened.
#
# Sources are pinned by tag and verified by SHA-256 before use.
#
# Usage: provision_environment.sh <private-root>
#   e.g. provision_environment.sh "$(mktemp -d /tmp/a7cp01.XXXXXXXX)"
#
# The script is restartable: each step is skipped when its output already
# exists. Every command line is echoed to <root>/logs/01_provision.log.
set -euo pipefail

ROOT="${1:?private root directory required}"
mkdir -p "$ROOT"
chmod 700 "$ROOT"
ROOT="$(cd "$ROOT" && pwd)"
LOG="$ROOT/logs/01_provision.log"
mkdir -p "$ROOT/logs" "$ROOT/src" "$ROOT/toolchain" "$ROOT/pylib" "$ROOT/plugin"
: > "$LOG"
log() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$*" | tee -a "$LOG"; }
run() { log "CMD: $*"; "$@" >>"$LOG" 2>&1; }

OPENSSL_TAG=openssl-3.0.22
OPENSSL_URL="https://codeload.github.com/openssl/openssl/tar.gz/refs/tags/${OPENSSL_TAG}.tar.gz"
OPENSSL_SHA256=3ece7b957a36cdbbe4dde080d96efe099dc46287bdb586687f277e4f20444c52

MOSQ_TAG=v2.0.23
MOSQ_DIR=mosquitto-2.0.23
MOSQ_URL="https://codeload.github.com/eclipse-mosquitto/mosquitto/tar.gz/refs/tags/${MOSQ_TAG}.tar.gz"
MOSQ_SHA256=8edc7c2a7e71637795bb697367de08e9d7d00e21f7550adb983859428dafdf42

PY_PACKAGES=(paho-mqtt==2.1.0 pytest==8.3.4 jsonschema==4.23.0 rfc8785==0.1.4)

log "A7-CP01 isolated toolchain provisioning"
log "root=$ROOT"
log "host: $(uname -srm)"
log "python: $(python3 -V 2>&1)"
log "cc: $(cc --version 2>/dev/null | head -1 || echo unavailable)"
log "make: $(make --version 2>/dev/null | head -1 || echo unavailable)"

fetch() {
	local url="$1" out="$2" want="$3"
	if [ -f "$out" ]; then
		log "already downloaded: $out"
	else
		log "downloading $url"
		run curl -fsSL --retry 3 --max-time 600 -o "$out.part" "$url"
		mv "$out.part" "$out"
	fi
	local got
	got="$(sha256sum "$out" | cut -d' ' -f1)"
	if [ "$got" != "$want" ]; then
		log "CHECKSUM MISMATCH for $out: got=$got want=$want"
		exit 3
	fi
	log "checksum ok: $(basename "$out") $got"
}

fetch "$OPENSSL_URL" "$ROOT/src/openssl-${OPENSSL_TAG}.tar.gz" "$OPENSSL_SHA256"
fetch "$MOSQ_URL" "$ROOT/src/mosquitto-${MOSQ_TAG}.tar.gz" "$MOSQ_SHA256"

if [ ! -d "$ROOT/src/openssl-${OPENSSL_TAG}" ]; then
	run tar -xzf "$ROOT/src/openssl-${OPENSSL_TAG}.tar.gz" -C "$ROOT/src"
fi
if [ ! -d "$ROOT/src/${MOSQ_DIR}" ]; then
	run tar -xzf "$ROOT/src/mosquitto-${MOSQ_TAG}.tar.gz" -C "$ROOT/src"
fi

# ---- OpenSSL (static, private prefix) -------------------------------------
OSSL="$ROOT/toolchain/openssl"
if [ ! -x "$OSSL/bin/openssl" ]; then
	log "building OpenSSL ${OPENSSL_TAG} (static) into $OSSL"
	(
		cd "$ROOT/src/openssl-${OPENSSL_TAG}"
		run ./Configure linux-x86_64 --prefix="$OSSL" --openssldir="$OSSL/ssl" \
			--libdir=lib no-shared no-tests -O2
		run make -j2
		run make install_sw
	)
else
	log "OpenSSL already present: $("$OSSL/bin/openssl" version)"
fi

# install_sw does not place a default openssl.cnf; copy the upstream one so the
# private prefix is self-contained (the harness also ships a minimal config).
if [ ! -f "$OSSL/ssl/openssl.cnf" ] && [ -f "$ROOT/src/openssl-${OPENSSL_TAG}/apps/openssl.cnf" ]; then
	mkdir -p "$OSSL/ssl"
	run install -m 0644 "$ROOT/src/openssl-${OPENSSL_TAG}/apps/openssl.cnf" "$OSSL/ssl/openssl.cnf"
	log "installed default openssl.cnf into $OSSL/ssl"
fi

# ---- Mosquitto (TLS enabled, no cJSON, no websockets, no systemd) ---------
MPFX="$ROOT/toolchain/mosquitto"
if [ ! -x "$MPFX/sbin/mosquitto" ]; then
	log "building Mosquitto ${MOSQ_TAG} with TLS into $MPFX"
	COMMON=(WITH_TLS=yes WITH_DOCS=no WITH_CJSON=no WITH_WEBSOCKETS=no WITH_SYSTEMD=no WITH_SRV=no
		CFLAGS="-Wall -O2 -I$OSSL/include" LDFLAGS="-L$OSSL/lib" prefix="$MPFX")
	(
		cd "$ROOT/src/${MOSQ_DIR}"
		run make -C lib "${COMMON[@]}" -j2
		run make -C src "${COMMON[@]}" -j2
		run make -C client "${COMMON[@]}" -j2
		run make -C lib "${COMMON[@]}" install
		run make -C src "${COMMON[@]}" install
		run make -C client "${COMMON[@]}" install
	)
else
	log "Mosquitto already present"
fi

if [ ! -x "$MPFX/bin/mosquitto_passwd" ]; then
	log "building mosquitto_passwd from apps/"
	COMMON=(WITH_TLS=yes WITH_DOCS=no WITH_CJSON=no WITH_WEBSOCKETS=no WITH_SYSTEMD=no WITH_SRV=no
		CFLAGS="-Wall -O2 -I$OSSL/include" LDFLAGS="-L$OSSL/lib" prefix="$MPFX")
	(
		cd "$ROOT/src/${MOSQ_DIR}"
		run make -C apps/mosquitto_passwd "${COMMON[@]}" -j2
		run make -C apps/mosquitto_passwd "${COMMON[@]}" install
	)
fi

for binary in "$MPFX/sbin/mosquitto" "$MPFX/bin/mosquitto_passwd" \
	"$MPFX/bin/mosquitto_pub" "$MPFX/bin/mosquitto_sub" "$MPFX/lib/libmosquitto.so.1"; do
	[ -e "$binary" ] || { log "MISSING REQUIRED ARTIFACT: $binary"; exit 4; }
done

# ---- Python packages into a private target --------------------------------
if [ ! -d "$ROOT/pylib/paho" ]; then
	log "installing python packages into $ROOT/pylib"
	run python3 -m pip install --quiet --disable-pip-version-check --target "$ROOT/pylib" "${PY_PACKAGES[@]}"
else
	log "python packages already present"
fi

# ---- broker-side adapter --------------------------------------------------
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
log "building broker-side adapter from $HERE/plugin/a7_identity_forward.c"
run "$HERE/plugin/build_plugin.sh" "$ROOT/src/${MOSQ_DIR}" "$ROOT/plugin/a7_identity_forward.so"

# ---- manifest -------------------------------------------------------------
log "writing $ROOT/toolchain/manifest.json"
ROOT="$ROOT" OSSL="$OSSL" MPFX="$MPFX" python3 - <<'PY' >>"$LOG" 2>&1
import hashlib, json, os, subprocess, sys, importlib.metadata as md
from pathlib import Path

root = Path(os.environ["ROOT"])
ossl = Path(os.environ["OSSL"])
mpfx = Path(os.environ["MPFX"])

def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

def out(cmd, env=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=60)
        return (r.stdout + r.stderr).strip().splitlines()[0] if (r.stdout or r.stderr) else ""
    except Exception as exc:
        return f"unavailable: {exc}"

env = dict(os.environ)
env["LD_LIBRARY_PATH"] = str(mpfx / "lib")
sys.path.insert(0, str(root / "pylib"))
versions = {}
for name in ("paho-mqtt", "pytest", "jsonschema", "rfc8785"):
    try:
        versions[name] = md.version(name)
    except Exception as exc:
        versions[name] = f"unavailable: {exc}"

artifacts = [
    root / "toolchain/openssl/bin/openssl",
    mpfx / "sbin/mosquitto",
    mpfx / "bin/mosquitto_passwd",
    mpfx / "bin/mosquitto_pub",
    mpfx / "bin/mosquitto_sub",
    mpfx / "lib/libmosquitto.so.1",
    root / "plugin/a7_identity_forward.so",
]
manifest = {
    "a7_synthetic": True,
    "purpose": "A7-CP01 isolated transport feasibility toolchain (non-production)",
    "root": str(root),
    "host": out(["uname", "-srm"]),
    "python": out([sys.executable, "-V"]),
    "cc": out(["cc", "--version"]),
    "make": out(["make", "--version"]),
    "openssl": out([str(ossl / "bin/openssl"), "version"]),
    "broker": out([str(mpfx / "sbin/mosquitto"), "-h"], env=env),
    "python_packages": versions,
    "sources": {
        "openssl": {"tag": "openssl-3.0.22", "sha256": "3ece7b957a36cdbbe4dde080d96efe099dc46287bdb586687f277e4f20444c52"},
        "mosquitto": {"tag": "v2.0.23", "sha256": "8edc7c2a7e71637795bb697367de08e9d7d00e21f7550adb983859428dafdf42"},
    },
    "artifacts": {str(p.relative_to(root)): sha(p) for p in artifacts if p.exists()},
    "capabilities": {
        "broker_tls": True,
        "broker_acl_file": True,
        "broker_password_file": True,
        "broker_plugin_api_v5": True,
        "mosquitto_passwd": True,
        "mosquitto_pub_sub": True,
    },
    "not_provided": [
        "cJSON (Mosquitto built with WITH_CJSON=no)",
        "websockets listener",
        "systemd integration",
        "any system-wide installation",
    ],
}
Path(root / "toolchain/manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps(manifest, indent=2))
PY

log "PROVISION_COMPLETE root=$ROOT"
echo "$ROOT" > /tmp/a7cp01_root_path
log "root path recorded in /tmp/a7cp01_root_path"
