#!/bin/bash
# FBNeoRageX Flatpak 빌드 (WSL/Linux). 결과: ../build_linux/FBNeoRageX.flatpak
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"; SRC="$(dirname "$HERE")"
W="${FP_WORK:-$HOME/fbnrx_flatpak}"      # 윈도우 드라이브(/mnt/c)는 느려서 리눅스 파일시스템에서 빌드
rm -rf "$W/stage"; mkdir -p "$W/stage"
cp -r "$SRC/CMakeLists.txt" "$SRC/resources.qrc" "$SRC/app.rc" "$SRC/src" "$SRC/assets" "$SRC/cmake" \
      "$SRC/names.txt" "$SRC/steamdeck_input_guide.txt" "$W/stage/"
cp "$HERE"/app.fbneoragex.FBNeoRageX.* "$W/"; cp "$HERE"/app.fbneoragex.FBNeoRageX.desktop "$HERE"/app.fbneoragex.FBNeoRageX.metainfo.xml "$W/stage/"
cd "$W"; rm -rf build
flatpak-builder --user --install-deps-from=flathub \
    --repo=repo build app.fbneoragex.FBNeoRageX.yml
mkdir -p "$SRC/build_linux"
flatpak build-bundle repo "$SRC/build_linux/FBNeoRageX.flatpak" app.fbneoragex.FBNeoRageX
ls -la "$SRC/build_linux/FBNeoRageX.flatpak"
