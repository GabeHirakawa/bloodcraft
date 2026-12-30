# Plugins

A plugin adds commands, answers what players do and changes the world, without a change to the server. It is a
[WebAssembly](https://webassembly.org) module, so it can be written in Blood and in most other languages. It has
its own memory, cannot open files or connections, and cannot take the server down with it: one that crashes, or
works on one event for longer than a second, is turned off, and the console says why.

Plugins for Bukkit, Spigot and Paper do not run. They are Java programs.

A server without plugins loses nothing: it opens no library, and looks at one number where an event would be.

## Install plugins

Plugins need Linux and the library of [Wasmtime 48](https://github.com/bytecodealliance/wasmtime), about 31 MB.

1. Make a folder `plugins` where the server runs, next to `server.properties`.
2. Put the library there: `tools/wasmtime/download.sh plugins`, or take `lib/libwasmtime.so` out of
   `wasmtime-v48.0.12-x86_64-linux-c-api.tar.xz` from its [release](https://github.com/bytecodealliance/wasmtime/releases/tag/v48.0.12).
3. Put `NAME.wasm` of each plugin there, and restart the server.

`/plugins` lists them. What a plugin saves is in `plugins/NAME/`, where its settings are too. Plugins read those
files when the server starts, and the server writes them while it runs, so stop it before you edit them.

A plugin can run every command, as the console can. Only install those that you trust with your world.

## Write one

[`examples/homes`](../examples/homes/homes.blood) adds commands and saves data. [`examples/keeper`](../examples/keeper/keeper.blood)
refuses what players do and changes what they say. In short:

```blood
namespace greeter

pub struct Greeter { priv greeted: u32 }

priv fn start() -> Greeter needs { plugin.Server } {
    plugin.listen([.Join])
    Greeter { greeted: 0 }
}

priv fn Greeter.react(mut greeter: Greeter, event: plugin_wire.Event) -> plugin_wire.Verdict needs { plugin.Server } {
    if event is .Join { who } {
        greeter.greeted += 1
        plugin.tell(who.id, "Welcome, ${who.name}! You are visitor ${greeter.greeted} today.")
    }
    .Allow
}

@export("bloodcraft_handle")
pub fn handle(len: u32) -> u32 {
    provide { plugin.Server } { plugin.run<Greeter>(len, start, Greeter.react) }
}
```

`package.blood` needs `ffi: Ffi { symbols: ["bloodcraft_handle"] }` and the packages `plugin`, with `allow_ffi: true`, and
`plugin_wire`. `tools/plugins/build.sh PACKAGE plugins/NAME.wasm` compiles it.

[`pkg/plugin/server.blood`](../pkg/plugin/server.blood) has everything that a plugin can ask of the server, and `Event` in
[`pkg/plugin_wire/wire.blood`](../pkg/plugin_wire/wire.blood) every event. Things to know:

- The struct lives as long as the server runs. Save what should last longer.
- Commands can be added only at the start.
- `Chat`, `Break`, `UseBlock`, `UseItem` and `Touch` come before they happen, and `.Refuse` stops them. `Touch` covers blows
  and stabs against players too, but not whom a sword sweeps along, a charge with a lowered spear (that is `UseItem`) or
  what is shot. Everything else has happened when a plugin hears of it. Damage cannot be refused yet.
- Plugins hear an event in the order of their names. Once one refuses, the others do not hear of it.
- What players are about to do comes one by one, each after the one before it happened. Only a stab sends a `Touch` for
  everyone on the spear before it hits any of them. The news of a tick come at its end.
- `run_command` does what no function here does. Its answer is empty for commands that have to wait, such as `/locate`.
- The server waits for plugins. Each event costs a few millionths of a second and whatever the plugin does, so keep
  the 50 milliseconds of a tick in mind, and listen only to what you need.

## Packets

A plugin can also stand between the server and its clients, and see, change, hold back or add packets, from the first one
of a connection on. That is what plugins on Paper do with ProtocolLib, and how ViaVersion lets older clients in. It runs
beside the network instead of in the game, so such a plugin has two halves, with a memory each:

- The half in the game calls `plugin.filter_packets()` when it starts. The server then starts the module a second time.
- The half beside the network is what `bloodcraft_packet` exports, with `plugin.filter`. It hears `PacketEvent`s and can ask
  for what is in [`pkg/plugin/filtering.blood`](../pkg/plugin/filtering.blood).
- They send each other notes: `plugin.tell_filter` and `plugin.tell_game`.

Two plugins show it: [`examples/quiet`](../examples/quiet/quiet.blood) keeps sounds from players who ask for that, and
[`examples/older`](../examples/older/translator.blood) translates for a client with another login, other packet numbers and
fewer blocks. `package.blood` lists `bloodcraft_packet` among the `symbols` too. Things to know:

- A plugin sees only what it asks for with `plugin.watch`, for each connection, direction and phase. Everything else goes by
  at full speed, so do not watch for chunks or moves without need.
- Packets come as bytes, uncompressed and decrypted, with the id first. `plugin.PacketReader` and `plugin.PacketWriter` know the
  usual fields. Plugins in this repository can use the packet ids of `pkg/protocol`.
- What `plugin.send` sends goes out before the packet that the plugin handles. To send something after it, send that one
  too and return `.Drop`. Packets the other way, and all that a plugin asks for after one, go once everything before them
  has arrived.
- Plugins stand in the order of their names, the first next to the server and the last next to the clients. A plugin that
  translates belongs last, so that the others see packets of this version: call it `zz_older.wasm`.
- For clients that log in another way, `plugin.compress` and `plugin.encrypt` say from when on the client does so,
  `plugin.claim` asks Mojang about a player, and `plugin.vouch` tells the server who it is. The server believes that, also in
  online mode, so a plugin that vouches has to be sure.
- What a plugin changes here, the game does not know. If it hides a block, a player can still walk into it.

## Players from elsewhere

The half beside the network can let players in who have no connection to the server and do not speak its protocol, as Geyser
does for the Bedrock edition. [`examples/doorway`](../examples/doorway/guests.blood) shows it with guests who send lines of
text:

- `plugin.listen_at` opens a port of the plugin's own for datagrams (UDP), which come as `Datagram`. `plugin.send_datagram`
  answers.
- `plugin.connect` makes a connection whose client is the plugin. It says all that a client has to, from the handshake on,
  with `plugin.send` and `.ToServer`, and gets every packet for the client as `Packet`, without watching. Other plugins see
  and filter these packets like anyone's.
- `plugin.vouch` tells the server who it is, before the plugin says `hello` for them. Check first that it is true.
- `plugin.tick_every` gives the plugin a clock, for what has to be sent again and for guests who fell silent.
- `plugin.close` ends a connection, this kind or any other.

The server ends such connections for the same reasons as all others, such as a `keep_alive` without an answer.

## Other languages

The module exports its memory as `memory`, and a function:

- `bloodcraft_handle(length: i32) -> i32` handles an event of so many bytes. It returns 0 to allow it, 1 to refuse it,
  or 2 to change the text of a chat message.

One that filters packets exports `bloodcraft_packet(length: i32) -> i32` too. It returns 0 to let the packet pass, 1 to drop it
or 2 to replace it. A second instance of the module runs it.

It imports from the module `env` what it needs of:

- `bloodcraft_ask(pointer: i32, length: i32) -> i32` sends a request and returns the length of the reply.
- `bloodcraft_take(pointer: i32, room: i32)` copies the event, or after `bloodcraft_ask` the reply, to this place.
  Take the event before the first request.
- `bloodcraft_answer(pointer: i32, length: i32)` gives the new text before `bloodcraft_handle` returns 2.
- `bloodcraft_keep(number: i64)` and `bloodcraft_kept() -> i64` hold a number between events, for languages without
  global variables.

No other imports exist, so compile without WASI, as Rust does for `wasm32-unknown-unknown`.

Events, requests and replies start with a byte that says which one it is. Fields follow without gaps:

| Field | Bytes |
|---|---|
| `u8`, `u32`, `i32`, `f64` | little-endian |
| `bool` | one byte, 0 or 1 |
| `text`, `bytes` | the length in bytes as `u32`, then UTF-8 or the bytes |
| `uuid` | 16 bytes, in the order in which it is written |
| `person` | `uuid`, name as `text` |
| `person?` | `bool`, and if it is 1 a `person` |
| `place` | dimension as `text`, x, y and z as `i32` |

| Event | Byte | Fields |
|---|---|---|
| Start | 0 | version of this format as `u32`, now 1 |
| Stop | 1 | |
| Command | 2 | by `person?`, name `text`, rest `text` |
| Timer | 3 | token `u32` |
| Tick | 4 | |
| Join, Leave | 5, 6 | who `person` |
| Chat | 7 | who `person`, text `text` |
| Break, Place | 8, 9 | who `person`, at `place`, block `text` |
| UseBlock | 10 | who `person`, at `place`, side `text`, block `text`, item `text` |
| UseItem | 11 | who `person`, item `text` |
| Touch | 12 | who `person`, target `uuid`, kind `text`, attacks `bool` |
| Hurt | 13 | who `person`, amount `f64`, cause `text`, by `person?` |
| Death | 14 | who `person`, cause `text`, by `person?` |
| Note | 15 | from the other half: the rest of the event |

| Request | Byte | Fields | Reply |
|---|---|---|---|
| Listen | 0 | topics `u32`: bit 4 for Tick, and so on by the bytes above | Done |
| AddCommand | 1 | name `text`, permission level `u8` | Done |
| Log | 2 | line `text` | Done |
| Tell | 3 | who `uuid`, text `text`, is_markup `bool` (written as for `/tellraw`) | Done, Missing |
| Announce | 4 | text `text`, is_markup `bool` | Done |
| Run | 5 | line `text` | Ran |
| Wait | 6 | ticks `u32`, token `u32` | Done |
| Players | 7 | | Players |
| Look | 8 | who `uuid` | Player, Missing |
| GetBlock | 9 | at `place` | Block, Missing |
| Load | 10 | name `text` | File, Missing |
| Save | 11 | name `text`, bytes `bytes` | Done |
| FilterPackets | 12 | | Done |
| Note | 13 | for the other half: the rest of the request | Done |

| Reply | Byte | Fields |
|---|---|---|
| Done | 0 | |
| Refused | 1 | why `text`. Every request may get it |
| Missing | 2 | |
| Players | 3 | count `u32`, then each `person` |
| Player | 4 | who `person`, dimension `text`, x, y, z, yaw, pitch and health as `f64`, food `u32`, mode `text`, level `u8` |
| Block | 5 | block `text` |
| File | 6 | bytes `bytes` |
| Ran | 7 | output `text` |
| Connected | 8 | connection `u64` |

The half that filters packets has events and requests of its own. A `way` is a `bool`, 1 for packets to the server. A
`phase` is a `u8`: Handshake, Status, Login, Configuration, Play. An `account` is a `person`, a count as `u32` and as many
properties: name `text`, value `text`, and a `bool` that says whether a signature follows as `text`.

| Event | Byte | Fields |
|---|---|---|
| Start | 0 | version of this format as `u32` |
| Opened | 1 | connection `u64`, address `text`, empty if unknown |
| Named | 2 | connection `u64`, who `person` |
| Packet | 3 | connection `u64`, `way`, `phase`, then the packet |
| Closed | 4 | connection `u64` |
| Note | 5 | the rest of the event |
| Claimed | 6 | connection `u64`, a `bool`, and if it is 1 an `account` |
| Datagram | 7 | sender `text`, such as `10.0.0.1:19132`, then the datagram |
| Tick | 8 | |

| Request | Byte | Fields | Reply |
|---|---|---|---|
| Watch | 0 | connection `u64`, `way`, `phase`, 256 bits for the ids as four `u64` | Done, Missing |
| Send | 1 | connection `u64`, `way`, then the packet | Done, Missing |
| Note | 2 | the rest of the request | Done |
| Log | 3 | line `text` | Done |
| Compress | 4 | connection `u64`, `bool` | Done, Missing |
| Encrypt | 5 | connection `u64`, key `bytes` | Done, Missing |
| Claim | 6 | connection `u64`, name `text`, hash `text` | Done, Missing |
| Vouch | 7 | connection `u64`, `account` | Done, Missing |
| Random | 8 | count `u32` | File |
| Listen | 9 | address `text`, such as `0.0.0.0:19132` | Done |
| Tell | 10 | receiver `text`, then the datagram | Done |
| Connect | 11 | address of the player `text` | Connected |
| Close | 12 | connection `u64` | Done, Missing |
| Tick | 13 | milliseconds `u32` | Done |

Ignore events that you do not know: newer servers send more, but only to plugins that ask for them.

## Limits

| | |
|---|---|
| Memory of a plugin | 256 MB |
| Time for an event | 1 second, 10 for the start |
| Saved files | 256 files, 16 MB each, 64 MB together |
| File names | `a-z`, `A-Z`, `0-9`, `_`, `-` and `.`, up to 64 characters, no dot at the start |
| Command names | `a-z`, `0-9`, `_` and `-`, up to 32 characters |
