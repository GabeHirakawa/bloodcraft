import struct
import unittest
from collections import Counter

from tests.players.chunk import Chunk, Container, check_ids, count_entries, read_container
from tests.players.wire import Reader, WireError, Writer, plain_text


class Numbers(unittest.TestCase):
    def test_varints_from_the_protocol_documentation(self) -> None:
        for value, encoded in {
            0: "00", 127: "7f", 128: "8001", 255: "ff01", 25565: "ddc701", 2097151: "ffff7f",
            2147483647: "ffffffff07", -1: "ffffffff0f", -2147483648: "8080808008",
        }.items():
            self.assertEqual(Writer().varint(value).bytes().hex(), encoded)
            self.assertEqual(Reader(bytes.fromhex(encoded)).varint(), value)

    def test_a_varint_never_ends(self) -> None:
        with self.assertRaises(WireError):
            Reader(b"\xff" * 6).varint()

    def test_block_position_from_the_protocol_documentation(self) -> None:
        packed = bytes.fromhex("4607632c15b4833f")
        self.assertEqual(Reader(packed).block_pos(), (18357644, 831, -20882616))
        self.assertEqual(Writer().block_pos((18357644, 831, -20882616)).bytes(), packed)

    def test_leftover_bytes_are_an_error(self) -> None:
        reader = Reader(b"\x01\x02")
        reader.u8()
        with self.assertRaises(WireError):
            reader.finish()

    def test_lengths_are_checked_before_reading(self) -> None:
        with self.assertRaises(WireError):
            Reader(b"\xff\xff\xff\xff\x07").byte_array()


class Text(unittest.TestCase):
    def test_network_nbt_has_no_root_name(self) -> None:
        data = b"\x0a\x08\x00\x04text\x00\x02hi\x01\x00\x01b\x01\x00"
        self.assertEqual(Reader(data).nbt(), {"text": "hi", "b": 1})

    def test_nbt_lengths_cannot_be_negative(self) -> None:
        for data in (b"\x07", b"\x09\x01", b"\x0b", b"\x0c"):
            with self.assertRaises(WireError):
                Reader(data + b"\xff\xff\xff\xff").nbt()

    def test_plain_text_keeps_arguments(self) -> None:
        component = {"translate": "chat.type.text", "with": ["bob", {"text": "a", "extra": ["b", {"": "c"}]}]}
        self.assertEqual(plain_text(component), "chat.type.text bob abc")


def entries(container: Container, count: int = 4096) -> list[int]:
    return [container[index] for index in range(count)]


class Containers(unittest.TestCase):
    def test_entries_do_not_straddle_longs(self) -> None:
        # The example from the protocol documentation: 5 bits per entry.
        longs = (0x0020863148418841, 0x01018A7260F68C87)
        expected = [1, 2, 2, 3, 4, 4, 5, 6, 6, 4, 8, 0, 7, 4, 3, 13, 15, 16, 9, 14, 10, 12, 0, 2]
        counts = count_entries(longs, 5, 24)
        self.assertEqual(counts, Counter(expected))
        self.assertEqual(entries(Container(5, None, longs, counts), 24), expected)

    def test_unused_entries_of_the_last_long_do_not_count(self) -> None:
        self.assertEqual(count_entries((0, 0), 5, 14), {0: 14})

    def test_a_single_value_has_no_array(self) -> None:
        reader = Reader(b"\x00\x09")
        container = read_container(reader, 4, 16)
        self.assertEqual(entries(container), [9] * 4096)
        self.assertEqual(container.counts, {9: 4096})
        reader.finish()

    def test_registry_ids_cannot_be_negative(self) -> None:
        with self.assertRaises(WireError):
            check_ids("biome", [0, -1, 3], 10)

    def test_a_palette_index_must_exist(self) -> None:
        data = Writer().u8(4).varint(1).varint(1).raw(struct.pack(">Q", 0x2222222222222222) * 256)
        with self.assertRaises(WireError):
            read_container(Reader(data.bytes()), 4, 16)

    def test_biomes_take_one_entry_per_block(self) -> None:
        data = Writer().u8(1).varint(2).varint(7).varint(3).raw(struct.pack(">Q", 0b10) * 64)
        reader = Reader(data.bytes())
        container = read_container(reader, 1, 7)
        self.assertEqual(entries(container), ([7, 3] + [7] * 62) * 64)
        self.assertEqual(container.counts, {7: 4032, 3: 64})
        reader.finish()

    def test_a_block_change_stays_in_its_chunk(self) -> None:
        stone = Container(0, (1,), (), {1: 4096})
        here, there = Chunk(0, 0, 0, [stone, stone], []), Chunk(1, 0, 0, [stone, stone], [])
        here.set_block(3, 17, 5, 9)
        self.assertEqual([here.block(3, y, 5) for y in (1, 17, 18)], [1, 9, 1])
        self.assertEqual(there.block(19, 17, 5), 1)


if __name__ == "__main__":
    unittest.main()
