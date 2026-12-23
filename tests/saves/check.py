"""Checks saves and light against Mojang's own server.

    python3 tests/saves/check.py WORK_DIR SAVECHECK BLOODCRAFT --accept-eula

1. The official server generates a world, builds a few things in it and saves it.
2. `savecheck read` loads that world, and compares its heightmaps with ours.
3. `savecheck copy` saves it again as this server does, but leaves the light out.
4. The official server opens the copy, lights it, answers questions and saves the world.
5. `savecheck compare` checks that the blocks and biomes are still the same.
6. `savecheck light` compares the official server's light with ours.
7. Test players play on Bloodcraft in a new flat world, and the official server opens and saves it. Its
   blocks and light have to stay the same.
8. The official server puts entities there, Bloodcraft runs and saves the world once more, and the
   official server has to find them as they were.

The jar is downloaded into WORK_DIR from Mojang and must not be committed. Needs Java 25, from
$JAVA_HOME or the PATH.
"""

import argparse
import hashlib
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

JAR_SHA1 = "20079a472e74225dc17f924ae69eb7710b372f58"  # 26.4.1
JAR_URL = f"https://piston-data.mojang.com/v1/objects/{JAR_SHA1}/server.jar"
TIMEOUT = 240

PROPERTIES = {
    "server-ip": "127.0.0.1",
    "server-port": "25571",
    "online-mode": "false",
    # The server writes this into the world, and the test players build.
    "gamemode": "creative",
    "level-seed": "bloodcraft",
    "view-distance": "6",
    "simulation-distance": "6",
}

# Nothing may change between a save and the next one.
FREEZE = [
    "tick freeze",
    "gamerule random_tick_speed 0",
    "gamerule spawn_mobs false",
]

# High above the terrain, over the middle of chunk 0, 0: blocks with every kind of effect on light.
BUILD = [
    "fill -6 200 -6 22 200 22 minecraft:stone",
    "fill 0 201 0 15 206 15 minecraft:stone hollow",
    "setblock 4 202 4 minecraft:glowstone",
    "setblock 12 202 12 minecraft:torch",
    "fill 0 206 0 15 206 7 minecraft:stone_slab[type=bottom]",
    "fill 0 206 8 15 206 9 minecraft:stone_slab[type=top]",
    "fill 0 206 10 15 206 11 minecraft:oak_stairs[facing=east,half=top]",
    "fill 0 206 12 15 206 12 minecraft:tinted_glass",
    "fill 0 206 13 15 206 13 minecraft:oak_leaves[persistent=true]",
    "fill 0 203 7 15 205 7 minecraft:oak_door[facing=north]",
    "setblock 8 202 2 minecraft:chest[facing=west]{Items:[{Slot:3b,id:\"minecraft:diamond\",count:5}]}",
    "setblock 18 201 18 minecraft:sculk_sensor",
    "setblock 20 201 4 minecraft:campfire[lit=true]",
]

QUESTIONS = [
    "execute if block 8 202 2 minecraft:chest[facing=west]{Items:[{Slot:3b,id:\"minecraft:diamond\",count:5}]} run say chest kept",
    "execute if block 0 206 10 minecraft:oak_stairs[facing=east,half=top] run say stairs kept",
    "execute if block 4 202 4 minecraft:glowstone run say glowstone kept",
]
ANSWERS = ["chest kept", "stairs kept", "glowstone kept"]

# Kinds that Bloodcraft knows and one that it does not. The pen keeps the animals off the players' way.
SUMMON = [
    "fill 38 -60 38 46 -57 46 minecraft:glass hollow",
    "summon minecraft:cow 40 -59 40 {CustomName:\"Bessie\",Health:3.5f,Tags:[\"kept\"],PersistenceRequired:1b}",
    "summon minecraft:sheep 42 -59 42 {Color:14b,Age:-24000}",
    "summon minecraft:item 44 -59 44 {Item:{id:\"minecraft:diamond\",count:5},Age:-32768s}",
    "summon minecraft:experience_orb 44 -59 40 {Value:7s}",
    "summon minecraft:armor_stand 40 -59 44 {CustomName:\"Stranger\",ShowArms:1b}",
]
IN_PEN = "x=38,y=-60,z=38,dx=8,dy=3,dz=8"
ENTITY_QUESTIONS = [
    f"execute if entity @e[{IN_PEN},type={kind},limit=1,nbt={nbt}] run say {kind} kept"
    for kind, nbt in {
        "cow": "{CustomName:\"Bessie\",Health:3.5f,Tags:[\"kept\"],PersistenceRequired:1b}",
        "sheep": "{Color:14b}",
        "item": "{Item:{id:\"minecraft:diamond\",count:5}}",
        "experience_orb": "{Value:7s}",
        "armor_stand": "{CustomName:\"Stranger\",ShowArms:1b}",
    }.items()
]
ENTITY_ANSWERS = [f"{kind} kept" for kind in ("cow", "sheep", "item", "experience_orb", "armor_stand")]

TROUBLE = re.compile(r"/(ERROR|FATAL)\]|Failed to|Couldn't|corrupt|[Rr]ecovering|Exception|Missing|[Uu]nable to")


def download(directory: Path) -> Path:
    jar = directory / "server.jar"
    if not jar.exists():
        with urllib.request.urlopen(JAR_URL, timeout=60) as response:
            jar.write_bytes(response.read())
    if hashlib.sha1(jar.read_bytes()).hexdigest() != JAR_SHA1:
        raise SystemExit("server.jar has the wrong checksum")
    return jar


class Server:
    """The official server, run in `directory` on the world named `world`."""

    def __init__(self, directory: Path, world: str) -> None:
        jar = download(directory)
        (directory / "eula.txt").write_text("eula=true\n")
        lines = [f"{name}={value}\n" for name, value in {**PROPERTIES, "level-name": world}.items()]
        (directory / "server.properties").write_text("".join(lines))
        home = os.environ.get("JAVA_HOME")
        self.lines: list[str] = []
        self.changed = threading.Condition()
        self.process = subprocess.Popen(
            [str(Path(home, "bin", "java")) if home else "java", "-Xmx2G", "-jar", jar.name, "nogui"],
            cwd=directory, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        for line in self.process.stdout:
            print("  |", line.rstrip())
            with self.changed:
                self.lines.append(line)
                self.changed.notify_all()

    def wait_for(self, text: str) -> None:
        with self.changed:
            if not self.changed.wait_for(lambda: any(text in line for line in self.lines), TIMEOUT):
                self.process.kill()
                raise SystemExit(f"the official server did not say {text!r} in {TIMEOUT} s")

    def say(self, commands: list[str]) -> None:
        self.process.stdin.write("".join(command + "\n" for command in commands))
        self.process.stdin.flush()

    def stop(self) -> None:
        self.say(["save-all flush", "stop"])
        self.process.wait(TIMEOUT)
        if self.process.returncode != 0:
            raise SystemExit(f"the official server stopped with status {self.process.returncode}")


def play_on_bloodcraft(binary: Path, world: Path, scenarios: list[str]) -> None:
    """Runs test players on Bloodcraft in `world`, and stops it."""
    address = "127.0.0.1:25572"
    repository, directory = Path(__file__).parents[2], world.resolve().parent
    # The players who tidy up after a scenario have to be operators.
    subprocess.run([sys.executable, "-m", "tests.players.operators", directory], cwd=repository, check=True)
    server = subprocess.Popen(
        [binary.resolve(), address, "--offline", "--world", world.resolve()],
        cwd=directory, stderr=subprocess.PIPE, text=True,
    )
    only = [part for name in scenarios for part in ("--only", name)]
    try:
        subprocess.run(
            [sys.executable, "-m", "tests.players", "--wait", "30", *only, address],
            cwd=repository, timeout=TIMEOUT, check=True,
        )
    finally:
        server.send_signal(signal.SIGTERM)
        _, log = server.communicate(timeout=60)
        print(log)
    if server.returncode != 0 or "the world is saved" not in log:
        raise SystemExit("Bloodcraft did not save its world")


def reopen(directory: Path, world: str, questions: list[str]) -> Server:
    """Has the official server open `world`, load its middle, answer `questions` and save it."""
    server = Server(directory, world)
    server.wait_for("Done (")
    server.say([*FREEZE, "forceload add -96 -96 111 111"])
    # Or "No chunks were marked for force loading", if an earlier start did it.
    server.wait_for("force load")
    server.say([*questions, "say asked"])
    server.wait_for("] asked")
    server.stop()
    return server


def problems(server: Server, answers: list[str]) -> int:
    """1 if the official server missed an answer or complained, or else 0."""
    found = 0
    for answer in answers:
        if not any(f"] {answer}" in line for line in server.lines):
            print(f"the official server did not find: {answer}")
            found = 1
    for line in server.lines:
        if TROUBLE.search(line):
            print("the official server had trouble with our save:", line.rstrip())
            found = 1
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("savecheck", type=Path)
    parser.add_argument("bloodcraft", type=Path)
    parser.add_argument("--accept-eula", action="store_true", help="you accept https://aka.ms/MinecraftEULA")
    options = parser.parse_args()
    if not options.accept_eula:
        parser.error("this needs --accept-eula")
    options.directory.mkdir(parents=True, exist_ok=True)
    original, copy = options.directory / "original", options.directory / "copy"

    server = Server(options.directory, original.name)
    server.wait_for("Done (")
    server.say([*FREEZE, "forceload add -96 -96 111 111"])
    server.wait_for("to be force loaded")
    server.say([*BUILD, "say built"])
    server.wait_for("] built")
    server.stop()

    checks = [subprocess.run([options.savecheck.resolve(), "read", original]).returncode]
    subprocess.run([options.savecheck.resolve(), "copy", original, copy], check=True)

    checks.append(problems(reopen(options.directory, copy.name, QUESTIONS), ANSWERS))
    checks.append(subprocess.run([options.savecheck.resolve(), "compare", original, copy]).returncode)
    checks.append(subprocess.run([options.savecheck.resolve(), "light", copy]).returncode)

    ours, before = options.directory / "ours", options.directory / "ours-before"
    play_on_bloodcraft(options.bloodcraft, ours, ["movement", "block_changes"])
    shutil.copytree(ours, before)
    grass = ["execute if block 40 -61 40 minecraft:grass_block if block 40 -64 40 minecraft:bedrock run say land kept"]
    checks.append(problems(reopen(options.directory, ours.name, grass), ["land kept"]))
    checks.append(subprocess.run([options.savecheck.resolve(), "compare", before, ours]).returncode)
    checks.append(subprocess.run([options.savecheck.resolve(), "light", ours]).returncode)
    reopen(options.directory, ours.name, SUMMON)
    play_on_bloodcraft(options.bloodcraft, ours, ["join", "chunks"])
    checks.append(problems(reopen(options.directory, ours.name, ENTITY_QUESTIONS), ENTITY_ANSWERS))
    return max(checks)


if __name__ == "__main__":
    sys.exit(main())
