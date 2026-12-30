# Packets

Most plugins don't need this page. But a plugin can also stand between the server and its clients, and see, change, hold back
or add packets, from the first one of a connection on. That is what plugins on Paper do with ProtocolLib, and how ViaVersion
lets older clients in.

```chain
server, quiet, zz_older, players
```

Plugins stand in the order of their file names, the first next to the server and the last next to the players. One that
translates for other versions belongs last, so that the others see packets of this version: call it `zz_older.wasm`.

## Two halves

Packets are handled beside the network, not in the game. So such a plugin runs twice, and each half has its own memory:

- **The half in the game** is the plugin that you know from the other pages. When it starts, it calls `plugin.filter_packets()`,
  and the server starts the second half.
- **The half beside the network** hears [other events](../../pkg/plugin_wire/packets.blood) and has
  [other functions](../../pkg/plugin/filtering.blood).

Each has a door of its own:

```blood
@export("bloodcraft_handle")
pub fn handle(len: u32) -> u32 {
    provide { plugin.Server } { plugin.run<Quiet>(len, start, Quiet.react) }
}

@export("bloodcraft_packet")
pub fn handle_packet(len: u32) -> u32 {
    provide { plugin.Server } { plugin.filter<Ears>(len, new_ears, Ears.react) }
}
```

Name both in `package.blood`:

```blood
ffi: Ffi { symbols: ["bloodcraft_handle", "bloodcraft_packet"] }
```

The halves send each other notes with `plugin.tell_filter` and `plugin.tell_game`. A note is a few bytes, and what they mean is
up to you.

## Watch and answer

This comes from [`quiet`](../../examples/quiet/quiet.blood), which keeps all sounds from players who ask for that. It watches
for two kinds of packets on the player's connection:

```blood
let sounds: Vec<u32> = if r.flag()? {
    [protocol.id.PlayClientbound.Sound.index().to_u32(), protocol.id.PlayClientbound.SoundEntity.index().to_u32()]
} else {
    []
}
for (connection, id) in ears.players {
    if id == who { plugin.watch(connection, .ToClient, .Play, sounds) }
}
```

And drops what comes:

```blood
// Only sounds come here.
.Packet { .. } => return .Drop,
```

The other answers are `.Pass` and `.Replace { bytes }`. What you don't watch for goes by at full speed, so don't watch for chunks
or moves without need.

A packet comes as bytes, uncompressed and decrypted, with its id first. `plugin.PacketReader` and `plugin.PacketWriter` read and
write [the usual fields](../../pkg/plugin/fields.blood). The names of the ids are in the package `protocol`:

```sh
blood pkg add https://github.com/GabeHirakawa/bloodcraft.git --branch main --path pkg/protocol
```

What a plugin changes here, the game does not know. If it hides a block, a player can still walk into it.

## Send packets

What `plugin.send` sends goes out before the packet that you are handling. To send something after it, send that one too and
return `.Drop`. Packets the other way, and all that a plugin asks for after one, go once everything before them has arrived.

## Clients that log in another way

`plugin.compress` and `plugin.encrypt` say from when on the client does so. `plugin.claim` asks Mojang about a player, and
`plugin.vouch` tells the server who it is.

The server believes a plugin that vouches, also in online mode. So make sure first that it is true.

[`older`](../../examples/older/translator.blood) translates for a client with another login, other packet numbers and fewer
blocks.

## Players from elsewhere

The half beside the network can also let in players who don't speak the game's protocol at all, as Geyser does for the Bedrock
edition. [`doorway`](../../examples/doorway/guests.blood) shows it with guests who send lines of text:

1. `plugin.listen_at` opens a port of the plugin's own for datagrams (UDP). They come as `Datagram`, and
   `plugin.send_datagram` answers.
2. `plugin.connect` makes a connection whose client is the plugin.
3. `plugin.vouch` tells the server who it is, before the plugin says `hello` for them.
4. The plugin says all that a client has to, from the handshake on, with `plugin.send` and `.ToServer`. It gets every packet for
   the client as `Packet`, without watching. Other plugins see and filter these packets like anyone's.

`plugin.tick_every` gives the plugin a clock, for what has to be sent again and for guests who fell silent. `plugin.close` ends a
connection, this kind or any other. The server ends such connections for the same reasons as all others, such as a
`keep_alive` without an answer.
