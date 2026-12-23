# What blocks do on the official server

`recorded/` holds what Mojang's 26.4.1 server did with the scenarios in `scenarios/`, block by block
and tick by tick. `traces_tests.blood` plays the same steps with `pkg/blocks` and compares every
change. Record again after changing a scenario:

```sh
tools/trace/run.sh --accept-eula   # needs Java 25; see the script
```

Each scenario starts with `scenario NAME` and has the ground to itself. Positions count from the
corner of its area, which is 16 by 8 by 16 blocks unless `size X Y Z` says otherwise. Steps happen
between ticks:

| Step | What happens |
|---|---|
| `put X Y Z STATE` | The block is there, without any reaction |
| `set X Y Z STATE` | The block appears, and its surroundings react, as with `/setblock` |
| `use X Y Z FACE ITEM CX CY CZ YAW PITCH [sneak]` | A player clicks the block's face at that spot, looking that way. `-` is an empty hand |
| `break X Y Z` | A player in creative mode breaks the block |
| `tick N` | N ticks pass |

A recording repeats the steps. Below each are the blocks it changed, as `= X Y Z STATE`, or
`@TICK X Y Z STATE` for a change during a tick, counted from the start of the scenario.

Random ticks and creatures are off, and blocks drop nothing.
