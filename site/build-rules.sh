#!/bin/sh
# Compiles the block rules for the island at the top of the page into src/lib/island/rules.wasm.
# Needs Blood and Clang 19 or newer. Name them in BLOOD_CC and BLOOD_WASM_LD if they are not the default ones:
#   BLOOD_CC=clang-20 BLOOD_WASM_LD=wasm-ld-20 site/build-rules.sh
set -eu
cd "$(dirname "$0")/.."
blood build pkg/island --release --opt s --target wasm32-unknown-unknown --emit cdylib -o site/src/lib/island/rules.wasm
