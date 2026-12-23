"""Mojang's own server, as the reference the test players are checked against.

    python3 -m tests.players.reference DIR run --accept-eula -- COMMAND...
    python3 -m tests.players.reference DIR extract

`run` starts the server in DIR, runs COMMAND once it accepts players, and
stops it. `extract` rewrites protocol.json from the server's own reports.
The jar is downloaded into DIR from Mojang and must not be committed.
Needs Java 25, from $JAVA_HOME or the PATH.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from . import client, operators, protocol

JAR_URL = "https://piston-data.mojang.com/v1/objects/{sha1}/server.jar"
JAR_SHA1 = "20079a472e74225dc17f924ae69eb7710b372f58"  # 26.4.1
PORT = 25570
START_TIMEOUT = 180

WORLD = "test-players-world"

PROPERTIES = {
    "level-name": WORLD,
    "online-mode": "false",
    "white-list": "false",
    "enforce-secure-profile": "false",
    "server-ip": "127.0.0.1",
    "server-port": str(PORT),
    "gamemode": "creative",
    "difficulty": "peaceful",
    "spawn-protection": "0",
    "view-distance": "6",
    "simulation-distance": "6",
}

#: Without properties, the state that a block has by default.
BLOCKS = (
    *("air", "cave_air", "void_air", "stone", "crafting_table", "chest", "shulker_box", "blast_furnace"),
    *("brewing_stand", "sand", "tnt", "water", "water[level=1]", "lava", "redstone_lamp", "redstone_lamp[lit=true]"),
    "copper_chest",
    *("nether_portal[axis=x]", "nether_portal[axis=z]", "end_portal", "obsidian"),
    *("respawn_anchor[charges=0]", "respawn_anchor[charges=1]"),
)
ITEMS = (
    "stone dirt armor_stand name_tag ender_pearl oak_log oak_planks stick torch crafting_table wooden_pickaxe iron_helmet iron_boots "
    "golden_boots shield milk_bucket bucket sugar egg wheat cake skeleton_skull chest shulker_box "
    "item_frame painting armor_stand "
    "beef cow_spawn_egg enderman_spawn_egg sheep_spawn_egg shears wind_charge trident pig_spawn_egg diamond_sword sand tnt flint_and_steel bow arrow "
    "lever redstone_lamp oak_door water_bucket "
    "blast_furnace brewing_stand raw_iron iron_ingot coal blaze_powder glass_bottle hopper cobblestone "
    "comparator red_bed enchanting_table lapis_lazuli iron_sword anvil "
    "grindstone smithing_table stonecutter loom iron_pickaxe netherite_sword netherite_ingot "
    "netherite_upgrade_smithing_template andesite andesite_stairs white_banner red_dye "
    "snow_block iron_block copper_block carved_pumpkin "
    "dispenser dropper crafter barrel lava_bucket bundle composter pumpkin_pie bone_meal "
    "map filled_map paper glass_pane cartography_table golden_apple splash_potion lingering_potion "
    "oak_sign glow_ink_sac honeycomb "
    "lectern writable_book written_book book jukebox music_disc_cat chiseled_bookshelf oak_shelf campfire "
    "item_frame painting diamond "
    "wolf_spawn_egg bone blue_dye cat_spawn_egg cod "
    "oak_boat minecart chest_minecart rail powered_rail redstone_block"
).split()
ENTITIES = (
    "player item cow sheep pig lightning_bolt tnt falling_block arrow ender_pearl area_effect_cloud trident "
    "item_frame painting armor_stand wolf cat oak_boat minecart chest_minecart "
    "snow_golem iron_golem copper_golem enderman"
).split()
COMPONENTS = (
    *("damage", "custom_name", "repair_cost", "enchantments", "stored_enchantments", "banner_patterns"),
    *("entity_data", "bundle_contents", "map_id", "map_post_processing", "potion_contents"),
    *("writable_book_content", "written_book_content"),
)
MENUS = (
    *("crafting", "generic_9x3", "shulker_box", "blast_furnace", "brewing_stand", "enchantment", "anvil"),
    *("grindstone", "smithing", "stonecutter", "loom", "generic_3x3", "crafter_3x3", "hopper", "cartography_table", "lectern"),
)
TREES = "oak spruce birch jungle acacia dark_oak mangrove cherry pale_oak".split()
#: Blocks that a scenario may build on, in all their states. Players can
#: spawn on top of a tree, so that includes leaves.
GROUND = [
    *"bedrock stone dirt grass_block sand sandstone gravel deepslate podzol coarse_dirt mycelium".split(),
    *"rooted_dirt moss_block mud clay red_sand terracotta snow_block andesite diorite granite tuff calcite".split(),
    *(f"{tree}_{part}" for tree in TREES for part in ("log", "leaves")),
    *("azalea_leaves", "flowering_azalea_leaves", "mangrove_roots", "muddy_mangrove_roots"),
    *("ice", "packed_ice", "blue_ice", "dirt_path"),
]
#: The ground that doors stand on and that takes up no water.
FIRM = [name for name in GROUND if not name.endswith(("_leaves", "mangrove_roots"))]
#: What may lie on that ground and leaves plain air when it is broken.
COVER = (
    "short_grass fern leaf_litter snow bush dead_bush short_dry_grass firefly_bush wildflowers pink_petals "
    "dandelion poppy azure_bluet cornflower oxeye_daisy allium lily_of_the_valley moss_carpet "
    "red_tulip orange_tulip white_tulip pink_tulip"
).split()


def java() -> str:
    home = os.environ.get("JAVA_HOME")
    return str(Path(home, "bin", "java")) if home else "java"


def download(directory: Path) -> Path:
    jar = directory / "server.jar"
    if not jar.exists() or hashlib.sha1(jar.read_bytes()).hexdigest() != JAR_SHA1:
        with urllib.request.urlopen(JAR_URL.format(sha1=JAR_SHA1), timeout=60) as response:
            data = response.read()
        if hashlib.sha1(data).hexdigest() != JAR_SHA1:
            raise SystemExit("the downloaded server.jar has the wrong checksum")
        jar.write_bytes(data)
    return jar


def extract(directory: Path) -> None:
    jar, out = download(directory), directory / "generated"
    subprocess.run(
        [java(), "-DbundlerMainClass=net.minecraft.data.Main", "-jar", jar.name, "--reports", "--output", out.name],
        cwd=directory, check=True, stdout=subprocess.DEVNULL,
    )
    reports = {name: json.loads((out / "reports" / f"{name}.json").read_text()) for name in ("packets", "blocks", "registries")}
    key = "minecraft:{}".format
    registry = lambda name, entry: reports["registries"][key(name)]["entries"][key(entry)]["protocol_id"]
    states = lambda names: sorted(state["id"] for name in names for state in reports["blocks"][key(name)]["states"])

    def one_state(spec: str) -> int:
        name, _, given = spec.rstrip("]").partition("[")
        states = reports["blocks"][key(name)]["states"]
        default = next(state for state in states if state.get("default"))
        wanted = default.get("properties", {}) | dict(part.split("=") for part in given.split(",") if part)
        return next(state["id"] for state in states if state.get("properties", {}) == wanted)

    data = {
        "generated": "by python3 -m tests.players.reference DIR extract; do not edit",
        **{field: protocol.DATA[field] for field in ("minecraft", "protocol", "data_version")},
        "packets": {
            state: {
                direction: {
                    name.removeprefix("minecraft:"): packet["protocol_id"]
                    for name, packet in sorted(packets.items(), key=lambda item: item[1]["protocol_id"])
                }
                for direction, packets in directions.items()
            }
            for state, directions in reports["packets"].items()
        },
        "block_state_count": 1 + max(state["id"] for block in reports["blocks"].values() for state in block["states"]),
        "block_states": {spec: one_state(spec) for spec in BLOCKS},
        "door_states": {
            f"{half},{is_open}": sorted(
                state["id"]
                for state in reports["blocks"][key("oak_door")]["states"]
                if (state["properties"]["half"], state["properties"]["open"]) == (half, is_open)
            )
            for half in ("lower", "upper")
            for is_open in ("false", "true")
        },
        "ground_states": states(GROUND),
        "firm_states": states(FIRM),
        "cover_states": states(COVER),
        "items": {name: registry("item", name) for name in ITEMS},
        "components": {name: registry("data_component_type", name) for name in COMPONENTS},
        "effects": {name: registry("mob_effect", name) for name in ("speed", "regeneration", "absorption")},
        "potions": {name: registry("potion", name) for name in ("swiftness", "harming")},
        "sounds": {name: registry("sound_event", name) for name in ("item.armor.equip_iron", "entity.armor_stand.place")},
        "menus": {name: registry("menu", name) for name in MENUS},
        "block_entities": {"chest": registry("block_entity_type", "chest")},
        "entity_types": {name: registry("entity_type", name) for name in ENTITIES},
        **{
            field: {
                name.removeprefix("minecraft:"): entry["protocol_id"]
                for name, entry in reports["registries"][key(registry_name)]["entries"].items()
            }
            for field, registry_name in (("argument_types", "command_argument_type"), ("suggestion_types", "command_suggestion_type"))
        },
    }
    Path(__file__).with_name("protocol.json").write_text(json.dumps(data, indent=1) + "\n")


def wait_until_open(server: subprocess.Popen[bytes], log: Path) -> None:
    deadline = time.monotonic() + START_TIMEOUT
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise SystemExit(f"the official server stopped with status {server.returncode}:\n{log.read_text()[-3000:]}")
        if asyncio.run(client.wait_until_ready("127.0.0.1", PORT, 1)):
            return
    raise SystemExit(f"the official server did not start in {START_TIMEOUT} s:\n{log.read_text()[-3000:]}")


def run(directory: Path, world: str, mode: str, seed: int, command: list[str]) -> int:
    jar = download(directory)
    (directory / "eula.txt").write_text("eula=true\n")
    properties = {**PROPERTIES, "level-type": f"minecraft\\:{world}", "level-seed": str(seed), "gamemode": mode}
    if mode == "survival":
        properties["difficulty"] = "easy"  # On peaceful, players heal too fast to look at.
    (directory / "server.properties").write_text("".join(f"{name}={value}\n" for name, value in properties.items()))
    shutil.rmtree(directory / WORLD, ignore_errors=True)  # Every run starts afresh.
    operators.write(directory)
    log = directory / "server.log"
    with log.open("wb") as output:
        server = subprocess.Popen(
            [java(), "-Xmx2G", "-jar", jar.name, "nogui"],
            cwd=directory, stdin=subprocess.PIPE, stdout=output, stderr=subprocess.STDOUT,
        )
    try:
        wait_until_open(server, log)
        return subprocess.run(command).returncode
    finally:
        if server.poll() is None:
            server.terminate()  # The server saves and stops on SIGTERM.
        try:
            server.wait(60)
        except subprocess.TimeoutExpired:
            server.kill()


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python3 -m tests.players.reference", epilog="run takes the command to run while the server is up after --"
    )
    parser.add_argument("directory", type=Path)
    parser.add_argument("action", choices=("run", "extract"))
    parser.add_argument(
        "--accept-eula", action="store_true", help="you accept https://aka.ms/MinecraftEULA; required by run"
    )
    parser.add_argument(
        "--world", choices=("flat", "normal"), default="flat",
        help="normal terrain has the mixed blocks and biomes that a flat world never sends",
    )
    parser.add_argument("--mode", choices=("creative", "survival"), default="creative", help="which scenarios to run")
    parser.add_argument("--seed", type=int, default=1, help="the world seed (default: %(default)s)")
    # Some versions of argparse take no positional argument after the options, so the command is cut off first.
    arguments = sys.argv[1:]
    split = arguments.index("--") if "--" in arguments else len(arguments)
    command = arguments[split + 1 :]
    options = parser.parse_args(arguments[:split])
    options.directory.mkdir(parents=True, exist_ok=True)
    if options.action == "extract":
        extract(options.directory)
        return 0
    if not options.accept_eula:
        parser.error("run needs --accept-eula")
    default = [sys.executable, "-m", "tests.players", f"127.0.0.1:{PORT}", "--mode", options.mode]
    return run(options.directory, options.world, options.mode, options.seed, command or default)


if __name__ == "__main__":
    sys.exit(main())
