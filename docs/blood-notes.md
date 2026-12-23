# Notes on Blood 0.0.19

Gaps and surprises we have hit that `blood guide` does not mention, with what we do instead. Remove an
entry when the pinned compiler no longer needs it.

- The installer cannot find the latest version where the GitHub API is blocked. Pass
  `--version 0.0.19`.
- `Vec` has no general `resize`. Use `Vec.filled(n, x)`, or `Vec.resize_u8` for bytes.
