#!/bin/sh
# Compiles a plugin that is written in Blood. Needs Blood, and Clang and wasm-ld 19 or newer. If the default ones are
# older, name others:
#   BLOOD_CC=clang-19 BLOOD_WASM_LD=wasm-ld-19 tools/plugins/build.sh examples/homes server/plugins/homes.wasm
# Usage: tools/plugins/build.sh PACKAGE OUTPUT
set -eu
if [ $# != 2 ]; then
    echo "usage: tools/plugins/build.sh PACKAGE OUTPUT" >&2
    exit 2
fi
exec blood build "$1" --release --opt s --target wasm32-unknown-unknown --emit cdylib -o "$2"
