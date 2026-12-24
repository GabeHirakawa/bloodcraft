#!/bin/sh
# Extracts Minecraft's game data with the official server and regenerates the tables of
# pkg/gamedata, pkg/loot, pkg/trading, pkg/blocks, pkg/advancements and pkg/trials.
# Needs: a Java 25 JDK ($JAVA_HOME or `java` on PATH), blood, curl, python3, sha1sum.
# Usage: tools/extract/run.sh [WORK_DIR]
# The work directory keeps Mojang's jar and the extracted JSON between runs. Never commit it.
set -eu

version=26.4.1
manifest=https://piston-meta.mojang.com/mc/game/version_manifest_v2.json

root=$(cd "$(dirname "$0")/../.." && pwd)
work=${1:-${XDG_CACHE_HOME:-$HOME/.cache}/bloodcraft/$version}
java=${JAVA_HOME:+$JAVA_HOME/bin/}java

mkdir -p "$work/run"
work=$(cd "$work" && pwd)
jar=$work/server.jar

# Prints the value at a path of keys in the JSON on stdin; `id=X` picks a list's matching element.
json() {
    python3 -I -c '
import json, sys
value = json.load(sys.stdin)
for key in sys.argv[1:]:
    if key.startswith("id="):
        value = next(v for v in value if v["id"] == key[3:])
    else:
        value = value[key]
print(value)' "$@"
}

if [ ! -f "$jar" ]; then
    url=$(curl -fsS "$manifest" | json versions "id=$version" url)
    package=$(curl -fsS "$url")
    server=$(printf '%s' "$package" | json downloads server url)
    sha1=$(printf '%s' "$package" | json downloads server sha1)
    curl -fsS "$server" -o "$jar.part"
    echo "$sha1  $jar.part" | sha1sum -c - >/dev/null
    mv "$jar.part" "$jar"
fi

cd "$work/run"
echo "Running Mojang's data generator"
"$java" -DbundlerMainClass=net.minecraft.data.Main -jar "$jar" \
    --reports --server --output "$work/generated" >"$work/generator.log" 2>&1 ||
    { tail -20 "$work/generator.log" >&2; exit 1; }

echo "Extracting what it leaves out"
classpath=$(find "$PWD/versions/$version" "$PWD/libraries" -name '*.jar' | tr '\n' ':')
"$java" -cp "$classpath" "$root/tools/extract/Extract.java" "$work/extracted" \
    >"$work/extract.log" 2>&1 || { tail -20 "$work/extract.log" >&2; exit 1; }

# In a workspace of its own: this one does not load while a table and its struct differ, which is just
# when the tables have to be written again.
rm -rf "$work/workspace"
mkdir -p "$work/workspace/apps"
cp -R "$root/apps/datagen" "$work/workspace/apps/"
printf 'Workspace {\n    toolchain: "%s"\n    members: ["apps/*"]\n}\n' \
    "$(sed -n 's/.*toolchain: "\(.*\)".*/\1/p' "$root/workspace.blood")" >"$work/workspace/workspace.blood"
cd "$work/workspace"
exec blood run datagen.main -- "$work" "$root/pkg"
