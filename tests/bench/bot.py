"""A player that costs the load generator as little as possible.

Unlike `tests.players`, which checks every packet it can, a bot reads only the
packets it must answer or that a measurement needs, and only counts the rest."""

from __future__ import annotations

import asyncio
import math
import random
import struct
import time
import uuid
import zlib
from typing import Callable

from tests.players import protocol
from tests.players.client import intention
from tests.players.wire import Writer

TICK = 0.05
RISE = 5.0  # Blocks per tick on the way up. Servers allow just under 10.
PROBE_EVERY = 20  # Ticks between two response-time probes.

_POSITION = struct.Struct(">ddd")
_TURN = struct.Struct(">ffi")
_ANGLES = struct.Struct(">ff")
_LONG = struct.Struct(">q")
_FLOAT = struct.Struct(">f")


def _varint(data: bytes, at: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = data[at]
        at += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, at
        shift += 7


def _id(state: str, name: str) -> bytes:
    return Writer().varint(protocol.serverbound(state, name)).bytes()


_MOVE = _id("play", "move_player_pos")
_TICK_END = _id("play", "client_tick_end")
_ACTION = _id("play", "player_action")
_ABILITIES = _id("play", "player_abilities")


def _clientbound(state: str) -> dict[int, str]:
    return {number: name for name, number in protocol.DATA["packets"][state]["clientbound"].items()}


class Bot(asyncio.Protocol):
    def __init__(self, name: str, host: str, port: int, on_end: Callable[[Bot, str], None]) -> None:
        self.name, self.host, self.port = name, host, port
        self._on_end = on_end
        self._random = random.Random(name)  # The same walk on every server.
        self._buffer = bytearray()
        self._handlers = self._table("login")
        self._threshold: int | None = None
        self._pending_threshold = 0
        self.ended = False
        self.started = 0.0
        self.position: tuple[float, float, float] | None = None
        self.rotation = (0.0, 0.0)
        self.home: tuple[float, float] = (0.0, 0.0)
        self.target: tuple[float, float] = (0.0, 0.0)
        self.packets = 0
        self.bytes = 0
        self.chunks = 0
        self.joined_after: float | None = None
        self.last_chunk_after = 0.0
        self.corrections = 0
        self.times: list[tuple[float, int]] = []  # Wall clock and game time.
        self.responses: list[tuple[float, float]] = []  # When asked, and the wait.
        self._probes: dict[int, float] = {}
        self._sequence = 0
        self._flying = False
        self._ticks = self._random.randrange(PROBE_EVERY)

    # Wire

    def _table(self, state: str) -> dict[int, Callable[[bytes], None]]:
        self.state = state
        return {
            number: getattr(self, f"_{state}_{name}")
            for number, name in _clientbound(state).items()
            if hasattr(self, f"_{state}_{name}")
        }

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        assert isinstance(transport, asyncio.Transport)
        self.transport = transport
        self.started = time.perf_counter()
        hello = Writer().string(self.name).uuid(uuid.uuid4()).bytes()
        self.send(b"\0" + intention(self.host, self.port, 2).bytes())
        self.send(_id("login", "hello") + hello)

    def connection_lost(self, _: Exception | None) -> None:
        self.end("the server closed the connection")

    def end(self, why: str) -> None:
        if not self.ended:
            self.ended = True
            self.transport.close()
            self._on_end(self, why)

    def frame(self, packet: bytes) -> bytes:
        if self._threshold is not None:
            if len(packet) >= self._threshold:
                packet = Writer().varint(len(packet)).raw(zlib.compress(packet)).bytes()
            else:
                packet = b"\0" + packet
        length = len(packet)
        return (bytes((length,)) if length < 0x80 else Writer().varint(length).bytes()) + packet

    def send(self, packet: bytes) -> None:
        self.transport.write(self.frame(packet))

    def answer(self, name: str, body: bytes = b"") -> None:
        self.send(_id(self.state, name) + body)

    def data_received(self, data: bytes) -> None:
        self.bytes += len(data)
        buffer = self._buffer
        buffer += data
        at, end = 0, len(buffer)
        packets = 0
        try:
            while at < end:
                length = buffer[at]
                start = at + 1
                if length >= 0x80:
                    if start == end:
                        break
                    length = length & 0x7F | (buffer[start] & 0x7F) << 7
                    start += 1
                    if buffer[start - 1] >= 0x80:
                        if start == end:
                            break
                        length |= (buffer[start] & 0x7F) << 14
                        start += 1
                stop = start + length
                if stop > end:
                    break
                at = stop
                packets += 1
                # Nearly every packet in a crowd is a short one that nobody reads,
                # so leave early: the bots must not be slower than the server.
                compressed = self._threshold is not None
                if compressed and buffer[start] == 0:
                    start += 1
                    compressed = False
                if not compressed and buffer[start] < 0x80 and buffer[start] not in self._handlers:
                    continue
                self._read(bytes(buffer[start:stop]), compressed)
        except Exception as error:
            self.end(f"{type(error).__name__} in {self.state}: {error}")
        self.packets += packets
        del buffer[:at]

    def _read(self, packet: bytes, compressed: bool) -> None:
        unzip = None
        if compressed:
            _, at = _varint(packet, 0)
            # Unpack only the id until the packet is known to matter.
            unzip = zlib.decompressobj()
            packet = unzip.decompress(packet[at:], 5)
        number, at = _varint(packet, 0)
        handler = self._handlers.get(number)
        if handler is not None:
            if unzip is not None and handler != self._play_level_chunk_with_light:
                packet += unzip.decompress(unzip.unconsumed_tail)
            handler(packet[at:])

    # Login and configuration

    def _login_login_disconnect(self, body: bytes) -> None:
        self.end(f"refused: {body[:200]!r}")

    def _login_key(self, _: bytes) -> None:
        self.end("the server wants encryption; run it with online mode off")

    def _login_setup_compression(self, body: bytes) -> None:
        self._pending_threshold = _varint(body, 0)[0]

    def _login_login_finished(self, body: bytes) -> None:
        self.answer("login_acknowledged")
        if body[-1] & 2:
            self._threshold = self._pending_threshold
        self._handlers = self._table("configuration")
        self.answer("custom_payload", Writer().string("minecraft:brand").string("vanilla").bytes())
        # View distance 32, so that the server's own setting decides.
        self.answer(
            "client_information",
            Writer().string("en_us").u8(32).varint(0).boolean(True).u8(0x7F).varint(1).boolean(False).boolean(True).varint(0).bytes(),
        )

    def _configuration_disconnect(self, body: bytes) -> None:
        self.end(f"disconnected: {body[:200]!r}")

    def _echo(name: str) -> Callable[[Bot, bytes], None]:  # type: ignore[misc]
        return lambda self, body: self.answer(name, body)

    _configuration_keep_alive = _play_keep_alive = _echo("keep_alive")
    _configuration_ping = _play_ping = _echo("pong")
    # The offered packs come back as they are: a bot knows them all.
    _configuration_select_known_packs = _echo("select_known_packs")

    def _configuration_finish_configuration(self, _: bytes) -> None:
        self.answer("finish_configuration")
        self._handlers = self._table("play")

    # Play

    _play_disconnect = _configuration_disconnect

    def _play_player_position(self, body: bytes) -> None:
        teleport, at = _varint(body, 0)
        x, y, z = _POSITION.unpack_from(body, at)
        yaw, pitch, relative = _TURN.unpack_from(body, at + 48)
        # Each flag says that a value is a change to what the client has.
        if self.position is not None:
            x += self.position[0] if relative & 1 else 0
            y += self.position[1] if relative & 2 else 0
            z += self.position[2] if relative & 4 else 0
        yaw += self.rotation[0] if relative & 8 else 0
        pitch += self.rotation[1] if relative & 16 else 0
        self.rotation = (yaw, pitch)
        self.answer("accept_teleportation", Writer().varint(teleport).bytes() + _POSITION.pack(x, y, z) + _ANGLES.pack(yaw, pitch))
        if self.position is None:
            self.home = self.target = (x, z)
            self.joined_after = time.perf_counter() - self.started
            self.answer("player_loaded")
        else:
            self.corrections += 1
        self.position = (x, y, z)

    def _play_level_chunk_with_light(self, _: bytes) -> None:
        self.chunks += 1
        self.last_chunk_after = time.perf_counter() - self.started

    def _play_chunk_batch_finished(self, _: bytes) -> None:
        # A client's own estimate of the chunks per tick that it can take. 64 is
        # the most a server listens to, so the server is the limit.
        self.answer("chunk_batch_received", _FLOAT.pack(64.0))

    def _play_set_time(self, body: bytes) -> None:
        self.times.append((time.perf_counter(), _LONG.unpack_from(body)[0]))

    def _play_block_changed_ack(self, body: bytes) -> None:
        now = time.perf_counter()
        acknowledged = _varint(body, 0)[0]
        for sequence in [s for s in self._probes if s <= acknowledged]:
            asked = self._probes.pop(sequence)
            self.responses.append((asked, now - asked))

    def waits(self, start: float, end: float) -> tuple[list[float], list[float]]:
        """The waits of probes sent in that time: those over, and those so far of the rest."""
        now = time.perf_counter()
        over = [wait for asked, wait in self.responses if start <= asked < end]
        return over, [now - asked for asked in self._probes.values() if start <= asked < end]

    # What a real client does every tick

    def tick(self, roam: float, speed: float, height: float | None) -> None:
        """Move between random points at most `roam` blocks from the start at
        `speed` blocks a tick, or stand still if `roam` is 0. With a `height`, fly
        there first, above anything that could be in the way."""
        if self.position is None or self.ended:
            return
        x, y, z = self.position
        out = b""
        if height is not None and not self._flying:
            self._flying = True
            out += self.frame(_ABILITIES + b"\2")
        dx, dz = self.target[0] - x, self.target[1] - z
        distance = math.hypot(dx, dz)
        if height is not None and y != height:
            y += max(-RISE, min(RISE, height - y))
        elif roam == 0:
            pass
        elif distance < speed:
            self.target = (self.home[0] + self._random.uniform(-roam, roam), self.home[1] + self._random.uniform(-roam, roam))
        else:
            x, z = x + dx / distance * speed, z + dz / distance * speed
        self.position = (x, y, z)
        out += self.frame(_MOVE + _POSITION.pack(x, y, z) + (b"\0" if self._flying else b"\1"))
        self._ticks += 1
        if self._ticks % PROBE_EVERY == 0:
            # Give up breaking a block that was never started: it changes nothing,
            # but the server must answer from its game loop.
            self._sequence += 1
            self._probes[self._sequence] = time.perf_counter()
            at = (math.floor(x), math.floor(y) - 1, math.floor(z))
            out += self.frame(_ACTION + Writer().varint(2).block_pos(at).u8(1).varint(self._sequence).bytes())
        self.transport.write(out + self.frame(_TICK_END))
