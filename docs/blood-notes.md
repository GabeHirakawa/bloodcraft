# Notes on Blood 0.0.19

Gaps and surprises we have hit that `blood guide` does not mention, with what we do instead. Remove an
entry when the pinned compiler no longer needs it.

- The installer cannot find the latest version where the GitHub API is blocked. Pass
  `--version 0.0.19`.
- `Vec` has no general `resize`. Use `Vec.filled(n, x)`, or `Vec.resize_u8` for bytes.
- A constant cannot hold a slice (`view_escapes`), and a function cannot return a view into a constant.
  `gamedata` keeps rows with index ranges into flat constant arrays, and returns copies: cloning a
  `str` constant does not allocate.
- A test's title lives in the same namespace as functions, so `test "rows"` clashes with `fn rows`.
  Titles with spaces avoid this.
- Comparing an element of a large constant array in place, as in `NAMES[i].cmp(name)`, copies the whole
  array each time. Clone the element into a local first; that is a copy of 24 bytes. It made block lookups
  by name 11,000 times faster.
- Lookups by index, such as `FACTS[i]` for a plain struct, do not have this problem.
- A `priv` method can only be called with a dot in the file that defines it (`dot_call`). Methods that
  several files of a package share are `pub`, as `LootWriter`'s are in `apps/datagen`.
- `if c { name.clone() } else { "..." }` with a `str` parameter `name` counts as borrowing `name`
  (`view_escapes` at a caller). Start from an owned `str` and `push`, as `with_namespace` in
  `pkg/items` does.
- `std.crypto` has no AES block or stream cipher, only AES-GCM, and the intrinsic behind it is for the
  standard library alone. `pkg/protocol/cipher.blood` has the AES-CFB8 that Minecraft needs, at about
  25 MB/s on one core.
- A pattern cannot name a `str` constant; compare in a guard, as `_ if name == OPS_FILE` does.
- `std.os.peer_addr` only knows IPv4. A player who joins over IPv6 has no address that a ban could name.
- A pattern cannot bind a mutable view into an `Option`. `take` the value, change it and put it back.
- Two traits in the workspace with a method of the same name make a dot call on a generic value ambiguous
  (`dot_call`), even in a package that does not depend on both. Give trait methods names of their own:
  `blocks.Level.get_block`, `light.World.block` and `physics.Blocks.state_at` read the same thing.
- A `fork` cannot capture a struct that holds a `Mutex` (`worker_violation`), not even with an
  `impl std.Shareable`. It can capture the `Mutex` itself or a `Vec` of them, so the pool of
  `pkg/terrain` is a plain `Vec<std.sync.Mutex<PoolSlot>>`.
- A closure inside the body of `Mutex.try_with` that captured a local passed `blood check`, but the build
  then failed with "unsupported construct: malformed". Moving it into a function (`has_entry` in
  `pkg/terrain`) got past that.
- `std.f64.sin` and `cos` often differ from Java's in the last bit (about 38% of results), which moves
  whole icebergs. `pkg/terrain/exact_trig.blood` rounds correctly, as Java nearly always does. Use it
  where vanilla calls `Math.sin` or `Math.cos` and the result decides a block.
- Blood says that Clang 16 is enough, but a release build with it fails with "use of undefined value
  '@llvm.fshl.i32'". Clang 18 and 19 work, and `.github/workflows/release.yml` uses 19.
- `main` cannot get the `extern service` of a package that it depends on through its `needs` ("does not declare
  capability `.Unsafe`"). With `allow_ffi: true` on the `Dep`, `provide { wasm.Wasmtime } { ... }` inside `main` works.
- Methods of traits cannot have `needs`, so `plugin.run` takes functions instead of a trait.
- `ld_flags: ["--allow-undefined"]`, which WebAssembly modules need for what they import, breaks the native link of
  their tests. A C file with `import_module` and `import_name` needs no flag; `pkg/plugin/server.c` does this.
- Clang 18 also refuses the code for WebAssembly ("expected type" at `getelementptr nuw`). Clang 19 works.
- A mistake in a test that `blood check` refuses in minutes can keep `blood test` busy for longer than 25 minutes, without a word.
  After changing tests, run `blood check` first.
