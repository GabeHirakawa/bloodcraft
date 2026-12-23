"""Decoding of chunk columns, as strict as a real client."""

from __future__ import annotations

import struct
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache

from .protocol import AIR_STATES, BLOCK_STATE_COUNT
from .wire import Reader, WireError

#: The lowest y and the number of sections of each dimension.
HEIGHTS = {"minecraft:overworld": (-64, 24), "minecraft:the_nether": (0, 16), "minecraft:the_end": (0, 16)}
#: Bits per entry when a container indexes the global block state list.
GLOBAL_BLOCK_BITS = (BLOCK_STATE_COUNT - 1).bit_length()


@dataclass(frozen=True)
class Container:
    """A paletted container, left packed: a view of chunks holds millions of entries, and a scenario
    looks at a few. Containers never change, so equal ones are shared."""

    bits: int
    #: The value behind each entry, or None if the entries are the values.
    palette: tuple[int, ...] | None
    #: As unsigned numbers. Entries never straddle two of them; the spare high bits stay unused.
    longs: tuple[int, ...]
    #: How often each value occurs.
    counts: dict[int, int]

    def __getitem__(self, index: int) -> int:
        if self.palette is not None and len(self.palette) == 1:
            return self.palette[0]
        at, slot = divmod(index, 64 // self.bits)
        entry = self.longs[at] >> slot * self.bits & (1 << self.bits) - 1
        return entry if self.palette is None else self.palette[entry]


def count_entries(longs: tuple[int, ...], bits: int, count: int) -> Counter[int]:
    """How often each entry occurs. Decoding a chunk spends most of its time here."""
    per_long, mask = 64 // bits, (1 << bits) - 1
    counts: Counter[int] = Counter()
    for slot in range(per_long):
        # The last long may be partly used.
        used = longs[: (count - slot + per_long - 1) // per_long]
        shift = slot * bits
        counts.update([value >> shift & mask for value in used])
    return counts


# Players near each other get the same chunks, and much of a world is plain stone or ocean.
@lru_cache(maxsize=1 << 14)
def _container(bits: int, palette: tuple[int, ...] | None, data: bytes, count: int) -> Container:
    longs = struct.unpack(f">{len(data) // 8}Q", data)
    entries = count_entries(longs, bits, count)
    if palette is None:
        return Container(bits, None, longs, dict(entries))
    if max(entries) >= len(palette):
        raise WireError(f"palette index {max(entries)} in a palette of {len(palette)}")
    counts: Counter[int] = Counter()
    for index, times in entries.items():
        counts[palette[index]] += times
    return Container(bits, palette, longs, dict(counts))


def read_container(r: Reader, min_bits: int, global_bits: int, count: int = 4096) -> Container:
    """Reads a container. Its array has no length prefix: the bits imply it."""
    bits = r.u8()
    if bits == 0:
        value = r.varint()
        return Container(0, (value,), (), {value: count})
    palette = None
    if bits <= 8:
        bits = max(bits, min_bits)
        palette = tuple(r.many(r.varint, 1 << bits))
    else:
        bits = global_bits
    per_long = 64 // bits
    return _container(bits, palette, r.raw((count + per_long - 1) // per_long * 8), count)


@dataclass
class Chunk:
    x: int
    z: int
    min_y: int
    sections: list[Container]
    biomes: list[Container]
    heightmaps: dict[int, list[int]] = field(default_factory=dict)
    #: The kinds of the block entities that came with the chunk, by position.
    block_entities: dict[tuple[int, int, int], int] = field(default_factory=dict)
    #: What the server told about blocks beyond their states, by position.
    block_data: dict[tuple[int, int, int], Any] = field(default_factory=dict)
    #: Blocks that changed since the chunk arrived, by section and index in it.
    changes: dict[tuple[int, int], int] = field(default_factory=dict)

    def block(self, x: int, y: int, z: int) -> int:
        """The block state at world coordinates; air outside the build range."""
        section, inner_y = divmod(y - self.min_y, 16)
        if not 0 <= section < len(self.sections):
            return 0
        index = inner_y << 8 | (z & 15) << 4 | x & 15
        changed = self.changes.get((section, index))
        return self.sections[section][index] if changed is None else changed

    def set_block(self, x: int, y: int, z: int, state: int) -> None:
        section, inner_y = divmod(y - self.min_y, 16)
        if 0 <= section < len(self.sections):
            self.changes[section, inner_y << 8 | (z & 15) << 4 | x & 15] = state

    def top(self, x: int, z: int) -> int | None:
        """The height of the highest block in a column that is not air."""
        for y in range(self.min_y + 16 * len(self.sections) - 1, self.min_y - 1, -1):
            if self.block(x, y, z) not in AIR_STATES:
                return y
        return None


def check_ids(what: str, ids: Iterable[int], count: int) -> None:
    for number in (min(ids), max(ids)):
        if not 0 <= number < count:
            raise WireError(f"{what} {number} is outside 0..{count - 1}")


def read_light(r: Reader) -> None:
    sky, block, empty_sky, empty_block = (r.bit_set() for _ in range(4))
    for name, mask, empty in (("sky", sky, empty_sky), ("block", block, empty_block)):
        if mask & empty:
            raise WireError(f"{name} light section is both present and empty")
        arrays = r.many(lambda: r.byte_array(2048), 64)
        if len(arrays) != mask.bit_count():
            raise WireError(f"{len(arrays)} {name} light arrays for {mask.bit_count()} sections")
        if any(len(array) != 2048 for array in arrays):
            raise WireError(f"{name} light array is not 2048 bytes")


def read_chunk(r: Reader, biome_count: int, min_y: int = -64) -> Chunk:
    x, z = r.i32(), r.i32()
    heightmaps = {r.varint(): r.long_array() for _ in range(r.count(6))}
    data = Reader(r.byte_array())
    sections, biomes = [], []
    while data.remaining:
        non_air, _fluids = data.i16(), data.i16()
        blocks = read_container(data, 4, GLOBAL_BLOCK_BITS)
        check_ids("block state", blocks.counts, BLOCK_STATE_COUNT)
        actual = sum(times for state, times in blocks.counts.items() if state not in AIR_STATES)
        # A client skips sections that claim to be empty, so players would
        # see holes where the count is wrong.
        if non_air != actual:
            raise WireError(f"section {len(sections)} claims {non_air} blocks, has {actual}")
        sections.append(blocks)
        # One biome per block since 26.4; older versions had one per 4x4x4.
        section_biomes = read_container(data, 1, (biome_count - 1).bit_length())
        check_ids("biome", section_biomes.counts, biome_count)
        biomes.append(section_biomes)
    block_entities, block_data = {}, {}
    for _ in range(r.count(1 << 16)):
        place, y, kind = r.u8(), r.i16(), r.varint()
        block_entities[x * 16 + (place >> 4), y, z * 16 + (place & 15)] = kind
        block_data[x * 16 + (place >> 4), y, z * 16 + (place & 15)] = r.nbt()
    read_light(r)
    return Chunk(x, z, min_y, sections, biomes, heightmaps, block_entities, block_data)
