"""Packet ids and the few registry ids the scenarios need, for one version."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

#: Extracted from the reports that Mojang's own data generator writes.
DATA: dict[str, Any] = json.loads(Path(__file__).with_name("protocol.json").read_text())

MINECRAFT_VERSION: str = DATA["minecraft"]
PROTOCOL_VERSION: int = DATA["protocol"]
BLOCKS: dict[str, int] = DATA["block_states"]
BLOCK_STATE_COUNT: int = DATA["block_state_count"]
ITEMS: dict[str, int] = DATA["items"]
COMPONENTS: dict[str, int] = DATA["components"]
MENUS: dict[str, int] = DATA["menus"]
BLOCK_ENTITIES: dict[str, int] = DATA["block_entities"]
PLAYER_ENTITY: int = DATA["entity_types"]["player"]
ITEM_ENTITY: int = DATA["entity_types"]["item"]
COW_ENTITY: int = DATA["entity_types"]["cow"]
#: What each number for a kind of command argument means.
ARGUMENT_TYPES: dict[int, str] = {number: name for name, number in DATA["argument_types"].items()}
SUGGESTION_TYPES: dict[int, str] = {number: name for name, number in DATA["suggestion_types"].items()}
AIR_STATES = frozenset(BLOCKS[name] for name in ("air", "cave_air", "void_air"))
#: Full cubes that a scenario may build on.
GROUND_STATES: frozenset[int] = frozenset(DATA["ground_states"])
#: Plants and snow that one creative click removes from on top of the ground.
COVER_STATES: frozenset[int] = frozenset(DATA["cover_states"])


def serverbound(state: str, name: str) -> int:
    return DATA["packets"][state]["serverbound"][name]


_CLIENTBOUND = {
    state: {number: name for name, number in directions.get("clientbound", {}).items()}
    for state, directions in DATA["packets"].items()
}


def clientbound(state: str, number: int) -> str | None:
    return _CLIENTBOUND[state].get(number)
