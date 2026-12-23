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
from .client import Connection, Entity, Player, Position, Refused, Stack, status
from .wire import WireError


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
async def status_ping(target: Target) -> None:
    """The server list shows the version, the player count and a ping."""
    answer, echoed = await status(target.host, target.port)
    expect(answer["version"]["protocol"] == protocol.PROTOCOL_VERSION, f"status reports {answer['version']}")
    expect(answer["players"]["max"] > 0, f"status reports {answer['players']}")
    expect("description" in answer, "status has no description")
    expect(echoed == 0x1122334455667788, f"ping came back as {echoed:#x}")


@scenario
async def wrong_version(target: Target) -> None:
    """An outdated client is told why, instead of being dropped."""
    player = target.player("old", version=protocol.PROTOCOL_VERSION - 1)
    try:
        await player.join(10)
    except Refused as reason:
        expect(str(reason), "the server gave an empty reason")
    else:
        raise AssertionError("a client of another version got in")
    finally:
        await player.leave()


@scenario
async def broken_packets(target: Target) -> None:
    """Nonsense ends that connection and leaves the server up for others."""
    async with target.player("bystander") as bystander:
        for what, data in {
            "a frame length that never ends": b"\xff" * 5,
            "an unknown packet id": b"\x01\x7f",
            "a handshake cut short": b"\x03\x00\x8b\x06",
            # Complete apart from the host's length of -1, so nothing else is there to object to.
            "a negative string length": b"\x0b\x00\x8b\x06\xff\xff\xff\xff\x0f\x63\xdd\x01",
        }.items():
            connection = await Connection.open(target.host, target.port)
            try:
                connection.send_raw(data)
                expect(await connection.closed_by_server(5), f"the server kept a connection that sent {what}")
            finally:
                await connection.close()
        await bystander.settle(0.2)
    await status(target.host, target.port)


@scenario
async def join(target: Target) -> None:
    """A player logs in, gets registries and a position, and stands on something."""
    async with target.player("join") as player:
        expect(player.game_mode == 1, f"game mode is {player.game_mode}; run the server in creative")
        expect(player.uuid in player.tab_list, "the player is not in their own tab list")
        for registry in ("dimension_type", "worldgen/biome", "chat_type", "damage_type"):
            expect(player.registries.get(f"minecraft:{registry}"), f"no {registry} registry")
        expect(player.tags.get("minecraft:block"), "no block tags")
        assert player.position is not None
        x, _, z = (int(part // 1) for part in player.position)
        chunk = player.chunks[x >> 4, z >> 4]
        expect(chunk.top(x, z) is not None, "there is nothing below the spawn position")


@scenario
async def registries_in_full(target: Target) -> None:
    """A client without the built-in data pack gets every registry entry's data."""
    async with target.player("full", known_packs=False) as player:
        missing = [
            f"{name}/{entry}" for name, entries in player.registries.items() for entry, data in entries if data is None
        ]
        expect(not missing, f"{len(missing)} registry entries have no data, such as {missing[:3]}")


@scenario
async def chunks(target: Target) -> None:
    """Every chunk in view arrives, decodes, and is centred on the player."""
    async with target.player("chunks") as player:
        assert player.position is not None
        cx, cz = int(player.position[0] // 16), int(player.position[2] // 16)
        reach = player.view_distance - 1
        square = [(cx + dx, cz + dz) for dx in range(-reach, reach + 1) for dz in range(-reach, reach + 1)
                  if dx * dx + dz * dz <= reach * reach]
        await player.wait_for(lambda: all(pos in player.chunks for pos in square), f"{len(square)} chunks", 60)
        expect(player.chunk_center == (cx, cz), f"chunks are centred on {player.chunk_center}, not {(cx, cz)}")
        expect(player.chunk_batches > 0, "chunks came outside a batch")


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


@scenario
async def chat(target: Target) -> None:
    """Both players see a message once, with its sender's name."""
    async with target.player("alice") as alice, target.player("bob") as bob:
        text = f"hello {secrets.token_hex(4)} \u00e9\u4e16"
        alice.say(text)
        for reader in (alice, bob):
            lines = await reader.wait_for(lambda: [line for line in reader.chat if text in line.text], "the message")
            expect(alice.name in lines[0].sender + lines[0].text, f"message has no sender: {lines[0]}")
        await bob.settle(0.3)
        seen = sum(text in line.text for line in bob.chat)
        expect(seen == 1, f"bob saw the message {seen} times")


@scenario
async def commands(target: Target) -> None:
    """A player without permissions is offered, and may run, only everyone's commands."""
    async with target.player("alice") as alice, target.player("bob") as bob:
        tree = await alice.wait_for(lambda: alice.commands, "the list of commands")
        expect({"help", "list", "me", "msg"} <= tree.names(), f"commands are missing: {tree.names()}")
        expect(not {"op", "gamemode", "stop"} & tree.names(), f"a player is offered {tree.names()}")
        # Clients complete such an argument with the names in their tab list.
        expect(tree.find("msg", "targets").argument == "entity", "msg does not take a player")
        expect(tree.find("tell", "targets", "message").executable, "tell does not lead to msg")

        def system_lines() -> list[str]:
            return [line.text for line in alice.chat if line.kind == "system"]

        alice.command("list")
        await alice.wait_for(lambda: [text for text in system_lines() if alice.name in text and bob.name in text], "the list")
        before = len(system_lines())
        alice.command("gamemode survival")
        await alice.wait_for(lambda: len(system_lines()) > before, "a refusal")
        await alice.settle(0.2)
        expect(alice.game_mode == 1, "a player without permissions changed their game mode")


@scenario
async def private_message(target: Target) -> None:
    """A private message reaches its target and nobody else."""
    async with target.player("alice") as alice, target.player("bob") as bob, target.player("eve") as eve:
        text = f"secret {secrets.token_hex(4)}"
        alice.command(f"msg {bob.name} {text}")
        lines = await bob.wait_for(lambda: [line for line in bob.chat if text in line.text], "the message")
        expect(alice.name in lines[0].sender + lines[0].text, f"message has no sender: {lines[0]}")
        await alice.wait_for(lambda: [line for line in alice.chat if text in line.text], "a copy for the sender")
        await eve.settle(0.3)
        expect(not any(text in line.text for line in eve.chat), "a private message reached someone else")


@scenario
async def operator_items(target: Target) -> None:
    """An operator hands out and takes items and experience."""
    async with target.operator() as chief, target.player("bob") as bob:
        chief.command("clear")
        chief.command(f"give {bob.name} stone 70")
        await _wait_for_slots(bob, {36: stack("stone", 64), 37: stack("stone", 6)})
        chief.command(f"clear {bob.name} stone 10")
        await _wait_for_slots(bob, {36: stack("stone", 54), 37: stack("stone", 6)})
        chief.command("give @s dirt")
        await _wait_for_slots(chief, {36: stack("dirt")})
        chief.command(f"experience set {bob.name} 7 levels")
        await bob.wait_for(lambda: bob.levels == 7, "seven levels")
        chief.command(f"clear {bob.name}")
        await _wait_for_slots(bob, {})


@scenario
async def operator_players(target: Target) -> None:
    """An operator changes a player's game mode, moves them and sends them away."""
    async with target.operator() as chief, target.player("bob") as bob:
        chief.command(f"tp {bob.name} 100.5 150 -20.5")
        await bob.wait_for(lambda: bob.position == (100.5, 150, -20.5), "being teleported")
        chief.command(f"gamemode spectator {bob.name}")
        await bob.wait_for(lambda: bob.game_mode == 3, "spectator mode")
        chief.command(f"kick {bob.name} time to go")
        try:
            await bob.wait_for(lambda: False, "being kicked")
        except Refused as refused:
            expect("time to go" in str(refused), f"the reason is {refused}")


@scenario
async def operator_blocks(target: Target) -> None:
    """An operator places and copies blocks, which everyone sees."""
    async with target.operator() as chief, target.player("bob") as bob:
        x, y, z = _building_site(bob)
        stone, air = protocol.BLOCKS["stone"], protocol.BLOCKS["air"]
        chief.command(f"tp @s {bob.name}")
        chief.command(f"fill {x} {y + 20} {z} {x + 1} {y + 20} {z} stone")
        await bob.wait_for(lambda: bob.block((x + 1, y + 20, z)) == stone, "two blocks of stone")
        chief.command(f"clone {x} {y + 20} {z} {x + 1} {y + 20} {z} {x} {y + 22} {z} replace move")
        await bob.wait_for(lambda: bob.block((x + 1, y + 22, z)) == stone, "the moved stone")
        await bob.wait_for(lambda: bob.block((x, y + 20, z)) == air, "the stone to leave its place")
        chief.command(f"setblock {x} {y + 22} {z} air")
        await bob.wait_for(lambda: bob.block((x, y + 22, z)) == air, "the stone to vanish")
        chief.command(f"fill {x} {y + 22} {z} {x + 1} {y + 22} {z} air")
        await bob.wait_for(lambda: bob.block((x + 1, y + 22, z)) == air, "the rest to vanish")


@scenario
async def operator_mobs(target: Target) -> None:
    """An operator makes a cow, moves it and takes it away."""
    async with target.operator() as chief, target.player("bob") as bob:
        assert bob.position is not None
        x, y, z = (math.floor(v) for v in bob.position)
        known = set(bob.entities)
        # High up, away from other cows. It falls, so only its way across counts.
        chief.command(f"tp @s {bob.name}")
        chief.command(f"summon cow {x + 0.5} {y + 40} {z + 0.5}")
        find = lambda: next((e for e in bob.entities.values() if e.kind == protocol.COW_ENTITY and e.id not in known), None)
        cow = await bob.wait_for(find, "the cow to appear")
        chief.command(f"tp {cow.uuid} {x + 6.5} {y + 40} {z + 0.5}")
        await bob.wait_for(lambda: abs(cow.position[0] - x - 6.5) < 1, "the cow to move")
        chief.command(f"kill {cow.uuid}")
        await bob.wait_for(lambda: cow.id not in bob.entities, "the cow to vanish")


@scenario
async def operator_scores(target: Target) -> None:
    """An operator puts a player on a team and shows their score."""
    async with target.operator() as chief, target.player("bob") as bob:
        goal, team = f"g{bob.name}", f"t{bob.name}"
        chief.command(f"team add {team}")
        chief.command(f"team join {team} {bob.name}")
        await bob.wait_for(lambda: bob.name in bob.teams.get(team, ()), "the team to form")
        chief.command(f"scoreboard objectives add {goal} dummy")
        chief.command(f"scoreboard players set {bob.name} {goal} 5")
        chief.command(f"scoreboard objectives setdisplay sidebar {goal}")
        await bob.wait_for(lambda: bob.displays.get(1) == goal and bob.scores.get((bob.name, goal)) == 5, "the score")
        chief.command(f"scoreboard players add @a[team={team},scores={{{goal}=5}}] {goal} 2")
        await bob.wait_for(lambda: bob.scores.get((bob.name, goal)) == 7, "the score to rise")
        chief.command(f"scoreboard players reset {bob.name}")
        await bob.wait_for(lambda: (bob.name, goal) not in bob.scores, "the score to go")
        chief.command(f"scoreboard objectives remove {goal}")
        chief.command(f"team remove {team}")
        await bob.wait_for(lambda: team not in bob.teams, "the team to go")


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
async def portal_mob(target: Target) -> None:
    """A mob goes through a portal by itself, and is the same one at the other end."""
    async with target.operator() as chief, target.player("bob") as bob:
        x, y, z = await _light_portal(chief, bob)
        await _pass_portal(chief, bob, (x + 2, y + 1, z + 0.5), "minecraft:the_nether")
        await bob.wait_for(lambda: _is_in_portal(bob), "the portal in the Nether", timeout=30)
        chief.command(f"summon cow {x + 2}.0 {y + 1} {z + 0.5}")
        # Other cows live on the ground, far below.
        find = lambda: next(
            (e for e in chief.entities.values() if e.kind == protocol.COW_ENTITY and e.position[1] > y - 2), None
        )
        cow = await chief.wait_for(find, "the cow to appear")
        across = lambda: next((e for e in bob.entities.values() if e.uuid == cow.uuid), None)
        arrived = await bob.wait_for(across, "the cow in the Nether", timeout=30)
        expect(arrived.kind == protocol.COW_ENTITY and arrived.id != cow.id, f"{arrived} came out")
        expect(math.dist(arrived.position, bob.position) < 6, f"it came out at {arrived.position}, not {bob.position}")
        await chief.wait_for(lambda: cow.id not in chief.entities, "the cow to leave")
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
        # Nothing hurts someone who is still loading, and a busy server may take a while to hear that they are done.
        for _ in range(10):
            chief.command(f"kill {bob.name}")
            await bob.settle(1)
            if len(bob.deaths) == 2:
                break
        expect(len(bob.deaths) == 2, "bob cannot be killed")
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


@scenario
async def players_see_each_other(target: Target) -> None:
    """Joining, moving and leaving all show up for another player."""
    async with target.player("watcher") as watcher:
        mover = target.player("mover")
        async with mover:
            find = lambda: next((e for e in watcher.entities.values() if e.uuid == mover.uuid), None)
            entity = await watcher.wait_for(find, "the other player to appear")
            expect(entity.kind == protocol.PLAYER_ENTITY, f"the other player has entity type {entity.kind}")
            expect(watcher.tab_list.get(mover.uuid) == mover.name, "the other player is not in the tab list")  # type: ignore[arg-type]
            await mover.wait_for(lambda: any(e.uuid == watcher.uuid for e in mover.entities.values()), "the first player")
            assert mover.position is not None
            x, y, z = mover.position
            mover.fly()
            await mover.walk_to(x, y + 15, z)  # Clear of trees and slopes.
            await mover.walk_to(x + 3, y + 16, z - 2)
            goal = mover.position

            def arrived() -> bool:
                return all(abs(a - b) < 0.05 for a, b in zip(entity.position, goal))

            await watcher.wait_for(arrived, f"the other player to reach {goal}")
        await watcher.wait_for(lambda: entity.id not in watcher.entities, "the other player to vanish")
        await watcher.wait_for(lambda: mover.uuid not in watcher.tab_list, "the tab list entry to go")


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


@scenario
async def redstone_lamp(target: Target) -> None:
    """A lever lights the lamp under it for everyone, and turns it off again."""
    lit, unlit = protocol.BLOCKS["redstone_lamp[lit=true]"], protocol.BLOCKS["redstone_lamp"]
    async with target.player("watcher") as watcher, target.player("builder") as builder:
        ground = await _clearing(builder)
        await _fly_to(builder, ground[0] + 0.5, ground[1] + 4, ground[2] + 0.5)
        lamp = (ground[0], ground[1] + 1, ground[2])
        lever = (lamp[0], lamp[1] + 1, lamp[2])
        await watcher.wait_for(lambda: watcher.block(lamp) is not None, "the building site's chunk")
        if builder.block(lamp) not in protocol.AIR_STATES:
            builder.dig(lamp)
            await builder.wait_for(lambda: builder.block(lamp) == 0, f"the plant at {lamp} to break")
        builder.hold(protocol.ITEMS["redstone_lamp"])
        builder.place_on(ground)
        await builder.wait_for(lambda: builder.block(lamp) == unlit, f"a lamp at {lamp}")
        builder.hold(protocol.ITEMS["lever"])
        builder.place_on(lamp)
        await builder.wait_for(lambda: builder.block(lever) not in protocol.AIR_STATES, f"a lever at {lever}")
        for state in (lit, unlit):
            builder.place_on(lever)
            for player in (builder, watcher):
                await player.wait_for(lambda: player.block(lamp) == state, f"the lamp to change to state {state}")
        # Without its lamp, the lever falls off.
        builder.dig(lamp)
        await watcher.wait_for(lambda: watcher.block(lamp) == watcher.block(lever) == 0, "both blocks to go")


@scenario
async def doors(target: Target) -> None:
    """A door has two halves, which open and close together."""
    async with target.player("porter") as player:
        ground = await _clearing(player)
        lower = (ground[0], ground[1] + 1, ground[2])
        upper = (lower[0], lower[1] + 1, lower[2])
        # Above the door, since the ground may rise just outside the clearing.
        await _fly_to(player, ground[0] + 0.5, ground[1] + 4, ground[2] + 0.5)
        player.hold(protocol.ITEMS["oak_door"])
        is_door = lambda is_open: (
            player.block(lower) in protocol.DOOR_STATES["lower", is_open]
            and player.block(upper) in protocol.DOOR_STATES["upper", is_open]
        )
        player.place_on(ground)
        await player.wait_for(lambda: is_door(False), "a closed door")
        player.place_on(upper)
        await player.wait_for(lambda: is_door(True), "the door to open")
        player.place_on(upper)
        await player.wait_for(lambda: is_door(False), "the door to close")
        player.dig(upper)
        await player.wait_for(lambda: player.block(lower) == player.block(upper) == 0, "both halves to break")


@scenario
async def beds_by_day(target: Target) -> None:
    """A bed sets the respawn point at any time, but nobody sleeps in it by day."""
    async with target.player("sleeper") as player:
        # With room for the other half, whichever way the player looks.
        ground = await _clearing(player)
        foot = (ground[0], ground[1] + 1, ground[2])
        await _fly_to(player, ground[0] + 0.5, ground[1] + 2, ground[2] + 0.5)
        player.hold(protocol.ITEMS["red_bed"])
        player.place_on(ground)
        await player.wait_for(lambda: player.block(foot) not in protocol.AIR_STATES, "the bed")
        for wanted in ("block.minecraft.set_spawn", "block.minecraft.bed.no_sleep"):
            player.place_on(foot)
            await player.wait_for(lambda: any(line.text == wanted for line in player.chat), wanted)
        said = [line.text for line in player.chat].count("block.minecraft.set_spawn")
        expect(said == 1, f"the respawn point was set {said} times")
        player.dig(foot)
        await player.wait_for(lambda: player.block(foot) == 0, "the bed to break")


@scenario
async def flowing_water(target: Target) -> None:
    """Water from a bucket spreads, and dries up when the bucket takes it back."""
    air, source, flowing = (protocol.BLOCKS[name] for name in ("air", "water", "water[level=1]"))
    async with target.player("plumber") as player:
        x, ground, z = await _clearing(player)
        await _fly_to(player, x + 0.5, ground + 3, z + 0.5)
        spot = (x, ground + 1, z)
        beside = [(x + dx, ground + 1, z + dz) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        player.hold(protocol.ITEMS["water_bucket"])
        player.use(0, 90)
        await player.wait_for(lambda: player.block(spot) == source, f"water at {spot}")
        # To every side on level ground, but only towards a drop if there is one nearby.
        await player.wait_for(lambda: any(player.block(pos) == flowing for pos in beside), "the water to spread")
        player.hold(protocol.ITEMS["bucket"])
        player.use(0, 90)
        await player.wait_for(lambda: all(player.block(pos) == air for pos in (spot, *beside)), "the water to dry up", 20)


async def _come_to_rest(player: Player, entity: Entity) -> tuple[float, float, float]:
    """Where an entity lies once it has not moved for a second and a half."""
    for _ in range(12):
        before = entity.position
        await player.settle(1.5)
        if all(abs(a - b) < 0.05 for a, b in zip(before, entity.position)):
            return entity.position
    raise AssertionError(f"the entity still moves, at {entity.position}")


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


def _open_side(player: Player, spot: Position, steps: int, climb: int = 1) -> tuple[int, int] | None:
    """A side of `spot` where cattle can walk so far, and a player can fly above them. `climb` is how far
    up or down it may lead."""
    x, ground, z = spot

    def top(x: int, z: int) -> int | None:
        chunk = player.chunks.get((x >> 4, z >> 4))
        y = chunk.top(x, z) if chunk else None
        return y if y is not None and player.block((x, y, z)) in protocol.FIRM_STATES else None

    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        for wide in (-1, 0, 1):
            lane = [ground] + [top(x + dx * step + dz * wide, z + dz * step + dx * wide) for step in range(1, steps + 1)]
            # One block at a time, and never far up or down.
            if any(b is None or abs(b - ground) > climb or a is None or abs(b - a) > climb for a, b in zip(lane, lane[1:])):
                break
        else:
            return dx, dz
    return None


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


@scenario
async def dropped_items(target: Target) -> None:
    """A thrown stack falls and lies where everyone sees it, until someone comes for it."""
    async with target.player("catcher") as catcher, target.player("thrower") as thrower:
        x, ground, z = await _clearing(catcher)
        await asyncio.gather(
            _fly_to(thrower, x + 0.5, ground + 7, z + 0.5), _fly_to(catcher, x + 0.5, ground + 12, z + 0.5)
        )
        thrown = (5, protocol.ITEMS["stone"])  # Trees drop items of their own.
        find = lambda: next((e for e in catcher.entities.values() if e.stack == thrown), None)
        thrower.look(0, 90)  # Straight down.
        await thrower.settle(0.1)
        thrower.throw(protocol.ITEMS["stone"], 5)
        item = await catcher.wait_for(find, "the thrown item to appear")
        expect(item.kind == protocol.ITEM_ENTITY, f"the item shows as entity type {item.kind}")
        landed = await _come_to_rest(catcher, item)
        # Mud is a little lower than a full block.
        expect(ground + 0.8 < landed[1] < ground + 1.01, f"the item rests at {landed}, not on the ground at {ground}")
        await thrower.walk_to(x + 5, ground + 9, z + 0.5)
        await catcher.walk_to(*landed)
        await thrower.wait_for(lambda: any(taken[0] == item.id for taken in thrower.pickups), "the pickup")
        expect((item.id, catcher.entity_id, 5) in thrower.pickups, f"the pickup shows as {thrower.pickups}")
        await thrower.wait_for(lambda: item.id not in thrower.entities, "the item to vanish")


@scenario
async def a_cows_life(target: Target) -> None:
    """A cow hatches from an egg, comes for wheat, and dies by the sword, leaving beef."""
    async with target.player("farmer") as farmer:
        assert farmer.position is not None and farmer.entity_id is not None
        cx, cz = int(farmer.position[0] // 16), int(farmer.position[2] // 16)
        around = [(cx + dx, cz + dz) for dx in range(-3, 4) for dz in range(-3, 4)]
        await farmer.wait_for(lambda: all(pos in farmer.chunks for pos in around), "the chunks around", 30)
        x, ground, z = await _clearing(farmer, lambda spot: _open_side(farmer, spot, 6) is not None)
        dx, dz = _open_side(farmer, (x, ground, z), 6) or (0, 0)
        await _fly_to(farmer, x + 0.5, ground + 4, z + 0.5)
        # Others may live here already.
        known = set(farmer.entities)
        farmer.hold(protocol.ITEMS["cow_spawn_egg"])
        farmer.place_on((x, ground, z))
        find = lambda: next((e for e in farmer.entities.values() if e.kind == protocol.COW_ENTITY and e.id not in known), None)
        cow = await farmer.wait_for(find, "the cow to appear")
        # It may take its first step before anyone hears of it.
        expect(math.dist(cow.first, (x + 0.5, ground + 1, z + 0.5)) < 0.3, f"the cow hatched at {cow.first}")

        def away() -> float:
            assert farmer.position is not None
            return math.hypot(farmer.position[0] - cow.position[0], farmer.position[2] - cow.position[2])

        farmer.hold(protocol.ITEMS["wheat"])
        await farmer.walk_to(x + 0.5 + 6 * dx, ground + 4, z + 0.5 + 6 * dz)
        before = away()
        await farmer.wait_for(lambda: away() < before - 2, "the cow to come for the wheat", 20)

        for _ in range(12):
            if cow.id not in farmer.entities:
                break
            # It flees at the first blow, perhaps under a tree. Wheat brings it back out.
            try:
                await farmer.walk_to(cow.position[0], cow.position[1] + 3, cow.position[2])
            except WireError:
                farmer.hold(protocol.ITEMS["wheat"])
                await farmer.settle(2)
                continue
            farmer.hold(protocol.ITEMS["diamond_sword"])
            await farmer.settle(0.7)
            farmer.attack(cow.id)
            await farmer.settle(0.3)
            if sum(hit == (cow.id, "player_attack", farmer.entity_id) for hit in farmer.hits) >= 2:
                break
        await farmer.wait_for(lambda: cow.id not in farmer.entities, "the cow to die")
        beef = protocol.ITEMS["beef"]
        await farmer.wait_for(lambda: any(e.stack and e.stack[1] == beef for e in farmer.entities.values()), "the beef")


@scenario
async def farm_animals(target: Target) -> None:
    """Two cows that are fed have a calf, and a sheep gives its wool only once."""
    async with target.player("farmer") as farmer:
        assert farmer.position is not None
        x, ground, z = await _workshop(farmer)
        known = set(farmer.entities)

        def born(kind: int) -> list[Entity]:
            # Nothing appears by itself so close to a player.
            return [
                e for e in farmer.entities.values()
                if e.kind == kind and e.id not in known and math.dist(e.first, (x, ground, z)) < 16
            ]

        farmer.hold(protocol.ITEMS["cow_spawn_egg"])
        for count in (1, 2):
            farmer.place_on((x, ground, z))
            await farmer.wait_for(lambda: len(born(protocol.COW_ENTITY)) == count, f"cow {count}")
        farmer.hold(protocol.ITEMS["wheat"])
        for cow in born(protocol.COW_ENTITY):
            farmer.use_on_entity(cow.id)
        await farmer.wait_for(lambda: len(born(protocol.COW_ENTITY)) == 3, "the calf", 20)

        farmer.hold(protocol.ITEMS["sheep_spawn_egg"])
        farmer.place_on((x, ground, z))
        sheep = (await farmer.wait_for(lambda: born(protocol.SHEEP_ENTITY), "the sheep"))[0]

        def wool() -> int:
            fallen = [e for e in born(protocol.ITEM_ENTITY) if math.dist(e.first, sheep.position) < 5]
            return sum(e.stack[0] for e in fallen if e.stack is not None)

        farmer.hold(protocol.ITEMS["shears"])
        for _ in range(10):
            # Downhill it may walk out of reach, or under a tree for a while.
            try:
                await farmer.walk_to(sheep.position[0], sheep.position[1] + 3, sheep.position[2])
            except WireError:
                await farmer.settle(1)
                continue
            farmer.use_on_entity(sheep.id)
            await farmer.settle(0.5)
            if wool():
                break
        expect(wool() > 0, "the sheep kept its wool")
        await farmer.settle(0.3)
        shorn = wool()
        expect(1 <= shorn <= 3, f"the sheep gave {shorn} wool")
        farmer.use_on_entity(sheep.id)
        await farmer.settle(0.5)
        # Stacks that lie together become one in the meantime.
        expect(wool() <= shorn, "the sheep gave wool twice")


async def _hatch(owner: Player, egg: str, kind: int) -> Entity:
    """A new animal next to a player."""
    x, ground, z = await _workshop(owner)
    known = set(owner.entities)
    owner.hold(protocol.ITEMS[egg])
    owner.place_on((x, ground, z))
    return (await owner.wait_for(
        lambda: [e for e in owner.entities.values() if e.kind == kind and e.id not in known], f"what comes out of a {egg}"
    ))[0]


async def _click_until(owner: Player, animal: Entity, done: Callable[[], bool], what: str) -> None:
    """Follows an animal and clicks it with what the player holds."""
    for _ in range(40):
        # Downhill it may walk out of reach, or under a tree for a while.
        try:
            await owner.walk_to(animal.position[0], animal.position[1] + 3, animal.position[2])
        except WireError:
            await owner.settle(1)
            continue
        owner.use_on_entity(animal.id)
        await owner.settle(0.5)
        if done():
            return
    raise AssertionError(what)


@scenario
async def wind_charge(target: Target) -> None:
    """The wind that bursts out of a wind charge pulls a lever."""
    async with target.player("breezy") as player:
        x, ground, z = await _workshop(player)
        lever = (x, ground + 1, z)
        player.hold(protocol.ITEMS["lever"])
        player.place_on((x, ground, z))
        await player.wait_for(lambda: player.block(lever) not in protocol.AIR_STATES, "the lever")
        before = player.block(lever)
        player.hold(protocol.ITEMS["wind_charge"])
        await player.settle(0.2)
        player.use(0, 90)
        await player.wait_for(lambda: player.block(lever) != before, "the wind to pull the lever")
        expect(player.block(lever) not in protocol.AIR_STATES, "the wind broke the lever")
        expect(len(player.explosions) == 1, f"there were {len(player.explosions)} bursts")


@scenario
async def trident_storm(target: Target) -> None:
    """In a thunderstorm, a trident calls lightning onto a pig and returns."""
    async with target.operator() as fisher:
        # Servers only tell of thunder that changes, and it may be there without rain.
        fisher.command("weather clear")
        await fisher.settle(1)
        fisher.command("weather thunder")
        try:
            x, ground, z = await _workshop(fisher)
            known = set(fisher.entities)
            new = lambda kind: next((e for e in fisher.entities.values() if e.kind == kind and e.id not in known), None)
            # Before digging, since a trident left in hand breaks no blocks in creative mode.
            fisher.hold(protocol.ITEMS["pig_spawn_egg"])
            # In a pit, for a pig that wanders off may hide behind a hill.
            await fisher.walk_to(x + 0.5, ground + 2, z + 0.5)
            for depth in range(2):
                pit = (x, ground - depth, z)
                fisher.dig(pit)
                await fisher.wait_for(lambda: fisher.block(pit) in protocol.AIR_STATES, "the pit")
            fisher.place_on((x, ground - 2, z))
            # Pigs of the world may come into view just now.
            in_pit = lambda pig: math.dist(pig.position, (x + 0.5, ground - 1, z + 0.5)) < 1.5
            pigs = lambda: [e for e in fisher.entities.values() if e.kind == protocol.PIG_ENTITY and e.id not in known and in_pit(e)]
            pig = (await fisher.wait_for(pigs, "the pig"))[0]
            fisher.hold_enchanted(protocol.ITEMS["trident"], loyalty=3, channeling=1)
            # Lightning only answers a trident once the storm has come up, which takes five seconds or more.
            await fisher.wait_for(lambda: fisher.rain * fisher.thunder > 0.95, "the thunder", 30)
            struck = False
            is_hit = lambda: (pig.id, "trident", fisher.entity_id) in fisher.hits
            for _ in range(8):
                if is_hit():
                    break
                await _shoot(fisher, *_aim(fisher, (pig.position[0], pig.position[1] + 0.5, pig.position[2])))
                # The bolt stays for a few ticks only.
                for _ in range(20):
                    # Not those that strike somewhere by chance.
                    near = lambda e: e.kind == protocol.LIGHTNING_ENTITY and e.id not in known and math.dist(e.position, pig.position) < 2
                    struck = struck or is_hit() and any(near(e) for e in fisher.entities.values())
                    await fisher.settle(0.05)
            expect(is_hit(), f"no trident hit the pig at {pig.position} from {fisher.position}, only {fisher.hits}")
            expect(struck, "no lightning struck the pig")
            await fisher.wait_for(lambda: not new(protocol.TRIDENT_ENTITY), "the trident to come back")
        finally:
            # Later scenarios want no rain.
            fisher.command("weather clear")
            await fisher.settle(0.2)


@scenario
async def golems(target: Target) -> None:
    """A pumpkin brings snow, iron and copper to life."""
    async with target.player("sculptor") as sculptor:
        x, ground, z = await _workshop(sculptor)
        known = set(sculptor.entities)
        new = lambda kind: next((e for e in sculptor.entities.values() if e.kind == kind and e.id not in known), None)

        async def crown(top: Position, kind: int, name: str) -> None:
            sculptor.hold(protocol.ITEMS["carved_pumpkin"])
            sculptor.place_on(top)
            await sculptor.wait_for(lambda: new(kind), name)

        foot = await _put(sculptor, "iron_block", (x, ground, z))
        chest = await _put(sculptor, "iron_block", foot)
        for side in (x - 1, x + 1):
            prop = await _put(sculptor, "stone", (side, ground, z))
            await _put(sculptor, "iron_block", prop)
            sculptor.dig(prop)
            await sculptor.wait_for(lambda: sculptor.block(prop) in protocol.AIR_STATES, "the prop to break")
        await crown(chest, protocol.IRON_GOLEM_ENTITY, "the iron golem")
        await sculptor.wait_for(lambda: sculptor.block(chest) in protocol.AIR_STATES, "the iron to vanish")
        # Away from the golem, which may stand in the way.
        body = await _put(sculptor, "copper_block", await _workshop(sculptor))
        await crown(body, protocol.COPPER_GOLEM_ENTITY, "the copper golem")
        await sculptor.wait_for(lambda: sculptor.block(body) == protocol.BLOCKS["copper_chest"], "the chest of the copper golem")
        snow = await _put(sculptor, "snow_block", await _put(sculptor, "snow_block", await _workshop(sculptor)))
        await crown(snow, protocol.SNOW_GOLEM_ENTITY, "the snow golem")


@scenario
async def wolves(target: Target) -> None:
    """Bones tame a wolf. It sits when its owner says so, and wears a collar that they can dye."""
    async with target.player("shepherd") as owner:
        wolf = await _hatch(owner, "wolf_spawn_egg", protocol.WOLF_ENTITY)
        flags = lambda: wolf.looks.get(18, 0)
        expect(wolf.looks.get(19) is None, "a wild wolf has an owner")
        owner.hold(protocol.ITEMS["bone"])
        await _click_until(owner, wolf, lambda: flags() & 4 != 0, "no bone tamed the wolf")
        expect(wolf.looks[19] == owner.uuid, f"the wolf belongs to {wolf.looks[19]}")
        expect(wolf.looks[9] == 40, f"the tame wolf has {wolf.looks[9]} health")
        await owner.wait_for(lambda: flags() == 5, "the wolf to sit")
        owner.hold(protocol.ITEMS["blue_dye"])
        await _click_until(owner, wolf, lambda: wolf.looks.get(21) == 11, "the collar is not blue")
        expect(flags() == 5, "the wolf got up for a dye")
        owner.set_creative(36, 0, 0)
        owner.use_on_entity(wolf.id)
        await owner.wait_for(lambda: flags() == 4, "the wolf to get up")


@scenario
async def cats(target: Target) -> None:
    """Fish tames a cat, which sits and wears a collar."""
    async with target.player("cat_lady") as owner:
        cat = await _hatch(owner, "cat_spawn_egg", protocol.CAT_ENTITY)
        flags = lambda: cat.looks.get(18, 0)
        expect(cat.looks.get(19) is None, "a stray has an owner")
        expect(cat.looks.get(20, 1) in range(11), f"the cat has the unknown look {cat.looks.get(20)}")
        expect(cat.looks.get(24, 0) in range(2), f"the cat has the unknown voice {cat.looks.get(24)}")
        owner.hold(protocol.ITEMS["cod"])
        await _click_until(owner, cat, lambda: flags() & 4 != 0, "no fish tamed the cat")
        expect(cat.looks[19] == owner.uuid, f"the cat belongs to {cat.looks[19]}")
        expect(cat.looks.get(9) == 10, f"the tame cat has {cat.looks.get(9)} health")
        await owner.wait_for(lambda: flags() == 5, "the cat to sit")
        owner.hold(protocol.ITEMS["blue_dye"])
        await _click_until(owner, cat, lambda: cat.looks.get(23) == 11, "the collar is not blue")
        owner.set_creative(36, 0, 0)
        owner.use_on_entity(cat.id)
        await owner.wait_for(lambda: flags() == 4, "the cat to get up")


@scenario
async def enchanted_sword(target: Target) -> None:
    """A sword of the highest sharpness kills a cow at once, and the client hears of what else is on it."""
    async with target.player("knight") as knight:
        x, ground, z = await _workshop(knight)
        known = set(knight.entities)
        knight.hold(protocol.ITEMS["cow_spawn_egg"])
        knight.place_on((x, ground, z))
        find = lambda: next((e for e in knight.entities.values() if e.kind == protocol.COW_ENTITY and e.id not in known), None)
        cow = await knight.wait_for(find, "the cow")
        knight.hold_enchanted(protocol.ITEMS["diamond_sword"], sharpness=255, efficiency=5, sweeping_edge=3)
        await knight.wait_for(lambda: "enchantment.efficiency/mainhand" in knight.modifiers, "the attributes")
        expect(knight.modifiers["enchantment.efficiency/mainhand"] == 26, f"the changes are {knight.modifiers}")
        expect(knight.modifiers["enchantment.sweeping_edge/mainhand"] == 0.75, f"the changes are {knight.modifiers}")
        # The sword needs a moment to be ready.
        await knight.settle(1)
        knight.attack(cow.id)
        await knight.wait_for(lambda: (cow.id, 2) in knight.gestures, "the sparks of an enchanted weapon")
        await knight.wait_for(lambda: cow.id not in knight.entities, "the cow to die")


async def _workshop(player: Player, suits: Callable[[Position], bool] = lambda _: True) -> Position:
    """Hovers over level ground that is far enough from where the others are to leave holes in it."""
    assert player.position is not None
    x, y, z = player.position
    await _fly_to(player, x + 40, y + 25, z + 40)
    cx, cz = int(player.position[0] // 16), int(player.position[2] // 16)
    around = [(cx + dx, cz + dz) for dx in range(-3, 4) for dz in range(-3, 4)]
    await player.wait_for(lambda: all(pos in player.chunks for pos in around), "the chunks around", 30)
    x, ground, z = await _clearing(player, suits)
    # Across above the trees, and then straight down.
    await player.walk_to(x + 0.5, player.position[1], z + 0.5, step=0.9)
    await player.walk_to(x + 0.5, ground + 4, z + 0.5, step=0.9)
    return x, ground, z


@scenario
async def golden_apple(target: Target) -> None:
    """A golden apple gives its effects, and milk takes them away."""
    async with target.player("eater") as eater:
        effects = protocol.EFFECTS
        eater.hold(protocol.ITEMS["golden_apple"])
        await eater.settle(0.2)
        eater.use(0, 0)
        await eater.wait_for(lambda: len(eater.effects) == 2, "the effects of the apple")
        wanted = {effects["regeneration"]: (1, 100), effects["absorption"]: (0, 2400)}
        expect(eater.effects == wanted, f"the apple gave {eater.effects}")
        eater.hold(protocol.ITEMS["milk_bucket"])
        await eater.settle(0.2)
        eater.use(0, 0)
        await eater.wait_for(lambda: not eater.effects, "the milk to end the effects")


@scenario
async def splash_potions(target: Target) -> None:
    """A splash potion works where it breaks, and a lingering one leaves a cloud."""
    async with target.player("brewer") as brewer:
        x, ground, z = await _workshop(brewer)
        speed = protocol.EFFECTS["speed"]
        await brewer.walk_to(x + 0.5, ground + 1, z + 0.5, lands=True)
        brewer.hold_potion(protocol.ITEMS["splash_potion"], protocol.POTIONS["swiftness"])
        await brewer.settle(0.2)
        brewer.use(0, 90)
        await brewer.wait_for(lambda: speed in brewer.effects, "the potion to work")
        level, ticks = brewer.effects[speed]
        expect(level == 0 and 2700 < ticks <= 3600, f"the potion gave level {level} for {ticks} ticks")

        brewer.effects.clear()
        brewer.hold_potion(protocol.ITEMS["lingering_potion"], protocol.POTIONS["harming"])
        await brewer.settle(0.2)
        brewer.use(0, 90)
        find = lambda: next((e for e in brewer.entities.values() if e.kind == protocol.CLOUD_ENTITY), None)
        cloud = await brewer.wait_for(find, "the cloud")
        expect(abs(cloud.position[1] - ground - 1) < 0.5, f"the cloud is at {cloud.position}")


@scenario
async def falling_sand(target: Target) -> None:
    """Sand that loses its support falls as an entity and lies down as a block."""
    async with target.player("digger") as digger:
        x, ground, z = await _workshop(digger)
        for item, height in (("stone", 0), ("stone", 1), ("sand", 2)):
            await _put(digger, item, (x, ground + height, z))
        sand, air = protocol.BLOCKS["sand"], protocol.AIR_STATES
        known = set(digger.entities)
        digger.dig((x, ground + 2, z))
        falling = lambda: any(
            e.kind == protocol.FALLING_BLOCK_ENTITY and e.id not in known for e in digger.entities.values()
        )
        await digger.wait_for(falling, "the sand to fall")
        await digger.wait_for(lambda: digger.block((x, ground + 2, z)) == sand, "the sand to land")
        expect(digger.block((x, ground + 3, z)) in air, "the sand is in two places")
        await digger.wait_for(lambda: not falling(), "the falling sand to vanish")


@scenario
async def tnt(target: Target) -> None:
    """Lit TNT waits for four seconds and digs a hole."""
    async with target.player("miner") as miner:
        x, ground, z = await _workshop(miner)
        await _put(miner, "tnt", (x, ground, z))
        known = set(miner.entities)
        miner.hold(protocol.ITEMS["flint_and_steel"])
        await miner.settle(0.2)
        miner.place_on((x, ground + 1, z))
        find = lambda: next((e for e in miner.entities.values() if e.kind == protocol.TNT_ENTITY and e.id not in known), None)
        lit = await miner.wait_for(find, "the TNT to be lit")
        near = lambda: next((e for e in miner.explosions if math.dist(e[0], (x + 0.5, ground + 1, z + 0.5)) < 1), None)
        at, power, reached = await miner.wait_for(near, "the explosion", 8)
        expect(power == 4 and reached > 50, f"the explosion had a power of {power} and reached {reached} blocks")
        # On a beach, the hole fills with water.
        await miner.wait_for(lambda: miner.block((x, ground, z)) not in protocol.GROUND_STATES, "the hole")
        await miner.wait_for(lambda: lit.id not in miner.entities, "the TNT to vanish")


def _aim(player: Player, at: tuple[float, float, float]) -> tuple[float, float]:
    """The yaw and pitch that look from the player's eyes at a point."""
    assert player.position is not None
    x, y, z = (to - from_ for to, from_ in zip(at, player.position))
    y -= 1.62
    return math.degrees(math.atan2(-x, z)), -math.degrees(math.atan2(y, math.hypot(x, z)))


async def _shoot(archer: Player, yaw: float, pitch: float) -> None:
    """Shoots an arrow from a fully drawn bow."""
    archer.use(yaw, pitch)
    await archer.settle(1.2)
    archer.release()


@scenario
async def archery(target: Target) -> None:
    """Arrows fly as fast as they should, stick in the ground, and hurt a cow."""
    async with target.player("archer") as archer:
        x, ground, z = await _workshop(archer)
        archer.set_creative(37, protocol.ITEMS["arrow"], 5)
        archer.hold(protocol.ITEMS["bow"])
        await archer.settle(0.3)
        await _shoot(archer, 0, 80)
        find = lambda: next((e for e in archer.entities.values() if e.kind == protocol.ARROW_ENTITY and e.data == archer.entity_id), None)
        arrow = await archer.wait_for(find, "the arrow")
        speed = math.hypot(*arrow.velocity)
        expect(2.8 < speed < 3.2 and arrow.velocity[1] < -2.7, f"the arrow left at {arrow.velocity}")
        await _come_to_rest(archer, arrow)
        expect(ground < arrow.position[1] < ground + 1.2, f"the arrow stopped at {arrow.position}")

        # Between walls the cow cannot walk away under a tree.
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            await _put(archer, "stone", await _put(archer, "stone", (x + dx, ground, z + dz)))
        archer.select(0)
        known = set(archer.entities)
        archer.hold(protocol.ITEMS["cow_spawn_egg"])
        archer.place_on((x, ground, z))
        find = lambda: next((e for e in archer.entities.values() if e.kind == protocol.COW_ENTITY and e.id not in known), None)
        cow = await archer.wait_for(find, "the cow to appear")
        archer.hold(protocol.ITEMS["bow"])
        is_hit = lambda: (cow.id, "arrow", archer.entity_id) in archer.hits
        for _ in range(8):
            if is_hit():
                break
            await _shoot(archer, *_aim(archer, (cow.position[0], cow.position[1] + 0.7, cow.position[2])))
            await archer.settle(0.5)
        expect(is_hit(), f"no arrow hit the cow, only {archer.hits}")


@scenario
async def skittish_enderman(target: Target) -> None:
    """An enderman teleports away before an arrow hits it."""
    async with target.operator() as archer:
        await archer.wait_for(lambda: archer.difficulty is not None, "the difficulty")
        before = archer.difficulty or 0
        x, ground, z = await _workshop(archer)
        archer.command("difficulty easy")
        await archer.wait_for(lambda: archer.difficulty == 1, "monsters to be allowed")
        archer.set_creative(37, protocol.ITEMS["arrow"], 5)
        known = set(archer.entities)
        archer.hold(protocol.ITEMS["enderman_spawn_egg"])
        archer.place_on((x, ground, z))
        find = lambda: next((e for e in archer.entities.values() if e.kind == protocol.ENDERMAN_ENTITY and e.id not in known), None)
        enderman = await archer.wait_for(find, "the enderman")
        archer.hold(protocol.ITEMS["bow"])
        left = lambda: (enderman.id, 46) in archer.events
        for _ in range(8):
            if left() or enderman.id not in archer.entities:
                break
            ex, ey, ez = enderman.position
            await archer.walk_to(ex, ey + 6, ez)
            await archer.settle(0.2)
            await _shoot(archer, *_aim(archer, (ex, ey + 1.5, ez)))
            await archer.settle(0.5)
        expect(left(), "the enderman stayed where it was")
        expect((enderman.id, "arrow", archer.entity_id) not in archer.hits, "the arrow hit the enderman")
        archer.command(f"difficulty {('peaceful', 'easy', 'normal', 'hard')[before]}")
        await archer.settle(0.3)


@scenario
async def boat_ride(target: Target) -> None:
    """A player rows a boat for others to see, gets off and breaks it."""
    async with target.player("rower") as rower, target.player("onlooker") as onlooker:
        x, ground, z = await _workshop(rower)
        await _fly_to(onlooker, x + 8.5, ground + 5, z + 0.5)
        known = set(rower.entities)
        rower.hold(protocol.ITEMS["oak_boat"])
        await rower.settle(0.3)
        rower.use(0, 85)
        find = lambda: next((e for e in rower.entities.values() if e.kind == protocol.BOAT_ENTITY and e.id not in known), None)
        boat = await rower.wait_for(find, "the boat")
        rower.use_on_entity(boat.id)
        await rower.wait_for(lambda: rower.riders.get(boat.id) == [rower.entity_id], "a seat")
        await onlooker.wait_for(lambda: onlooker.riders.get(boat.id) == [rower.entity_id], "the other player to sit")
        await rower.settle(0.3)
        bx, by, bz = boat.position
        for part in range(1, 6):
            rower.steer(bx, by + part * 0.2, bz, 90.0)
            await rower.settle(0.05)
        seen = lambda: onlooker.entities[boat.id].position
        await onlooker.wait_for(lambda: abs(seen()[1] - by - 1) < 0.01, "the boat to rise")
        moves = rower.teleports
        rower.sneak(True)
        await rower.wait_for(lambda: rower.riders.get(boat.id) == [] and rower.teleports > moves, "to get off")
        rower.sneak(False)
        await onlooker.wait_for(lambda: onlooker.riders.get(boat.id) == [], "the seat to be empty")
        await rower.wait_for(lambda: seen()[1] < by + 0.05, "the boat to fall")
        rower.attack(boat.id)
        await rower.wait_for(lambda: boat.id not in rower.entities, "the boat to break")


@scenario
async def minecart_ride(target: Target) -> None:
    """Power sends a minecart with its rider to the end of the rails and a little further."""
    async with target.player("driver") as driver, target.player("onlooker") as onlooker:
        await _workshop(driver)
        x, ground, z = await _clearing(driver, lambda spot: _open_side(driver, spot, 8, 0) is not None)
        dx, dz = _open_side(driver, (x, ground, z), 8, 0) or (0, 0)
        await _fly_to(driver, x + 0.5 + 2 * dx, ground + 3, z + 0.5 + 2 * dz)
        await _fly_to(onlooker, x + 0.5 + 3 * dx, ground + 7, z + 0.5 + 3 * dz)
        driver.look(math.degrees(math.atan2(-dx, dz)), 90)
        line = ["stone", "powered_rail", "rail", "rail", "rail"]
        for nth, block in enumerate(line):
            driver.hold(protocol.ITEMS[block])
            driver.place_on((x + nth * dx, ground, z + nth * dz))
        await driver.settle(0.3)
        known = set(driver.entities)
        driver.hold(protocol.ITEMS["minecart"])
        driver.place_on((x + dx, ground + 1, z + dz))
        find = lambda: next((e for e in driver.entities.values() if e.kind == protocol.CART_ENTITY and e.id not in known), None)
        cart = await driver.wait_for(find, "the minecart")
        expect(math.dist(cart.first, (x + 0.5 + dx, ground + 1.0625, z + 0.5 + dz)) < 0.001, f"it is at {cart.first}")
        driver.use_on_entity(cart.id)
        await onlooker.wait_for(lambda: onlooker.riders.get(cart.id) == [driver.entity_id], "the driver to sit")
        await driver.settle(0.3)
        driver.hold(protocol.ITEMS["redstone_block"])
        driver.place_on((x + dx + dz, ground, z + dz + dx))

        def way() -> float:
            px, _, pz = onlooker.entities[cart.id].position
            return abs(px - cart.first[0]) + abs(pz - cart.first[2])

        await onlooker.wait_for(lambda: way() > 3, "the minecart to leave")
        await onlooker.settle(3)
        expect(4.17 < way() < 4.19, f"the minecart came {way()} blocks far")
        moves = driver.teleports
        driver.sneak(True)
        await driver.wait_for(lambda: driver.riders.get(cart.id) == [] and driver.teleports > moves, "to get off")
        driver.sneak(False)
        driver.attack(cart.id)
        await driver.wait_for(lambda: cart.id not in driver.entities, "the minecart to break")


@scenario
async def ender_pearl(target: Target) -> None:
    """A pearl takes its thrower to where it lands."""
    async with target.player("wanderer") as wanderer:
        spot = await _workshop(wanderer, lambda spot: _open_side(wanderer, spot, 5) is not None)
        dx, dz = _open_side(wanderer, spot, 5) or (0, 0)
        wanderer.hold(protocol.ITEMS["ender_pearl"])
        await wanderer.settle(0.3)
        before, moves = wanderer.position, wanderer.teleports
        assert before is not None
        wanderer.use(math.degrees(math.atan2(-dx, dz)), 60)
        find = lambda: next((e for e in wanderer.entities.values() if e.kind == protocol.PEARL_ENTITY and e.data == wanderer.entity_id), None)
        pearl = await wanderer.wait_for(find, "the pearl")
        expect(1.3 < math.hypot(*pearl.velocity) < 1.7, f"the pearl left at {pearl.velocity}")
        await wanderer.wait_for(lambda: wanderer.teleports > moves, "the pearl to land")
        assert wanderer.position is not None
        way = dx * (wanderer.position[0] - before[0]) + dz * (wanderer.position[2] - before[2])
        expect(1 < way < 5 and wanderer.position[1] < before[1], f"the pearl led from {before} to {wanderer.position}")


@scenario
async def stays_connected(target: Target) -> None:
    """An idle player is kept alive for longer than a server's time-out."""
    async with target.player("idle") as player:
        await player.settle(35)
        expect(player.received["play/keep_alive"] >= 2, f"{player.received['play/keep_alive']} keep-alives in 35 s")


async def _face_off(attacker: Player, victim: Player) -> None:
    """Puts one player a block and a half in front of the other, on open ground."""
    await attacker.settle(1)
    x, ground, z = await _clearing(attacker)
    if attacker.game_mode == 1:
        # The way there may lead over a hill.
        await asyncio.gather(
            _fly_to(attacker, x + 0.5, ground + 1.5, z - 0.5), _fly_to(victim, x + 0.5, ground + 1.5, z + 1)
        )
    await asyncio.gather(
        attacker.walk_to(x + 0.5, ground + 1, z - 0.5, lands=True), victim.walk_to(x + 0.5, ground + 1, z + 1, lands=True)
    )
    # This client reads chunks slowly, and what happens in a fight waits behind them.
    seen = -1
    while seen != (seen := len(attacker.chunks) + len(victim.chunks)):
        await victim.settle(1)


@scenario
async def operator_shield(target: Target) -> None:
    """A shield stops a punch from the front, but not one from behind."""
    async with target.operator() as fighter, target.player("guard") as guard:
        assert fighter.entity_id is not None and guard.entity_id is not None
        await _face_off(fighter, guard)
        guard.hold(protocol.ITEMS["shield"])
        await guard.settle(0.3)
        fighter.command(f"gamemode survival {guard.name}")
        await guard.wait_for(lambda: guard.game_mode == 0, "survival mode")
        guard.use(180, 0)
        await guard.settle(0.5)
        fighter.attack(guard.entity_id)
        await guard.settle(0.7)
        # Something else may be drowning in a pond nearby.
        hits = [hit for hit in guard.hits if hit[0] == guard.entity_id]
        expect(not hits, f"the shield let {hits} through")
        guard.look(0, 0)
        await guard.settle(0.2)
        fighter.attack(guard.entity_id)
        hit = (guard.entity_id, "player_attack", fighter.entity_id)
        await guard.wait_for(lambda: hit in guard.hits, "the punch in the back")


@survival_scenario
async def fist_fight(target: Target) -> None:
    """A punch costs half a heart and pushes its victim; one right after it does nothing."""
    async with target.player("fighter") as fighter, target.player("victim") as victim:
        await _face_off(fighter, victim)
        assert fighter.entity_id is not None and victim.entity_id is not None
        await victim.wait_for(lambda: victim.vitals, "the first health")
        expect(victim.vitals[-1][:2] == (20, 20), f"players start with {victim.vitals[-1]}")
        victim.vitals.clear()
        fighter.attack(victim.entity_id)
        await victim.wait_for(lambda: victim.vitals, "the damage")
        expect(victim.vitals[0][0] == 19, f"a punch left {victim.vitals[0][0]} health")
        await victim.wait_for(lambda: victim.pushes, "the push")
        x, y, z = victim.pushes[0]
        expect(abs(x) < 0.001 and abs(y - 0.3608) < 0.001 and abs(z - 0.4) < 0.001, f"the push is {victim.pushes[0]}")
        hit = (victim.entity_id, "player_attack", fighter.entity_id)
        for player in (fighter, victim):
            await player.wait_for(lambda: hit in player.hits, f"the hit; saw {player.hits}")
        await victim.settle(0.1)
        fighter.attack(victim.entity_id)
        await victim.settle(0.3)
        expect(victim.hits.count(hit) == 1, f"the hasty second punch counted: {victim.hits}")
        await victim.wait_for(lambda: victim.vitals[-1][0] == 20, "a full stomach to heal the wound")
        print(f"  health, food and saturation went {victim.vitals}")


@survival_scenario
async def dig_by_hand(target: Target) -> None:
    """Breaking the ground takes a moment, and gives a block of dirt."""
    async with target.operator() as player:
        x, y, z = _building_site(player)
        ground = (x, y, z)
        # Grass takes 0.9 seconds.
        player.dig(ground)
        await player.settle(0.2)
        expect(player.block(ground) not in protocol.AIR_STATES, "the ground broke at once")
        await player.settle(1.0)
        player.dig(ground, action=3)
        await player.wait_for(lambda: player.block(ground) in protocol.AIR_STATES, "the ground to break")
        dirt = (1, protocol.ITEMS["dirt"])
        await player.wait_for(lambda: any(e.stack == dirt for e in player.entities.values()), "the dirt to drop")
        # The next player may spawn right here, and could not walk out of a hole.
        player.command(f"setblock {x} {y} {z} grass_block")
        await player.wait_for(lambda: player.block(ground) not in protocol.AIR_STATES, "the hole to be filled")


@survival_scenario
async def death_and_return(target: Target) -> None:
    """A long fall kills, everyone reads why, and the player comes back whole."""
    async with target.player("watcher") as watcher, target.player("jumper") as jumper:
        await _face_off(watcher, jumper)
        find = lambda: next((e for e in watcher.entities.values() if e.uuid == jumper.uuid), None)
        await watcher.wait_for(find, "the other player to appear")
        assert jumper.position is not None
        x, y, z = jumper.position
        await jumper.walk_to(x, y + 9, z)
        await jumper.walk_to(x, y, z, lands=True)
        await jumper.wait_for(lambda: jumper.vitals[-1][0] == 14, f"a nine block fall to cost six health; got {jumper.vitals}")
        await jumper.walk_to(x, y + 30, z, step=0.9)
        await jumper.walk_to(x, y, z, step=0.9, lands=True)
        await jumper.wait_for(lambda: jumper.deaths, "the death screen")
        expect(jumper.vitals[-1][0] == 0, f"died with {jumper.vitals[-1]}")
        expect(jumper.name in jumper.deaths[0], f"the death screen says {jumper.deaths}")
        print(f"  the death screen says {jumper.deaths[0]!r}")
        await watcher.wait_for(lambda: any(line.text == jumper.deaths[0] for line in watcher.chat), "the news of the death")
        await watcher.wait_for(lambda: find() is None, "the body to vanish")
        await jumper.respawn()
        await jumper.wait_for(lambda: jumper.vitals[-1][:2] == (20, 20), "full health")
        await watcher.wait_for(find, "the player to come back")


#: Kinds of damage and their messages, which take a victim and maybe a killer.
#: Clients show a template as it is, `%2$s` and all, when it wants more names than it got.
DEATHS = (
    ("generic", "death.attack.generic {victim}"),
    ("arrow", "death.attack.arrow {victim} {killer}"),
    ("player_explosion", "death.attack.explosion.player {victim} {killer}"),
)


@survival_scenario
async def death_messages(target: Target) -> None:
    """Whatever kills, the death screen and the chat name everybody whom the message is about."""
    async with target.operator() as chief, target.player("victim") as victim:
        await victim.settle(1)

        async def dies(message: str) -> None:
            count = len(victim.deaths)
            await victim.wait_for(lambda: len(victim.deaths) > count, f"the death screen with {message!r}")
            expect(victim.deaths[-1] == message, f"the death screen says {victim.deaths[-1]!r}, not {message!r}")
            await chief.wait_for(lambda: any(line.text == message for line in chief.chat), f"{message!r} in the chat")
            await victim.respawn()
            await victim.wait_for(lambda: victim.vitals[-1][0] == 20, "full health")
            # Nothing hurts players in the three seconds after they appear.
            await victim.settle(3.5)

        chief.command("gamemode creative")
        await chief.wait_for(lambda: chief.game_mode == 1, "creative mode")
        await victim.settle(3)
        for kind, message in DEATHS:
            by = " by @s" if "{killer}" in message else ""
            chief.command(f"damage {victim.name} 1000 {kind}{by}")
            await dies(message.format(victim=victim.name, killer=chief.name))

        # Creepers are gone by the time that their explosion kills.
        chief.command("gamerule mob_griefing false")
        try:
            chief.command(f"damage {victim.name} 16 generic")
            await victim.wait_for(lambda: victim.vitals[-1][0] <= 4, "little health")
            chief.command(f"execute at {victim.name} run summon creeper ~ ~ ~1")
            await dies(f"death.attack.explosion.player {victim.name} entity.minecraft.creeper")
        finally:
            chief.command("gamerule mob_griefing true")
            await chief.settle(0.3)


#: Runs beside the others, since it mostly waits.
BACKGROUND = {"stays_connected"}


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


async def _wait_for_slots(player: Player, wanted: dict[int, Stack], timeout: float = 10) -> None:
    """Like `_expect_slots`, for what someone else's command does: it can take longer than the answer
    to this player's own request, because the server reads each connection by itself."""
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        try:
            return await _expect_slots(player, wanted)
        except AssertionError:
            if asyncio.get_running_loop().time() > deadline:
                raise
        await player.settle(0.1)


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
async def chest_cart(target: Target) -> None:
    """A minecart with a chest opens at a click, and a hopper under its rail empties it."""
    async with target.player("miner") as player:
        await _clear(player)
        x, ground, z = await _clearing(player)
        await _fly_to(player, x + 1.5, ground + 2, z + 0.5)
        hopper = await _put(player, "hopper", (x, ground, z))
        # Without sneaking, the click would open the hopper.
        player.sneak(True)
        rail = await _put(player, "rail", hopper)
        player.sneak(False)
        known = set(player.entities)
        player.hold(protocol.ITEMS["chest_minecart"])
        player.place_on(rail)
        find = lambda: next((e for e in player.entities.values() if e.kind == protocol.CHEST_CART_ENTITY and e.id not in known), None)
        cart = await player.wait_for(find, "the minecart")

        async def look_inside() -> None:
            player.use_on_entity(cart.id)
            kind = protocol.MENUS["generic_9x3"]
            await player.wait_for(lambda: player.window_kind == kind and player.window in player.windows, "the chest to open")

        player.set_creative(36, protocol.ITEMS["stone"], 3)
        await look_inside()
        player.click(54, 0, QUICK_MOVE)
        await player.wait_for(lambda: not any(player.windows[player.window][:27]), "the chest to empty itself")
        player.close_window()
        await _open(player, hopper, "hopper")
        await player.wait_for(lambda: player.windows[player.window][0] == stack("stone", 3), "three stones to arrive")
        player.close_window()
        await look_inside()
        player.attack(cart.id)
        await player.wait_for(lambda: player.window_kind is None, "the window to close with the cart")
        await player.wait_for(lambda: cart.id not in player.entities, "the minecart to break")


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
async def dispenser_shot(target: Target) -> None:
    """A dispenser shoots an arrow straight up."""
    async with target.player("engineer") as player:
        await _clear(player)
        x, ground, z = await _clearing(player)
        await _fly_to(player, x + 3.5, ground + 5, z + 1.5)
        await _fly_to(player, x + 1.5, ground + 5, z + 1.5)
        player.look(0, 90)
        player.sneak(True)
        await player.settle(0.1)
        dispenser = await _put(player, "dispenser", (x, ground, z))
        lever = await _put(player, "lever", (x - 1, ground, z))
        player.sneak(False)
        player.set_creative(36, protocol.ITEMS["arrow"], 2)
        await _open(player, dispenser, "generic_3x3")
        player.click(36, 0, QUICK_MOVE)
        known = set(player.entities)
        player.place_on(lever)
        find = lambda: next((e for e in player.entities.values() if e.kind == protocol.ARROW_ENTITY and e.id not in known), None)
        arrow = await player.wait_for(find, "the arrow")
        expect(0.8 < arrow.velocity[1] < 1.4, f"the arrow left at {arrow.velocity}")
        left = lambda: player.windows[player.window][0] == stack("arrow")
        await player.wait_for(left, "one arrow to stay in the dispenser")
        player.close_window()


@scenario
async def limited_crafting(target: Target) -> None:
    """With the rule on, the grid makes only what the player's recipe book has."""
    item = protocol.ITEMS
    async with target.operator() as chief, target.player("crafter") as player:
        await _clear(player)
        shown = lambda slot: player.windows[0][slot]
        chief.command("gamerule limited_crafting true")
        try:
            await player.wait_for(lambda: player.has_limited_crafting, "word of the rule")
            # Having a stone pickaxe unlocks torches, not having what they are made of.
            player.set_creative(1, item["coal"], 2)
            player.set_creative(3, item["stick"], 2)
            await player.settle(0.5)
            expect(shown(0) is None, f"the grid makes {shown(0)}")
            chief.command(f"recipe give {player.name} torch")
            await player.wait_for(lambda: player.recipe_for(item["torch"]), "the recipe for torches")
            player.set_creative(3, item["stick"], 1)
            await player.wait_for(lambda: shown(0) == stack("torch", 4), "torches")
            chief.command(f"recipe take {player.name} torch")
            await player.wait_for(lambda: player.recipe_for(item["torch"]) is None, "the recipe to go")
            player.set_creative(3, item["stick"], 2)
            await player.wait_for(lambda: shown(0) is None, "the torches to go")
        finally:
            chief.command("gamerule limited_crafting false")
            await player.wait_for(lambda: not player.has_limited_crafting, "word that the rule is off")
        player.set_creative(3, item["stick"], 1)
        await player.wait_for(lambda: shown(0) == stack("torch", 4), "torches without the recipe")
        player.set_creative(1, 0, 0)
        player.set_creative(3, 0, 0)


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
async def shaped_entities(target: Target) -> None:
    """Items can say what the entity is like that they put in the world."""
    async with target.operator() as chief, target.player("shaper") as player:
        await _clear(player)
        x, ground, z = await _clearing(player)
        await _fly_to(player, x + 0.5, ground + 2, z - 1.5)
        player.look(0, 0)
        player.select(0)

        async def use(item: str, name: str, kind: int) -> Entity:
            # The server does not repeat what this player set, so forget the item before this one.
            player.windows[0][36] = None
            chief.command(f"give {player.name} {item}")
            await player.wait_for(lambda: (held := player.windows[0][36]) and held.item == protocol.ITEMS[name], item)
            player.touch((x, ground, z), 1, 0.5, 1.0, 0.5)
            near = lambda e: e.kind == kind and math.dist(e.position, (x + 0.5, ground + 1, z + 0.5)) < 1
            made = await player.wait_for(lambda: next(filter(near, player.entities.values()), None), f"what {item} makes")
            player.set_creative(36, 0, 0)
            return made

        stand = await use('armor_stand[entity_data={id:"armor_stand",Small:1b,ShowArms:1b}]', "armor_stand", protocol.STAND_ENTITY)
        await player.wait_for(lambda: stand.looks.get(15) == 5, "a small stand with arms")
        player.attack(stand.id)
        await player.wait_for(lambda: stand.id not in player.entities, "the stand to break")
        red = {"text": "Guard", "color": "red"}
        guard = await use('armor_stand[custom_name={text:"Guard",color:"red"}]', "armor_stand", protocol.STAND_ENTITY)
        await player.wait_for(lambda: guard.looks.get(2) == red, "a red name")
        player.attack(guard.id)
        await player.wait_for(lambda: guard.id not in player.entities, "the named stand to break")
        # The egg of a cow, but what it says goes.
        sheep = await use('cow_spawn_egg[entity_data={id:"sheep",NoAI:1b}]', "cow_spawn_egg", protocol.SHEEP_ENTITY)
        chief.command(f"tp @e[type=sheep,x={x},y={ground},z={z},distance=..4] ~ -200 ~")
        await player.wait_for(lambda: sheep.id not in player.entities, "the sheep to go")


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
