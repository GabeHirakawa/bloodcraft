# Players

Headless Minecraft 26.4.1 clients that join a server over the network and check what a player would
see. They run against this server and against Mojang's. They read and write packets by themselves and
share no networking code with the server, on purpose: a misreading of the protocol in `pkg/protocol`
cannot hide here. Only the names and numbers of blocks, items and entities come from `pkg/gamedata`,
and a wrong one fails on Mojang's server.

## Run them

```sh
blood build players.main -o /tmp/players
/tmp/players operators DIRECTORY_OF_THE_SERVER   # before the server starts
/tmp/players pack DIRECTORY_OF_THE_SERVER        # the data pack of some scenarios, for the world called world
echo spawn-protection=0 > DIRECTORY_OF_THE_SERVER/server.properties
bloodcraft 127.0.0.1:25565 --offline --world DIRECTORY_OF_THE_SERVER/world
/tmp/players 127.0.0.1:25565
/tmp/players 127.0.0.1:25565 --only join --only chunks
/tmp/players 127.0.0.1:25566 --survival          # for a server that runs with --survival
/tmp/players 127.0.0.1:25565 --part 2/3          # the second third of the scenarios
/tmp/players 127.0.0.1:25565 --jar none          # for a Bloodcraft without --server-jar, see below
/tmp/players list
```

[`run.sh`](run.sh) does all of it: it starts a server for each part and one for survival mode, plays
every scenario at once, and leaves the logs in the directory that you name. CI runs all of it on `main`
after each merge, half (`1/2` and `2/2` as the last argument) on each of two machines, and with `--short` on
pull requests, where it plays a few basic ones and restarts the server in between.

```sh
apps/players/run.sh /tmp/players bloodcraft /tmp/play
```

Bloodcraft has vanilla's structures only if it runs with Mojang's `server.jar`. Set `SERVER_JAR` to that file,
and `run.sh` starts one more server for the scenarios that need them. It plays those with `--jar only`, and the
others with `--jar none`. Without the option, `players` plays them all.

`operators` makes two players operators: the one in the scenarios about commands, and the caretaker,
who removes every item and animal after each scenario. `pack` writes the data pack that the scenarios whose name
begins with `pack_` build from.

[`official.sh`](official.sh) plays on Mojang's own server, which checks the players themselves. It
downloads the server into the directory that you name (keep that outside the repository), and needs
Java 25 and your acceptance of the [Minecraft EULA](https://aka.ms/MinecraftEULA). What follows the port
goes to the players:

```sh
apps/players/official.sh --accept-eula /tmp/players /tmp/official normal 25570 --only join
```

CI does this when the players change, and once a day, in several jobs with `--part`.

**A new or changed scenario must pass on Mojang's server before it may fail Bloodcraft.** Try both `flat`
and `normal`, and `flat` with `--survival` if it needs survival mode.

[`plugins.sh`](plugins.sh) puts the plugins of [`examples`](../../examples) on a server and plays the scenario about
them, which a run without `--only` leaves out:

```sh
apps/players/plugins.sh /tmp/players bloodcraft /tmp/play
```

## Write a scenario

A scenario is a function in a file of its feature, such as `scenarios_pets.blood`. Give a new feature a
new file. Then add its name to `Scenario` in `scenarios.blood` and its call to `Scenario.play`, both by the
alphabet, so that two changes that add scenarios rarely touch the same lines. If it needs survival mode,
name it in `Scenario.mode` too, and in `Scenario.needs_jar` if it needs vanilla's own structures or features.

```blood
/// A placed block shows up for another player.
priv fn block_shows(mut stage: Stage) needs { Outside } fails { Trouble } {
    let witness = stage.join("witness")?
    let builder = stage.join("builder")?
    let ground = stage.players[builder].building_site()?
    stage.players[builder].hold(gamedata.item.STONE)
    let _ = stage.players[builder].place_on(ground)
    stage.wait(witness, "the stone") { player => player.sees(gamedata.state.STONE, above(ground)) }?
}
```

- `stage.join` brings in a player and answers their number. `stage.join_as(OPERATOR)` brings in the one
  who may use every command. Everyone leaves by themselves when the scenario ends.
- `stage.players[who]` is what that player was shown, and has a method for each thing that they can do.
- Nothing happens between two waits: players read, answer and move only while the scenario waits. Use
  `stage.wait` for something that has to hold, `stage.find` for something to get hold of, and
  `stage.settle` only to see that something does not happen.
- `stage.clearing` finds level ground, and `stage.fly_to` goes there over trees and hills. Do not count
  on the ground at the spawn position.
- `stage.workshop` flies to level ground far from the others, for scenarios that leave holes. `stage.put`
  places a block, and `Stage.clear`, `open_window` and `expect_slots` in `windows.blood` are for items.
  `stage.pen` keeps an animal from running off, which it does on natural terrain.
  `stack(gamedata.item.STONE, 5)` is a stack, and `Stack { damage: 3, ..stack(item) }` one with more to it.
- A packet that no scenario has needed goes unread. To read it, add it to `Player.see_play` in
  `play.blood`, and read all of it.

## What counts as a failure

Players are as strict as the real client. Bytes left over after a packet, an unknown packet id, a block
state that does not exist or a chunk section with the wrong number of blocks ends the connection and
fails the scenario, and the message names the packet.

## Update to a new Minecraft version

Change `PROTOCOL_VERSION` in `player.blood`, and write the packet ids again from the report that
`tools/extract/run.sh` leaves in its work directory:

```sh
/tmp/players packet-ids WORK/generated/reports/packets.json > apps/players/generated_ids.blood
```
