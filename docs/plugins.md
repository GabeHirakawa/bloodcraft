# Your first plugin

A plugin adds commands, answers what players do and changes the world, without a change to the server. This one greets
everyone who joins, and counts them:

```chat
Welcome, Alice! You are visitor 1.
```

Plugins are [WebAssembly](https://webassembly.org) modules. This guide writes them in Blood, and
[other languages](plugins/format.md) work too. Plugins for Bukkit, Spigot and Paper do not run here, because those are Java
programs.

To install a plugin that someone else wrote, go to [Install plugins](plugins/install.md).

## 1. Get the tools

You need Blood 0.0.19 on Linux, and Clang and `wasm-ld` 19 or newer. On Ubuntu 24.04:

```sh
sudo apt-get install clang-19 lld-19
curl -fsSLO https://raw.githubusercontent.com/anomalyco/blood/v0.0.19/tools/install/install.sh
sh install.sh --version 0.0.19
```

Then tell your terminal where they are:

```sh
export PATH="$HOME/.blood/bin:$PATH"
export BLOOD_CC=clang-19 BLOOD_WASM_LD=wasm-ld-19
```

## 2. Start a project

A plugin is a project of its own. You don't need a copy of the server's code, only two of its packages: `plugin` is the
toolkit, and `plugin_wire` has the events.

```sh
blood new greeter --lib
cd greeter
blood pkg add https://github.com/GabeHirakawa/bloodcraft.git --branch main --path pkg/plugin --allow-ffi
blood pkg add https://github.com/GabeHirakawa/bloodcraft.git --branch main --path pkg/plugin_wire
```

Now open `package.blood` and add this line below `version`. It lets the server call your plugin:

```blood
ffi: Ffi { symbols: ["bloodcraft_handle"] }
```

## 3. Write it

Put this in `lib.blood`, in place of what is there:

```blood
namespace greeter

/// What the plugin remembers while the server runs.
pub struct Greeter { visits: u32 }

/// Runs once, when the server starts.
priv fn start() -> Greeter needs { plugin.Server } {
    plugin.listen([.Join])
    Greeter { visits: 0 }
}

/// Runs for each event that the plugin listens to.
priv fn Greeter.react(
    mut greeter: Greeter, event: plugin_wire.Event,
) -> plugin_wire.Verdict needs { plugin.Server } {
    if event is .Join { who } {
        greeter.visits += 1
        plugin.tell(who.id, "Welcome, ${who.name}! You are visitor ${greeter.visits}.")
    }
    .Allow
}

/// What the server calls. Apart from the name, it is the same in every plugin.
@export("bloodcraft_handle")
pub fn handle(len: u32) -> u32 {
    provide { plugin.Server } { plugin.run<Greeter>(len, start, Greeter.react) }
}
```

Every plugin has these four parts: what it remembers, how it starts, how it reacts, and the door that the server
knocks on.

## 4. Build it

```sh
blood check
blood build greeter --release --opt s --target wasm32-unknown-unknown --emit cdylib -o greeter.wasm
```

The result is one file of about 50 KB, which runs on every machine that the server runs on.

## 5. See it work

Get a server to try it on, and the library that runs plugins:

```sh
mkdir server && cd server
curl -fL -o bloodcraft https://github.com/GabeHirakawa/bloodcraft/releases/latest/download/bloodcraft-linux-$(uname -m)
chmod +x bloodcraft
curl -fsSLO https://raw.githubusercontent.com/GabeHirakawa/bloodcraft/main/tools/wasmtime/download.sh
sh download.sh plugins
```

Then put the plugin in the server's folder `plugins`, and start it:

```sh
cp ../greeter.wasm plugins/
./bloodcraft 127.0.0.1:25565
```

The console says that it runs:

```text
bloodcraft: plugin greeter runs
```

Join `localhost` with Minecraft, and it greets you. Type `plugins` in the server's terminal to list what is installed. After you build a new version, copy
it over the old one and restart the server.

## Where to go next

- [Events and commands](plugins/events.md): refuse what players do, add commands and save data.
- [Packets](plugins/packets.md): change what the server and its clients say to each other.
- The [events](../pkg/plugin_wire/wire.blood) and the [functions](../pkg/plugin/server.blood) that a plugin has.
- [`homes`](../examples/homes/homes.blood), a complete plugin in one file: four commands, and data that lasts.
