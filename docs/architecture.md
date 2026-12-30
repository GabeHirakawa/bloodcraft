# Architecture

## Packages

A package may depend only on packages above it in this table.

| Package | Holds | I/O | Owner thread |
|---|---|---|---|
| `pkg/world` | Shared types: block state, biome, positions, sections, chunks, heightmaps, light | none | Let players join the server |
| `pkg/nbt` | NBT tree, reader and writer, with the nameless root the network uses, and the text form that commands take | none | Save and load Minecraft worlds |
| `pkg/gamedata` | Generated tables: block states, items, entity types, registries, tags | none | Generate blocks, items and registries |
| `pkg/physics` | Boxes that move among blocks: collisions, steps, friction, depth in fluids, boats that float, minecarts on rails, blasts | none | Add mobs and combat |
| `pkg/pathing` | Finding a way on foot through blocks, and what each block means to a walker | none | Add mobs and combat |
| `pkg/combat` | Health, hunger, damage, melee, enchantments and status effects: what a blow, a fall or a potion does to a body | none | Add mobs and combat |
| `pkg/trading` | What villagers and wandering traders sell: offers, prices that rise and fall, levels, their form in saves | none | Add mobs and combat |
| `pkg/light` | Sky and block light: a new chunk's, and changes to it | none | Save and load Minecraft worlds |
| `pkg/items` | Item stacks with their data components, and their form in saves | none | Add inventories and crafting |
| `pkg/maps` | The maps that players draw: colors, markers, their form in saves | none | Add inventories and crafting |
| `pkg/blocks` | What blocks do: placing, using, neighbor updates, scheduled and random ticks, fluids, redstone, pistons, fire, growth | none | Add redstone, fluids and block updates |
| `pkg/vibrations` | What sculk hears: how loud each game event is, what wool stops, which vibration counts and when it arrives | none | Add sculk sensors and shriekers |
| `pkg/menus` | Rules of windows with slots: clicks, dragging, crafting, where items go | none | Add inventories and crafting |
| `pkg/machines` | Furnaces, brewing stands, campfires, jukeboxes and lecterns: what a tick of work does to their slots. Which slots hoppers reach | none | Add inventories and crafting |
| `pkg/loot` | Loot tables and rolling them: what blocks, mobs, chests and fishing give | none | Generate blocks, items and registries |
| `pkg/trials` | Trial spawners and vaults: their settings, who takes part or had a reward, what comes next, their form in saves | none | Add trial spawners and vaults |
| `pkg/zip` | Reads zip archives, such as Mojang's jars | none | Generate natural Minecraft terrain |
| `pkg/terrain` | World generation: `(seed, ChunkPos) -> Generated`, a chunk and what its blocks hold | none | Generate natural Minecraft terrain |
| `pkg/anvil` | Region files, `level.dat`, player data, structure files | files | Save and load Minecraft worlds |
| `pkg/chunks` | The loaded chunks of a dimension, and what to load, save and send | none | Save and load Minecraft worlds |
| `pkg/protocol` | Packets, framing, compression, encryption | none | Let players join the server |
| `pkg/command` | Reading commands: the tree of all commands, arguments, target selectors, errors | none | Add commands and server administration |
| `pkg/admin` | What the owner of a server writes down: `server.properties`, operators, whitelist, bans, and who may join | none | Add commands and server administration |
| `pkg/scores` | The teams, objectives and scores of a world, with their form in the save | none | Add commands and server administration |
| `pkg/signing` | Signed chat: checks the keys and signatures of players, and keeps count of what each client saw | none | Add commands and server administration |
| `pkg/stats` | What a player has done, counted, with its form in the save | none | Add commands and server administration |
| `pkg/predicates` | Conditions of data packs, asked of whatever implements `Scene`: items, places, entities, damage | none | Add advancements |
| `pkg/drops` | Loot tables, item modifiers and numbers of data packs, rolled for whatever implements `World` | none | Add commands and server administration |
| `pkg/advancements` | Advancements: the tree, what sets them off, each player's progress and its form in the save | none | Add advancements |
| `pkg/plugin_wire` | What the server and its plugins tell each other: events, requests and replies as bytes | none | Add server plugin support |
| `pkg/plugin` | The toolkit for [plugins](plugins.md) written in Blood, compiled to WebAssembly; `examples` has five | none | Add server plugin support |
| `pkg/wasm` | Runs WebAssembly modules with Wasmtime's library, which it opens only for the first plugin | that library, a thread | Add server plugin support |
| `pkg/island` | The small world on the website: `blocks` and `physics`, compiled to WebAssembly for [`site`](../site/README.md) | none | Design the Bloodcraft website |
| `apps/bloodcraft` | Sockets, login, the tick loop, game rules, configuration | all | Let players join the server |
| `apps/savecheck` | Compares saves and light with the official server's, for `tests/saves` | files | Save and load Minecraft worlds |
| `apps/datagen` | Developer tool that writes the tables of `gamedata`, `blocks`, `loot`, `trading`, `advancements` and `trials` from extracted JSON | files | Generate blocks, items and registries |
| `apps/players` | Headless clients that join a server and check what they see; [independent of `pkg/protocol`](../apps/players/README.md) | sockets, files | Test the server with automated players |
| `tests/bench` | [Benchmark](../tests/bench/README.md) that puts the same players on Bloodcraft, Paper and Mojang's server | sockets | Benchmark against Paper and vanilla |
| `site` | [The website](../site/README.md), bloodcraft.dev | none | Design the Bloodcraft website |

Owners are the project threads doing the first version. The tables and packages below the first row
appear as they merge.

## Shared types

All in `pkg/world`:

- **`BlockState { id: u16 }`** is the global network id of a block with its properties. Id 0 is air.
  Names and properties live in `gamedata`; ids change between Minecraft versions, so files on disk
  store names, never ids.
- **`Biome { id: u16 }`** is an index in the biome registry that we send to clients. `gamedata` fixes
  the order.
- **`BlockPos`, `ChunkPos`, `Vec3`, `Rotation`, `Face`**: y is up, and `BlockPos.chunk` floors, so
  block -1 is in chunk -1.
- **`Chunk`** is a column of `Section`s from the bottom of the dimension up. Each section has 4,096
  block states and 4,096 biomes in `Cells`, in y, z, x order with x fastest, which is the order that
  the protocol uses. Biomes are per block since Minecraft 26.4; older descriptions say per 4x4x4. `Cells.to_palette` gives the palette; each codec packs its own bits.
- **`Heightmaps`** keeps the four per-column heights that clients and saves need, up to date as blocks
  change. The caller says which blocks count, because `world` does not know what a block is.
- **`ChunkLight`** holds sky and block light in `LightCells`, with one section more than the chunk at
  each end, as in packets and saves.
- **`pack_bits`, `unpack_bits`** are the long arrays that both packets and saves put palettes and
  heightmaps in.
- **`GameMode`, `Difficulty`**: `id` gives the number that packets and files use.
- **`GameRules`** holds the value of every `GameRule`, starting from vanilla's defaults.

## Game data

`pkg/gamedata` compiles in everything the server knows about Minecraft's content. `Block`, `Item`,
`EntityType`, `Registry` and `Tag` are small copyable handles around ids, and lookups by id or name
do not allocate.

- Use the constants where the code knows the entry: `gamedata.state.STONE` (default states),
  `gamedata.block.STONE`, `gamedata.item.STICK`, `gamedata.entity.ZOMBIE`, `gamedata.biome.PLAINS`,
  `gamedata.sound.BLOCK_STONE_BREAK`, `gamedata.block_tag.LOGS`.
- `facts(state)` answers light, collision, piston and heightmap questions about a state.
  `property` and `with_property` read and change its properties.
- `Item` knows what a plain stack does: stack size, wear, food, mining speed, attribute modifiers,
  fuel. `Enchantment` knows which items it suits, what it excludes and what it costs. `Recipe` lists
  crafting, cooking, stonecutting and smithing recipes, and `brew` answers for brewing stands.
  Matching a crafting grid is a game rule, so it is not here.
- `synced_registry(i)` lists the registries to send during configuration, in order.
- `Additions` names what data packs add to the registries, so far only biomes, whose ids follow the game's. `Tags`
  says what tags hold with the packs of the world. Whatever reads names from commands or packs takes a `Tags`.
  The server's built-in rules use `Tag`, the game's own, even where a pack changes it.

`tools/extract/run.sh` rebuilds the tables: it downloads the official server, runs it only to read
its data, and hands the JSON to `apps/datagen`. For a new Minecraft version, change `version` there
and rerun it.

## Blocks

`pkg/blocks` decides what blocks do, in vanilla's order, against any `Level`. The app implements that
trait over its chunks and keeps one `Rules` per dimension.

- `Rules.set_block` is the one way to change a block with all that follows: neighbors, shapes,
  comparators, ticks. `CHANGE` is what a player or `/setblock` does. `SILENT` sets nothing off.
- A click goes to `use_block`, then to whatever opens a screen, then to `use_item`, then to `place`.
- Weather: go over `Rules.weather_columns`, find the highest block that stops rain in each, and call
  `Rules.weather` above it with the climate of its biome from `terrain.BiomeWeather`.
- `Rules.tick` runs what is due and the random ticks. `tick_moving` moves what pistons carry, after
  the entities.
- What the rules want from the rest of the server waits in `rules.effects`, in order: items to drop,
  sounds, falling blocks, trees. Carry them out after every call and empty the list.
- `kind_of(state)` names the group of blocks that share rules, and `Prop` a property without
  comparing strings.

`traces_tests.blood` replays [recordings of the official server](../pkg/blocks/traces/README.md). To
settle how vanilla behaves, add a scenario and run `tools/trace/run.sh`.

## Light

`pkg/light` changes light through the `light.World` trait, which the game state implements over its
loaded chunks.

1. A worker calls `light_chunk` on a chunk that was just generated, which needs no neighbors.
2. When the game task installs a chunk, generated or loaded, it calls `join_chunk`. Send a chunk to
   clients only once all eight around it are joined, so that its light is final.
3. After a block changes, `update_block` fixes the light around it. `affects_light` says whether that
   is needed at all.

## Terrain

`pkg/terrain` makes the same chunks as vanilla for a seed. The numbers that shape them live in
Mojang's data pack, which we may not ship, so the app takes them from the `server.jar` that the
operator downloads. `--server-jar` names it; without one the world is flat.

- `WorldgenData.from_server_jar` finds the files in the jar's bytes. Then make one `WorldGenerator`
  for each dimension with `WorldGenerator.load`. It never changes, so workers can share it.
- Files of data packs go into the same `WorldgenData`, before the generators are made. One that cannot be
  used gives way to the game's own file, and `WorldGenerator.problems` says why. Without packs, a broken file fails.
- `biome_book.blood` reads the biomes that packs change or add, and `dimension_load.blood` the files that say how a
  dimension is made and where its biomes grow. Saves name biomes, and one whose pack is gone becomes plains.
- In the app, `ChunkSource.make` in `worldgen.blood` is the one call that makes a new chunk, and
  `main.blood` is the one place that decides the seed. A world remembers its seed and whether it is
  flat, so the server refuses to mix the two.
- Each worker keeps a `ChunkScratch` from `new_scratch` and passes it to `generate`. All workers
  on a dimension also share one pool from `new_chunk_pool`, which holds the unfinished chunks around
  the ones being made. Making chunks next to each other is fastest. `generate_terrain` leaves out
  what decorates the land, and needs neither the pool nor other chunks.
- Decoration differs from vanilla in one way, on purpose. Vanilla lets each chunk decorate on top of
  what its neighbors left, so the world depends on where players went first. Here every chunk
  decorates bare ground, and a finished chunk collects what the 3x3 chunks around it put into it. A
  seed then gives one world, on any number of threads. Each chunk's own decoration equals vanilla's.
  Where two chunks want the same place, a structure goes before ores and plants. Otherwise the first
  one stays, but trunks grow through leaves.
- `WorldGenerator.origin` answers the chunk where vanilla begins to look for a new world's spawn point,
  and `ChunkSource.find_spawn` in the app looks from there on. `start_places.blood` then gives each player who
  starts there a place of their own around it, once the chunks to look at are loaded.
- `locate.blood` finds the nearest structure or biome, for `/locate`, maps and eyes of ender, in chunks that
  were never made. It needs only a `ChunkScratch`, and can take seconds, so call it on a worker thread.
- `BiomeWeather` tells where rain falls as snow and water freezes. It needs no server jar.
- Where a plant can stay is up to `blocks.survives` in `pkg/blocks`, for which the chunks being
  decorated are a `blocks.Level`.
- `read_feature_kind` in `decoration_load.blood`, `read_landform` in `landform_load.blood` and
  `read_cavern` in `cavern_load.blood` list the kinds of features that we can make. A feature with a part of another kind is left out as a whole.
- `template.blood` puts buildings from the game's structure files into the land, `processor.blood` ages
  them and `turn.blood` turns and mirrors any block state.
- Structures go through three steps. `structure_set.blood` tells in which chunks one may start, from the
  seed alone. Strongholds go in rings around the middle of the world, each in a biome that it likes. As
  finding that takes thousands of biomes, it waits until a player comes near.
  `jigsaw.blood` plans a structure there: which buildings connect to which, and where each stands.
  `structure_start.blood` finds the plans that reach into a chunk, up to 8 chunks away, and places the
  chunk's own part of them, while `beard.blood` shapes the ground around them as the rock is filled in.
  The pool keeps plans, so the chunks of a village share one.
- `landmark.blood` plans and places structures of one or a few buildings that vanilla's code puts
  together, such as igloos and shipwrecks. Their height comes from the land when they are placed, and
  `landmark_load.blood` names their buildings. `portal.blood` does the same for ruined portals, and
  spreads netherrack around them. `city.blood` grows end cities from such buildings. `mansion_plan.blood`
  divides the floors of a woodland mansion into rooms, and `mansion.blood` chooses the buildings for them.
- `grown.blood` grows single features in a finished world, for saplings and bone meal. The caller gives
  it copies of 3x3 chunks and gets the changed blocks back, so nothing here touches the loaded world.
- Structures that vanilla builds block by block share the tools of `site.blood`: places counted from a
  room's entrance, boxes, and fences that connect once everything stands. `mineshaft.blood`,
  `stronghold.blood` and `fortress.blood` plan which room connects to which, with the rooms of the last
  two in `stronghold_rooms.blood` and `fortress_rooms.blood`. `temple.blood` places what is a single
  building: desert pyramids, jungle temples and swamp huts. `monument.blood` lays out the maze in an ocean
  monument, and `monument_rooms.blood` has its parts.
- `generate` also answers what the chunk's chests, spawners, bee nests and the like hold, in the format of
  saves, from `contents.blood`. The app takes it in like the block entities of a chunk that was saved. A
  chest has the name of a loot table and vanilla's seed for it, so it gives the same items as there.
- Fluids that border on air, such as a spring in a cave wall, begin to flow once a chunk and all around it are
  in the world. `Generated.restless` lists them, together with water that will bubble over magma, but without
  those that are shut in. The list travels in the chunk's field `PostProcessing`, as in saves of the
  official server, and `blocks.Rules.start_block` starts each one.
- `Generated.structures` lists the structures over the chunk, each with its whole box and the boxes of its
  rooms, at the height where they stand: vanilla settles that of igloos, wrecks and others only while it builds
  them. `structures_in` finds the same for a chunk that was made before.
- `inhabitants.blood` moves in those who live in structures, and minecarts, item frames and End crystals.
  They stand where vanilla's do, but what vanilla rolls when a mob spawns, such as the profession of a
  villager or the color of a cat, isn't done. The app gets them as saved entities, which it wakes with the chunk.
- Results are compared bit for bit with the official server's. Where vanilla's code has quirks that
  show in the terrain, such as single-precision rounding or the order of ties, we keep them.

## Saves

`pkg/anvil` reads and writes the directory layout of Minecraft 26.4, so a world can move between this
server and the official one. Older or newer saves are refused with `WrongVersion`.

- `lock_world` keeps a second server out, the official one included. Hold its result while the world is
  open.
- `decode_chunk` and `encode_chunk` turn NBT into a `SavedChunk` and back; `read_region_chunk` and
  `write_region_chunk` store those bytes. One worker does all writes to a dimension's region files.
- `read_level`, `read_player`, `read_data` and their `write_` partners do the same for `level.dat`,
  players and the files in `data`.
- A chunk says which structures are over it, and where all their rooms are, in a field of our own,
  `bloodcraft:structures`. Minecraft writes only references, and the rooms in the chunk where a structure starts.
  `recall_structures` reads those from its saves. `savecheck structures WORLD JAR` compares such a world with
  what our generator says.
- What this server does not understand is kept in a `rest` field and written back. A system that
  starts to understand a field takes it out of `rest`.

## Loaded chunks

The game task owns a `ChunkMap` for each dimension. `want` and `release` follow what players see,
and `load` asks for what is missing. The game asks for the nearest chunks of each player in turn, and only
for as many as the workers finish in about two ticks: players move, and a long queue would hold chunks that
they have flown past.
`next_job` gives work for the workers: `Load` a chunk with `anvil.load_chunk`, or generate it, and
`install` the `Prepared` result; `Save` one with `anvil.save_chunk`. Change blocks only with `set_block`,
which keeps heightmaps and light right, marks the chunk to be saved, and notes what to tell players in
`take_changes`. Systems that keep part of a chunk in their own form, such as containers, take it out with
`take_field` and give it back through `LiveData`.

`ChunkStore.structures_near` in the app gives the structures over a place, and `StructureHere.has_room_at` tells
whether it is inside one, as vanilla means it. A chunk that was saved without them finds them out when it loads,
from Minecraft's fields or else from the generator, and is then saved with them.

A chunk is ready once its eight neighbors are loaded too, because light crosses borders. Only ready
chunks go to players and take changes.

## Item stacks

`items.ItemStack` is the one type for items in slots, hands, chests and on the ground. A slot is an
`Option<ItemStack>`; a stack is never empty. `gamedata.Item` knows what a plain stack of a kind does,
and `ItemStack` answers for this stack: `max_stack`, `max_damage`, `enchantment_level`.

- `components` holds what differs from the item's defaults, so plain stacks carry nothing. Set a
  value back to its default with `reset`, or the stack will not merge with plain ones.
- `to_nbt` and `from_nbt` are Minecraft's save format. A component that `items` does not know stays in
  the stack as `Component.Other` and is saved again, but clients are not told of it.
- `pkg/protocol/item.blood` puts stacks in packets. What a creative client made up is checked there.

## Windows and crafting

`pkg/menus` holds what a click does, so it can be tested without a player. `Menu.click` changes the
window's own slots, the cursor and the player's slots, and answers with the stacks to throw on the
ground. `craft` finds the recipe for a grid and `use_ingredients` takes one round of it.

- A player's 46 slots are numbered as in the packets for their own window: result, crafting grid,
  armor, main part, hotbar, other hand. Use the constants in `inventory.blood`.
- To change what a player has, change `player.inventory`, or call `Game.give`, `Game.take_items` or
  `Game.take_held`. Nobody sends slot packets: `Game.send_slots` compares every slot with what the
  client knows at the end of the tick, and `Game.show_equipment` does the same for the others nearby.
- `save_inventory` and `load_inventory` are the player's items in a save.
- A click carries the client's own idea of the result, which only decides what needs sending again.

Crafting tables, enchanting tables, anvils, grindstones, smithing tables, stonecutters, looms and
cartography tables keep their items in the window, which gives them back when it closes.

- What a station makes is in `anvil.blood`, `benches.blood` and `enchanting.blood` of `pkg/menus`.
  `Menu.rename` and `Menu.pick` are the inputs that are not clicks.
- What using one does outside the window, such as sounds, levels, experience and cracks in an anvil, is
  in `apps/bloodcraft/stations.blood`. It asks `Menu.take_deeds` after each click.
- `Packets.recipes` tells joining clients what fits these windows. Without it, a client refuses to put
  items in a furnace or smithing table by shift and click, and shows no choices in a stonecutter.
- `RecipeBook` in `apps/bloodcraft/recipe_book.blood` is what a player knows. `Game.teach`
  adds to it. What unlocks a recipe is an advancement; the numbers that clients know its entries by are
  in `gamedata`.
- `Menu.place_recipe` fills a grid or furnace after a click in the book.
- With the game rule `limited_crafting`, a grid makes only what that book has and what no book can have.

A map's item holds only its number. `pkg/maps` holds what is on it, and `apps/bloodcraft/maps.blood` does
the rest: `Game.tick_maps` draws the land around players with a map in their hand and tells everyone who
carries it what is new.

- Only maps that somebody carries or has in a window are in memory. The disk task reads the others when they are needed, and
  `Game.save_maps` hands it those that changed.
- A window needs to know whether a map can be enlarged or locked, so `Game.show_maps` tells it before each
  click. The map that comes out has `Component.MapWork`, and `Game.finish_maps` makes the new one.
- An item frame with a map calls `Atlas.show` every ten ticks. Those who see the frame then hear of the
  map, and the map stays in memory.
- Finding what a treasure map leads to can take seconds. So `treasure.blood` lets a worker find it and draw the
  map (`Chart.sketch` in `pkg/maps`). Until then the chest, boat or minecart keeps its loot table and takes no items, and
  its window waits. Ask `Game.is_digging` before you move items in or out by some new way.
- Tables and modifiers of data packs name the structures themselves, so only the roll shows which map is missing.
  `pkg/drops/charts.blood` stops it there. Once the map is drawn, `treasure.blood` rolls again with the same random
  numbers. Loot that nobody holds yet waits as a `DigPlace`: roll it with `Game.roll_for`. Commands wait with `Game.await_maps`.
- The structures that maps lead to already are saved with the world, because a loot table can ask for a new one.

## Item frames and paintings

`hanging.blood` has both, as `What.Hanging` in the entities: where they fit, what a click or a blow does to
them, and when they fall.

- Their place is the block that they hang in and the side that they look to. `Entities.straighten` works
  out the rest. Use `Entity.bounds`, not `body.bounds()`, for the room that an entity of any kind takes up.
- Comparators ask `Entities.frame_signal`. Whoever changes a frame has to call `Game.update_comparators`.

## Armor stands

`stands.blood` has them as `What.Stand` in the entities. They are no mobs: they have a `combat.Life` for
their health and fire, but `Game.hurt_stand` decides what harms them.

- `Game.being` finds them too, so that blows and arrows do. `Game.patient` does not, since potions pass
  them by.
- A marker is a stand without a body. Whatever looks for entities to touch or push has to skip it.
- `Game.put_on_stand` is the one place that changes what they wear, and shows it.

## Blocks with items

`apps/bloodcraft/containers.blood` keeps what is in chests, barrels, shulker boxes, hoppers, dispensers,
droppers, furnaces and brewing stands, by position. Each half of a double chest has its own 27 slots. An
ender chest shows `player.ender_chest`.

- The items live with the block, not with the window, because several players and hoppers use them.
  `Game.borrow_slots` puts them in a player's window for one click or one comparison with what the
  client knows, and `Game.return_slots` puts them back.
- Whoever replaces a block with another kind calls `Game.block_removed`, which lets the contents fall
  out. A shulker box keeps them: pass the answer to `finished` for the item that drops. Whoever places
  a block from an item calls `Game.fill_from_item`.
- Nobody counts who opens and closes: `Game.check_windows` compares the open windows with those of the
  tick before and moves the lids.
- A chunk packet lists its block entities, or clients would draw no chests.
- Whoever changes what a block holds calls `Game.slots_changed` with its position. That has the chunk
  saved, and wakes a furnace or brewing stand that had nothing to do. `Game.tick_machines` runs only
  those that are awake.
- Hoppers (`hoppers.blood`) are always awake, from the moment that `ChunkStore.set_block` puts one in the
  world. They work in the order in which they came, as in vanilla, because that decides how fast rows of
  them are. A composter has no slots, so `hoppers.blood` fills and empties it by its block state.
- Dispensers do in front of them what a player would do with the item. `Game.send_out` in
  `dispensers.blood` picks what that is; an item that has nothing to do is thrown.
- What a crafter would make is no slot: `Menu.preview` holds it, and packets number it after the player's
  slots. The cells that players shut are in `machines.Crafter`.
- `container_saves.blood` takes `block_entities` out of a loaded chunk and gives them back when it is
  saved. Those that no system here knows, and unknown fields of the others, stay as they were.
- A chest with a loot table fills up in `Game.unpack_loot`, when a player opens it or it breaks.

## Blocks that show items

Lecterns, jukeboxes, chiseled bookshelves, shelves, campfires and decorated pots are containers too, but
players put single items in without a window. `displays.blood` has what a click on each does.

- Other code changes their slots as it does those of a chest. `Game.settle_display`, which
  `Game.slots_changed` calls, then brings the block state and the music in line.
- A jukebox that plays is a redstone source, and so stops the hoppers beside it until the song ends.
- Clients see the items on shelves and campfires through `Game.send_block_data`. What a pot holds stays secret.
- `books.blood` takes what players write. Only the server signs a book, because the author must be true.

## Vaults

`pkg/trials` has what a vault remembers, and `vaults.blood` what it does to the world. A vault is a container
without slots: `containers.blood` loads, saves and ticks it like a furnace, but `Containers.storage_at` hides
it from hoppers, comparators and commands that count slots.

- It is always awake, because it has to notice who comes near.
- Clients get only the `shared_data` of its save. Who had a reward, and what else will come out, stays secret.

## Trial spawners

A trial spawner is such a container without slots too. `trial_spawners.blood` finds the players, brings the
mobs and gives the rewards, and `trials.blood` has what it shares with vaults.

- Its two settings, normal and ominous, are names or written out. The ones with names are generated as text,
  so that `SpawnerConfig.from_nbt` reads both.
- Mobs come through `Game.bring`, as from monster spawners. The spawner knows them by their UUIDs, so that
  they still count after a restart, and forgets those that are gone or far away.
- `item_spawners.blood` has the items that hang in the air in an ominous trial and then fall or fly down.

## Blocks with words and looks

Signs, banners, heads and decorated pots have no slots, but they keep components of the item that they
were placed from. `apps/bloodcraft/block_data.blood` does that for all of them: `kept_fields` lists which
components a kind of block keeps, and under which names Mojang's format saves them.

- Clients must know what such a block looks like. Chunk packets have it, and whoever changes it calls
  `Game.send_block_data`.
- `signs.blood` has what players do to signs. Only one player writes on a sign at a time, and
  `Player.writing` says who; text from anybody else is ignored.

## Beacons and conduits

`beacon.blood` of `pkg/blocks` knows how a beam climbs, how many layers a pyramid has and which blocks
make a conduit's frame. The game does the rest:

- `beacons.blood` scans the beams a few blocks each tick and gives the powers. The chosen powers live in
  the block's saved data; everything else is found again after a restart. A payment is a slot of the
  menu, and it falls to the ground when the window closes.
- `conduits.blood` gives Conduit Power and hunts monsters. Clients draw the target, so they hear of
  every change to it.
- `geysers.blood` ticks potent sulfur (`ChunkSystems.geysers`): its gas, when it erupts, and what it throws up.
  `pkg/blocks` chooses its state. Clients show the plume and throw up their own player.
- `sulfur_cubes.blood` says what each block makes of the cube that swallowed it, and does the kicking, pushing and
  burning. How cubes hop and split is in `gaits.blood` with the slimes, and how they roll in `walking.blood`.

## Mining

`apps/bloodcraft/mining.blood` decides when a survival player has broken a block. The client only says
when it began and when it thinks that it is done; the server counts ticks with the tool, enchantments,
water and footing. `Game.wear_item` damages a tool or armor and shows it break. `finished` turns what a
loot table gives into a stack.

## Loot

`loot.Table.roll(event, random)` says what drops. The caller describes what happened in an
`Event`: the block as it was, the tool, the entity that died, who killed it, and so on. Conditions on
parts that are missing do not hold, so fill in all that the event has.

Each `Drop` is a stack that fits a slot, with `finishes` for the caller to apply in order. Those need
more than the tables know: choosing enchantments that suit an item, finding a structure for a map, or
copying components from a block entity.

## Advancements

`pkg/advancements` has vanilla's advancements in a `Catalog`, and a `Progress` for each player. The app
says what happened:

- `game.trigger(who, .ConsumeItem, [.Item(.Item, stack)])` checks every criterion that waits for this. Call it
  right after the event, from the system where it happens. Triggers that nobody calls yet are harmless:
  their advancements can only be granted by command.
- Working out the facts may take time. If so, ask `game.awaits(who, kind)` first, which is quick.
- `feats.blood` puts together the facts for triggers that need more than one, such as `Game.note_blow` or
  `Game.note_breeding`. Look there first, and add new ones there.
- `Game.tick_advancements` looks by itself at items, places and blocks that players touch, and then tells
  each client once what is new.
- Data packs bring advancements of their own, read by `read_advancement`. `/reload` makes a new `Catalog`,
  so an advancement's id only holds until then; keep its name instead.

`pkg/predicates` answers whether a condition holds for an `Occasion`: who was there, where, with which
tool. It reads the world through the `Scene` trait, which `scene.blood` implements for the game. Vanilla
uses the same conditions in loot tables and commands.

## Entities

`game.entities` holds everything that is neither a block nor a player, in the order of their ids.
`Entities.find` turns an id into a place in `list`, and `Entities.touching` finds the entities in a box
by chunk, without a look at them all. `Entity` has what all kinds share; `What` has the rest.

- Create one with `Game.add_entity`, or `Game.drop_item`, `Game.drop_from_block` and
  `Game.drop_experience`. Remove one with `Game.remove_entity`, or set `gone`. The list only shrinks at
  the end of a tick, so places stay valid during it.
- `physics.Body.advance` moves an entity by its velocity. `physics` reads blocks through the trait
  `Blocks`, so its tests need no world.
- `Game.fit_body` gives a mob its size, and pushes it out of the blocks in which it sticks after it grew
  (`physics.outgrown`).
- `track_entities` sends moves at the pace that vanilla has for the kind. Set `needs_sync` when an
  entity changes course in a way that clients cannot guess, and `changed` when its data did.

## Health and combat

`pkg/combat` has the numbers and `apps/bloodcraft` applies them. `Life` is a body that can be hurt:
health, absorption, air, fire, and the half second after a blow in which only a harder one counts.

- Hurt a player with `Game.hurt_player(who, damage)`. It scales by difficulty, takes off armor and
  enchantments, tires, pushes, tells everyone and kills. `Damage.kind` is one of `gamedata.damage`,
  whose tags say what it passes through, so new dangers need no rules of their own.
- `hazards.blood` finds what hurts on its own: falls, fire, lava, drowning, walls, the void.
- Clients move their own players. A push from the server waits in `Vitals.push` until the end of the
  tick and then goes to that player alone.

## Status effects

`combat.Effects` holds the effects on one body: how they stack, wear off and change its attributes.

- `effects.blood` gives and ends them, for a player or a mob as a `Patient`: `Game.treat` for a dose of
  anything, `Game.add_effect`, `Game.end_effect`, `Game.end_all_effects`.
- Ask `Player.attribute` or `Game.mob_attribute` for a number that items or effects may change, never the
  base value. `Game.show_attributes` tells players about theirs.
- `splashes.blood` breaks splash and lingering potions, and has the clouds that those leave.

## Mobs

A mob is an `Entity` whose `What` names a place in `game.entities.mobs`, where its health, legs and mind
are. `Me` holds both places for the length of a tick.

- `species.blood` says what each kind is like: its goals by rank, whom it attacks, what it eats, its
  voice. Numbers such as health and speed come from `gamedata`. A new kind starts there.
- `minds.blood` picks goals. A more urgent goal takes the legs or the eyes from a less urgent one, as
  in vanilla, and most goals think every other tick.
- `walking.blood` moves the body along a path from `pathing`, with vanilla's acceleration and turns.
- `gaits.blood` moves those that do not walk: fish, squid, bats and slimes. They have no goals or paths. The
  `Way` in a kind's traits decides who thinks and moves for it.
- `mobs.blood` is the rest of a tick: what hurts a mob, its death and loot, and when it vanishes.
- `husbandry.blood` is what players do with animals by hand: feeding, breeding, shearing, dyeing, milking.
  `Game.use_on_entity` starts it. Sheep that graze and hens that lay are there too.
- `golems.blood` builds golems from blocks and has what sets them apart from other mobs. `hatching.blood` lets
  out what comes from eggs, spawn, dried ghasts and portals. `pkg/blocks` asks for both in `rules.effects`.
- `endermen.blood` has whom endermen notice, how they teleport and the blocks that they carry (`Mob.haunt`).
  `witches.blood` has the potions that witches throw and drink (`Mob.brew`).
- `blazes.blood` has how blazes and ghasts hover, aim and shoot (`Mob.embers`). `grudges.blood` has the
  anger of zombified piglins, which outlives a restart (`Mob.grudge`), and what bites and blades pass on.
- `shulkers.blood` has how shulkers open, hold on and teleport (`Mob.shell`, `Entity.stretch` for the lid).
  `bullets.blood` flies what they shoot. `vermin.blood` has silverfish, which hide in stone, and endermites.
- `tribes.blood` has what piglins, hoglins and zoglins share. They have no list of goals: each looks around
  and picks one `Act` (`Mob.mood`), and `Game.follow_mood` stands in for `Game.decide`. `piglins.blood` has gold,
  barter, crossbows and hunting, and `hoglins.blood` goring and warped fungus. Whoever adds something that
  piglins mind calls `Game.anger_piglins`.
- `striders.blood` has striders. `physics.Body.treads_lava` and `pathing.Walker.treads_lava` hold them up.
- `phantoms.blood` has how phantoms circle, swoop and shy from cats (`Mob.flight`), and when they come for
  whoever has not slept (`Vitals.awake`). `guardians.blood` has the beam, spikes and curse of guardians (`Mob.ward`).
- `drowned.blood` has how drowned swim, throw tridents and keep out of the sun, and how zombies turn into them.
  `pathing.Walker.is_amphibious` finds ways through water.
- `gear.blood` has what mobs hold and wear (`Mob.gear`): what they come with, pick up, and leave behind.
- `pets.blood` is what animals with an owner have in common: `Mob.pet`, taming, sitting, following and
  teleporting to the owner, joining their fights, what the young inherit, and the save. `is_tamable`
  lists the kinds. `wolves.blood` has what only wolves do: coats and voices, grudges, prey, begging.
  `cats.blood` has cats and ocelots: whom they fear, where they sit and lie, stalking, morning gifts.
  `wolf_armor.blood` has how armor takes the blows for a wolf, cracks and is mended.
- `flight.blood` has how animals with wings get about (`Traits.flies`, and `flies` in `pathing.Walker`).
  `parrots.blood` has parrots: taming, what they imitate, and the shoulders that they sit on.
- `bees.blood` has what bees do outside (`Mob.bee`): flowers, nectar, crops and their one sting. `hives.blood` has nests
  and hives: who is inside, when they come out, honey, and what makes all come out at once (`Game.raid_hive`).
- `creaking.blood` has creakings, which freeze while somebody looks. `hearts.blood` has the hearts that send them
  at night and take their blows.
- `horses.blood` has everything that people ride like a horse (`is_steed`, `Pet.steed`): temper, looks, food,
  rearing. `llamas.blood`, `camels.blood` and `dead_horses.blood` have what sets those apart, the last one with the
  skeleton trap. `bags.blood` has their chests and windows, `caravans.blood` llamas that walk in a row.
- `happy_ghasts.blood` has how happy ghasts drift, hold still under people and obey a rider (`Pet.glee`).
  `solids.blood` has entities that stop others like blocks: these while they hold still, boats and shulkers.
  Whatever moves by itself goes through `Game.move_body` for that, not through `Body.advance`.
- `fish.blood` has the looks of fish and axolotls, and how they and tadpoles get into buckets and out again
- `pufferfish.blood` has how pufferfish swell, shrink and sting (`Mob.puff`)
- `axolotls.blood` has how axolotls hunt, play dead, thank players and dry out (`Mob.gills`), as goals of the usual engine
- `amphibians.blood` moves animals that swim smoothly and also walk, along one path through water and over land
- `dolphins.blood` has what dolphins are about, by urgency as in vanilla, and how they swim, leap and dry out
  (`Mob.fins`). A worker looks for the wreck or ruin that a fed one leads to, for one dolphin at a time.
- `frogs.blood` has frogs (`Mob.frog`), which follow their most urgent concern: tongue, spawn, leaps, swimming.
  It also has tadpoles growing up (`Mob.tadpole`). `pathing.Walker.leaps_onto` keeps frogs from walking over pads.
- `barding.blood` puts saddles, armor, carpets and harnesses on animals, for players and dispensers, and lets
  players take them off with shears. They are in `Mob.gear` like what other mobs wear. `menus.barding_slot`
  says what fits whom.
- `leads.blood` has leads (`Entity.leash`): who holds them, how they pull, and knots on fences. It works for
  boats too. An animal from a save finds its holder again after a while.
- `cushions.blood` has cushions (`What.Cushion`): what they can lie on, who sits on them, what breaks them. Like
  knots, they hang on a block, and `Game.dislodge` ends both when something pushes them.
- `mannequins.blood` has mannequins (`Mob.mannequin`), which are mobs without goals here, though not in vanilla:
  nothing of what they wear falls, and they never vanish.
- `foxes.blood` has foxes (`Mob.fox`): sleep, theft, berries, the pounce, and whom they trust.
- `breezes.blood`, `allays.blood` and `porters.blood` (copper golems that carry items) each have a mind of their
  own instead of goals of the usual engine: `Game.live_as_…` in the thinking of a mob, with the state in
  `Mob.breeze`, `Mob.allay` and `Mob.porter`. Allays hear note blocks through `Game.emit`. Copper golems look for
  chests in `game.chunks.points`, which nobody holds, and count as viewers of a chest while they reach into it.
- `shops.blood` has villagers trade (`Mob.shop`). `pkg/trading` picks and prices the offers, and
  `pkg/menus` moves the items: a merchant's window borrows the offers of its villager for each click.
  `villagers.blood` has their looks, profession and level (`Mob.trade`).
- `routines.blood` has the days of villagers (`Mob.routine`): they follow the time of the day instead of a list
  of goals, and set out for one place at a time. `belongings.blood` has what each calls its own: a bed, a
  workplace and a bell. `game.chunks.points` (`points.blood`) knows those of every chunk that was loaded, and
  who holds them. Workers find them while they load a chunk, and `ChunkStore.set_block` follows changes. The
  holders are not saved: villagers save what is theirs and claim it again when they wake.
- `company.blood` has what villagers do with others (`Mob.company`): they gossip, share food, have children, call
  golems, hide when a bell rings, and show players what they would sell or give. `farming.blood` has the work of
  farmers, and what villagers eat. `pouches.blood` has the slots that villagers and piglins carry goods in.
- `cures.blood` turns villagers that a zombie kills into zombies (`Game.turn_undead`), and heals them again
  (`Mob.cure`). `golems.blood` says who hunts villagers and golems (`Game.find_quarry`).
- `wanderers.blood` has wandering traders: when they come and go, where they walk, and their llamas (`Mob.visit`).
- `lancers.blood` has mobs that run at their target with a spear, turn aside and come back.
- `patrols.blood` has illagers and their beasts as a band (`Mob.band`): the captain, where a patrol goes next, and how
  they go to war together. `pillagers.blood` has crossbows in the hands of any mob, `spells.blood` the magic of evokers
  and illusioners (`Mob.magic`), `fangs.blood` and `vexes.blood` what evokers call, and `ravagers.blood` how ravagers
  bite, roar and are stunned (`Mob.rampage`).
- `raids.blood` has raids (`Game.raids`): their waves, bar, captains and saves. Every dimension
  has its own (`Realm.raids`), and none start in the Nether.
  `raiders.blood` has what raiders do besides fighting (`Mob.muster`), and `sieges.blood` what villagers do meanwhile,
  and bells that show raiders (`Game.bells`).
- `hordes.blood` has zombies that call others for help, and their leaders. `doors.blood` has who breaks doors or opens
  them: the way goes through a closed door for those (`pathing.Walker.opens_doors`).
- `looks.blood` has what a spawn egg says about its mob, such as its variant or collar (`Game.follow_item`).
- `freezing.blood` has the cold of powder snow and of frostbites, and what the cold turns mobs into (`Mob.cold`).
  How snow slows is in `clingy.blood`.
- `livestock.blood` has the looks and voices of cows, pigs and chickens by biome. `mooshrooms.blood` has stew, shears
  and lightning for mooshrooms, and the mushrooms on bogged.
- `spawning.blood` lets mobs appear: around players in every tick up to a limit for each category, and
  animals once on new land. Which mobs a biome has comes from `gamedata.pick_spawner`; where a kind can
  stand comes from its `Habitat`. New land draws the same numbers as vanilla, so most
  animals of a seed start in vanilla's places. The rest differ where the blocks around them do.
- `strays.blood` sends cats to villages and swamp huts, which vanilla does apart from other animals.
- `spawners.blood` has monster spawners work. All that one knows stays in the saved data of its block, and
  `Containers.spawners` says where they are.
- `riding.blood` says who rides what: `Game.mount`, `Game.dismount` for getting off onto the ground, and
  `Game.leave_seat` for whoever is put somewhere else right after. `Entity.riders` and `Player.vehicle` or
  `Entity.vehicle` always agree, so change them only through these. After something with riders moved,
  `Game.seat_riders` takes them along; `Game.tick_entities` does so by itself. Seats come from
  `EntityType.seat`.
- `steering.blood` says who steers what (`Game.driver_of`) and checks where clients move it. `jockeys.blood` has
  mobs steer what they ride: their goals move its legs.
- `entity_saves.blood` saves entities of every kind with their chunk, in vanilla's format, and wakes them
  when the chunk loads. Kinds and fields that this server does not know stay in the save as they were. Riders
  are saved with what they ride, and what one player alone rides is saved with that player.
  Whoever adds state to an entity adds it there: `Entities.saved` writes it and `Game.wake_entity` reads it.
  `Game.shape_entity` uses the same two for the `entity_data` of an item that puts an entity in the world.
- `Game.spawn_mob` creates one, `Game.hurt_mob` hurts it. `Game.being` in `combat.blood` treats players
  and mobs alike.
- `withers.blood` has withers from the shape of soul sand and skulls to the roses that they leave. What a wither
  has on its minds is `Mob.storm`. Its bar follows whoever sees it: `Game.show_wither_health` puts it up, and
  tracking takes it away again.

## Explosions and loose blocks

- `explosions.blood`: `Game.explode(blast)` breaks blocks, hurts, pushes and tells clients. `pkg/physics`
  finds the blocks that the rays reach. TNT, creepers and beds all go through it.
- `loose_blocks.blood` has primed TNT and the blocks that fall. `pkg/blocks` decides when a block lets go
  and says so in `rules.effects`.

## Arrows and thrown items

- `projectiles.blood` has what they share: how a shot starts and strays, whom it meets on its way, and
  when it may hit whoever shot it. `pkg/physics` finds the block that it hits.
- `arrows.blood` and `thrown.blood` fly them. `bows.blood` and `archers.blood` shoot for players and mobs.
- `fireballs.blood` flies what ghasts, blazes, dispensers and the Ender Dragon shoot. Nothing pulls it down, and a blow turns
  it around.
- What a hit does to a block is up to `Rules.take_shot` in `pkg/blocks`.
- A thrown trident is an `Arrow` too. `tridents.blood` has what sets it apart: it hits once, belongs to
  someone and may come back.

## Elytras and rockets

- Clients fly by themselves. `gliding.blood` says who may, wears the wings down, and keeps the speed that
  the player should have by now in `Vitals.glide`, because clients only say where they are. Crashes and
  pushes start from that speed. `physics.glided` has how wings carry.
- What pushes a player goes through `Vitals.shove`, or through `Vitals.drift_by` if their client already
  knows. Both keep the speed of a glider right.
- `rockets.blood` has firework rockets, which start on a block, in a dispenser, on a crossbow or in the hand
  of someone who flies.

## Boats, minecarts and riding

- `riding.blood` knows who sits on what. `Game.mount` and `Game.dismount` are the way on and off;
  `Game.leave_seat` is for whoever goes somewhere else at once, such as by a teleport. What moves an entity
  calls `Game.seat_riders`, which takes its riders along. Clients hear only who rides what, and put the riders
  in their seats themselves.
- `boats.blood` moves boats. When a player sits in front, their client does (`Game.steer_vehicle`) and the
  server only checks. `pkg/physics` has how boats float (`Body.footing` and `Body.float`).
- `carts.blood` moves minecarts. `pkg/physics` has how they follow rails (`Body.roll` and `Body.settle`);
  between the two, `Cart.slowed` takes from their speed what the kind of cart loses.
- `vehicles.blood` has what boats and minecarts have in common: they shake when hit, and break.
- `cargo.blood` has those that carry items in `Entity.cargo`. A window shows them as
  `WindowSource.Vehicle`, and hoppers use them like a chest in the same place.
- Riders are saved inside what they ride, and not with their own chunk.

## Lightning

`lightning.blood` picks what a thunderstorm strikes, and hurts or changes the beings there. Fire, rods
and copper are up to `Rules.strike` and `Rules.scorch` in `pkg/blocks`.

## Game events

`Game.emit(event, at, by, state)` in `sculk.blood` tells sculk that something happened, with an id of
`gamedata.game_event`. Call it wherever vanilla calls `gameEvent`; it costs nothing while no sculk is
loaded. `by` is the entity or player who did it, since who sneaks is not heard and only players set off
shriekers. `state` is the block that it happened to, since nobody hears wool.

- What the block rules cause arrives as `Effect.Event`. `lend_rules(by)` says who acts, for these events.
- `footfalls.blood` compares where entities are with where they were a tick ago, so steps, splashes and
  landings of new kinds of entities need no calls.
- `pkg/vibrations` has the `Ear` of a listener: `hear` offers it a vibration, and `tick` says when one
  arrives. It knows no blocks. The ears of entities are listed in `sculk.blood` as `MovingEar`s, which
  `follow_ear` keeps where the entity is; wardens use one, and an allay can.
- `wardens.blood` counts how often shriekers warned each player. `Game.summon_warden` looks for a
  place, answers whether a warden comes, and `Game.darken_around` brings the darkness.
- `wrath.blood` is the mind of a warden: whom it suspects and how much, what it smells, and when it roars,
  strikes, booms and digs itself away.
- `catalysts.blood` gives the experience of the dead to the nearest catalyst, and `pkg/blocks/spread.blood`
  moves it over sculk as charges. `Game.kill_mob` and `Game.kill_player` ask `Game.catalyst_near` first.
- Generated sculk has no block entity until it is saved, so `ChunkStore.start_blocks` looks for the blocks.

## Commands

`pkg/command` reads a line and says what was typed; `apps/bloodcraft` acts on it. A `Tree` is built
from usage lines such as `gamemode <mode:gamemode> [<target:players>]`, each with a number and a
permission level. The same tree parses lines, completes them, and becomes the packet from which
clients check and complete commands as the player types.

- `Tree.parse` gives one `Stage` for each command in the line: `execute as @a run seed` has two.
  Selectors and relative coordinates stay as typed, because they mean something else for each stage.
- A `SyntaxError` holds vanilla's own translation key and place, so players read the usual message.
- The answers are compared with those of the official server, so keep its wording and its oddities.

## Signed chat

The client of a real account signs what its player writes, with a key that Mojang vouches for. Other clients check that
again, so the server passes on every signature with exactly what was signed. `pkg/signing` does the cryptography and
the counting; `signed_chat.blood` puts it between the packets and the players.

- `Game.ask_for_keys` has the lookup task get Mojang's own keys at the start and once a day. Until they are here, and
  in offline mode, nobody has to sign.
- `Game.say` and `Game.let_hear` take a `Remark`. With a `Spoken`, clients show it as a player's words; without, as the
  server's. `Game.remark` finds what the player signed for an argument of the command that runs.
- A client names messages that it saw by their places in lists that both sides keep. So each message to a client has to
  go through `Game.let_hear`, or the lists differ and the client disconnects.

## How the server runs

One game task owns every piece of mutable world state: chunks, players, entities. It runs 20 ticks a
second and never waits for a socket or a disk.

```text
sockets <-> network task <-> channels <-> game task <-> channels <-> workers
            framing,                      ticks,                     terrain, disk,
            compression,                  rules                      chunk encoding
            encryption                      ^
                                            |
                                         channels <-> disk task: saves
```

- The network task turns bytes into typed packets and hands them over in order. It drops a connection
  that breaks the protocol or stops reading.
- Four account tasks ask Mojang whether players own their accounts, because an answer can take
  seconds. The session waits in between and the network task goes on.
- Workers get owned values and give back owned values. The game task installs a loaded chunk at the
  start of a tick.
- One disk task does every write in the order that the game asked, and reads players' saves, so whoever
  leaves and comes straight back gets what was just written. Workers read chunks themselves; the
  `ChunkMap` never asks for one that is still being saved.
- Chunks with changes are saved in turn within 30 seconds and when nobody needs them any more. Players
  are saved every 30 seconds and when they leave.
- SIGINT, SIGTERM or `game.stopping = true` end the server: it sends everyone away and waits until the
  world is saved.

The code is in `apps/bloodcraft`: `network.blood` and `session.blood` for connections,
`workers.blood` and `disk.blood` for jobs, `game.blood` for the tick, and `messages.blood` for all that passes between
tasks. `Game` does no I/O: tests hand it messages and read its outbox.

### Plugins

[plugins.md](plugins.md) is the guide for those who write and install them. A plugin is a WebAssembly module, so it can
neither read the server's memory nor bring it down. `Plugins` in `plugin_host.blood` runs them on the game loop's thread:
anywhere else, each event would cost two handoffs between threads. `Game` knows nothing of that.
Its side is `plugins.blood`, where tests play without any plugin running:

- **At the start of a tick**, `Plugins.tick` gives the game its messages one by one. Before one with something that a
  player is about to do, it asks the plugins, and passes it on as `ToGame.Judged`. All at once would let a player get past
  a plugin with two packets in one tick, such as one that swaps the item in hand. While the game handles one, `game.is_refused()` says whether to stop. To let plugins refuse one more
  thing, add its packet to `Game.deed_in` and check there. A stab can hit many, so `Game.stabs_in` lists them and
  `PluginDesk.spared` holds those whom the plugins protect.
- **After a tick**, `Plugins.tell` takes what happened out of `game.plugins.news`. To report one more thing, push it there
  if `game.plugins.wants(topic)`. That check is all that an event costs without plugins.
- **A plugin's request** goes to `Game.answer_plugin`. It may change anything, since it comes between ticks or between messages. While it is
  answered, the plugin waits on a stack of its own (`bloodcraft_ask` in `pkg/wasm/host.c`), so C never calls into Blood.
- **Packets** go through `packet_host.blood`, on the network's task: `Network.post` for what goes out and
  `Network.read_filtered` for what comes in. It runs a second instance of each plugin that asked for that, and what such a
  plugin says to the game comes as `ToGame.Note`. A connection that no plugin watches takes the old way, after one look at
  `Tap.watched`. What plugins send waits on a stack, `Filters.parcels`, so that packets keep their order without recursion.
  A connection whose client is a plugin has no socket, and `Network.put_out` hands that plugin what a socket would get.
- **The format** has a version, `plugin_wire.VERSION`. New events and requests do not change it, other fields do.

Mods, which add blocks, items or packets, do not exist yet. They could be modules of the same kind with more to import;
what stands in their way is that blocks and items are tables in `pkg/gamedata`, fixed when the server is compiled.

### Adding game rules

`Game.tick` runs its steps in this order. The order matters: what a player did this tick reaches the
others in the same tick.

1. **Messages from players.** `Game.handle` in `actions.blood` only sends each packet to the file
   that knows its rules.
2. **The world moves on.** Time and weather, and then one dimension after another in
   `Game.tick_dimension`: players, scheduled and random block ticks, and entities, all before
   `send_block_changes`. A dimension without players and loaded chunks costs nothing.
3. **Players hear about it**, at the end of their dimension's turn: changed blocks, entities that
   moved, chunks. Then come pings and the time.
4. `flush` hands every player's packets to the network task.

Each system has a file of its own and touches the shared ones with a line or two:

| System | File | Where it plugs in |
|---|---|---|
| Dimensions | `dimensions.blood` | `game.enter(.Nether)` turns to another dimension; see "Dimensions" below |
| Travel: Nether and End portals, gateways | `travel.blood`, `portals.blood`, `end_portals.blood`, `gateways.blood`, `crossing.blood`, `pkg/blocks/portals.blood` | `Player.passage` and `Entity.passage`; `Game.use_portals` for each player and `Game.tick_entities` for the rest in step 2, and `Game.tick_journeys` after the dimensions |
| The Ender Dragon | `dragon_fight.blood`, `dragon.blood`, `dragon_phases.blood`, `crystals.blood`, `fireballs.blood` | `Game.fight` and `Game.tick_fight` once a tick for the End; `Entities.dragons`; `What.Crystal` and `What.Fireball` in the entities. See "The dragon fight" below |
| Eyes of ender | `eyes.blood` | `What.Eye` in the entities; `Game.use_eye` in `using.blood` asks a worker for the stronghold, and `Game.release_eye` lets the eye go with the answer |
| Commands | `commands.blood`, `command_*.blood`, `targets.blood` | A new command is a line in `ROUTES`, an `Action`, and a method that answers with `game.report`, `game.answer` or a `Refusal`. `Source.dimension` is where a command runs. Whatever acts on a target calls `Game.visit` first, since selectors look in every dimension |
| Operators, whitelist, bans | `command_access.blood`, `pkg/admin` | `game.access` says who may join and with which permission level; every change also goes to its file. `Game.look_up` asks Mojang about names that nobody here has: the command waits for the answer and runs again |
| Plugins | `plugins.blood`, `plugin_host.blood` | See [Plugins](#plugins) |
| Teams | `command_team.blood`, `pkg/scores` | `Game.name_text` gives a name its team's looks, so use it for every name in a message. `Game.are_friends` says who cannot hurt whom |
| Advancements | `advancements.blood`, `scene.blood`, `command_advancement.blood`, `pkg/advancements`, `pkg/predicates` | Report events with `Game.trigger`; see [Advancements](#advancements) |
| Scores | `scoring.blood`, `command_scoreboard.blood`, `pkg/scores` | Change scores with `Game.set_score`, which also tells clients. What counts by itself is in `scoring.blood`. Criteria such as `minecraft.mined:minecraft.stone` follow the statistics |
| Statistics | `statistics.blood`, `pkg/stats` | Count what a player does with `Game.award_custom`, `Game.award_item` or `Game.award`, right where it succeeds. That also moves the objectives that watch it. Counts from before the file was read are added to it |
| Data by path | `command_data.blood`, `tag_text.blood`, `pkg/nbt/path.blood`, `pkg/command/path.blood` | `/data`, `execute if data`, `execute store` and `function ... with` read and change saves of blocks and entities through `Game.data_in` and `Game.change_data`; `game.storage` holds what belongs to commands alone. Of the fields that this server has no use for, such as `Silent`, it only keeps the value |
| Loot tables | `loot_tables.blood`, `command_loot.blood`, `command_predicates.blood`, `pkg/drops`, `pkg/loot` | Roll with `Game.rolled`: it asks the data packs first and then the generated tables of `pkg/loot`. `/loot`, `/item modify`, `/compute` and `execute if predicate` take names from packs and values spelled out |
| Searches | `searches.blood`, `pausing.blood` | `/locate`. A worker searches for structures and biomes. Meanwhile the line, the functions and the command block that it is part of stop: a command that needs a worker calls `Game.pause`, fails with `Refusal.waiting()` and runs again after `Game.resume`, with everything around it as it was |
| Profiles | `profiles.blood`, `lookup.blood` | `/fetchprofile`, and names and ids of players who are not here. A task asks Mojang; the command waits, and then its whole line runs again |
| Stopwatches | `stopwatches.blood` | `/stopwatch` and `execute if stopwatch`. They run in real time by `game.clock_ms`, and stand still while the server is off |
| Locator bar | `waypoints.blood`, `pkg/protocol/waypoints.blood` | `Game.show_waypoints` compares what each client was told (`Player.marks`) with where everybody is, so nothing has to report moves. `Vitals.icon` and `Mob.icon` hold the looks that `/waypoint` sets |
| Relations | `relations.blood` | `Game.related` answers who hurt, hunts, owns, rides, shot or lit whom, for `/execute on`. Leads belong here once they exist |
| Boss bars | `boss_bars.blood` | The bars of `/bossbar`. The dragon's own bar is in `dragon_fight.blood` |
| Spectators | `spectating.blood` | Seeing through someone else's eyes: `Player.camera`, `/spectate` and clicks |
| Items in slots by name | `command_slots.blood` | `/item` and `execute if items`. What mobs wear and hold has no place there yet |
| Chunks kept without players | `forced_chunks.blood`, `spreading.blood` | `Game.keep_chunk` wants a chunk and has it loaded; `game.chunks.release` lets go. `/forceload` keeps its own in `game.forced`, and `/spreadplayers` answers once the ground is there |
| Results of commands | `stores.blood` | `/execute store`. A command that counts or finds something out says so with `Game.counted` or `game.result`, as in vanilla. Otherwise its result is 1 |
| Command blocks and their minecart | `command_blocks.blood` | `Game.power_command_block` hears of power, `Game.start_command` of a new or changed block and `Game.tick_command_block` runs it; `Game.run_command_carts` once a tick for the minecarts. They run commands like everyone else, with a `Source` of their own |
| Structure blocks, jigsaw blocks, `/place` | `structure_blocks.blood`, `jigsaws.blood`, `command_place.blood`, `buildings.blood`, `pkg/anvil/structures.blood`, `pkg/terrain/placing.blood` | `Game.copy_building` and `Game.place_building` turn a part of the world into a structure file and back; `Game.build_structure`, `build_from_pool` and `build_feature` have the terrain generator build in finished chunks. Structure files come from the world, then from data packs, then from vanilla. Vanilla's own data needs `--server-jar`, read for each dimension on first use |
| Random sequences | `random_sequences.blood` | The numbers of `/random`, the same as in vanilla. Loot tables should draw from them too |
| Console | `console.blood`, `wording.blood` | `Game.log` prints a line; texts that a system adds need a wording there, because the server may not ship Mojang's |
| Time and weather | `clocks.blood` | `game.clocks`, `game.weather`; one call in step 2 |
| World border | `border.blood` | `game.border`: `Game.may_change` keeps players from blocks outside, and `Border.depth` says how far inside a place is |
| Tick rate, freezing, racing | `pace.blood` | `game.pace`. While the world is frozen, only players tick. `game.time()` leaves those ticks out and `game.age` does not, so what waits for a time in the world asks `game.time()` |
| Game rules | `pkg/world` | Any system reads `game.rules.on(.MobGriefing)`, `game.rules.number(.RandomTickSpeed)` and `game.difficulty` |
| Moving, steps | `moves.blood`, `physics.reach` and `physics.enters_more` | `Move` in `Game.handle`. Clients move themselves; a move into or through blocks sends them back, with vanilla's two checks |
| Crowds | `crowds.blood` | `Game.push_players` in step 2; mobs push players with `Game.drift_player`. Players' own clients work a push out, so only those who see them hear of it |
| Breaking blocks, tool wear | `mining.blood` | Block actions in `Game.handle`, and one call in step 2 |
| Inventory, crafting, containers | `inventory.blood`, `containers.blood`, `container_saves.blood`, `machines.blood`, `hoppers.blood`, `chest_loot.blood`, `treasure.blood`, `stations.blood`, `dispensers.blood`, `crafters.blood`, `bundles.blood`, `recipe_book.blood`, `maps.blood`, `block_data.blood`, `signs.blood`, `displays.blood`, `books.blood` | Slot and container packets in `Game.handle`; opening a block starts in `Game.use_item_on` |
| Vaults, trial spawners | `vaults.blood`, `trial_spawners.blood`, `item_spawners.blood`, `trials.blood`, `pkg/trials` | `Machine` variants without slots in `containers.blood`, always awake; `What.ItemSpawner` in the entities. See "Vaults" and "Trial spawners" |
| Placing and using blocks | `building.blood` | `UseItemOn` and `UseItem` in `Game.handle`; what players do with their hands goes through `pkg/blocks` |
| Redstone, fluids, block ticks, weather on blocks | `block_ticks.blood`, `redstone_saves.blood`, `growing.blood`, `notes.blood` | `Game` is the `Level` of `pkg/blocks`; `ChunkStore` keeps the `Rules` and saves their ticks with each chunk; two calls in step 2 |
| Items on the ground, other entities | `entities.blood`, `dropped.blood`, `entity_saves.blood` | A field on `Game` for the entities, one call in step 2; `tracking.blood` shows them to players |
| Item frames, paintings | `hanging.blood` | `What.Hanging` in the entities; `Game.hang_item` in `building.blood`, `Game.use_on_entity` and `Game.attack` for clicks |
| Names from tags and eggs | `names.blood` | `Entity.name`; `Game.use_on_entity`, and `Entity.name_data` in `tracking.blood` |
| Fishing | `fishing.blood`, `pkg/loot` | `What.Bobber` in the entities and `Player.hook`; `Game.use_rod` in `using.blood` |
| Cobwebs, bushes, powder snow, honey, bubbles | `clingy.blood`, `hazards.blood` | `Game.feel_blocks` after every move of an entity; `Body.held` slows the next one. Players' own clients do this for them, so the server only ends their falls and lets thorns prick |
| Armor stands | `stands.blood` | `What.Stand` in the entities; `Game.set_up_stand` in `building.blood`, `Game.use_on_entity`, `Game.hurt` and `Game.dress` for dispensers |
| Explosions, TNT, falling blocks | `explosions.blood`, `loose_blocks.blood` | `What.Tnt` and `What.Falling` in the entities, and effects of `pkg/blocks` |
| Arrows, bows, thrown items, tridents | `projectiles.blood`, `arrows.blood`, `bows.blood`, `thrown.blood`, `tridents.blood` | `What.Arrow` and `What.Thrown` in the entities; `Game.use_item` and `Game.release_item` in `using.blood` |
| Brushes, horns, spyglasses, compasses, debug sticks | `brushes.blood`, `horns.blood`, `compasses.blood`, `debug_sticks.blood` | `Game.use_item` in `using.blood` and what goes on while an item is in use, clicks on blocks in `building.blood` and `mining.blood`, and suspicious blocks in `container_saves.blood` |
| Lightning | `lightning.blood` | `What.Bolt` in the entities; `Game.tick_thunder` in step 2 after the blocks |
| Status effects, potions | `effects.blood`, `splashes.blood`, `command_effect.blood` | `Vitals.effects` and `Mob.effects`, `What.Cloud` in the entities; `Game.show_attributes` before the packets go out |
| Attributes | `attributes.blood`, `effects.blood` | `Vitals.attributes` and `Mob.attributes` for what `/attribute` changed; `Player.modifiers_of` collects it with what items and effects do. `scale` also changes the body's size, and is the only attribute of a player that others hear of |
| Data packs, functions | `packs.blood`, `functions.blood`, `pkg/command/script.blood` | The disk task reads `datapacks` and sends `PacksLoaded`; `game.runs` holds the functions and those that run; one call in step 2. Functions and their tags, loot tables, item modifiers, predicates, numbers, structure files and the tags of blocks, items, entities and the like count so far, and vanilla's own data stays built in. `add_pack_worldgen` reads pools, processors, features, structures, their sets, biomes, dimensions, noises and the tags of biomes and structures once at the start, as vanilla does. It runs before the terrain generators are made, so new chunks and `/locate` know them too. New chunks use the structure files that packs had at the start |
| Beds, sleeping, respawn points and anchors | `sleep.blood`, `respawn.blood`, `start_places.blood` | `Posture.bed` and `Player.respawn`; one call in step 2 before time moves on. `Game.go_home` takes someone back to life, or home from the End, once the chunks there are loaded |
| Mobs | `mobs.blood`, `minds.blood`, `walking.blood`, `species.blood`, `eggs.blood`, `creepers.blood`, `archers.blood`, `husbandry.blood`, `pets.blood`, `wolves.blood`, `cats.blood`, `parrots.blood`, `horses.blood`, `llamas.blood`, `camels.blood`, `happy_ghasts.blood`, `goats.blood`, `breezes.blood`, `allays.blood`, `porters.blood`, `spawning.blood` | `What.Mob` in the entities; `Game.tick_entities` calls `Game.tick_mob`, and `Game.spawn_mobs` runs before it |
| Mobs that come in groups | `patrols.blood`, `pillagers.blood`, `spells.blood`, `fangs.blood`, `vexes.blood`, `ravagers.blood`, `raids.blood`, `raiders.blood`, `sieges.blood` | `Game.raids` and `Game.tick_raids`; `Mob.band`, `Mob.magic` and `Mob.rampage` hold what each does. Captains leave ominous bottles, and `trial_spawners.blood` holds the omens |
| Zombies and their kin | `hordes.blood`, `doors.blood`, `cures.blood`, `drowned.blood`, `freezing.blood` | `Game.become` in `lightning.blood` turns one kind of mob into another; `Game.change_into` also keeps its gear |
| Villagers and traders | `villagers.blood`, `shops.blood`, `points.blood`, `belongings.blood`, `routines.blood`, `farming.blood`, `company.blood`, `pouches.blood`, `wanderers.blood` | `Mob.shop`, `Mob.routine` and `Mob.farming`; what they sell comes from `pkg/trading` |
| Other mobs | `golems.blood`, `tribes.blood`, `piglins.blood`, `hoglins.blood`, `striders.blood`, `spawners.blood`, `phantoms.blood`, `guardians.blood`, `foxes.blood`, `vermin.blood`, `bullets.blood`, `shulkers.blood`, `gaits.blood`, `gear.blood`, `lancers.blood`, `livestock.blood`, `mooshrooms.blood` | `Game.tick_mob` calls what is special about a kind |
| Riding, saddles and leads | `riding.blood`, `steering.blood`, `jockeys.blood`, `barding.blood`, `bags.blood`, `leads.blood` | `Entity.riders`, `Player.vehicle`, `Entity.leash` and `Mob.gear`; `Game.interact` in `husbandry.blood` for clicks, `Game.tick_riders` for those who get off, and dispensers |
| Health, hunger, combat, death | `vitals.blood`, `combat.blood`, `shields.blood`, `enchantments.blood`, `maces.blood`, `spears.blood`, `boots.blood`, `hazards.blood`, `using.blood`, `death.blood` | `Player.vitals`, `Game.tick_players` in step 2, and the packets for attacks, eating and respawning |

- A system keeps its state in one struct of its own, in one field of `Game`, and defines its methods
  on `Game` in its own file. Rules worth testing alone, such as redstone power or path finding, go in
  a package without I/O under `pkg/`.
- Change blocks with `game.change_block`, `place_state` or `destroy_block`, so that everything around
  reacts. For anything else in `blocks.Rules`, take them with `game.chunks.lend_rules()` and give them
  back with `game.finish_rules`, which also does what they asked for. Only the rules themselves use
  `ChunkStore.set_block`, which records what to tell players and to encode again.
- Build a packet once with `game.packets()` and append it to everyone who needs it. For what happens
  to an entity, `send_to_watchers` does that.
- New packets go in `pkg/protocol`: clientbound ones as methods of `Packets`, in a file per subject.
- What has to survive a restart goes in the save. A field of a chunk goes through `ChunkSystems` in
  `chunks.blood`, one of a player through `Player.restore` and `Player.to_saved`, and one of the world
  through `WorldState`.
- Nothing in a tick may wait. Hand slow work to the workers as a `ChunkJob`.

### Dimensions

`game.chunks`, `game.entities` and `game.border` belong to the dimension that the game works on,
`game.here`. So most rules need not know that there are several.

- `game.enter(dimension)` turns to another one. It swaps a few fields and costs next to nothing.
  Whoever does it in the middle of something turns back afterwards. Packets of a player are handled in
  their dimension; the console and new work start in the overworld.
- `game.players` holds everyone. `player.is_here` says whether they are in the dimension that the game
  works on, and `is_present`, `is_active` and `has_chunk` include that. A loop over the players that is about
  a place has to ask one of them.
- `Source.dimension` is where a command runs. Selectors look in every dimension, so whatever acts on a target
  calls `Game.visit` first.
- `Game.cross` moves a player over. Positions, packets and windows are up to its caller.
- Jobs and results of the workers and the disk name their dimension, and `Vec`s with something for each
  dimension go by `Dimension.index`.
- Ask `game.here.height()` for the lowest and highest blocks, and `game.is_raining()` for the weather.
- `Game.travel` takes a living player to a place in another dimension, packets and all. The place must be
  loaded, so whoever sends them starts a `Journey` with `Game.set_out`: it keeps the chunks at the other
  end loaded over the next ticks, and then finds or builds the exit.
- `game.chunks.portals` knows the blocks of Nether portals in every chunk that was loaded or searched. A
  worker searches saved chunks for them; nobody loads 289 chunks to find a portal.
- An entity that crosses is saved and woken again on the other side, with a new id and the same UUID. What
  its save leaves out is lost on the way, except who shot it. Until the other end is ready it waits in its
  portal, where nothing else happens to it (`passage.is_leaving`).
- `Game.keep_loaded` keeps the land around an exit loaded for 15 seconds after an arrival, as vanilla does.
- An End gateway is a journey within the End. Its exit is searched for once and saved in its block entity.
- `player.in_credits` means that they watch the end of the game: they are in no dimension until their
  client asks to come back, and `is_here` is false.

### The dragon fight

- `DragonFight` is what the End knows about its fight: whether the dragon was beaten, where the exit portal
  is, which gateways are left to open, and how far a summoning has come. It is saved as vanilla does, in
  `minecraft:ender_dragon_fight`. A world without it is searched for a portal and a dragon first.
- The dragon is a mob without the usual mind and legs: `Dragon` in `game.entities.dragons` has its phase,
  its target and the crystal that heals it. `dragon_phases.blood` decides, `dragon.blood` moves and bites.
- Players hit its parts, not the dragon. Each has an entity id after the dragon's own, which nothing else may
  use. `Game.kind_of` and `Game.target_box` know them.
- Terrain says where the pillars, the portal and the gateways are (`pkg/terrain/end.blood`), so what a
  summoning builds equals what the world began with.
