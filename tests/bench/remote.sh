#!/bin/sh
# Plays the whole benchmark on a machine that has none of this repository. It needs no root, puts everything
# into the folder bloodcraft-bench where you start it, and goes on after you close the connection.
#
#     curl -fsSL https://raw.githubusercontent.com/GabeHirakawa/bloodcraft/main/tests/bench/remote.sh |
#         sh -s -- --accept-eula [--build build-12] [--rounds 3] [--scenario pasture] [--anyway]
#
# --accept-eula says that you accept Minecraft's license, https://aka.ms/MinecraftEULA, since this downloads
# and runs Mojang's server. Without --build it takes the newest release, and without --scenario, which you can
# repeat, it plays them all. It does not start while other
# programs keep the machine busy, unless you add --anyway.
set -eu

REPOSITORY=https://github.com/GabeHirakawa/bloodcraft
JAVA_URL=https://github.com/adoptium/temurin25-binaries/releases/download/jdk-25.0.5.1%2B2/OpenJDK25U-jre_x64_linux_hotspot_25.0.5.1_2.tar.gz
JAVA_SHA256=2edef9e4f81ec5ee426d023336d4cfbd7b4644e99884e7a73a6a867b70b17acf
PYTHON_URL=https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.13.18%2B20261215-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz
PYTHON_SHA256=ff74eb4cbfedf13968cb04545b4626bbcd1c05bf976f7dbaa625cb5143ef44b7
PROGRAM=bloodcraft-linux-x86_64

fail() {
    echo "$*" >&2
    exit 1
}

# fetch URL FILE SHA256
fetch() {
    if [ -f "$2" ] && echo "$3  $2" | sha256sum -c --status; then return; fi
    curl -fSL --progress-bar -o "$2" "$1"
    echo "$3  $2" | sha256sum -c --status || fail "$1 has the wrong checksum"
}

# In a function, so that a download that breaks off runs nothing.
main() {
    accepted='' anyway='' build='' rounds=3 scenarios=''
    while [ $# -gt 0 ]; do
        case $1 in
            --accept-eula) accepted=yes ;;
            --anyway) anyway=--anyway ;;
            --build) build=${2:?--build needs a name}; shift ;;
            --scenario) scenarios="$scenarios --scenario ${2:?--scenario needs a name}"; shift ;;
            --rounds) rounds=${2:?--rounds needs a number}; shift ;;
            *) fail "unknown option $1" ;;
        esac
        shift
    done
    [ "$accepted" ] || fail "This runs Mojang's server. Read https://aka.ms/MinecraftEULA and add --accept-eula if you accept it."

    [ "$(uname -s) $(uname -m)" = "Linux x86_64" ] || fail "This needs Linux on x86-64."
    for tool in curl tar gzip sha256sum setsid taskset; do
        command -v "$tool" > /dev/null || fail "This needs the program $tool."
    done
    grep -qw avx2 /proc/cpuinfo || fail "Bloodcraft needs a processor with AVX2."
    glibc=$(getconf GNU_LIBC_VERSION 2> /dev/null | sed 's/.* //')
    [ "$(printf '%s\n' 2.36 "${glibc:-0}" | sort -V | head -n 1)" = 2.36 ] ||
        fail "Bloodcraft needs glibc 2.36, as in Debian 12 or Ubuntu 24.04, and this is ${glibc:-another library}."
    [ "$(awk '/^MemAvailable/ { print $2 }' /proc/meminfo)" -gt 7000000 ] || fail "This needs 7 GB of free memory."
    [ "$(df -Pk . | awk 'NR == 2 { print $4 }')" -gt 6000000 ] || fail "This needs 6 GB of free disk space here."

    mkdir -p bloodcraft-bench/downloads
    cd bloodcraft-bench
    folder=$(pwd)
    if [ -f pid ] && kill -0 "$(cat pid)" 2> /dev/null; then fail "It runs already. See $folder/results.txt, or stop it with $folder/stop.sh."; fi

    if [ -z "$build" ]; then
        build=$(curl -fsSI "$REPOSITORY/releases/latest" | tr -d '\r' | sed -n 's|^[Ll]ocation: .*/tag/||p')
        [ "$build" ] || fail "There is no release to measure."
    fi
    echo "Fetching Bloodcraft $build, Java and what else it needs into $folder"
    curl -fsSL -o downloads/SHA256SUMS "$REPOSITORY/releases/download/$build/SHA256SUMS"
    fetch "$REPOSITORY/releases/download/$build/$PROGRAM" "downloads/$PROGRAM" \
        "$(sed -n "s/ [ *]$PROGRAM\$//p" downloads/SHA256SUMS)"
    chmod +x "downloads/$PROGRAM"
    "downloads/$PROGRAM" --help 2>&1 | grep -q "^usage" || fail "Bloodcraft does not run here: $("downloads/$PROGRAM" --help 2>&1)"
    curl -fsSL -o downloads/source.tar.gz "$REPOSITORY/archive/refs/tags/$build.tar.gz"
    fetch "$JAVA_URL" downloads/java.tar.gz "$JAVA_SHA256"
    rm -rf source java
    mkdir source java
    tar -xzf downloads/source.tar.gz -C source --strip-components 1
    tar -xzf downloads/java.tar.gz -C java --strip-components 1
    if python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2> /dev/null; then
        python=$(command -v python3)
    else
        fetch "$PYTHON_URL" downloads/python.tar.gz "$PYTHON_SHA256"
        rm -rf python
        tar -xzf downloads/python.tar.gz
        python=$folder/python/bin/python3
    fi
    # GitHub writes the commit into the archive.
    commit=$(gzip -dc downloads/source.tar.gz | head -c 1024 | tr -d '\0' | sed -n 's/.*comment=\([0-9a-f]\{40\}\).*/\1/p')

    cat > stop.sh << 'EOF'
#!/bin/sh
# Stops the benchmark. After that, the whole folder can be deleted.
cd "$(dirname "$0")" || exit
[ -f pid ] || exit 0
pid=$(cat pid)
# Only if it is still this benchmark, and with it every server and bot that it started.
if grep -qs "tests.bench" "/proc/$pid/cmdline"; then
    kill -TERM "-$pid"
    sleep 5
    kill -KILL "-$pid" 2> /dev/null
fi
rm -f pid
echo "Stopped."
EOF
    chmod +x stop.sh

    echo "Looking for quiet processor cores"
    cd source
    chosen=$("$python" -m tests.bench.cores $anyway)
    server_cpus=${chosen%% *}
    port=${chosen##* }
    load_cpus=${chosen#* }
    load_cpus=${load_cpus% *}
    workers=$(echo "$load_cpus" | tr ',' '\n' | wc -l)
    echo "The servers get the processors $server_cpus and the players $load_cpus. Port $port, reachable from this machine only."

    rm -f ../results.json
    echo "Started. The first numbers come in a few minutes." > ../results.txt
    # Paper leaves a folder in the user's cache otherwise.
    XDG_CACHE_HOME=$folder/cache JAVA_HOME=$folder/java setsid nohup "$python" -m tests.bench "$folder/work" --accept-eula --out "$folder/results.json" \
        --program "$folder/downloads/$PROGRAM" --program-version "$build ($(echo "$commit" | cut -c 1-7))" \
        --rounds "$rounds" $scenarios --port "$port" --server-cpus "$server_cpus" --load-cpus "$load_cpus" --workers "$workers" \
        > ../log.txt 2>&1 < /dev/null &
    echo $! > ../pid
    sleep 2
    kill -0 "$(cat ../pid)" 2> /dev/null || fail "It did not start: $(tail -n 5 ../log.txt)"

    cat << EOF

It runs in the background now, and you can close this connection.
  See how far it is, with the numbers so far:  cat $folder/results.txt
  See what it is doing:                        tail $folder/log.txt
  Stop it:                                     $folder/stop.sh
  Remove everything, once it has stopped:      rm -r $folder
When results.txt says that every run is done, send back $folder/results.json.
EOF
}

main "$@"
