#!/bin/sh
# Downloads the library that runs plugins as DIR/libwasmtime.so, unless it is there already.
# Usage: tools/wasmtime/download.sh DIR
#
# After a change of the version, compare the declarations in pkg/wasm/host.c with the new headers:
#   clang -std=gnu11 -fsyntax-only -DBLOODCRAFT_WASMTIME_HEADERS -include wasmtime.h -I HEADERS pkg/wasm/host.c
set -eu

if [ $# != 1 ]; then
    echo "usage: tools/wasmtime/download.sh DIR" >&2
    exit 2
fi
# 48 gets fixes for security until August 2028. Newer ones may need changes in pkg/wasm.
version=48.0.12
case $(uname -m) in
x86_64) arch=x86_64 sha256=90dc896b79480ac4725cad43cb2a3b9173eaf7501e3bdae919dc1c285723455c ;;
aarch64) arch=aarch64 sha256=2c2407ed739838156898a7b07f66ff79785a50ecf05340e942b3ea5f29057423 ;;
*)
    echo "there is no Wasmtime for $(uname -m) here" >&2
    exit 1
    ;;
esac
mkdir -p "$1"
if [ -e "$1/libwasmtime.so" ]; then exit; fi
name=wasmtime-v$version-$arch-linux-c-api
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
curl -fsSL --retry 3 -o "$scratch/$name.tar.xz" "https://github.com/bytecodealliance/wasmtime/releases/download/v$version/$name.tar.xz"
echo "$sha256  $scratch/$name.tar.xz" | sha256sum --check --quiet
tar -xJf "$scratch/$name.tar.xz" -C "$scratch" "$name/lib/libwasmtime.so"
mv "$scratch/$name/lib/libwasmtime.so" "$1/libwasmtime.so"
