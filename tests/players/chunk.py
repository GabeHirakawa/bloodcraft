"""Decoding of chunk columns, as strict as a real client."""

from __future__ import annotations

from dataclasses import dataclass, field

from .protocol import AIR_STATES, BLOCK_STATE_COUNT
from .wire import Reader, WireError

OVERWORLD_MIN_Y = -64
OVERWORLD_SECTIONS = 24
#: Bits per entry when a container indexes the global block state list.
GLOBAL_BLOCK_BITS = (BLOCK_STATE_COUNT - 1).bit_length()


def unpack_entries(longs: list[int], bits: int, count: int) -> list[int]:
    """Entries never straddle two longs; the spare high bits stay unused."""
    per_long, mask = 64 // bits, (1 << bits) - 1
    out: list[int] = []
    for value in longs:
        value &= 0xFFFFFFFFFFFFFFFF
        for _ in range(min(per_long, count - len(out))):
            out.append(value & mask)
            value >>= bits
    return out


def read_container(r: Reader, min_bits: int, global_bits: int, count: int = 4096) -> list[int]:
    """A paletted container. The array has no length prefix: bits imply it."""
    bits = r.u8()
    if bits == 0:
        return [r.varint()] * count
    palette = None
    if bits <= 8:
        bits = max(bits, min_bits)
        palette = r.many(r.varint, 1 << bits)
    else:
        bits = global_bits
    per_long = 64 // bits
    longs = [r.i64() for _ in range((count + per_long - 1) // per_long)]
    entries = unpack_entries(longs, bits, count)
    if palette is None:
        return entries
    if max(entries) >= len(palette):
        raise WireError(f"palette index {max(entries)} in a palette of {len(palette)}")
    return [palette[index] for index in entries]


@dataclass
class Chunk:
    x: int
    z: int
    min_y: int
    sections: list[list[int]]
    biomes: list[list[int]]
    heightmaps: dict[int, list[int]] = field(default_factory=dict)

    def block(self, x: int, y: int, z: int) -> int:
        """The block state at world coordinates; air outside the build range."""
        section, inner_y = divmod(y - self.min_y, 16)
        if not 0 <= section < len(self.sections):
            return 0
        return self.sections[section][inner_y << 8 | (z & 15) << 4 | x & 15]

    def set_block(self, x: int, y: int, z: int, state: int) -> None:
        section, inner_y = divmod(y - self.min_y, 16)
        if 0 <= section < len(self.sections):
            self.sections[section][inner_y << 8 | (z & 15) << 4 | x & 15] = state

    def top(self, x: int, z: int) -> int | None:
        """The height of the highest block in a column that is not air."""
        for y in range(self.min_y + 16 * len(self.sections) - 1, self.min_y - 1, -1):
            if self.block(x, y, z) not in AIR_STATES:
                return y
        return None


def check_ids(what: str, ids: list[int], count: int) -> None:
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


def read_chunk(r: Reader, biome_count: int, min_y: int = OVERWORLD_MIN_Y) -> Chunk:
    x, z = r.i32(), r.i32()
    heightmaps = {r.varint(): r.long_array() for _ in range(r.count(6))}
    data = Reader(r.byte_array())
    sections, biomes = [], []
    while data.remaining:
        non_air, _fluids = data.i16(), data.i16()
        blocks = read_container(data, 4, GLOBAL_BLOCK_BITS)
        check_ids("block state", blocks, BLOCK_STATE_COUNT)
        actual = sum(state not in AIR_STATES for state in blocks)
        # A client skips sections that claim to be empty, so players would
        # see holes where the count is wrong.
        if non_air != actual:
            raise WireError(f"section {len(sections)} claims {non_air} blocks, has {actual}")
        sections.append(blocks)
        # One biome per block since 26.4; older versions had one per 4x4x4.
        section_biomes = read_container(data, 1, (biome_count - 1).bit_length())
        check_ids("biome", section_biomes, biome_count)
        biomes.append(section_biomes)
    for _ in range(r.count(1 << 16)):  # Block entities.
        r.u8(), r.i16(), r.varint(), r.nbt()
    read_light(r)
    return Chunk(x, z, min_y, sections, biomes, heightmaps)
