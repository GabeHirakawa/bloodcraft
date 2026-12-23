# Bloodcraft

A Minecraft Java Edition server written in [Blood](https://github.com/anomalyco/blood).

Target: Minecraft 26.4.1 (protocol 779, data version 5141). Early work in progress.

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

The address is optional. Players can join, move, chat, and break and place blocks in creative mode on
a flat world. Nothing is saved.

Mojang's session server confirms every player's account, and connections are encrypted. `--offline`
turns both off and lets anyone join under any name, so use it only for tests and trusted networks.
`--session-server URL` asks another server. `--max-players N` changes how many can play at once, 100
unless you say otherwise. Blood's cryptography has had no security audit yet.

## Contributing

Read [AGENTS.md](AGENTS.md) for the workflow and [docs/architecture.md](docs/architecture.md) for the
package layout.

Bloodcraft is not an official Minecraft product and is not approved by or associated with Mojang or
Microsoft. The repository holds no Mojang code or assets.
