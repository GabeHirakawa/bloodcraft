# Test players

Headless Minecraft 26.4.1 clients that join a server over the network and check what a player would
see: the server list, login, registries, chunks, movement, chat, other players and block changes.

These scenarios are moving to Blood, in [`apps/players`](../../apps/players/README.md). Write new ones there if
its client can already read what they need.

CI runs them against Bloodcraft on every pull request. They need Python 3.11 or later and nothing else. They share no code with
the server on purpose: a misreading of the protocol in `pkg/protocol` cannot hide in the tests.

## Run them

Against a server that is already running, in offline mode, creative, without a whitelist. The first
line goes before the start of the server. It makes two players operators: the one in the scenarios
about commands, and the caretaker, who removes every item on the ground after each scenario.

```sh
python3 -m tests.players.operators DIRECTORY_OF_THE_SERVER
python3 -m tests.players 127.0.0.1:25565
python3 -m tests.players --only join --only chunks 127.0.0.1:25565
python3 -m tests.players --list
```

`--mode survival` runs the scenarios about health and combat, which need a server that puts new
players in survival (`bloodcraft --survival`).

Against Mojang's own server, which checks the players themselves. It downloads the server into the
directory you name (keep that outside the repository), and needs Java 25 and your acceptance of the
[Minecraft EULA](https://aka.ms/MinecraftEULA):

```sh
python3 -m tests.players.reference /tmp/reference run --accept-eula
```

Add `--mode survival` as above, or `--world normal` for natural terrain, whose mixed blocks and biomes a flat world never sends. CI
runs both whenever `tests/players` changes. **A new or changed scenario must pass on Mojang's
server before it may fail Bloodcraft.**

## What counts as a failure

Players are as strict as the real client. Bytes left over after a packet, an unknown packet id, a
block state that does not exist, or a chunk section with the wrong block count fails the scenario,
and the message names the packet. Packets that no scenario uses are counted but not decoded.

Not covered yet: online mode with encryption and Mojang accounts, most survival rules, mobs
that fight, and other dimensions.

## Updating to a new Minecraft version

Change the jar checksum in `reference.py` and the three version fields in `protocol.json`, then run
`python3 -m tests.players.reference /tmp/reference extract` and the scenarios. The extracted file
holds packet and registry ids only. Packet layouts live in `client.py`.
