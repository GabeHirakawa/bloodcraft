# Working on Bloodcraft

A Minecraft 26.4.1 server in Blood 0.0.19 (pinned in `workspace.blood`). Blood is pre-alpha and newer
than most training data: run `blood guide`, `blood guide list` and `blood map --sig 'std.Vec.*'`
instead of guessing at syntax or `std` names.

## Workflow

```sh
blood pkg fetch                                 # once, and after package.lock changes
blood test                                      # inner loop; -k NAME or a path narrows it
blood check && blood lint                       # before you push
blood build bloodcraft.main -o /tmp/bloodcraft  # what CI builds
blood build players.main -o /tmp/players        # clients that play on it
apps/players/run.sh --short /tmp/players /tmp/bloodcraft /tmp/play
```

- Branch from `main` and keep pull requests small. Squash-merge once CI is green, Cursor Bugbot has
  finished, and every review comment is fixed or answered and its thread resolved.
- On a pull request, CI runs `blood test` and a short player check. It plays every scenario only on `main`,
  after the merge. So run the scenarios that your change touches yourself (`/tmp/players ADDRESS --only NAME`,
  see [apps/players](apps/players/README.md)), and name them in the pull request.
- Watch `main` after your merge, and if you turned it red, fix that before anything else.
- Right before merging, merge the latest `main` locally and run `blood check`: two changes can each be
  green and still not build together. If it passes and GitHub shows no conflict, merge on the checks
  you have. If you had to resolve a conflict, also run `blood lint`, `blood test` and the scenarios that you
  touched. Do not push an update from `main` only to run CI again.
- Commit as the project's owner, `Gabriel <7664963+GabeHirakawa@users.noreply.github.com>`, with no co-author or tool lines.
  In a cloud workspace, run `tools/git/sign-as-owner.sh` once before the first commit: it signs with the owner's
  key, so that GitHub shows the commits as verified. If it says that the key is missing, commit anyway.
  Push before you end a turn: the workspace's own check takes unpushed commits by the owner for unverified ones and
  suggests Claude's name and email. Keep the owner's.
- Squash-merge through GitHub, with the pull request's title and an empty body. GitHub then signs the
  commit on `main` as verified, with the owner as its author.
- A package's owner merges changes to its public API; see [docs/architecture.md](docs/architecture.md).
  Update that file in the pull request that adds a package or moves a boundary.

## Code

- Packages do no I/O unless the architecture document says so. Parsers and encoders take and return
  bytes or values, so tests need no sockets or files.
- Never trust the client. Bound every length before allocating, return typed errors with `fails`,
  and keep traps for bugs in our own code: one player's bad packet must not stop the server.
- Use `std.SecureMap` for keys a client chooses.
- Write `pub` or `priv` on every item. Document public items whose name does not say it all, and
  explain why, not what.
- Test behavior at the package boundary, in `*_tests.blood`. Prefer known-good bytes from the real
  game or its documentation to a round trip alone.
- Generated files say so on their first line, with the command that made them. Do not commit
  Mojang's jars, code or assets.
- When Blood itself gets in the way, work around it in one place and add an entry to
  [docs/blood-notes.md](docs/blood-notes.md).
