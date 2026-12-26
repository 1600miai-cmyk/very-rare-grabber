#!/usr/bin/env bash
# Slim ffmpeg for the packaged app (used by the build workflow, on Ubuntu).
#
# The ffmpeg that imageio-ffmpeg ships has ~70 extra libraries (x265, AV1 encoders,
# OpenCL, subtitles, ...) the app never uses: ~105 MB. This one keeps ALL of FFmpeg's own
# formats, codecs, filters and protocols and adds only what the app's formats need:
# LAME (MP3), Opus + libvpx (WebM), x264 (the converter's MP4, MOV and MKV), dav1d (reads AV1,
# which YouTube uses above 1080p) and the system TLS for https (thumbnail fallback). x264 makes this ffmpeg GPL (v3 with OpenSSL on Linux).
# Result: a third of its size, same features for the app.
#
#   tools/build_ffmpeg.sh windows OUTDIR   # cross-compiles ffmpeg.exe with mingw-w64
#   tools/build_ffmpeg.sh linux   OUTDIR
set -euo pipefail
TARGET=$1
OUT=$(realpath -m "$2")
mkdir -p "$OUT"
FF=7.1.1 OPUS=1.5.2 VPX=1.15.0 LAME=3.100 DAV1D=1.5.0
X264=31e19f92f00c7003fa115047ce50978bc98c3a0d   # its stable branch has no version numbers
W=$(mktemp -d)
P=$W/prefix
J=$(nproc)
cd "$W"
# get URL DIR: unpack a source tarball (or $SRC/<file name> when given, for offline tests)
get() {
  local f=${1##*/}
  if [ -n "${SRC:-}" ] && ls "$SRC"/*"$3"* >/dev/null 2>&1; then f=$(ls "$SRC"/*"$3"* | head -1); else
    curl -fsSL --retry 4 -o "$f" "$1"; fi
  mkdir -p "$2" && tar xf "$f" -C "$2" --strip-components=1
}
get "https://ffmpeg.org/releases/ffmpeg-$FF.tar.xz" ffmpeg "ffmpeg_$FF"
get "https://downloads.xiph.org/releases/opus/opus-$OPUS.tar.gz" opus "opus_$OPUS"
get "https://github.com/webmproject/libvpx/archive/refs/tags/v$VPX.tar.gz" libvpx "libvpx_$VPX"
get "https://downloads.sourceforge.net/project/lame/lame/$LAME/lame-$LAME.tar.gz" lame "lame-$LAME"
get "https://code.videolan.org/videolan/x264/-/archive/$X264/x264-$X264.tar.gz" x264 "x264-$X264"
get "https://downloads.videolan.org/pub/videolan/dav1d/$DAV1D/dav1d-$DAV1D.tar.xz" dav1d "dav1d-$DAV1D"

if [ "$TARGET" = windows ]; then
  H=x86_64-w64-mingw32
  HOST=(--host=$H)
  VPXT=x86_64-win64-gcc; export CROSS=$H-
  X264X=(--host=$H --cross-prefix=$H-)
  DAV1DX=(--cross-file package/crossfiles/x86_64-w64-mingw32.meson)
  FFX=(--cross-prefix=$H- --target-os=mingw32 --arch=x86_64 --enable-w32threads
       --enable-schannel --extra-ldflags="-static -L$P/lib")
  EXE=ffmpeg.exe
else
  HOST=()
  VPXT=x86_64-linux-gcc
  X264X=()
  DAV1DX=()
  FFX=(--enable-pthreads --enable-openssl --enable-version3 --extra-ldflags="-L$P/lib")
  EXE=ffmpeg
fi
export PKG_CONFIG_PATH=$P/lib/pkgconfig PKG_CONFIG_LIBDIR=$P/lib/pkgconfig

(cd lame && ./configure "${HOST[@]}" --prefix=$P --enable-static --disable-shared \
   --disable-frontend --disable-decoder --disable-gtktest -q && make -j$J -s && make install -s)
(cd opus && ./configure "${HOST[@]}" --prefix=$P --enable-static --disable-shared \
   --disable-doc --disable-extra-programs -q && make -j$J -s && make install -s)
(cd libvpx && ./configure --target=$VPXT --prefix=$P --enable-static --disable-shared \
   --disable-examples --disable-tools --disable-docs --disable-unit-tests --enable-vp9-highbitdepth \
   >/dev/null && make -j$J -s && make install -s)
(cd x264 && ./configure "${X264X[@]}" --prefix=$P --enable-static --enable-pic --disable-cli \
   --disable-opencl --bit-depth=8 --chroma-format=420 >/dev/null && make -j$J -s && make install -s)
(cd dav1d && sed -i '/exe_wrapper/d' package/crossfiles/*.meson && meson setup out "${DAV1DX[@]}" --prefix=$P --libdir=lib --buildtype=release \
   --default-library=static -Denable_tools=false -Denable_tests=false >/dev/null && ninja -C out install >/dev/null)
unset CROSS

if [ "$TARGET" = linux ]; then
  # pkg-config only looks in our own folder, so describe the system's OpenSSL there:
  # a GPL ffmpeg refuses it unless it can see that it is version 3
  cat > "$P/lib/pkgconfig/openssl.pc" <<EOF
Name: OpenSSL
Description: the system's OpenSSL
Version: $(env -u PKG_CONFIG_PATH -u PKG_CONFIG_LIBDIR pkg-config --modversion openssl)
Libs: -lssl -lcrypto
EOF
fi

cd ffmpeg
./configure --prefix=$P --pkg-config=pkg-config --pkg-config-flags=--static \
  --extra-cflags="-I$P/include" "${FFX[@]}" --extra-libs="-lm" \
  --disable-autodetect --enable-zlib \
  --disable-debug --disable-doc --disable-ffplay --disable-ffprobe \
  --enable-gpl --enable-libx264 --enable-libdav1d --enable-libmp3lame --enable-libopus \
  --enable-libvpx \
  --enable-static --disable-shared
make -j$J
make install
cp "$P/bin/$EXE" "$OUT/$EXE"
ls -la "$OUT/$EXE"
