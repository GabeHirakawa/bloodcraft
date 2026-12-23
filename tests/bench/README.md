# Benchmark

Puts the same players on Bloodcraft, Mojang's server and [Paper](https://papermc.io), one server at a
time, and measures what each server costs and how well it keeps up.

```sh
python3 -m tests.bench /tmp/bench --accept-eula --out /tmp/crowd.json \
    --server bloodcraft --server vanilla --server paper --players 10,50,100,200 --rounds 3 \
    --server-cpus 0-2 --load-cpus 3
```

It needs Linux, Python 3.11, Blood, and Java 25 from `$JAVA_HOME` or the `PATH`. The jars are
downloaded into the directory you name; keep it outside the repository. `--accept-eula` says that you
accept the [Minecraft EULA](https://aka.ms/MinecraftEULA).

| Scenario | Options | What it stresses |
|---|---|---|
| Crowd | the defaults | Everyone walks within sight of everyone, so moves sent grow with the square of the players |
| Explore | `--roam 10000 --speed 1 --fly 100` | Everyone flies apart at 20 blocks a second into chunks that nobody has loaded |
| Natural | `--world normal --roam 10000 --speed 1 --fly 200 --players 1,5,20` | The same over natural terrain, which costs far more to generate |
| Stock | `--stock --world normal --fly 200` | Every server's own game rules on natural terrain: mobs, growth, weather |

## What is measured

- **`cores`**: processor time of the server over wall time. 1.0 is one core kept busy.
- **`tick_rate`**: how fast game time passes, from the clock that servers send players. 20 is full speed.
- **`response_ms`**: how long the game loop takes to answer a player who gives up breaking a block.
  Servers answer once a tick, so even an idle one takes about 25 ms on average and up to 50.
- **`loaded_s`**: from connecting until the last chunk of the first view arrives, when `new` players
  join at once.
- **`tick_ms`**: from `/tick query`, on the Java servers only.
- **`memory_mb`**: what the process holds. The Java servers get a fixed 4 GB heap and use most of it
  by design, so this is what they take from the machine, not what they need.

## What makes it fair, and what does not

All servers get the same cores, seed, view distance, compression threshold and bots, which take the
same walks. Unless `--stock` is given, `servers.py` turns off mobs, random ticks, weather, wandering
traders and the locator bar on all of them: Bloodcraft lacked these when the benchmark began. Java gets
time to compile before each measurement. Vanilla runs with no JVM flags but the heap size, and Paper
with the ones it recommends.

Use `--server paper-tuned` for the natural scenario. By default Paper generates chunks on half the
cores, and on one thread if there are three or fewer, so there it would lose for its settings rather
than its speed.

Add `--players 20 --warmup 45` to measure later in the flight, when players no longer share land. Paper
26.4.1 build 83, an alpha, then stops sending chunks with either setting. Say so instead of presenting
that as its speed.

What cannot be turned off, so that **the Java servers still do more**:

- they run their full chunk generator even for flat chunks, and their natural terrain has the
  structures that Bloodcraft still lacks;
- they check each move against blocks, let players push each other, and send footsteps;
- they keep the Nether and the End running.

Say so wherever the numbers are shown, and take a line out when Bloodcraft catches up.

A result only counts while the bots are not the limit. Check that `load_cores` stays below 0.8 and
`load_late_ms` below about 20, and add `--workers` and cores if not. Measure on a machine that does
nothing else.
