# Architecture

## Packages

A package may depend only on packages above it in this table.

| Package | Holds | I/O | Owner thread |
|---|---|---|---|
| `pkg/world` | Shared types: block state, biome, positions, sections, chunks, heightmaps, light | none | Let players join the server |
| `pkg/nbt` | NBT tree, reader and writer, with the nameless root the network uses | none | Save and load Minecraft worlds |
| `pkg/gamedata` | Generated tables: block states, items, entity types, registries, tags | none | Generate blocks, items and registries |
| `pkg/loot` | Loot tables and rolling them: what blocks, mobs, chests and fishing give | none | Generate blocks, items and registries |
| `pkg/terrain` | World generation: `(seed, ChunkPos) -> Chunk` | none | Generate natural Minecraft terrain |
| `pkg/anvil` | Region files, `level.dat`, player data | files | Save and load Minecraft worlds |
| `pkg/protocol` | Packets, framing, compression, encryption | none | Let players join the server |
| `apps/bloodcraft` | Sockets, login, the tick loop, game rules, configuration | all | Let players join the server |
| `apps/datagen` | Developer tool that writes the tables of `gamedata` and `loot` from extracted JSON | files | Generate blocks, items and registries |
| `tests/players` | Scripted Python clients that join a server and check what they see; [independent of `pkg/protocol`](../tests/players/README.md) | sockets | Test the server with automated players |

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
  fuel. `Recipe` lists crafting, cooking, stonecutting and smithing recipes, and `brew` answers for
  brewing stands. Matching a crafting grid is a game rule, so it is not here.
- `synced_registry(i)` lists the registries to send during configuration, in order.

`tools/extract/run.sh` rebuilds the tables: it downloads the official server, runs it only to read
its data, and hands the JSON to `apps/datagen`. For a new Minecraft version, change `version` there
and rerun it.

## Terrain

`pkg/terrain` makes the same chunks as vanilla for a seed. The numbers that shape them live in
Mojang's data pack, which we may not ship, so the app reads the files under
`data/minecraft/worldgen/` and hands them over: they are in the server's own jar, nested in the
`server.jar` that the operator downloads, at `META-INF/versions/<version>/server-<version>.jar`.

- Fill a `WorldgenData` with `add("noise/offset", json)`, then make one `WorldGenerator` for each
  dimension with `WorldGenerator.load`. It never changes, so workers can share it.
- Each worker keeps a `ChunkScratch` from `new_scratch` and passes it to `generate`. It caches the
  biomes of nearby chunks, so a worker is fastest on chunks next to each other.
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
- What this server does not understand is kept in a `rest` field and written back. A system that
  starts to understand a field takes it out of `rest`.

## Loot

`loot.Table.roll(event, random)` says what drops. The caller describes what happened in an
`Event`: the block as it was, the tool, the entity that died, who killed it, and so on. Conditions on
parts that are missing do not hold, so fill in all that the event has.

Each `Drop` is a stack that fits a slot, with `finishes` for the caller to apply in order. Those need
more than the tables know: choosing enchantments that suit an item, finding a structure for a map, or
copying components from a block entity.

## How the server runs

One game task owns every piece of mutable world state: chunks, players, entities. It runs 20 ticks a
second and never waits for a socket or a disk.

```text
sockets <-> network task <-> channels <-> game task <-> channels <-> workers
            framing,                      ticks,                     terrain, disk,
            compression,                  rules                      chunk encoding
            encryption
```

- The network task turns bytes into typed packets and hands them over in order. It drops a connection
  that breaks the protocol or stops reading.
- Workers get owned values and give back owned values. The game task installs a loaded chunk at the
  start of a tick.
- Game rules that later work adds (mobs, inventories, redstone, commands) are systems that the tick
  loop calls in a fixed order. They change the world only through the game state, which records what
  to tell each player.
