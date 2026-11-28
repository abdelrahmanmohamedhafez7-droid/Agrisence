#!/usr/bin/env bash
set -euxo pipefail
R=${AGRISENCE_RUNTIME_ROOT:-/home/user/.cache/agrisence-b32}
D=$R/deps
mkdir -p "$R/src" "$D/include" "$D/lib"
cd "$R/src"
fetch(){ curl -fL --retry 2 --max-time 180 "$2" -o "$1"; sha256sum "$1"; }
test -f zlib.tar.gz || fetch zlib.tar.gz https://codeload.github.com/madler/zlib/tar.gz/refs/tags/v1.3.1
echo '17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c  zlib.tar.gz' | sha256sum -c -
test -f openssl.tar.gz || fetch openssl.tar.gz https://codeload.github.com/openssl/openssl/tar.gz/refs/tags/openssl-3.0.20
echo 'ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece  openssl.tar.gz' | sha256sum -c -
test -f sqlite.tar.gz || fetch sqlite.tar.gz https://codeload.github.com/weiwenhao/nature-sqlite/tar.gz/refs/heads/main
echo '33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4  sqlite.tar.gz' | sha256sum -c -
test -f sqlite-header.tar.gz || fetch sqlite-header.tar.gz https://codeload.github.com/nodejs/node/tar.gz/d795edb56765d4ec743bcda5a0c1452bed74de0c
echo '6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d  sqlite-header.tar.gz' | sha256sum -c -
test -f bzip.tar.gz || fetch bzip.tar.gz https://codeload.github.com/libarchive/bzip2/tar.gz/refs/tags/bzip2-1.0.8
echo 'db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df  bzip.tar.gz' | sha256sum -c -
test -f xz.tar.gz || fetch xz.tar.gz https://codeload.github.com/tukaani-project/xz/tar.gz/refs/tags/v5.4.1
echo '65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1  xz.tar.gz' | sha256sum -c -
test -f ffi.tar.gz || fetch ffi.tar.gz https://codeload.github.com/libffi/libffi/tar.gz/refs/tags/v3.4.4
echo '828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867  ffi.tar.gz' | sha256sum -c -
for f in zlib openssl sqlite bzip xz ffi; do test ! -e "$f"; mkdir "$f"; tar -xf "$f.tar.gz" -C "$f" --strip-components=1; done
cd "$R/src/zlib"; ./configure --prefix="$D"; make -j2; make install
cd "$R/src/openssl"; ./config --prefix="$D" --openssldir="$D/ssl" shared no-tests; make -j2; make install_sw
cd "$R/src/sqlite"
tar -xOf "$R/src/sqlite-header.tar.gz" node-d795edb56765d4ec743bcda5a0c1452bed74de0c/deps/sqlite/sqlite3.h > "$D/include/sqlite3.h"
echo 'abd1514e0351f79393d1be882830afdb40a8099e8257f311f0bfdf8486f11bea  '"$D/include/sqlite3.h" | sha256sum -c -
gcc -O2 -fPIC -shared -Wl,-soname,libsqlite3.so.0 -DSQLITE_ENABLE_FTS3 -DSQLITE_ENABLE_FTS3_PARENTHESIS -DSQLITE_ENABLE_FTS4 -DSQLITE_ENABLE_FTS5 -DSQLITE_ENABLE_RTREE lib/sqlite3.c -o "$D/lib/libsqlite3.so.0" -lm -ldl -lpthread
ln -sf libsqlite3.so.0 "$D/lib/libsqlite3.so"
cd "$R/src/bzip"; make -j2 CFLAGS='-O2 -fPIC -Wall' libbz2.a; cp bzlib.h "$D/include/"; cp libbz2.a "$D/lib/"
# Match installed liblzma 5.4.1 and libffi 3.4.4 ABI to upstream headers.
cp -R "$R/src/xz/src/liblzma/api/lzma" "$D/include/"; cp "$R/src/xz/src/liblzma/api/lzma.h" "$D/include/"
ln -sf /usr/lib/x86_64-linux-gnu/liblzma.so.5 "$D/lib/liblzma.so"
cp "$R/src/ffi/include/ffi.h.in" "$R/src/ffi/include/ffi.h.in.orig"
