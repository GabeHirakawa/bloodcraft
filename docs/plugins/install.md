# Install plugins

For those who run a server. Plugins need Linux and the library of [Wasmtime 48](https://github.com/bytecodealliance/wasmtime),
about 31 MB. A server without plugins needs neither, and is as fast as before.

## Once

In the folder where the server runs, next to `server.properties`, get the library. This makes the folder `plugins` too:

```sh
curl -fsSLO https://raw.githubusercontent.com/GabeHirakawa/bloodcraft/main/tools/wasmtime/download.sh
sh download.sh plugins
```

Or take `lib/libwasmtime.so` out of the archive for your machine from
[Wasmtime's release](https://github.com/bytecodealliance/wasmtime/releases/tag/v48.0.12), such as
`wasmtime-v48.0.12-x86_64-linux-c-api.tar.xz`, and put it in `plugins`.

## For each plugin

Put its `.wasm` file in `plugins` and restart the server. `plugins` in the console lists what is installed, as `/plugins` does for operators in the game.

To update a plugin, replace the file and restart. To remove it, delete the file. The server cannot reload plugins while it runs.

## Trust

A plugin has its own memory, cannot open files elsewhere, and cannot take the server down with it: one that crashes, or works on
one event for longer than a second, is turned off, and the console says why.

But it can run every command, as the console can, and tell the server who a player is. Only install plugins that you trust with
your world.

## Settings

What a plugin saves is in `plugins/NAME/`, where its settings are too. Plugins read those files when the server starts, and the
server writes them while it runs, so stop it before you edit them.

## Plugins from other servers

Plugins for Bukkit, Spigot and Paper do not run. They are Java programs, and Bloodcraft has no Java in it.
