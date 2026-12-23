#!/bin/sh
# Plays scenarios on Mojang's own server, which checks the players themselves.
# Usage: apps/players/official.sh --accept-eula PLAYERS WORK_DIR WORLD PORT [OPTION...]
# WORLD is flat or normal, and the options go to PLAYERS, such as --only join. With --survival, the server is
# in survival mode. --accept-eula says that you accept https://aka.ms/MinecraftEULA.
# The server is downloaded from Mojang into WORK_DIR, which must not be in the repository. Needs Java 25, from
# JAVA_HOME or the PATH.
set -eu

if [ $# -lt 5 ] || [ "$1" != --accept-eula ]; then
    sed -n 's/^# //; 2,4p' "$0" >&2
    exit 2
fi
players=$(realpath "$2") world=$4 port=$5
mkdir -p "$3"
cd "$3"
shift 5
java=${JAVA_HOME:+$JAVA_HOME/bin/}java

# 26.4.1
sha1=20079a472e74225dc17f924ae69eb7710b372f58
if ! echo "$sha1  server.jar" | sha1sum --check --status 2>/dev/null; then
    curl -fsS --retry 3 -o server.jar "https://piston-data.mojang.com/v1/objects/$sha1/server.jar"
    echo "$sha1  server.jar" | sha1sum --check --quiet
fi

# On peaceful, players in survival mode heal too fast to look at.
case " $* " in
    *" --survival "*) mode=survival difficulty=easy ;;
    *) mode=creative difficulty=peaceful ;;
esac
cat > server.properties <<END
level-name=world
level-type=minecraft\:$world
level-seed=1
gamemode=$mode
difficulty=$difficulty
online-mode=false
white-list=false
enforce-secure-profile=false
server-ip=127.0.0.1
server-port=$port
spawn-protection=0
view-distance=6
simulation-distance=6
END
echo eula=true > eula.txt
rm -rf world
"$players" operators .

"$java" -Xmx2G -jar server.jar nogui > server.log 2>&1 < /dev/null &
server=$!
trap 'kill $server 2>/dev/null || true; wait $server || true' EXIT
trap 'exit 143' INT TERM
"$players" "127.0.0.1:$port" --wait 180 "$@"
