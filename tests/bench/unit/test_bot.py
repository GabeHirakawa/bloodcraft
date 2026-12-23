"""The bots split a byte stream into packets themselves, for speed."""

import struct
import unittest
import zlib

from tests.bench.bot import PROBE_EVERY, Bot
from tests.bench import protocol
from tests.bench.protocol import Writer


class FakeTransport:
    def __init__(self) -> None:
        self.sent = b""

    def write(self, data: bytes) -> None:
        self.sent += data

    def close(self) -> None:
        pass


def packet(name: str, body: bytes) -> bytes:
    return Writer().varint(protocol.PACKETS["play"]["clientbound"][name]).bytes() + body


def framed(data: bytes) -> bytes:
    return Writer().varint(len(data)).bytes() + data


def plain(data: bytes) -> bytes:
    return framed(b"\0" + data)


def packed(data: bytes) -> bytes:
    return framed(Writer().varint(len(data)).bytes() + zlib.compress(data))


class BotTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ends: list[str] = []
        self.bot = Bot("bot", "localhost", 1, lambda _, why: self.ends.append(why))
        self.transport = FakeTransport()
        self.bot.transport = self.transport  # type: ignore[assignment]
        self.bot._handlers = self.bot._table("play")
        self.bot._threshold = 256

    def test_counts_and_answers_however_the_bytes_are_cut(self) -> None:
        keep_alive = struct.pack(">q", 77)
        stream = (
            plain(packet("move_entity_pos", b"x" * 12)) * 3
            + packed(packet("level_chunk_with_light", b"c" * 30000))
            + packed(packet("system_chat", b"s" * 300))
            + plain(packet("keep_alive", keep_alive))
        )
        for size in (1, 2, 3, 7, len(stream)):
            with self.subTest(size=size):
                self.setUp()
                for at in range(0, len(stream), size):
                    self.bot.data_received(stream[at : at + size])
                self.assertEqual((self.bot.packets, self.bot.chunks, self.ends), (6, 1, []))
                answer = Writer().varint(protocol.serverbound("play", "keep_alive")).bytes() + keep_alive
                self.assertEqual(self.transport.sent, plain(answer))

    def test_a_relative_teleport_moves_the_bot_from_where_it_is(self) -> None:
        def teleport(x: float, y: float, z: float, relative: int) -> bytes:
            return packet("player_position", b"\x01" + struct.pack(">6dffi", x, y, z, 0, 0, 0, 10, 0, relative))

        self.bot.data_received(plain(teleport(5, 70, 5, 0)) + plain(teleport(1, 80, -2, 0b01101)))
        self.assertEqual((self.bot.position, self.bot.rotation), ((6, 80, 3), (20, 0)))
        self.assertEqual(self.bot.corrections, 1)

    def test_a_probe_gives_up_on_the_block_below(self) -> None:
        self.bot.position = (6.5, 80.0, -2.5)
        self.bot._ticks = PROBE_EVERY - 1
        self.bot.tick(roam=0, speed=0.2, height=None)
        place = 6 << 38 | (-3 & 0x3FFFFFF) << 12 | 79
        probe = Writer().varint(protocol.serverbound("play", "player_action")).varint(2).raw(struct.pack(">Q", place)).u8(1).varint(1)
        self.assertIn(plain(probe.bytes()), self.transport.sent)
        self.assertEqual(list(self.bot._probes), [1])

    def test_waits_cover_only_probes_of_the_window(self) -> None:
        self.bot._probes = {1: 5.0, 2: 15.0, 3: 16.0}
        self.bot.data_received(plain(packet("block_changed_ack", b"\x02")))
        over, pending = self.bot.waits(10.0, 20.0)
        self.assertEqual((len(over), len(pending)), (1, 1))

    def test_a_malformed_packet_ends_the_bot(self) -> None:
        self.bot.data_received(plain(packet("set_time", b"")))
        self.assertTrue(self.bot.ended)
        self.assertIn("play", self.ends[0])


if __name__ == "__main__":
    unittest.main()
