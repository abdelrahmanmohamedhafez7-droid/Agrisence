#!/usr/bin/env bash
set -euxo pipefail
R=${AGRISENCE_RUNTIME_ROOT:-/home/user/.cache/agrisence-b32}; D=$R/deps; T=${AGRISENCE_BUILD_TOOLS:-/home/user/.cache/agrisence-f02/venv/bin}
export PATH="$T:$PATH" PKG_CONFIG_PATH="$D/lib/pkgconfig:$D/share/pkgconfig" LD_LIBRARY_PATH="$D/lib:$D/lib64"
cd "$R/src"
echo 'cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01  chromium-net.tar.gz' | sha256sum -c -
echo '78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675  xorgproto.tar.gz' | sha256sum -c -
echo 'e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf  glvnd.tar.gz' | sha256sum -c -
# Extract verified source afresh; reject pre-existing trees rather than trusting them.
test ! -e xorgproto && test ! -e glvnd
mkdir xorgproto glvnd
tar -xf xorgproto.tar.gz -C xorgproto --strip-components=1
tar -xf glvnd.tar.gz -C glvnd --strip-components=1
tar -xf chromium-net.tar.gz -C "$D/include" --strip-components=6 --wildcards '*/debian_wheezy_amd64-sysroot/usr/include/X11/*' '*/debian_wheezy_amd64-sysroot/usr/include/xcb/*'
meson setup "$R/xorg-build" "$R/src/xorgproto" --prefix="$D" --libdir=lib
meson install -C "$R/xorg-build"
ln -sf /usr/lib/x86_64-linux-gnu/libX11.so.6 "$D/lib/libX11.so"
ln -sf /usr/lib/x86_64-linux-gnu/libXext.so.6 "$D/lib/libXext.so"
cat > "$D/lib/pkgconfig/x11.pc" <<EOF
prefix=$D
libdir=\${prefix}/lib
includedir=\${prefix}/include
Name: X11
Description: system X11 runtime and upstream X11 headers
Version: 1.0
Libs: -L\${libdir} -lX11
Cflags: -I\${includedir}
EOF
cat > "$D/lib/pkgconfig/xext.pc" <<EOF
prefix=$D
libdir=\${prefix}/lib
includedir=\${prefix}/include
Name: Xext
Description: system Xext runtime and upstream X11 headers
Version: 1.0
Libs: -L\${libdir} -lXext
Cflags: -I\${includedir}
EOF
meson setup "$R/glvnd-build" "$R/src/glvnd" --prefix="$D" --libdir=lib -Dx11=enabled -Dglx=enabled -Degl=false -Dgles1=false -Dgles2=false
meson compile -C "$R/glvnd-build" -j2
meson install -C "$R/glvnd-build"
ls -l "$D/lib"/libGL*.so*
