#!/bin/sh
# Plays every scenario on a Bloodcraft that this starts, in parts on several servers at once.
# Usage: apps/players/run.sh PLAYERS BLOODCRAFT WORK_DIR [PARTS]
# Leaves a log for each part in WORK_DIR. Fails if a scenario does, or if a server does not stop well.
set -eu

if [ $# -lt 3 ]; then
    echo "usage: apps/players/run.sh PLAYERS BLOODCRAFT WORK_DIR [PARTS]" >&2
    exit 2
fi
players=$(realpath "$1")
bloodcraft=$(realpath "$2")
mkdir -p "$3"
work=$(realpath "$3")
parts=${4:-3}
port=25565

# play NAME PORT SERVER_OPTION PLAYERS_OPTION...
play() (
    name=$1 address=127.0.0.1:$2 mode=$3
    shift 3
    rm -rf "${work:?}/$name"
    mkdir "$work/$name"
    cd "$work/$name"
    "$players" operators .
    "$bloodcraft" "$address" --offline $mode --world world > server.log 2>&1 &
    server=$!
    trap 'kill -TERM $server' INT TERM
    outcome=0
    "$players" "$address" --wait 60 "$@" > players.log 2>&1 || outcome=$?
    kill -TERM $server
    wait $server || outcome=$?
    grep -q "the world is saved" server.log || outcome=1
    exit $outcome
)

runs=
for part in $(seq "$parts"); do
    play "part$part" $((port + part)) "" --part "$part/$parts" &
    runs="$runs part$part:$!"
done
play survival $port --survival --survival &
runs="$runs survival:$!"

failed=0
for run in $runs; do
    name=${run%:*}
    outcome=0
    wait "${run#*:}" || outcome=$?
    echo "== $name"
    cat "$work/$name/players.log"
    if [ $outcome != 0 ]; then
        failed=1
        echo "== the server of $name"
        tail -n 200 "$work/$name/server.log"
    fi
done
exit $failed
