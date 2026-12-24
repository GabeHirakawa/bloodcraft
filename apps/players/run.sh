#!/bin/sh
# Plays every scenario on a Bloodcraft that this starts, in parts on several servers at once.
# Usage: apps/players/run.sh [--short] PLAYERS BLOODCRAFT WORK_DIR [SHARE]
# With --short, plays only a few that everything else rests on, and stops and starts the server between them.
# If SERVER_JAR names Mojang's server.jar, also plays what needs vanilla's data, on a server that reads it.
# SHARE divides the servers over several machines: 1/2 plays on every second one, 2/2 on the others.
# Leaves a log for each part in WORK_DIR. Fails if a scenario does, or if a server does not stop well.
set -eu

is_short=
if [ "${1:-}" = --short ]; then
    is_short=yes
    shift
fi
if [ $# -lt 3 ]; then
    echo "usage: apps/players/run.sh [--short] PLAYERS BLOODCRAFT WORK_DIR [SHARE]" >&2
    exit 2
fi
players=$(realpath "$1")
bloodcraft=$(realpath "$2")
mkdir -p "$3"
work=$(realpath "$3")
share=${4:-1/1}
parts=4
port=25565

# play NAME PORT SERVER_OPTION PLAYERS_OPTION...
play() (
    name=$1 address=127.0.0.1:$2 mode=$3
    shift 3
    mkdir -p "$work/$name"
    cd "$work/$name"
    "$players" operators .
    "$players" pack .
    # The players that are not operators build at the spawn too.
    echo spawn-protection=0 > server.properties
    "$bloodcraft" "$address" --offline $mode --world world > server.log 2>&1 &
    server=$!
    trap 'kill -TERM $server' INT TERM
    outcome=0
    "$players" "$address" --wait 60 "$@" >> players.log 2>&1 || outcome=$?
    kill -TERM $server
    wait $server || outcome=$?
    grep -q "the world is saved" server.log || outcome=1
    exit $outcome
)

rm -rf "$work"/part* "$work/survival" "$work/jar" "$work/short"
if [ $is_short ]; then
    outcome=0
    # The second time, the server has to load the world that it saved.
    play short $port "" --only join --only movement --only chat --only block_changes &&
        play short $port "" --only join --only chunks || outcome=$?
    cat "$work/short/players.log"
    if [ $outcome != 0 ]; then tail -n 200 "$work/short/server.log"; fi
    exit $outcome
fi

# Whether the next server is in our share.
servers=0
is_ours() {
    servers=$((servers + 1))
    [ $(((servers - 1) % ${share#*/})) = $((${share%/*} - 1)) ]
}

runs=
for part in $(seq "$parts"); do
    is_ours || continue
    play "part$part" $((port + part)) "" --jar none --part "$part/$parts" &
    runs="$runs part$part:$!"
done
if is_ours; then
    play survival $port --survival --survival &
    runs="$runs survival:$!"
fi
if ! is_ours; then
    :
elif [ -n "${SERVER_JAR:-}" ]; then
    # The parts take the ports after the first. The seed is that of official.sh, whose spawn has level ground.
    play jar $((port + parts + 1)) "--server-jar $(realpath "$SERVER_JAR") --seed 1" --jar only &
    runs="$runs jar:$!"
else
    echo "SERVER_JAR is not set: leaving out the scenarios that need vanilla's data"
fi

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
