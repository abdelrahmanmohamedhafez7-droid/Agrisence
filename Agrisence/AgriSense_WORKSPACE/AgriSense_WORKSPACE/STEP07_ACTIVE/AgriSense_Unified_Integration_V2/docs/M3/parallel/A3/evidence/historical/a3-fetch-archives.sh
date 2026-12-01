#!/usr/bin/env bash
set -euxo pipefail
R="$1"
fetch(){ # file url
  if [ -f "$R/$1" ] || [ -f "$R/src/$1" ]; then echo "SKIP_EXISTS $1"; else
    curl -fL --retry 3 --max-time 600 "$2" -o "$R/src/$1"; fi
}
cd "$R/src"
fetch cpython-3.12.12.tar.gz https://codeload.github.com/python/cpython/tar.gz/refs/tags/v3.12.12 && mv -f cpython-3.12.12.tar.gz "$R/"
fetch zlib.tar.gz        https://codeload.github.com/madler/zlib/tar.gz/refs/tags/v1.3.1
fetch openssl.tar.gz     https://codeload.github.com/openssl/openssl/tar.gz/refs/tags/openssl-3.0.20
fetch sqlite.tar.gz      https://codeload.github.com/weiwenhao/nature-sqlite/tar.gz/refs/heads/main
fetch sqlite-header.tar.gz https://codeload.github.com/nodejs/node/tar.gz/d795edb56765d4ec743bcda5a0c1452bed74de0c
fetch bzip.tar.gz        https://codeload.github.com/libarchive/bzip2/tar.gz/refs/tags/bzip2-1.0.8
fetch xz.tar.gz          https://codeload.github.com/tukaani-project/xz/tar.gz/refs/tags/v5.4.1
fetch ffi.tar.gz         https://codeload.github.com/libffi/libffi/tar.gz/refs/tags/v3.4.4
fetch glvnd.tar.gz       https://codeload.github.com/NVIDIA/libglvnd/tar.gz/refs/tags/v1.6.0
fetch xorgproto.tar.gz   https://codeload.github.com/wep21/xorgproto/tar.gz/refs/tags/xorgproto-2022.1
fetch chromium-net.tar.gz https://codeload.github.com/hanpfei/chromium-net/tar.gz/9df8ce98c2a14fb60c2f581853011e32eb4bed0f
