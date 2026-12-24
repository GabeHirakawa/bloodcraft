# Bloodcraft

A Minecraft Java Edition server written in [Blood](https://github.com/anomalyco/blood).

Target: Minecraft 26.4.1 (protocol 779, data version 5141). Early work in progress.

Not an official Minecraft product. Not approved by or associated with Mojang or Microsoft.

## Build and run

You need Linux x86-64 or arm64, or macOS 15+ on Apple Silicon, with Clang 16 or later.

```sh
curl -fsSLO https://raw.githubusercontent.com/anomalyco/blood/v0.0.19/tools/install/install.sh
sh install.sh --version 0.0.19
export PATH="$HOME/.blood/bin:$PATH"

blood test
blood build bloodcraft.main -o bloodcraft
./bloodcraft 0.0.0.0:25565
```

The address is optional. Players can join, move, chat, and break and place blocks in creative mode.

The world is saved in the directory `world`, or in the one that `--world` names, in Minecraft's own
format: the official server of the same version can open it, and Bloodcraft can open its worlds. What
players carry is not saved yet. Stop the server with Ctrl-C or SIGTERM, so that it saves everything.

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
missing. It understands the names and values of the original. `ops.json`, `whitelist.json`,
`banned-players.json` and `banned-ips.json` have the original's format too, so you can copy them over.

Type commands in the server's terminal, without the slash. `op NAME` makes a player an operator, who
can then use commands in the game. `stop` saves the world and ends the server. To copy a world in use,
type `save-off` and `save-all` first and `save-on` afterwards.

As in the original, `enable-rcon` with an `rcon.password` lets programs run commands from outside, and
`enable-query` lets server lists ask who is playing. Both are off by default. RCON is not encrypted, so
don't open its port to the internet.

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
