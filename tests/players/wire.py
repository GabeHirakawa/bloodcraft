"""Primitive wire types of the Minecraft Java protocol.

Everything here is written from the protocol itself and shares no code with
the server under test, so that a mistake there cannot hide here.
"""

from __future__ import annotations

import struct
import uuid
from typing import Any, Callable, TypeVar

T = TypeVar("T")


class WireError(Exception):
    """The peer sent bytes that a real client could not decode."""


class Reader:
    """Reads one packet body, refusing to run past its end."""

    def __init__(self, data: bytes) -> None:
        self._data = data
        self._at = 0

    @property
    def remaining(self) -> int:
        return len(self._data) - self._at

    def finish(self) -> None:
        """Real clients disconnect when a packet has bytes left over."""
        if self.remaining:
            raise WireError(f"{self.remaining} unread bytes at the end of the packet")

    def raw(self, count: int) -> bytes:
        if count < 0 or count > self.remaining:
            raise WireError(f"wanted {count} bytes, {self.remaining} left")
        start = self._at
        self._at += count
        return self._data[start : self._at]

    def _unpack(self, fmt: str) -> Any:
        return struct.unpack(fmt, self.raw(struct.calcsize(fmt)))[0]

    def u8(self) -> int:
        return self._unpack(">B")

    def i8(self) -> int:
        return self._unpack(">b")

    def i16(self) -> int:
        return self._unpack(">h")

    def u16(self) -> int:
        return self._unpack(">H")

    def i32(self) -> int:
        return self._unpack(">i")

    def u32(self) -> int:
        return self._unpack(">I")

    def i64(self) -> int:
        return self._unpack(">q")

    def f32(self) -> float:
        return self._unpack(">f")

    def f64(self) -> float:
        return self._unpack(">d")

    def boolean(self) -> bool:
        value = self.u8()
        if value > 1:
            raise WireError(f"boolean with value {value}")
        return value == 1

    def _varnum(self, max_bytes: int, bits: int) -> int:
        value = 0
        for index in range(max_bytes):
            byte = self.u8()
            value |= (byte & 0x7F) << (7 * index)
            if not byte & 0x80:
                value &= (1 << bits) - 1
                return value - (1 << bits) if value >> (bits - 1) else value
        raise WireError(f"variable-length number longer than {max_bytes} bytes")

    def varint(self) -> int:
        return self._varnum(5, 32)

    def varlong(self) -> int:
        return self._varnum(10, 64)

    def count(self, limit: int = 1 << 21) -> int:
        value = self.varint()
        if not 0 <= value <= limit:
            raise WireError(f"length {value} is outside 0..{limit}")
        return value

    def string(self, limit: int = 32767) -> str:
        raw = self.raw(self.count(limit * 3))
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as error:
            raise WireError(f"string is not UTF-8: {error}") from error
        # The limit is in UTF-16 code units, because the client is Java.
        if len(text.encode("utf-16-be")) // 2 > limit:
            raise WireError(f"string longer than {limit}")
        return text

    def uuid(self) -> uuid.UUID:
        return uuid.UUID(bytes=self.raw(16))

    def byte_array(self, limit: int = 1 << 21) -> bytes:
        return self.raw(self.count(limit))

    def bit_set(self) -> int:
        """A length-prefixed little-endian bit set, returned as an integer."""
        return int.from_bytes(self.byte_array(), "little")

    def long_array(self) -> list[int]:
        return [self.i64() for _ in range(self.count())]

    def many(self, read: Callable[[], T], limit: int = 1 << 21) -> list[T]:
        return [read() for _ in range(self.count(limit))]

    def optional(self, read: Callable[[], T]) -> T | None:
        return read() if self.boolean() else None

    def block_pos(self) -> tuple[int, int, int]:
        value = self.i64()
        return value >> 38, _sign(value & 0xFFF, 12), _sign(value >> 12 & 0x3FFFFFF, 26)

    def section_pos(self) -> tuple[int, int, int]:
        value = self.i64()
        return value >> 42, _sign(value & 0xFFFFF, 20), _sign(value >> 20 & 0x3FFFFF, 22)

    def vec3(self) -> tuple[float, float, float]:
        return self.f64(), self.f64(), self.f64()

    def packed_velocity(self) -> tuple[float, float, float]:
        """Three 15-bit fractions sharing one scale; a single 0 byte is zero."""
        low = self.u8()
        if low == 0:
            return 0.0, 0.0, 0.0
        middle = self.u8()
        bits = self.u32() << 16 | middle << 8 | low
        scale = low & 3
        if low & 4:
            scale |= (self.varint() & 0xFFFFFFFF) << 2

        def axis(shift: int) -> float:
            return (min(bits >> shift & 0x7FFF, 32766) * 2 / 32766 - 1) * scale

        return axis(3), axis(18), axis(33)

    def nbt(self) -> Any:
        """Network NBT: a tag type and its payload, with no name at the root."""
        return self._nbt_payload(self.u8(), 0)

    def _nbt_string(self) -> str:
        # Java's modified UTF-8 differs from UTF-8 only for NUL and for
        # characters outside the BMP, which come as surrogate pairs.
        raw = self.raw(self.u16()).replace(b"\xc0\x80", b"\0")
        try:
            text = raw.decode("utf-8", "surrogatepass")
            return text.encode("utf-16", "surrogatepass").decode("utf-16")
        except UnicodeDecodeError as error:
            raise WireError(f"NBT string is not modified UTF-8: {error}") from error

    def _nbt_length(self) -> int:
        length = self.i32()
        if length < 0:
            raise WireError(f"NBT length {length}")
        return length

    def _nbt_payload(self, tag: int, depth: int) -> Any:
        if depth > 512:
            raise WireError("NBT nested deeper than 512")
        if tag == 0:
            return None
        scalars = {1: self.i8, 2: self.i16, 3: self.i32, 4: self.i64, 5: self.f32, 6: self.f64}
        if tag in scalars:
            return scalars[tag]()
        if tag == 7:
            return self.raw(self._nbt_length())
        if tag == 8:
            return self._nbt_string()
        if tag == 9:
            item, length = self.u8(), self._nbt_length()
            if item == 0 and length > 0:
                raise WireError("NBT list of end tags")
            return [self._nbt_payload(item, depth + 1) for _ in range(length)]
        if tag == 10:
            compound: dict[str, Any] = {}
            while (item := self.u8()) != 0:
                name = self._nbt_string()
                compound[name] = self._nbt_payload(item, depth + 1)
            return compound
        if tag == 11:
            return [self.i32() for _ in range(self._nbt_length())]
        if tag == 12:
            return [self.i64() for _ in range(self._nbt_length())]
        raise WireError(f"unknown NBT tag {tag}")


class Writer:
    """Builds one packet body."""

    def __init__(self) -> None:
        self._out = bytearray()

    def bytes(self) -> bytes:
        return bytes(self._out)

    def raw(self, data: bytes) -> Writer:
        self._out += data
        return self

    def _pack(self, fmt: str, value: Any) -> Writer:
        return self.raw(struct.pack(fmt, value))

    def u8(self, value: int) -> Writer:
        return self._pack(">B", value)

    def i16(self, value: int) -> Writer:
        return self._pack(">h", value)

    def u16(self, value: int) -> Writer:
        return self._pack(">H", value)

    def i64(self, value: int) -> Writer:
        return self._pack(">q", value)

    def f32(self, value: float) -> Writer:
        return self._pack(">f", value)

    def f64(self, value: float) -> Writer:
        return self._pack(">d", value)

    def boolean(self, value: bool) -> Writer:
        return self.u8(int(value))

    def varint(self, value: int) -> Writer:
        value &= 0xFFFFFFFF
        while value > 0x7F:
            self._out.append(value & 0x7F | 0x80)
            value >>= 7
        self._out.append(value)
        return self

    def string(self, value: str) -> Writer:
        data = value.encode("utf-8")
        return self.varint(len(data)).raw(data)

    def uuid(self, value: uuid.UUID) -> Writer:
        return self.raw(value.bytes)

    def block_pos(self, pos: tuple[int, int, int]) -> Writer:
        x, y, z = pos
        value = (x & 0x3FFFFFF) << 38 | (z & 0x3FFFFFF) << 12 | y & 0xFFF
        return self.i64(_sign(value, 64))


def _sign(value: int, bits: int) -> int:
    return value - (1 << bits) if value >> (bits - 1) else value


def plain_text(component: Any) -> str:
    """The visible text of a chat component, with translations left as keys."""
    if component is None:
        return ""
    if isinstance(component, str):
        return component
    if isinstance(component, list):
        return "".join(plain_text(part) for part in component)
    if isinstance(component, dict):
        if "" in component:  # How NBT lists wrap entries of mixed types.
            return plain_text(component[""])
        text = str(component.get("text", ""))
        if "translate" in component:
            arguments = [plain_text(part) for part in component.get("with", [])]
            text += " ".join([str(component["translate"]), *arguments])
        return text + plain_text(component.get("extra", []))
    return str(component)
