# Events and commands

A plugin sleeps until something happens that it asked for. The server then calls its `react` with an event, and waits for
the answer.

## Listen

Ask for events with `plugin.listen`, usually at the start. Ask only for those that you need, because each one costs the
server a few millionths of a second and whatever your plugin does with it. This plugin costs nothing until its owner
writes a rule:

```blood
// Without rules it hears nothing, and costs nothing.
if !keeper.kept.is_empty() { plugin.listen([.Break]) }
if !keeper.hidden.is_empty() { plugin.listen([.Chat]) }
```

The [list of events](../../pkg/plugin_wire/wire.blood) says what each of them brings along.

## Refuse

Five events come before they happen: `Chat`, `Break`, `UseBlock`, `UseItem` and `Touch`. Answer `.Refuse`, and they don't
happen. Here only operators may break certain blocks:

```blood
.Break { who, block, .. } => {
    if !keeper.kept.contains(block.split("[")[0]) { return .Allow }
    if plugin.look(who.id) is .Some(condition) && condition.level >= 2 { return .Allow }
    plugin.tell(who.id, "This block stays.")
    .Refuse
}
```

For chat you can also answer `.Change { text }`, and everyone reads your text in place of the player's.

All other events have already happened when you hear of them, so the answer makes no difference. Damage cannot be refused
yet. To keep players from placing blocks, refuse `UseBlock`.

`Touch` covers clicks on entities, and blows and stabs, also against players. It does not cover whom a sword sweeps along,
a charge with a lowered spear (that is `UseItem`) or what is shot.

## Add commands

Add commands at the start. Later it is too late.

```blood
for name in ["sethome", "home", "homes", "delhome"] {
    plugin.add_command(name) catch { plugin.Refused { why } => plugin.log("no /$name: $why") }
}
```

They come to `react` as `.Command`, without listening. `rest` is what was typed after the name. `by` is `.None` if the
console or a command block ran it:

```blood
let .Command { by, name, rest } = event else { return .Allow }
let .Some(who) = by else {
    plugin.log("only players have homes")
    return .Allow
}
```

Everyone can use a command, unless you give it a permission level: `plugin.add_command("reset", 2)` is for operators.

## Change the world

`plugin.set_block`, `plugin.teleport` and `plugin.kick` do what they say. For all else there is `plugin.run_command`, which
runs any command as the console would, and returns what it answers:

```blood
let _ = plugin.run_command("execute in ${place[0]} run tp $owner ${std.text.join(place[1..place.len()].to_vec(), " ")}")
```

The answer is empty for commands that have to wait, such as `/locate`. The [list of functions](../../pkg/plugin/server.blood)
has everything that a plugin can ask of the server.

## Save data

What `react` changes in your struct lasts until the server stops. What should last longer goes into a file, in the plugin's own
folder `plugins/NAME/`:

```blood
priv fn Homes.keep(homes: Homes) needs { plugin.Server } {
    plugin.save_text(FILE, homes.text()) catch { plugin.Refused { why } => plugin.log("cannot save the homes: $why") }
}
```

Read it at the start with `plugin.load_text(FILE)`, which is `.None` the first time. Settings work the same way: the owner of
the server edits the file while the server is stopped.

## Wait

`plugin.wait(100, 1)` brings a `.Timer { token: 1 }` after 100 ticks, which are five seconds. For something that has to
happen all the time, listen to `.Tick`, which comes 20 times a second.

The server waits while your plugin works, and has 50 milliseconds for everything in a tick. A plugin that takes longer than
a second for one event is turned off.

## Several plugins

Plugins hear an event in the order of their file names. Once one refuses it, the others do not hear of it.

What players are about to do comes one by one, each after the one before it happened. Only a stab sends a `Touch` for everyone
on the spear before it hits any of them. The news of a tick come at its end.

## Test

Keep your rules apart from the calls to the server, and `blood test` can check them without a server, in a file such as
`homes_tests.blood`:

```blood
test "nobody has too many homes" {
    let homes = Homes.parse("junk\n")
    for i in 0..10 { assert homes.set("a", "h$i", "x").starts_with("Saved") }
    assert homes.set("a", "more", "x").contains("already")
    assert homes.set("b", "first", "x").starts_with("Saved")
}
```

A plugin that crashes does not take the server with it. It is turned off, and the console says why. `plugin.log` writes a line
there.

## Limits

| | |
|---|---|
| Memory of a plugin | 256 MB |
| Time for an event | 1 second, 10 for the start |
| Saved files | 256 files, 16 MB each, 64 MB together |
| File names | `a-z`, `A-Z`, `0-9`, `_`, `-` and `.`, up to 64 characters, no dot at the start |
| Command names | `a-z`, `0-9`, `_` and `-`, up to 32 characters |

Plugins cannot open files elsewhere, and cannot make web requests yet.
