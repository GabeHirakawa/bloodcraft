#!/bin/sh
# Plays the scenarios of pkg/blocks on the official server and records what happens, as the
# expected behavior for pkg/blocks' tests.
# Needs: a Java 25 JDK ($JAVA_HOME or `java` on PATH), python3, and your acceptance of
# https://aka.ms/MinecraftEULA. The work directory keeps Mojang's jar between runs. Never commit it.
# Usage: tools/trace/run.sh --accept-eula [WORK_DIR]
set -eu

if [ "${1:-}" != --accept-eula ]; then
    echo "usage: tools/trace/run.sh --accept-eula [WORK_DIR]" >&2
    exit 2
fi
version=26.4.1
root=$(cd "$(dirname "$0")/../.." && pwd)
work=${2:-${XDG_CACHE_HOME:-$HOME/.cache}/bloodcraft/$version}
java=${JAVA_HOME:+$JAVA_HOME/bin/}java

mkdir -p "$work/run"
work=$(cd "$work" && pwd)
cd "$root"
python3 -c 'import sys, pathlib; from tests.players.reference import download; download(pathlib.Path(sys.argv[1]))' "$work"

cd "$work/run"
# Unpacks the server and its libraries.
[ -d versions ] || "$java" -DbundlerMainClass=net.minecraft.data.Main -jar "$work/server.jar" --help >/dev/null 2>&1
rm -rf trace-world
echo "eula=true" >eula.txt
cat >server.properties <<END
level-name=trace-world
level-type=minecraft\:flat
online-mode=false
server-ip=127.0.0.1
server-port=25571
max-tick-time=-1
difficulty=peaceful
generate-structures=false
END
classpath=$(find "$PWD/versions/$version" "$PWD/libraries" -name '*.jar' | tr '\n' ':')
"$java" --add-opens java.base/java.lang=ALL-UNNAMED -cp "$classpath" \
    "$root/tools/trace/Trace.java" "$root/pkg/blocks/traces/scenarios" "$root/pkg/blocks/traces/recorded" \
    >"$work/trace.log" 2>&1 || { tail -30 "$work/trace.log" >&2; exit 1; }
