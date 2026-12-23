"""What a player must be able to do. Every scenario runs unchanged against
the official server and against Bloodcraft."""

from __future__ import annotations

import asyncio
import math
import secrets
from dataclasses import dataclass, field, replace
from typing import Awaitable, Callable

from . import operators, protocol
from .caretaker import Caretaker
from .client import Entity, Player, Position, Stack


@dataclass(frozen=True)
class Target:
    host: str
    port: int
    #: The names of all players that a scenario made.
    guests: set[str] = field(default_factory=set)

    def player(self, role: str, **options: object) -> Player:
        # Fresh names, because servers remember where a player left.
        return self._guest(f"{role}_{secrets.token_hex(3)}", **options)

    def operator(self) -> Player:
        """The one player who may use every command. Two of them at once push each other out."""
        return self._guest(operators.NAME)

    def _guest(self, name: str, **options: object) -> Player:
        self.guests.add(name)
        return Player(self.host, self.port, name, **options)  # type: ignore[arg-type]


Scenario = Callable[[Target], Awaitable[None]]
#: By the game mode that the server must give new players.
MODES: dict[str, dict[str, Scenario]] = {"creative": {}, "survival": {}}
SCENARIOS = MODES["creative"]


def scenario(run: Scenario) -> Scenario:
    SCENARIOS[run.__name__] = run
    return run


def survival_scenario(run: Scenario) -> Scenario:
    MODES["survival"][run.__name__] = run
    return run


def expect(condition: object, message: str) -> None:
    if not condition:
        raise AssertionError(message)


@scenario
async def movement(target: Target) -> None:
    """Flying two chunks over moves the view, loads chunks and drops others."""
    async with target.player("walker") as player:
        assert player.position is not None
        x, y, z = player.position
        old_center = player.chunk_center
        columns = [(int((x + dx) // 1), int((z + dz) // 1)) for dx in range(-8, 36) for dz in range(-8, 9)]
        await player.wait_for(lambda: all((cx >> 4, cz >> 4) in player.chunks for cx, cz in columns), "the way's chunks", 30)
        # Spawn may lie at the foot of a mountain.
        height = max(player.chunks[cx >> 4, cz >> 4].top(cx, cz) for cx, cz in columns) + 5
        await _rise(player, height)
        await player.walk_to(x + 33, height, z, step=0.8)
        assert old_center is not None
        expected = (int((x + 33) // 16), old_center[1])
        await player.wait_for(lambda: player.chunk_center == expected, f"the view to centre on {expected}")
        ahead = (expected[0] + player.view_distance - 1, expected[1])
        await player.wait_for(lambda: ahead in player.chunks, f"chunk {ahead} ahead", 20)
        await player.wait_for(lambda: player.received["play/forget_level_chunk"], "chunks behind to unload")


PORTALS = {protocol.BLOCKS["nether_portal[axis=x]"], protocol.BLOCKS["nether_portal[axis=z]"]}


def _is_in_portal(player: Player) -> bool:
    assert player.position is not None
    return player.block(tuple(math.floor(part) for part in player.position)) in PORTALS


async def _light_portal(chief: Player, bob: Player) -> Position:
    """Has an operator build a Nether portal high in the air, near which both fly. Answers its lower corner."""
    x, _, z = _building_site(bob)
    y = 150
    bob.fly()
    chief.fly()
    chief.command(f"tp @s {bob.name}")
    chief.command(f"fill {x} {y} {z} {x + 3} {y + 4} {z} obsidian")
    chief.command(f"fill {x + 1} {y + 1} {z} {x + 2} {y + 3} {z} air")
    chief.command(f"setblock {x + 1} {y + 1} {z} fire")
    await bob.wait_for(lambda: bob.block((x + 2, y + 3, z)) in PORTALS, "the portal to light up")
    return x, y, z


async def _clear_portal(chief: Player, corner: Position) -> None:
    """Takes a portal away again, or the next run would come back out of it."""
    x, y, z = corner
    chief.command(f"fill {x} {y} {z} {x + 3} {y + 4} {z} air")
    await chief.wait_for(lambda: chief.block((x + 2, y + 3, z)) not in PORTALS, "the portal to go")
    # Players rest for ten ticks after a portal, also across a new login. Whoever enters the next one
    # sooner has to leave it first.
    await chief.settle(0.7)


async def _pass_portal(chief: Player, player: Player, place: tuple[float, float, float], dimension: str) -> None:
    """Has an operator put a player into a portal, and waits until they are through."""
    # Integers would mean the middle of a block.
    x, y, z = map(float, place)
    chief.command(f"tp {player.name} {x} {y} {z}")
    await player.wait_for(lambda: player.dimension == dimension, dimension, timeout=30)
    await player.finish_loading()


@scenario
async def nether_portal(target: Target) -> None:
    """A lit portal takes a player to the Nether, and the one that they come out of back again."""
    async with target.operator() as chief, target.player("bob") as bob:
        x, y, z = await _light_portal(chief, bob)
        chief.command(f"tp {bob.name} {x + 2}.0 {y + 1} {z + 2.5}")
        await bob.wait_for(lambda: bob.position == (x + 2, y + 1, z + 2.5), "being teleported")
        await bob.step_to(x + 2, y + 1, z + 0.5)
        await bob.wait_for(lambda: bob.dimension == "minecraft:the_nether", "the Nether", timeout=30)
        await bob.wait_for(lambda: _is_in_portal(bob), "the portal in the Nether", timeout=30)
        assert bob.position is not None
        ax, ay, az = bob.position
        # One block here is worth eight there, and a new portal is up to 16 blocks off.
        expect(abs(ax - x / 8) <= 20 and abs(az - z / 8) <= 20, f"arrived at {bob.position} from {x}, {z}")
        expect(0 < ay < 128, f"arrived at the height {ay}")
        # Whoever stays in the portal stays here.
        await bob.settle(1)
        expect(bob.dimension == "minecraft:the_nether", "went straight back")
        await bob.step_to(ax, ay, az + 1)
        await bob.settle(1)
        await bob.step_to(ax, ay, az)
        await bob.wait_for(lambda: bob.dimension == "minecraft:overworld", "the overworld", timeout=30)
        await bob.wait_for(lambda: _is_in_portal(bob), "the first portal", timeout=30)
        expect(bob.position[1] == y + 1 and abs(bob.position[2] - z - 0.5) < 0.01, f"came back at {bob.position}")
        await _clear_portal(chief, (x, y, z))


@scenario
async def respawn_anchor(target: Target) -> None:
    """A charge in an anchor brings a player who died back to the Nether, once."""
    async with target.operator() as chief, target.player("bob") as bob:
        x, y, z = await _light_portal(chief, bob)
        for player in (chief, bob):
            await _pass_portal(chief, player, (x + 2, y + 1, z + 0.5), "minecraft:the_nether")
        await chief.wait_for(lambda: _is_in_portal(chief), "the portal in the Nether", timeout=30)
        assert chief.position is not None
        way_back = chief.position
        # Nobody goes through a portal again before they were out of it for a moment.
        chief.fly()
        await chief.step_to(way_back[0], way_back[1], way_back[2] + 1)
        ax, ay, az = math.floor(way_back[0]) + 8, 100, math.floor(way_back[2])
        anchor = (ax, ay, az)
        chief.command(f"fill {ax - 2} {ay - 1} {az - 2} {ax + 2} {ay - 1} {az + 2} obsidian")
        chief.command(f"fill {ax - 2} {ay} {az - 2} {ax + 2} {ay + 3} {az + 2} air")
        chief.command(f"setblock {ax} {ay} {az} respawn_anchor[charges=1]")
        chief.command(f"tp {bob.name} {ax + 2.5} {ay}.0 {az + 0.5}")
        await bob.wait_for(lambda: bob.block(anchor) == protocol.BLOCKS["respawn_anchor[charges=1]"], "the anchor", 30)
        await bob.wait_for(lambda: bob.position == (ax + 2.5, ay, az + 0.5), "being teleported")
        bob.select(8)
        await bob.settle(0.5)
        bob.place_on(anchor)
        await bob.wait_for(
            lambda: any(line.text == "block.minecraft.set_spawn" for line in bob.chat), "the new respawn point"
        )
        chief.command(f"kill {bob.name}")
        await bob.wait_for(lambda: len(bob.deaths) == 1, "death")
        await bob.respawn()
        expect(bob.dimension == "minecraft:the_nether", f"came back in {bob.dimension}")
        expect(bob.position == (ax + 0.5, ay, az - 0.5), f"came back at {bob.position}, the anchor is at {anchor}")
        await bob.wait_for(lambda: bob.block(anchor) == protocol.BLOCKS["respawn_anchor[charges=0]"], "the charge to go")
        bob.game_events.clear()
        # The server hears from both players in any order, and nothing hurts someone who is still loading.
        await bob.settle(0.5)
        chief.command(f"kill {bob.name}")
        await bob.wait_for(lambda: len(bob.deaths) == 2, "another death")
        await bob.respawn()
        expect(bob.dimension == "minecraft:overworld", f"an empty anchor led to {bob.dimension}")
        expect(0 in bob.game_events, "nobody said that the anchor is empty")
        await _pass_portal(chief, chief, way_back, "minecraft:overworld")
        await _clear_portal(chief, (x, y, z))


@scenario
async def end_portal(target: Target) -> None:
    """An End portal leads to the platform in the End. The way back shows the credits first."""
    async with target.operator() as chief, target.player("bob") as bob:
        x, _, z = _building_site(bob)
        entry = (x, 160, z)
        exit_ = (102, 49, 0)
        chief.fly()
        bob.fly()
        chief.command(f"tp @s {bob.name}")
        chief.command(f"setblock {x} 160 {z} end_portal")
        await bob.wait_for(lambda: bob.block(entry) == protocol.BLOCKS["end_portal"], "the portal")
        for player in (bob, chief):
            await _pass_portal(chief, player, (x + 0.5, 160.4, z + 0.5), "minecraft:the_end")
        expect(bob.position == (100.5, 49, 0.5), f"arrived at {bob.position}")
        expect(bob.rotation[0] == 90, f"arrived looking to {bob.rotation}")
        ground = {(px, 48, pz) for px in range(98, 103) for pz in range(-2, 3)}
        obsidian = protocol.BLOCKS["obsidian"]
        await bob.wait_for(lambda: all(bob.block(pos) == obsidian for pos in ground), "the platform", 30)
        # The next one to arrive clears this away.
        chief.command(f"setblock {exit_[0]} {exit_[1]} {exit_[2]} end_portal")
        await bob.wait_for(lambda: bob.block(exit_) == protocol.BLOCKS["end_portal"], "the way back")
        bob.fly()
        await bob.step_to(102.5, 49.4, 0.5)
        await bob.wait_for(lambda: 4 in bob.game_events, "the credits")
        await bob.settle(0.5)
        expect(bob.dimension == "minecraft:the_end", "did not wait for the end of the credits")
        await bob.respawn()
        expect(bob.dimension == "minecraft:overworld", f"came back in {bob.dimension}")
        # The operator may have seen them in an earlier run.
        chief.command("tp @s 102.5 49.4 0.5")
        is_done = lambda: 4 in chief.game_events or chief.dimension == "minecraft:overworld"
        await chief.wait_for(is_done, "the operator to leave")
        if chief.dimension != "minecraft:overworld":
            await chief.respawn()
        chief.command(f"tp @s {bob.name}")
        chief.command(f"setblock {x} 160 {z} air")
        await bob.wait_for(lambda: bob.block(entry) in protocol.AIR_STATES, "the portal to go")


def _building_site(player: Player) -> Position:
    """Solid ground within reach, with nobody on it. Bare ground if there is any, else
    ground under a small plant or snow."""
    assert player.position is not None
    px, py, pz = (int(part // 1) for part in player.position)
    ring = [(dx, dz) for r in (2, 3, 1) for dx in range(-r, r + 1) for dz in range(-r, r + 1) if max(abs(dx), abs(dz)) == r]
    # Nothing can be built where a player or an animal stands, and that may be a wide one.
    bodies = [e.position for e in player.entities.values() if e.kind != protocol.ITEM_ENTITY]
    taken = lambda x, z: any(max(abs(x + 0.5 - body[0]), abs(z + 0.5 - body[2])) < 1.5 for body in bodies)
    # Search near the player's feet, since the top of the column may be a tree.
    solid = protocol.GROUND_STATES
    for bare in (True, False):
        for x, z in ((px + dx, pz + dz) for dx, dz in ring if not taken(px + dx, pz + dz)):
            for y in range(py + 1, py - 4, -1):
                ground, cover, above = (player.block((x, y + up, z)) for up in range(3))
                covers = protocol.AIR_STATES if bare else protocol.COVER_STATES
                if ground in solid and cover in covers and above in protocol.AIR_STATES:
                    return x, y, z
    raise AssertionError("no solid ground near spawn to build on")


@scenario
async def block_changes(target: Target) -> None:
    """A placed block is acknowledged, seen by others, kept, and breakable."""
    stone = protocol.BLOCKS["stone"]
    async with target.player("witness") as witness:
        async with target.player("builder") as builder:
            ground = _building_site(builder)
            spot = (ground[0], ground[1] + 1, ground[2])
            await witness.wait_for(lambda: witness.block(spot) is not None, "the building site's chunk")
            if builder.block(spot) not in protocol.AIR_STATES:
                builder.dig(spot)
                await builder.wait_for(lambda: builder.block(spot) == 0, f"the plant at {spot} to break")
            builder.hold(protocol.ITEMS["stone"])
            sequence = builder.place_on(ground)
            await builder.wait_for(lambda: builder.acknowledged >= sequence, "the server to acknowledge the block")
            await builder.wait_for(lambda: builder.block(spot) == stone, f"stone at {spot}")
            await witness.wait_for(lambda: witness.block(spot) == stone, f"the other player's stone at {spot}")
            async with target.player("late") as late:
                await late.wait_for(lambda: late.block(spot) is not None, "the building site's chunk")
                expect(late.block(spot) == stone, f"a new player sees state {late.block(spot)} at {spot}, not stone")
            sequence = builder.dig(spot)
            await builder.wait_for(lambda: builder.acknowledged >= sequence, "the server to acknowledge the dig")
            await witness.wait_for(lambda: witness.block(spot) == 0, f"air at {spot}")


async def _clearing(player: Player, suits: Callable[[Position], bool] = lambda _: True) -> Position:
    """The nearest three by three blocks of level, firm ground under the sky, out of reach of the
    players who stand around, among those that suit."""
    assert player.position is not None
    px, _, pz = (int(part // 1) for part in player.position)
    around = [((px >> 4) + dx, (pz >> 4) + dz) for dx in range(-3, 4) for dz in range(-3, 4)]
    await player.wait_for(lambda: all(pos in player.chunks for pos in around), "the chunks around", 30)

    def top(x: int, z: int) -> int | None:
        chunk = player.chunks.get((x >> 4, z >> 4))
        return chunk.top(x, z) if chunk else None

    others = [e.position for e in player.entities.values() if e.kind == protocol.PLAYER_ENTITY]
    columns = [
        (x, z)
        for x in range(px - 40, px + 41)
        for z in range(pz - 40, pz + 41)
        if all(max(abs(x - other[0]), abs(z - other[2])) > 6 for other in others)
    ]
    for x, z in sorted(columns, key=lambda at: (at[0] - px) ** 2 + (at[1] - pz) ** 2):
        y = top(x, z)
        square = [(x + dx, z + dz) for dx in (-1, 0, 1) for dz in (-1, 0, 1)]
        if y is not None and all(top(*at) == y and player.block((at[0], y, at[1])) in protocol.FIRM_STATES for at in square):
            if suits((x, y, z)):
                return x, y, z
    raise AssertionError("no level ground near spawn")


def _way_out(player: Player) -> list[tuple[int, int]] | None:
    """The columns to pass, at the height where the player is, to stand under the open sky. None if
    no way leads there through the chunks that have arrived."""
    assert player.position is not None
    x, y, z = (int(part // 1) for part in player.position)
    free = protocol.AIR_STATES | protocol.COVER_STATES
    ways = [[(x, z)]]
    seen = {(x, z)}
    for way in ways:
        cx, cz = way[-1]
        chunk = player.chunks.get((cx >> 4, cz >> 4))
        top = chunk.top(cx, cz) if chunk else None
        if top is not None and top <= y:
            return way
        for column in ((cx + 1, cz), (cx - 1, cz), (cx, cz + 1), (cx, cz - 1)):
            if column in seen or not all(player.block((column[0], level, column[1])) in free for level in (y, y + 1)):
                continue
            seen.add(column)
            ways.append([*way, column])
    return None


async def _rise(player: Player, height: float) -> None:
    """Straight up, once no tree hangs overhead."""
    assert player.position is not None
    player.fly()
    y = player.position[1]
    for x, z in await player.wait_for(lambda: _way_out(player), f"a way to the open sky from {player.position}"):
        await player.walk_to(x + 0.5, y, z + 0.5)
    await player.walk_to(player.position[0], height, player.position[2], step=0.8)


async def _fly_to(player: Player, x: float, y: float, z: float) -> None:
    """Over the trees and hills, then down."""
    assert player.position is not None
    height = max(y, player.position[1]) + 25
    await _rise(player, height)
    await player.walk_to(x, height, z, step=0.9)
    await player.walk_to(x, y, z, step=0.9)


#: Runs beside the others, since it mostly waits.
BACKGROUND: set[str] = set()


async def run_one(name: str, run: Scenario, target: Target, caretaker: Caretaker | None) -> BaseException | None:
    target = replace(target, guests=set())
    failure: BaseException | None = None
    try:
        await asyncio.wait_for(run(target), 120)
    except Exception as error:
        failure = error
    # Another scenario may still need its items when one in the background ends.
    if caretaker and name not in BACKGROUND:
        try:
            await caretaker.tidy(target.guests)
        except Exception as error:
            failure = failure or error
    return failure


PICKUP, QUICK_MOVE, SWAP, CLONE, THROW, QUICK_CRAFT, PICKUP_ALL = range(7)
OUTSIDE = -999
RIGHT = 1


def stack(name: str, count: int = 1) -> Stack:
    return Stack(protocol.ITEMS[name], count)


async def _expect_slots(player: Player, wanted: dict[int, Stack], carried: Stack | None = None) -> None:
    """Check every slot of the open window: those not in `wanted` must be empty."""
    slots = await player.all_slots()
    found = {slot: item for slot, item in enumerate(slots) if item is not None}
    expect(found == wanted, f"slots are {found}, not {wanted}")
    expect(player.carried == carried, f"the cursor holds {player.carried}, not {carried}")


async def _clear(player: Player) -> None:
    for slot in range(1, 46):
        player.set_creative(slot, 0, 0)
    await _expect_slots(player, {})


@scenario
async def inventory_clicks(target: Target) -> None:
    """Clicks take, halve, share out, swap and gather stacks."""
    async with target.player("clicker") as player:
        await _clear(player)
        player.set_creative(9, protocol.ITEMS["dirt"], 7)
        player.click(9, RIGHT)
        player.click(10, RIGHT)
        await _expect_slots(player, {9: stack("dirt", 3), 10: stack("dirt")}, stack("dirt", 3))
        # Drag over three slots, sharing evenly, then with one each.
        player.click(OUTSIDE, 0, QUICK_CRAFT)
        for slot in (11, 12, 13):
            player.click(slot, 1, QUICK_CRAFT)
        player.click(OUTSIDE, 2, QUICK_CRAFT)
        ones = {slot: stack("dirt") for slot in (10, 11, 12, 13)}
        await _expect_slots(player, {9: stack("dirt", 3), **ones})
        player.click(9)
        player.click(20, 0, PICKUP_ALL)
        player.click(20)
        await _expect_slots(player, {20: stack("dirt", 7)})
        # To the hotbar and back, then to a numbered slot and the other hand.
        player.click(20, 0, QUICK_MOVE)
        await _expect_slots(player, {36: stack("dirt", 7)})
        player.click(36, 0, QUICK_MOVE)
        player.click(9, 3, SWAP)
        player.set_creative(9, protocol.ITEMS["stone"], 5)
        player.click(9, 3, SWAP)
        player.click(9, 40, SWAP)
        await _expect_slots(player, {39: stack("stone", 5), 45: stack("dirt", 7)})


@scenario
async def armor_slots(target: Target) -> None:
    """Armor goes on with a shift click, and nothing else fits there."""
    async with target.player("knight") as player:
        await _clear(player)
        for slot, item in ((36, "iron_helmet"), (37, "shield"), (38, "iron_boots"), (39, "golden_boots")):
            player.set_creative(slot, protocol.ITEMS[item], 1)
            player.click(slot, 0, QUICK_MOVE)
        dressed = {5: stack("iron_helmet"), 8: stack("iron_boots"), 45: stack("shield"), 9: stack("golden_boots")}
        await _expect_slots(player, dressed)
        player.click(9)
        player.click(6)
        await _expect_slots(player, {slot: item for slot, item in dressed.items() if slot != 9}, stack("golden_boots"))
        player.click(8)
        booted = {5: stack("iron_helmet"), 8: stack("golden_boots"), 45: stack("shield")}
        await _expect_slots(player, booted, stack("iron_boots"))
        # Only one of a stack of skulls fits on the head.
        player.click(20)
        player.set_creative(36, protocol.ITEMS["skeleton_skull"], 3)
        player.click(5, 0, SWAP)
        await _expect_slots(player, {
            5: stack("skeleton_skull"), 8: stack("golden_boots"), 20: stack("iron_boots"),
            36: stack("skeleton_skull", 2), 37: stack("iron_helmet"), 45: stack("shield"),
        })


@scenario
async def crafting(target: Target) -> None:
    """The small grid and a crafting table make things and use up ingredients."""
    table = protocol.BLOCKS["crafting_table"]
    async with target.player("crafter") as player:
        await _clear(player)
        player.set_creative(36, protocol.ITEMS["oak_log"], 5)
        player.click(36)
        player.click(1)
        await _expect_slots(player, {0: stack("oak_planks", 4), 1: stack("oak_log", 5)})
        player.click(0)
        player.click(0, RIGHT)
        await _expect_slots(player, {0: stack("oak_planks", 4), 1: stack("oak_log", 3)}, stack("oak_planks", 8))
        player.click(44)
        player.click(0, 0, QUICK_MOVE)
        await _expect_slots(player, {44: stack("oak_planks", 20)})

        ground = _building_site(player)
        spot = (ground[0], ground[1] + 1, ground[2])
        if player.block(spot) not in protocol.AIR_STATES:
            player.dig(spot)
            await player.wait_for(lambda: player.block(spot) == 0, f"the plant at {spot} to break")
        player.hold(protocol.ITEMS["crafting_table"])
        player.place_on(ground)
        await player.wait_for(lambda: player.block(spot) == table, f"a crafting table at {spot}")
        player.set_creative(36, protocol.ITEMS["stick"], 2)
        player.place_on(spot)
        await player.wait_for(lambda: player.window in player.window_states and player.window != 0, "the crafting table to open")
        expect(player.window_kind == protocol.MENUS["crafting"], f"a window of kind {player.window_kind} opened")
        # Slot 0 is the result, 1 to 9 the grid; the hotbar starts at 37.
        await _expect_slots(player, {37: stack("stick", 2), 45: stack("oak_planks", 20)})
        player.click(45)
        for slot in (1, 2, 3):
            player.click(slot, RIGHT)
        player.click(45)
        player.click(37)
        player.click(5, RIGHT)
        player.click(8, RIGHT)
        grid = {**{slot: stack("oak_planks") for slot in (1, 2, 3)}, 5: stack("stick"), 8: stack("stick")}
        await _expect_slots(player, {0: stack("wooden_pickaxe"), **grid, 45: stack("oak_planks", 17)})
        player.click(8)
        await _expect_slots(player, {
            **{slot: item for slot, item in grid.items() if slot != 8}, 45: stack("oak_planks", 17),
        }, stack("stick"))
        player.click(8)
        player.click(0, 2, SWAP)
        await _expect_slots(player, {39: stack("wooden_pickaxe"), 45: stack("oak_planks", 17)})
        # What is left in the grid and on the cursor comes back.
        player.click(45)
        player.click(9, RIGHT)
        player.close_window()
        await player.settle(0.2)
        await _expect_slots(player, {36: stack("oak_planks", 17), 38: stack("wooden_pickaxe")})

        # Milk buckets leave their buckets in the grid.
        await _clear(player)
        recipe = ["milk_bucket"] * 3 + ["sugar", "egg", "sugar"] + ["wheat"] * 3
        for slot, item in enumerate(recipe, 9):
            player.set_creative(slot, protocol.ITEMS[item], 1)
        player.place_on(spot)
        await player.wait_for(lambda: player.window in player.window_states and player.window != 0, "the crafting table to open again")
        for slot in range(1, 10):
            player.click(slot + 9)
            player.click(slot)
        player.click(0)
        await _expect_slots(player, {slot: stack("bucket") for slot in (1, 2, 3)}, stack("cake"))
        # The window goes when the table does.
        player.dig(spot)
        await player.wait_for(lambda: player.window == 0, "the window to close with its table")


@scenario
async def hands_and_armor_show(target: Target) -> None:
    """Others see what a player holds and wears, also when they come later."""
    async with target.player("onlooker") as onlooker:
        async with target.player("model") as model:
            assert model.entity_id is not None
            number = model.entity_id
            await _clear(model)
            model.set_creative(36, protocol.ITEMS["stone"], 1)
            model.set_creative(5, protocol.ITEMS["iron_helmet"], 1)
            model.select(0)
            worn = lambda viewer, slot: viewer.equipment.get(number, {}).get(slot)
            await onlooker.wait_for(lambda: worn(onlooker, 0) == stack("stone"), "stone in the main hand")
            await onlooker.wait_for(lambda: worn(onlooker, 5) == stack("iron_helmet"), "a helmet")
            model.swap_hands()
            await onlooker.wait_for(lambda: worn(onlooker, 1) == stack("stone"), "stone in the other hand")
            await onlooker.wait_for(lambda: worn(onlooker, 0) is None, "an empty main hand")
            async with target.player("late") as late:
                await late.wait_for(lambda: worn(late, 1) == stack("stone"), "stone in the other hand")
                await late.wait_for(lambda: worn(late, 5) == stack("iron_helmet"), "a helmet")


async def _put(player: Player, name: str, ground: Position | None = None) -> Position:
    """Places a block on the ground, near the player if not told where, and answers where it is."""
    ground = ground or _building_site(player)
    spot = (ground[0], ground[1] + 1, ground[2])
    if player.block(spot) not in protocol.AIR_STATES:
        player.dig(spot)
        await player.wait_for(lambda: player.block(spot) == 0, f"the plant at {spot} to break")
    player.select(8)
    player.set_creative(44, protocol.ITEMS[name], 1)
    for _ in range(20):
        player.place_on(ground)
        await player.settle(0.2)
        if player.block(spot) not in protocol.AIR_STATES:
            break
        await player.settle(0.3)  # An animal may stand there.
    else:
        raise AssertionError(f"no {name} at {spot}")
    player.set_creative(44, 0, 0)
    return spot


async def _open(player: Player, spot: Position, menu: str) -> None:
    before = player.window
    player.place_on(spot)
    await player.wait_for(lambda: player.window not in (0, before) and player.window in player.windows, f"{menu} to open")
    expect(player.window_kind == protocol.MENUS[menu], f"a window of kind {player.window_kind} opened, not {menu}")


@scenario
async def containers(target: Target) -> None:
    """Two players share a chest, and its items fall out when it is broken."""
    async with target.player("keeper") as keeper, target.player("guest") as guest:
        for player in (keeper, guest):
            await _clear(player)
        # Under the open sky, where nothing is in the way of coming for the items.
        x, ground, z = await _clearing(guest)
        await asyncio.gather(*(_fly_to(player, x + 0.5, ground + 4, z + 0.5) for player in (keeper, guest)))
        spot = await _put(keeper, "chest", (x, ground, z))
        async with target.player("late") as late:
            await late.wait_for(lambda: late.block(spot) is not None, "the chest's chunk")
            kind = late.chunks[spot[0] >> 4, spot[2] >> 4].block_entities.get(spot)
            expect(kind == protocol.BLOCK_ENTITIES["chest"], f"block entity {kind} at {spot}, so clients draw no chest")
        keeper.set_creative(36, protocol.ITEMS["stone"], 10)
        for player in (keeper, guest):
            await _open(player, spot, "generic_9x3")
        # The hotbar starts at 54 of this window.
        keeper.click(54, 0, QUICK_MOVE)
        await _expect_slots(keeper, {0: stack("stone", 10)})
        await guest.wait_for(lambda: guest.windows[guest.window][0] == stack("stone", 10), "the stones to show")
        guest.click(0, RIGHT)
        await _expect_slots(guest, {0: stack("stone", 5)}, stack("stone", 5))
        await _expect_slots(keeper, {0: stack("stone", 5)})
        guest.click(26)
        await _expect_slots(keeper, {0: stack("stone", 5), 26: stack("stone", 5)})
        keeper.dig(spot)
        for player in (keeper, guest):
            await player.wait_for(lambda: player.window == 0, "the window to close with its chest")
        fallen = lambda: [e for e in guest.entities.values() if e.stack and e.stack[1] == protocol.ITEMS["stone"]]
        await guest.wait_for(lambda: sum(e.stack[0] for e in fallen() if e.stack) == 10, "ten stones to fall out")


@scenario
async def shulker_boxes(target: Target) -> None:
    """A shulker box takes anything but other shulker boxes."""
    async with target.player("mover") as player:
        await _clear(player)
        spot = await _put(player, "shulker_box")
        player.set_creative(36, protocol.ITEMS["stone"], 10)
        player.set_creative(37, protocol.ITEMS["shulker_box"], 1)
        await _open(player, spot, "shulker_box")
        for slot in (54, 55):
            player.click(slot, 0, QUICK_MOVE)
        await _expect_slots(player, {0: stack("stone", 10), 55: stack("shulker_box")})


@scenario
async def furnaces(target: Target) -> None:
    """A blast furnace smelts iron, and shows how far it is."""
    async with target.player("smith") as player:
        await _clear(player)
        spot = await _put(player, "blast_furnace")
        player.set_creative(36, protocol.ITEMS["raw_iron"], 2)
        player.set_creative(37, protocol.ITEMS["coal"], 1)
        unlit = player.block(spot)
        await _open(player, spot, "blast_furnace")
        for slot in (30, 31):  # Where the hotbar starts in this window.
            player.click(slot, 0, QUICK_MOVE)
        await player.wait_for(lambda: player.windows[player.window][2] == stack("iron_ingot"), "an ingot", 15)
        await player.wait_for(lambda: player.numbers.get(3) == 100, "the time that an ingot takes")
        expect(player.numbers[1] == 800, f"coal burns for {player.numbers[1]} ticks in a blast furnace, not 800")
        expect(600 < player.numbers[0] <= 705, f"{player.numbers[0]} of 800 ticks are left after one ingot")
        expect(player.block(spot) != unlit, "the furnace does not glow")
        await player.wait_for(lambda: player.windows[player.window][2] == stack("iron_ingot", 2), "the second ingot", 15)
        player.click(2, 0, QUICK_MOVE)
        await _expect_slots(player, {38: stack("iron_ingot", 2)})
        player.dig(spot)
        await player.wait_for(lambda: player.window == 0, "the window to close with its furnace")


@scenario
async def hoppers(target: Target) -> None:
    """A hopper carries items from the chest on it to the chest below, and picks some up itself."""
    async with target.player("miner") as player:
        await _clear(player)
        x, ground, z = await _clearing(player)
        await _fly_to(player, x + 1.5, ground + 2, z + 0.5)
        below = await _put(player, "chest", (x, ground, z))
        # Without sneaking, the click would open the chest.
        player.sneak(True)
        hopper = await _put(player, "hopper", below)
        above = await _put(player, "chest", hopper)
        player.sneak(False)
        player.set_creative(36, protocol.ITEMS["stone"], 3)
        await _open(player, above, "generic_9x3")
        player.click(54, 0, QUICK_MOVE)
        await player.wait_for(lambda: not any(player.windows[player.window][:27]), "the chest to empty itself")
        player.close_window()
        # A chest shows what is in it only without a full block on top, and a hopper is none.
        await _open(player, below, "generic_9x3")
        shown = lambda slot: player.windows[player.window][slot]
        await player.wait_for(lambda: shown(0) == stack("stone", 3), "three stones to arrive")
        player.close_window()
        player.dig(above)
        await player.wait_for(lambda: player.block(above) in protocol.AIR_STATES, "the upper chest to break")
        await _fly_to(player, x + 0.5, ground + 5, z + 0.5)
        player.look(0, 90)
        player.throw(protocol.ITEMS["cobblestone"], 5)
        await _open(player, below, "generic_9x3")
        await player.wait_for(lambda: shown(1) == stack("cobblestone", 5), "the stones that fell into the hopper")


@scenario
async def composters(target: Target) -> None:
    """Hoppers fill a composter with pies and take the bone meal out below."""
    async with target.player("gardener") as player:
        await _clear(player)
        x, ground, z = await _clearing(player)
        await _fly_to(player, x + 1.5, ground + 2, z + 0.5)
        below = await _put(player, "hopper", (x, ground, z))
        # Without sneaking, the click would open the hopper.
        player.sneak(True)
        composter = await _put(player, "composter", below)
        above = await _put(player, "hopper", composter)
        player.sneak(False)
        player.set_creative(36, protocol.ITEMS["pumpkin_pie"], 8)
        await _open(player, above, "hopper")
        player.click(32, 0, QUICK_MOVE)
        player.close_window()
        await _open(player, below, "hopper")
        shown = lambda slot: player.windows[player.window][slot]
        await player.wait_for(lambda: shown(0) == stack("bone_meal", 1), "the bone meal to arrive")
        player.close_window()
        # Seven fill it, and the last one starts the next round.
        await _open(player, above, "hopper")
        await player.wait_for(lambda: not any(player.windows[player.window][:5]), "the last pie to go in")


@scenario
async def enchanting_tables(target: Target) -> None:
    """A table without bookshelves enchants a sword with what it promised."""
    async with target.player("mage") as player:
        await _clear(player)
        spot = await _put(player, "enchanting_table")
        player.set_creative(36, protocol.ITEMS["iron_sword"], 1)
        player.set_creative(37, protocol.ITEMS["lapis_lazuli"], 5)
        await _open(player, spot, "enchantment")
        await player.wait_for(lambda: len(player.numbers) == 10, "the numbers of an empty table")
        expect(player.numbers[0] == 0 and player.numbers[4] == -1, f"an empty table offers {player.numbers}")
        for slot in (29, 30):  # Where the hotbar starts in this window.
            player.click(slot, 0, QUICK_MOVE)
        await player.wait_for(lambda: player.numbers[0] > 0 and player.numbers[7] > 0, "an offer")
        levels = [player.numbers[i] for i in range(3)]
        expect(levels[0] in (1, 2) and levels[1] <= 6 and levels[2] <= 8, f"offers for levels {levels}")
        clue = (player.numbers[4], player.numbers[7])
        player.press(0)
        await player.wait_for(lambda: player.windows[player.window][0].enchantments, "the sword to change")
        sword = player.windows[player.window][0]
        expect(sword is not None and clue in sword.enchantments, f"{sword} has not got {clue}")
        await player.wait_for(lambda: player.numbers[0] == 0, "the offers to go")


@scenario
async def anvils(target: Target) -> None:
    """An anvil names things, and shows the price."""
    async with target.player("smith") as player:
        await _clear(player)
        spot = await _put(player, "anvil")
        player.set_creative(36, protocol.ITEMS["stone"], 5)
        await _open(player, spot, "anvil")
        player.click(30, 0, QUICK_MOVE)
        player.rename("Pebble")
        named = replace(stack("stone", 5), name="Pebble")
        await player.wait_for(lambda: player.windows[player.window][2] == named, "stones with a name")
        await player.wait_for(lambda: player.numbers.get(0) == 1, "the price of a name")
        player.click(2)
        await _expect_slots(player, {}, named)
        player.click(0)
        # Who closes the window gets the stones back.
        player.close_window()
        await player.wait_for(lambda: named in player.windows[0], "the stones to come back")


async def _station(player: Player, name: str, menu: str) -> None:
    """Puts down a station and opens it, with as much in it as shift and click moves there."""
    await _open(player, await _put(player, name), menu)


@scenario
async def grindstones(target: Target) -> None:
    """A grindstone joins two worn tools."""
    async with target.player("grinder") as player:
        await _clear(player)
        for slot in (36, 37):
            player.set_creative(slot, protocol.ITEMS["iron_pickaxe"], 1, damage=200)
        await _station(player, "grindstone", "grindstone")
        for slot in (30, 31):  # Where the hotbar starts in this window.
            player.click(slot, 0, QUICK_MOVE)
        # 50 and 50 are left of 250, and 5% make 12 more.
        joined = replace(stack("iron_pickaxe"), damage=138)
        await player.wait_for(lambda: player.windows[player.window][2] == joined, "a better pickaxe")
        player.click(2)
        await _expect_slots(player, {}, joined)


@scenario
async def smithing_tables(target: Target) -> None:
    """A smithing table turns diamond into netherite, and says when things do not go together."""
    async with target.player("smith") as player:
        await _clear(player)
        for slot, name in enumerate(("netherite_upgrade_smithing_template", "diamond_sword", "netherite_ingot", "lapis_lazuli")):
            player.set_creative(36 + slot, protocol.ITEMS[name], 1)
        await _station(player, "smithing_table", "smithing")
        for slot in (31, 32, 34):
            player.click(slot, 0, QUICK_MOVE)
        await player.wait_for(lambda: player.numbers.get(0) == 1, "the sign that lapis lazuli does not fit")
        player.click(2, 0, QUICK_MOVE)
        player.click(33, 0, QUICK_MOVE)
        await player.wait_for(lambda: player.windows[player.window][3] == stack("netherite_sword"), "a better sword")
        player.click(3)
        slots = await player.all_slots()
        expect(slots[:4] == [None] * 4, f"the table still holds {slots[:4]}")
        expect(player.carried == stack("netherite_sword"), f"the cursor holds {player.carried}")


@scenario
async def stonecutters(target: Target) -> None:
    """A stonecutter makes the choice that a player pressed, by its place in the list."""
    async with target.player("mason") as player:
        await _clear(player)
        player.set_creative(36, protocol.ITEMS["andesite"], 3)
        await _station(player, "stonecutter", "stonecutter")
        player.click(29, 0, QUICK_MOVE)
        await player.wait_for(lambda: player.numbers.get(0) == -1, "nothing to be picked")
        player.press(1)
        await player.wait_for(lambda: player.windows[player.window][1] == stack("andesite_stairs"), "stairs")
        await player.wait_for(lambda: player.numbers[0] == 1, "choice 1 to be picked")
        player.click(1)
        await _expect_slots(player, {0: stack("andesite", 2), 1: stack("andesite_stairs")}, stack("andesite_stairs"))


@scenario
async def looms(target: Target) -> None:
    """A loom adds the picked pattern to a banner, and keeps it picked for the next one."""
    async with target.player("weaver") as player:
        await _clear(player)
        player.set_creative(36, protocol.ITEMS["white_banner"], 2)
        player.set_creative(37, protocol.ITEMS["red_dye"], 2)
        await _station(player, "loom", "loom")
        for slot in (31, 32):
            player.click(slot, 0, QUICK_MOVE)
        await player.wait_for(lambda: player.numbers.get(0) == -1, "nothing to be picked")
        player.press(4)
        await player.wait_for(lambda: player.windows[player.window][3] is not None, "a new banner")
        made = player.windows[player.window][3]
        expect(len(made.layers) == 1 and made.layers[0][1] == 14, f"{made} has no red layer")
        player.click(3)
        await _expect_slots(player, {0: stack("white_banner"), 1: stack("red_dye"), 3: made}, made)


@scenario
async def maps(target: Target) -> None:
    """A map shows the land and its holder, and a cartography table enlarges and locks it."""
    async with target.player("mapmaker") as player:
        await _clear(player)
        player.set_creative(37, protocol.ITEMS["map"], 1)
        player.select(1)
        player.use(0, 0)
        find = lambda: next((slot for slot, item in enumerate(player.windows[0]) if item and item.map is not None), None)
        slot = await player.wait_for(find, "a map in the inventory")
        # Creative players keep the empty one.
        expect(slot == 36, f"the map is in slot {slot}")
        first = player.windows[0][slot].map
        player.select(0)
        shows = lambda number: number in player.maps and bool(player.maps[number].marks)
        await player.wait_for(lambda: shows(first), "a marker on the map")
        kind, x, y = player.maps[first].marks[0]
        expect(kind == 0, f"the marker is of kind {kind}")
        middle = (64 + (y >> 1)) * 128 + 64 + (x >> 1)
        await player.wait_for(lambda: player.maps[first].colors[middle] >= 4, "the land where the player stands")

        player.set_creative(37, protocol.ITEMS["paper"], 1)
        player.set_creative(38, protocol.ITEMS["glass_pane"], 1)
        await _station(player, "cartography_table", "cartography_table")
        shown = lambda slot: player.windows[player.window][slot]
        for item in (30, 31):  # Where the hotbar starts in this window.
            player.click(item, 0, QUICK_MOVE)
        await player.wait_for(lambda: shown(2) == replace(stack("filled_map"), map=first, map_work=1), "a larger map")
        player.click(2)
        await player.wait_for(lambda: player.carried and player.carried.map_work is None, "the map to be finished")
        larger = player.carried.map
        expect(larger is not None and larger > first, f"the larger map has the number {larger}, after {first}")
        player.click(0)
        player.click(32, 0, QUICK_MOVE)
        await player.wait_for(lambda: shown(2) == replace(stack("filled_map"), map=larger, map_work=0), "a locked map")
        player.click(2, 0, QUICK_MOVE)
        done = lambda: next((item for item in player.windows[player.window][3:] if item and item.map is not None), None)
        locked = (await player.wait_for(done, "the locked map in the inventory")).map
        player.close_window()
        await player.wait_for(lambda: locked in player.maps, "the locked map to show")
        view = player.maps[locked]
        expect(view.locked and view.scale == 1, f"the last map has scale {view.scale}, and locked is {view.locked}")


@scenario
async def full_chests_give_a_signal(target: Target) -> None:
    """A comparator behind a chest lights a lamp as soon as the chest holds something."""
    async with target.player("counter") as player:
        await _clear(player)
        x, ground, z = await _clearing(player)
        await _fly_to(player, x + 0.5, ground + 3, z + 1.5)
        # Sneaking keeps it from joining a chest that an earlier scenario left.
        player.sneak(True)
        chest = await _put(player, "chest", (x - 1, ground, z))
        player.sneak(False)
        lamp = await _put(player, "redstone_lamp", (x + 1, ground, z))
        # It reads what is behind it as seen by who places it, so look east.
        player.look(-90, 0)
        await player.settle(0.1)
        await _put(player, "comparator", (x, ground, z))
        lit = protocol.BLOCKS["redstone_lamp[lit=true]"]
        expect(player.block(lamp) != lit, "the lamp is lit by an empty chest")
        player.set_creative(36, protocol.ITEMS["stone"], 3)
        await _open(player, chest, "generic_9x3")
        player.click(54, 0, QUICK_MOVE)
        await player.wait_for(lambda: player.block(lamp) == lit, "the lamp to light")
        player.click(0, 0, QUICK_MOVE)
        await player.wait_for(lambda: player.block(lamp) != lit, "the lamp to go out")


@scenario
async def dispensers(target: Target) -> None:
    """A dispenser pours its bucket out and fills it again, and a dropper fills a barrel."""
    async with target.player("engineer") as player:
        await _clear(player)
        x, ground, z = await _clearing(player)
        await _fly_to(player, x + 0.5, ground + 5, z + 1.5)
        # Blocks like these face whoever places them. Sneaking uses items on them instead of opening them.
        player.look(0, 90)
        player.sneak(True)
        await player.settle(0.1)
        dispenser = await _put(player, "dispenser", (x, ground, z))
        lever = await _put(player, "lever", (x - 1, ground, z))
        player.sneak(False)
        # Water would wash the lever away before the bucket is full again.
        player.set_creative(36, protocol.ITEMS["lava_bucket"], 1)
        await _open(player, dispenser, "generic_3x3")
        shown = lambda: player.windows[player.window][0]
        player.click(36, 0, QUICK_MOVE)
        front = (x, ground + 2, z)
        lava = protocol.BLOCKS["lava"]
        for wanted, item in ((True, "bucket"), (False, "lava_bucket")):
            for _ in range(1 if wanted else 2):
                player.place_on(lever)
                await player.settle(0.3)
            await player.wait_for(lambda: (player.block(front) == lava) == wanted, "the lava to change")
            await player.wait_for(lambda: shown() == stack(item), f"a {item} in the dispenser")
        player.close_window()

        player.look(0, -90)
        player.sneak(True)
        await player.settle(0.1)
        barrel = await _put(player, "barrel", (x + 1, ground, z))
        dropper = await _put(player, "dropper", barrel)
        lever = await _put(player, "lever", dropper)
        player.sneak(False)
        player.set_creative(36, protocol.ITEMS["stone"], 1)
        await _open(player, dropper, "generic_3x3")
        player.click(36, 0, QUICK_MOVE)
        await player.wait_for(lambda: shown() == stack("stone"), "a stone in the dropper")
        player.place_on(lever)
        await player.wait_for(lambda: shown() is None, "the stone to leave")
        player.close_window()
        await _open(player, barrel, "generic_9x3")
        await player.wait_for(lambda: shown() == stack("stone"), "the stone in the barrel")


@scenario
async def recipe_books(target: Target) -> None:
    """Items unlock recipes, a click on one fills the grid, and the book is there after coming back."""
    item = protocol.ITEMS
    player = target.player("reader")
    async with player:
        await _clear(player)
        await player.wait_for(lambda: player.recipe_for(item["crafting_table"]), "the recipe that everyone knows")
        expect(player.recipe_for(item["oak_planks"]) is None, "the planks are unlocked already")
        player.set_creative(9, item["oak_log"], 3)
        planks = await player.wait_for(lambda: player.recipe_for(item["oak_planks"]), "the recipe for planks")
        expect(planks.announced and planks.highlighted, f"the new recipe came as {planks}")
        shown = lambda slot: player.windows[0][slot]
        player.place_recipe(planks)
        await player.wait_for(lambda: shown(1) == stack("oak_log") and shown(0) == stack("oak_planks", 4), "a log in the grid")
        player.place_recipe(planks, everything=True)
        await player.wait_for(lambda: shown(1) == stack("oak_log", 3) and shown(9) is None, "all logs in the grid")
        table = player.recipe_for(item["crafting_table"])
        assert table is not None
        player.place_recipe(table)
        await player.wait_for(lambda: player.ghost == item["crafting_table"], "what a crafting table takes")
        await player.wait_for(lambda: shown(1) is None and shown(0) is None, "the grid to be empty")
        await player.wait_for(lambda: shown(36) == stack("oak_log", 3), "the logs in the hotbar")
        player.see_recipe(planks)
        player.leave_book(1, True, False)
        await player.settle(0.2)
    again = Player(player.host, player.port, player.name)
    async with again:
        found = await again.wait_for(lambda: again.recipe_for(item["oak_planks"]), "the recipe for planks again")
        expect(not found.announced and not found.highlighted, f"the old recipe came as {found}")
        expect(again.book_settings == [(False, False), (True, False), (False, False), (False, False)], f"the books are {again.book_settings}")


@scenario
async def crafters(target: Target) -> None:
    """A crafter with a cell shut turns a log into planks, and puts them in a barrel."""
    async with target.player("engineer") as player:
        await _clear(player)
        x, ground, z = await _clearing(player)
        await _fly_to(player, x + 0.5, ground + 5, z + 1.5)
        # It points at whoever places it.
        player.look(0, 90)
        player.sneak(True)
        await player.settle(0.1)
        crafter = await _put(player, "crafter", (x, ground, z))
        barrel = await _put(player, "barrel", crafter)
        lever = await _put(player, "lever", (x - 1, ground, z))
        player.sneak(False)
        player.set_creative(36, protocol.ITEMS["oak_log"], 1)
        await _open(player, crafter, "crafter_3x3")
        shown = lambda slot: player.windows[player.window][slot]
        player.switch_cell(0, False)
        await player.wait_for(lambda: player.numbers.get(0) == 1, "the first cell to shut")
        player.click(36, 0, QUICK_MOVE)
        # What it would make comes after the player's own slots.
        await player.wait_for(lambda: shown(45) == stack("oak_planks", 4), "planks in the preview")
        expect(shown(0) is None and shown(1) == stack("oak_log"), "the log is not in the second cell")
        player.click(45)
        player.place_on(lever)
        await player.wait_for(lambda: shown(1) is None and shown(45) is None, "the log to be used up")
        expect(player.carried is None, "the preview went to the cursor")
        await player.wait_for(lambda: player.numbers.get(9) == 1, "the sign that it has power")
        player.close_window()
        await _open(player, barrel, "generic_9x3")
        await player.wait_for(lambda: shown(0) == stack("oak_planks", 4), "the planks in the barrel")


@scenario
async def bundles(target: Target) -> None:
    """A bundle takes in stacks up to one stack's worth, and gives back the one that the player points at."""
    async with target.player("packer") as player:
        await _clear(player)
        for slot, name, count in ((36, "bundle", 1), (37, "stone", 40), (38, "dirt", 40)):
            player.set_creative(slot, protocol.ITEMS[name], count)
        shown = lambda slot: player.windows[0][slot]
        full = replace(stack("bundle"), contents=(stack("dirt", 24), stack("stone", 40)))
        player.click(36)
        player.click(37)
        player.click(38)
        await player.wait_for(lambda: shown(38) == stack("dirt", 16) and shown(37) is None, "the bundle to fill up")
        await player.wait_for(lambda: player.carried == full, "the full bundle on the cursor")
        player.click(36)
        await player.wait_for(lambda: shown(36) == full, "the bundle back in its slot")
        player.point_in_bundle(36, 1)
        player.click(36, 1)
        await player.wait_for(lambda: player.carried == stack("stone", 40), "the stone on the cursor")
        player.click(37)
        await player.wait_for(lambda: shown(37) == stack("stone", 40), "the stone back in its slot")
        expect(shown(36) == replace(full, contents=(stack("dirt", 24),)), f"the bundle holds {shown(36)}")


def _side(words: tuple[str, ...] = ("",) * 4, color: str = "black", glows: int = 0) -> dict[str, object]:
    return {"messages": list(words), "color": color, "has_glowing_text": glows}


@scenario
async def signs(target: Target) -> None:
    """A player writes on a sign, dyes it, lets it glow and waxes it, and whoever comes later can read it."""
    async with target.player("writer") as writer:
        await _clear(writer)
        x, ground, z = await _clearing(writer)
        await _fly_to(writer, x + 0.5, ground + 2, z - 0.5)
        writer.look(0, 0)  # South, so that the sign faces the player.
        await writer.settle(0.1)
        sign = await _put(writer, "oak_sign", (x, ground, z))
        await writer.wait_for(lambda: writer.editor == (sign, True), "the new sign to open")
        words = ("Welcome", "to the", "§cmine", "")
        writer.write_sign(sign, words)
        shows = lambda player, wanted: player.data_of(sign) == wanted
        read = _side(("Welcome", "to the", "mine", ""))
        text = {"front_text": read, "back_text": _side(), "is_waxed": 0}
        await writer.wait_for(lambda: shows(writer, text), "the words")
        writer.write_sign(sign, ("Too", "late", "for", "this"))
        for item, change in (("red_dye", {"color": "red"}), ("glow_ink_sac", {"has_glowing_text": 1})):
            writer.hold(protocol.ITEMS[item])
            writer.place_on(sign)
            text = {**text, "front_text": {**text["front_text"], **change}}
            await writer.wait_for(lambda: shows(writer, text), f"the sign after the {item}, not {writer.data_of(sign)}")
        await _fly_to(writer, x + 0.5, ground + 2, z + 1.5)
        writer.set_creative(36, 0, 0)
        writer.place_on(sign)
        await writer.wait_for(lambda: writer.editor == (sign, False), "the back to open")
        writer.write_sign(sign, ("Goodbye", "", "", ""), front=False)
        text = {**text, "back_text": _side(("Goodbye", "", "", ""))}
        await writer.wait_for(lambda: shows(writer, text), "the words on the back")
        writer.hold(protocol.ITEMS["honeycomb"])
        writer.place_on(sign)
        text = {**text, "is_waxed": 1}
        await writer.wait_for(lambda: shows(writer, text), "the wax")
        writer.editor = None
        writer.set_creative(36, 0, 0)
        writer.place_on(sign)
        async with target.player("reader") as reader:
            await reader.wait_for(lambda: reader.data_of(sign), "the sign", 30)
            expect(shows(reader, text), f"the sign came as {reader.data_of(sign)}")
        expect(writer.editor is None, "a waxed sign opened")


@scenario
async def banners(target: Target) -> None:
    """A banner with a pattern keeps it when it stands somewhere, and gives it to a copy."""
    async with target.player("herald") as player:
        await _clear(player)
        player.set_creative(36, protocol.ITEMS["white_banner"], 1)
        player.set_creative(37, protocol.ITEMS["red_dye"], 1)
        await _station(player, "loom", "loom")
        for slot in (31, 32):
            player.click(slot, 0, QUICK_MOVE)
        await player.wait_for(lambda: player.numbers.get(0) == -1, "nothing to be picked")
        player.press(4)
        made = await player.wait_for(lambda: player.windows[player.window][3], "a new banner")
        player.click(3)
        player.click(31)
        player.close_window()
        player.select(0)
        ground = _building_site(player)
        player.place_on(ground)
        spot = (ground[0], ground[1] + 1, ground[2])
        patterns = (await player.wait_for(lambda: player.data_of(spot).get("patterns"), "the pattern on the banner"))
        kind = player.registries["minecraft:banner_pattern"][made.layers[0][0]][0]
        expect(patterns == [{"pattern": kind, "color": "red"}], f"the banner shows {patterns}")
        player.set_creative(36, 0, 0)
        player.pick(spot, True)
        await player.wait_for(lambda: made in player.windows[0], "a copy of the banner")


@scenario
async def books(target: Target) -> None:
    """A player writes a book, reads it on a lectern, and signs it."""
    async with target.player("author") as player:
        await _clear(player)
        player.hold(protocol.ITEMS["writable_book"])
        await player.settle(0.3)  # The official server may read the text before it hands out the book.
        player.write_book(0, ["one", "two", "three"])
        draft = replace(stack("writable_book"), pages=("one", "two", "three"))
        await player.settle(0.3)  # Nobody tells the writer what they wrote.
        lectern = await _put(player, "lectern")
        empty = player.block(lectern)
        player.select(0)
        player.place_on(lectern)
        await player.wait_for(lambda: player.block(lectern) != empty, "the book on the lectern")
        player.set_creative(36, 0, 0)
        await _open(player, lectern, "lectern")
        await player.wait_for(lambda: player.windows[player.window] == [draft], "the book in the window")
        player.press(2)
        await player.wait_for(lambda: player.numbers.get(0) == 1, "the second page")
        player.press(100 + 2)
        await player.wait_for(lambda: player.numbers.get(0) == 2, "the third page")
        player.press(3)
        await player.wait_for(lambda: player.block(lectern) == empty, "the lectern to be empty")
        player.close_window()
        await player.wait_for(lambda: player.windows[0][36] == draft, "the book in the hand")
        player.write_book(0, ["all of it"], "Mine")
        signed = replace(stack("written_book"), pages=("all of it",), signed=("Mine", player.name))
        await player.wait_for(lambda: player.windows[0][36] == signed, f"the signed book, not {player.windows[0][36]}")
        player.use(0, 0)
        await player.wait_for(lambda: player.books_opened == 1, "the book to open")


@scenario
async def displays(target: Target) -> None:
    """Jukeboxes, shelves, bookshelves and campfires take single items, show them, and give them back."""
    async with target.player("keeper") as player:
        await _clear(player)
        x, ground, z = await _clearing(player)
        await _fly_to(player, x + 0.5, ground + 2, z - 0.5)
        player.look(0, 0)  # South, so that the fronts face the player, to the north.
        await player.settle(0.1)
        spot = (x, ground + 1, z)
        shown = lambda: [(e["Slot"], e["id"], e["count"]) for e in player.data_of(spot).get("Items", [])]

        async def swap(name: str) -> int:
            if player.block(spot) not in protocol.AIR_STATES:
                player.dig(spot)
                await player.wait_for(lambda: player.block(spot) in protocol.AIR_STATES, "the last block to go")
            await _put(player, name, (x, ground, z))
            player.select(0)
            return player.block(spot) or 0

        empty = await swap("jukebox")
        player.hold(protocol.ITEMS["music_disc_cat"])
        player.place_on(spot)
        await player.wait_for(lambda: player.block(spot) != empty, "the disc to go in")
        player.set_creative(36, 0, 0)
        player.place_on(spot)
        await player.wait_for(lambda: player.block(spot) == empty, "the disc to come out")
        disc = (1, protocol.ITEMS["music_disc_cat"])
        await player.wait_for(lambda: any(e.stack == disc for e in player.entities.values()), "the disc to lie there")

        empty = await swap("chiseled_bookshelf")
        player.hold(protocol.ITEMS["book"])
        player.touch(spot, 2, 0.9, 0.9, 0.0)  # The first place at the top, which is on the left seen from the north.
        await player.wait_for(lambda: player.block(spot) != empty, "the book on the shelf")
        filled = player.block(spot)
        player.touch(spot, 2, 0.1, 0.1, 0.0)
        await player.wait_for(lambda: player.block(spot) not in (empty, filled), "the second book")
        player.set_creative(36, 0, 0)
        player.touch(spot, 2, 0.1, 0.1, 0.0)
        await player.wait_for(lambda: player.block(spot) == filled, "the second book to come out")
        await player.wait_for(lambda: player.windows[0][36] == stack("book"), "the book in the hand")

        await swap("oak_shelf")
        player.set_creative(36, protocol.ITEMS["stone"], 5)
        player.touch(spot, 2, 0.1, 0.5, 0.0)
        await player.wait_for(lambda: shown() == [(2, "minecraft:stone", 5)], f"the stones on the shelf, not {shown()}")
        player.set_creative(36, protocol.ITEMS["dirt"], 1)
        player.touch(spot, 2, 0.1, 0.5, 0.0)
        await player.wait_for(lambda: shown() == [(2, "minecraft:dirt", 1)], "the dirt in their place")
        await player.wait_for(lambda: player.windows[0][36] == stack("stone", 5), "the stones back")

        await swap("campfire")
        player.hold(protocol.ITEMS["beef"])
        player.place_on(spot)
        await player.wait_for(lambda: shown() == [(0, "minecraft:beef", 1)], "the beef over the fire")


@scenario
async def frames_and_paintings(target: Target) -> None:
    """Frames hold items, turn them and show maps, paintings hang on walls, and both come off again."""
    async with target.player("curator") as player:
        await _clear(player)
        x, ground, z = await _clearing(player)
        await _fly_to(player, x + 0.5, ground + 2, z - 0.5)
        player.look(0, 0)
        await player.settle(0.1)
        await _put(player, "stone", (x, ground, z))
        player.select(0)
        wall, front = (x, ground + 1, z), (x, ground + 1, z - 1)
        there = lambda kind: next((e for e in player.entities.values() if e.kind == kind and e.position == front), None)

        async def hang(item: str, kind: int) -> Entity:
            player.hold(protocol.ITEMS[item])
            player.touch(wall, 2, 0.5, 0.5, 0.0)
            return await player.wait_for(lambda: there(kind), f"the {item} on the wall")

        painting = await hang("painting", protocol.PAINTING_ENTITY)
        expect(painting.data == 2, f"the painting looks to side {painting.data}, not to the north")
        await player.wait_for(lambda: painting.looks.get(8) == 2 and painting.looks.get(9, 0) > 0, "the motif")
        player.attack(painting.id)
        await player.wait_for(lambda: there(protocol.PAINTING_ENTITY) is None, "the painting to come off")

        frame = await hang("item_frame", protocol.FRAME_ENTITY)
        expect(frame.data == 2, f"the frame looks to side {frame.data}, not to the north")
        player.hold(protocol.ITEMS["diamond"])
        player.use_on_entity(frame.id)
        await player.wait_for(lambda: frame.looks.get(9) == stack("diamond"), "the diamond in the frame")
        for turn in (1, 2):
            player.use_on_entity(frame.id)
            await player.wait_for(lambda: frame.looks.get(10) == turn, f"the diamond to be turned {turn} times")
        player.attack(frame.id)
        await player.wait_for(lambda: frame.looks.get(9) is None, "the diamond to come out")
        player.set_creative(36, 0, 0)
        player.pick_entity(frame.id)
        await player.wait_for(lambda: player.windows[0][36] == stack("item_frame"), "a frame in the hand")

        player.set_creative(36, 0, 0)
        player.set_creative(37, protocol.ITEMS["map"], 1)
        player.select(1)
        player.use(0, -90)
        in_hand = lambda: player.windows[0][36] and player.windows[0][36].map
        await player.wait_for(lambda: in_hand() is not None, "a map in the inventory")
        number = in_hand()
        player.select(0)
        await player.settle(0.2)
        player.use_on_entity(frame.id)
        await player.wait_for(lambda: frame.looks.get(9) == replace(stack("filled_map"), map=number), "the map in the frame")
        marked = lambda: number in player.maps and any(kind == 1 for kind, _, _ in player.maps[number].marks)
        await player.wait_for(marked, "the mark of the frame on the map")
        for _ in range(2):
            player.attack(frame.id)
        await player.wait_for(lambda: there(protocol.FRAME_ENTITY) is None, "the frame to come off")
        player.dig(wall)
        await player.wait_for(lambda: player.block(wall) in protocol.AIR_STATES, "the wall to go")


@scenario
async def armor_stands(target: Target) -> None:
    """An armor stand is put down, dressed, undressed where it is clicked, and broken."""
    async with target.player("tailor") as player:
        await _clear(player)
        x, ground, z = await _clearing(player)
        await _fly_to(player, x + 0.5, ground + 2, z - 1.5)
        player.look(0, 0)
        await player.settle(0.1)
        player.select(0)
        player.hold(protocol.ITEMS["armor_stand"])
        player.touch((x, ground, z), 1, 0.5, 1.0, 0.5)
        spot = (x + 0.5, ground + 1.0, z + 0.5)
        there = lambda: next((e for e in player.entities.values() if e.kind == protocol.STAND_ENTITY and e.position == spot), None)
        stand = await player.wait_for(there, "the stand on the ground")
        await player.wait_for(lambda: protocol.SOUNDS["entity.armor_stand.place"] in player.sounds, "the sound of the stand")
        # What is as usual may go without saying.
        expect(stand.looks.get(15, 0) == 0, f"a new stand looks like {stand.looks.get(15)}")
        head = lambda: player.equipment.get(stand.id, {}).get(5)
        await player.settle(0.2)  # Vanilla dresses a stand without a sound in its first tick.
        player.hold(protocol.ITEMS["iron_helmet"])
        player.use_on_entity(stand.id, 0.5)
        await player.wait_for(lambda: head() == stack("iron_helmet"), "the helmet on the stand")
        await player.wait_for(lambda: protocol.SOUNDS["item.armor.equip_iron"] in player.sounds, "the clink of the helmet")
        player.set_creative(36, protocol.ITEMS["name_tag"], 1, name="Mannequin")
        player.use_on_entity(stand.id)
        await player.wait_for(lambda: stand.looks.get(2) == "Mannequin", "the name on the stand")
        async with target.player("customer") as other:
            worn = lambda: other.equipment.get(stand.id, {}).get(5)
            await other.wait_for(lambda: worn() == stack("iron_helmet"), "the helmet for who comes later")
        player.hold(protocol.ITEMS["stick"])
        player.use_on_entity(stand.id, 0.5)
        player.set_creative(36, 0, 0)
        player.use_on_entity(stand.id, 1.0)
        await player.settle(0.3)
        expect(not player.equipment[stand.id].get(0), "a stand without arms holds a stick")
        expect(head() is not None, "the helmet came off with a click on the chest")
        player.use_on_entity(stand.id, 1.7)
        in_hand = lambda: player.windows[0][36] == stack("iron_helmet")
        await player.wait_for(lambda: head() is None and in_hand(), "the helmet back in the hand")
        player.pick_entity(stand.id)
        await player.wait_for(lambda: stack("armor_stand") in player.windows[0], "a stand from the pick block key")
        player.attack(stand.id)
        await player.wait_for(lambda: stand.id not in player.entities, "the stand to break")


@scenario
async def brewing_stands(target: Target) -> None:
    """A brewing stand takes blaze powder and shows its bottles."""
    async with target.player("brewer") as player:
        await _clear(player)
        spot = await _put(player, "brewing_stand")
        player.set_creative(36, protocol.ITEMS["blaze_powder"], 3)
        player.set_creative(37, protocol.ITEMS["glass_bottle"], 2)
        empty = player.block(spot)
        await _open(player, spot, "brewing_stand")
        for slot in (32, 33):  # Where the hotbar starts in this window.
            player.click(slot, 0, QUICK_MOVE)
        await _expect_slots(player, {0: stack("glass_bottle"), 1: stack("glass_bottle"), 4: stack("blaze_powder", 2)})
        await player.wait_for(lambda: player.numbers.get(1) == 20 and player.numbers.get(3) == 20, "twenty rounds of fuel")
        await player.wait_for(lambda: player.block(spot) != empty, "the bottles to show")
