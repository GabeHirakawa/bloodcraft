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
SOUNDS: dict[str, int] = DATA["sounds"]
EFFECTS: dict[str, int] = DATA["effects"]
POTIONS: dict[str, int] = DATA["potions"]
MENUS: dict[str, int] = DATA["menus"]
#: Oak doors in all directions, by their half and whether they are open.
DOOR_STATES: dict[tuple[str, bool], frozenset[int]] = {
    (key.split(",")[0], key.endswith("true")): frozenset(states) for key, states in DATA["door_states"].items()
}
BLOCK_ENTITIES: dict[str, int] = DATA["block_entities"]
PLAYER_ENTITY: int = DATA["entity_types"]["player"]
ITEM_ENTITY: int = DATA["entity_types"]["item"]
COW_ENTITY: int = DATA["entity_types"]["cow"]
PIG_ENTITY: int = DATA["entity_types"]["pig"]
LIGHTNING_ENTITY: int = DATA["entity_types"]["lightning_bolt"]
TRIDENT_ENTITY: int = DATA["entity_types"]["trident"]
SHEEP_ENTITY: int = DATA["entity_types"]["sheep"]
SNOW_GOLEM_ENTITY: int = DATA["entity_types"]["snow_golem"]
IRON_GOLEM_ENTITY: int = DATA["entity_types"]["iron_golem"]
COPPER_GOLEM_ENTITY: int = DATA["entity_types"]["copper_golem"]
ENDERMAN_ENTITY: int = DATA["entity_types"]["enderman"]
BOAT_ENTITY: int = DATA["entity_types"]["oak_boat"]
CART_ENTITY: int = DATA["entity_types"]["minecart"]
CHEST_CART_ENTITY: int = DATA["entity_types"]["chest_minecart"]
TNT_ENTITY: int = DATA["entity_types"]["tnt"]
ARROW_ENTITY: int = DATA["entity_types"]["arrow"]
PEARL_ENTITY: int = DATA["entity_types"]["ender_pearl"]
CLOUD_ENTITY: int = DATA["entity_types"]["area_effect_cloud"]
FRAME_ENTITY: int = DATA["entity_types"]["item_frame"]
PAINTING_ENTITY: int = DATA["entity_types"]["painting"]
STAND_ENTITY: int = DATA["entity_types"]["armor_stand"]
WOLF_ENTITY: int = DATA["entity_types"]["wolf"]
CAT_ENTITY: int = DATA["entity_types"]["cat"]
PETS: tuple[int, ...] = (WOLF_ENTITY, CAT_ENTITY)
FALLING_BLOCK_ENTITY: int = DATA["entity_types"]["falling_block"]
#: What each number for a kind of command argument means.
ARGUMENT_TYPES: dict[int, str] = {number: name for name, number in DATA["argument_types"].items()}
SUGGESTION_TYPES: dict[int, str] = {number: name for name, number in DATA["suggestion_types"].items()}
AIR_STATES = frozenset(BLOCKS[name] for name in ("air", "cave_air", "void_air"))
#: Full cubes that a scenario may build on.
GROUND_STATES: frozenset[int] = frozenset(DATA["ground_states"])
#: Those that doors stand on and that take up no water, so no leaves.
FIRM_STATES: frozenset[int] = frozenset(DATA["firm_states"])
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
