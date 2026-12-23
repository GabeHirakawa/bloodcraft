"""The bots split a byte stream into packets themselves, for speed."""

import struct
import unittest
import zlib

from tests.bench.bot import Bot
from tests.players import protocol
from tests.players.wire import Writer


class FakeTransport:
    def __init__(self) -> None:
        self.sent = b""

    def write(self, data: bytes) -> None:
        self.sent += data

    def close(self) -> None:
        pass


def packet(name: str, body: bytes) -> bytes:
    return Writer().varint(protocol.DATA["packets"]["play"]["clientbound"][name]).bytes() + body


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

    def test_a_malformed_packet_ends_the_bot(self) -> None:
        self.bot.data_received(plain(packet("set_time", b"")))
        self.assertTrue(self.bot.ended)
        self.assertIn("play", self.ends[0])


if __name__ == "__main__":
    unittest.main()
