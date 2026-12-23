import unittest
import uuid

from tests.players.__main__ import parse_address
from tests.players.client import Player
from tests.players.wire import Reader, Writer


def vec3(x: float, y: float, z: float) -> bytes:
    return Writer().f64(x).f64(y).f64(z).bytes()


class Addresses(unittest.TestCase):
    def test_ipv6_hosts_lose_their_brackets(self) -> None:
        for text, host in {"[::1]:25565": "::1", "example.org:25565": "example.org", ":25565": "127.0.0.1"}.items():
            self.assertEqual(parse_address(text).host, host)


class Entities(unittest.TestCase):
    def test_a_teleport_does_not_move_the_base_of_relative_moves(self) -> None:
        player = Player("localhost", 0, "test")
        spawn = Writer().varint(7).uuid(uuid.uuid4()).varint(1).raw(vec3(10, 64, 10)).raw(b"\0" * 4).varint(0)
        player._play_add_entity(Reader(spawn.bytes()))
        rotation_and_flags = b"\0" * (4 + 4 + 4 + 1)
        teleport = Writer().varint(7).raw(vec3(50, 64, 50)).raw(vec3(0, 0, 0)).raw(rotation_and_flags)
        player._play_teleport_entity(Reader(teleport.bytes()))
        self.assertEqual(player.entities[7].position, (50, 64, 50))
        player._play_move_entity_pos(Reader(Writer().varint(7).varint(0).i16(4096).i16(0).i16(0).bytes()))
        self.assertEqual(player.entities[7].position, (11, 64, 10))


if __name__ == "__main__":
    unittest.main()
