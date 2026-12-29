# Benchmark

Puts the same players on Bloodcraft, Mojang's server and [Paper](https://papermc.io), one server at a
time, and measures what each server costs and how well it keeps up.

```sh
python3 -m tests.bench /tmp/bench --accept-eula --out results.json --rounds 3 --server-cpus 0-2 --load-cpus 3
```

That plays the whole set, which takes about two hours. `results.txt` has the medians so far. `--scenario` and `--server` pick parts of it, and
`--players`, `--seconds` and `--warmup` make a run shorter.

It needs Linux, Python 3.11, Blood, and Java 25 from `$JAVA_HOME` or the `PATH`. The jars are
downloaded into the directory you name; keep it outside the repository. `--accept-eula` says that you
accept the [Minecraft EULA](https://aka.ms/MinecraftEULA).

On a machine without the repository, such as a rented server, this does all of it with the newest
release. It needs no root, stays in one folder, and goes on in the background:

```sh
curl -fsSL https://raw.githubusercontent.com/GabeHirakawa/bloodcraft/main/tests/bench/remote.sh | sh -s -- --accept-eula
```

`cores.py` picks four quiet cores for the server and two for the bots there, and says which programs and
containers keep the machine busy. It does not start then, unless you add `--anyway`.

| Scenario | What happens | What it stresses |
|---|---|---|
| `crowd` | Everyone walks within sight of everyone on flat land | Moves sent grow with the square of the players |
| `travel` | Everyone flies at 20 blocks a second over natural land that is on the disk | Loading, lighting and sending chunks |
| `frontier` | Everyone flies apart into natural land that nobody has seen | Making terrain |
| `herd` | Everyone hovers high above the same 500 mobs | Mobs that mostly stand still, since nobody is close, and telling players about them |
| `pasture` | Everyone walks among the same 500 mobs on flat land | Mobs that are awake: they wander, look around and get pushed |
| `everything` | Natural land from the disk, with every server's own game rules | All at once: mobs that spawn, growth, weather |

`travel`, `herd`, `pasture` and `everything` start from saved worlds, which `lands.py` has Mojang's server make the
first time, in a few minutes. Every server gets a copy, so they all load the same blocks and mobs.

## What is measured

- **`cores`**: processor time of the server over wall time. 1.0 is one core kept busy.
- **`tick_rate`**: how fast game time passes, from the clock that servers send players. 20 is full speed.
- **`response_ms`**: how long the game loop takes to answer a player who gives up breaking a block.
  Servers answer once a tick, so even an idle one takes about 25 ms on average and up to 50.
- **`loaded_s`**: from connecting until the last chunk of the first view arrives, when `new` players
  join at once.
- **`tick_ms`**: from `/tick query`, on the Java servers only.
- **`other_cores`**: what everything else on the machine used meanwhile. Distrust results where it is not near 0.
- **`entities`**: how many the overworld had after the measurement, besides players.
- **`memory_mb`**: what the process holds. The Java servers get a fixed 4 GB heap and use most of it
  by design, so this is what they take from the machine, not what they need.

## What makes it fair, and what does not

All servers get the same cores, seed, view distance, compression threshold and bots, which take the
same walks. Except in `everything`, `servers.py` turns off mobs that spawn, random ticks, weather,
wandering traders and the locator bar on all of them. Java gets time to compile before each
measurement. Vanilla runs with no JVM flags but the heap size, and Paper with the ones it recommends.

By default Paper generates chunks on half the cores, and on one thread if there are three or fewer, so
with natural terrain it would lose for its settings rather than its speed. `paper-tuned` gives it a
thread for each core. Show both.

Add `--players 20 --warmup 45` to `frontier` to measure later in the flight, when players no longer
share land. Paper 26.4.1 build 83, an alpha, then stops sending chunks with either setting. Say so
instead of presenting that as its speed.

What is still not the same:

- In `everything`, which mobs spawn is chance on every server, and the Java servers also count items and
  the like that they keep at the edge of the loaded land without running them. Compare `entities`, and
  rely on `pasture` for the cost of mobs.
- New flat land is not compared at all, since the Java servers run their full generator even for that.

Older results have more differences: Bloodcraft did not check moves against blocks, let players push
each other, send footsteps or have a locator bar, and before commit 8873c5f it ran no Nether or End. Up to build 1021 players hovered so high in
`everything` that no monsters appeared on any server.

Say so wherever the numbers are shown, and take a line out when Bloodcraft catches up.

A result only counts while the bots are not the limit. Check that `load_cores` stays below 0.8 and
`load_late_ms` below about 20, and add `--workers` and cores if not. Measure on a machine that does
nothing else.
