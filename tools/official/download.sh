#!/bin/sh
# Downloads Mojang's server as DIR/server.jar, unless it is there already. Never commit it.
# Usage: tools/official/download.sh DIR
set -eu

# 26.4.1
sha1=20079a472e74225dc17f924ae69eb7710b372f58
cd "$1"
if ! echo "$sha1  server.jar" | sha1sum --check --status 2>/dev/null; then
    curl -fsS --retry 3 -o server.jar "https://piston-data.mojang.com/v1/objects/$sha1/server.jar"
    echo "$sha1  server.jar" | sha1sum --check --quiet
fi
