#!/bin/bash
set -euo pipefail
LOG=/tmp/rbuild/build.log
exec >>"$LOG" 2>&1
echo "=== BUILD START $(date -u +%FT%TZ) ==="
R=/tmp/rbuild
PREFIX=$R/prefix
mkdir -p "$R/src" "$R/build" "$PREFIX"
cd "$R/src"
for t in zlib openssl sqlite cpython; do
  [ -d "$R/build/$t" ] && rm -rf "$R/build/$t"
  mkdir -p "$R/build/$t"
  tar xzf "$t.tgz" -C "$R/build/$t" --strip-components=1
  echo "extracted $t"
done

echo "=== zlib ==="
cd "$R/build/zlib"
./configure --prefix="$PREFIX" >/dev/null
make -j"$(nproc)" >/dev/null
make install >/dev/null
echo "zlib OK: $(ls $PREFIX/lib/libz.so* | head -1)"

echo "=== openssl 3.0.20 ==="
cd "$R/build/openssl"
./config --prefix="$PREFIX" --openssldir="$PREFIX/ssl" shared zlib-dynamic \
  -I"$PREFIX/include" -L"$PREFIX/lib" >/dev/null
make -j"$(nproc)" >/dev/null
make install_sw >/dev/null
echo "openssl OK: $(LD_LIBRARY_PATH=$PREFIX/lib $PREFIX/bin/openssl version)"

echo "=== sqlite 3.50.4 (static, for CPython's _sqlite3) ==="
cd "$R/build/sqlite"
./configure --prefix="$PREFIX" --disable-shared --enable-static >/dev/null
make -j"$(nproc)" sqlite3.c sqlite3.h >/dev/null 2>&1 || make -j"$(nproc)" >/dev/null
cp sqlite3.c sqlite3.h "$PREFIX/include/" 2>/dev/null || true
cp .libs/libsqlite3.a "$PREFIX/lib/" 2>/dev/null || true
[ -f sqlite3.c ] && echo "sqlite OK: sqlite3.c present" || echo "sqlite FAILED"

echo "=== cpython 3.12.12 ==="
cd "$R/build/cpython"
export CPPFLAGS="-I$PREFIX/include"
export LDFLAGS="-L$PREFIX/lib -Wl,-rpath,$PREFIX/lib"
export LD_LIBRARY_PATH="$PREFIX/lib"
./configure --prefix="$PREFIX" --enable-shared --with-ensurepip=install \
  --with-openssl="$PREFIX" >/dev/null
make -j"$(nproc)" >/dev/null
make install >/dev/null
echo "cpython installed"
LD_LIBRARY_PATH="$PREFIX/lib" "$PREFIX/bin/python3.12" -VV
LD_LIBRARY_PATH="$PREFIX/lib" "$PREFIX/bin/python3.12" -c "import sqlite3,ssl;print('sqlite',sqlite3.sqlite_version);print('ssl',ssl.OPENSSL_VERSION)"
echo "=== BUILD DONE $(date -u +%FT%TZ) ==="
