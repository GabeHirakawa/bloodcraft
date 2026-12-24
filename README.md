# Bloodcraft

A Minecraft Java Edition server written in [Blood](https://github.com/anomalyco/blood).

Target: Minecraft 26.4.1 (protocol 779, data version 5141). Work in progress.

Not an official Minecraft product. Not approved by or associated with Mojang or Microsoft.

## Download

Each change that passes the tests is published as a program for Linux on x86-64 and arm64:

```sh
curl -fsSL -o bloodcraft https://github.com/GabeHirakawa/bloodcraft/releases/latest/download/bloodcraft-linux-$(uname -m)
chmod +x bloodcraft
./bloodcraft 0.0.0.0:25565
```

It needs glibc 2.36 or later, such as in Debian 12 or Ubuntu 24.04, the package `ca-certificates`, and a
processor with AVX2 (x86-64-v3) or ARMv8.2. `SHA256SUMS` in each
[release](https://github.com/GabeHirakawa/bloodcraft/releases) has the checksums.

## Build and run

You need Linux x86-64 or arm64, or macOS 15+ on Apple Silicon, with Clang 16 or later.

```sh
curl -fsSLO https://raw.githubusercontent.com/anomalyco/blood/v0.0.19/tools/install/install.sh
sh install.sh --version 0.0.19
export PATH="$HOME/.blood/bin:$PATH"

git clone https://github.com/GabeHirakawa/bloodcraft.git
cd bloodcraft
blood pkg fetch
blood build bloodcraft.main --release -o bloodcraft
./bloodcraft 0.0.0.0:25565
```

The first build needs about 7 GB of free memory. It took four minutes on four cores. The result is one
file of about 15 MB, which you can copy to another machine with the same system.

The address is optional. The server accepts players once it prints this line, on standard error:

```
bloodcraft: Minecraft 26.4.1 server on 0.0.0.0:25565
```

## What works

You can play the game from the first tree to the dragon and the wither, in survival or creative mode:

- **Creatures:** every animal and monster of the game, with taming, riding, breeding, villagers who work and
  trade, raids and patrols.
- **Blocks and items:** crafting, enchanting, brewing, redstone, fluids, farming, fishing, beacons, sculk,
  trial chambers, elytra and fireworks.
- **Worlds:** the Overworld, the Nether and the End, with the original's terrain and structures if you give
  the server Mojang's data (see below).
- **For operators and map makers:** commands, functions, command, structure and jigsaw blocks,
  advancements, statistics, scoreboards, and data packs that change loot, tags, biomes and terrain.
- **For server owners:** whitelist, bans, RCON, server queries, spawn protection, resource packs and signed
  chat.

What it does is compared with the official server, but details still differ and there will be bugs. The
known limits:

- Plugins and mods for other servers, such as Paper's or Fabric's, do not run here.
- Data packs cannot add dimensions beyond the game's three. Tags that they change do not reach the rules
  built into the server, and `/datapack` cannot turn the game's own data off.
- The original's profiling commands `/perf`, `/jfr` and `/debug` do not exist.
- Some of the original's settings in `server.properties`, such as `hardcore`, `simulation-distance`, `allow-flight` and
  `generate-structures`, have no effect.

## Worlds and settings

The world is saved in the directory `world`, or in the one that `--world` names, in Minecraft's own
format: the official server of the same version can open it, and Bloodcraft can open its worlds. What
players carry is saved with it. Stop the server with Ctrl-C or SIGTERM, so that it saves everything.

The world is flat unless you give the server what it needs to make vanilla's terrain: the
`server.jar` of the same version from [minecraft.net](https://www.minecraft.net/download/server). It
is only read, never run. The same seed gives the same land, caves, ores, plants and trees as in
vanilla, and the same villages, outposts, ancient cities, trial chambers, trail ruins, camps, igloos,
shipwrecks, ocean ruins, buried treasure, ruined portals, mineshafts, desert and jungle
temples, swamp huts, ocean monuments, woodland mansions, strongholds, Nether fortresses and end
cities.

```sh
./bloodcraft 0.0.0.0:25565 --server-jar server.jar --seed 2026
```

Options win over `server.properties`, which the server reads where it starts and writes there if it is
missing. That file lists every setting that it knows, under the original's names. `ops.json`,
`whitelist.json`, `banned-players.json` and `banned-ips.json` have the original's format too, so you can
copy them over.

Type commands in the server's terminal, without the slash. `op NAME` makes a player an operator, who
can then use commands in the game. `stop` saves the world and ends the server. To copy a world in use,
type `save-off` and `save-all` first and `save-on` afterwards.

As in the original, `enable-rcon` with an `rcon.password` lets programs run commands from outside, and
`enable-query` lets server lists ask who is playing. Both are off by default. RCON is not encrypted, so
don't open its port to the internet.

Once the server has an operator, only operators can build within 16 blocks of the spawn point in
the Overworld, as in the original. `spawn-protection=0` turns that off. `resource-pack` offers a
resource pack to everyone who joins, and `require-resource-pack` insists on it. `bug-report-link` puts a
link in the game's menu.

Without `--seed`, the server picks one and prints it. A world keeps the seed it began with, and a flat
world stays flat.

New players start in creative mode, or in survival with `--survival`.

Mojang's session server confirms every player's account, and connections are encrypted. `--offline`
turns both off and lets anyone join under any name, so use it only for tests and trusted networks.
`--session-server URL` asks another server. `--max-players N` changes how many can play at once, 100
unless you say otherwise. Blood's cryptography has had no security audit yet.

## Contributing

Read [AGENTS.md](AGENTS.md) for the workflow and [docs/architecture.md](docs/architecture.md) for the
package layout.

## What comes from Minecraft

The repository holds none of Mojang's jars, textures, sounds or data pack files. The tables in the
`generated` folders, such as block states, recipes and loot, are facts about the game that
[tools/extract](tools/extract/run.sh) read from the official server and wrote in a form of our own.

## License

[MIT](LICENSE). It covers this project's own code, not what belongs to Mojang.
