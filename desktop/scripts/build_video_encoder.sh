#!/usr/bin/env bash
# Build the same portable encoder from corresponding source on every desktop.
set -e

destination=$1
source_cache=$2
mkdir -p "$destination" "$source_cache"
destination=$(cd "$destination" && pwd)
source_cache=$(cd "$source_cache" && pwd)
ffmpeg=ffmpeg-9.1
x264=x264-31e19f92f00c7003fa115047ce50978bc98c3a0d
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
prefix="$work/x264-install"

verified_archive() {
    local name=$1 url=$2 expected=$3 file="$source_cache/$1"
    if [[ ! -f "$file" ]]; then
        curl --fail --silent --show-error --location --retry 2 -o "$work/$name" "$url"
        mv "$work/$name" "$file"
    fi
    local digest
    if command -v sha256sum >/dev/null; then
        digest=$(sha256sum "$file")
    else
        digest=$(shasum -a 256 "$file")
    fi
    [[ "${digest%% *}" == "$expected" ]] || { printf 'Source archive digest mismatch: %s\n' "$file" >&2; exit 1; }
    printf '%s  %s\n' "$expected" "$name" >> "$work/SOURCES.sha256"
}

verified_archive "$ffmpeg.tar.xz" "https://ffmpeg.org/releases/$ffmpeg.tar.xz" 1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433
verified_archive "$x264.tar.gz" "https://codeload.github.com/mirror/x264/tar.gz/${x264#x264-}" d053c9d86988d6bc78237ca5205865c5ddf99c98ef4cd9927eec8f6d388f6dd9

tar -xf "$source_cache/$ffmpeg.tar.xz" -C "$work"
tar -xf "$source_cache/$x264.tar.gz" -C "$work"
x264_target=()
ffmpeg_target=()
executable=ffmpeg
jobs=${VASE_ENCODER_JOBS:-4}
case "$(uname -s)" in
    Darwin)
        export MACOSX_DEPLOYMENT_TARGET=15.0
        ;;
    MINGW*|MSYS*|UCRT*)
        x264_target+=(--host=x86_64-w64-mingw32)
        ffmpeg_target+=(--target-os=mingw32 --extra-ldflags=-static)
        executable=ffmpeg.exe
        ;;
    *)
        printf 'Build the desktop video encoder on native macOS or Windows.\n' >&2
        exit 1
        ;;
esac

(
    cd "$work/$x264"
    ./configure --prefix="$prefix" --enable-static --enable-pic \
        --disable-cli --disable-opencl --disable-asm "${x264_target[@]}"
    make -j "$jobs"
    make install
)
(
    cd "$work/$ffmpeg"
    if ! PKG_CONFIG_PATH="$prefix/lib/pkgconfig" ./configure \
        --enable-gpl --enable-libx264 --disable-autodetect --disable-network \
        --disable-everything --enable-protocol=file,pipe \
        --enable-demuxer=rawvideo,matroska,mov,avi,gif \
        --enable-muxer=mov,avi,gif,rawvideo \
        --enable-decoder=rawvideo,vp8,vp9,av1,h264,mpeg4,gif \
        --enable-encoder=rawvideo,libx264,mpeg4,gif \
        --enable-parser=vp8,vp9,av1,h264,mpeg4video \
        --enable-filter=scale,format,split,palettegen,paletteuse,setpts,fps,null,trim \
        --disable-doc --disable-debug --disable-x86asm --disable-ffplay --disable-ffprobe \
        --disable-shared --enable-static --pkg-config-flags=--static "${ffmpeg_target[@]}"; then
        tail -80 ffbuild/config.log >&2
        exit 1
    fi
    make -j "$jobs" "$executable"
    "./$executable" -hide_banner -encoders > "$work/encoders.txt" 2>&1
    for needed in libx264 mpeg4 gif; do
        grep -Eq "[[:space:]]$needed[[:space:]]" "$work/encoders.txt"
    done
    install -m 0755 "$executable" "$destination/$executable"
    install -m 0644 COPYING.GPLv2 LICENSE.md "$destination/"
)
install -m 0644 "$work/$x264/COPYING" "$destination/x264-COPYING"
install -m 0644 "$source_cache/$ffmpeg.tar.xz" "$source_cache/$x264.tar.gz" "$destination/"
install -m 0644 "$0" "$destination/build-video-encoder.sh"
install -m 0644 "$work/SOURCES.sha256" "$destination/"
"$destination/$executable" -buildconf > "$destination/configuration.txt" 2>&1
