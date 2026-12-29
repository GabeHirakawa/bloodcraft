"""Worlds that Mojang's server makes once, so that every server loads the same blocks and mobs."""

from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

from .servers import PORT, Settings, Vanilla

# `execute if blocks` compares at most 32,768 blocks, and `forceload add` takes at most 256 chunks.
TILE = 176
TILES = 6  # To each side of the spawn point.
EDGE = TILE * TILES
AT_ONCE = 6
MOBS = ("cow", "pig", "sheep", "chicken", "zombie")
ROWS = 10  # Of ten mobs of each kind.
UNLOADED = r"force loaded|force loading"


def prepare(directory: Path, name: str, cpus: str = "", port: int = PORT) -> Path:
    """The saved world of that name, made if it is not there yet."""
    world = directory / "lands" / name
    done = directory / "lands" / f"{name}.done"
    if not done.exists():
        print(f"making the world {name}", file=sys.stderr)
        shutil.rmtree(world, ignore_errors=True)
        world.parent.mkdir(parents=True, exist_ok=True)
        source = prepare(directory, "land", cpus, port) if name == "herd" else None
        server = Vanilla(directory / "maker", Settings("flat" if name == "pasture" else "normal", saved=source, cpus=cpus, port=port))
        server.start()
        try:
            if name == "land":
                _generate(server)
            else:
                _populate(server)
            server.ask("save-all flush", r"Saved the game", 300)
        finally:
            server.stop()
        shutil.copytree(server.directory / "world", world, ignore=shutil.ignore_patterns("session.lock", "players"))
        done.touch()
    return world


def _generate(server: Vanilla) -> None:
    corners = [(x * TILE, z * TILE) for x in range(-TILES, TILES) for z in range(-TILES, TILES)]
    for first in range(0, len(corners), AT_ONCE):
        tiles = corners[first : first + AT_ONCE]
        _load(server, tiles)
        server.ask("forceload remove all", UNLOADED, 300)
        print(f"  {first + len(tiles)} of {len(corners)} parts", file=sys.stderr)


def _load(server: Vanilla, tiles: list[tuple[int, int]]) -> None:
    """Keeps tiles loaded, and waits until they are. The console stands at the spawn point."""
    for x, z in tiles:
        server.ask(f"forceload add ~{x} ~{z} ~{x + TILE - 1} ~{z + TILE - 1}", r"to be force loaded", 300)
    for x, z in tiles:
        _wait_until_there(server, x, z)


def _wait_until_there(server: Vanilla, x: int, z: int) -> None:
    """Blocks can only be compared where every chunk is complete."""
    end = f"~{x + TILE - 1} 0 ~{z + TILE - 1}"
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        said = server.ask(f"execute if blocks ~{x} 0 ~{z} {end} ~{x} 0 ~{z} all", r"Test passed|Test failed|not loaded", 300)
        if said[0] == "Test passed":
            return
        time.sleep(0.5)
    raise SystemExit(f"the land at {x}, {z} from the spawn point did not get ready")


def _populate(server: Vanilla) -> None:
    _load(server, [(x * TILE, z * TILE) for x in range(-2, 2) for z in range(-2, 2)])
    # The animals that came with the land differ from the herd: they may vanish. Entities load after
    # their chunks, and what dies leaves drops, so this goes on until there is nothing left.
    time.sleep(5)
    while server.ask("kill @e[type=!player]", r"Killed|No entity", 60)[0] == "Killed":
        time.sleep(3)
    # The dark keeps zombies from burning.
    server.say("gamerule advance_time false")
    server.say("time set midnight")
    for row in range(ROWS):
        for column in range(10 * len(MOBS)):
            x, z = column * 2 - 5 * len(MOBS) * 2, (row - ROWS // 2) * 8
            server.say(
                f"execute positioned ~{x} 0 ~{z} positioned over motion_blocking_no_leaves "
                f"run summon {MOBS[column % len(MOBS)]} ~ ~ ~ {{PersistenceRequired:1b}}"
            )
    server.ask("forceload remove all", UNLOADED, 120)
