#!/usr/bin/env bash
set -euxo pipefail
R=${AGRISENCE_RUNTIME_ROOT:-/home/user/.cache/agrisence-b32}
D=$R/deps
printf '%s  %s\n' 75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c "$R/cpython-3.12.12.tar.gz" | sha256sum -c -
# Generate libffi's public header for this x86_64 Linux target from the
# upstream 3.4.4 template and use the matching distribution 3.4.4 runtime.
sed -e 's/@VERSION@/3.4.4/g' -e 's/@TARGET@/X86_64/g' -e 's/@HAVE_LONG_DOUBLE@/1/g' -e 's/@FFI_EXEC_TRAMPOLINE_TABLE@/0/g' "$R/src/ffi/include/ffi.h.in" > "$D/include/ffi.h"
cp "$R/src/ffi/src/x86/ffitarget.h" "$D/include/"
ln -sf /usr/lib/x86_64-linux-gnu/libffi.so.8 "$D/lib/libffi.so"
cd "$R/src"
test ! -e cpython
mkdir cpython
tar -xf "$R/cpython-3.12.12.tar.gz" -C cpython --strip-components=1
cd cpython
export CPPFLAGS="-I$D/include" LDFLAGS="-L$D/lib -L$D/lib64 -Wl,-rpath,$D/lib -Wl,-rpath,$D/lib64"
export LIBSQLITE3_CFLAGS="-I$D/include" LIBSQLITE3_LIBS="-L$D/lib -lsqlite3"
export ZLIB_CFLAGS="-I$D/include" ZLIB_LIBS="-L$D/lib -lz"
export LIBFFI_CFLAGS="-I$D/include" LIBFFI_LIBS="-L$D/lib -lffi"
export LIBLZMA_CFLAGS="-I$D/include" LIBLZMA_LIBS="-L$D/lib -llzma"
export BZIP2_CFLAGS="-I$D/include" BZIP2_LIBS="-L$D/lib -lbz2"
export LD_LIBRARY_PATH="$D/lib:$D/lib64"
./configure --prefix="$R/python312" --with-openssl="$D" --with-ensurepip=install
make -j2
make install
"$R/python312/bin/python3.12" -m venv "$R/venv"
"$R/venv/bin/python" -c 'import sys,ssl,sqlite3,zlib,bz2,lzma,ctypes; print(sys.version,ssl.OPENSSL_VERSION,sqlite3.sqlite_version,sqlite3.connect(":memory:").execute("select sqlite_source_id()").fetchone()[0],zlib.ZLIB_VERSION,zlib.ZLIB_RUNTIME_VERSION)'
