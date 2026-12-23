"""A headless player: connects, answers what a real client must, and remembers
what it was shown so that scenarios can assert on it."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
import zlib
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import Any, Callable, TypeVar

from . import protocol
from .chunk import HEIGHTS, Chunk, read_chunk
from .commands import Commands
from .recipes import BookEntry, read_display, read_entry
from .wire import Reader, WireError, Writer, plain_text

T = TypeVar("T")
Position = tuple[int, int, int]

MAX_FRAME = 2097151  # What fits the three length bytes a client accepts.
MAX_PACKET = 8388608
TICK = 0.05
MOST_TICKS_WITHOUT_MOVE = 20


class Disconnected(Exception):
    """The server ended the connection."""


class Refused(Disconnected):
    """The server ended the connection and told the player why."""


class ScenarioTimeout(Exception):
    """The server did not do something in time."""


class _PatientReader(asyncio.StreamReader):
    """Hands out what arrived before the server hung up. The usual reader forgets it when the
    connection is reset, and with it the packet that says why a player was sent away."""

    def set_exception(self, exc: Exception) -> None:
        if isinstance(exc, ConnectionError):
            self.feed_eof()
        else:
            super().set_exception(exc)


class Connection:
    """Frames, compression and protocol state for one socket."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._reader = reader
        self._writer = writer
        self.state = "handshake"
        self.compression: int | None = None

    @classmethod
    async def open(cls, host: str, port: int) -> Connection:
        loop = asyncio.get_running_loop()
        reader = _PatientReader(loop=loop)
        streams = asyncio.StreamReaderProtocol(reader, loop=loop)
        transport, _ = await asyncio.wait_for(loop.create_connection(lambda: streams, host, port), 10)
        return cls(reader, asyncio.StreamWriter(transport, streams, reader, loop))

    def send(self, name: str, body: Writer | None = None) -> None:
        packet = Writer().varint(protocol.serverbound(self.state, name)).raw(body.bytes() if body else b"").bytes()
        if self.compression is not None:
            if len(packet) >= self.compression:
                packet = Writer().varint(len(packet)).raw(zlib.compress(packet)).bytes()
            else:
                packet = b"\0" + packet
        self.send_raw(Writer().varint(len(packet)).raw(packet).bytes())

    def send_raw(self, data: bytes) -> None:
        self._writer.write(data)

    async def _frame_length(self) -> int:
        length = 0
        for index in range(3):
            byte = (await self._reader.readexactly(1))[0]
            length |= (byte & 0x7F) << (7 * index)
            if not byte & 0x80:
                return length
        raise WireError("frame length takes more than 3 bytes")

    async def receive(self) -> tuple[str, Reader]:
        try:
            data = await self._reader.readexactly(await self._frame_length())
        except (asyncio.IncompleteReadError, ConnectionError) as error:
            raise Disconnected("the server closed the connection") from error
        reader = Reader(data)
        if self.compression is not None:
            size = reader.varint()
            packed = reader.raw(reader.remaining)
            if size:
                # Like the real client, accept packets below the threshold.
                if not 0 < size <= MAX_PACKET:
                    raise WireError(f"compressed packet declares {size} bytes")
                unzip = zlib.decompressobj()
                packed = unzip.decompress(packed, size + 1)
                if len(packed) != size or not unzip.eof:
                    raise WireError(f"packet does not unpack to the {size} bytes it declares")
            reader = Reader(packed)
        number = reader.varint()
        name = protocol.clientbound(self.state, number)
        if name is None:
            raise WireError(f"no clientbound {self.state} packet has id {number:#x}")
        return name, reader

    async def closed_by_server(self, timeout: float) -> bool:
        """Whether the server hangs up, whatever it sends before that."""
        try:
            await asyncio.wait_for(self._reader.read(), timeout)
        except ConnectionError:
            pass
        except asyncio.TimeoutError:
            return False
        return True

    async def close(self) -> None:
        self._writer.close()
        try:
            await self._writer.wait_closed()
        except ConnectionError:
            pass


def intention(host: str, port: int, next_state: int, version: int = protocol.PROTOCOL_VERSION) -> Writer:
    return Writer().varint(version).string(host).u16(port).varint(next_state)


def _position(position: tuple[float, float, float]) -> Writer:
    x, y, z = position
    return Writer().f64(x).f64(y).f64(z)


async def status(host: str, port: int) -> tuple[dict[str, Any], int]:
    """What the multiplayer screen does. Returns the status and the echoed ping."""
    connection = await Connection.open(host, port)
    try:
        connection.send("intention", intention(host, port, 1))
        connection.state = "status"
        connection.send("status_request")
        name, reader = await asyncio.wait_for(connection.receive(), 5)
        if name != "status_response":
            raise WireError(f"expected status_response, got {name}")
        answer = json.loads(reader.string())
        reader.finish()
        connection.send("ping_request", Writer().i64(0x1122334455667788))
        name, reader = await asyncio.wait_for(connection.receive(), 5)
        if name != "pong_response":
            raise WireError(f"expected pong_response, got {name}")
        echoed = reader.i64()
        reader.finish()
        return answer, echoed
    finally:
        await connection.close()


async def wait_until_ready(host: str, port: int, seconds: float) -> bool:
    """Wait for a starting server. An open port is not enough, because the
    official server listens before it answers."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            await status(host, port)
            return True
        except (OSError, Disconnected, asyncio.TimeoutError):
            if time.monotonic() > deadline:
                return False
            await asyncio.sleep(0.25)


@dataclass
class Entity:
    id: int
    uuid: uuid.UUID
    kind: int
    position: tuple[float, float, float]
    #: Where relative moves start from. Teleports leave it alone, so it can
    #: differ from the position.
    base: tuple[float, float, float]
    #: Where it appeared. By the time a scenario looks, it may have moved.
    first: tuple[float, float, float]
    #: What an item entity shows: how many of which item.
    stack: tuple[int, int] | None = None
    #: How it moved when it appeared.
    velocity: tuple[float, float, float] = (0.0, 0.0, 0.0)
    #: What the server says besides. For projectiles that is who shot them, and for frames and paintings
    #: where they look, as the faces of `touch`.
    data: int = 0
    #: How frames, paintings and armor stands look, by the numbers of the fields.
    looks: dict[int, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Stack:
    item: int
    count: int = 1
    damage: int = 0
    name: str | None = None
    repair_cost: int = 0
    #: Pairs of an id and a level, also for those that a book holds.
    enchantments: tuple[tuple[int, int], ...] = ()
    #: Pairs of a pattern and a dye, from the bottom of a banner.
    layers: tuple[tuple[int, int], ...] = ()
    #: What is in a bundle, the newest first.
    contents: tuple["Stack", ...] = ()
    #: The number of a map.
    map: int | None = None
    #: What a cartography table is about to do to a map: 0 locks it and 1 enlarges it.
    map_work: int | None = None
    #: What is written in a book, by pages.
    pages: tuple[str, ...] = ()
    #: The title and the author of a signed book.
    signed: tuple[str, str] | None = None


@dataclass
class Map:
    """What the client shows of a map."""

    scale: int = 0
    locked: bool = False
    #: By rows from the north, 128 to a row.
    colors: bytearray = field(default_factory=lambda: bytearray(128 * 128))
    #: The kind of each marker, and its place in half pixels from the middle.
    marks: list[tuple[int, int, int]] = field(default_factory=list)


@dataclass(frozen=True)
class ChatLine:
    kind: str  # "player", "disguised" or "system"
    sender: str
    text: str


class Player:
    """One client. Use `async with Player(host, port, name) as player`."""

    def __init__(self, host: str, port: int, name: str, *, known_packs: bool = True, version: int = protocol.PROTOCOL_VERSION) -> None:
        self.host, self.port, self.name = host, port, name
        self._claim_packs = known_packs
        self._version = version
        self.connection: Connection
        self.uuid: uuid.UUID | None = None
        self.received: Counter[str] = Counter()
        self.registries: dict[str, list[tuple[str, Any]]] = {}
        self.tags: dict[str, dict[str, list[int]]] = {}
        self.entity_id: int | None = None
        self.dimension: str | None = None
        self.game_mode: int | None = None
        self.view_distance = 0
        self.position: tuple[float, float, float] | None = None
        self.rotation = (0.0, 0.0)
        self.teleports = 0
        #: Each pickup of an item: the item's entity, who took it, how many.
        self.pickups: list[tuple[int, int, int]] = []
        self.chunks: dict[tuple[int, int], Chunk] = {}
        self.chunk_center: tuple[int, int] | None = None
        self.chunk_batches = 0
        self.entities: dict[int, Entity] = {}
        self.tab_list: dict[uuid.UUID, str] = {}
        self.chat: list[ChatLine] = []
        self.scores: dict[tuple[str, str], int] = {}  # By holder and objective.
        self.displays: dict[int, str] = {}  # The objective in each display slot.
        self.teams: dict[str, set[str]] = {}
        self.commands: Commands | None = None
        self.block_changes: list[tuple[Position, int]] = []
        self.acknowledged = -1
        self.windows: dict[int, list[Stack | None]] = {}
        self.window = 0
        self.window_kind: int | None = None
        self.window_states: dict[int, int] = {}
        #: What a furnace or brewing stand shows of its progress, by index.
        self.numbers: dict[int, int] = {}
        self.carried: Stack | None = None
        #: Whether the server said that the grid makes only what the recipe book has.
        self.has_limited_crafting = False
        #: The recipe book, by the numbers that the server gives its entries.
        self.recipes: dict[int, BookEntry] = {}
        #: Whether the book of each kind of window is open, and whether it filters.
        self.book_settings: list[tuple[bool, bool]] = []
        #: The item that the recipe shown in the grid would make.
        self.ghost: int | None = None
        self.maps: dict[int, Map] = {}
        #: The last sign that the server opened for writing, and whether that was its front.
        self.editor: tuple[Position, bool] | None = None
        #: How often the server had this player open the book in their hand.
        self.books_opened = 0
        #: What others hold and wear, by entity and then by equipment slot.
        self.equipment: dict[int, dict[int, Stack | None]] = {}
        self._sequence = 0
        self._threshold = 0  # What a real client uses if the server names none.
        self._route: list[tuple[float, float, float]] = []
        self._lands = False
        self._on_ground = False
        self._ticks_since_move = 0
        #: What the server said about the player's own body: health, food and saturation.
        self.vitals: list[tuple[float, int, float]] = []
        #: Each hit that the client saw: the victim, the kind of damage and who dealt it.
        self.hits: list[tuple[int, str, int | None]] = []
        #: Each swing, critical hit and the like: whose, and what.
        self.gestures: list[tuple[int, int]] = []
        # The entities that something happened to, and Minecraft's numbers for what.
        self.events: list[tuple[int, int]] = []
        self.difficulty: int | None = None
        #: Who rides each entity, the one who steers first.
        self.riders: dict[int, list[int]] = {}
        #: What changes the player's own attributes now, by the name of the change.
        self.modifiers: dict[str, float] = {}
        #: Each push of the player's own body.
        self.pushes: list[tuple[float, float, float]] = []
        #: The numbers of the sounds that this client heard, from the registry.
        self.sounds: list[int] = []
        #: Each explosion: where, its power and how many blocks it reached.
        self.explosions: list[tuple[tuple[float, float, float], float, int]] = []
        #: The messages on the player's own death screens.
        #: What game event packets were about, by number: 0 for a lost respawn point, 4 for the credits.
        self.game_events: list[int] = []
        #: How far rain and thunder have come up, from 0 to 1.
        self.rain = 0.0
        self.thunder = 0.0
        self.deaths: list[str] = []
        self.levels = 0
        #: Our own status effects: the amplifier and the ticks that each had left when we heard of it.
        self.effects: dict[int, tuple[int, int]] = {}
        self._changed = asyncio.Condition()
        self._failure: BaseException | None = None
        self._tasks: list[asyncio.Task[None]] = []

    async def __aenter__(self) -> Player:
        try:
            await self.join()
        except BaseException:
            await self.leave()
            raise
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.leave()

    # Connecting

    async def join(self, timeout: float = 30) -> None:
        """Log in and wait until a real client would hide its loading screen."""
        self.connection = await Connection.open(self.host, self.port)
        self.connection.send("intention", intention(self.host, self.port, 2, self._version))
        self.connection.state = "login"
        # The server ignores this id when it does not verify accounts.
        self.connection.send("hello", Writer().string(self.name).uuid(uuid.uuid4()))
        self._tasks.append(asyncio.create_task(self._read()))
        await self.wait_for(lambda: self.position is not None, "a spawn position", timeout)
        await self.wait_for(lambda: self._own_chunk() is not None, "the chunk at the spawn position", timeout)
        self.connection.send("player_loaded")
        self._tasks.append(asyncio.create_task(self._tick()))

    async def leave(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        if hasattr(self, "connection"):
            await self.connection.close()

    def _own_chunk(self) -> Chunk | None:
        assert self.position is not None
        return self.chunks.get((int(self.position[0] // 16), int(self.position[2] // 16)))

    async def _tick(self) -> None:
        """Real clients send at most one move, then the end of their tick.
        The official server disconnects a client that moves twice in a tick.
        They repeat where they are every second. The official server needs that: it looks for entities
        to show only when somebody moves, and leaves out those whose chunk is still on its way."""
        while True:
            await asyncio.sleep(TICK)
            self._ticks_since_move += 1
            if self._route:
                self.position = self._route.pop(0)
                self._on_ground = self._lands and not self._route
                self._send_position()
            elif self._ticks_since_move >= MOST_TICKS_WITHOUT_MOVE and self._own_chunk() is not None:
                self._send_position()
            self.connection.send("client_tick_end")
            async with self._changed:
                self._changed.notify_all()

    def _send_position(self) -> None:
        assert self.position is not None
        self._ticks_since_move = 0
        self.connection.send("move_player_pos", _position(self.position).u8(self._on_ground))

    async def _read(self) -> None:
        try:
            while True:
                name, reader = await self.connection.receive()
                handler = getattr(self, f"_{self.connection.state}_{name}", None)
                state = self.connection.state
                if handler is not None:
                    try:
                        handler(reader)
                        reader.finish()
                    except WireError as error:
                        raise WireError(f"{state} packet {name}: {error}") from error
                async with self._changed:
                    self.received[f"{state}/{name}"] += 1
                    self._changed.notify_all()
                # Nothing above waits while packets are already buffered. Without this, decoding a
                # view of chunks holds up every other player for seconds and fails their timeouts.
                await asyncio.sleep(0)
        except asyncio.CancelledError:
            raise
        except BaseException as error:  # Handed to whoever waits next.
            async with self._changed:
                self._failure = error
                self._changed.notify_all()

    def check(self) -> None:
        """Raise if the connection has failed since the last look."""
        if self._failure is not None:
            raise self._failure

    async def wait_for(self, ready: Callable[[], T], what: str, timeout: float = 10) -> T:
        """Wait until `ready` returns something true, and return it."""

        async def wait() -> T:
            async with self._changed:
                while not (value := ready()):
                    self.check()
                    await self._changed.wait()
                return value

        try:
            return await asyncio.wait_for(wait(), timeout)
        except asyncio.TimeoutError:
            raise ScenarioTimeout(f"{self.name} waited {timeout:g} s for {what}") from None

    async def settle(self, seconds: float) -> None:
        """Let the server react, failing if it drops the connection."""
        await asyncio.sleep(seconds)
        self.check()

    # Requests that servers and proxies wait on

    def _no_cookie(self, r: Reader) -> None:
        self.connection.send("cookie_response", Writer().string(r.string()).boolean(False))

    _login_cookie_request = _configuration_cookie_request = _play_cookie_request = _no_cookie

    def _pong(self, r: Reader) -> None:
        self.connection.send("pong", Writer().raw(r.raw(4)))

    _configuration_ping = _play_ping = _pong

    # Login

    def _login_login_disconnect(self, r: Reader) -> None:
        raise Refused(plain_text(json.loads(r.string(262144))))

    def _login_key(self, _: Reader) -> None:
        raise Disconnected("the server wants encryption; run it with online mode off")

    def _login_custom_query(self, r: Reader) -> None:
        transaction = r.varint()
        r.string()
        r.raw(r.remaining)
        self.connection.send("custom_query_answer", Writer().varint(transaction).boolean(False))

    def _login_setup_compression(self, r: Reader) -> None:
        self._threshold = r.varint()

    def _login_login_finished(self, r: Reader) -> None:
        self.uuid = r.uuid()
        name = r.string(16)
        if name != self.name:
            raise WireError(f"logged in as {name}, not {self.name}")
        r.many(lambda: (r.string(64), r.string(), r.optional(lambda: r.string(1024))), 16)
        r.uuid()  # The server's session.
        options = r.u8()
        self.connection.send("login_acknowledged")
        # Compression starts here, after the acknowledgement, not when
        # setup_compression names the threshold.
        if options & 2:
            self.connection.compression = self._threshold
        self.connection.state = "configuration"
        self.connection.send("custom_payload", Writer().string("minecraft:brand").string("vanilla"))
        self.connection.send(
            "client_information",
            Writer().string("en_us").u8(8).varint(0).boolean(True).u8(0x7F).varint(1).boolean(False).boolean(True).varint(0),
        )

    # Configuration

    def _configuration_disconnect(self, r: Reader) -> None:
        raise Refused(plain_text(r.nbt()))

    def _configuration_keep_alive(self, r: Reader) -> None:
        self.connection.send("keep_alive", Writer().i64(r.i64()))

    def _configuration_select_known_packs(self, r: Reader) -> None:
        packs = r.many(lambda: (r.string(), r.string(), r.string()), 64)
        if not self._claim_packs:
            packs = []
        answer = Writer().varint(len(packs))
        for part in (part for pack in packs for part in pack):
            answer.string(part)
        self.connection.send("select_known_packs", answer)

    def _configuration_registry_data(self, r: Reader) -> None:
        name = r.string()
        self.registries[name] = r.many(lambda: (r.string(), r.optional(r.nbt)))

    def _configuration_update_tags(self, r: Reader) -> None:
        for _ in range(r.count()):
            registry = r.string()
            self.tags[registry] = {r.string(): r.many(r.varint) for _ in range(r.count())}

    def _configuration_update_enabled_features(self, r: Reader) -> None:
        r.many(r.string)

    def _configuration_finish_configuration(self, _: Reader) -> None:
        self.connection.send("finish_configuration")
        self.connection.state = "play"

    # Play

    def _play_disconnect(self, r: Reader) -> None:
        raise Refused(plain_text(r.nbt()))

    def _play_keep_alive(self, r: Reader) -> None:
        self.connection.send("keep_alive", Writer().i64(r.i64()))

    def _play_login(self, r: Reader) -> None:
        self.entity_id = r.i32()
        r.boolean()  # Hardcore.
        worlds = r.many(r.string)
        r.varint()  # Maximum players.
        self.view_distance = r.varint()
        r.varint()  # Simulation distance.
        r.boolean(), r.boolean(), r.boolean()
        self._read_arrival(r)
        if self.dimension not in worlds:
            raise WireError(f"spawned in {self.dimension}, which is not in the world list")
        r.boolean(), r.boolean()  # Online mode, secure chat.

    def _read_arrival(self, r: Reader) -> None:
        kind = r.varint()  # Index in the dimension type registry.
        if not 0 <= kind < len(self.registries.get("minecraft:dimension_type", [])):
            raise WireError(f"dimension type {kind} is not in the registry")
        self.dimension = r.string()
        self.game_mode = r.varint()
        r.varint()  # Previous game mode, 0 for none.
        r.boolean()  # Flat world.
        r.optional(lambda: (r.string(), r.block_pos()))
        r.varint(), r.varint()  # Portal cooldown, sea level.

    def _play_game_event(self, r: Reader) -> None:
        event, value = r.u8(), r.f32()
        self.game_events.append(event)
        if event == 3:
            self.game_mode = int(value)
        elif event == 7:
            self.rain = value
        elif event == 8:
            self.thunder = value
        elif event == 12:
            self.has_limited_crafting = value == 1.0

    def _play_player_position(self, r: Reader) -> None:
        teleport = r.varint()
        change = r.vec3()
        r.vec3()
        yaw, pitch, relative = r.f32(), r.f32(), r.i32()
        base = self.position or (0.0, 0.0, 0.0)
        x, y, z = (new + old if relative >> bit & 1 else new for bit, (new, old) in enumerate(zip(change, base)))
        self.position = (x, y, z)
        self.rotation = (
            yaw + self.rotation[0] if relative & 8 else yaw,
            pitch + self.rotation[1] if relative & 16 else pitch,
        )
        self.teleports += 1
        answer = Writer().varint(teleport).raw(_position((x, y, z)).bytes()).f32(self.rotation[0]).f32(self.rotation[1])
        self.connection.send("accept_teleportation", answer)

    def _play_set_chunk_cache_center(self, r: Reader) -> None:
        self.chunk_center = (r.varint(), r.varint())

    def _play_set_chunk_cache_radius(self, r: Reader) -> None:
        self.view_distance = r.varint()

    def _play_chunk_batch_start(self, _: Reader) -> None:
        self._batch_seen = 0

    def _play_level_chunk_with_light(self, r: Reader) -> None:
        assert self.dimension is not None
        min_y, sections = HEIGHTS[self.dimension]
        chunk = read_chunk(r, len(self.registries.get("minecraft:worldgen/biome", [])), min_y)
        if len(chunk.sections) != sections:
            raise WireError(f"{len(chunk.sections)} sections, {self.dimension} has {sections}")
        self.chunks[chunk.x, chunk.z] = chunk
        self._batch_seen = getattr(self, "_batch_seen", 0) + 1

    def _play_chunk_batch_finished(self, r: Reader) -> None:
        size = r.varint()
        if size != self._batch_seen:
            raise WireError(f"batch of {self._batch_seen} chunks declared as {size}")
        self.chunk_batches += 1
        self.connection.send("chunk_batch_received", Writer().f32(25.0))

    def _play_forget_level_chunk(self, r: Reader) -> None:
        packed = r.i64()
        x, z = ((part & 0xFFFFFFFF ^ 0x80000000) - 0x80000000 for part in (packed, packed >> 32))
        self.chunks.pop((x, z), None)

    def _record_block(self, pos: Position, state: int) -> None:
        if not 0 <= state < protocol.BLOCK_STATE_COUNT:
            raise WireError(f"block state {state} does not exist")
        self.block_changes.append((pos, state))
        chunk = self.chunks.get((pos[0] >> 4, pos[2] >> 4))
        if chunk is not None:
            chunk.set_block(*pos, state)

    def _play_block_update(self, r: Reader) -> None:
        self._record_block(r.block_pos(), r.varint())

    def _play_block_entity_data(self, r: Reader) -> None:
        pos = r.block_pos()
        r.varint()
        chunk = self.chunks.get((pos[0] >> 4, pos[2] >> 4))
        data = r.nbt()
        if chunk is not None:
            chunk.block_data[pos] = data

    def _play_open_sign_editor(self, r: Reader) -> None:
        self.editor = (r.block_pos(), r.boolean())

    def _play_open_book(self, r: Reader) -> None:
        r.varint()
        self.books_opened += 1

    def _play_section_blocks_update(self, r: Reader) -> None:
        x, y, z = r.section_pos()
        for _ in range(r.count(4096)):
            change = r.varlong()
            local = (x * 16 + (change >> 8 & 15), y * 16 + (change & 15), z * 16 + (change >> 4 & 15))
            self._record_block(local, change >> 12)

    def _play_block_changed_ack(self, r: Reader) -> None:
        self.acknowledged = r.varint()

    def _play_player_info_update(self, r: Reader) -> None:
        actions = r.u8()
        for _ in range(r.count()):
            profile = r.uuid()
            if actions & 1:
                self.tab_list[profile] = r.string(16)
                r.many(lambda: (r.string(64), r.string(), r.optional(lambda: r.string(1024))), 16)
            if actions & 2:
                r.optional(lambda: (r.uuid(), r.i64(), r.byte_array(512), r.byte_array(4096)))
            if actions & 4:
                r.varint()
            if actions & 8:
                r.boolean()
            if actions & 16:
                r.varint()
            if actions & 32:
                r.optional(r.nbt)
            if actions & 64:
                r.varint()
            if actions & 128:
                r.boolean()

    def _play_player_info_remove(self, r: Reader) -> None:
        for profile in r.many(r.uuid):
            self.tab_list.pop(profile, None)

    def _play_add_entity(self, r: Reader) -> None:
        number, profile, kind, position = r.varint(), r.uuid(), r.varint(), r.vec3()
        velocity = r.packed_velocity()
        r.raw(3)  # Pitch, yaw and head yaw.
        entity = Entity(number, profile, kind, position, position, position, None, velocity, r.varint())
        self.entities[entity.id] = entity

    def _play_sound(self, r: Reader) -> None:
        if number := r.varint():
            self.sounds.append(number - 1)
        r.raw(r.remaining)  # Where it is and how loud.

    def _play_set_entity_data(self, r: Reader) -> None:
        entity = self.entities.get(r.varint())
        if entity is not None and entity.kind in (protocol.FRAME_ENTITY, protocol.PAINTING_ENTITY, protocol.STAND_ENTITY):
            # A byte, a number, a fraction, a text, an item, a flag, three angles, a direction and a painting.
            angles = lambda: (r.f32(), r.f32(), r.f32())
            readers = {0: r.u8, 1: r.varint, 3: r.f32, 6: lambda: r.optional(r.nbt), 9: angles, 7: lambda: self._item(r), 8: r.boolean, 12: r.varint, 34: r.varint}
            while (index := r.u8()) != 0xFF:
                entity.looks[index] = readers[r.varint()]()
            return
        if entity is not None and entity.kind in protocol.PETS:
            # Also a time, the particles of its effects, an owner, a pose and the variants of cats and wolves.
            owner = lambda: r.uuid() if r.boolean() else None
            readers = {0: r.u8, 1: r.varint, 2: r.varlong, 3: r.f32, 8: r.boolean, 13: owner, **{kind: r.varint for kind in (20, 21, 22, 25, 26)}}
            while (index := r.u8()) != 0xFF:
                if (kind := r.varint()) == 17:
                    if r.varint():
                        r.raw(r.remaining)  # No pet in the scenarios has effects.
                        return
                else:
                    entity.looks[index] = readers[kind]()
            return
        if entity is None or entity.kind != protocol.ITEM_ENTITY:
            r.raw(r.remaining)  # Some values have formats that no scenario needs.
            return
        while (index := r.u8()) != 0xFF:
            kind = r.varint()
            if index != 8 or kind != 7:
                r.raw(r.remaining)
                return
            count = r.varint()
            entity.stack = (count, r.varint()) if count else None
            r.raw(r.remaining)  # The item's components, and what follows.
            return

    def _play_set_health(self, r: Reader) -> None:
        self.vitals.append((r.f32(), r.varint(), r.f32()))

    def _play_update_mob_effect(self, r: Reader) -> None:
        entity, effect, amplifier, ticks = r.varint(), r.varint(), r.varint(), r.varint()
        r.u8()  # How to show it.
        if entity == self.entity_id:
            self.effects[effect] = (amplifier, ticks)

    def _play_remove_mob_effect(self, r: Reader) -> None:
        entity, effect = r.varint(), r.varint()
        if entity == self.entity_id:
            self.effects.pop(effect, None)

    def _play_set_experience(self, r: Reader) -> None:
        r.f32()  # How full the bar is.
        self.levels = r.varint()
        r.varint()  # All points together.

    def _play_damage_event(self, r: Reader) -> None:
        victim, kind, cause = r.varint(), r.varint(), r.varint() - 1
        r.varint(), r.optional(r.vec3)
        name, _ = self.registries["minecraft:damage_type"][kind]
        self.hits.append((victim, name.removeprefix("minecraft:"), None if cause < 0 else cause))

    def _play_change_difficulty(self, r: Reader) -> None:
        self.difficulty = r.varint()
        r.boolean()

    def _play_set_passengers(self, r: Reader) -> None:
        vehicle = r.varint()
        self.riders[vehicle] = [r.varint() for _ in range(r.varint())]

    def _play_animate(self, r: Reader) -> None:
        self.gestures.append((r.varint(), r.u8()))

    def _play_update_attributes(self, r: Reader) -> None:
        entity = r.varint()
        for _ in range(r.varint()):
            r.varint(), r.f64()
            for name, amount, _ in r.many(lambda: (r.string(), r.f64(), r.varint())):
                if entity == self.entity_id:
                    self.modifiers[name.removeprefix("minecraft:")] = amount

    def _play_set_entity_motion(self, r: Reader) -> None:
        entity, velocity = r.varint(), r.packed_velocity()
        if entity == self.entity_id:
            self.pushes.append(velocity)

    def _play_explode(self, r: Reader) -> None:
        self.explosions.append((r.vec3(), r.f32(), r.i32()))
        r.optional(r.varint)  # The particle, of a kind without data.
        r.optional(r.varint)  # The sound, from the registry.
        r.many(lambda: (r.varint(), r.f32(), r.f32(), r.varint()))

    def _play_player_combat_kill(self, r: Reader) -> None:
        r.varint()
        self.deaths.append(plain_text(r.nbt()))

    def _play_respawn(self, r: Reader) -> None:
        self._read_arrival(r)
        r.u8()  # What the client keeps.
        self.chunks.clear()
        self.entities.clear()

    def _play_take_item_entity(self, r: Reader) -> None:
        self.pickups.append((r.varint(), r.varint(), r.varint()))

    def _play_remove_entities(self, r: Reader) -> None:
        for number in r.many(r.varint):
            self.entities.pop(number, None)

    def _step_entity(self, number: int, r: Reader) -> None:
        delta = (r.i16(), r.i16(), r.i16())
        if (entity := self.entities.get(number)) is not None:
            x, y, z = (old + step / 4096 for old, step in zip(entity.base, delta))
            entity.position = entity.base = (x, y, z)

    def _read_entity_move(self, r: Reader) -> None:
        number, properties = r.varint(), r.varint()
        steps = properties >> 1
        if steps == 0:
            self._step_entity(number, r)
            return
        r.boolean()  # Whether to start at once.
        for _ in range(steps):
            r.varint()  # Ticks into the path.
            self._step_entity(number, r)

    def _play_move_entity_pos(self, r: Reader) -> None:
        self._read_entity_move(r)

    def _play_move_entity_pos_rot(self, r: Reader) -> None:
        self._read_entity_move(r)
        r.raw(2)

    def _play_move_entity_rot(self, r: Reader) -> None:
        r.varint(), r.boolean(), r.raw(2)

    def _play_entity_position_sync(self, r: Reader) -> None:
        number, kind = r.varint(), r.varint()
        if kind == 0:
            position = r.vec3()
        elif kind == 1:
            steps = r.many(lambda: (r.vec3(), r.varint()))
            if not steps:
                raise WireError("stepped path without steps")
            r.boolean()
            position = steps[-1][0]
        else:
            raise WireError(f"unknown path type {kind}")
        r.f32(), r.f32(), r.f32(), r.boolean()
        if (entity := self.entities.get(number)) is not None:
            entity.position = entity.base = position

    def _play_teleport_entity(self, r: Reader) -> None:
        number, change = r.varint(), r.vec3()
        r.vec3(), r.f32(), r.f32()
        relative = r.i32()
        r.boolean()
        if (entity := self.entities.get(number)) is not None:
            x, y, z = (new + old if relative >> bit & 1 else new for bit, (new, old) in enumerate(zip(change, entity.position)))
            entity.position = (x, y, z)

    def _chat_type(self, r: Reader) -> str:
        """The bound chat type; returns the sender's name."""
        kind = r.varint()  # 0 would introduce an inline definition.
        if not 0 < kind <= len(self.registries.get("minecraft:chat_type", [])):
            raise WireError(f"chat type {kind - 1} is not in the registry")
        name = plain_text(r.nbt())
        r.optional(r.nbt)
        return name

    def _play_player_chat(self, r: Reader) -> None:
        r.varint(), r.uuid(), r.varint()
        r.optional(lambda: r.raw(256))
        text = r.string(256)
        r.i64(), r.i64()
        for _ in range(r.count(20)):
            if r.varint() == 0:
                r.raw(256)
        unsigned = r.optional(r.nbt)
        if r.varint() == 2:
            r.bit_set()
        self.chat.append(ChatLine("player", self._chat_type(r), plain_text(unsigned) or text))

    def _play_disguised_chat(self, r: Reader) -> None:
        text = plain_text(r.nbt())
        self.chat.append(ChatLine("disguised", self._chat_type(r), text))

    def _play_system_chat(self, r: Reader) -> None:
        text = plain_text(r.nbt())
        r.boolean()
        self.chat.append(ChatLine("system", "", text))

    def _play_set_display_objective(self, r: Reader) -> None:
        slot, name = r.varint(), r.string()
        self.displays[slot] = name

    def _play_set_score(self, r: Reader) -> None:
        holder, objective, value = r.string(), r.string(), r.varint()
        self.scores[holder, objective] = value
        r.raw(r.remaining)

    def _play_reset_score(self, r: Reader) -> None:
        holder, objective = r.string(), r.string() if r.boolean() else None
        for key in [k for k in self.scores if k[0] == holder and objective in (None, k[1])]:
            del self.scores[key]

    def _play_set_player_team(self, r: Reader) -> None:
        name, action = r.string(), r.u8()
        if action == 1:
            del self.teams[name]
        elif action == 0:
            self.teams[name] = set()
        elif action in (3, 4):
            members = {r.string() for _ in range(r.varint())}
            self.teams[name] = self.teams[name] | members if action == 3 else self.teams[name] - members
        r.raw(r.remaining)

    def _play_commands(self, r: Reader) -> None:
        self.commands = Commands(r)

    # Acting

    async def walk_to(self, x: float, y: float, z: float, step: float = 0.4, lands: bool = False) -> None:
        """Move in a straight line at a speed that servers accept. `lands` claims that the way
        ends on the ground."""
        self._lands = lands
        target = (x, y, z)
        # A server that stalls for half a second gets the moves of that time in one tick, takes them
        # for one that is too fast and sends the player back. A real client then goes on from there.
        # The official server can say so twice, when it catches up faster than the answer arrives. One
        # that refuses the way itself does so every time.
        for _ in range(3):
            if await self._walk(target, step):
                return
        raise WireError(f"server moved {self.name} back to {self.position} on the way to {target}")

    async def step_to(self, x: float, y: float, z: float) -> None:
        """Move in one go, at most a few blocks. Unlike `walk_to`, does not go on if the server takes the
        player elsewhere, as a portal does."""
        self._lands = False
        await self._walk((x, y, z), 10)

    async def _walk(self, target: tuple[float, float, float], step: float) -> bool:
        """Whether the server let the player go all the way."""
        assert self.position is not None
        start = self.position
        distance = max(abs(a - b) for a, b in zip(start, target))
        steps = max(1, int(distance / step + 0.999))
        teleports = self.teleports
        for index in range(1, steps + 1):
            px, py, pz = (a + (b - a) * index / steps for a, b in zip(start, target))
            self._route.append((px, py, pz))
        await self.wait_for(lambda: not self._route or self.teleports != teleports, "the walk to end", steps * TICK * 3 + 5)
        await self.settle(0.2)
        if self.teleports == teleports:
            return True
        self._route.clear()
        return False

    # Slots. A click never says what this client expects, so the server has to
    # send every slot that the click changed.

    def _item(self, r: Reader) -> Stack | None:
        count = r.varint()
        return None if count == 0 else self._stack(r, r.varint(), count)

    def _stack(self, r: Reader, item: int, count: int) -> Stack:
        added, removed = r.varint(), r.varint()
        known = protocol.COMPONENTS
        stack = Stack(item, count)
        for _ in range(added):
            component = r.varint()
            if component == known["damage"]:
                stack = replace(stack, damage=r.varint())
            elif component == known["custom_name"]:
                stack = replace(stack, name=r.nbt())
            elif component == known["entity_data"]:
                r.varint()
                r.nbt()
            elif component == known["repair_cost"]:
                stack = replace(stack, repair_cost=r.varint())
            elif component in (known["enchantments"], known["stored_enchantments"]):
                stack = replace(stack, enchantments=tuple(sorted(r.many(lambda: (r.varint(), r.varint())))))
            elif component == known["banner_patterns"]:
                # Patterns count from 1, because 0 would be one that is described in full.
                stack = replace(stack, layers=tuple(r.many(lambda: (r.varint() - 1, r.varint()))))
            elif component == known["potion_contents"]:
                r.optional(r.varint), r.optional(r.i32)
                if r.varint():
                    raise WireError("test players cannot read potions with effects of their own")
                r.optional(r.string)
            elif component == known["bundle_contents"]:
                stack = replace(stack, contents=tuple(r.many(lambda: self._stack(r, r.varint(), r.varint()))))
            elif component == known["map_id"]:
                stack = replace(stack, map=r.varint())
            elif component == known["map_post_processing"]:
                stack = replace(stack, map_work=r.varint())
            elif component == known["writable_book_content"]:
                stack = replace(stack, pages=tuple(r.many(lambda: self._filtered(r, r.string))))
            elif component == known["written_book_content"]:
                signed = self._filtered(r, r.string), r.string()
                r.varint()  # How often it was copied.
                stack = replace(stack, signed=signed, pages=tuple(r.many(lambda: self._filtered(r, r.nbt))))
                r.boolean()
            else:
                raise WireError(f"test players cannot read component {component}")
        for _ in range(removed):
            r.varint()
        return stack

    def _filtered(self, r: Reader, read: Callable[[], Any]) -> Any:
        """Text that may come once more, without bad words."""
        value = read()
        if r.boolean():
            read()
        return value

    def _play_container_set_content(self, r: Reader) -> None:
        window = r.varint()
        self.window_states[window] = r.varint()
        self.windows[window] = r.many(lambda: self._item(r))
        self.carried = self._item(r)

    def _play_map_item_data(self, r: Reader) -> None:
        shown = self.maps.setdefault(r.varint(), Map())
        shown.scale, shown.locked = r.u8(), r.boolean()
        if r.boolean():
            shown.marks = r.many(lambda: self._map_mark(r))
        width = r.u8()
        if width == 0:
            return
        height, left, top = r.u8(), r.u8(), r.u8()
        colors = r.raw(r.count(1 << 14))
        for row in range(height):
            start = (top + row) * 128 + left
            shown.colors[start : start + width] = colors[row * width : (row + 1) * width]

    def _map_mark(self, r: Reader) -> tuple[int, int, int]:
        kind, x, y = r.varint(), r.i8(), r.i8()
        r.u8()  # Where it points.
        if r.boolean():
            r.nbt()
        return kind, x, y

    def _play_container_set_slot(self, r: Reader) -> None:
        window = r.varint()
        self.window_states[window] = r.varint()
        slot = r.i16()
        self.windows[window][slot] = self._item(r)

    def _play_recipe_book_settings(self, r: Reader) -> None:
        self.book_settings = [(r.boolean(), r.boolean()) for _ in range(4)]

    def _play_recipe_book_add(self, r: Reader) -> None:
        entries = r.many(lambda: read_entry(r))
        if r.boolean():
            self.recipes.clear()
        self.recipes.update((entry.number, entry) for entry in entries)

    def _play_recipe_book_remove(self, r: Reader) -> None:
        for number in r.many(r.varint):
            self.recipes.pop(number, None)

    def _play_place_ghost_recipe(self, r: Reader) -> None:
        r.varint()
        self.ghost = read_display(r)

    def _play_set_cursor_item(self, r: Reader) -> None:
        self.carried = self._item(r)

    def _play_open_screen(self, r: Reader) -> None:
        self.window, self.window_kind = r.varint(), r.varint()
        plain_text(r.nbt())
        self.numbers.clear()

    def _play_container_set_data(self, r: Reader) -> None:
        window, index, value = r.varint(), r.i16(), r.i16()
        if window == self.window:
            self.numbers[index] = value

    def _play_container_close(self, r: Reader) -> None:
        r.varint()
        self.window, self.window_kind = 0, None

    def _play_set_equipment(self, r: Reader) -> None:
        worn = self.equipment.setdefault(r.varint(), {})
        more = True
        while more:
            slot = r.u8()
            more = slot & 0x80 != 0
            worn[slot & 0x7F] = self._item(r)

    def _play_entity_event(self, r: Reader) -> None:
        entity, event = r.i32(), r.i8()
        self.events.append((entity, event))
        if event == 55:  # Both hands swapped; the server need not send the items.
            worn = self.equipment.setdefault(entity, {})
            worn[0], worn[1] = worn.get(1), worn.get(0)

    def select(self, slot: int) -> None:
        self.connection.send("set_carried_item", Writer().i16(slot))

    def swap_hands(self) -> None:
        self.connection.send("player_action", Writer().varint(8).block_pos((0, 0, 0)).u8(0).varint(0))

    def set_creative(self, slot: int, item: int, count: int, damage: int = 0, name: str = "") -> None:
        body = Writer().i16(slot).varint(count)
        if count:
            body.varint(item).varint(bool(damage) + bool(name)).varint(0)
        if name:
            value = Writer().u8(8).u16(len(name)).raw(name.encode()).bytes()  # A string tag.
            body.varint(protocol.COMPONENTS["custom_name"]).varint(len(value)).raw(value)
        if damage:
            value = Writer().varint(damage).bytes()
            body.varint(protocol.COMPONENTS["damage"]).varint(len(value)).raw(value)
        self.connection.send("set_creative_mode_slot", body)

    def click(self, slot: int, button: int = 0, kind: int = 0, state: int | None = None) -> None:
        state = self.window_states[self.window] if state is None else state
        body = Writer().varint(self.window).varint(state).i16(slot).u8(button & 0xFF).varint(kind)
        self.connection.send("container_click", body.varint(0).boolean(False))

    def press(self, button: int) -> None:
        """Press a button of the open window that is no slot."""
        self.connection.send("container_button_click", Writer().varint(self.window).varint(button))

    def point_in_bundle(self, slot: int, index: int) -> None:
        """Scroll to an item in the bundle in a slot, or to none with -1."""
        self.connection.send("bundle_item_selected", Writer().varint(slot).varint(index & 0xFFFFFFFF))

    def recipe_for(self, item: int) -> BookEntry | None:
        """The first entry of the recipe book that makes an item."""
        return next((entry for entry in self.recipes.values() if entry.makes == item), None)

    def place_recipe(self, entry: BookEntry, everything: bool = False) -> None:
        """Click a recipe in the book, with shift for as many as possible."""
        body = Writer().varint(self.window).varint(entry.number).boolean(everything)
        self.connection.send("place_recipe", body)

    def leave_book(self, kind: int, is_open: bool, filters: bool) -> None:
        """Open or shut the book of one kind of window."""
        body = Writer().varint(kind).boolean(is_open).boolean(filters)
        self.connection.send("recipe_book_change_settings", body)

    def see_recipe(self, entry: BookEntry) -> None:
        self.connection.send("recipe_book_seen_recipe", Writer().varint(entry.number))

    def switch_cell(self, slot: int, opened: bool) -> None:
        """Open or shut a cell of a crafter."""
        body = Writer().varint(slot).varint(self.window).boolean(opened)
        self.connection.send("container_slot_state_changed", body)

    def rename(self, name: str) -> None:
        """Type into the name field of an anvil."""
        self.connection.send("rename_item", Writer().string(name))

    def close_window(self) -> None:
        self.connection.send("container_close", Writer().varint(self.window))
        self.window, self.window_kind = 0, None

    async def all_slots(self) -> list[Stack | None]:
        """The open window as the server has it: a click that does nothing, but
        with an old state, makes the server send everything."""
        await self.wait_for(lambda: self.window in self.windows, "the window's slots")
        seen = self.received["play/container_set_content"]
        self.click(-1, state=self.window_states[self.window] + 1000)
        await self.wait_for(lambda: self.received["play/container_set_content"] > seen, "all slots again")
        # Clicks sent just before may also have had an old state, and so made the
        # server send everything too early. All of them arrived in the same tick.
        await self.settle(0.2)
        return list(self.windows[self.window])

    def look(self, yaw: float, pitch: float) -> None:
        self._ticks_since_move = 0
        self.connection.send("move_player_rot", Writer().f32(yaw).f32(pitch).u8(0))

    def attack(self, entity: int) -> None:
        self.connection.send("attack", Writer().varint(entity))
        self.connection.send("punch")

    def use_on_entity(self, entity: int, height: float = 0.0) -> None:
        """Right clicks an entity with the main hand, at some height up to 2 above its feet."""
        w = Writer().varint(entity).varint(0)
        if height == 0.0:
            w.u8(0)
        else:
            x, y, z = (round((part / 2 * 0.5 + 0.5) * 32766) for part in (0.0, height, 0.0))
            bits = 2 | x << 3 | y << 18 | z << 33
            w.u8(bits & 0xFF).u8(bits >> 8 & 0xFF).raw((bits >> 16).to_bytes(4, "big"))
        self.connection.send("interact", w.boolean(False))

    async def respawn(self) -> None:
        """Leave the death screen and wait for the world."""
        teleports = self.teleports
        self.connection.send("client_command", Writer().varint(0))
        await self.wait_for(lambda: self.teleports != teleports, "a position after respawning")
        await self.finish_loading()

    async def finish_loading(self) -> None:
        """Wait for the land after coming into a world. Until the server hears of it, nothing hurts the player."""
        await self.wait_for(lambda: self._own_chunk() is not None, "the chunk at the new position", 30)
        self.connection.send("player_loaded")

    def fly(self) -> None:
        self.connection.send("player_abilities", Writer().u8(2))

    def say(self, text: str) -> None:
        now = int(time.time() * 1000)
        # No signature, no messages seen, and 0 for "do not check".
        self.connection.send("chat", Writer().string(text).i64(now).i64(0).boolean(False).varint(0).raw(b"\0\0\0").u8(0))

    def command(self, text: str) -> None:
        self.connection.send("chat_command", Writer().string(text))

    def hold(self, item: int) -> None:
        """Put one creative item in the first hotbar slot and select it."""
        self.set_creative(36, item, 1)
        self.select(0)

    def hold_potion(self, item: int, potion: int) -> None:
        """Like `hold`, for a bottle with one of the registered potions in it."""
        # The potion, then no color, no effects and no name of its own.
        contents = Writer().boolean(True).varint(potion).boolean(False).varint(0).boolean(False)
        body = Writer().i16(36).varint(1).varint(item).varint(1).varint(0)
        body.varint(protocol.COMPONENTS["potion_contents"]).varint(len(contents.bytes())).raw(contents.bytes())
        self.connection.send("set_creative_mode_slot", body)
        self.select(0)

    def hold_enchanted(self, item: int, **levels: int) -> None:
        """Like `hold`, with enchantments, whose ids depend on the server's registry."""
        names = [name.removeprefix("minecraft:") for name, _ in self.registries["minecraft:enchantment"]]
        contents = Writer().varint(len(levels))
        for name, level in levels.items():
            contents.varint(names.index(name)).varint(level)
        body = Writer().i16(36).varint(1).varint(item).varint(1).varint(0)
        body.varint(protocol.COMPONENTS["enchantments"]).varint(len(contents.bytes())).raw(contents.bytes())
        self.connection.send("set_creative_mode_slot", body)
        self.select(0)

    def throw(self, item: int, count: int) -> None:
        """Throws a new stack, as creative players do from the inventory window."""
        self.set_creative(-1, item, count)

    def sneak(self, on: bool) -> None:
        self.connection.send("player_input", Writer().u8(0x20 if on else 0))

    def steer(self, x: float, y: float, z: float, yaw: float) -> None:
        """Says where the boat is now that the player steers."""
        self.connection.send("move_vehicle", Writer().f64(x).f64(y).f64(z).f32(yaw).f32(0).boolean(True))

    def place_on(self, pos: Position) -> int:
        """Use the held item on the top face of a block."""
        self._sequence += 1
        body = Writer().varint(0).block_pos(pos).varint(1).f32(0.5).f32(1.0).f32(0.5)
        self.connection.send("use_item_on", body.boolean(False).boolean(False).varint(self._sequence))
        return self._sequence

    def touch(self, pos: Position, face: int, x: float, y: float, z: float) -> None:
        """Use the held item at a point of a block's side. The faces 2 to 5 are north, south, west and east."""
        self._sequence += 1
        body = Writer().varint(0).block_pos(pos).varint(face).f32(x).f32(y).f32(z)
        self.connection.send("use_item_on", body.boolean(False).boolean(False).varint(self._sequence))

    def use(self, yaw: float, pitch: float) -> int:
        """Use the held item on whatever is in this direction."""
        self._sequence += 1
        self.look(yaw, pitch)
        self.connection.send("use_item", Writer().varint(0).varint(self._sequence).f32(yaw).f32(pitch))
        return self._sequence

    def release(self) -> None:
        """Lets go of the item that is in use, such as a drawn bow."""
        self.connection.send("player_action", Writer().varint(6).block_pos((0, 0, 0)).u8(0).varint(0))

    def dig(self, pos: Position, action: int = 0) -> int:
        """Start breaking a block, which is all a creative player needs. Action 3 says that it broke."""
        self._sequence += 1
        self.connection.send("player_action", Writer().varint(action).block_pos(pos).u8(1).varint(self._sequence))
        return self._sequence

    def write_sign(self, pos: Position, lines: tuple[str, str, str, str], front: bool = True) -> None:
        body = Writer().block_pos(pos)
        for line in lines:
            body.string(line)
        self.connection.send("sign_update", body.varint(front))

    def write_book(self, slot: int, pages: list[str], title: str | None = None) -> None:
        """Write into the book in a slot of the hotbar. With a title, sign it."""
        body = Writer().varint(slot).varint(len(pages))
        for page in pages:
            body.string(page)
        body.boolean(title is not None)
        if title is not None:
            body.string(title)
        self.connection.send("edit_book", body)

    def pick(self, pos: Position, with_data: bool) -> None:
        """Press the pick block key, with or without the control key."""
        self.connection.send("pick_item_from_block", Writer().block_pos(pos).boolean(with_data))

    def pick_entity(self, entity: int) -> None:
        """Press the pick block key on an entity."""
        self.connection.send("pick_item_from_entity", Writer().varint(entity).boolean(False))

    def data_of(self, pos: Position) -> dict[str, Any]:
        """What the server told about a block beyond its state, such as the words on a sign."""
        chunk = self.chunks.get((pos[0] >> 4, pos[2] >> 4))
        return (chunk.block_data.get(pos) if chunk else None) or {}

    def block(self, pos: Position) -> int | None:
        chunk = self.chunks.get((pos[0] >> 4, pos[2] >> 4))
        return None if chunk is None else chunk.block(*pos)
