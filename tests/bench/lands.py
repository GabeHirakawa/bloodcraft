"""Worlds that Mojang's server makes once, so that every server loads the same blocks and mobs."""

from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

from .servers import Settings, Vanilla

# `execute if blocks` compares at most 32,768 blocks, and `forceload add` takes at most 256 chunks.
TILE = 176
TILES = 6  # To each side of the spawn point.
EDGE = TILE * TILES
AT_ONCE = 6
MOBS = ("cow", "pig", "sheep", "chicken", "zombie")
ROWS = 10  # Of ten mobs of each kind.


def prepare(directory: Path, name: str) -> Path:
    """The saved world of that name, made if it is not there yet."""
    world = directory / "lands" / name
    done = directory / "lands" / f"{name}.done"
    if not done.exists():
        print(f"making the world {name}", file=sys.stderr)
        shutil.rmtree(world, ignore_errors=True)
        world.parent.mkdir(parents=True, exist_ok=True)
        source = None if name == "land" else prepare(directory, "land")
        server = Vanilla(directory / "maker", Settings("normal", saved=source))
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
    # The console stands at the spawn point.
    corners = [(x * TILE, z * TILE) for x in range(-TILES, TILES) for z in range(-TILES, TILES)]
    for first in range(0, len(corners), AT_ONCE):
        tiles = corners[first : first + AT_ONCE]
        areas = [f"~{x} ~{z} ~{x + TILE - 1} ~{z + TILE - 1}" for x, z in tiles]
        for area in areas:
            server.ask(f"forceload add {area}", r"to be force loaded", 60)
        for x, z in tiles:
            _wait_until_there(server, x, z)
        for area in areas:
            server.ask(f"forceload remove {area}", r"for force loading", 60)
        print(f"  {first + len(tiles)} of {len(corners)} parts", file=sys.stderr)


def _wait_until_there(server: Vanilla, x: int, z: int) -> None:
    """Blocks can only be compared where every chunk is complete."""
    end = f"~{x + TILE - 1} 0 ~{z + TILE - 1}"
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        said = server.ask(f"execute if blocks ~{x} 0 ~{z} {end} ~{x} 0 ~{z} all", r"Test passed|Test failed|not loaded", 60)
        if said[0] == "Test passed":
            return
        time.sleep(0.5)
    raise SystemExit(f"the land at {x}, {z} from the spawn point did not get ready")


def _populate(server: Vanilla) -> None:
    server.ask("forceload add ~-64 ~-64 ~63 ~63", r"to be force loaded", 60)
    server.ask("execute if blocks ~-64 0 ~-64 ~63 0 ~63 ~-64 0 ~-64 all", r"Test passed", 60)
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
    server.ask("forceload remove all", r"force loaded|force loading", 120)
