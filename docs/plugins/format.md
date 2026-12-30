# Other languages

A plugin can be written in any language that compiles to WebAssembly without a runtime around it. This page has all that
passes between a plugin and the server, byte by byte. The toolkit for Blood does this for you.

## An example in Rust

This is [the first plugin](../plugins.md) again:

```rust
use std::sync::atomic::{AtomicU32, Ordering};

#[link(wasm_import_module = "env")]
extern "C" {
    fn bloodcraft_ask(pointer: *const u8, length: u32) -> u32;
    fn bloodcraft_take(pointer: *mut u8, room: u32);
}

static VISITS: AtomicU32 = AtomicU32::new(0);

/// Fetches the event, or the reply to the last request.
fn take(length: u32) -> Vec<u8> {
    let mut bytes = vec![0; length as usize];
    unsafe { bloodcraft_take(bytes.as_mut_ptr(), length) };
    bytes
}

fn ask(request: &[u8]) -> Vec<u8> {
    take(unsafe { bloodcraft_ask(request.as_ptr(), request.len() as u32) })
}

#[no_mangle]
pub extern "C" fn bloodcraft_handle(length: u32) -> u32 {
    let event = take(length);
    match event[0] {
        // Start. Listen (0) to Join, which is event 5.
        0 => {
            let mut request = vec![0];
            request.extend((1u32 << 5).to_le_bytes());
            ask(&request);
        }
        // Join: 16 bytes of uuid, 4 for the length of the name, then the name.
        5 => {
            let visits = VISITS.fetch_add(1, Ordering::Relaxed) + 1;
            let name = String::from_utf8_lossy(&event[21..]);
            let text = format!("Welcome, {name}! You are visitor {visits}.");
            // Tell (3) the same uuid this text, which is plain.
            let mut request = vec![3];
            request.extend(&event[1..17]);
            request.extend((text.len() as u32).to_le_bytes());
            request.extend(text.as_bytes());
            request.push(0);
            ask(&request);
        }
        _ => {}
    }
    0
}
```

Save it as `greeter.rs`, build it, and put `greeter.wasm` in the server's folder `plugins`:

```sh
rustup target add wasm32-unknown-unknown
rustc --edition 2021 --target wasm32-unknown-unknown --crate-type cdylib -O -C strip=symbols greeter.rs
```

## The module

The module exports its memory as `memory`, and a function:

- `bloodcraft_handle(length: i32) -> i32` handles an event of so many bytes. It returns 0 to allow it, 1 to refuse it,
  or 2 to change the text of a chat message.

One that filters packets exports `bloodcraft_packet(length: i32) -> i32` too. It returns 0 to let the packet pass, 1 to drop it
or 2 to replace it. A second instance of the module runs it.

It imports from the module `env` what it needs of:

- `bloodcraft_ask(pointer: i32, length: i32) -> i32` sends a request and returns the length of the reply.
- `bloodcraft_take(pointer: i32, room: i32)` copies the event, or after `bloodcraft_ask` the reply, to this place.
  Take the event before the first request.
- `bloodcraft_answer(pointer: i32, length: i32)` gives the new text before `bloodcraft_handle` returns 2, or
  the new packet, with its id first, before `bloodcraft_packet` returns 2.
- `bloodcraft_keep(number: i64)` and `bloodcraft_kept() -> i64` hold a number between events, for languages without
  global variables.

No other imports exist, so compile without WASI, as Rust does for `wasm32-unknown-unknown`.

## Bytes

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

## Events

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
| Note | 15 | from the other half: bytes `bytes` |

## Requests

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
| Note | 13 | for the other half: bytes `bytes` | Done |

## Replies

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

## Packets

The half that [filters packets](packets.md) has events and requests of its own. A `way` is a `bool`, 1 for packets to the server. A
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
