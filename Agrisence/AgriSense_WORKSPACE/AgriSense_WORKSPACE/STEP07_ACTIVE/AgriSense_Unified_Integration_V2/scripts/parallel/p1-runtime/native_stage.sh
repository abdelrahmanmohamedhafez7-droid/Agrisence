#!/usr/bin/env bash
# Private CP03 stages. Keep failed build trees for diagnosis; never overwrite an install.
set -Eeuo pipefail
umask 077
stage=${1:-}
R=${AGRISENCE_RUNTIME_ROOT:?Supply the absolute private runtime prefix}
D=$R/deps
S=$(cd "$(dirname "$0")/../../.." && pwd)
[[ $(realpath -e "$R") == "$R" && -d $R && -O $R && $(stat -c %a "$R") == 700 ]] || exit 10
REPO=$(git -C "$S" rev-parse --show-toplevel)
[[ $R != "$REPO" && $R != "$REPO/"* ]] || exit 10
for dir in src deps build-tools; do
  [[ -d $R/$dir && -O $R/$dir && $(realpath -e "$R/$dir") == "$R/$dir" ]] || exit 10
done
export PATH="$R/build-tools/bin:/usr/bin:/bin" LD_LIBRARY_PATH="$D/lib:$D/lib64"
export PKG_CONFIG_PATH="$D/lib/pkgconfig:$D/share/pkgconfig" PKG_CONFIG_LIBDIR="$D/lib/pkgconfig:$D/share/pkgconfig"
export AGRISENSE_DB_PATH="$R/cp03-probe.db"
export CPPFLAGS="-I$D/include" LDFLAGS="-L$D/lib -L$D/lib64 -Wl,-rpath,$D/lib -Wl,-rpath,$D/lib64"
export LIBSQLITE3_CFLAGS="-I$D/include" LIBSQLITE3_LIBS="-L$D/lib -lsqlite3"
export ZLIB_CFLAGS="-I$D/include" ZLIB_LIBS="-L$D/lib -lz"
export LIBFFI_CFLAGS="-I$D/include" LIBFFI_LIBS="-L$D/lib -lffi"
export LIBLZMA_CFLAGS="-I$D/include" LIBLZMA_LIBS="-L$D/lib -llzma"
export BZIP2_CFLAGS="-I$D/include" BZIP2_LIBS="-L$D/lib -lbz2"
case $stage in foundation-check) failure=12;; configure|python) failure=13;; gl|gl-check) failure=14;; *) exit 2;; esac
trap 'echo "stage=$stage failed at line $LINENO (command exit $?)" >&2; exit "$failure"' ERR
if [[ $stage == gl-check && -n ${TMPDIR:-} ]]; then
  probe_dir=$(mktemp -d "$TMPDIR/p1-gl-probe.XXXXXXXX")
else
  probe_dir=$(mktemp -d "$R/cp03-probe.XXXXXXXX")
fi
trap 'rm -f -- "$probe_dir/probe" "$probe_dir/probe.c"; rmdir -- "$probe_dir"' EXIT
ffi_probe() {
  dpkg-query -W libffi8
  sha256sum "$D/include/ffi.h" "$D/include/ffitarget.h" /usr/lib/x86_64-linux-gnu/libffi.so.8
  test "$(realpath "$D/lib/libffi.so")" = "$(realpath /usr/lib/x86_64-linux-gnu/libffi.so.8)"
  cat >"$probe_dir/probe.c" <<'C'
#include <ffi.h>
#include <stdio.h>
static int add(int x, int y) { return x + y; }
int main(void) {
  ffi_cif cif;
  ffi_type *types[] = {&ffi_type_sint, &ffi_type_sint};
  int a = 19, b = 23;
  ffi_arg result = 0;
  void *args[] = {&a, &b};
  if (ffi_prep_cif(&cif, FFI_DEFAULT_ABI, 2, &ffi_type_sint, types) != FFI_OK) return 1;
  ffi_call(&cif, FFI_FN(add), &result, args);
  printf("ffi_call result=%d\n", (int)result);
  return (int)result != 42;
}
C
  gcc -Wall -Wextra -I"$D/include" "$probe_dir/probe.c" -L"$D/lib" -lffi -o "$probe_dir/probe"
  ldd "$probe_dir/probe"
  "$probe_dir/probe"
}
case $stage in
foundation-check)
  test "$(cat "$R/cp03-native.exit")" = 0
  [[ $(dpkg-query -W -f='${Version}' libffi8) == 3.4.4-* ]]
  [[ $(dpkg-query -W -f='${Version}' liblzma5) == 5.4.1-* ]]
  sed -e 's/@VERSION@/3.4.4/g' -e 's/@TARGET@/X86_64/g' -e 's/@HAVE_LONG_DOUBLE@/1/g' -e 's/@FFI_EXEC_TRAMPOLINE_TABLE@/0/g' "$R/src/ffi/include/ffi.h.in" > "$probe_dir/probe.c"
  if [[ -e $D/include/ffi.h ]]; then cmp "$probe_dir/probe.c" "$D/include/ffi.h"; else cp "$probe_dir/probe.c" "$D/include/ffi.h"; fi
  if [[ -e $D/include/ffitarget.h ]]; then cmp "$R/src/ffi/src/x86/ffitarget.h" "$D/include/ffitarget.h"; else cp "$R/src/ffi/src/x86/ffitarget.h" "$D/include/"; fi
  if [[ ! -e $D/lib/libffi.so && ! -L $D/lib/libffi.so ]]; then ln -s /usr/lib/x86_64-linux-gnu/libffi.so.8 "$D/lib/libffi.so"; fi
  ffi_probe
  printf '%s  %s\n' abd1514e0351f79393d1be882830afdb40a8099e8257f311f0bfdf8486f11bea "$D/include/sqlite3.h" | sha256sum -c -
  "$D/bin/openssl" version | grep '^OpenSSL 3\.0\.20 '
  cat >"$probe_dir/probe.c" <<'C'
#include <stdio.h>
#include <string.h>
#include <sqlite3.h>
#include <zlib.h>
#include <bzlib.h>
#include <lzma.h>
int main(void) {
 sqlite3 *db = NULL;
 puts(sqlite3_libversion()); puts(sqlite3_sourceid());
 printf("zlib %s %s\nbzip2 %s\nlzma %s\n", ZLIB_VERSION, zlibVersion(), BZ2_bzlibVersion(), lzma_version_string());
 if (sqlite3_open(":memory:", &db) || sqlite3_exec(db,"SELECT 1",NULL,NULL,NULL) || sqlite3_close(db)) return 1;
 return strcmp(sqlite3_libversion(), "3.50.4") || strcmp(sqlite3_sourceid(), "2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3") || strcmp(ZLIB_VERSION,"1.3.1") || strcmp(zlibVersion(),"1.3.1") || strncmp(BZ2_bzlibVersion(),"1.0.8",5) || strcmp(lzma_version_string(),"5.4.1");
}
C
  gcc -Wall -I"$D/include" "$probe_dir/probe.c" -L"$D/lib" -lsqlite3 -lz -lbz2 -llzma -o "$probe_dir/probe"
  ldd "$probe_dir/probe"
  "$probe_dir/probe"
  sha256sum "$D"/lib/{libsqlite3.so.0,libz.so.1,libbz2.a,liblzma.so} "$D"/lib64/{libssl.so.3,libcrypto.so.3}
  ;;
configure)
  ffi_probe
  printf '%s  %s\n' 75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c "$R/cpython-3.12.12.tar.gz" | sha256sum -c -
  test ! -e "$R/python312"
  mkdir "$R/src/cpython"
  tar -xf "$R/cpython-3.12.12.tar.gz" -C "$R/src/cpython" --strip-components=1
  cd "$R/src/cpython"
  ./configure --prefix="$R/python312" --with-openssl="$D" --with-ensurepip=install 2>&1 | tee "$R/cp03-configure.log"
  grep -E 'checking for stdlib extension module _ctypes\.\.\. yes$' "$R/cp03-configure.log"
  grep -E '^MODULE__CTYPES_STATE=yes$' config.log
  ;;
python)
  ffi_probe
  cd "$R/src/cpython"
  test ! -e "$R/python312" && test ! -e "$R/venv"
  grep -E '^MODULE__CTYPES_STATE=yes$' config.log
  make -j2
  make install
  "$R/python312/bin/python3.12" -m venv "$R/venv"
  ;;
gl)
  test -x "$R/venv/bin/python"
  export AGRISENCE_BUILD_TOOLS="$R/build-tools/bin"
  bash "$S/scripts/f02_b3_2_runtime/build-gl.sh"
  ;;
gl-check)
  test "$(cat "$R/cp03-gl.exit")" = 0
  grep -E '^Project version: 1\.6\.0$' "$R/glvnd-build/meson-logs/meson-log.txt"
  cd "$D/include"
  sha256sum -c <<'HASHES'
2729bdaaedca5f579178b16b716d197e2dbf046178da30b5fe0712e99b03e13f  X11/Xlib.h
ea4aaf64f74d19ac557754b524c0b97c34c96e54216b6f5616928e9327bbf50a  X11/extensions/Xext.h
75e5c27b78992d62b584bb2c0f48b652692858b4cdf1f2d2ed1c37e4506f999b  xcb/xcb.h
HASHES
  dpkg-query -W libx11-6 libxext6
  pkg-config --cflags --libs x11 xext
  cat >"$probe_dir/probe.c" <<'C'
#include <X11/Xlib.h>
#include <X11/extensions/Xext.h>
#include <X11/Xproto.h>
#include <X11/extensions/extutil.h>
#include <GL/glx.h>
#include <dlfcn.h>
#include <stdio.h>
int main(void) {
 XExtensionInfo *info = XextCreateExtension();
 if (!info) return 1;
 XextDestroyExtension(info);
 if (!XInitThreads() || !glXGetProcAddressARB((const GLubyte *)"glGetString")) return 2;
 void *dispatch = dlopen("libGLdispatch.so.0", RTLD_NOW);
 if (!dispatch) return 3;
 dlclose(dispatch);
 puts("X11/Xext calls and headless GLX symbol resolution passed; no display opened");
 return 0;
}
C
  flags=$(pkg-config --cflags --libs x11 xext)
  read -r -a args <<< "$flags"
  gcc -Wall "$probe_dir/probe.c" "${args[@]}" -lGL -ldl -o "$probe_dir/probe"
  ldd "$probe_dir/probe"
  "$probe_dir/probe"
  for lib in libGL.so.1 libGLX.so.0 libGLdispatch.so.0; do
    sha256sum "$D/lib/$lib"
    ldd "$D/lib/$lib"
    readelf -d "$D/lib/$lib" | grep -E 'NEEDED|SONAME|RUNPATH'
  done
  ldd "$D/lib/libGL.so.1" | grep -F "libGLX.so.0 => $D/lib/"
  ldd "$D/lib/libGL.so.1" | grep -F "libGLdispatch.so.0 => $D/lib/"
  ;;
esac
