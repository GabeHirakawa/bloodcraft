"""What the players do in each scenario, and in which world."""

from __future__ import annotations

from dataclasses import dataclass

from .lands import EDGE

VIEW = 10
USUAL = ("bloodcraft", "vanilla", "paper")
# To make terrain, Paper needs its number of threads raised. See the README.
ALL = (*USUAL, "paper-tuned")


@dataclass(frozen=True)
class Scenario:
    about: str
    players: tuple[int, ...]
    servers: tuple[str, ...] = ALL
    world: str = "normal"  # The kind of a new world,
    land: str | None = None  # or the saved one that every server gets a copy of.
    matched: bool = True  # Without mobs that spawn, random ticks, weather and the like.
    roam: float = 32  # How far bots go from where they spawn, in blocks.
    speed: float = 0.2  # Blocks per tick. This is a little under walking speed.
    height: float | None = 200  # Where they fly, above anything that could be in the way.


# As far as a view ends well inside the saved land, wherever a player spawns.
WITHIN = EDGE - 16 * (VIEW + 5) - 16

SCENARIOS = {
    "crowd": Scenario(
        "Everyone walks within sight of everyone on flat land.",
        (10, 50, 100, 200), USUAL, world="flat", height=None,
    ),
    "travel": Scenario(
        "Everyone flies at 20 blocks a second over natural land that is on the disk.",
        (10, 100), USUAL, land="land", roam=WITHIN, speed=1,
    ),
    "frontier": Scenario(
        "Everyone flies apart at 20 blocks a second into natural land that nobody has seen.",
        (1, 5, 20), roam=10000, speed=1,
    ),
    "herd": Scenario(
        "Everyone hovers near the same 500 mobs.",
        (10, 100), USUAL, land="herd",
    ),
    "pasture": Scenario(
        "Everyone walks among the same 500 mobs on flat land, so that the mobs are awake.",
        (10, 100), USUAL, world="flat", land="pasture", height=None,
    ),
    "everything": Scenario(
        "Natural land from the disk with every server's own game rules: mobs, growth, weather.",
        # Low enough for monsters, which appear within 128 blocks of a player.
        (10, 50, 100), USUAL, land="land", matched=False, height=100,
    ),
}
