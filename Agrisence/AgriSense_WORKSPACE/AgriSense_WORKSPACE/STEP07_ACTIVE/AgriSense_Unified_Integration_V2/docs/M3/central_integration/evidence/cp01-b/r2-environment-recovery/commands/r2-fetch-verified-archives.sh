#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
CROOT=/home/user/central-integration-cp01-b-r2-arena-d047b5b9-attempt-001/a3-runtime
R="$CROOT/runtime"
export HOME="$CROOT/home" XDG_CACHE_HOME="$CROOT/cache" TMPDIR="$CROOT/tmp" PIP_CACHE_DIR="$CROOT/pip-cache"
mkdir -p "$R/src"
fetch() {
  local output=$1 url=$2 expected=$3
  test ! -e "$output" && test ! -L "$output"
  curl -fL --retry 2 --max-time 600 --proto '=https' -o "$output" "$url"
  printf '%s  %s\n' "$expected" "$output" | sha256sum -c -
}
fetch "$R/cpython-3.12.12.tar.gz" 'https://codeload.github.com/python/cpython/tar.gz/refs/tags/v3.12.12' '75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c'
fetch "$R/src/zlib.tar.gz" 'https://codeload.github.com/madler/zlib/tar.gz/refs/tags/v1.3.1' '17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c'
fetch "$R/src/openssl.tar.gz" 'https://codeload.github.com/openssl/openssl/tar.gz/refs/tags/openssl-3.0.20' 'ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece'
fetch "$R/src/sqlite.tar.gz" 'https://codeload.github.com/weiwenhao/nature-sqlite/tar.gz/refs/heads/main' '33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4'
fetch "$R/src/sqlite-header.tar.gz" 'https://codeload.github.com/nodejs/node/tar.gz/d795edb56765d4ec743bcda5a0c1452bed74de0c' '6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d'
fetch "$R/src/bzip.tar.gz" 'https://codeload.github.com/libarchive/bzip2/tar.gz/refs/tags/bzip2-1.0.8' 'db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df'
fetch "$R/src/xz.tar.gz" 'https://codeload.github.com/tukaani-project/xz/tar.gz/refs/tags/v5.4.1' '65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1'
fetch "$R/src/ffi.tar.gz" 'https://codeload.github.com/libffi/libffi/tar.gz/refs/tags/v3.4.4' '828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867'
fetch "$R/src/glvnd.tar.gz" 'https://codeload.github.com/NVIDIA/libglvnd/tar.gz/refs/tags/v1.6.0' 'e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf'
fetch "$R/src/xorgproto.tar.gz" 'https://codeload.github.com/wep21/xorgproto/tar.gz/refs/tags/xorgproto-2022.1' '78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675'
fetch "$R/src/chromium-net.tar.gz" 'https://codeload.github.com/hanpfei/chromium-net/tar.gz/9df8ce98c2a14fb60c2f581853011e32eb4bed0f' 'cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01'
sha256sum "$R/cpython-3.12.12.tar.gz" "$R/src/"{zlib,openssl,sqlite,sqlite-header,bzip,xz,ffi,glvnd,xorgproto,chromium-net}.tar.gz > "$CROOT/evidence/source-archives.sha256"
echo 'VERIFIED_SOURCE_ARCHIVES=11/11; NO_BUILD_CONTENT_EXECUTED_BY_THIS_SCRIPT'
