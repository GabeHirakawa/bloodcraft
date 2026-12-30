#!/bin/sh
# Builds the example plugins, runs them on a Bloodcraft that this starts, and plays the scenarios about them.
# Needs Clang 19 and wasm-ld 19 or newer. If the default ones are older, set BLOOD_CC and BLOOD_WASM_LD.
# Usage: apps/players/plugins.sh PLAYERS BLOODCRAFT WORK_DIR
set -eu

if [ $# != 3 ]; then
    echo "usage: apps/players/plugins.sh PLAYERS BLOODCRAFT WORK_DIR" >&2
    exit 2
fi
players=$(realpath "$1")
bloodcraft=$(realpath "$2")
mkdir -p "$3"
work=$(realpath "$3")/plugins
address=127.0.0.1:25580
rm -rf "$work"
mkdir -p "$work/plugins/keeper"

cd "$(dirname "$0")/../.."
tools/wasmtime/download.sh "$work/plugins"
for name in doorway greeter homes keeper older quiet; do tools/plugins/build.sh "examples/$name" "$work/plugins/$name.wasm"; done
# One that translates stands next to the clients, so that the others see packets of this version.
mv "$work/plugins/older.wasm" "$work/plugins/zz_older.wasm"
echo "no plugin" > "$work/plugins/broken.wasm"
printf 'keep minecraft:beacon\nhide creeper\n' > "$work/plugins/keeper/rules.txt"

cd "$work"
"$players" operators .
echo spawn-protection=0 > server.properties
"$bloodcraft" "$address" --offline --world world > server.log 2>&1 &
server=$!
trap 'kill -TERM $server 2>/dev/null' INT TERM
outcome=0
"$players" "$address" --wait 60 --only plugins --only doorway --only filtered_packets --only older_clients || outcome=$?
kill -TERM $server
wait $server || outcome=$?
# expect WHAT FILE: the file holds the words.
expect() { grep -q "$1" "$2" || { echo "no \"$1\" in $2" >&2; outcome=1; }; }
expect "the world is saved" server.log
expect "plugin broken broke and is off" server.log
expect "mill" plugins/homes/homes.txt
if [ $outcome != 0 ]; then cat server.log; fi
exit $outcome
