"""What the bots need of the protocol of one Minecraft version.

    python3 -m tests.bench.protocol WORK/generated/reports/packets.json

This writes the packet ids in packets.json again. tools/extract/run.sh leaves the report in its work directory."""

from __future__ import annotations

import json
import socket
import struct
import sys
import uuid
from pathlib import Path
from typing import Any

MINECRAFT_VERSION = "26.4.1"
PROTOCOL_VERSION = 779

_FILE = Path(__file__).with_name("packets.json")
#: The id of each packet, by the phase of the connection, the direction and the name.
PACKETS: dict[str, dict[str, dict[str, int]]] = json.loads(_FILE.read_text())["packets"]


def serverbound(state: str, name: str) -> int:
    return PACKETS[state]["serverbound"][name]


class Writer:
    """Builds one packet body."""

    def __init__(self) -> None:
        self._out = bytearray()

    def bytes(self) -> bytes:
        return bytes(self._out)

    def raw(self, data: bytes) -> Writer:
        self._out += data
        return self

    def u8(self, value: int) -> Writer:
        return self.raw(struct.pack(">B", value))

    def u16(self, value: int) -> Writer:
        return self.raw(struct.pack(">H", value))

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

    def block_pos(self, pos: tuple[int, int, int]) -> Writer:
        x, y, z = pos
        return self.raw(struct.pack(">Q", (x & 0x3FFFFFF) << 38 | (z & 0x3FFFFFF) << 12 | y & 0xFFF))

    def uuid(self, value: uuid.UUID) -> Writer:
        return self.raw(value.bytes)


def intention(host: str, port: int, next_state: int) -> Writer:
    """The body of a client's first packet."""
    return Writer().varint(PROTOCOL_VERSION).string(host).u16(port).varint(next_state)


def answers(host: str, port: int) -> bool:
    """Whether the server answers as for the multiplayer screen. An open port is not enough, because
    Mojang's server listens before it answers."""
    ask = Writer()
    for packet in (b"\0" + intention(host, port, 1).bytes(), b"\0"):
        ask.varint(len(packet)).raw(packet)
    try:
        with socket.create_connection((host, port), 5) as connection:
            connection.sendall(ask.bytes())
            return len(connection.recv(1)) == 1
    except OSError:
        return False


def _ids(report: dict[str, Any]) -> dict[str, Any]:
    return {
        state: {
            direction: {
                name.removeprefix("minecraft:"): packet["protocol_id"]
                for name, packet in sorted(packets.items(), key=lambda item: item[1]["protocol_id"])
            }
            for direction, packets in directions.items()
        }
        for state, directions in report.items()
    }


if __name__ == "__main__":
    written = {
        "generated": "by python3 -m tests.bench.protocol from Mojang's packets.json; do not edit",
        "packets": _ids(json.loads(Path(sys.argv[1]).read_text())),
    }
    _FILE.write_text(json.dumps(written, indent=1) + "\n")
